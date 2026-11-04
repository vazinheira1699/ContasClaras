"""Tema visual e animações nativas para as apresentações do ContasClaras.

Os efeitos PresentationML seguem a estrutura documentada pela Microsoft:
https://learn.microsoft.com/en-us/office/open-xml/presentation/working-with-animation
Textos, gráficos, tabelas e notas mantêm-se objetos editáveis.
"""
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

PAPEL = 'F8F7F2'
TINTA = '183642'
AZUL = '2878C7'
VERDE = '167A68'
CORAL = 'C45032'
ROXO = '7152AD'
AMARELO = 'F4CB57'
CLARO = 'E7F2EE'
CORES = [AZUL, CORAL, VERDE, ROXO, '946218', '397D8D']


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
            cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor.from_string(TINTA if i == 0 else ('FFFFFF' if i % 2 else CLARO))
            cell.margin_left = cell.margin_right = Inches(.09)
            for p in cell.text_frame.paragraphs:
                p.font.name = 'Aptos'; p.font.bold = i == 0
                p.font.color.rgb = RGBColor.from_string('FFFFFF' if i == 0 else (TINTA if j == 0 else VERDE))


def _grafico(shape, numero):
    chart = shape.chart
    chart.has_title = False
    # Remover fundos/bordas predefinidos do Office, mantendo dados nativos.
    root = chart._chartSpace
    ns = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
    for existente in list(root.findall(ns+'spPr')): root.remove(existente)
    sp = OxmlElement('c:spPr'); fill = OxmlElement('a:solidFill')
    cor = OxmlElement('a:srgbClr'); cor.set('val', PAPEL); fill.append(cor); sp.append(fill)
    linha = OxmlElement('a:ln'); linha.append(OxmlElement('a:noFill')); sp.append(linha)
    root.find(ns+'chart').addnext(sp)
    for serie in chart.series:
        serie.format.line.fill.background()
        for i, ponto in enumerate(serie.points):
            ponto.format.fill.solid()
            ponto.format.fill.fore_color.rgb = RGBColor.from_string(CORES[i % len(CORES)])
            ponto.format.line.fill.background()
    try:
        chart.value_axis.tick_labels.font.name = 'Aptos'
        chart.value_axis.tick_labels.font.color.rgb = RGBColor.from_string(TINTA)
        chart.value_axis.tick_labels.number_format = '#,##0'
        chart.category_axis.tick_labels.font.name = 'Aptos'
        chart.category_axis.tick_labels.font.color.rgb = RGBColor.from_string(TINTA)
        if chart.value_axis.has_major_gridlines:
            chart.value_axis.major_gridlines.format.line.color.rgb = RGBColor.from_string('D7E1DF')
            chart.value_axis.major_gridlines.format.line.width = Pt(.6)
    except ValueError:
        pass


def aplicar_estilo_visual(prs, animacoes=True):
    for numero, slide in enumerate(prs.slides):
        capa = numero == 0
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor.from_string(TINTA if capa else PAPEL)
        entrada = []
        for shape in list(slide.shapes):
            if shape.has_text_frame:
                titulo = shape.top < Inches(1.1)
                rodape = shape.top >= Inches(6.5)
                for p in shape.text_frame.paragraphs:
                    p.font.name = 'Aptos Display' if titulo else 'Aptos'
                    p.font.color.rgb = RGBColor.from_string(('FFFFFF' if not rodape else 'C8DAD6') if capa else TINTA)
                    if titulo:
                        p.font.bold = True
                        if len(shape.text) <= 48: p.font.size = Pt(36)
                    elif not rodape and p.font.size and p.font.size >= Pt(28):
                        p.font.bold = True
                        p.font.color.rgb = RGBColor.from_string(AMARELO if capa else {
                            'cc-receita': AZUL, 'cc-despesa': CORAL, 'cc-saldo': ROXO, 'cc-operador': TINTA
                        }.get(shape.name, CORES[numero % len(CORES)]))
                if not rodape and not titulo and shape.text.strip(): entrada.append(shape.shape_id)
            elif shape.has_table:
                _tabela(shape); entrada.append(shape.shape_id)
            elif shape.has_chart:
                _grafico(shape, numero); entrada.append(shape.shape_id)
        # Regra gráfica de secção e de progresso, sem números ou métricas adicionais.
        faixa = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(.65), Inches(1.22), Inches(1.0), Inches(.07))
        faixa.fill.solid(); faixa.fill.fore_color.rgb = RGBColor.from_string(AMARELO if capa else CORES[numero % len(CORES)])
        faixa.line.fill.background()
        faixa._element.spPr.append(OxmlElement('a:effectLst'))
        animar_slide(slide, entrada, animacoes)
