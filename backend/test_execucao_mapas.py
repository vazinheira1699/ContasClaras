"""Conferência NCP26: colunas, períodos, totais e proteção da exportação."""
import asyncio
import hashlib
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path

import pymupdf
from fastapi import HTTPException
from pptx import Presentation

from main import app, converter_montante, formatar_decimal
from execucao_categorias import PedidoApresentacaoExecucao
from execucao_mapas import (RECEITA_HEADER, DESPESA_HEADER, MapasExecucao,
                           ler_mapa_ncp26, assinatura_resumo, comparar_mapas)
from execucao_powerpoint import construir_powerpoint_execucao
from test_execucao import post
from test_execucao_categorias import pedido_resumo

RECEITA = ['363383,35', '120,00', '246614,23', '1099,70', '246101,13', '867,60', '867,60', '0,00', '245233,53', '245233,53', '0,00', '0,00', '67,49']
SALDO = ['100371,05', '0,00', '100371,05', '0,00', '100371,05', '0,00', '0,00', '0,00', '100371,05', '100371,05', '0,00', '0,00', '100,00']
DESPESA = ['1300,20', '363383,35', '0,00', '0,00', '199399,40', '150796,83', '981,18', '148236,99', '149218,17', '48602,57', '1578,66', '0,27', '40,79']
PDF = Path(__file__).resolve().parents[1] / 'documentos-teste' / 'RF 31-08-2026 (1).pdf'


def texto(tipo):
    titulo, header, valores = ('Receita', RECEITA_HEADER, RECEITA) if tipo == 'receitas' else ('Despesa', DESPESA_HEADER, DESPESA)
    s = f'Freguesia de Sousel\nDemonstração de Execução Orçamental da {titulo} - NCP26\nAno: 2026\nClassificação Inicial: 0000000000   Final: 9999999999\nData inicial:   /  /     Final: 31/08/2026\n{header}\n'
    if tipo == 'receitas': s += '1600000000\nSaldo da gerência anterior\n' + '\n'.join(SALDO) + '\n'
    return s + 'Total\n' + '\n'.join(valores) + '\nImpresso em 10-09-2026'


def mapas(pedido=None):
    r = pedido or pedido_resumo()
    grupos = {t: ler_mapa_ncp26({n: texto(t)}, t, r.dados.entidade, r.dados.data_referencia)
              for t, n in [('receitas', 13), ('despesas', 19)]}
    return MapasExecucao(pdf_sha256='a'*64, assinatura_resumo=assinatura_resumo(r), **grupos)


def comparar(r, m):
    return comparar_mapas(r, m, converter_montante, formatar_decimal, 'a'*64)


class TestMapasExecucao(unittest.TestCase):
    def test_totais_saldo_e_bases_diferentes_nao_confundidos(self):
        r = comparar(pedido_resumo(), mapas())
        self.assertTrue(r['coincide'])
        self.assertEqual(len(r['verificacoes']), 9)
        self.assertTrue(all(v['diferenca'] == '0,00' for v in r['verificacoes']))
        d = r['taxas'][1]
        self.assertEqual((d['publicada'], d['calculada_corrente'], d['calculada_total']), ('40,79', '40,79', '41,06'))
        self.assertTrue(d['confere_corrente']); self.assertFalse(d['confere_total'])
        self.assertEqual(r['internos'][1]['anteriores'], '981,18')
        self.assertTrue(any('não está preenchida' in o for o in r['observacoes']))
        self.assertEqual(r['verificacoes'][6]['fontes_mapa'][0]['pagina'], 19)

    def test_layout_subtotal_data_entidade_e_ausencia_rejeitados(self):
        original = texto('receitas')
        casos = [original.replace('Corrigidas períodos anteriores', 'períodos anteriores Corrigidas'),
                 original.replace('Final: 9999999999', 'Final: 0699999999'),
                 original.replace('Final: 31/08/2026', 'Final: 30/08/2026'),
                 original.replace('Data inicial:   /  /', 'Data inicial: ilegível'),
                 original.replace('Freguesia de Sousel', 'Outra freguesia'),
                 original.replace('Saldo da gerência anterior', 'Outra rubrica'),
                 original.replace('1600000000', '1601000000'),
                 original.replace('Total\n363383,35', 'Total\n'),
                 original.replace('Impresso em', '0,00\nImpresso em')]
        for i, t in enumerate(casos):
            with self.subTest(caso=i), self.assertRaises(HTTPException):
                ler_mapa_ncp26({13: t}, 'receitas', 'Freguesia de Sousel', date(2026,8,31))
        with self.assertRaises(HTTPException):
            ler_mapa_ncp26({12: original, 13: original}, 'receitas', 'Freguesia de Sousel', date(2026,8,31))

    def test_edicao_posterior_pdf_diferente_e_colunas_alteradas(self):
        r = pedido_resumo(); m = mapas(r)
        r.dados.campos['despesa_paga'].valor = '149 218,18'
        with self.assertRaises(HTTPException): comparar(r, m)
        r = pedido_resumo(); m.pdf_sha256 = 'b'*64
        with self.assertRaises(HTTPException): comparar(r, m)
        m = mapas(); m.despesas.total.colunas[8] = '149218,18'
        with self.assertRaises(HTTPException): comparar(r, m)
        m = mapas(); m.despesas.cabecalhos[0].excerto = m.despesas.cabecalhos[0].excerto.replace('Cativos Descativos', 'Descativos Cativos')
        with self.assertRaises(HTTPException): comparar(r, m)

    def test_divergencia_real_e_base_zero_sao_explicitas(self):
        r = pedido_resumo(); r.dados.campos['despesa_paga'].valor = '149 218,18'
        z = comparar(r, mapas(r))
        self.assertFalse(z['coincide'])
        self.assertEqual(z['verificacoes'][6]['diferenca'], '-0,01')
        t = texto('despesas').replace('363383,35', '0,00')
        m = mapas(); m.despesas = ler_mapa_ncp26({19: t}, 'despesas', r.dados.entidade, r.dados.data_referencia)
        # Assinatura válida do resumo atual; a diferença não é descartada.
        m.assinatura_resumo = assinatura_resumo(r)
        z = comparar(r, m)
        self.assertIsNone(z['taxas'][1]['calculada_corrente'])
        self.assertFalse(z['coincide'])

    def test_exportacao_recalcula_e_inclui_fontes_e_taxas_nas_notas(self):
        validar = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
        p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), confirmado=True, mapas_solicitados=True, mapas=mapas(), pdf_sha256='a'*64)
        gerar = lambda: construir_powerpoint_execucao(p, converter_montante, formatar_decimal, validar)
        prs = Presentation(BytesIO(gerar()))
        self.assertEqual(len(prs.slides), 6)
        notas = prs.slides[5].notes_slide.notes_text_frame.text
        for esperado in ['40,79%', '41,06%', '148 236,99', '149 218,17', 'Página 19', 'Saldo da gerência anterior']:
            self.assertIn(esperado, notas)
        p.mapas = None
        with self.assertRaises(HTTPException): gerar()
        p.mapas = mapas(); p.dados.campos['saldo_execucao'].fonte.excerto += ' revisto'
        with self.assertRaises(HTTPException): gerar()
        p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), confirmado=True)
        prs = Presentation(BytesIO(gerar()))
        self.assertIn('Mapas detalhados não conferidos', prs.slides[5].notes_slide.notes_text_frame.text)

    @unittest.skipUnless(PDF.exists(), 'PDF privado não disponível')
    def test_endpoint_com_pdf_real_sem_chamar_ollama(self):
        r = pedido_resumo(); r.ficheiro = PDF.name
        # As fontes do teste devem ser excertos literais do documento real.
        with pymupdf.open(PDF) as doc:
            for campo in r.dados.campos.values():
                linhas = doc[campo.fonte.pagina-1].get_text().splitlines()
                numero = converter_montante(campo.valor, 'Teste')
                for linha in linhas:
                    try: encontrado = converter_montante(linha, 'Teste')
                    except HTTPException: continue
                    if encontrado == numero:
                        campo.fonte.excerto = linha; break
        resposta = asyncio.run(post('/conferir-mapas-execucao?paginas_receitas=10,11,12,13&paginas_despesas=15,16,17,18,19',
            files={'ficheiro': (PDF.name, PDF.read_bytes(), 'application/pdf')}, data={'resumo': r.model_dump_json()}))
        self.assertEqual(resposta.status_code, 200, resposta.text[:800])
        dados = resposta.json()
        self.assertTrue(dados['resultado']['coincide'])
        self.assertEqual(dados['mapas']['pdf_sha256'], hashlib.sha256(PDF.read_bytes()).hexdigest())
        self.assertEqual(dados['mapas']['receitas']['total']['fonte']['pagina'], 13)
        self.assertEqual(dados['mapas']['despesas']['total']['fonte']['pagina'], 19)
        self.assertEqual(dados['mapas']['despesas']['data_referencia'], '2026-08-31')
        self.assertIsNone(dados['mapas']['despesas']['data_inicial'])
        apresentacao = asyncio.run(post('/gerar-powerpoint-execucao', json={**r.model_dump(mode='json'),
            'confirmado': True, 'mapas_solicitados': True, 'mapas': dados['mapas'],
            'pdf_sha256': dados['mapas']['pdf_sha256']}))
        self.assertEqual(apresentacao.status_code, 200, apresentacao.text[:400] if apresentacao.status_code != 200 else '')
        prs = Presentation(BytesIO(apresentacao.content))
        self.assertEqual(len(prs.slides), 6)
        self.assertIn('981,18', prs.slides[5].notes_slide.notes_text_frame.text)
        self.assertIn('40,79%', prs.slides[5].notes_slide.notes_text_frame.text)


if __name__ == '__main__': unittest.main()
