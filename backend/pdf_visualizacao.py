"""Pré-visualização local de uma página, sem guardar ou alterar o PDF."""
import math

import pymupdf
from fastapi import File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

LIMITE_BYTES = 30 * 1024 * 1024
LADO_MAXIMO = 2800


def renderizar_pagina(conteudo, pagina):
    try:
        documento = pymupdf.open(stream=conteudo, filetype='pdf')
    except Exception:
        raise HTTPException(400, 'Não foi possível abrir o PDF. Verifique o ficheiro.')
    with documento:
        if documento.needs_pass:
            raise HTTPException(400, 'Este PDF está protegido por palavra-passe.')
        if not 1 <= pagina <= len(documento):
            raise HTTPException(400, 'A página indicada não existe neste documento.')
        folha = documento[pagina-1]
        lado = max(folha.rect.width, folha.rect.height)
        if not math.isfinite(lado) or lado <= 0:
            raise HTTPException(422, 'As dimensões desta página não permitem a pré-visualização.')
        escala = min(3, LADO_MAXIMO/lado)
        try:
            imagem = folha.get_pixmap(matrix=pymupdf.Matrix(escala, escala), colorspace=pymupdf.csRGB, alpha=False)
            png = imagem.tobytes('png')
        except Exception:
            raise HTTPException(422, 'Não foi possível apresentar esta página. Consulte o PDF original.')
    return Response(png, media_type='image/png', headers={
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'X-Pagina-Pdf': str(pagina),
    })


def criar_rota_visualizacao(app):
    @app.post('/previsualizar-pagina')
    async def previsualizar(ficheiro: UploadFile = File(...), pagina: int = Query(..., ge=1)):
        if not ficheiro.filename or not ficheiro.filename.lower().endswith('.pdf'):
            raise HTTPException(400, 'Selecione um ficheiro PDF.')
        conteudo = await ficheiro.read(LIMITE_BYTES+1)
        if not conteudo:
            raise HTTPException(400, 'O ficheiro está vazio.')
        if len(conteudo) > LIMITE_BYTES:
            raise HTTPException(413, 'A pré-visualização suporta PDFs até 30 MB. Consulte este ficheiro no leitor de PDF.')
        return await run_in_threadpool(renderizar_pagina, conteudo, pagina)
