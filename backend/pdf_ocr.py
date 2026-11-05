"""OCR explícito por páginas: cria uma cópia pesquisável, sem cache de documentos.

O PDF derivado passa pelos mesmos leitores e verificadores dos PDFs normais.
Não se injeta texto reconhecido no original nem se relaxam as provas financeiras.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pymupdf
from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from pdf_visualizacao import LIMITE_BYTES

MAX_PAGINAS = 8
PREFIXO = 'contasclaras-ocr:'
OCUPADO = threading.BoundedSemaphore(1)


def selecionar_paginas(texto, total):
    if not isinstance(texto, str) or not texto.strip() or len(texto) > 120:
        raise HTTPException(400, 'Indique páginas físicas, por exemplo 16,21,33-34.')
    paginas = set()
    for parte in texto.split(','):
        m = re.fullmatch(r'\s*([0-9]{1,5})(?:\s*-\s*([0-9]{1,5}))?\s*', parte)
        if not m:
            raise HTTPException(400, 'Seleção inválida. Utilize números separados por vírgula ou intervalos como 33-34.')
        inicio, fim = int(m[1]), int(m[2] or m[1])
        if not 1 <= inicio <= fim <= total:
            raise HTTPException(400, f'As páginas devem estar entre 1 e {total}, em intervalos crescentes.')
        if fim-inicio+1 > MAX_PAGINAS:
            raise HTTPException(400, f'Selecione no máximo {MAX_PAGINAS} páginas por operação.')
        paginas.update(range(inicio, fim+1))
        if len(paginas) > MAX_PAGINAS:
            raise HTTPException(400, f'Selecione no máximo {MAX_PAGINAS} páginas por operação.')
    return sorted(paginas)


def configuracao():
    executavel = shutil.which('tesseract')
    if not executavel:
        raise HTTPException(503, 'OCR indisponível: instale o Tesseract com o idioma português. Consulte backend/OCR.md.')
    pasta = os.environ.get('OCR_TESSDATA_DIR')
    local = Path(__file__).resolve().parent / '.ocr' / 'tessdata'
    if not pasta and (local / 'por.traineddata').is_file():
        pasta = str(local)
    comando = [executavel] + (['--tessdata-dir', pasta] if pasta else [])
    try:
        r = subprocess.run([*comando, '--list-langs'], capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, 'Não foi possível iniciar o Tesseract. Consulte backend/OCR.md.')
    if 'por' not in r.stdout.splitlines():
        raise HTTPException(503, 'Falta o idioma português (por.traineddata) no Tesseract. Consulte backend/OCR.md.')
    return comando


def estado_ocr():
    try:
        configuracao()
        return {'disponivel': True, 'idioma': 'por', 'max_paginas': MAX_PAGINAS}
    except HTTPException as erro:
        return {'disponivel': False, 'idioma': 'por', 'max_paginas': MAX_PAGINAS, 'motivo': erro.detail}


def ler_metadados_ocr(documento):
    """Indicação de proveniência, nunca uma certificação de conteúdo."""
    valor = documento.metadata.get('keywords', '')
    if not valor.startswith(PREFIXO) or len(valor) > 16000:
        return None
    try:
        dados = json.loads(valor[len(PREFIXO):])
        ps = dados['paginas']
        if (dados['idioma'] != 'por' or not re.fullmatch('[a-f0-9]{64}', dados['origem_sha256']) or
                not isinstance(ps, list) or not ps or len(ps) > len(documento) or
                any(type(p) is not int or not 1 <= p <= len(documento) for p in ps)):
            return None
        return {'paginas': sorted(set(ps)), 'idioma': 'por', 'origem_sha256': dados['origem_sha256']}
    except (ValueError, KeyError, TypeError):
        return None


def criar_copia(conteudo, selecao):
    try:
        origem = pymupdf.open(stream=conteudo, filetype='pdf')
    except Exception:
        raise HTTPException(400, 'Não foi possível abrir o PDF. Verifique o ficheiro.')
    with origem:
        if origem.needs_pass:
            raise HTTPException(400, 'Este PDF está protegido por palavra-passe.')
        paginas = selecionar_paginas(selecao, len(origem))
        comando = configuracao()
        anterior = ler_metadados_ocr(origem)
        metadados = {'idioma': 'por', 'paginas': sorted(set(paginas + (anterior['paginas'] if anterior else []))),
                     'origem_sha256': anterior['origem_sha256'] if anterior else hashlib.sha256(conteudo).hexdigest()}
        limite = time.monotonic()+180
        with tempfile.TemporaryDirectory(prefix='contasclaras-ocr-') as pasta, pymupdf.open() as copia:
            inicio = 0
            for n in paginas:
                p = origem[n-1]
                lado = max(p.rect.width, p.rect.height)
                if not math.isfinite(lado) or lado <= 0:
                    raise HTTPException(422, f'A página {n} não tem dimensões válidas para OCR.')
                if inicio < n-1:
                    copia.insert_pdf(origem, from_page=inicio, to_page=n-2, final=0)
                # Resolução limitada: evita imagens gigantes sem reduzir a página física.
                escala = min(250/72, 4000/lado)
                imagem = p.get_pixmap(matrix=pymupdf.Matrix(escala, escala), colorspace=pymupdf.csRGB, alpha=False)
                imagem.set_dpi(round(escala*72), round(escala*72))
                entrada = Path(pasta) / f'pagina-{n}.png'
                saida = Path(pasta) / f'reconhecida-{n}'
                imagem.save(entrada)
                restante = limite-time.monotonic()
                if restante <= 0:
                    raise HTTPException(504, 'O OCR excedeu o tempo disponível. Selecione menos páginas.')
                try:
                    subprocess.run([*comando, str(entrada), str(saida), '-l', 'por', '--psm', '3',
                                    '-c', 'tessedit_create_pdf=1'],
                                   capture_output=True, timeout=min(60, restante), check=True,
                                   env={**os.environ, 'OMP_THREAD_LIMIT': '2'})
                except subprocess.TimeoutExpired:
                    raise HTTPException(504, f'O OCR da página {n} demorou demasiado. Selecione menos páginas ou uma imagem mais legível.')
                except (OSError, subprocess.SubprocessError):
                    raise HTTPException(422, f'Não foi possível reconhecer a página {n}. O original foi conservado.')
                if not saida.with_suffix('.pdf').is_file():
                    raise HTTPException(422, f'O OCR não produziu uma cópia da página {n}. Verifique a instalação do Tesseract.')
                with pymupdf.open(saida.with_suffix('.pdf')) as reconhecida:
                    if not reconhecida[0].get_text().strip():
                        raise HTTPException(422, f'Não foi reconhecido texto na página {n}. Retire esta página da seleção ou consulte o original.')
                    nova = copia.new_page(width=p.rect.width, height=p.rect.height)
                    nova.show_pdf_page(nova.rect, reconhecida, 0)
                inicio = n
            if inicio < len(origem):
                copia.insert_pdf(origem, from_page=inicio, to_page=len(origem)-1)
            copia.set_metadata({**origem.metadata, 'producer': 'ContasClaras / Tesseract - OCR local',
                                'subject': 'Cópia com texto OCR por rever. Consulte o original para assinaturas e autenticidade.',
                                'keywords': PREFIXO+json.dumps(metadados, ensure_ascii=True)})
            # Os índices continuam a apontar para as mesmas páginas físicas.
            copia.set_toc(origem.get_toc())
            resultado = copia.tobytes(garbage=3, deflate=True)
            if len(resultado) > LIMITE_BYTES:
                raise HTTPException(413, 'A cópia excede 60 MB. Selecione menos páginas por operação.')
            return resultado, paginas


def criar_rotas_ocr(app):
    @app.get('/estado-ocr')
    async def estado():
        return await run_in_threadpool(estado_ocr)

    @app.post('/criar-pdf-ocr')
    async def reconhecer(ficheiro: UploadFile = File(...), paginas: str = Form(..., max_length=120)):
        if not ficheiro.filename or not ficheiro.filename.lower().endswith('.pdf'):
            raise HTTPException(400, 'Selecione um ficheiro PDF.')
        conteudo = await ficheiro.read(LIMITE_BYTES+1)
        if not conteudo:
            raise HTTPException(400, 'O ficheiro está vazio.')
        if len(conteudo) > LIMITE_BYTES:
            raise HTTPException(413, 'O OCR suporta PDFs até 60 MB.')
        if not OCUPADO.acquire(blocking=False):
            raise HTTPException(429, 'Já existe uma operação de OCR em curso. Aguarde e tente novamente.')
        try:
            resultado, ps = await run_in_threadpool(criar_copia, conteudo, paginas)
        finally:
            OCUPADO.release()
        return Response(resultado, media_type='application/pdf', headers={
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
            'Content-Disposition': 'attachment; filename="documento-ocr.pdf"',
            'X-Paginas-OCR': ','.join(map(str, ps)),
        })
