"""Cores da autarquia a partir do brasão/logótipo incluído no próprio PDF.

Leitura local: procura imagens pequenas na capa ou no cabeçalho das primeiras
páginas, prefere a que se repete, e calcula as cores dominantes ignorando
brancos, pretos e cinzentos. Não usa serviços externos nem nomes de entidades.
É uma heurística visual: o utilizador vê o logótipo e as cores e pode mudá-las.
"""
import base64
import colorsys
import hashlib
from io import BytesIO

import pymupdf
from fastapi import File, HTTPException, UploadFile
from PIL import Image
from starlette.concurrency import run_in_threadpool

from pdf_visualizacao import LIMITE_BYTES

PAGINAS_ANALISADAS = 6
LADO_LOGOTIPO = 600


def _png_da_imagem(documento, xref, smask):
    """Imagem RGB(A) em PNG, com transparência e espaços de cor convertidos."""
    pix = pymupdf.Pixmap(documento, xref)
    if smask:
        try:
            pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(documento, smask))
        except (RuntimeError, ValueError):
            pass
    if pix.colorspace is None or pix.colorspace.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    return pix.tobytes('png')


def _abrir_imagem(png):
    imagem = Image.open(BytesIO(png))
    imagem.load()
    imagem = imagem.convert('RGBA')
    fundo = Image.new('RGBA', imagem.size, (255, 255, 255, 255))
    fundo.alpha_composite(imagem)
    return imagem, fundo.convert('RGB')


def _hex(rgb):
    return '#%02X%02X%02X' % tuple(int(round(c)) for c in rgb)


def _cromatico(r, g, b):
    l = (max(r, g, b) + min(r, g, b))/510
    return (max(r, g, b) - min(r, g, b))/255 >= .2 and .1 <= l <= .9


def cores_dominantes(imagem_rgb, maximo=3):
    """Cores com croma suficiente, por ordem de área; tons semelhantes juntam-se.

    Brancos, pretos e cinzentos ocupam normalmente a maior parte de um brasão;
    só os píxeis cromáticos são agrupados, para não esconder cores pequenas.
    """
    amostra = imagem_rgb.copy()
    amostra.thumbnail((200, 200))
    dados = amostra.tobytes()
    total = len(dados)//3 or 1
    pixeis = bytearray()
    for i in range(0, len(dados), 3):
        if _cromatico(dados[i], dados[i+1], dados[i+2]):
            pixeis += dados[i:i+3]
    n_cromaticos = len(pixeis)//3
    if n_cromaticos < max(30, total*.004):
        return []
    cromaticos = Image.frombytes('RGB', (n_cromaticos, 1), bytes(pixeis))
    quantizada = cromaticos.quantize(colors=16, method=Image.Quantize.MEDIANCUT)
    paleta = quantizada.getpalette()
    contagens = quantizada.getcolors() or []
    grupos = []
    for contagem, indice in sorted(contagens, reverse=True):
        r, g, b = paleta[indice*3:indice*3+3]
        h, l, s = colorsys.rgb_to_hls(r/255, g/255, b/255)
        if not _cromatico(r, g, b):
            continue
        for grupo in grupos:
            distancia = min(abs(h - grupo['h']), 1 - abs(h - grupo['h']))
            if distancia < 20/360 and abs(l - grupo['l']) < .25:
                # A cor representativa é a do maior subgrupo, não uma média
                # que tornaria o dourado ou o verde baços.
                grupo['n'] += contagem
                break
        else:
            grupos.append({'rgb': [r, g, b], 'n': contagem, 'h': h, 'l': l})
    # Ignorar tons residuais de contorno/antisserrilhado.
    grupos = [g for g in grupos if g['n']/n_cromaticos >= .05 and g['n']/total >= .003]
    grupos.sort(key=lambda g: g['n'], reverse=True)
    return [{'hex': _hex(g['rgb']), 'proporcao': round(g['n']/total, 3)} for g in grupos[:maximo]]


def _candidatos(documento):
    candidatos = {}
    for numero in range(min(PAGINAS_ANALISADAS, len(documento))):
        pagina = documento[numero]
        area = pagina.rect.get_area() or 1
        altura = pagina.rect.height or 1
        for img in pagina.get_images(full=True):
            xref, smask, largura, alt = img[0], img[1], img[2], img[3]
            if largura < 40 or alt < 40:
                continue
            for r in pagina.get_image_rects(xref):
                fracao = r.get_area()/area
                proporcao = r.width/max(r.height, 1)
                # Excluir digitalizações de página inteira, fotografias e faixas.
                if not .0008 <= fracao <= .25 or not .3 <= proporcao <= 3.5:
                    continue
                topo = r.y0 < altura*.22
                if numero > 0 and not topo:
                    continue
                try:
                    chave = hashlib.sha256(documento.xref_stream_raw(xref) or b'').hexdigest()
                except (RuntimeError, ValueError):
                    chave = f'xref-{xref}'
                c = candidatos.setdefault(chave, {'xref': xref, 'smask': smask, 'paginas': set(),
                                                  'capa': False, 'topo': False, 'pixeis': largura*alt})
                c['paginas'].add(numero+1)
                c['capa'] |= numero == 0
                c['topo'] |= topo
    for c in candidatos.values():
        c['pontuacao'] = 2*len(c['paginas']) + 1.5*c['capa'] + c['topo']
    return sorted(candidatos.values(), key=lambda c: (c['pontuacao'], c['pixeis']), reverse=True)


def extrair_identidade(conteudo):
    """Devolve logótipo (PNG) e cores dominantes, ou a indicação de que não há."""
    vazio = {'encontrado': False, 'cores': [], 'pagina': None, 'logotipo_png': None,
             'nota': 'Não foi encontrado um brasão ou logótipo reconhecível nas primeiras páginas. Escolha a cor principal manualmente ou use o estilo neutro.'}
    try:
        documento = pymupdf.open(stream=conteudo, filetype='pdf')
    except Exception:
        raise HTTPException(400, 'Não foi possível abrir o PDF. Verifique o ficheiro.')
    with documento:
        if documento.needs_pass:
            raise HTTPException(400, 'Este PDF está protegido por palavra-passe.')
        escolhido = None
        for c in _candidatos(documento)[:4]:
            try:
                png = _png_da_imagem(documento, c['xref'], c['smask'])
                rgba, rgb = _abrir_imagem(png)
            except Exception:
                continue
            cores = cores_dominantes(rgb)
            if escolhido is None or (cores and not escolhido[1]):
                escolhido = (c, cores, rgba)
            if cores:
                break
        if escolhido is None:
            return vazio
        c, cores, rgba = escolhido
        rgba.thumbnail((LADO_LOGOTIPO, LADO_LOGOTIPO))
        saida = BytesIO()
        rgba.save(saida, format='PNG')
        pagina = min(c['paginas'])
        nota = (f'Cores calculadas a partir da imagem da página {pagina} (provável brasão ou logótipo). Confirme que é a imagem certa; pode alterar as cores.'
                if cores else f'A imagem da página {pagina} não tem cores dominantes além de branco, preto ou cinzento. Escolha a cor principal manualmente.')
        return {'encontrado': True, 'cores': cores, 'pagina': pagina, 'logotipo_png': saida.getvalue(), 'nota': nota}


def resposta_publica(identidade, sha256):
    png = identidade['logotipo_png']
    miniatura = None
    if png:
        imagem = Image.open(BytesIO(png))
        imagem.thumbnail((160, 160))
        saida = BytesIO(); imagem.save(saida, format='PNG')
        miniatura = 'data:image/png;base64,' + base64.b64encode(saida.getvalue()).decode()
    return {'pdf_sha256': sha256, 'encontrado': identidade['encontrado'], 'cores': identidade['cores'],
            'pagina': identidade['pagina'], 'logotipo': miniatura, 'nota': identidade['nota']}


async def ler_conteudo_pdf(ficheiro: UploadFile):
    if not ficheiro.filename or not ficheiro.filename.lower().endswith('.pdf'):
        raise HTTPException(400, 'Selecione um ficheiro PDF.')
    await ficheiro.seek(0)
    conteudo = await ficheiro.read(LIMITE_BYTES+1)
    if not conteudo:
        raise HTTPException(400, 'O ficheiro está vazio.')
    if len(conteudo) > LIMITE_BYTES:
        raise HTTPException(413, 'O PDF excede 60 MB.')
    return conteudo


def criar_rota_identidade(app):
    @app.post('/identidade-visual')
    async def identidade(ficheiro: UploadFile = File(...)):
        conteudo = await ler_conteudo_pdf(ficheiro)
        dados = await run_in_threadpool(extrair_identidade, conteudo)
        return resposta_publica(dados, hashlib.sha256(conteudo).hexdigest())
