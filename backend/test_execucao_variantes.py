"""Variantes de execução encontradas nos relatórios trimestrais.

Fixtures sintéticas para regras; os documentos privados são opcionais.
"""
import asyncio
import hashlib
import json
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path

import pymupdf
from fastapi import HTTPException
from pptx import Presentation

from execucao import PedidoExecucao
from execucao_automatica import aplicar_edicao, ler_tabela
from execucao_mapas import MapasExecucao, assinatura_resumo, comparar_mapas, ler_mapa_ncp26
from identificacao import identificar_documento
from main import converter_montante, formatar_decimal
from test_execucao import post
from test_execucao_automatica import VALIDAR, analisar, atualizar, documento, edicao, fmt, pdf


def tabela(percentagem='2 500,00%'):
    return {'pagina': 7, 'texto': (
        'Código\nDescrição\nPrevisto\nReceita Cobrada\nSaldo\n'
        'Grau de Execução % Receita Total\n'
        '1500000000\nReposições\n10,00\n250,00\n-240,00\n'
        f'{percentagem}\n100,00%\n'
        'Total das Receitas (-saldo)\n10,00\n250,00\n-240,00\n'
        f'{percentagem}\n100,00%'
    )}


def nao_integrado(compacto=False):
    d = documento(mapas=True)
    d['paginas'][0]['texto'] = d['paginas'][0]['texto'].replace(
        'Saldo da gerência anterior\n100,00\n100,00\n0,00',
        'Saldo da Gerência Anterior na posse\n0,00\n0,00\n0,00')
    d['paginas'][1]['texto'] = d['paginas'][1]['texto'].replace(
        '1 100,00\n700,00\n400,00\n63,64%', '1 000,00\n600,00\n400,00\n60,00%')
    d['paginas'][2]['texto'] = d['paginas'][2]['texto'].replace(
        '1 100,00\n500,00\n600,00\n45,45%', '1 000,00\n500,00\n500,00\n50,00%')
    cab = d['paginas'][4]['texto'].split('1600000000')[0]
    vs = [1000, 0, 600, 0, 600, 0, 0, 0, 600, 600, 0, 0, 60]
    d['paginas'][4]['texto'] = cab + 'Total\n' + '\n'.join(fmt(v) for v in vs)
    d['paginas'][5]['texto'] = d['paginas'][5]['texto'].replace('1 100,00', '1 000,00').replace('45,45', '50,00')
    if compacto:
        d['paginas'][0]['texto'] += '\nTotal das Receitas\n' + d['paginas'][1]['texto'].split('Total das Receitas\n', 1)[1]
        d['paginas'][1]['texto'] = ('Freguesia de Exemplo\nSituação Financeira - 31 de agosto de 2027\n'
                                  'No período em referência, a execução da receita atingiu 60,00% da receita prevista.')
    return atualizar(d)


class TestVariantesExecucao(unittest.TestCase):
    def test_taxa_superior_a_mil_preserva_colunas_e_fonte(self):
        for percentagem in ('2 500,00%', '2.500,00%', '2500,00%'):
            with self.subTest(percentagem=percentagem):
                linhas = ler_tabela(tabela(percentagem), 'receitas', converter_montante, formatar_decimal)
                self.assertEqual(linhas[0]['previsto'], '10,00')
                self.assertEqual(linhas[0]['executado'], '250,00')
                self.assertIn('-240,00', linhas[0]['fonte']['excerto'])
                self.assertIn(percentagem, linhas[0]['fonte']['excerto'])

    def test_taxa_com_milhares_divergente_ou_agrupamento_ambiguo_bloqueia(self):
        for percentagem in ('2 499,99%', '25 00,00%', '2.50,00%'):
            with self.subTest(percentagem=percentagem), self.assertRaises(ValueError):
                ler_tabela(tabela(percentagem), 'receitas', converter_montante, formatar_decimal)

    def test_rotulo_de_saldo_na_posse_continua_a_exigir_rubrica_16(self):
        d = documento()
        d['paginas'][0]['texto'] = d['paginas'][0]['texto'].replace(
            'Saldo da gerência anterior', 'Saldo da Gerência Anterior na posse')
        a = analisar(atualizar(d))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['dados']['campos']['saldo_anterior']['valor'], '100,00')
        self.assertIn('na posse', a['resumo']['dados']['campos']['saldo_anterior']['fonte']['excerto'])
        d['paginas'][0]['texto'] = d['paginas'][0]['texto'].replace(
            'Saldo da Gerência Anterior na posse', 'Outros recebimentos')
        self.assertFalse(analisar(atualizar(d))['preparado'])

    def test_saldo_nao_integrado_preserva_totais_publicados_e_fontes_distintas(self):
        a = analisar(nao_integrado(compacto=True))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['paginas'], [1, 3, 4])
        r = a['resumo']['dados']; c = r['campos']
        self.assertFalse(r['saldo_integrado_receita'])
        self.assertEqual(c['saldo_anterior']['valor'], '100,00')
        self.assertEqual(c['saldo_anterior']['fonte']['pagina'], 4)
        self.assertEqual(r['fonte_saldo_nao_integrado']['pagina'], 1)
        self.assertEqual(c['receita_prevista_com_saldo']['valor'], '1 000,00')
        self.assertEqual(c['receita_cobrada_com_saldo']['valor'], '600,00')
        self.assertEqual(c['saldo_execucao']['valor'], '200,00')
        self.assertTrue(a['validacao']['coincide'])
        m = a['conferencia_mapas']
        self.assertIsNone(m['mapas']['receitas']['saldo_anterior'])
        self.assertTrue(m['resultado']['coincide'])
        self.assertFalse(m['resultado']['saldo_anterior_conferido_no_mapa'])
        self.assertTrue(any('não foi conferido com o mapa' in s for s in m['resultado']['observacoes']))
        self.assertNotIn('incluindo saldo', m['resultado']['taxas'][0]['nome'].lower())

    def test_ausencia_de_rubrica16_so_e_permitida_com_ambito_explicito(self):
        d = nao_integrado(); texto = d['paginas'][4]['texto']
        args = ({5: texto}, 'receitas', 'Freguesia de Exemplo', date(2027, 8, 31))
        with self.assertRaises(HTTPException):
            ler_mapa_ncp26(*args)
        m = ler_mapa_ncp26(*args, exigir_saldo=False)
        self.assertIsNone(m.saldo_anterior)
        p = PedidoExecucao.model_validate(analisar(d)['resumo'])
        a = analisar(d); mapas = MapasExecucao.model_validate(a['conferencia_mapas']['mapas'])
        p.dados.saldo_integrado_receita = True; p.dados.fonte_saldo_nao_integrado = None
        mapas.assinatura_resumo = assinatura_resumo(p)
        with self.assertRaises(HTTPException):
            comparar_mapas(p, mapas, converter_montante, formatar_decimal)
        malformado = texto.replace('Total\n', '1600000000\nSaldo da gerência anterior\n0,00\nTotal\n')
        with self.assertRaises(HTTPException):
            ler_mapa_ncp26({5: malformado}, *args[1:], exigir_saldo=False)

    def test_saldo_nao_integrado_nao_oculta_contradicoes_nos_totais_ou_mapa(self):
        d = nao_integrado()
        saldo16 = ('1600000000\nSaldo da gerência anterior\n' + '\n'.join(fmt(v) for v in [100, 0, 100, 0, 100, 0, 0, 0, 100, 100, 0, 0, 100]) + '\n')
        d['paginas'][4]['texto'] = d['paginas'][4]['texto'].replace('Total\n', saldo16 + 'Total\n')
        a = analisar(atualizar(d))
        self.assertFalse(a['preparado']); self.assertTrue(any('não nulo' in p for p in a['pendencias']))
        d = nao_integrado(); d['paginas'][1]['texto'] = documento()['paginas'][1]['texto']
        self.assertFalse(analisar(atualizar(d))['preparado'])
        a = analisar(nao_integrado()); p = PedidoExecucao.model_validate(a['resumo'])
        m = MapasExecucao.model_validate(a['conferencia_mapas']['mapas'])
        p.dados.saldo_integrado_receita = True
        with self.assertRaises(HTTPException):
            comparar_mapas(p, m, converter_montante, formatar_decimal)

    def test_exportacao_nao_integrada_repete_fontes_e_preserva_ambito(self):
        b = pdf(nao_integrado(compacto=True)); args = {'ficheiro': ('exemplo.pdf', b, 'application/pdf')}
        r = asyncio.run(post('/preparar-execucao-automatica', files=args))
        self.assertEqual(r.status_code, 200)
        a = r.json(); self.assertTrue(a['preparado'], a['pendencias'])
        revisao = {'assinatura': a['assinatura'], 'confirmado': False, 'decisoes': [], 'animacoes': False}
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica', files=args, data={'revisao': json.dumps(revisao)})).status_code, 400)
        revisao['confirmado'] = True
        r = asyncio.run(post('/gerar-execucao-automatica', files=args, data={'revisao': json.dumps(revisao)}))
        self.assertEqual(r.status_code, 200, r.text[:200] if r.status_code != 200 else '')
        p = Presentation(BytesIO(r.content)); self.assertEqual(len(p.slides), 6)
        notas = '\n'.join(sl.notes_slide.notes_text_frame.text for sl in p.slides)
        self.assertIn('não está integrado', notas)
        self.assertIn('não foi conferido com o mapa', notas)

    def test_editor_nao_integrado_preserva_prova_e_nao_aceita_mudar_ambito(self):
        d = nao_integrado(); a = analisar(d); e = edicao(a)
        e['campos']['receita_prevista_com_saldo']['valor'] = '1000,00'
        revista = aplicar_edicao(d, a, e, converter_montante, formatar_decimal, VALIDAR)
        self.assertTrue(revista['preparado'], revista['pendencias'])
        self.assertFalse(revista['resumo']['dados']['saldo_integrado_receita'])
        self.assertEqual(revista['resumo']['dados']['fonte_saldo_nao_integrado'], a['resumo']['dados']['fonte_saldo_nao_integrado'])
        self.assertTrue(revista['conferencia_mapas']['resultado']['coincide'])
        e['saldo_integrado_receita'] = True
        with self.assertRaises(HTTPException):
            aplicar_edicao(d, a, e, converter_montante, formatar_decimal, VALIDAR)

    def test_relatorios_privados_trimestrais_se_disponiveis(self):
        pasta = Path(__file__).resolve().parents[1] / 'documentos-teste'
        ficheiros = sorted(pasta.glob('RF 20*.pdf'))
        if not ficheiros:
            self.skipTest('Novos documentos privados não disponíveis')
        for f in ficheiros:
            with self.subTest(ficheiro=f.name), pymupdf.open(f) as pdf_original:
                paginas = [{'pagina': i+1, 'texto': p.get_text(), 'metodo_leitura': 'texto'} for i, p in enumerate(pdf_original)]
                d = {'ficheiro': f.name, 'pdf_sha256': hashlib.sha256(f.read_bytes()).hexdigest(), 'total_paginas': len(paginas),
                     'paginas': paginas, 'identificacao': identificar_documento(paginas)}
                a = analisar(d)
                self.assertTrue(a['preparado'], a['pendencias'])
                self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])
                data = a['resumo']['dados']['data_referencia']
                if not a['resumo']['dados']['saldo_integrado_receita']:
                    self.assertIsNotNone(a['resumo']['dados']['fonte_saldo_nao_integrado'])
                    self.assertIsNone(a['conferencia_mapas']['mapas']['receitas']['saldo_anterior'])
                if f.name == 'RF 2026 30092024.pdf':
                    self.assertEqual(data, '2024-09-30')


if __name__ == '__main__':
    unittest.main()
