"""Testar a página física, o conteúdo renderizado e os limites da pré-visualização."""
import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from test_execucao import post
from pdf_visualizacao import LADO_MAXIMO


def pdf_teste(protegido=False):
    with pymupdf.open() as d:
        for largura, altura, cor in [(200,400,(1,0,0)), (400,200,(0,0,1))]:
            p = d.new_page(width=largura, height=altura)
            p.draw_rect(p.rect, fill=cor, color=cor)
        return d.tobytes(**({'encryption': pymupdf.PDF_ENCRYPT_AES_256, 'owner_pw': 'dono-teste', 'user_pw': 'teste-local'} if protegido else {}))


def previsualizar(conteudo, pagina=1, nome='teste.pdf'):
    return asyncio.run(post(f'/previsualizar-pagina?pagina={pagina}', files={'ficheiro': (nome, conteudo, 'application/pdf')}))


class TestPdfVisualizacao(unittest.TestCase):
    def test_imagem_corresponde_a_pagina_fisica_e_nao_usa_cache(self):
        pdf = pdf_teste()
        for n, cor in [(1,(255,0,0)), (2,(0,0,255))]:
            r = previsualizar(pdf, n)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers['content-type'], 'image/png')
            self.assertEqual(r.headers['x-pagina-pdf'], str(n))
            self.assertEqual(r.headers['cache-control'], 'no-store')
            pix = pymupdf.Pixmap(r.content)
            self.assertEqual(pix.pixel(pix.width//2, pix.height//2), cor)
            self.assertEqual(pix.width > pix.height, n == 2)

    def test_pdf_invalido_protegido_vazio_extensao_e_paginas_invalidas(self):
        for conteudo, n, nome, codigo in [(b'',1,'teste.pdf',400), (b'invalido',1,'teste.pdf',400),
                (pdf_teste(True),1,'teste.pdf',400), (pdf_teste(),3,'teste.pdf',400),
                (pdf_teste(),0,'teste.pdf',422), (pdf_teste(),1,'teste.txt',400)]:
            with self.subTest(pagina=n, nome=nome, codigo=codigo):
                self.assertEqual(previsualizar(conteudo,n,nome).status_code, codigo)
        with patch('pdf_visualizacao.LIMITE_BYTES', 10):
            self.assertEqual(previsualizar(b'x'*11).status_code, 413)

    def test_pagina_sem_texto_renderiza_e_dimensoes_enormes_sao_limitadas(self):
        with pymupdf.open() as d:
            d.new_page(width=10000, height=10000)
            pdf = d.tobytes()
        r = previsualizar(pdf)
        self.assertEqual(r.status_code, 200)
        pix = pymupdf.Pixmap(r.content)
        self.assertLessEqual(max(pix.width,pix.height), LADO_MAXIMO+1)
        self.assertEqual(pix.pixel(10,10), (255,255,255))

    def test_rotacao_da_pagina_e_preservada(self):
        with pymupdf.open(stream=pdf_teste(), filetype='pdf') as d:
            d[0].set_rotation(90)
            r = previsualizar(d.tobytes())
        self.assertEqual(r.status_code, 200)
        pix = pymupdf.Pixmap(r.content)
        self.assertGreater(pix.width, pix.height)

    def test_pdfs_reais_portrait_e_mapas_landscape(self):
        pasta = Path(__file__).resolve().parents[1]/'documentos-teste'
        ficheiros = [p for p in pasta.glob('*.pdf') if p.name.startswith('RF 31-08-2026') or 'Inicial' in p.name]
        if not ficheiros: self.skipTest('PDFs privados de referência indisponíveis')
        for p in ficheiros:
            for n in ([2,19] if p.name.startswith('RF') else [5,8]):
                with self.subTest(documento=p.name, pagina=n):
                    r = previsualizar(p.read_bytes(), n, p.name)
                    self.assertEqual(r.status_code, 200)
                    pix = pymupdf.Pixmap(r.content)
                    self.assertGreater(min(pix.width,pix.height), 100)
                    self.assertLessEqual(max(pix.width,pix.height), LADO_MAXIMO+1)


if __name__ == '__main__': unittest.main()
