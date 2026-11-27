"""Estilos das apresentações: Neutro (predefinido), Cores da autarquia e Clássico.

O estilo só altera a aparência. Valores, textos, notas, gráficos e tabelas são
os mesmos em todos os estilos. As cores da autarquia são suavizadas para uma
apresentação sóbria (por exemplo, numa assembleia de freguesia) e escurecidas
quando servem de texto, para manter contraste legível sobre fundo claro.
"""
import colorsys
import re
from dataclasses import dataclass, field
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

TEMAS = ('neutro', 'autarquia', 'classico')
NOMES = {'neutro': 'Neutro', 'autarquia': 'Cores da autarquia', 'classico': 'Clássico'}


class EstiloApresentacao(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tema: Literal['neutro', 'autarquia', 'classico'] = 'neutro'
    # Cores escolhidas ou confirmadas pelo utilizador, por ordem de importância.
    cores: list[str] = Field(default_factory=list, max_length=3)
    logotipo: bool = True

    @field_validator('cores')
    @classmethod
    def _cores(cls, cores):
        for cor in cores:
            if not re.fullmatch(r'#?[0-9A-Fa-f]{6}', cor):
                raise ValueError('Cor inválida.')
        return [c.lstrip('#').upper() for c in cores]


def ler_estilo(valor):
    """Aceita None/ausente (Neutro), dict ou modelo; recusa valores inválidos."""
    if valor is None:
        return EstiloApresentacao()
    if isinstance(valor, EstiloApresentacao):
        return valor
    try:
        return EstiloApresentacao.model_validate(valor)
    except (ValidationError, ValueError, TypeError):
        raise HTTPException(400, 'Estilo da apresentação inválido. Escolha Neutro, Cores da autarquia ou Clássico e cores no formato #RRGGBB.')


# ---------------------------------------------------------------- cores

def _rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16)/255 for i in (0, 2, 4))


def _hex(rgb):
    return ''.join('%02X' % max(0, min(255, round(c*255))) for c in rgb)


def misturar(a, b, t):
    """t=0 devolve a; t=1 devolve b."""
    return _hex([x*(1-t) + y*t for x, y in zip(_rgb(a), _rgb(b))])


def luminancia(h):
    def canal(c):
        return c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4
    r, g, b = (canal(c) for c in _rgb(h))
    return .2126*r + .7152*g + .0722*b


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la+.05)/(lb+.05)


def _hls(h):
    return colorsys.rgb_to_hls(*_rgb(h))


def _de_hls(h, l, s):
    return _hex(colorsys.hls_to_rgb(h, l, s))


def escurecer_ate(cor, fundo='FFFFFF', minimo=4.5):
    """Mantém o tom e reduz a luminosidade até cumprir o contraste pedido."""
    h, l, s = _hls(cor)
    while contraste(_de_hls(h, l, s), fundo) < minimo and l > .05:
        l -= .02
    return _de_hls(h, max(l, 0), s)


def sobria(cor):
    """Suaviza cores muito vivas: saturação e luminosidade moderadas."""
    h, l, s = _hls(cor)
    if 38/360 <= h <= 66/360:
        # Ouro/amarelo heráldico: ligeiramente mais quente e claro, para não
        # resultar num verde-azeitona quando a saturação é reduzida.
        return _de_hls(min(max(h - 8/360, 40/360), 50/360), min(max(l, .42), .52), min(s, .74))
    return _de_hls(h, min(max(l, .28), .45), min(s, .66))


def distancia_tom(a, b):
    ha, hb = _hls(a)[0], _hls(b)[0]
    d = abs(ha-hb)
    return min(d, 1-d)*360


def cromatica(cor):
    r, g, b = _rgb(cor)
    return max(r, g, b) - min(r, g, b) >= .15


# ---------------------------------------------------------------- temas

@dataclass
class Tema:
    id: str
    nome: str
    primaria: str          # blocos, faixas, cabeçalhos de tabela
    secundaria: str
    terciaria: str
    destaque: str          # texto em cor (entidade na capa)
    numeros: str = ''      # valores em destaque; vazio = destaque
    texto: str = '1E2329'
    texto_suave: str = '5F6670'
    fundo: str = 'FFFFFF'
    painel: str = 'F4F4F2'
    painel_borda: str = 'E3E3DF'
    zebra: str = 'F7F7F5'
    cabecalho_tabela: str = '3D4F63'
    cabecalho_texto: str = 'FFFFFF'
    receita: str = '3D4F63'
    despesa: str = '7A6757'
    saldo: str = '262B31'
    negativo: str = '8A3B2E'
    positivo: str = '26313D'   # saldo de execução não negativo, no diagrama
    trilho: str = 'E6E7E9'
    grelha: str = 'E1E3E6'
    series: list = field(default_factory=list)
    logotipo: bytes | None = None

    def __post_init__(self):
        self.numeros = self.numeros or self.destaque


def tema_neutro():
    # Tons ardósia, pedra e areia: sóbrios e sem associação a cores partidárias.
    return Tema(id='neutro', nome=NOMES['neutro'], primaria='3D4F63', secundaria='8C7B6B', terciaria='B9AE9C',
                destaque='3D4F63', series=['3D4F63', '8C7B6B', '6F8296', 'B5A48E', '4F5D6B', 'A7B1BC'])


def tema_classico():
    from powerpoint_estilo import AZUL, CORAL, CORES, TINTA, TURQUESA
    return Tema(id='classico', nome=NOMES['classico'], primaria=TURQUESA, secundaria=CORAL, terciaria=AZUL,
                destaque=TINTA, receita=TURQUESA, despesa=CORAL, saldo=AZUL, series=list(CORES), negativo=CORAL, positivo=TURQUESA,
                cabecalho_tabela='FFFFFF', cabecalho_texto='111111', trilho='E6E8EA', grelha='D7E1DF')


def tema_autarquia(cores, logotipo=None):
    """Paleta a partir das cores do brasão/logótipo (ou escolhidas à mão)."""
    cores = [c for c in (c.lstrip('#').upper() for c in cores) if cromatica(c)]
    if not cores:
        t = tema_neutro()
        t.id, t.nome, t.logotipo = 'autarquia', NOMES['autarquia'], logotipo
        return t
    primaria = sobria(cores[0])
    # Cabeçalhos com texto branco precisam de contraste suficiente.
    if contraste(primaria, 'FFFFFF') < 4.5:
        primaria = escurecer_ate(primaria, 'FFFFFF', 4.5)
    distintas = [c for c in cores[1:] if distancia_tom(c, cores[0]) >= 25]
    secundaria = sobria(distintas[0]) if distintas else '8C8279'
    terceira = sobria(distintas[1]) if len(distintas) > 1 else None
    terciaria = terceira or misturar(primaria, 'FFFFFF', .55)
    painel = misturar(primaria, 'F7F7F5', .955)
    destaque = escurecer_ate(primaria, painel, 4.8)
    # Cores claras (dourado, amarelo) ficam baças quando escurecidas para texto:
    # nesse caso os valores de despesa usam um cinzento-escuro.
    despesa = escurecer_ate(secundaria, painel, 4.8) if contraste(secundaria, 'FFFFFF') >= 3 else '4A4F57'
    # Em finanças, números a vermelho sugerem valores negativos. Com uma cor
    # principal vermelha, os montantes ficam em cinzento-escuro e o vermelho
    # mantém-se nos elementos gráficos (capa, faixas, cabeçalhos, barras).
    h, _, s = _hls(primaria)
    numeros = '2A2F36' if s > .35 and (h <= 15/360 or h >= 340/360) else destaque
    return Tema(
        id='autarquia', nome=NOMES['autarquia'], primaria=primaria, secundaria=secundaria, terciaria=terciaria,
        destaque=destaque, numeros=numeros, painel=painel, painel_borda=misturar(primaria, 'FFFFFF', .84),
        zebra=misturar(primaria, 'FFFFFF', .955), cabecalho_tabela=primaria,
        receita=numeros, despesa=despesa, saldo='2A2F36', negativo='8A3B2E',
        positivo=terceira if terceira and contraste(terceira, 'FFFFFF') >= 3 else '3A4654',
        trilho=misturar(primaria, 'E6E7E9', .9),
        series=[primaria, secundaria, terciaria, misturar(primaria, 'FFFFFF', .38),
                misturar(secundaria, '2A2F36', .3), '8A8F98'],
        logotipo=logotipo)


def criar_tema(estilo, identidade=None):
    """estilo: EstiloApresentacao ou dict. identidade: resultado de extrair_identidade."""
    estilo = ler_estilo(estilo)
    if estilo.tema == 'classico':
        return tema_classico()
    if estilo.tema == 'neutro':
        return tema_neutro()
    cores = estilo.cores or [c['hex'] for c in (identidade or {}).get('cores', [])]
    logotipo = (identidade or {}).get('logotipo_png') if estilo.logotipo else None
    return tema_autarquia(cores, logotipo)


async def tema_do_pedido(estilo, ficheiro=None):
    """Para pedidos com PDF: o logótipo é sempre lido do próprio PDF no servidor."""
    estilo = ler_estilo(estilo)
    identidade = None
    if estilo.tema == 'autarquia' and ficheiro is not None:
        from starlette.concurrency import run_in_threadpool
        from identidade_visual import extrair_identidade, ler_conteudo_pdf
        identidade = await run_in_threadpool(extrair_identidade, await ler_conteudo_pdf(ficheiro))
    return criar_tema(estilo, identidade)
