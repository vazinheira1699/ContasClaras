"""PowerPoint de execução, com gráficos/tabelas editáveis e fontes nas notas.

Mantém a biblioteca e o formato nativo usados pela aplicação existente.
"""
from decimal import Decimal
from io import BytesIO

from fastapi import HTTPException
from fastapi.responses import Response
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from execucao import ROTULOS
from execucao_categorias import PedidoApresentacaoExecucao, validar_capitulos
from execucao_mapas import comparar_mapas
from powerpoint_estilo import painel, TURQUESA, CORAL, AZUL, AMARELO, VERDE


def construir_powerpoint_execucao(pedido, converter, formatar, validar_resumo):
    if not pedido.confirmado:
        raise HTTPException(400, 'Confirme a revisão dos valores, colunas, período e fontes antes de exportar.')
    calculos = validar_resumo(pedido)
    if not calculos['coincide']:
        raise HTTPException(400, 'Os totais ou o saldo de execução não coincidem. Corrija antes de exportar.')
    conferencia_mapas = None
    if pedido.mapas_solicitados or pedido.mapas is not None:
        if pedido.mapas is None or pedido.pdf_sha256 is None:
            raise HTTPException(400, 'Volte a conferir os mapas detalhados antes de exportar, ou retire explicitamente essa conferência.')
        conferencia_mapas = comparar_mapas(pedido, pedido.mapas, converter, formatar, pedido.pdf_sha256)
        if not conferencia_mapas['coincide']:
            raise HTTPException(400, 'Existem diferenças entre os mapas detalhados e o resumo. Reveja-as antes de exportar.')
    if (pedido.receitas is None) != (pedido.despesas is None):
        raise HTTPException(400, 'Envie ambos os grupos de capítulos ou nenhum.')
    for tipo in ('receitas', 'despesas'):
        grupo = getattr(pedido, tipo)
        if grupo:
            if grupo.tipo != tipo or not validar_capitulos(pedido, grupo, converter, formatar)['coincide']:
                raise HTTPException(400, f'As duas somas dos capítulos de {tipo} devem coincidir antes de exportar.')
    d = pedido.dados
    valores = {c: converter(m.valor, ROTULOS[c]) for c, m in d.campos.items()}
    periodo = d.data_referencia.strftime('%d/%m/%Y')
    prs = Presentation()
    prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
    prs.core_properties.title = f'Execução até {periodo} — {d.entidade}'
    prs.core_properties.author = 'ContasClaras'
    prs.core_properties.subject = 'Resumo de execução parcial; valores revistos na aplicação'
    verde, escuro = '12695C', '172B4D'

    def texto(slide, conteudo, x, y, w, h, tamanho=22, cor=escuro):
        shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = shape.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = Inches(.03)
        frame.margin_top = frame.margin_bottom = Inches(.03)
        for i, linha in enumerate(conteudo.split('\n')):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.text = linha; p.font.name = 'Aptos'; p.font.size = Pt(tamanho)
            p.font.color.rgb = RGBColor.from_string(cor); p.space_after = Pt(10)
        return shape

    def fonte_campos(chaves):
        return '\n'.join(f'{ROTULOS[c]}: {formatar(valores[c])} € | página {d.campos[c].fonte.pagina}\n{d.campos[c].fonte.excerto}' for c in chaves)

    def slide(titulo, chaves=(), notas='', paginas=None):
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        numero = len(prs.slides)
        texto(sl, titulo, .65, .4, 12, .9, 32, verde)
        pags = sorted(set(paginas or [d.campos[c].fonte.pagina for c in chaves] or pedido.paginas))
        fonte = f'Fonte: {pedido.ficheiro} | Páginas {", ".join(map(str, pags))}'
        texto(sl, fonte, .65, 6.65, 12, .35, 12)
        texto(sl, f'Execução parcial até {periodo} · {numero}/6', .65, 7.05, 12, .3, 12)
        sl.notes_slide.notes_text_frame.text = (notas + '\n\n' + fonte + '\n' + fonte_campos(chaves))
        return sl

    def progresso(sl, previsto, executado, tipo, y, altura=.45):
        dados = CategoryChartData(); dados.categories = ['Execução']
        dados.add_series('Cobrado' if tipo == 'receitas' else 'Pago', [float(executado)])
        dados.add_series('Diferença positiva face ao previsto', [float(max(previsto-executado, Decimal(0)))])
        shape = sl.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, Inches(.98), Inches(y), Inches(11.45), Inches(altura), dados)
        shape.name = 'cc-progresso-'+tipo
        chart = shape.chart; chart.has_legend = False; chart.has_title = False
        chart.value_axis.minimum_scale = 0; chart.value_axis.maximum_scale = float(max(previsto,executado,Decimal(1)))
        chart.value_axis.visible = False; chart.category_axis.visible = False
        chart.value_axis.has_major_gridlines = False
        chart.plots[0].gap_width = 0; chart.plots[0].overlap = 100
        return shape

    sl = slide('Execução orçamental\nem foco', notas=(
        f'{d.entidade}. Data de referência: {periodo}. Resumo acumulado do período indicado no documento. '
        'Não é uma prestação anual completa. A data de referência não é a data de impressão.\n'
        f'Entidade: página {d.fonte_entidade.pagina}: {d.fonte_entidade.excerto}\n'
        f'Data: página {d.fonte_data.pagina}: {d.fonte_data.excerto}'))
    sl.shapes[0].name = 'cc-capa-titulo'
    texto(sl, 'Ponto de situação financeira\n'+d.entidade, .65, 1.7, 12, 1.4, 36, verde).name = 'cc-capa-entidade'
    texto(sl, f'Até {periodo}', .65, 3.35, 12, .9, 36).name = 'cc-capa-periodo'
    texto(sl, 'Receitas cobradas, despesas pagas e saldo anterior separado\nResumo das páginas selecionadas', .65, 4.7, 12, 1.3, 24).name = 'cc-capa-descricao'

    chaves = ['receita_cobrada', 'despesa_paga', 'saldo_anterior']
    sl = slide('Visão geral do período', chaves, 'O saldo da gerência anterior não é receita nova do período. Os três montantes têm natureza diferente e não devem ser somados sem explicitar a operação.')
    nomes = ['Receita cobrada\nsem saldo anterior', 'Despesa paga\n(total líquido)', 'Saldo da gerência\nanterior']
    for i, c in enumerate(chaves):
        x = .65 + i*4.15
        painel(sl, x, 1.65, 3.85, 3.6)
        etiqueta = texto(sl, nomes[i], x+.3, 2.03, 3.25, .95, 23)
        montante = f'{formatar(valores[c])} €'
        valor = texto(sl, montante, x+.25, 3.25, 3.35, .85, 29 if len(montante) <= 15 else 22, verde)
        valor.name = ['cc-receita', 'cc-despesa', 'cc-saldo'][i]
        nota = ['Exclui o saldo anterior.', 'Pagamentos líquidos totais.', 'Valor transitado da gerência anterior.'][i]
        detalhe = texto(sl, nota, x+.30, 4.25, 3.25, .65, 16)
        for shape in (etiqueta,valor,detalhe):
            for par in shape.text_frame.paragraphs: par.alignment = PP_ALIGN.CENTER
    texto(sl, 'O saldo anterior entra na composição do saldo de execução.\nMantém-se separado da receita cobrada no período.', .85, 5.55, 11.7, .7, 20)

    for tipo, titulo, campos, etiquetas, indice_taxa in [
        ('receitas', 'Receitas: previsto e cobrado', ['receita_prevista', 'receita_cobrada'], ['Previsto', 'Cobrado'], 0),
        ('despesas', 'Despesas: dotações e pago', ['dotacoes_despesa', 'despesa_paga'], ['Dotações', 'Pago'], 2),
    ]:
        grupo = getattr(pedido, tipo)
        taxa = calculos['taxas'][indice_taxa]
        nota = ('Receitas excluem saldo de gerência anterior. ' if tipo == 'receitas' else 'Dotações não estão identificadas como orçamento inicial. ')
        nota += f"Taxa: {taxa['numerador']} / {taxa['denominador']} × 100. "
        nota += 'Não interpretar a percentagem como avaliação da qualidade da gestão. Escala do gráfico iniciada em zero.'
        sl = slide(titulo, campos, nota, paginas=sorted(set((grupo.paginas if grupo else []) + [d.campos[c].fonte.pagina for c in campos])))
        tem_grupo = grupo is not None
        y_painel, h_painel = (1.40, 1.85) if tem_grupo else (2.05, 2.30)
        painel(sl, .65, y_painel, 12.1, h_painel)
        texto(sl, f'{etiquetas[1]}: {formatar(valores[campos[1]])} €', 1.0, y_painel+.25, 6.0, .6, 24, verde).name = 'cc-receita' if tipo == 'receitas' else 'cc-despesa'
        texto(sl, f'{etiquetas[0]}: {formatar(valores[campos[0]])} €', 7.2, y_painel+.28, 5.1, .45, 18)
        frase_taxa = '—' if taxa['percentagem'] is None else taxa['percentagem']+'%'
        texto(sl, frase_taxa, 1.0, y_painel+.85, 2.1, .5, 28, verde)
        descricao_taxa = ('Taxa não calculável: base zero.' if taxa['percentagem'] is None else
                         ('de execução da receita sem saldo anterior' if tipo == 'receitas' else 'de execução da despesa face às dotações'))
        texto(sl, descricao_taxa, 3.05, y_painel+.94, 9.1, .35, 17)
        progresso(sl, valores[campos[0]], valores[campos[1]], tipo, y_painel+h_painel-.53, .40)
        if valores[campos[1]] > valores[campos[0]]:
            texto(sl, 'Executado superior ao previsto.', .98, 6.33, 11.45, .25, 12)
        if grupo:
            rubricas = [(r.designacao, converter(r.previsto, r.designacao), converter(r.executado, r.designacao)) for r in grupo.rubricas]
            rubricas.sort(key=lambda r: r[2], reverse=True)
            visiveis = rubricas if len(rubricas) <= 6 else rubricas[:5] + [('Restantes capítulos (agregado)', sum((r[1] for r in rubricas[5:]), Decimal(0)), sum((r[2] for r in rubricas[5:]), Decimal(0)))]
            painel(sl, .65, 3.38, 12.1, 3.00)
            tabela = sl.shapes.add_table(len(visiveis)+1, 3, Inches(.98), Inches(3.61), Inches(11.45), Inches(2.5)).table
            for col, width in zip(tabela.columns, [6.55, 2.45, 2.45]): col.width = Inches(width)
            for j, titulo_coluna in enumerate(['Capítulo', etiquetas[0]+' (€)', etiquetas[1]+' (€)']): tabela.cell(0,j).text = titulo_coluna
            for i, (nome, previsto, executado) in enumerate(visiveis, 1):
                tabela.cell(i,0).text = nome if len(nome) <= 65 else nome[:62]+'…'
                tabela.cell(i,1).text = formatar(previsto); tabela.cell(i,2).text = formatar(executado)
            for row in tabela.rows:
                for cell in row.cells:
                    cell.margin_top = cell.margin_bottom = Inches(.025)
                    for p in cell.text_frame.paragraphs:
                        p.font.name = 'Arial'; p.font.size = Pt(13)
            sl.notes_slide.notes_text_frame.text += '\n\nCapítulos completos (sem duplicar subtotais):\n' + '\n'.join(
                f'{r.codigo} {r.designacao}: previsto {r.previsto}; executado {r.executado} € | página {r.fonte.pagina}\n{r.fonte.excerto}' for r in grupo.rubricas)
            if len(rubricas) > 6:
                sl.notes_slide.notes_text_frame.text += '\nRestantes capítulos agrega: '+ '; '.join(r[0] for r in rubricas[5:])
        else:
            painel(sl, .65, 5.05, 12.1, 1.1)
            texto(sl, 'Receitas previstas e cobradas têm significados diferentes. Saldo anterior separado.' if tipo == 'receitas' else 'Dotações e pagamentos têm significados diferentes. Total pago inclui períodos anteriores.', .98, 5.34, 11.4, .5, 18)
            sl.notes_slide.notes_text_frame.text += '\nCapítulos não incluídos neste resumo.'

    chaves = ['saldo_anterior', 'receita_cobrada', 'despesa_paga', 'saldo_execucao']
    sl = slide('Composição do saldo de execução', chaves,
               'Cálculo: saldo anterior + receita cobrada no período − despesa paga. O saldo não representa lucro, dívida ou todas as disponibilidades de tesouraria.')
    # Diagrama financeiro editável, na composição em degraus da referência.
    # O eixo inclui zero e eventuais saldos negativos, sem arredondar os rótulos.
    anterior, cobrado, pago = [valores[k] for k in ('saldo_anterior','receita_cobrada','despesa_paga')]
    saldo = valores['saldo_execucao']; acumulado = anterior+cobrado
    minimo, maximo = min(Decimal(0),saldo), max(Decimal(0),anterior,acumulado,saldo)
    intervalo = maximo-minimo or Decimal(1)
    def nivel(v): return 2.05+float((maximo-v)/intervalo)*3.05
    componentes = [('Saldo anterior',Decimal(0),anterior,anterior,AZUL,'saldo_anterior'),
                   ('Receita cobrada',anterior,acumulado,cobrado,VERDE,'receita_cobrada'),
                   ('Despesa paga',saldo,acumulado,pago,AMARELO,'despesa_paga'),
                   ('Saldo de execução',Decimal(0),saldo,saldo,TURQUESA if saldo >= 0 else CORAL,'saldo_execucao')]
    for i,(nome,base,fim,valor,cor,chave) in enumerate(componentes):
        x = .85+i*3.17; topo, baixo = min(nivel(base),nivel(fim)), max(nivel(base),nivel(fim))
        if i < 3:
            ligacao = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x+2.4), Inches(nivel(fim if i < 2 else saldo)), Inches(x+3.17), Inches(nivel(fim if i < 2 else saldo)))
            ligacao.line.color.rgb = RGBColor.from_string('A8ABAF'); ligacao.line.width = Pt(1)
            ligacao.line.dash_style = MSO_LINE_DASH_STYLE.ROUND_DOT
        if valor != 0:
            barra = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(topo), Inches(2.40), Inches(baixo-topo))
            barra.name = 'cc-diagrama-'+chave; barra.adjustments[0] = .04
            barra.fill.solid(); barra.fill.fore_color.rgb = RGBColor.from_string(cor); barra.line.fill.background()
        sinal = '−' if chave == 'despesa_paga' else ('+' if chave != 'saldo_execucao' else '')
        etiqueta_valor = f'{sinal}{formatar(valor)} €'
        rotulo = texto(sl, etiqueta_valor, x-.10, max(1.45,topo-.48), 2.65, .43, min(22,max(14,38-len(etiqueta_valor))))
        for par in rotulo.text_frame.paragraphs: par.alignment = PP_ALIGN.CENTER; par.font.bold = True
        etiqueta = texto(sl, nome, x-.10, 5.38, 2.65, .63, 18)
        for par in etiqueta.text_frame.paragraphs: par.alignment = PP_ALIGN.CENTER
    texto(sl, 'Saldo anterior + receita cobrada − despesa paga = saldo de execução', .85, 6.1, 12, .35, 16)

    paginas_fontes = list(pedido.paginas)
    if conferencia_mapas:
        paginas_fontes += pedido.mapas.receitas.paginas + pedido.mapas.despesas.paginas
    sl = slide('Fontes e limites', list(ROTULOS),
               'Os cálculos são recalculados no servidor. As verificações aritméticas não certificam a correspondência entre valor e coluna. Não inferir causas de variações, qualidade da gestão, dívida ou lucro.\n' + '\n'.join(d.observacoes), paginas=paginas_fontes)
    if conferencia_mapas:
        notas = ['Conferência adicional dos mapas detalhados — totais coincidentes.']
        for mapa in (pedido.mapas.receitas, pedido.mapas.despesas):
            notas.append(f'{mapa.tipo}: páginas {", ".join(map(str, mapa.paginas))}; data final {mapa.data_referencia}; data inicial {mapa.data_inicial or "não preenchida"}.')
            for fonte in mapa.cabecalhos + [mapa.total.fonte] + ([mapa.saldo_anterior.fonte] if mapa.saldo_anterior else []):
                notas.append(f'Página {fonte.pagina}:\n{fonte.excerto}')
        for v in conferencia_mapas['verificacoes']:
            notas.append(f'{v["nome"]}: mapa {v["mapa"]} €; resumo {v["resumo"]} €; diferença {v["diferenca"]} €. {v["formula"]}.')
        for v in conferencia_mapas['internos']:
            notas.append(f'{v["nome"]}: períodos anteriores {v["anteriores"]} € + corrente {v["corrente"]} € = {v["calculado"]} €; total publicado {v["publicado"]} €. Página {v["fonte"]["pagina"]}.')
        for t in conferencia_mapas['taxas']:
            notas.append(f'{t["nome"]}: taxa publicada (período corrente) {t["publicada"]}%; corrente {t["numerador_corrente"]} / {t["base"]} = {t["calculada_corrente"] or "não calculável"}%; total {t["numerador_total"]} / {t["base"]} = {t["calculada_total"] or "não calculável"}%. Página {t["fonte"]["pagina"]}.')
        notas.extend(conferencia_mapas['observacoes'])
        sl.notes_slide.notes_text_frame.text += '\n\n' + '\n'.join(notas)
    else:
        sl.notes_slide.notes_text_frame.text += '\n\nMapas detalhados não conferidos nesta apresentação. Apenas resumo e eventuais capítulos revistos.'
    painel(sl, .65, 1.40, 12.1, 3.90)
    texto(sl, '\n'.join(f'{ROTULOS[c]} — página {d.campos[c].fonte.pagina}' for c in ROTULOS), 1.0, 1.72, 11.4, 3.15, 17)
    estado_mapas = 'Totais dos mapas conferidos; taxas e bases nas notas.' if conferencia_mapas else 'Mapas detalhados não conferidos.'
    texto(sl, 'Período parcial. Saldo anterior separado da receita do período.\n' + estado_mapas + ' Fontes e cálculos completos nas notas.', .65, 5.45, 12, 1, 19)
    from powerpoint_estilo import aplicar_estilo_visual
    aplicar_estilo_visual(prs, pedido.animacoes)
    saida = BytesIO(); prs.save(saida)
    return saida.getvalue()


def criar_rota_powerpoint(app, converter, formatar, validar_resumo):
    @app.post('/gerar-powerpoint-execucao')
    def gerar(pedido: PedidoApresentacaoExecucao):
        return Response(construir_powerpoint_execucao(pedido, converter, formatar, validar_resumo),
            media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation',
            headers={'Content-Disposition': f'attachment; filename="ContasClaras-execucao-{pedido.dados.data_referencia}.pptx"'})
