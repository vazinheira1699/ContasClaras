"""Verifica integridade das animações e preservação do conteúdo editável."""
import unittest
from io import BytesIO

from pptx import Presentation

from main import (app, construir_powerpoint, PedidoPowerPoint, converter_montante, formatar_decimal)
from test_execucao_categorias import pedido_resumo, grupo
from execucao_categorias import PedidoApresentacaoExecucao
from execucao_powerpoint import construir_powerpoint_execucao


class TestEstiloPowerPoint(unittest.TestCase):
    def documentos(self, animacoes):
        v = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
        p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), receitas=grupo('receitas'), despesas=grupo('despesas'), confirmado=True, animacoes=animacoes)
        e = construir_powerpoint_execucao(p, converter_montante, formatar_decimal, v)
        p = PedidoPowerPoint(receita_total='865 944,77', despesa_total='865 944,77', orcamento_inicial_anterior='858 922,86', entidade='Quinta do Conde', ano=2026, ano_anterior=2025, tipo_documento='Orçamento Inicial', ficheiro_origem='teste.pdf', pagina_fonte=5, animacoes=animacoes)
        return [Presentation(BytesIO(e)), Presentation(BytesIO(construir_powerpoint(p)))]

    def test_efeitos_apontam_para_objetos_existentes_e_nao_avancam_slide(self):
        for prs in self.documentos(True):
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
