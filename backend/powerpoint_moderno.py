"""Estilos Neutro e Cores da autarquia: fundo claro, cartões e uma faixa de cor.

Pensados para projetar numa assembleia: comunicativos, mas sóbrios. Apenas
formas nativas e editáveis; os textos, valores, gráficos, tabelas e notas
criados pelos geradores não mudam. O conteúdo sem estilo é o mesmo do Clássico.
"""
from io import BytesIO

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt

from powerpoint_estilo import (ALTURA, AMARELO, AZUL, CORAL, LARGURA, TURQUESA, VERDE,
                               _paineis, _posicionar, animar_slide)
from temas import misturar

FONTE = 'Arial'
BLOCO_CAPA = 4.35        # largura do bloco de cor da capa
X_CAPA = 4.95            # início do texto da capa
FAIXA_Y = 7.40           # faixa de cor no fundo de cada diapositivo


def _cor(valor):
    return RGBColor.from_string(valor)


def _sem_estilo_tema(shape):
    """Retira a referência ao estilo do tema (sombra/contorno implícitos)."""
    for el in shape._element.xpath('./p:style'):
        shape._element.remove(el)


def _forma(slide, tipo, x, y, w, h, cor, nome, atras=True, linha=None):
    shape = slide.shapes.add_shape(tipo, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.name = nome
    shape.fill.solid(); shape.fill.fore_color.rgb = _cor(cor)
    if linha:
        shape.line.color.rgb = _cor(linha); shape.line.width = Pt(.75)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    _sem_estilo_tema(shape)
    if atras:
        slide.shapes._spTree.remove(shape._element)
        slide.shapes._spTree.insert(2, shape._element)
    return shape


def _faixa(slide, tema, x0=0.0):
    """Faixa fina com as três cores do estilo, como remate do diapositivo."""
    largura = LARGURA - x0
    partes = [(tema.primaria, .62), (tema.secundaria, .23), (tema.terciaria, .15)]
    x = x0
    for i, (cor, fracao) in enumerate(partes):
        w = largura*fracao if i < 2 else LARGURA - x
        _forma(slide, MSO_SHAPE.RECTANGLE, x, FAIXA_Y, w, ALTURA-FAIXA_Y, cor, f'cc-faixa-{i+1}')
        x += w


def _estilo_paineis(slide, tema):
    for shape in _paineis(slide):
        shape.fill.solid(); shape.fill.fore_color.rgb = _cor(tema.painel)
        shape.line.color.rgb = _cor(tema.painel_borda); shape.line.width = Pt(.75)
        shape.adjustments[0] = .06
        _sem_estilo_tema(shape)


def _logotipo(slide, tema):
    """Brasão/logótipo num cartão branco, centrado no bloco de cor."""
    from PIL import Image
    imagem = Image.open(BytesIO(tema.logotipo))
    lado = 2.7
    cx, cy = BLOCO_CAPA/2, 3.55
    _forma(slide, MSO_SHAPE.ROUNDED_RECTANGLE, cx-lado/2, cy-lado/2, lado, lado, 'FFFFFF',
           'cc-capa-cartao-logotipo', atras=False).adjustments[0] = .08
    margem = .28
    disponivel = lado - 2*margem
    escala = min(disponivel/imagem.width, disponivel/imagem.height)
    w, h = imagem.width*escala, imagem.height*escala
    foto = slide.shapes.add_picture(BytesIO(tema.logotipo), Inches(cx-w/2), Inches(cy-h/2), Inches(w), Inches(h))
    foto.name = 'cc-capa-logotipo'


def _capa(slide, tema, conteudo):
    _forma(slide, MSO_SHAPE.RECTANGLE, 0, 0, BLOCO_CAPA, ALTURA, tema.primaria, 'cc-capa-bloco')
    # Círculos discretos, dentro do bloco, em tons da própria cor.
    claro = misturar(tema.primaria, 'FFFFFF', .16)
    _forma(slide, MSO_SHAPE.OVAL, .45, 4.55, 2.75, 2.75, claro, 'cc-capa-circulo-1', atras=False)
    _forma(slide, MSO_SHAPE.OVAL, 2.95, .55, 1.0, 1.0, tema.secundaria, 'cc-capa-circulo-2', atras=False)
    _forma(slide, MSO_SHAPE.OVAL, 3.35, 1.85, .42, .42, misturar(tema.primaria, 'FFFFFF', .35), 'cc-capa-circulo-3', atras=False)
    if tema.logotipo:
        _logotipo(slide, tema)
    _forma(slide, MSO_SHAPE.RECTANGLE, X_CAPA, 1.38, .95, .07, tema.secundaria, 'cc-capa-traco', atras=False)
    _faixa(slide, tema, BLOCO_CAPA)
    # Colocar os textos da capa por cima das formas decorativas.
    arvore = slide.shapes._spTree
    for shape in conteudo:
        if shape.has_text_frame:
            arvore.remove(shape._element); arvore.append(shape._element)


def _texto_capa(shape, tema):
    estilos = {
        'cc-capa-titulo': (X_CAPA, 1.52, 7.85, 1.55, 40, tema.texto, True, MSO_ANCHOR.BOTTOM),
        'cc-capa-entidade': (X_CAPA, 3.22, 7.85, 1.15, 24, tema.destaque, False, MSO_ANCHOR.TOP),
        'cc-capa-periodo': (X_CAPA, 4.45, 7.85, .5, 18, tema.texto, True, MSO_ANCHOR.TOP),
        'cc-capa-descricao': (X_CAPA, 5.02, 7.85, 1.0, 14, tema.texto_suave, False, MSO_ANCHOR.TOP),
    }
    if shape.name not in estilos:
        return False
    x, y, w, h, tamanho, cor, negrito, ancora = estilos[shape.name]
    if shape.name == 'cc-capa-entidade':
        maior = max((len(p.text) for p in shape.text_frame.paragraphs), default=0)
        tamanho = 16 if maior > 110 else (20 if maior > 60 else 24)
    if shape.name == 'cc-capa-titulo' and max((len(p.text) for p in shape.text_frame.paragraphs), default=0) > 26:
        tamanho = 34
    _posicionar(shape, x, y, w, h)
    shape.text_frame.word_wrap = True
    shape.text_frame.vertical_anchor = ancora
    for p in shape.text_frame.paragraphs:
        p.alignment = PP_ALIGN.LEFT
        p.font.size = Pt(tamanho); p.font.bold = negrito; p.font.name = FONTE
        p.font.color.rgb = _cor(cor)
        p.space_after = Pt(4 if shape.name == 'cc-capa-entidade' else 0); p.space_before = Pt(0)
        p.line_spacing = 1.0
    return True


def _decoracao(slide, tema):
    _forma(slide, MSO_SHAPE.ROUNDED_RECTANGLE, .38, .52, .1, .56, tema.primaria, 'cc-marcador-titulo')
    _faixa(slide, tema)


def _tabela(shape, tema):
    tabela = shape.table
    tabela.first_row = True; tabela.horz_banding = False
    for i, row in enumerate(tabela.rows):
        for j, cell in enumerate(row.cells):
            cell.fill.solid()
            cell.fill.fore_color.rgb = _cor(tema.cabecalho_tabela if i == 0 else ('FFFFFF' if i % 2 else tema.zebra))
            cell.margin_left = cell.margin_right = Inches(.06 if i == 0 else .09)
            cell.margin_top = cell.margin_bottom = Inches(.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            for p in cell.text_frame.paragraphs:
                p.font.name = FONTE; p.font.bold = i == 0
                p.font.color.rgb = _cor(tema.cabecalho_texto if i == 0 else tema.texto)
                p.space_after = Pt(0)


def _grafico(shape, tema):
    chart = shape.chart
    chart.has_title = False
    progresso = shape.name.startswith('cc-progresso-')
    if progresso:
        plot = chart._chartSpace.xpath('./c:chart/c:plotArea')[0]
        for el in list(plot):
            if el.tag.endswith('}layout'): plot.remove(el)
        layout = OxmlElement('c:layout'); manual = OxmlElement('c:manualLayout'); layout.append(manual)
        for nome, valor in [('layoutTarget','inner'),('xMode','edge'),('yMode','edge'),('wMode','factor'),('hMode','factor'),('x','0'),('y','0'),('w','1'),('h','1')]:
            el = OxmlElement('c:'+nome); el.set('val', valor); manual.append(el)
        plot.insert(0, layout)
    # Área do gráfico transparente: assenta sobre o fundo ou sobre um cartão.
    root = chart._chartSpace
    ns = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
    for existente in list(root.findall(ns+'spPr')): root.remove(existente)
    sp = OxmlElement('c:spPr'); sp.append(OxmlElement('a:noFill'))
    linha = OxmlElement('a:ln'); linha.append(OxmlElement('a:noFill')); sp.append(linha)
    root.find(ns+'chart').addnext(sp)
    executado = tema.primaria if shape.name == 'cc-progresso-receitas' else tema.secundaria
    for si, serie in enumerate(chart.series):
        serie.format.line.fill.background()
        for i, ponto in enumerate(serie.points):
            ponto.format.fill.solid()
            cor = [executado, tema.trilho][si] if progresso else tema.series[i % len(tema.series)]
            ponto.format.fill.fore_color.rgb = _cor(cor)
            ponto.format.line.fill.background()
    try:
        for eixo in (chart.value_axis, chart.category_axis):
            eixo.tick_labels.font.name = FONTE
            eixo.tick_labels.font.color.rgb = _cor(tema.texto_suave)
            eixo.format.line.color.rgb = _cor(tema.grelha)
        chart.value_axis.tick_labels.number_format = '#,##0'
        if chart.value_axis.has_major_gridlines:
            chart.value_axis.major_gridlines.format.line.color.rgb = _cor(tema.grelha)
            chart.value_axis.major_gridlines.format.line.width = Pt(.6)
    except ValueError:
        pass


def _diagrama(shape, tema):
    """Barras do saldo de execução: as cores seguem o significado, no estilo escolhido."""
    original = str(shape.fill.fore_color.rgb) if shape.fill.type is not None else ''
    mapa = {AZUL: '9AA0A8', VERDE: tema.primaria, AMARELO: tema.secundaria, TURQUESA: tema.positivo, CORAL: tema.negativo}
    if original in mapa:
        shape.fill.fore_color.rgb = _cor(mapa[original])
    _sem_estilo_tema(shape)


def aplicar_moderno(prs, animacoes, tema):
    prs.slide_width = Inches(LARGURA); prs.slide_height = Inches(ALTURA)
    kpi = {'cc-receita': tema.receita, 'cc-despesa': tema.despesa, 'cc-saldo': tema.saldo, 'cc-operador': tema.texto}
    for numero, slide in enumerate(prs.slides):
        capa = numero == 0
        _estilo_paineis(slide, tema)
        conteudo = [s for s in slide.shapes if s.name != 'cc-painel']
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = _cor(tema.fundo)
        if capa:
            _capa(slide, tema, conteudo)
        else:
            _decoracao(slide, tema)
        entrada = []
        for shape in conteudo:
            if shape.has_text_frame:
                if capa and _texto_capa(shape, tema):
                    entrada.append(shape.shape_id); continue
                titulo = shape.top < Inches(1.1)
                rodape = shape.top >= Inches(6.5)
                if capa and rodape:
                    _posicionar(shape, X_CAPA, Emu(shape.top).inches, LARGURA-X_CAPA-.5, Emu(shape.height).inches)
                if shape.name.startswith('cc-diagrama-'):
                    _diagrama(shape, tema)
                for p in shape.text_frame.paragraphs:
                    p.font.name = FONTE
                    p.font.color.rgb = _cor(tema.texto_suave if rodape else tema.texto)
                    if not shape.name.startswith('cc-pontos-'):
                        p.space_after = Pt(0)
                    if titulo:
                        p.font.bold = True
                        p.font.size = Pt(30 if len(shape.text) <= 65 else 26)
                    elif not rodape and p.font.size and p.font.size >= Pt(28):
                        p.font.bold = True
                        p.font.color.rgb = _cor(kpi.get(shape.name, tema.numeros))
                    if rodape: p.font.size = Pt(9)
                if (not rodape and not titulo and shape.text.strip()) or shape.name.startswith('cc-diagrama-'):
                    entrada.append(shape.shape_id)
            elif shape.has_table:
                _tabela(shape, tema); entrada.append(shape.shape_id)
            elif shape.has_chart:
                _grafico(shape, tema); entrada.append(shape.shape_id)
        animar_slide(slide, entrada, animacoes)
