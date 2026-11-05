"""Interpretação automática: texto, imagem, contornos e falhas não silenciosas."""
import asyncio
import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException

from leitura_pdf import (CACHE, LEITURA_LOCK, eventos_leitura, exigir_leitura,
                         guardar_cache, ler_documento, necessita_reconhecimento,
                         obter_cache, reconhecer_texto)
from test_execucao import post
from test_pdf_ocr import documento_teste


def nativo():
    with pymupdf.open() as d:
        d.new_page().insert_text((30,60),'Orcamento Inicial 2027\nReceita 123 456,78',fontsize=20)
        d.new_page()
        return d.tobytes()


class TestLeituraAutomatica(unittest.TestCase):
    def setUp(self):
        CACHE.clear()

    def test_texto_nativo_e_pagina_vazia_nao_chamam_ocr(self):
        pdf = nativo()
        with patch('leitura_pdf.reconhecer_texto',side_effect=AssertionError('OCR desnecessário')):
            r = ler_documento(pdf,'original.pdf')
        self.assertEqual(r['pdf_sha256'],hashlib.sha256(pdf).hexdigest())
        self.assertEqual(r['leitura']['paginas_ocr'],[])
        self.assertEqual(r['leitura']['paginas_vazias'],[2])
        self.assertTrue(r['leitura']['completo'])
        with pymupdf.open(stream=pdf,filetype='pdf') as d:
            self.assertEqual(d[0].get_text(),r['paginas'][0]['texto'])

    def test_imagem_com_cabecalho_nativo_e_detectada_e_reutilizada(self):
        pdf = documento_teste()
        with patch('leitura_pdf.configuracao',return_value=['tesseract']), patch('leitura_pdf.reconhecer_texto',return_value='Receita 123 456,78') as ocr:
            a = ler_documento(pdf,'original.pdf')
            self.assertEqual(ocr.call_count,1)
            a['paginas'][1]['texto'] = 'alteração externa'
            b = ler_documento(pdf,'renomeado.pdf')
            self.assertEqual(ocr.call_count,1)
        self.assertEqual(b['ficheiro'],'renomeado.pdf')
        self.assertEqual(b['leitura']['paginas_ocr'],[2])
        self.assertEqual(b['paginas'][1]['texto'],'Receita 123 456,78')
        with pymupdf.open(stream=pdf,filetype='pdf') as d:
            self.assertNotIn('123 456,78',d[1].get_text())

    def test_erro_ocr_preserva_texto_parcial_mas_impede_uso_financeiro(self):
        with patch('leitura_pdf.configuracao',side_effect=HTTPException(503,'Idioma indisponível')):
            d=ler_documento(documento_teste(),'original.pdf')
            r=asyncio.run(post('/extrair-totais?pagina=2',files={'ficheiro':('original.pdf',documento_teste(),'application/pdf')}))
        self.assertFalse(d['leitura']['completo'])
        self.assertEqual(d['leitura']['paginas_falhadas'],[2])
        self.assertIn('Referencia',d['paginas'][1]['texto'])
        self.assertEqual(r.status_code,422)
        self.assertIn('integralmente',r.json()['detail'])
        self.assertIsNone(obter_cache(hashlib.sha256(documento_teste()).hexdigest()))
        exigir_leitura(d,[1,3])
        with self.assertRaises(HTTPException): exigir_leitura(d,[2])

    def test_progresso_com_paginas_fisicas_e_conclusao_e_stream(self):
        eventos=list(eventos_leitura(nativo(),'texto.pdf'))
        self.assertEqual([e['pagina'] for e in eventos if e['tipo']=='progresso'],[1,2])
        self.assertEqual(eventos[-1]['tipo'],'concluido')
        r=asyncio.run(post('/preparar-pdf',files={'ficheiro':('texto.pdf',nativo(),'application/pdf')}))
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertTrue(r.headers['content-type'].startswith('application/x-ndjson'))
        ultimo=json.loads(r.text.splitlines()[-1])
        self.assertEqual(ultimo['tipo'],'concluido')
        self.assertEqual(ultimo['documento']['total_paginas'],2)

    def test_interromper_iteracao_liberta_a_leitura_e_nao_guarda_resultado_parcial(self):
        pdf=nativo();it=eventos_leitura(pdf,'texto.pdf')
        self.assertEqual(next(it)['tipo'],'progresso')
        it.close()
        self.assertTrue(LEITURA_LOCK.acquire(blocking=False))
        LEITURA_LOCK.release()
        self.assertIsNone(obter_cache(hashlib.sha256(pdf).hexdigest()))

    def test_sem_texto_reconhecido_nao_e_sucesso_e_timeout_elimina_temporarios(self):
        with patch('leitura_pdf.configuracao',return_value=['tesseract']),patch('leitura_pdf.reconhecer_texto',return_value=''):
            self.assertFalse(ler_documento(documento_teste(),'vazio.pdf')['leitura']['completo'])
        pastas=[]
        def falhar(args,**kwargs):
            pastas.append(Path(args[1]).parent)
            raise subprocess.TimeoutExpired(args,60)
        with pymupdf.open(stream=documento_teste(),filetype='pdf') as d,patch('leitura_pdf.subprocess.run',side_effect=falhar):
            with self.assertRaises(HTTPException): reconhecer_texto(d[1],['tesseract'])
        self.assertTrue(pastas)
        self.assertTrue(all(not p.exists() for p in pastas))

    def test_cache_expira_e_tem_limite_de_documentos(self):
        d=ler_documento(nativo(),'a.pdf')
        CACHE.clear()
        for n in range(4):guardar_cache(str(n),d)
        self.assertEqual(len(CACHE),3)
        self.assertIsNone(obter_cache('0'))
        with patch('leitura_pdf.time.monotonic',return_value=10**12):
            self.assertIsNone(obter_cache('3'))

    def test_limites_ficheiro_protegido_e_fluxo_erro_de_concorrencia(self):
        for pdf,nome,status in [(b'','x.pdf',400),(b'nao pdf','x.pdf',400),(documento_teste(True),'x.pdf',400),(nativo(),'x.xlsx',400)]:
            self.assertEqual(asyncio.run(post('/preparar-pdf',files={'ficheiro':(nome,pdf,'application/pdf')})).status_code,status)
        with patch('leitura_pdf.LIMITE_BYTES',10):
            self.assertEqual(asyncio.run(post('/preparar-pdf',files={'ficheiro':('x.pdf',b'x'*11,'application/pdf')})).status_code,413)
        LEITURA_LOCK.acquire()
        try:
            r=asyncio.run(post('/preparar-pdf',files={'ficheiro':('x.pdf',nativo(),'application/pdf')}))
            self.assertEqual(json.loads(r.text)['tipo'],'erro')
        finally:LEITURA_LOCK.release()

    def test_caracteres_desenhados_em_curvas_diferem_de_uma_grelha(self):
        with pymupdf.open() as d:
            p=d.new_page();p.insert_text((30,40),'Cabecalho nativo')
            for i in range(65):
                x,y=30+(i%20)*20,100+(i//20)*25
                s=p.new_shape()
                for k in range(4):s.draw_bezier((x,y+k),(x+2,y+k-2),(x+8,y+k+6),(x+5,y+k+9))
                s.finish(fill=(0,0,0));s.commit()
            self.assertTrue(necessita_reconhecimento(p,p.get_text()))
            q=d.new_page();q.insert_text((30,40),'Tabela nativa 2027')
            for i in range(65):q.draw_rect(pymupdf.Rect(30+i%20*20,100+i//20*20,40+i%20*20,110+i//20*20),fill=(.5,.5,.5))
            self.assertFalse(necessita_reconhecimento(q,q.get_text()))

    def test_pdfs_originais_de_orcamento_e_execucao_mantem_texto_sem_ocr(self):
        pasta=Path(__file__).resolve().parents[1]/'documentos-teste'
        fs=[f for f in pasta.glob('*.pdf') if 'Inicial' in f.name or f.name.startswith('RF 31-08-2026')]
        if not fs:self.skipTest('PDFs privados indisponíveis')
        for f in fs:
            with patch('leitura_pdf.reconhecer_texto',side_effect=AssertionError('Não deve reinterpretar fontes nativas')):
                d=ler_documento(f.read_bytes(),f.name)
            self.assertTrue(d['leitura']['completo'])
            self.assertEqual(d['leitura']['paginas_ocr'],[])
            with pymupdf.open(f) as pdf:
                for p in d['paginas']:self.assertEqual(p['texto'],pdf[p['pagina']-1].get_text())


if __name__=='__main__':unittest.main()
