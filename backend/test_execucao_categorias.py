import asyncio
import unittest
from datetime import date
from io import BytesIO

from fastapi import HTTPException
from pptx import Presentation
from pydantic import ValidationError

from main import app, converter_montante, formatar_decimal
from execucao import PedidoExecucao
from execucao_categorias import (GrupoExecucao, PedidoApresentacaoExecucao, validar_capitulos,
                                 conferir_extracao_capitulos, limpar_linhas_ia, CapituloExecucao, texto_tabela_capitulos, modelo_capitulos_identificados, recuperar_fontes_identificacao)
from execucao_powerpoint import construir_powerpoint_execucao
from test_execucao import resumo, post


RECEITAS = [
    ('01', 'Impostos directos', '6 800,00', '3 704,11'),
    ('04', 'Taxas, multas e outras penalidades', '895,00', '205,00'),
    ('05', 'Rendimentos da propriedade', '150,00', '0,00'),
    ('06', 'Transferências correntes', '242 267,30', '134 046,64'),
    ('07', 'Venda de bens e serviços correntes', '11 700,00', '5 872,60'),
    ('08', 'Outras receitas correntes', '1 000,00', '1 034,13'),
    ('10', 'Transferências de capital', '100,00', '0,00'),
    ('15', 'Reposições não abatidas nos pagamentos', '100,00', '0,00'),
]
DESPESAS = [
    ('01', 'Despesas com o pessoal', '124 554,65', '66 613,26'),
    ('02', 'Aquisição de bens e serviços', '117 302,37', '57 006,22'),
    ('04', 'Transferências correntes', '29 854,34', '19 448,67'),
    ('06', 'Outras despesas correntes', '3 901,99', '2 897,46'),
    ('07', 'Aquisição de bens de capital', '87 770,00', '3 252,56'),
]


def pedido_resumo():
    return PedidoExecucao(ficheiro='teste.pdf', paginas=[2,3,4,5], dados=resumo())


def grupo(tipo):
    pagina = 2 if tipo == 'receitas' else 4
    linhas = RECEITAS if tipo == 'receitas' else DESPESAS
    return GrupoExecucao(ficheiro='teste.pdf', tipo=tipo, paginas=[pagina],
        entidade='Freguesia de Sousel', fonte_entidade={'pagina': pagina, 'excerto': 'Freguesia de Sousel'},
        data_referencia='2026-08-31', fonte_data={'pagina': pagina, 'excerto': '31 de agosto de 2026'},
        rubricas=[{'codigo': c, 'designacao': n, 'previsto': p, 'executado': e,
                   'fonte': {'pagina': pagina, 'excerto': f'{c} {n}\n{p}\n{e}'}} for c,n,p,e in linhas], observacoes=[])


class TestCapitulosExecucao(unittest.TestCase):
    def test_quatro_somas_e_zero_preservado(self):
        for tipo in ('receitas', 'despesas'):
            r = validar_capitulos(pedido_resumo(), grupo(tipo), converter_montante, formatar_decimal)
            self.assertTrue(r['coincide'])
            self.assertEqual([v['diferenca'] for v in r['verificacoes']], ['0,00', '0,00'])

    def test_saldo_duplicados_ausentes_e_periodo_incorreto(self):
        for alteracao in ('saldo', 'duplicado', 'ausente', 'periodo', 'entidade'):
            g = grupo('receitas')
            if alteracao == 'saldo': g.rubricas[0].codigo = '16'
            elif alteracao == 'duplicado': g.rubricas.append(g.rubricas[0])
            elif alteracao == 'ausente': g.rubricas[0].executado = None
            elif alteracao == 'periodo': g.data_referencia = date(2025,8,31)
            else: g.entidade = 'Outra autarquia'
            with self.subTest(alteracao=alteracao), self.assertRaises(HTTPException):
                validar_capitulos(pedido_resumo(), g, converter_montante, formatar_decimal)

    def test_coincidencia_de_uma_so_coluna_nao_basta(self):
        g = grupo('despesas'); g.rubricas[0].previsto = '1,00'
        r = validar_capitulos(pedido_resumo(), g, converter_montante, formatar_decimal)
        self.assertFalse(r['coincide'])
        self.assertTrue(r['verificacoes'][1]['coincide'])

    def test_fontes_capitulos_e_conversao_da_ia(self):
        g = grupo('receitas')
        texto = 'Freguesia de Sousel\n31 de agosto de 2026\n'+'\n'.join(r.fonte.excerto for r in g.rubricas)
        g.rubricas[0].executado = '3704.11'
        conferir_extracao_capitulos(g, {2: texto}, date(2026,8,31))
        self.assertEqual(g.rubricas[0].executado, '3704,11')
        g.rubricas[0].executado = '3704,12'
        with self.assertRaises(HTTPException): conferir_extracao_capitulos(g, {2: texto}, date(2026,8,31))

    def test_placeholders_nao_sao_capitulos_nem_zeros(self):
        g = grupo('receitas')
        g.rubricas.append(CapituloExecucao(codigo='0000000000', designacao='null', previsto='null', executado='null', fonte={'pagina': 2, 'excerto': 'null'}))
        limpar_linhas_ia(g, 'receitas')
        self.assertEqual(len(g.rubricas), 8)
        g.rubricas[0].previsto = 'null'
        limpar_linhas_ia(g, 'receitas')
        self.assertIsNone(g.rubricas[0].previsto)
        with self.assertRaises(HTTPException): validar_capitulos(pedido_resumo(), g, converter_montante, formatar_decimal)

    def test_capitulo_zero_ausente_nao_passa_apenas_pela_soma(self):
        g = grupo('receitas'); g.codigos_fonte = [r.codigo for r in g.rubricas]
        g.rubricas = [r for r in g.rubricas if r.codigo != '05']
        with self.assertRaises(HTTPException): validar_capitulos(pedido_resumo(), g, converter_montante, formatar_decimal)

    def test_selecao_tabular_preserva_cabecalho_e_linhas(self):
        original = 'Sousel\n31 de agosto de 2026\nTítulo\nDescrição\nGráfico\nCódigo\nDescrição\nPrevisto\nReceita Cobrada\n0100000000\nImpostos\n10,00\n0,00'
        recorte = texto_tabela_capitulos(original)
        self.assertIn('31 de agosto de 2026', recorte)
        self.assertNotIn('Gráfico', recorte)
        self.assertIn('0100000000\nImpostos\n10,00\n0,00', recorte)

    def test_esquema_exige_todos_os_codigos(self):
        modelo = modelo_capitulos_identificados(['01', '04'])
        g = grupo('receitas')
        d = {k: v for k, v in g.model_dump().items() if k in ('entidade', 'fonte_entidade', 'data_referencia', 'fonte_data', 'observacoes')}
        d['capitulos'] = {'01': g.rubricas[0].model_dump()}
        with self.assertRaises(ValidationError): modelo.model_validate(d)
        d['capitulos']['04'] = g.rubricas[1].model_dump()
        self.assertEqual(len(modelo.model_validate(d).capitulos.model_dump()), 2)

    def test_fontes_metadata_so_sao_recuperadas_se_constarem_do_texto(self):
        g = grupo('despesas'); g.fonte_entidade = None; g.fonte_data = None
        recuperar_fontes_identificacao(g, {4: 'Freguesia de Sousel\nSituação Financeira – 31 de agosto de 2026'})
        self.assertEqual(g.fonte_entidade.pagina, 4)
        self.assertEqual(g.fonte_data.excerto, 'Situação Financeira – 31 de agosto de 2026')
        g.fonte_data = None; g.data_referencia = date(2025, 8, 31)
        recuperar_fontes_identificacao(g, {4: 'Freguesia de Sousel\n31 de agosto de 2026'})
        self.assertIsNone(g.fonte_data)

    def test_exportacao_seis_slides_editaveis_e_notas_completas(self):
        validar = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
        pedido = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), receitas=grupo('receitas'), despesas=grupo('despesas'), confirmado=True)
        prs = Presentation(BytesIO(construir_powerpoint_execucao(pedido, converter_montante, formatar_decimal, validar)))
        self.assertEqual(len(prs.slides), 6)
        self.assertEqual(sum(s.has_chart for sl in prs.slides for s in sl.shapes), 2)
        self.assertEqual(sum(s.has_table for sl in prs.slides for s in sl.shapes), 2)
        notas = '\n'.join(sl.notes_slide.notes_text_frame.text for sl in prs.slides)
        self.assertIn('31/08/2026', notas)
        for _, nome, _, _ in RECEITAS + DESPESAS: self.assertIn(nome, notas)
        pedido.confirmado = False
        with self.assertRaises(HTTPException): construir_powerpoint_execucao(pedido, converter_montante, formatar_decimal, validar)
        pedido.confirmado = True; pedido.receitas.rubricas[0].executado = '1,00'
        with self.assertRaises(HTTPException): construir_powerpoint_execucao(pedido, converter_montante, formatar_decimal, validar)

    def test_endpoint_exportacao_recalcula_e_nao_confia_no_browser(self):
        pedido = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), confirmado=True).model_dump(mode='json')
        pedido['dados']['campos']['saldo_execucao']['valor'] = '0,00'
        r = asyncio.run(post('/gerar-powerpoint-execucao', json=pedido))
        self.assertEqual(r.status_code, 400)


if __name__ == '__main__': unittest.main()
