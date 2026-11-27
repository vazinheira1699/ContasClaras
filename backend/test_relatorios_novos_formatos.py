"""Variantes de relatórios de execução de outras freguesias (novembro de 2026).

- quadro de receitas ou despesas dividido por duas páginas;
- datas dos mapas NCP26 com hífenes (31-10-2025);
- página da classificação funcional entre as despesas e o resultado;
- mapas com data final diferente da do relatório: aviso com decisão explícita.
"""
import asyncio
import json
import unittest
from io import BytesIO
from pathlib import Path

import pymupdf
from fastapi import HTTPException
from pptx import Presentation

from execucao import PedidoExecucao
from execucao_automatica import ALERTA_DATA_MAPAS, aplicar_edicao
from execucao_mapas import MapasExecucao, comparar_mapas
from leitura_pdf import CACHE, ler_documento
from main import converter_montante, formatar_decimal
from test_execucao import post
from test_execucao_automatica import VALIDAR, analisar, atualizar, documento, edicao, pdf

PASTA = Path(__file__).resolve().parents[1] / 'documentos-teste'
FUNCIONAL = ('Freguesia de Exemplo\nSituação Financeira - 31 de agosto de 2027\n'
             'Execução da Despesa segundo a Classificação Funcional\n'
             'No período em análise, a execução total das despesas por classificação funcional é 45,45%.\n'
             'A “Administração geral” apresenta o maior valor absoluto, 500,00 euros.\n'
             'Administração\ngeral\n0 €\n100 000 €\nDESPESAS SEGUNDO A CLASSIFICAÇÃO FUNCIONAL\nPrevisão\nRealizado')


def substituir(d, antigo, novo, paginas=None):
    for p in d['paginas']:
        if paginas is None or p['pagina'] in paginas:
            p['texto'] = p['texto'].replace(antigo, novo)
    return atualizar(d)


def inserir(d, posicao, texto):
    """Insere uma página na posição indicada (1 = primeira) e renumera."""
    textos = [p['texto'] for p in d['paginas']]
    textos.insert(posicao-1, texto)
    d['paginas'] = [{'pagina': i+1, 'texto': t, 'metodo_leitura': 'texto'} for i, t in enumerate(textos)]
    d['total_paginas'] = len(textos)
    return atualizar(d)


def dividir_receitas(d):
    """Primeira página só com o capítulo 01; a segunda continua com o 05 e os totais."""
    primeira = d['paginas'][0]['texto']
    cab, resto = primeira.split('0100000000', 1)
    linha_01, continuacao = resto.split('0500000000', 1)
    d['paginas'][0]['texto'] = cab + '0100000000' + linha_01.rstrip('\n')
    return inserir(d, 2, cab + '0500000000' + continuacao)


class TestQuadrosDivididos(unittest.TestCase):
    def setUp(self): CACHE.clear()

    def test_receitas_em_duas_paginas_juntam_capitulos_e_totais(self):
        d = dividir_receitas(documento(mapas=True)); a = analisar(d)
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['paginas'], [1, 2, 3, 4, 5])
        self.assertEqual(a['categorias']['receitas']['paginas'], [1, 2])
        self.assertEqual(a['categorias']['receitas']['codigos_fonte'], ['01', '05'])
        self.assertTrue(a['categorias']['receitas']['verificacao']['coincide'])
        self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])

    def test_continuacao_em_falta_ou_de_outro_periodo_continua_a_bloquear(self):
        d = dividir_receitas(documento())
        sem_continuacao = inserir(documento(), 1, d['paginas'][0]['texto'])
        sem_continuacao['paginas'].pop(1)  # a página original completa sai
        sem_continuacao['total_paginas'] -= 1
        self.assertFalse(analisar(atualizar(sem_continuacao))['preparado'])
        outra_data = substituir(dividir_receitas(documento()), '31 de agosto de 2027', '30 de setembro de 2027', paginas=[2])
        self.assertFalse(analisar(outra_data)['preparado'])

    def test_despesas_em_duas_paginas(self):
        d = documento()
        despesas = d['paginas'][2]['texto']
        cab, resto = despesas.split('0100000000', 1)
        linha_01, continuacao = resto.split('0200000000', 1)
        d['paginas'][2]['texto'] = cab + '0100000000' + linha_01.rstrip('\n')
        d = inserir(d, 4, cab + '0200000000' + continuacao)
        a = analisar(d)
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['categorias']['despesas']['paginas'], [3, 4])


class TestDatasDosMapas(unittest.TestCase):
    def setUp(self): CACHE.clear()

    def test_datas_com_hifen_sao_reconhecidas(self):
        a = analisar(substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 31-08-2027'))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])
        self.assertIsNone(a['conferencia_mapas']['mapas']['receitas']['data_final_publicada'])
        self.assertEqual([x['codigo'] for x in a['alertas']], [])

    def test_separadores_misturados_nao_sao_aceites(self):
        a = analisar(substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 31-08/2027'))
        self.assertFalse(a['preparado'])
        self.assertTrue(any('data final do mapa' in p for p in a['pendencias']), a['pendencias'])

    def test_data_diferente_com_valores_iguais_exige_decisao(self):
        a = analisar(substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 30/09/2027'))
        self.assertTrue(a['preparado'], a['pendencias'])
        alerta = next(x for x in a['alertas'] if x['codigo'] == ALERTA_DATA_MAPAS)
        self.assertTrue(alerta['bloqueia'])
        self.assertIn('31/08/2027', alerta['mensagem']); self.assertIn('30/09/2027', alerta['mensagem'])
        self.assertTrue(alerta['decisao'])
        self.assertEqual([f['pagina'] for f in alerta['fontes']], [1, 5, 6])
        mapas = a['conferencia_mapas']['mapas']
        self.assertEqual(mapas['receitas']['data_referencia'], '2027-08-31')
        self.assertEqual(mapas['receitas']['data_final_publicada'], '2027-09-30')
        self.assertTrue(any('30/09/2027' in o for o in a['conferencia_mapas']['resultado']['observacoes']))

    def test_data_diferente_com_valores_diferentes_fica_por_resolver(self):
        d = substituir(documento(mapas=True, mapa_pago='501'), 'Final: 31/08/2027', 'Final: 30/09/2027')
        a = analisar(d)
        self.assertFalse(a['preparado'])
        self.assertTrue(any(p.startswith('Os mapas detalhados indicam o período até 30/09/2027') for p in a['pendencias']), a['pendencias'])
        self.assertFalse(any(x['codigo'] == ALERTA_DATA_MAPAS for x in a['alertas']))

    def test_outro_ano_ou_mapas_com_datas_diferentes_bloqueiam(self):
        outro_ano = substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 31/08/2028')
        outro_ano = substituir(outro_ano, 'Ano: 2027', 'Ano: 2028')
        self.assertFalse(analisar(outro_ano)['preparado'])
        d = documento(mapas=True)
        so_despesas = substituir(d, 'Final: 31/08/2027', 'Final: 30/09/2027', paginas=[6])
        a = analisar(so_despesas)
        self.assertFalse(a['preparado'])
        self.assertFalse(any(x['codigo'] == ALERTA_DATA_MAPAS for x in a['alertas']))

    def test_percurso_manual_nao_aceita_data_diferente(self):
        a = analisar(substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 30/09/2027'))
        resumo = PedidoExecucao.model_validate(a['resumo'])
        mapas = MapasExecucao.model_validate(a['conferencia_mapas']['mapas'])
        with self.assertRaises(HTTPException) as erro:
            comparar_mapas(resumo, mapas, converter_montante, formatar_decimal, a['pdf_sha256'])
        self.assertEqual(erro.exception.status_code, 400)
        self.assertTrue(comparar_mapas(resumo, mapas, converter_montante, formatar_decimal, a['pdf_sha256'], aceitar_data_mapa=True)['coincide'])

    def test_edicao_refaz_o_alerta_a_partir_da_nova_comparacao(self):
        d = substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 30/09/2027'); a = analisar(d)
        # O alerta não é herdado da análise anterior: é refeito pela comparação.
        sem_alerta = {**a, 'alertas': []}
        revista = aplicar_edicao(d, sem_alerta, edicao(a), converter_montante, formatar_decimal, VALIDAR)
        self.assertTrue(revista['preparado'], revista['pendencias'])
        self.assertEqual([x['codigo'] for x in revista['alertas']], [ALERTA_DATA_MAPAS])
        # Com os mapas diferentes do resumo, não há alerta a afirmar que coincidem.
        d = substituir(documento(mapas=True, mapa_pago='501'), 'Final: 31/08/2027', 'Final: 30/09/2027'); a = analisar(d)
        revista = aplicar_edicao(d, {**a, 'alertas': [{'codigo': ALERTA_DATA_MAPAS, 'bloqueia': True}]}, edicao(a), converter_montante, formatar_decimal, VALIDAR)
        self.assertFalse(revista['preparado'])
        self.assertFalse(any(x['codigo'] == ALERTA_DATA_MAPAS for x in revista['alertas']))

    def test_exportacao_so_com_a_decisao_e_notas_indicam_a_data(self):
        b = pdf(substituir(documento(mapas=True), 'Final: 31/08/2027', 'Final: 30/09/2027'))
        args = {'ficheiro': ('execucao.pdf', b, 'application/pdf')}
        a = asyncio.run(post('/preparar-execucao-automatica', files=args)).json()
        self.assertTrue(a['preparado'], a['pendencias'])
        p = {'assinatura': a['assinatura'], 'confirmado': True, 'animacoes': False, 'decisoes': []}
        r = asyncio.run(post('/gerar-execucao-automatica', files=args, data={'revisao': json.dumps(p)}))
        self.assertEqual(r.status_code, 400)
        p['decisoes'] = ['outra']
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica', files=args, data={'revisao': json.dumps(p)})).status_code, 400)
        p['decisoes'] = [ALERTA_DATA_MAPAS]
        r = asyncio.run(post('/gerar-execucao-automatica', files=args, data={'revisao': json.dumps(p)}))
        self.assertEqual(r.status_code, 200, r.text[:300])
        prs = Presentation(BytesIO(r.content)); self.assertEqual(len(prs.slides), 6)
        ultimo = prs.slides[-1]
        self.assertIn('data final publicada no mapa 2027-09-30', ultimo.notes_slide.notes_text_frame.text)
        self.assertIn('Mapas até 30/09/2027 conferidos; data confirmada', '\n'.join(sh.text for sh in ultimo.shapes if sh.has_text_frame))


class TestClassificacaoFuncional(unittest.TestCase):
    def setUp(self): CACHE.clear()

    def test_pagina_funcional_entre_despesas_e_resultado_fica_de_parte(self):
        a = analisar(inserir(documento(mapas=True), 4, FUNCIONAL))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['paginas'], [1, 2, 3, 5])
        self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])

    def test_outras_paginas_intermedias_continuam_a_bloquear(self):
        casos = {
            'título desconhecido': FUNCIONAL.replace('segundo a Classificação Funcional', 'segundo a Classificação Orgânica'),
            'linha de capítulo': FUNCIONAL + '\n0100000000\nPessoal\n1 100,00',
            'quadro com total': FUNCIONAL + '\nTotal das Despesas\n1 100,00',
            'outra data': FUNCIONAL.replace('31 de agosto de 2027', '30 de setembro de 2027'),
        }
        for nome, texto in casos.items():
            with self.subTest(nome):
                self.assertFalse(analisar(inserir(documento(), 4, texto))['preparado'])

    def test_pagina_funcional_noutra_posicao_nao_e_ponte(self):
        # Entre receitas e despesas só se admite a continuação narrativa da receita.
        self.assertFalse(analisar(inserir(documento(), 3, FUNCIONAL))['preparado'])


def real(nome, entidade):
    caminho = PASTA / nome
    if not caminho.exists(): return None
    with pymupdf.open(caminho) as d:
        return caminho if len(d) and entidade in d[0].get_text() else None


class TestDocumentosReais(unittest.TestCase):
    def setUp(self): CACHE.clear()

    def test_cano_receitas_em_duas_paginas_e_mapas_ate_31_de_outubro(self):
        f = real('RF 24102025.pdf', 'Freguesia de Cano')
        if not f: self.skipTest('PDF privado indisponível')
        a = analisar(ler_documento(f.read_bytes(), f.name))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['paginas'], [2, 3, 4, 5])
        self.assertEqual(a['categorias']['receitas']['paginas'], [2, 3])
        self.assertEqual(a['resumo']['dados']['campos']['receita_cobrada']['valor'], '179 606,82')
        self.assertEqual([x['codigo'] for x in a['alertas'] if x['bloqueia']], [ALERTA_DATA_MAPAS])
        self.assertEqual(a['conferencia_mapas']['mapas']['despesas']['data_final_publicada'], '2025-10-31')

    def test_quinta_do_conde_maio_com_classificacao_funcional(self):
        f = real('RF 31052026.pdf', 'Freguesia da Quinta do Conde')
        if not f: self.skipTest('PDF privado indisponível')
        a = analisar(ler_documento(f.read_bytes(), f.name))
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['resumo']['paginas'], [2, 3, 4, 6])
        self.assertEqual(a['resumo']['dados']['campos']['saldo_execucao']['valor'], '174 757,05')
        self.assertEqual(a['alertas'], [])


if __name__ == '__main__': unittest.main()
