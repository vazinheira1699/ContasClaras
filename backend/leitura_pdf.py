"""Leitura automática local; mantém o PDF original e as páginas físicas.

O texto preparado é reutilizado em memória por SHA-256 para que a extração
e a conferência de fontes usem a mesma leitura. Nunca é guardado em disco.
"""
import copy
import hashlib
import json
import math
import os
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pymupdf
from fastapi import File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from identificacao import identificar_documento, avisos_nome_documento
from pdf_ocr import configuracao, ler_metadados_ocr
from pdf_visualizacao import LIMITE_BYTES

MAX_PAGINAS = 500
CACHE = OrderedDict()
CACHE_LOCK = threading.Lock()
LEITURA_LOCK = threading.Lock()
CACHE_MAX_BYTES = 24 * 1024 * 1024


def obter_cache(chave):
    with CACHE_LOCK:
        agora = time.monotonic()
        for k in list(CACHE):
            if CACHE[k][0] < agora:
                del CACHE[k]
        if chave in CACHE:
            CACHE.move_to_end(chave)
            return copy.deepcopy(CACHE[chave][1])


def guardar_cache(chave, dados):
    tamanho = len(json.dumps(dados, ensure_ascii=False).encode())
    if tamanho > CACHE_MAX_BYTES:
        return
    # Leituras incompletas são sempre repetidas na próxima tentativa.
    if not dados['leitura']['completo']:
        return
    with CACHE_LOCK:
        CACHE[chave] = (time.monotonic()+1800, copy.deepcopy(dados), tamanho)
        CACHE.move_to_end(chave)
        while len(CACHE) > 3 or sum(v[2] for v in CACHE.values()) > CACHE_MAX_BYTES:
            CACHE.popitem(last=False)


def abrir_pdf(conteudo):
    if not conteudo:
        raise HTTPException(400, 'O ficheiro está vazio.')
    if len(conteudo) > LIMITE_BYTES:
        raise HTTPException(413, 'A leitura automática suporta PDFs até 60 MB.')
    try:
        d = pymupdf.open(stream=conteudo, filetype='pdf')
    except Exception:
        raise HTTPException(400, 'Não foi possível abrir o PDF. Verifique o ficheiro.')
    if d.needs_pass:
        d.close()
        raise HTTPException(400, 'Este PDF está protegido por palavra-passe.')
    if not 1 <= len(d) <= MAX_PAGINAS:
        d.close()
        raise HTTPException(413, f'A leitura automática suporta até {MAX_PAGINAS} páginas.')
    return d


def necessita_reconhecimento(pagina, texto):
    """Sinais geométricos, sem páginas/títulos específicos de um documento.

    Letras em contornos não são imagens para o PDF; grelhas de tabelas nativas
    são traços/retângulos e não devem ser confundidas com esses caracteres.
    """
    if not any(c.isalnum() for c in texto) or texto.count('\ufffd') > max(3, len(texto)*.02):
        return True
    area = pagina.rect.get_area()
    blocos = [b for b in pagina.get_text('blocks') if b[6] == 0]
    for imagem in pagina.get_image_info():
        r = pymupdf.Rect(imagem['bbox'])
        proporcao = r.get_area()/area if area else 0
        if proporcao < .02 or imagem['width'] < 100 or imagem['height'] < 30:
            continue
        # Pequenos emblemas quadrados não justificam OCR de uma página inteira.
        if proporcao < .06 and .75 <= r.width/max(r.height,1) <= 1.33:
            continue
        cobertura = sum((pymupdf.Rect(b[:4]) & r).get_area() for b in blocos)/max(r.get_area(),1)
        caracteres = sum(len(b[4].strip()) for b in blocos if (pymupdf.Rect(b[:4]) & r).get_area() > 0)
        if cobertura < .28 or caracteres < 80:
            return True
    letras = 0
    for desenho in pagina.get_drawings():
        r = desenho['rect']
        if ('f' in desenho['type'] and 1 <= r.width <= 30 and 2 <= r.height <= 26 and
                r.get_area() <= 300 and len(desenho['items']) >= 4 and
                any(item[0] == 'c' for item in desenho['items'])):
            letras += 1
            if letras >= 60:
                return True
    return False


def pagina_vazia(pagina):
    lado = max(pagina.rect.width, pagina.rect.height)
    if not math.isfinite(lado) or lado <= 0:
        raise HTTPException(422, 'A página não tem dimensões válidas.')
    pix = pagina.get_pixmap(matrix=pymupdf.Matrix(200/lado, 200/lado), colorspace=pymupdf.csGRAY, alpha=False)
    return all(v >= 254 for v in pix.samples)


def imagem_pagina(pagina):
    lado = max(pagina.rect.width, pagina.rect.height)
    if not math.isfinite(lado) or lado <= 0:
        raise HTTPException(422, 'A página não tem dimensões válidas para reconhecimento.')
    escala = min(250/72, 4000/lado)
    imagem = pagina.get_pixmap(matrix=pymupdf.Matrix(escala,escala), colorspace=pymupdf.csRGB, alpha=False)
    imagem.set_dpi(round(72*escala),round(72*escala))
    return imagem.tobytes('png')


def reconhecer_texto(pagina, comando):
    # Os workers recebem apenas PNG: nenhum objeto PyMuPDF é partilhado.
    png = pagina if isinstance(pagina,bytes) else imagem_pagina(pagina)
    with tempfile.TemporaryDirectory(prefix='contasclaras-leitura-') as pasta:
        entrada = Path(pasta)/'pagina.png'
        entrada.write_bytes(png)
        try:
            # stdout evita produzir uma cópia PDF ou guardar texto reconhecido.
            r = subprocess.run([*comando,str(entrada),'stdout','-l','por','--psm','3'],
                               capture_output=True, timeout=60, check=True,
                               env={**os.environ,'OMP_THREAD_LIMIT':'2'})
            return r.stdout.decode('utf-8').strip()
        except subprocess.TimeoutExpired:
            raise HTTPException(504, 'O reconhecimento desta página excedeu o tempo disponível.')
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            raise HTTPException(422, 'Não foi possível reconhecer o texto desta página.')


def eventos_leitura(conteudo, nome):
    chave = hashlib.sha256(conteudo).hexdigest()
    dados = obter_cache(chave)
    if dados:
        dados['ficheiro'] = nome
        dados['avisos_ficheiro'] = avisos_nome_documento(nome, dados['identificacao'])
        yield {'tipo':'concluido','documento':dados}
        return
    if not LEITURA_LOCK.acquire(blocking=False):
        raise HTTPException(429, 'Já existe uma leitura automática em curso. Aguarde e tente novamente.')
    try:
        with abrir_pdf(conteudo) as pdf:
            paginas, ocr, falhas, vazias = [], [], [], []
            pendentes = []
            def falhar(n, erro):
                paginas[n-1]['aviso_leitura'] = erro.detail if isinstance(erro,HTTPException) else 'Não foi possível interpretar o conteúdo visual desta página.'
                paginas[n-1]['metodo_leitura'] = 'falha'
                falhas.append(n)
            for i, pagina in enumerate(pdf,1):
                texto = pagina.get_text()
                paginas.append({'pagina':i,'texto':texto,'metodo_leitura':'texto','aviso_leitura':None})
                yield {'tipo':'progresso','pagina':i,'total':len(pdf),'fase':'inspecao','reconhecidas':len(ocr)}
                try:
                    if necessita_reconhecimento(pagina,texto):
                        if not texto.strip() and pagina_vazia(pagina):
                            paginas[-1]['metodo_leitura'] = 'vazia'; vazias.append(i)
                        else:
                            pendentes.append(i)
                except (HTTPException, RuntimeError, ValueError) as erro:
                    falhar(i,erro)
            comando = None
            if pendentes:
                try: comando = configuracao()
                except HTTPException as erro:
                    for n in pendentes:falhar(n,erro)
            concluidas = 0
            if comando:
                # Lotes limitados: quatro imagens/processos, sem gerar todo o
                # documento em RAM ou fazer chamadas PyMuPDF em paralelo.
                with ThreadPoolExecutor(max_workers=4) as executor:
                    for inicio in range(0,len(pendentes),4):
                        tarefas = {}
                        for n in pendentes[inicio:inicio+4]:
                            yield {'tipo':'progresso','pagina':n,'total':len(pdf),'fase':'reconhecimento',
                                   'reconhecidas':len(ocr),'concluidas_ocr':concluidas,'total_ocr':len(pendentes)}
                            try:
                                png = imagem_pagina(pdf[n-1])
                                tarefas[executor.submit(reconhecer_texto,png,comando)] = n
                            except (HTTPException,RuntimeError,ValueError) as erro:
                                falhar(n,erro);concluidas += 1
                        for tarefa in as_completed(tarefas):
                            n = tarefas[tarefa]
                            try:
                                texto = tarefa.result()
                                if not any(c.isalnum() for c in texto):
                                    raise HTTPException(422,'O conteúdo visual não produziu texto legível.')
                                paginas[n-1].update(texto=texto,metodo_leitura='ocr')
                                ocr.append(n)
                            except (HTTPException,RuntimeError,ValueError,OSError) as erro:
                                falhar(n,erro)
                            concluidas += 1
                            yield {'tipo':'progresso','pagina':n,'total':len(pdf),'fase':'reconhecimento',
                                   'reconhecidas':len(ocr),'concluidas_ocr':concluidas,'total_ocr':len(pendentes)}
            ocr.sort(); falhas.sort()
            dados = {'ficheiro':nome,'pdf_sha256':chave,'total_paginas':len(pdf),'paginas':paginas,'ocr':ler_metadados_ocr(pdf),
                     'leitura':{'completo':not falhas,'paginas_ocr':ocr,'paginas_falhadas':falhas,'paginas_vazias':vazias},
                     'aviso':'A leitura ficou incompleta. Algumas páginas exigem revisão.' if falhas else
                             None if any(p['texto'].strip() for p in paginas) else 'Não foi encontrado texto legível.',
                     'identificacao':identificar_documento([p if p['metodo_leitura'] != 'falha' else {**p,'texto':''} for p in paginas])}
            dados['avisos_ficheiro'] = avisos_nome_documento(nome, dados['identificacao'])
            guardar_cache(chave,dados)
            yield {'tipo':'concluido','documento':dados}
    finally:
        LEITURA_LOCK.release()


def ler_documento(conteudo, nome):
    for evento in eventos_leitura(conteudo,nome):
        if evento['tipo'] == 'concluido':
            return evento['documento']


def exigir_leitura(documento, numeros):
    falhas = set(documento.get('leitura',{}).get('paginas_falhadas',[])).intersection(numeros)
    if falhas:
        raise HTTPException(422, 'Não foi possível ler integralmente as páginas '+', '.join(map(str,sorted(falhas)))+
                            '. Repita a leitura do documento antes de extrair ou conferir estes dados.')


def criar_rota_leitura(app):
    @app.post('/preparar-pdf')
    async def preparar(ficheiro: UploadFile = File(...)):
        if not ficheiro.filename or not ficheiro.filename.lower().endswith('.pdf'):
            raise HTTPException(400, 'Selecione um ficheiro PDF.')
        conteudo = await ficheiro.read(LIMITE_BYTES+1)
        # Recusar ficheiros inválidos antes de iniciar a resposta de progresso.
        def validar():
            with abrir_pdf(conteudo): pass
        await run_in_threadpool(validar)
        def transmitir():
            try:
                for evento in eventos_leitura(conteudo,ficheiro.filename):
                    yield json.dumps(evento,ensure_ascii=False)+'\n'
            except HTTPException as erro:
                yield json.dumps({'tipo':'erro','mensagem':erro.detail},ensure_ascii=False)+'\n'
            except Exception:
                yield json.dumps({'tipo':'erro','mensagem':'Não foi possível concluir a leitura. Tente novamente.'})+'\n'
        return StreamingResponse(transmitir(),media_type='application/x-ndjson',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
