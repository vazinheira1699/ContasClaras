"""Verifica integridade das animações e preservação do conteúdo editável."""
import unittest
from io import BytesIO

from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from powerpoint_estilo import PAPEL

from main import (app, construir_powerpoint, PedidoPowerPoint, converter_montante, formatar_decimal)
from test_execucao_categorias import pedido_resumo, grupo
from execucao_categorias import PedidoApresentacaoExecucao
from execucao_powerpoint import construir_powerpoint_execucao
from temas import EstiloApresentacao


class TestEstiloPowerPoint(unittest.TestCase):
    def test_design_da_referencia_e_conteudo_editavel(self):
        # O estilo Clássico mantém o design da apresentação de referência.
        for prs in self.documentos(False, 'classico'):
            self.assertAlmostEqual(prs.slide_width/prs.slide_height, 1376/768, places=5)
            for sl in prs.slides:
                self.assertEqual(str(sl.background.fill.fore_color.rgb), PAPEL)
                for sh in sl.shapes:
                    if sh.has_text_frame and sh.text.strip():
                        self.assertTrue(all(p.font.name == 'Arial' for p in sh.text_frame.paragraphs))
                    self.assertGreaterEqual(sh.left, 0); self.assertGreaterEqual(sh.top, 0)
                    self.assertLessEqual(sh.left+sh.width, prs.slide_width+Inches(.01))
                    self.assertLessEqual(sh.top+sh.height, prs.slide_height+Inches(.01))
            nomes = [sh.name for sh in prs.slides[0].shapes]
            self.assertIn('cc-fundo-capa-topo', nomes)
            self.assertIn('cc-capa-titulo', nomes)

    def test_barras_de_execucao_preservam_a_base_e_o_executado(self):
        prs = self.documentos(False)[0]
        for n, previsto, executado in [(2,263012.30,144862.48),(3,363383.35,149218.17)]:
            chart = next(sh.chart for sh in prs.slides[n].shapes if sh.has_chart)
            self.assertEqual(chart.chart_type, XL_CHART_TYPE.BAR_STACKED)
            self.assertAlmostEqual(chart.series[0].values[0], executado, places=2)
            self.assertAlmostEqual(sum(s.values[0] for s in chart.series), previsto, places=2)
            self.assertAlmostEqual(chart.value_axis.maximum_scale, previsto, places=2)

    def test_saldo_negativo_base_zero_e_execucao_superior_ao_previsto(self):
        validar = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
        for base in ('0,00','100 000,00'):
            p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), confirmado=True, animacoes=False)
            p.dados.campos['dotacoes_despesa'].valor = base
            p.dados.campos['despesa_paga'].valor = '300 000,00'
            p.dados.campos['saldo_execucao'].valor = '-54 766,47'
            prs = Presentation(BytesIO(construir_powerpoint_execucao(p,converter_montante,formatar_decimal,validar)))
            textos = '\n'.join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
            self.assertIn('-54 766,47 €', textos)
            self.assertIn('Executado superior ao previsto.', textos)
            if base == '0,00': self.assertIn('Taxa não calculável: base zero.',textos)
            else: self.assertIn('300,00%',textos)
            chart = next(sh.chart for sh in prs.slides[3].shapes if sh.has_chart)
            self.assertEqual(chart.series[1].values[0], 0)
            for sh in prs.slides[4].shapes:
                self.assertGreaterEqual(sh.top, 0); self.assertLessEqual(sh.top+sh.height, prs.slide_height)

    def documentos(self, animacoes, tema=None):
        estilo = EstiloApresentacao(tema=tema) if tema else None
        v = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
        p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), receitas=grupo('receitas'), despesas=grupo('despesas'), confirmado=True, animacoes=animacoes, estilo=estilo)
        e = construir_powerpoint_execucao(p, converter_montante, formatar_decimal, v)
        p = PedidoPowerPoint(receita_total='865 944,77', despesa_total='865 944,77', orcamento_inicial_anterior='858 922,86', entidade='Quinta do Conde', ano=2026, ano_anterior=2025, tipo_documento='Orçamento Inicial', ficheiro_origem='teste.pdf', pagina_fonte=5, animacoes=animacoes, estilo=estilo)
        return [Presentation(BytesIO(e)), Presentation(BytesIO(construir_powerpoint(p)))]

    def test_efeitos_apontam_para_objetos_existentes_e_nao_avancam_slide(self):
        for prs in self.documentos(True) + self.documentos(True, 'classico') + self.documentos(True, 'autarquia'):
            for slide in prs.slides:
                xml = slide._element
                ids = {str(s.shape_id) for s in slide.shapes}
                alvos = [s.get('spid') for s in xml.xpath('.//p:timing//p:spTgt')]
                self.assertTrue(alvos)
                self.assertTrue(set(alvos).issubset(ids))
                tempos = [n.get('id') for n in xml.xpath('.//p:timing//p:cTn')]
                self.assertEqual(len(tempos), len(set(tempos)))
                self.assertTrue(xml.xpath('./p:transition/p:fade'))
                self.assertNotIn('advTm', xml.xpath('./p:transition')[0].attrib)
                self.assertTrue(xml.xpath('.//p:cTn[@nodeType="withEffect"]'))
                self.assertEqual(len(xml.xpath('.//p:animEffect')), len(set(alvos)))
                builds = xml.xpath('.//p:bldLst/*')
                self.assertEqual(len(builds), len(set(alvos)))

    def test_desligar_animacoes_preserva_textos_notas_graficos_e_tabelas(self):
        for ativo, estatico in zip(self.documentos(True), self.documentos(False)):
            self.assertEqual(len(ativo.slides), len(estatico.slides))
            for a, b in zip(ativo.slides, estatico.slides):
                self.assertFalse(b._element.xpath('./p:timing | ./p:transition'))
                self.assertEqual([s.text for s in a.shapes if s.has_text_frame], [s.text for s in b.shapes if s.has_text_frame])
                self.assertEqual(a.notes_slide.notes_text_frame.text, b.notes_slide.notes_text_frame.text)
                self.assertEqual(sum(s.has_chart for s in a.shapes), sum(s.has_chart for s in b.shapes))
                self.assertEqual(sum(s.has_table for s in a.shapes), sum(s.has_table for s in b.shapes))
                for ca, cb in zip([s.chart for s in a.shapes if s.has_chart], [s.chart for s in b.shapes if s.has_chart]):
                    self.assertEqual([list(s.values) for s in ca.series], [list(s.values) for s in cb.series])
                    self.assertEqual(ca.value_axis.minimum_scale, 0)


if __name__ == '__main__': unittest.main()
