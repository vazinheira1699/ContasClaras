"""Exportação manual do novo âmbito exige o PDF e fontes atuais."""
import asyncio
import copy
import hashlib
import json
import unittest
from io import BytesIO

from pptx import Presentation

from leitura_pdf import CACHE
from test_execucao import PAGINAS, post, resumo
from test_execucao_automatica import pdf
from test_execucao_variantes import nao_integrado


def preparar(d=None):
    b = pdf(d or nao_integrado(compacto=True))
    ficheiros = {'ficheiro': ('exemplo.pdf', b, 'application/pdf')}
    r = asyncio.run(post('/preparar-execucao-automatica', files=ficheiros))
    if r.status_code != 200:
        raise AssertionError(r.text)
    a = r.json()
    if not a['preparado']:
        raise AssertionError(a['pendencias'])
    pedido = {**a['resumo'], 'receitas': a['categorias']['receitas'], 'despesas': a['categorias']['despesas'],
              'confirmado': True, 'animacoes': False, 'pdf_sha256': a['pdf_sha256'],
              'mapas_solicitados': True, 'mapas': a['conferencia_mapas']['mapas']}
    return b, pedido


def exportar(b, pedido, nome='exemplo.pdf'):
    return asyncio.run(post('/gerar-powerpoint-execucao-com-fonte',
        files={'ficheiro': (nome, b, 'application/pdf')}, data={'revisao': json.dumps(pedido)}))


class TestExecucaoFonte(unittest.TestCase):
    def setUp(self):
        CACHE.clear()

    def test_json_legado_nao_habilita_ambito_novo_com_prova_inventada(self):
        d = resumo()
        d['saldo_integrado_receita'] = False
        d['fonte_saldo_nao_integrado'] = {'pagina': 2, 'excerto': '1600000000 Saldo da Gerência Anterior 0,00 0,00 0,00 100%'}
        for destino, origem in [('receita_prevista_com_saldo', 'receita_prevista'), ('receita_cobrada_com_saldo', 'receita_cobrada')]:
            d['campos'][destino]['valor'] = d['campos'][origem]['valor']
        pedido = {'ficheiro': 'inexistente.pdf', 'paginas': PAGINAS, 'dados': d, 'confirmado': True}
        r = asyncio.run(post('/gerar-powerpoint-execucao', json=pedido))
        self.assertEqual(r.status_code, 422)
        self.assertIn('PDF original', r.json()['detail'])

    def test_pdf_confere_resumo_capitulos_mapas_e_rotulos_do_ambito(self):
        b, pedido = preparar()
        r = exportar(b, pedido)
        self.assertEqual(r.status_code, 200, r.text[:200] if r.status_code != 200 else '')
        prs = Presentation(BytesIO(r.content))
        self.assertEqual(len(prs.slides), 6)
        self.assertEqual(sum(sh.has_table for sl in prs.slides for sh in sl.shapes), 2)
        texto = '\n'.join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
        notas = '\n'.join(sl.notes_slide.notes_text_frame.text for sl in prs.slides)
        self.assertIn('Total previsto publicado sem saldo anterior', texto)
        self.assertIn('Totais de receita publicados sem integração do saldo anterior.', texto)
        self.assertNotIn('incluindo saldo anterior', texto.casefold())
        self.assertNotIn('incluindo saldo anterior', notas.casefold())
        self.assertIn('Prova da rubrica 16 nula', notas)
        self.assertIn('não foi conferido com o mapa', notas)
        self.assertEqual(r.headers['cache-control'], 'no-store')
        pedido['confirmado'] = False
        self.assertEqual(exportar(b, pedido).status_code, 400)

    def test_pdf_nao_aceita_hash_nome_paginas_ou_fontes_falsas(self):
        b, pedido = preparar()
        for caso in ('hash', 'nome', 'pagina', 'prova', 'montante', 'hash_ausente'):
            with self.subTest(caso=caso):
                p = copy.deepcopy(pedido)
                if caso == 'hash': p['pdf_sha256'] = 'b' * 64
                if caso == 'nome': p['ficheiro'] = 'outro.pdf'
                if caso == 'pagina': p['paginas'] = [999]
                if caso == 'prova': p['dados']['fonte_saldo_nao_integrado']['excerto'] = '1600000000 Saldo da Gerência Anterior 0,00 0,00 0,00 100%'
                if caso == 'montante': p['dados']['campos']['receita_cobrada']['valor'] = '999,00'
                if caso == 'hash_ausente': p['pdf_sha256'] = None
                r = exportar(b, p)
                self.assertIn(r.status_code, (400, 409, 422))

    def test_codigos_do_pdf_impedem_omitir_capitulo_zero_com_prova_cliente_vazia(self):
        b, pedido = preparar()
        pedido['receitas']['rubricas'] = [r for r in pedido['receitas']['rubricas'] if r['codigo'] != '0500000000']
        pedido['receitas']['codigos_fonte'] = []
        r = exportar(b, pedido)
        self.assertEqual(r.status_code, 400)
        self.assertIn('códigos', r.json()['detail'])

    def test_mapas_sao_relidos_e_provas_ou_valores_cliente_nao_substituem_pdf(self):
        b, pedido = preparar()
        pedido['mapas']['receitas']['total']['colunas'][0] = '999,00'
        pedido['mapas']['receitas']['total']['fonte']['excerto'] = 'Prova inventada pelo cliente'
        pedido['mapas']['assinatura_resumo'] = 'f' * 64
        r = exportar(b, pedido)
        self.assertEqual(r.status_code, 200, r.text[:200] if r.status_code != 200 else '')
        prs = Presentation(BytesIO(r.content))
        notas = '\n'.join(sl.notes_slide.notes_text_frame.text for sl in prs.slides)
        self.assertNotIn('Prova inventada pelo cliente', notas)
        d = nao_integrado(compacto=True)
        d['paginas'][5]['texto'] = d['paginas'][5]['texto'].replace('500,00', '501,00')
        alterado = pdf(d)
        pedido['pdf_sha256'] = hashlib.sha256(alterado).hexdigest()
        r = exportar(alterado, pedido)
        self.assertEqual(r.status_code, 400)
        self.assertIn('diferenças', r.json()['detail'])

    def test_resumo_sem_mapas_permite_ambito_apos_conferir_pdf_sem_inventar_conferencia(self):
        b, pedido = preparar()
        pedido['receitas'] = None; pedido['despesas'] = None
        pedido['mapas_solicitados'] = False; pedido['mapas'] = None
        r = exportar(b, pedido)
        self.assertEqual(r.status_code, 200)
        prs = Presentation(BytesIO(r.content))
        notas = '\n'.join(sl.notes_slide.notes_text_frame.text for sl in prs.slides)
        self.assertIn('Mapas detalhados não conferidos', notas)
        self.assertNotIn('Totais dos mapas conferidos', notas)

    def test_prova_zero_de_outro_periodo_no_mesmo_pdf_nao_habilita_ambito(self):
        b, pedido = preparar()
        d = nao_integrado(compacto=True)
        d['paginas'][0]['texto'] = d['paginas'][0]['texto'].replace('agosto de 2027', 'agosto de 2026')
        alterado = pdf(d)
        pedido['pdf_sha256'] = hashlib.sha256(alterado).hexdigest()
        # A data e entidade do resumo continuam sustentadas na página do
        # resultado, mas a tabela da rubrica 16 pertence a outro período.
        pedido['dados']['fonte_data'] = {'pagina': 4, 'excerto': 'Situação Financeira - 31 de agosto de 2027'}
        r = exportar(alterado, pedido)
        self.assertEqual(r.status_code, 422)
        self.assertIn('data diferente', r.json()['detail'])


if __name__ == '__main__':
    unittest.main()
