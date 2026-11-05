import unittest

from main import ExtracaoRubricas, excluir_totais_das_rubricas


class TestRubricasOrcamento(unittest.TestCase):
    def test_exclui_so_totais_rotulados_na_pagina_e_mantem_zero(self):
        r = ExtracaoRubricas.model_validate({'ano':2026, 'evidencia_ano':'2026', 'rubricas':[
            {'designacao':'Impostos diretos','valor':'100,00'},
            {'designacao':'Ativos financeiros','valor':'0,00'},
            {'designacao':'TOTAL RECEITAS CORRENTES','valor':'100,00'},
            {'designacao':'TOTAL GERAL','valor':'100,00'}], 'observacoes':[]})
        excluir_totais_das_rubricas(r,'TOTAL RECEITAS CORRENTES\n100\nTOTAL GERAL\n100')
        self.assertEqual([x.designacao for x in r.rubricas],['Impostos diretos','Ativos financeiros'])
        self.assertEqual(r.rubricas[1].valor,'0,00')
        self.assertIn('TOTAL GERAL',r.observacoes[0])

    def test_nao_adivinha_total_ausente_da_fonte_ou_remove_nomes_semelhantes(self):
        r = ExtracaoRubricas.model_validate({'ano':2026, 'evidencia_ano':'2026', 'rubricas':[
            {'designacao':'Total não publicado','valor':'100,00'},
            {'designacao':'Totalidade dos serviços','valor':'10,00'},
            {'designacao':'Outras receitas correntes','valor':'20,00'}], 'observacoes':[]})
        excluir_totais_das_rubricas(r,'Totalidade dos serviços\nOutras receitas correntes')
        self.assertEqual(len(r.rubricas),3)
        self.assertEqual(r.observacoes,[])

    def test_total_na_mesma_linha_dos_valores_ocr_exige_restante_numerico(self):
        r = ExtracaoRubricas.model_validate({'ano':2026,'evidencia_ano':'2026','rubricas':[
            {'designacao':'TOTAL GERAL','valor':'150'},
            {'designacao':'Total da receita','valor':'150'}],'observacoes':[]})
        excluir_totais_das_rubricas(r,'TOTAL GERAL 150 100%\nTotal da receita de outro quadro 150')
        self.assertEqual([x.designacao for x in r.rubricas],['Total da receita'])
