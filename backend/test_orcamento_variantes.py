"""Variantes de apresentação das mesmas colunas, sem dados privados em produção."""
import hashlib
import unittest
from io import BytesIO
from pathlib import Path

import pymupdf
from pptx import Presentation

from identificacao import identificar_documento
from orcamento_automatico import analisar_orcamento
from orcamento_automatico_ppt import construir_apresentacao


def atualizar(documento):
    documento['identificacao'] = identificar_documento(documento['paginas'])
    return documento


def exemplo_inline(deslocamento=0):
    paginas = [{'pagina': i + 1, 'texto': 'Separador', 'metodo_leitura': 'texto'} for i in range(deslocamento)]
    for tipo, codigos in [('Receita', ['01', '04', '05']), ('Despesa', ['01', '02', '03'])]:
        texto = (f'Análise Orçamento Inicial de {tipo} 2027\nFreguesia de Exemplo\n'
                 f'Código Descrição Previsto % {tipo} Total\n'
                 f'{codigos[0]}00000000 Capítulo principal 100,00 66,67%\n'
                 f'{codigos[1]}00000000 Outro capítulo 50,00 33,33%\n'
                 f'{codigos[2]}00000000 Capítulo sem dotação 0,00 0,00%\n'
                 f'Total das {tipo}s 150,00 100%')
        paginas.append({'pagina': len(paginas) + 1, 'texto': texto, 'metodo_leitura': 'ocr'})
    return atualizar({'ficheiro': 'orcamento.pdf', 'pdf_sha256': 'a' * 64,
                      'paginas': paginas, 'total_paginas': len(paginas)})


class TestOrcamentoVariantes(unittest.TestCase):
    def test_freguesia_inline_preserva_colunas_zeros_fontes_e_paginas_deslocadas(self):
        d = exemplo_inline(deslocamento=3)
        a = analisar_orcamento(d)
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(a['ano'], 2027)
        self.assertIsNone(a['comparacao'])
        for tipo, pagina in [('receitas', 4), ('despesas', 5)]:
            g = a['grupos'][tipo]
            self.assertEqual(g['paginas'], [pagina])
            self.assertEqual(g['total']['valor'], '150,00')
            self.assertEqual(len(g['rubricas']), 3)
            self.assertEqual(g['rubricas'][-1]['valor'], '0,00')
            for linha in [g['total'], *g['rubricas']]:
                self.assertIn(linha['fonte']['excerto'], d['paginas'][pagina - 1]['texto'])
        prs = Presentation(BytesIO(construir_apresentacao(a, False)))
        self.assertEqual(sum(sh.has_table for sl in prs.slides for sh in sl.shapes), 2)

    def test_inline_recusa_colunas_em_falta_adicionais_ou_ordem_ambigua(self):
        casos = [
            ('Código Descrição Previsto % Receita Total', 'Código Descrição % Receita Total Previsto'),
            ('Capítulo principal 100,00 66,67%', 'Capítulo principal 50,00 100,00 66,67%'),
            ('Capítulo principal 100,00 66,67%', 'Capítulo principal 100,00'),
            ('Total das Receitas 150,00 100%', 'Total das Receitas 150,00 50%'),
            ('Total das Receitas 150,00 100%', 'Total das Receitas 150,00 0,00 100%'),
            ('0400000000 Outro capítulo 50,00 33,33%', '0400000000 Outro capítulo 49,00 33,33%'),
            ('0500000000', 'O500000000'),
            ('0500000000', '0400000000'),
            ('0500000000', '0501010000'),
        ]
        for origem, destino in casos:
            with self.subTest(origem=origem, destino=destino):
                d = exemplo_inline()
                d['paginas'][0]['texto'] = d['paginas'][0]['texto'].replace(origem, destino)
                self.assertFalse(analisar_orcamento(atualizar(d))['preparado'])

    def test_orcamentos_privados_de_tres_anos_mantem_valores_e_comparacoes(self):
        pasta = Path(__file__).resolve().parents[1] / 'documentos-teste'
        esperados = {
            2024: ('1 507 579,88', '1 327 918,02', '13,53', 8),
            2025: ('1 620 381,12', '1 507 579,88', '7,48', 8),
            2026: ('1 680 680,11', '1 620 381,12', '3,72', 7),
        }
        encontrados = 0
        for ano, (total, anterior, variacao, quantidade) in esperados.items():
            f = pasta / f'Orcamento Inicial {ano}.pdf'
            if not f.is_file():
                continue
            encontrados += 1
            with self.subTest(ano=ano), pymupdf.open(f) as pdf:
                paginas = [{'pagina': i + 1, 'texto': p.get_text(), 'metodo_leitura': 'texto'} for i, p in enumerate(pdf)]
                d = atualizar({'ficheiro': f.name, 'pdf_sha256': hashlib.sha256(f.read_bytes()).hexdigest(),
                               'paginas': paginas, 'total_paginas': len(paginas)})
                a = analisar_orcamento(d)
                self.assertTrue(a['preparado'], a['pendencias'])
                self.assertEqual(a['ano'], ano)
                self.assertEqual(a['grupos']['receitas']['total']['valor'], total)
                self.assertEqual(a['grupos']['despesas']['total']['valor'], total)
                self.assertEqual(len(a['grupos']['receitas']['rubricas']), quantidade)
                self.assertEqual(len(a['grupos']['despesas']['rubricas']), 6)
                self.assertEqual(a['comparacao']['ano_anterior'], ano - 1)
                self.assertEqual(a['comparacao']['anterior'], anterior)
                self.assertEqual(a['comparacao']['variacao'], variacao)
                self.assertTrue(any(x['codigo'] == 'rotulo_total_despesas' for x in a['alertas']))
                self.assertFalse(any(x['bloqueia'] for x in a['alertas']))
                for g in a['grupos'].values():
                    for linha in [g['total'], *g['rubricas']]:
                        self.assertIn(linha['fonte']['excerto'], paginas[linha['fonte']['pagina'] - 1]['texto'])
        if not encontrados:
            self.skipTest('PDFs privados indisponíveis')


if __name__ == '__main__':
    unittest.main()
