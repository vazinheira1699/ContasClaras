"""Estilos da apresentação: Neutro (predefinido), Cores da autarquia e Clássico.

O estilo muda apenas a aparência: textos, notas, valores de gráficos e tabelas
têm de ser iguais em todos. As cores da autarquia vêm do logótipo do próprio PDF.
"""
import asyncio
import json
import unittest
from io import BytesIO

import pymupdf
from fastapi import HTTPException
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches

from execucao_categorias import PedidoApresentacaoExecucao
from execucao_powerpoint import construir_powerpoint_execucao
from identidade_visual import extrair_identidade
from main import PedidoPowerPoint, app, construir_powerpoint, converter_montante, formatar_decimal
from temas import (EstiloApresentacao, contraste, criar_tema, ler_estilo, tema_autarquia,
                   tema_neutro)
from test_execucao import post
from test_execucao_categorias import grupo, pedido_resumo

VALIDAR = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')


def logotipo(cores=((30, 80, 170), (240, 200, 20)), alfa=False):
    """Brasão sintético: escudo de duas cores sobre fundo branco (ou transparente)."""
    im = Image.new('RGBA' if alfa else 'RGB', (220, 260), (255, 255, 255, 0) if alfa else 'white')
    d = ImageDraw.Draw(im)
    d.rectangle((30, 20, 190, 240), outline=(60, 60, 60), width=6)
    d.rectangle((40, 30, 180, 150), fill=cores[0])
    d.rectangle((40, 150, 180, 230), fill=cores[1])
    d.ellipse((90, 70, 130, 110), fill=(255, 255, 255))
    saida = BytesIO(); im.save(saida, format='PNG'); return saida.getvalue()


def pdf_com_logotipo(png=None, foto=False, paginas=3):
    with pymupdf.open() as doc:
        for n in range(paginas):
            p = doc.new_page()
            p.insert_text((90, 50), 'Freguesia de Exemplo', fontsize=11)
            if png:
                rect = pymupdf.Rect(30, 330, 130, 450) if n == 0 else pymupdf.Rect(30, 20, 60, 56)
                p.insert_image(rect, stream=png)
            if foto and n == 1:
                # Fotografia grande a meio da página: não é um logótipo.
                p.insert_image(pymupdf.Rect(50, 300, 550, 700), stream=logotipo(((200, 30, 30), (20, 150, 60))))
        return doc.tobytes()


def textos(prs):
    return [[s.text for s in sl.shapes if s.has_text_frame and s.text.strip()] for sl in prs.slides]


class TestTemas(unittest.TestCase):
    def test_estilo_predefinido_e_validacao(self):
        self.assertEqual(ler_estilo(None).tema, 'neutro')
        self.assertEqual(ler_estilo({'tema': 'autarquia', 'cores': ['#1f5aa6']}).cores, ['1F5AA6'])
        for invalido in [{'tema': 'rosa'}, {'tema': 'autarquia', 'cores': ['azul']},
                         {'tema': 'autarquia', 'cores': ['#000000'] * 4}, {'tema': 'neutro', 'extra': 1}, 'neutro']:
            with self.assertRaises(HTTPException) as e:
                ler_estilo(invalido)
            self.assertEqual(e.exception.status_code, 400)

    def test_paleta_da_autarquia_e_legivel_e_sobria(self):
        for cores in (['E21C2D', 'FAE109', '426E36'], ['1F5AA6'], ['FAE109'], ['8BC34A', 'FFFFFF']):
            t = tema_autarquia(cores)
            self.assertGreaterEqual(contraste(t.cabecalho_tabela, t.cabecalho_texto), 4.5, cores)
            for cor in (t.destaque, t.numeros, t.receita, t.despesa, t.saldo):
                self.assertGreaterEqual(contraste(cor, t.painel), 4.5, (cores, cor))
            self.assertEqual(len(t.series), 6)
        # Com vermelho como cor principal, os montantes não ficam a vermelho.
        self.assertEqual(tema_autarquia(['E21C2D']).numeros, '2A2F36')
        # Sem cores cromáticas, a paleta é a neutra (mas o logótipo mantém-se).
        t = tema_autarquia(['FFFFFF', '777777'], b'png')
        self.assertEqual((t.primaria, t.logotipo), (tema_neutro().primaria, b'png'))

    def test_cores_indicadas_prevalecem_sobre_as_do_pdf(self):
        identidade = {'cores': [{'hex': '#1F5AA6', 'proporcao': .3}], 'logotipo_png': b'png'}
        self.assertEqual(criar_tema({'tema': 'autarquia'}, identidade).primaria, tema_autarquia(['1F5AA6']).primaria)
        t = criar_tema({'tema': 'autarquia', 'cores': ['#2E7D32'], 'logotipo': False}, identidade)
        self.assertEqual(t.primaria, tema_autarquia(['2E7D32']).primaria)
        self.assertIsNone(t.logotipo)
        self.assertEqual(criar_tema({'tema': 'classico'}).id, 'classico')


class TestIdentidadeVisual(unittest.TestCase):
    def test_logotipo_repetido_no_cabecalho_da_cores_por_ordem(self):
        r = extrair_identidade(pdf_com_logotipo(logotipo(), foto=True))
        self.assertTrue(r['encontrado'])
        self.assertEqual(r['pagina'], 1)
        hexes = [c['hex'] for c in r['cores']]
        self.assertEqual(len(hexes), 2, hexes)
        azul, amarelo = (tuple(int(h[i:i+2], 16) for i in (1, 3, 5)) for h in hexes)
        self.assertGreater(azul[2], azul[0]); self.assertGreater(amarelo[0], amarelo[2])
        # A fotografia grande da página 2 não é usada.
        self.assertFalse(any(int(h[1:3], 16) > 150 and int(h[5:7], 16) < 80 and int(h[3:5], 16) < 80 for h in hexes))
        Image.open(BytesIO(r['logotipo_png'])).verify()

    def test_transparencia_monocromatico_e_sem_imagens(self):
        r = extrair_identidade(pdf_com_logotipo(logotipo(alfa=True)))
        self.assertTrue(r['encontrado']); self.assertTrue(r['cores'])
        r = extrair_identidade(pdf_com_logotipo(logotipo(((40, 40, 40), (150, 150, 150)))))
        self.assertTrue(r['encontrado']); self.assertEqual(r['cores'], [])
        r = extrair_identidade(pdf_com_logotipo(None))
        self.assertFalse(r['encontrado']); self.assertIsNone(r['logotipo_png'])
        with self.assertRaises(HTTPException):
            extrair_identidade(b'%PDF-1.4 incompleto')

    def test_rota_devolve_miniatura_e_cores(self):
        b = pdf_com_logotipo(logotipo())
        r = asyncio.run(post('/identidade-visual', files={'ficheiro': ('exemplo.pdf', b, 'application/pdf')}))
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertTrue(d['logotipo'].startswith('data:image/png;base64,'))
        self.assertEqual(len(d['pdf_sha256']), 64)
        self.assertNotIn('logotipo_png', d)
        r = asyncio.run(post('/identidade-visual', files={'ficheiro': ('exemplo.txt', b'x', 'text/plain')}))
        self.assertEqual(r.status_code, 400)


class TestApresentacoesPorEstilo(unittest.TestCase):
    def gerar(self, estilo, tema=None):
        e = EstiloApresentacao(**estilo) if estilo else None
        p = PedidoApresentacaoExecucao(**pedido_resumo().model_dump(), receitas=grupo('receitas'), despesas=grupo('despesas'),
                                       confirmado=True, animacoes=True, estilo=e)
        execucao = Presentation(BytesIO(construir_powerpoint_execucao(p, converter_montante, formatar_decimal, VALIDAR, tema)))
        p = PedidoPowerPoint(receita_total='865 944,77', despesa_total='865 944,77', orcamento_inicial_anterior='858 922,86',
                             entidade='Quinta do Conde', ano=2026, ano_anterior=2025, tipo_documento='Orçamento Inicial',
                             ficheiro_origem='teste.pdf', pagina_fonte=5, animacoes=True, estilo=e)
        return [execucao, Presentation(BytesIO(construir_powerpoint(p)))]

    def test_conteudo_igual_em_todos_os_estilos(self):
        base = self.gerar({'tema': 'classico'})
        for estilo in (None, {'tema': 'neutro'}, {'tema': 'autarquia', 'cores': ['#1F5AA6', '#F2C200']}):
            for a, b in zip(base, self.gerar(estilo)):
                self.assertEqual(textos(a), textos(b))
                self.assertEqual([s.notes_slide.notes_text_frame.text for s in a.slides], [s.notes_slide.notes_text_frame.text for s in b.slides])
                for sa, sb in zip(a.slides, b.slides):
                    ga = [list(s.values) for sh in sa.shapes if sh.has_chart for s in sh.chart.series]
                    gb = [list(s.values) for sh in sb.shapes if sh.has_chart for s in sh.chart.series]
                    self.assertEqual(ga, gb)
                    ta = [[c.text for r in sh.table.rows for c in r.cells] for sh in sa.shapes if sh.has_table]
                    tb = [[c.text for r in sh.table.rows for c in r.cells] for sh in sb.shapes if sh.has_table]
                    self.assertEqual(ta, tb)

    def test_neutro_predefinido_sem_imagens_da_referencia(self):
        for prs in self.gerar(None):
            nomes = [sh.name for sl in prs.slides for sh in sl.shapes]
            self.assertFalse(any(n.startswith('cc-fundo-') for n in nomes))
            self.assertIn('cc-capa-bloco', nomes); self.assertIn('cc-faixa-1', nomes)
            self.assertEqual(str(prs.slides[1].background.fill.fore_color.rgb), 'FFFFFF')
            for sl in prs.slides:
                for sh in sl.shapes:
                    self.assertGreaterEqual(sh.left, 0); self.assertGreaterEqual(sh.top, 0)
                    self.assertLessEqual(sh.left+sh.width, prs.slide_width+Inches(.01))
                    self.assertLessEqual(sh.top+sh.height, prs.slide_height+Inches(.01))
                    if sh.has_text_frame and sh.text.strip():
                        self.assertTrue(all(p.font.name == 'Arial' for p in sh.text_frame.paragraphs))
                    if sh.name == 'cc-painel':
                        self.assertEqual(str(sh.fill.fore_color.rgb), tema_neutro().painel)
                        self.assertFalse(sh._element.xpath('./p:style'))

    def test_logotipo_na_capa_apenas_com_cores_da_autarquia(self):
        identidade = extrair_identidade(pdf_com_logotipo(logotipo()))
        tema = criar_tema({'tema': 'autarquia'}, identidade)
        execucao = self.gerar({'tema': 'autarquia'}, tema)[0]
        capa = [sh.name for sh in execucao.slides[0].shapes]
        self.assertIn('cc-capa-logotipo', capa)
        cabecalho = next(sh for sl in execucao.slides for sh in sl.shapes if sh.has_table).table.cell(0, 0)
        self.assertEqual(str(cabecalho.fill.fore_color.rgb), tema.cabecalho_tabela)
        self.assertNotIn('cc-capa-logotipo', [sh.name for sh in self.gerar({'tema': 'neutro'})[0].slides[0].shapes])
        self.assertNotIn('cc-capa-logotipo', [sh.name for sh in self.gerar({'tema': 'autarquia', 'cores': ['#1F5AA6']})[0].slides[0].shapes])

    def test_classico_conserva_bordas_da_referencia(self):
        for prs in self.gerar({'tema': 'classico'}):
            nomes = [sh.name for sl in prs.slides for sh in sl.shapes]
            self.assertNotIn('cc-painel', nomes)
            self.assertIn('cc-fundo-painel-topo', nomes)
            self.assertNotIn('cc-faixa-1', nomes)


class TestRotasComEstilo(unittest.TestCase):
    def test_exportacao_automatica_aceita_estilo_e_le_logotipo_do_pdf(self):
        from leitura_pdf import CACHE
        from test_orcamento_automatico import documento, pdf
        CACHE.clear()
        texto = pdf(documento())
        with pymupdf.open(stream=texto, filetype='pdf') as doc:
            doc[0].insert_image(pymupdf.Rect(400, 15, 440, 60), stream=logotipo())
            b = doc.tobytes()
        args = {'ficheiro': ('exemplo.pdf', b, 'application/pdf')}
        a = asyncio.run(post('/preparar-orcamento-automatico', files=args)).json()
        self.assertTrue(a['preparado'], a['pendencias'])
        revisao = {'assinatura': a['assinatura'], 'confirmado': True, 'decisoes': [], 'animacoes': False,
                   'estilo': {'tema': 'autarquia'}}
        r = asyncio.run(post('/gerar-orcamento-automatico', files=args, data={'revisao': json.dumps(revisao)}))
        self.assertEqual(r.status_code, 200, r.text if r.status_code != 200 else '')
        capa = Presentation(BytesIO(r.content)).slides[0]
        self.assertIn('cc-capa-logotipo', [sh.name for sh in capa.shapes])
        revisao['estilo'] = {'tema': 'autarquia', 'cores': ['vermelho']}
        r = asyncio.run(post('/gerar-orcamento-automatico', files=args, data={'revisao': json.dumps(revisao)}))
        self.assertEqual(r.status_code, 400)
        revisao['estilo'] = {'tema': 'classico'}
        r = asyncio.run(post('/gerar-orcamento-automatico', files=args, data={'revisao': json.dumps(revisao)}))
        self.assertIn('cc-fundo-capa-topo', [sh.name for sh in Presentation(BytesIO(r.content)).slides[0].shapes])


if __name__ == '__main__':
    unittest.main()
