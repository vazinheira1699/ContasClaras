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
from pptx.util import Inches, Pt

from execucao import ROTULOS
from execucao_categorias import PedidoApresentacaoExecucao, validar_capitulos
from execucao_mapas import comparar_mapas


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

    def grafico(sl, categorias, montantes, x=.7, y=2, w=11.8, h=3.8):
        dados = CategoryChartData(); dados.categories = categorias
        dados.add_series('Montante (€)', [float(v) for v in montantes])
        chart = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), dados).chart
        chart.has_legend = False; chart.value_axis.minimum_scale = 0
        chart.value_axis.maximum_scale = float(max(montantes))*1.15 if max(montantes) else 1
        chart.value_axis.tick_labels.font.size = Pt(12)
        chart.category_axis.tick_labels.font.size = Pt(14)
        for ponto, cor in zip(chart.series[0].points, ['607D9B', verde]):
            ponto.format.fill.solid(); ponto.format.fill.fore_color.rgb = RGBColor.from_string(cor)

    sl = slide('Execução orçamental', notas=(
        f'{d.entidade}. Data de referência: {periodo}. Resumo acumulado do período indicado no documento. '
        'Não é uma prestação anual completa. A data de referência não é a data de impressão.\n'
        f'Entidade: página {d.fonte_entidade.pagina}: {d.fonte_entidade.excerto}\n'
        f'Data: página {d.fonte_data.pagina}: {d.fonte_data.excerto}'))
    texto(sl, d.entidade, .65, 1.7, 12, 1.4, 36, verde)
    texto(sl, f'Até {periodo}', .65, 3.35, 12, .9, 36)
    texto(sl, 'Receitas cobradas, despesas pagas e saldo anterior separado\nResumo das páginas selecionadas', .65, 4.7, 12, 1.3, 24)

    chaves = ['receita_cobrada', 'despesa_paga', 'saldo_anterior']
    sl = slide('Visão geral do período', chaves, 'O saldo da gerência anterior não é receita nova do período. Os três montantes têm natureza diferente e não devem ser somados sem explicitar a operação.')
    nomes = ['Receita cobrada\nsem saldo anterior', 'Despesa paga\n(total líquido)', 'Saldo da gerência\nanterior']
    for i, c in enumerate(chaves):
        x = .65 + i*4.2
        texto(sl, nomes[i], x, 2.0, 3.65, 1.05, 25)
        texto(sl, f'{formatar(valores[c])} €', x, 3.35, 3.65, .85, 32, verde).name = ['cc-receita', 'cc-despesa', 'cc-saldo'][i]
    texto(sl, 'O saldo anterior entra na composição do saldo de execução.\nMantém-se separado da receita cobrada no período.', .65, 5.1, 12, 1, 23)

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
        texto(sl, ' · '.join(f'{et}: {formatar(valores[c])} €' for et, c in zip(etiquetas, campos)), .65, 1.4, 12, .6, 22)
        frase_taxa = 'Não calculável: base zero' if taxa['percentagem'] is None else taxa['percentagem']+'%'
        texto(sl, frase_taxa, .65, 1.95, 3.1, .7, 36, verde)
        texto(sl, 'de execução' + (' da receita sem saldo anterior' if tipo == 'receitas' else ' da despesa face às dotações'), 3.8, 2.08, 8.8, .5, 21)
        if grupo:
            rubricas = [(r.designacao, converter(r.previsto, r.designacao), converter(r.executado, r.designacao)) for r in grupo.rubricas]
            rubricas.sort(key=lambda r: r[2], reverse=True)
            visiveis = rubricas if len(rubricas) <= 6 else rubricas[:5] + [('Restantes capítulos (agregado)', sum((r[1] for r in rubricas[5:]), Decimal(0)), sum((r[2] for r in rubricas[5:]), Decimal(0)))]
            tabela = sl.shapes.add_table(len(visiveis)+1, 3, Inches(.65), Inches(2.8), Inches(7.5), Inches(3.4)).table
            for col, width in zip(tabela.columns, [4.15, 1.65, 1.7]): col.width = Inches(width)
            for j, titulo_coluna in enumerate(['Capítulo', etiquetas[0]+' (€)', etiquetas[1]+' (€)']): tabela.cell(0,j).text = titulo_coluna
            for i, (nome, previsto, executado) in enumerate(visiveis, 1):
                tabela.cell(i,0).text = nome if len(nome) <= 65 else nome[:62]+'…'
                tabela.cell(i,1).text = formatar(previsto); tabela.cell(i,2).text = formatar(executado)
            for row in tabela.rows:
                for cell in row.cells:
                    cell.margin_top = cell.margin_bottom = Inches(.025)
                    for p in cell.text_frame.paragraphs:
                        p.font.name = 'Aptos'; p.font.size = Pt(14)
            grafico(sl, etiquetas, [valores[c] for c in campos], 8.4, 2.8, 4.2, 3.4)
            sl.notes_slide.notes_text_frame.text += '\n\nCapítulos completos (sem duplicar subtotais):\n' + '\n'.join(
                f'{r.codigo} {r.designacao}: previsto {r.previsto}; executado {r.executado} € | página {r.fonte.pagina}\n{r.fonte.excerto}' for r in grupo.rubricas)
            if len(rubricas) > 6:
                sl.notes_slide.notes_text_frame.text += '\nRestantes capítulos agrega: '+ '; '.join(r[0] for r in rubricas[5:])
        else:
            grafico(sl, etiquetas, [valores[c] for c in campos], y=2.8, h=3.4)
            sl.notes_slide.notes_text_frame.text += '\nCapítulos não incluídos neste resumo.'

    chaves = ['saldo_anterior', 'receita_cobrada', 'despesa_paga', 'saldo_execucao']
    sl = slide('Composição do saldo de execução', chaves,
               'Cálculo: saldo anterior + receita cobrada no período − despesa paga. O saldo não representa lucro, dívida ou todas as disponibilidades de tesouraria.')
    componentes = [('Saldo anterior', 'saldo_anterior'), ('Receita cobrada', 'receita_cobrada'), ('Despesa paga', 'despesa_paga')]
    for i, (nome, chave) in enumerate(componentes):
        x = .65 + i*4.25
        texto(sl, nome, x, 2.0, 3.3, .55, 24)
        texto(sl, f'{formatar(valores[chave])} €', x, 2.8, 3.3, .8, 30, verde).name = ['cc-saldo', 'cc-receita', 'cc-despesa'][i]
        if i < 2:
            texto(sl, '+' if i == 0 else '−', x+3.5, 2.8, .6, .8, 34).name = 'cc-operador'
    texto(sl, '=', .65, 4.6, .8, .9, 44).name = 'cc-operador'
    texto(sl, 'Saldo de execução', 1.55, 4.8, 5.3, .6, 26)
    texto(sl, f'{formatar(valores["saldo_execucao"])} €', 7.1, 4.55, 5.4, 1, 44, verde).name = 'cc-saldo'
    texto(sl, 'Saldo anterior + receita cobrada − despesa paga', .65, 6.0, 12, .4, 17)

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
    texto(sl, '\n'.join(f'{ROTULOS[c]} — página {d.campos[c].fonte.pagina}' for c in ROTULOS), .65, 1.5, 12, 3.7, 18)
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
