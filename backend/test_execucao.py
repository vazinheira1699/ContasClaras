"""Executar: cd backend && .venv/bin/python -B -m unittest -v."""
import asyncio
import json
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import ia_local
import pymupdf
from fastapi import HTTPException
from pptx import Presentation

from main import app, validar_totais, ValoresParaValidar, construir_powerpoint, PedidoPowerPoint
from execucao import ResumoExecucao, conferir_fontes, normalizar_montantes_ia, recuperar_excertos_tabelas


VALORES = {
    'receita_prevista': '263 012,30', 'receita_cobrada': '144 862,48',
    'saldo_anterior': '100 371,05', 'receita_prevista_com_saldo': '363 383,35',
    'receita_cobrada_com_saldo': '245 233,53', 'dotacoes_despesa': '363 383,35',
    'despesa_paga': '149 218,17', 'saldo_execucao': '96 015,36',
}
PAGINAS = [2, 3, 4, 5]


def resumo():
    return {
        'entidade': 'Freguesia de Sousel',
        'fonte_entidade': {'pagina': 2, 'excerto': 'Freguesia de Sousel'},
        'data_referencia': '2026-08-31',
        'fonte_data': {'pagina': 2, 'excerto': '31 de agosto de 2026'},
        'campos': {k: {'valor': v, 'fonte': {'pagina': 2 if k in ('receita_prevista', 'receita_cobrada', 'saldo_anterior') else 3 if 'com_saldo' in k else 5 if k == 'saldo_execucao' else 4, 'excerto': v}} for k, v in VALORES.items()},
        'observacoes': [],
    }


async def post(path, **kwargs):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://teste') as c:
        return await c.post(path, **kwargs)


class TestExecucao(unittest.TestCase):
    def validar(self, dados):
        return asyncio.run(post('/validar-execucao', json={'ficheiro': 'teste.pdf', 'paginas': PAGINAS, 'dados': dados}))

    def test_saldo_taxas_e_bases(self):
        r = self.validar(resumo())
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertTrue(d['coincide'])
        self.assertEqual([t['percentagem'] for t in d['taxas']], ['55,08', '67,49', '41,06'])
        self.assertEqual(d['verificacoes'][2]['calculado'], '96 015,36')
        self.assertEqual(d['taxas'][0]['denominador'], '263 012,30')

    def test_saldo_incorreto_nao_e_aceite_como_coincidente(self):
        d = resumo(); d['campos']['saldo_execucao']['valor'] = '96 000,00'
        self.assertFalse(self.validar(d).json()['coincide'])

    def test_ausencia_difere_de_zero(self):
        d = resumo(); d['campos']['receita_cobrada']['valor'] = None
        self.assertEqual(self.validar(d).status_code, 400)
        d['campos']['receita_cobrada']['valor'] = '0,00'
        self.assertEqual(self.validar(d).status_code, 200)

    def test_formato_ambiguo_e_fonte_fora_da_selecao(self):
        d = resumo(); d['campos']['despesa_paga']['valor'] = '149218.17'
        self.assertEqual(self.validar(d).status_code, 400)
        d = resumo(); d['campos']['despesa_paga']['fonte']['pagina'] = 25
        self.assertEqual(self.validar(d).status_code, 400)

    def test_denominador_zero_e_saldo_negativo(self):
        d = resumo(); d['campos']['receita_prevista']['valor'] = '0,00'
        d['campos']['saldo_execucao']['valor'] = '-1,00'
        r = self.validar(d)
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()['taxas'][0]['percentagem'])

    def test_fontes_nao_podem_ser_inventadas(self):
        d = ResumoExecucao.model_validate(resumo())
        textos = {p: 'Freguesia de Sousel 31 de agosto de 2026 ' + ' '.join(VALORES.values()) for p in PAGINAS}
        conferir_fontes(d, textos)
        d.campos['despesa_paga'].valor = '9 999,99'
        with self.assertRaises(HTTPException): conferir_fontes(d, textos)
        d = ResumoExecucao.model_validate(resumo()); d.data_referencia = d.data_referencia.replace(day=30)
        with self.assertRaises(HTTPException): conferir_fontes(d, textos)

    def test_evidencia_com_colunas_numericas_consecutivas(self):
        d = ResumoExecucao.model_validate(resumo())
        fonte = d.campos['receita_prevista'].fonte
        fonte.excerto = 'Total das Receitas (-saldo)\n263 012,30\n144 862,48\n118 149,82\n55,08%'
        textos = {p: 'Freguesia de Sousel 31 de agosto de 2026 ' + ' '.join(VALORES.values()) for p in PAGINAS}
        textos[2] += '\n' + fonte.excerto
        conferir_fontes(d, textos)

    def test_nao_confundir_sinal_sufixo_ou_percentagem(self):
        for evidencia in ['-263 012,30', '1 263 012,30', '263 012,30%']:
            d = ResumoExecucao.model_validate(resumo())
            d.campos['receita_prevista'].fonte.excerto = evidencia
            textos = {p: 'Freguesia de Sousel 31 de agosto de 2026 ' + ' '.join(VALORES.values()) for p in PAGINAS}
            textos[2] += '\n' + evidencia
            with self.subTest(evidencia=evidencia), self.assertRaises(HTTPException):
                conferir_fontes(d, textos)

    def test_ponto_decimal_da_ia_mantem_evidencia_e_rasto(self):
        d = ResumoExecucao.model_validate(resumo())
        d.campos['receita_prevista'].valor = '263012.30'
        normalizar_montantes_ia(d)
        self.assertEqual(d.campos['receita_prevista'].valor, '263012,30')
        self.assertIn('263012.30', d.observacoes[0])
        self.assertEqual(d.campos['receita_prevista'].fonte.excerto, '263 012,30')
        textos = {p: 'Freguesia de Sousel 31 de agosto de 2026 ' + ' '.join(VALORES.values()) for p in PAGINAS}
        conferir_fontes(d, textos)
        d.campos['receita_prevista'].valor = '263012.31'
        normalizar_montantes_ia(d)
        with self.assertRaises(HTTPException): conferir_fontes(d, textos)

    def test_nao_adivinhar_ponto_ambiguo(self):
        for valor in ['1.234', '263,012.30', '1.234.56']:
            d = ResumoExecucao.model_validate(resumo())
            d.campos['receita_prevista'].valor = valor
            normalizar_montantes_ia(d)
            self.assertEqual(d.campos['receita_prevista'].valor, valor)

    def test_recuperar_colunas_omitidas_somente_da_mesma_linha(self):
        d = ResumoExecucao.model_validate(resumo())
        d.campos['receita_cobrada'].fonte.excerto = 'Total das Receitas (-saldo) 144 862,48'
        original = 'Total das Receitas (-saldo)\n263 012,30\n144 862,48\n118 149,82'
        recuperar_excertos_tabelas(d, {2: original})
        self.assertEqual(d.campos['receita_cobrada'].fonte.excerto,
                         'Total das Receitas (-saldo)\n263 012,30\n144 862,48')
        for texto in [original + '\n' + original,
                      'Total das Receitas (-saldo)\nOutra rubrica\n144 862,48']:
            d.campos['receita_cobrada'].fonte.excerto = 'Total das Receitas (-saldo) 144 862,48'
            recuperar_excertos_tabelas(d, {2: texto})
            self.assertEqual(d.campos['receita_cobrada'].fonte.excerto, 'Total das Receitas (-saldo) 144 862,48')

    def test_recuperar_formula_sem_inventar_o_montante(self):
        d = ResumoExecucao.model_validate(resumo())
        campo = d.campos['saldo_execucao']
        campo.fonte.excerto = 'Saldo de Execução Orçamental +96 015,36'
        original = 'Saldo de Execução Orçamental (1)+(2)-(3)\n+96 015,36'
        recuperar_excertos_tabelas(d, {5: original})
        self.assertEqual(campo.fonte.excerto, original)

    def test_regressao_orcamento_e_powerpoint(self):
        valores = {'receita_total': '865 944,77', 'despesa_total': '865 944,77', 'orcamento_inicial_anterior': '858 922,86'}
        d = validar_totais(ValoresParaValidar(**valores))
        self.assertEqual(d['variacao_calculada'], '0,82')
        self.assertEqual(d['diferenca_entre_anos'], '7 021,91')
        pedido = PedidoPowerPoint(**valores, entidade='Quinta do Conde', ano=2026, ano_anterior=2025,
                                 tipo_documento='Orçamento Inicial', ficheiro_origem='teste.pdf', pagina_fonte=5)
        self.assertEqual(len(Presentation(BytesIO(construir_powerpoint(pedido))).slides), 4)
        completo = pedido.model_dump()
        completo['receitas'] = {'ano': 2026, 'pagina_fonte': 8, 'rubricas': [
            {'designacao': 'Transferências', 'valor': '755 449,77'},
            {'designacao': 'Restantes capítulos', 'valor': '110 495,00'}]}
        completo['despesas'] = {'ano': 2026, 'pagina_fonte': 15, 'rubricas': [
            {'designacao': 'Pessoal', 'valor': '624 422,81'},
            {'designacao': 'Restantes capítulos', 'valor': '241 521,96'}]}
        prs = Presentation(BytesIO(construir_powerpoint(PedidoPowerPoint(**completo))))
        self.assertEqual(len(prs.slides), 6)
        self.assertEqual(sum(sh.has_chart for sl in prs.slides for sh in sl.shapes), 3)
        completo['despesas']['rubricas'][0]['valor'] = '1,00'
        with self.assertRaises(HTTPException): construir_powerpoint(PedidoPowerPoint(**completo))

    def test_contrato_extracao_multipagina_com_resposta_simulada(self):
        doc = pymupdf.open()
        for p in range(1, 6):
            page = doc.new_page()
            page.insert_text((30, 30), 'Freguesia de Sousel\n31 de agosto de 2026\n' + '\n'.join(VALORES.values()))
        pdf = doc.tobytes(); doc.close()
        resposta_ia = resumo()
        resposta_ia['campos']['receita_prevista']['valor'] = '263012.30'
        resposta = httpx.Response(200, request=httpx.Request('POST', 'http://ollama'), json={'message': {'content': json.dumps(resposta_ia)}})
        with patch('execucao.httpx.AsyncClient.post', new=AsyncMock(return_value=resposta)) as chamada:
            # A chamada HTTP de teste não passa por AsyncClient.post para não interceptar o próprio cliente.
            from starlette.datastructures import UploadFile
            rota = next(r.endpoint for r in app.routes if r.path == '/extrair-execucao')
            r = asyncio.run(rota(UploadFile(filename='teste.pdf', file=BytesIO(pdf)), '2,3,4,5'))
            self.assertEqual(r['paginas'], PAGINAS)
            self.assertEqual(r['dados']['data_referencia'], '2026-08-31')
            self.assertEqual(r['dados']['campos']['receita_prevista']['valor'], '263012,30')
            self.assertTrue(r['dados']['observacoes'])
            self.assertEqual(chamada.call_args.kwargs['json']['model'], ia_local.modelo())
            for p in PAGINAS:
                self.assertIn(f'PÁGINA FÍSICA {p}', chamada.call_args.kwargs['json']['messages'][1]['content'])

    def test_pdf_real_se_disponivel(self):
        ficheiros = [f for f in (Path(__file__).parent.parent / 'documentos-teste').glob('RF 31-08-2026*.pdf') if e_referencia_sousel(f)]
        if not ficheiros: self.skipTest('PDF privado não disponível')
        with pymupdf.open(ficheiros[0]) as d:
            conferir_fontes(ResumoExecucao.model_validate(resumo()), {p: d[p-1].get_text() for p in PAGINAS})


def e_referencia_sousel(caminho):
    """O PDF de referência destes testes identifica-se pelo conteúdo: outros
    relatórios podem ter o mesmo nome de ficheiro (por exemplo, RF 31-08-2026)."""
    with pymupdf.open(caminho) as d:
        return len(d) > 0 and 'Freguesia de Sousel' in d[0].get_text()


if __name__ == '__main__':
    unittest.main()
