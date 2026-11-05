"""OCR sem IA; proveniência, limpeza de erros e leitura pelos fluxos existentes."""
import asyncio
import hashlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException

from pdf_ocr import (OCUPADO, configuracao, criar_copia, estado_ocr,
                     ler_metadados_ocr, selecionar_paginas)
from test_execucao import post


def documento_teste(protegido=False):
    with pymupdf.open() as d, pymupdf.open() as imagem:
        d.new_page(width=350, height=200).insert_text((20,40), 'Pagina original 1 - 2026', fontsize=16)
        p = imagem.new_page(width=600, height=350)
        for y, texto in [(50, 'Orcamento Inicial 2026'), (110, 'Receita prevista'), (160, '123 456,78'), (220, 'Despesa prevista'), (270, '123 456,78')]:
            p.insert_text((30,y), texto, fontsize=23)
        p = d.new_page(width=600, height=350)
        p.insert_image(p.rect, stream=imagem[0].get_pixmap(matrix=pymupdf.Matrix(2,2)).tobytes('png'))
        # Texto parcial: OCR deve reconhecer a tabela inteira sem duplicar cabeçalhos.
        p.insert_text((20,330), 'Referencia 2026', fontsize=12)
        p.set_rotation(90)
        d.new_page(width=350, height=200).insert_text((20,40), 'Pagina original 3', fontsize=16)
        return d.tobytes(**({'encryption': pymupdf.PDF_ENCRYPT_AES_256, 'owner_pw': 'dono', 'user_pw': 'teste'} if protegido else {}))


def reconhecer(pdf, paginas='2', nome='teste.pdf'):
    return asyncio.run(post('/criar-pdf-ocr', files={'ficheiro': (nome, pdf, 'application/pdf')}, data={'paginas': paginas}))


class TestPdfOcr(unittest.TestCase):
    def test_selecao_limitada_sem_adivinhar_paginas(self):
        self.assertEqual(selecionar_paginas('21,16,33-34,16',188), [16,21,33,34])
        for s in ['', '1,', '1.5', '2;3', '0', '-1', '189', '3-2', '1-9', '1-8,10', '1'*121]:
            with self.subTest(selecao=s), self.assertRaises(HTTPException): selecionar_paginas(s,188)

    def test_dependencia_ausente_e_idioma_portugues_obrigatorio(self):
        with patch('pdf_ocr.shutil.which', return_value=None):
            self.assertFalse(estado_ocr()['disponivel'])
            self.assertIn('Tesseract', estado_ocr()['motivo'])
        with patch('pdf_ocr.subprocess.run', return_value=subprocess.CompletedProcess([],0,'Available:\neng\nosd\n','')):
            self.assertFalse(estado_ocr()['disponivel'])
            self.assertIn('por.traineddata', estado_ocr()['motivo'])

    def test_limites_erros_e_uma_operacao_de_cada_vez(self):
        for conteudo, selecao, nome, status in [(b'', '1','x.pdf',400), (b'nao pdf','1','x.pdf',400),
                (documento_teste(True),'1','x.pdf',400), (documento_teste(),'4','x.pdf',400),
                (documento_teste(),'1','x.xlsx',400)]:
            with self.subTest(status=status): self.assertEqual(reconhecer(conteudo,selecao,nome).status_code,status)
        with patch('pdf_ocr.LIMITE_BYTES',10): self.assertEqual(reconhecer(b'x'*11).status_code,413)
        OCUPADO.acquire()
        try: self.assertEqual(reconhecer(documento_teste()).status_code,429)
        finally: OCUPADO.release()

    def test_timeout_limpa_temporarios_e_liberta_operacao(self):
        pastas = []
        def falhar(args, **kwargs):
            pastas.append(Path(args[1]).parent)
            raise subprocess.TimeoutExpired(args, 60)
        with patch('pdf_ocr.configuracao', return_value=['tesseract']), patch('pdf_ocr.subprocess.run', side_effect=falhar):
            self.assertEqual(reconhecer(documento_teste()).status_code,504)
        self.assertTrue(pastas)
        self.assertTrue(all(not p.exists() for p in pastas))
        self.assertTrue(OCUPADO.acquire(blocking=False))
        OCUPADO.release()

    def test_sucesso_sem_pdf_nao_reutiliza_uma_pagina_anterior(self):
        with patch('pdf_ocr.configuracao', return_value=['tesseract']), patch('pdf_ocr.subprocess.run', return_value=subprocess.CompletedProcess([],0)):
            self.assertEqual(reconhecer(documento_teste()).status_code,422)

    def test_metadados_malformados_nao_sao_prova(self):
        with pymupdf.open(stream=documento_teste(),filetype='pdf') as d:
            for texto in ['{}', 'contasclaras-ocr:null', 'contasclaras-ocr:[]', 'contasclaras-ocr:{"paginas":true}']:
                d.set_metadata({'keywords': texto})
                self.assertIsNone(ler_metadados_ocr(d))

    def test_ocr_real_preserva_paginas_rotacao_originais_e_hash_proprio(self):
        try: configuracao()
        except HTTPException: self.skipTest('Tesseract com idioma português indisponível')
        original = documento_teste()
        # Primeiro conferir caracteres sem rotação; depois a orientação visual.
        with pymupdf.open(stream=original,filetype='pdf') as d:
            d[1].set_rotation(0)
            original = d.tobytes()
        r = reconhecer(original)
        self.assertEqual(r.status_code,200,r.text[:100] if r.status_code != 200 else '')
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertNotEqual(hashlib.sha256(original).digest(),hashlib.sha256(r.content).digest())
        with pymupdf.open(stream=original,filetype='pdf') as antes, pymupdf.open(stream=r.content,filetype='pdf') as depois:
            self.assertEqual(len(depois),3)
            self.assertEqual(depois[1].rect,antes[1].rect)
            self.assertEqual(ler_metadados_ocr(depois)['paginas'],[2])
            self.assertEqual(ler_metadados_ocr(depois)['origem_sha256'],hashlib.sha256(original).hexdigest())
            self.assertIn('123 456,78',depois[1].get_text())
            for i in [0,2]:
                self.assertEqual(antes[i].get_text(),depois[i].get_text())
                self.assertEqual(antes[i].get_pixmap().samples,depois[i].get_pixmap().samples)
            self.assertEqual(depois[1].get_text().count('Referencia'),1)
        leitura = asyncio.run(post('/ler-pdf',files={'ficheiro':('teste-ocr.pdf',r.content,'application/pdf')}))
        self.assertEqual(leitura.status_code,200)
        self.assertEqual(leitura.json()['ocr']['paginas'],[2])
        self.assertIn('123 456,78',leitura.json()['paginas'][1]['texto'])
        leitura_original = asyncio.run(post('/ler-pdf',files={'ficheiro':('teste.pdf',original,'application/pdf')})).json()
        self.assertIsNone(leitura_original['ocr'])
        self.assertIn('123 456,78',leitura_original['paginas'][1]['texto'])
        self.assertEqual(leitura_original['leitura']['paginas_ocr'],[2])
        with pymupdf.open(stream=original,filetype='pdf') as d:
            self.assertNotIn('123 456,78',d[1].get_text())
        # Uma segunda passagem acrescenta páginas, mantendo a proveniência.
        cumulativa, _ = criar_copia(r.content,'1')
        with pymupdf.open(stream=cumulativa,filetype='pdf') as d:
            self.assertEqual(ler_metadados_ocr(d)['paginas'],[1,2])
            self.assertEqual(ler_metadados_ocr(d)['origem_sha256'],hashlib.sha256(original).hexdigest())
        rodada = reconhecer(documento_teste())
        self.assertEqual(rodada.status_code,200)
        with pymupdf.open(stream=documento_teste(),filetype='pdf') as antes, pymupdf.open(stream=rodada.content,filetype='pdf') as depois:
            self.assertEqual(antes[1].rect,depois[1].rect)
            self.assertIn('123 456,78',depois[1].get_text())


if __name__ == '__main__': unittest.main()
