"""Tema visual e animações nativas para as apresentações do ContasClaras.

Os efeitos PresentationML seguem a estrutura documentada pela Microsoft:
https://learn.microsoft.com/en-us/office/open-xml/presentation/working-with-animation
Textos, gráficos, tabelas e notas mantêm-se objetos editáveis.
"""
from pathlib import Path

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt

# Paleta e proporção da apresentação de referência (1376 × 768).
PAPEL = 'F8F5EE'
TINTA = '102B50'
TEXTO = '111111'
CINZA = '74787B'
AZUL = '193B63'
VERDE = '00AC91'
CORAL = 'F37B5B'
TURQUESA = '00A4A5'
AMARELO = 'F3A12E'
CLARO = 'EEF0F2'
CORES = [TURQUESA, CORAL, AMARELO, AZUL, VERDE, 'AEB1B6']
LARGURA = 13.4375
ALTURA = 7.5
ASSETS = Path(__file__).resolve().parent / 'assets' / 'tema_sousel'


def _imagem(slide, nome, x, y, w, h):
    shape = slide.shapes.add_picture(str(ASSETS / (nome+'.png')), Inches(x), Inches(y), Inches(w), Inches(h))
    shape.name = 'cc-fundo-'+nome
    # Imagens decorativas sempre atrás dos objetos editáveis.
    slide.shapes._spTree.remove(shape._element)
    slide.shapes._spTree.insert(2, shape._element)
    return shape


def painel(slide, x, y, w, h):
    """Área de destaque sem texto. O aspeto final é dado pelo estilo escolhido.

    Os geradores marcam apenas a posição; aplicar_estilo_visual desenha as
    bordas da referência (Clássico) ou um cartão arredondado (outros estilos).
    """
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.name = 'cc-painel'
    shape.fill.background(); shape.line.fill.background(); shape.shadow.inherit = False
    slide.shapes._spTree.remove(shape._element)
    slide.shapes._spTree.insert(2, shape._element)
    return shape


def _paineis(slide):
    return [s for s in slide.shapes if s.name == 'cc-painel']


def _painel_classico(slide, x, y, w, h):
    """Bordas originais da referência, sem texto, redimensionadas em nove partes."""
    c = min(.52, w/3, h/3)
    partes = [('painel-se',x,y,c,c), ('painel-sd',x+w-c,y,c,c),
              ('painel-ie',x,y+h-c,c,c), ('painel-id',x+w-c,y+h-c,c,c),
              ('painel-topo',x+c,y,w-2*c,c), ('painel-base',x+c,y+h-c,w-2*c,c),
              ('painel-esquerda',x,y+c,c,h-2*c), ('painel-direita',x+w-c,y+c,c,h-2*c),
              ('branco',x+c,y+c,w-2*c,h-2*c)]
    for nome,a,b,cw,ch in partes:
        if cw > 0 and ch > 0: _imagem(slide,nome,a,b,cw,ch)


def _materializar_paineis_classicos(slide):
    for shape in _paineis(slide):
        x, y, w, h = (Emu(v).inches for v in (shape.left, shape.top, shape.width, shape.height))
        shape._element.getparent().remove(shape._element)
        _painel_classico(slide, x, y, w, h)


def _fundo(slide, capa):
    if capa:
        for nome,x,y,w,h in [('branco',215,195,950,452),('capa-topo',0,0,1376,195),
                            ('capa-esquerda',0,195,215,452),('capa-direita',1165,195,211,452),
                            ('capa-base',0,647,1376,98)]:
            _imagem(slide,nome,x/102.4,y/102.4,w/102.4,h/102.4)
    else:
        # O PDF de referência é rasterizado. Evitar esticar a textura de um
        # recorte pequeno, que introduziria riscas verticais no fundo.
        pass


def _posicionar(shape, x, y, w, h):
    shape.left, shape.top, shape.width, shape.height = map(Inches, (x,y,w,h))


def _capa(shape):
    estilos = {
        'cc-capa-titulo': (2.15,1.75,9.14,1.80,56,TEXTO,True),
        'cc-capa-entidade': (2.2,3.86,9.0,1.02,26,CINZA,False),
        'cc-capa-periodo': (3.4,5.13,6.64,.44,16,TINTA,False),
        'cc-capa-descricao': (2.2,5.74,9.0,.43,13,CINZA,False),
    }
    if shape.name not in estilos: return False
    x,y,w,h,tamanho,cor,bold = estilos[shape.name]
    if shape.name == 'cc-capa-entidade': tamanho = 17 if len(shape.text) > 110 else (22 if len(shape.text) > 65 else 26)
    _posicionar(shape,x,y,w,h)
    shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for p in shape.text_frame.paragraphs:
        p.alignment = PP_ALIGN.CENTER; p.font.size = Pt(tamanho)
        p.font.bold = bold; p.font.name = 'Arial'; p.font.color.rgb = RGBColor.from_string(cor)
        p.space_after = Pt(0); p.space_before = Pt(0)
        p.line_spacing = 1.0
    return True


def _elemento(nome, **atributos):
    el = OxmlElement('p:'+nome)
    for k, v in atributos.items(): el.set(k, str(v))
    return el


def _inserir_antes_ext(slide, el):
    ext = slide._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}extLst')
    if ext is not None: ext.addprevious(el)
    else: slide._element.append(el)


def animar_slide(slide, ids, ativo=True):
    """Entradas suaves, automáticas e curtas; sem avanço automático de slide.

    Não animar linhas de uma tabela nem pontos de gráfico individualmente:
    o conteúdo financeiro aparece como um conjunto para preservar a leitura.
    """
    ns = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
    for nome in ('transition', 'timing'):
        for el in list(slide._element.findall(ns+nome)): slide._element.remove(el)
    if not ativo:
        return
    transicao = _elemento('transition', spd='med', advClick='1')
    transicao.append(_elemento('fade'))
    _inserir_antes_ext(slide, transicao)
    ids = list(dict.fromkeys(ids))
    if not ids:
        return
    timing = _elemento('timing')
    tn = _elemento('tnLst'); timing.append(tn)
    root_par = _elemento('par'); tn.append(root_par)
    root = _elemento('cTn', id='1', dur='indefinite', restart='never', nodeType='tmRoot')
    root_par.append(root)
    filhos = _elemento('childTnLst'); root.append(filhos)
    seq = _elemento('seq', concurrent='1', nextAc='seek'); filhos.append(seq)
    main = _elemento('cTn', id='2', dur='indefinite', nodeType='mainSeq'); seq.append(main)
    efeitos = _elemento('childTnLst'); main.append(efeitos)
    # Mesma hierarquia de um efeito nativo Com o Anterior do PowerPoint.
    inicio = _elemento('par'); efeitos.append(inicio)
    grupo = _elemento('cTn', id='3', fill='hold'); inicio.append(grupo)
    conds = _elemento('stCondLst'); conds.append(_elemento('cond', delay='indefinite'))
    cond = _elemento('cond', evt='onBegin', delay='0'); cond.append(_elemento('tn', val='2')); conds.append(cond); grupo.append(conds)
    filhos_grupo = _elemento('childTnLst'); grupo.append(filhos_grupo)
    par_grupo = _elemento('par'); filhos_grupo.append(par_grupo)
    tempo_grupo = _elemento('cTn', id='4', fill='hold'); par_grupo.append(tempo_grupo)
    conds = _elemento('stCondLst'); conds.append(_elemento('cond', delay='0')); tempo_grupo.append(conds)
    efeitos = _elemento('childTnLst'); tempo_grupo.append(efeitos)
    prox_id = 5
    for indice, shape_id in enumerate(ids):
        par = _elemento('par'); efeitos.append(par)
        ctn = _elemento('cTn', id=prox_id, fill='hold', presetID='10', presetClass='entr', presetSubtype='0', grpId='0', nodeType='withEffect')
        prox_id += 1; par.append(ctn)
        conds = _elemento('stCondLst'); conds.append(_elemento('cond', delay=200+indice*140)); ctn.append(conds)
        comportamentos = _elemento('childTnLst'); ctn.append(comportamentos)
        mostrar = _elemento('set'); comportamentos.append(mostrar)
        bhvr = _elemento('cBhvr'); mostrar.append(bhvr)
        tempo = _elemento('cTn', id=prox_id, dur='1', fill='hold'); prox_id += 1
        st = _elemento('stCondLst'); st.append(_elemento('cond', delay='0')); tempo.append(st); bhvr.append(tempo)
        alvo = _elemento('tgtEl'); alvo.append(_elemento('spTgt', spid=shape_id)); bhvr.append(alvo)
        attrs = _elemento('attrNameLst'); attr = _elemento('attrName'); attr.text = 'style.visibility'; attrs.append(attr); bhvr.append(attrs)
        to = _elemento('to'); to.append(_elemento('strVal', val='visible')); mostrar.append(to)
        efeito = _elemento('animEffect', transition='in', filter='fade'); comportamentos.append(efeito)
        bhvr = _elemento('cBhvr'); efeito.append(bhvr)
        bhvr.append(_elemento('cTn', id=prox_id, dur='400')); prox_id += 1
        alvo = _elemento('tgtEl'); alvo.append(_elemento('spTgt', spid=shape_id)); bhvr.append(alvo)
    for nome, evento in [('prevCondLst', 'onPrev'), ('nextCondLst', 'onNext')]:
        conds = _elemento(nome); cond = _elemento('cond', evt=evento, delay='0')
        alvo = _elemento('tgtEl'); alvo.append(_elemento('sldTgt')); cond.append(alvo); conds.append(cond); seq.append(conds)
    builds = _elemento('bldLst'); timing.append(builds)
    shapes = {s.shape_id: s for s in slide.shapes}
    for shape_id in ids:
        if shapes[shape_id].has_text_frame:
            builds.append(_elemento('bldP', spid=shape_id, grpId='0'))
        else:
            build = _elemento('bldGraphic', spid=shape_id, grpId='0')
            build.append(_elemento('bldAsOne')); builds.append(build)
    _inserir_antes_ext(slide, timing)


def _tabela(shape):
    tabela = shape.table
    tabela.first_row = True; tabela.horz_banding = False
    for i, row in enumerate(tabela.rows):
        for j, cell in enumerate(row.cells):
            cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor.from_string('FFFFFF' if i % 2 == 0 else 'F7F8F8')
            cell.margin_left = cell.margin_right = Inches(.08)
            cell.margin_top = cell.margin_bottom = Inches(.03)
            for p in cell.text_frame.paragraphs:
                p.font.name = 'Arial'; p.font.bold = i == 0 or j > 0
                p.font.color.rgb = RGBColor.from_string(TEXTO if i == 0 or j == 0 else TURQUESA)
                p.space_after = Pt(0)


def _grafico(shape, numero):
    chart = shape.chart
    chart.has_title = False
    if shape.name.startswith('cc-progresso-'):
        plot = chart._chartSpace.xpath('./c:chart/c:plotArea')[0]
        for el in list(plot):
            if el.tag.endswith('}layout'): plot.remove(el)
        layout = OxmlElement('c:layout'); manual = OxmlElement('c:manualLayout'); layout.append(manual)
        for nome, valor in [('layoutTarget','inner'),('xMode','edge'),('yMode','edge'),('wMode','factor'),('hMode','factor'),('x','0'),('y','0'),('w','1'),('h','1')]:
            el = OxmlElement('c:'+nome); el.set('val',valor); manual.append(el)
        plot.insert(0,layout)
    # Remover fundos/bordas predefinidos do Office, mantendo dados nativos.
    root = chart._chartSpace
    ns = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
    for existente in list(root.findall(ns+'spPr')): root.remove(existente)
    sp = OxmlElement('c:spPr'); fill = OxmlElement('a:solidFill')
    cor = OxmlElement('a:srgbClr'); cor.set('val', 'FFFFFF'); fill.append(cor); sp.append(fill)
    linha = OxmlElement('a:ln'); linha.append(OxmlElement('a:noFill')); sp.append(linha)
    root.find(ns+'chart').addnext(sp)
    for si, serie in enumerate(chart.series):
        serie.format.line.fill.background()
        for i, ponto in enumerate(serie.points):
            ponto.format.fill.solid()
            ponto.format.fill.fore_color.rgb = RGBColor.from_string(([VERDE if shape.name == 'cc-progresso-receitas' else CORAL, 'E6E8EA'][si] if shape.name.startswith('cc-progresso-') else CORES[i % len(CORES)]))
            ponto.format.line.fill.background()
    try:
        chart.value_axis.tick_labels.font.name = 'Arial'
        chart.value_axis.tick_labels.font.color.rgb = RGBColor.from_string(TINTA)
        chart.value_axis.tick_labels.number_format = '#,##0'
        chart.category_axis.tick_labels.font.name = 'Arial'
        chart.category_axis.tick_labels.font.color.rgb = RGBColor.from_string(TINTA)
        if chart.value_axis.has_major_gridlines:
            chart.value_axis.major_gridlines.format.line.color.rgb = RGBColor.from_string('D7E1DF')
            chart.value_axis.major_gridlines.format.line.width = Pt(.6)
    except ValueError:
        pass


def aplicar_estilo_visual(prs, animacoes=True, tema=None):
    """Aplica o estilo escolhido. Sem tema, usa o Neutro (predefinido)."""
    if tema is None:
        from temas import tema_neutro
        tema = tema_neutro()
    if tema.id == 'classico':
        _aplicar_classico(prs, animacoes)
    else:
        from powerpoint_moderno import aplicar_moderno
        aplicar_moderno(prs, animacoes, tema)


def _aplicar_classico(prs, animacoes=True):
    prs.slide_width = Inches(LARGURA); prs.slide_height = Inches(ALTURA)
    for numero, slide in enumerate(prs.slides):
        capa = numero == 0
        _materializar_paineis_classicos(slide)
        # Guardar a lista antes de acrescentar os fundos, que não recebem efeitos.
        conteudo = list(slide.shapes)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor.from_string(PAPEL)
        _fundo(slide, capa)
        entrada = []
        for shape in conteudo:
            if shape.has_text_frame:
                if capa and _capa(shape):
                    entrada.append(shape.shape_id); continue
                titulo = shape.top < Inches(1.1)
                rodape = shape.top >= Inches(6.5)
                for p in shape.text_frame.paragraphs:
                    p.font.name = 'Arial'
                    p.font.color.rgb = RGBColor.from_string(CINZA if rodape else TEXTO)
                    p.space_after = Pt(0)
                    if titulo:
                        p.font.bold = True
                        p.font.size = Pt(32 if len(shape.text) <= 65 else 28)
                    elif not rodape and p.font.size and p.font.size >= Pt(28):
                        p.font.bold = True
                        p.font.color.rgb = RGBColor.from_string({
                            'cc-receita': TURQUESA, 'cc-despesa': CORAL, 'cc-saldo': AZUL,
                            'cc-operador': TINTA
                        }.get(shape.name, TINTA))
                    if rodape: p.font.size = Pt(9)
                if (not rodape and not titulo and shape.text.strip()) or shape.name.startswith('cc-diagrama-'):
                    entrada.append(shape.shape_id)
            elif shape.has_table:
                _tabela(shape); entrada.append(shape.shape_id)
            elif shape.has_chart:
                _grafico(shape, numero); entrada.append(shape.shape_id)
        animar_slide(slide, entrada, animacoes)
