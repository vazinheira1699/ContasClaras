"""Apresentação simples do percurso único: valores confirmados, breve análise e fontes.

Capa, valores principais, indicadores calculados, listas (com gráfico quando os
valores são comparáveis), análise, contas conferidas e fontes, regras e limites.
Usa o estilo visual existente; textos, tabelas e gráficos ficam editáveis.
"""
import json
from datetime import date
from io import BytesIO
from math import ceil

from pptx import Presentation
from pptx.chart.data import CategoryChartData
import re

from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

from documento_ia import decimal, unidade_texto
from powerpoint_estilo import ALTURA, AZUL, CLARO, LARGURA, TURQUESA, aplicar_estilo_visual, painel


def _data(texto):
    return date.fromisoformat(texto).strftime('%d/%m/%Y')


def _lotes(itens, altura_max=4.1, largura_chars=46):
    lotes, lote, altura = [], [], .42
    for item in itens:
        h = max(.36, ceil(len(item['rotulo']) / largura_chars) * .24 + .1)
        if altura + h > altura_max and lote:
            lotes.append(lote)
            lote, altura = [], .42
        lote.append((item, h))
        altura += h
    if lote:
        lotes.append(lote)
    return lotes


def construir(a, texto=None, animacoes=True, tema=None, comparacoes=None):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(LARGURA), Inches(ALTURA)
    ident = a['identificacao']
    titulo_doc = ident['tipo_documento'] or a['regras']['nome']
    prs.core_properties.title = f'{titulo_doc} — {ident["entidade"]}'
    prs.core_properties.author = 'ContasClaras'
    prs.core_properties.subject = 'Valores confirmados com fontes e revisão humana'
    valores = [v for v in a['valores'] if v['estado'] == 'conferido']
    folhas = a['formato'] == 'xlsx'
    regras_txt = f'Regras revistas em {_data(a["regras"]["revisto_em"])}'

    def caixa(sl, t, x, y, w, h, tamanho=22, nome=None):
        sh = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if nome:
            sh.name = nome
        sh.text_frame.word_wrap = True
        sh.text_frame.margin_top = sh.text_frame.margin_bottom = Inches(.03)
        for i, linha in enumerate(t.split('\n')):
            p = sh.text_frame.paragraphs[0] if i == 0 else sh.text_frame.add_paragraph()
            p.text = linha
            p.font.size = Pt(tamanho)
            p.space_after = Pt(8)
        return sh

    def fontes_txt(paginas):
        ps = sorted(set(paginas))
        if not ps:
            return f'Fonte: {a["ficheiro"]}'
        return f'Fonte: {a["ficheiro"]} · ' + ('Folhas ' if folhas else 'Páginas ') + ', '.join(map(str, ps))

    def base(titulo, paginas, notas):
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        caixa(sl, titulo, .65, .38, 12.1, .9, 32)
        origem = fontes_txt(paginas)
        caixa(sl, origem, .65, 6.67, 12.1, .45, 9)
        caixa(sl, f'Valores confirmados na revisão · {regras_txt}', .65, 7.12, 12.1, .22, 9)
        sl.notes_slide.notes_text_frame.text = (notas + '\n\n' + origem).strip()
        return sl

    def tabela(sl, linhas, cabecalho, larguras, x, y, alturas):
        t = sl.shapes.add_table(len(linhas) + 1, len(cabecalho), Inches(x), Inches(y), Inches(sum(larguras)), Inches(.42 + sum(alturas))).table
        t.rows[0].height = Inches(.42)
        for row, h in zip(list(t.rows)[1:], alturas):
            row.height = Inches(h)
        for c, w in zip(t.columns, larguras):
            c.width = Inches(w)
        for j, h in enumerate(cabecalho):
            t.cell(0, j).text = h
        for i, linha in enumerate(linhas, 1):
            for j, v in enumerate(linha):
                t.cell(i, j).text = v
        for row in t.rows:
            for cell in row.cells:
                for p in cell.text_frame.paragraphs:
                    p.font.size = Pt(13 if len(linhas) > 7 else 15)
        return t

    def notas_valores(vs):
        return '\n'.join(f'{v["rotulo"]}: {v["valor"]}{unidade_texto(v["unidade"])}. {v["fonte"]["titulo"]}. Excerto: {v["fonte"]["excerto"]}' for v in vs)

    todas = [v['fonte']['pagina'] for v in valores]

    def narrativa(texto, comparacoes):
        """Diapositivos para o público: cada tema com um gráfico ou números em destaque e o comentário da análise."""
        secoes = (texto or {}).get('secoes') or {}
        por_id = {v['id']: v for v in valores if not v['grupo']}
        ind = {i['id']: i for i in a['indicadores']}
        ag = {x['id']: x for x in a.get('agregados') or []}
        primaria = RGBColor.from_string(getattr(tema, 'primaria', None) or TURQUESA)
        secundaria = RGBColor.from_string(getattr(tema, 'secundaria', None) or AZUL)
        fundo_barra = RGBColor.from_string(getattr(tema, 'painel', None) or CLARO)

        def un(i):
            return unidade_texto(i['unidade']).replace(' pontos percentuais', ' p.p.')

        def frase(i):
            return (i['leitura'][:1].upper() + i['leitura'][1:] + '.') if i and i.get('leitura') else ''

        def comentario(sl, chave, alternativa='', x=8.45, y=1.5, w=4.3, h=4.75):
            texto_c = (secoes.get(chave) or '').strip() or alternativa.strip()
            if texto_c:
                painel(sl, x - .15, y - .1, w + .3, h + .2)
                caixa(sl, texto_c, x + .05, y + .1, w - .1, h - .2, 18 if len(texto_c) < 260 else 16 if len(texto_c) < 420 else 14)

        def cartao(sl, x, y, w, h, titulo, valor, nota=''):
            painel(sl, x, y, w, h)
            caixa(sl, titulo, x + .2, y + .12, w - .4, .62, 13)
            caixa(sl, valor, x + .2, y + .68, w - .4, .62, 24 if len(valor) < 16 else 20)
            if nota:
                caixa(sl, nota, x + .2, y + 1.32, w - .4, max(.3, h - 1.42), 11)

        def barra(sl, x, y, w, h, cor):
            s = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(max(w, .02)), Inches(h))
            s.fill.solid(); s.fill.fore_color.rgb = cor; s.line.fill.background(); s.shadow.inherit = False
            return s

        def montante(v):
            return v['valor'] + unidade_texto(v['unidade'])

        # 1. Em resumo
        candidatos = [('Receita cobrada', por_id.get('receita_cobrada'), ind.get('ritmo_receita')),
                      ('Despesa paga', por_id.get('despesa_paga'), ind.get('ritmo_despesa')),
                      ('Saldo do período', ind.get('saldo_periodo'), ind.get('saldo_periodo')),
                      ('Saldo para o período seguinte', por_id.get('saldo_execucao'), None),
                      ('Orçamento da receita', por_id.get('receita_total_prevista'), ind.get('variacao_orcamento')),
                      ('Orçamento da despesa', por_id.get('despesa_total_prevista'), None),
                      ('Ativo total', por_id.get('ativo_total'), None), ('Património líquido', por_id.get('patrimonio_liquido'), None),
                      ('Passivo total', por_id.get('passivo_total'), None)]
        kpis = [(r, v, i) for r, v, i in candidatos if v][:4]
        mensagens = (texto or {}).get('pontos') or [frase(i) for i in sorted(a['indicadores'], key=lambda i: i.get('tom') != 'positivo') if i.get('leitura')][:4]
        if kpis or mensagens:
            sl = base((texto or {}).get('titulo') or 'Em resumo', todas, 'Números em destaque e mensagens-chave da análise.')
            if kpis:
                w = 12.1 / len(kpis)
                for k, (r, v, i) in enumerate(kpis):
                    cartao(sl, .65 + k * w + .08, 1.45, w - .16, 2.05, r, montante(v) if 'estado' in v else v['valor'] + un(v), frase(i))
            if mensagens:
                cx = caixa(sl, '\n'.join('• ' + m for m in mensagens), .9, 3.8 if kpis else 1.6, 11.6, 2.6 if kpis else 4.6, 18 if len(' '.join(mensagens)) < 420 else 16)
                cx.name = 'cc-pontos-resumo'

        # 2. Receita: de onde vem
        total_r = por_id.get('receita_cobrada') or por_id.get('receita_total_prevista')
        transf = ag.get('transferencias_cobradas') or ag.get('transferencias_previstas')
        proprias = ag.get('receitas_proprias_cobradas') or ag.get('receitas_proprias_previstas')
        if total_r and transf and proprias:
            partes = [('Transferências do Estado e de outras entidades', float(decimal(transf['valor']))), ('Receitas próprias', float(decimal(proprias['valor'])))]
            outras = float(decimal(total_r['valor'])) - partes[0][1] - partes[1][1]
            if outras > float(decimal(total_r["valor"])) * .01:  # só se for pelo menos 1% da receita
                partes.append(('Outras receitas', outras))
            sl = base('De onde vem a receita', todas, 'Repartição da receita pelos códigos do classificador económico (DL 26/2002), calculada pela aplicação.')
            dados = CategoryChartData()
            dados.categories = [n for n, _ in partes]
            dados.add_series('Receita', [v for _, v in partes])
            g = sl.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(.75), Inches(1.45), Inches(7.3), Inches(4.85), dados).chart
            g.has_legend = True; g.legend.position = XL_LEGEND_POSITION.BOTTOM; g.legend.include_in_layout = False; g.legend.font.size = Pt(12)
            pl = g.plots[0]; pl.has_data_labels = True
            pl.data_labels.show_percentage = True; pl.data_labels.show_value = False; pl.data_labels.number_format = '0%'
            pl.data_labels.number_format_is_linked = False; pl.data_labels.font.size = Pt(14)
            comentario(sl, 'receita', ' '.join(filter(None, [frase(ind.get('peso_transferencias')) or frase(ind.get('peso_transferencias_previstas')),
                                                              f'Receita: {montante(total_r)}.'])))

        # 3. Despesa: em que se aplica
        gd = 'despesa_paga_capitulo' if any(v['grupo'] == 'despesa_paga_capitulo' for v in valores) else 'despesa_prevista_capitulo'
        linhas_d = sorted((v for v in valores if v['grupo'] == gd), key=lambda v: -decimal(v['valor']))[:7]
        if len(linhas_d) >= 2:
            sl = base('Em que se aplica a despesa', [v['fonte']['pagina'] for v in linhas_d], notas_valores(linhas_d))
            dados = CategoryChartData()
            dados.categories = [re.sub(r'^\s*\d{2,10}\s*[-–.:]?\s*', '', v['rotulo'])[:34] for v in reversed(linhas_d)]
            dados.add_series('Despesa', [float(decimal(v['valor'])) for v in reversed(linhas_d)])
            g = sl.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(.75), Inches(1.45), Inches(7.3), Inches(4.85), dados).chart
            g.has_legend = False
            pl = g.plots[0]; pl.has_data_labels = True; pl.data_labels.number_format = '#,##0 €'; pl.data_labels.number_format_is_linked = False
            pl.data_labels.font.size = Pt(11)
            g.category_axis.tick_labels.font.size = Pt(11); g.value_axis.visible = False
            g.value_axis.has_major_gridlines = False
            comentario(sl, 'despesa', frase(ind.get('peso_pessoal')))

        # 4. Execução face ao tempo decorrido
        barras = [(r, ind.get(i)) for r, i in (('Tempo decorrido do ano', 'tempo_decorrido'), ('Receita cobrada', 'taxa_execucao_receita'),
                                              ('Despesa paga', 'taxa_execucao_despesa'), ('Investimento', 'execucao_investimento'))]
        barras = [(r, i) for r, i in barras if i]
        if len(barras) >= 2:
            sl = base('Execução do orçamento', todas, 'Percentagens calculadas pela aplicação: valor executado sobre o valor previsto para o ano.')
            for k, (r, i) in enumerate(barras):
                y = 1.75 + k * 1.12
                caixa(sl, r, .8, y - .08, 2.7, .55, 16)
                barra(sl, 3.5, y, 3.7, .42, fundo_barra)
                barra(sl, 3.5, y, 3.7 * min(float(decimal(i['valor'])), 100) / 100, .42, secundaria if i['id'] == 'tempo_decorrido' else primaria)
                caixa(sl, i['valor'] + '%', 7.25, y - .08, 1.1, .55, 16)
            comentario(sl, 'execucao', ' '.join(filter(None, [frase(ind.get('ritmo_receita')), frase(ind.get('ritmo_despesa'))])))

        # 5. Saldo e tesouraria
        eq = [(r, por_id.get(i)) for r, i in (('Saldo do ano anterior', 'saldo_anterior'), ('+ Receita cobrada', 'receita_cobrada'),
                                             ('− Despesa paga', 'despesa_paga'), ('= Saldo', 'saldo_execucao'))]
        teso = [(r, por_id.get(i)) for r, i in (('Disponibilidades de tesouraria', 'disponibilidades'), ('Compromissos assumidos', 'compromissos_assumidos'),
                                               ('Obrigações por pagar', 'obrigacoes_por_pagar'))]
        eq, teso = [x for x in eq if x[1]], [x for x in teso if x[1]]
        if len(eq) >= 3:
            sl = base('Saldo e tesouraria', todas, 'Saldo: saldo do ano anterior + receita cobrada − despesa paga. Valores confirmados no documento.')
            w = 12.1 / len(eq)
            for k, (r, v) in enumerate(eq):
                cartao(sl, .65 + k * w + .08, 1.45, w - .16, 1.5, r, montante(v))
            if teso:
                w = 12.1 / len(teso)
                for k, (r, v) in enumerate(teso):
                    cartao(sl, .65 + k * w + .08, 3.15, w - .16, 1.4, r, montante(v))
            texto_s = (secoes.get('saldo') or '').strip() or frase(ind.get('saldo_periodo'))
            if texto_s:
                caixa(sl, texto_s, .85, 4.8 if teso else 3.3, 11.7, 1.4, 17)

        # 6. Investimento
        cartoes_i = [(r, x) for r, x in (('Previsto para investimento', ag.get('despesa_capital_dotacoes') or ag.get('despesa_capital_prevista_cap')),
                                         ('Investimento pago', ag.get('despesa_capital_paga')),
                                         ('Execução do investimento', ind.get('execucao_investimento')),
                                         ('Peso no orçamento', ind.get('peso_investimento_previsto'))) if x]
        projetos = [v for v in valores if v['grupo'] == 'outros_valores'
                    and re.search(r'invest|obra|projet|requalifica|constru|equipamento|plurianual|ppi', v['rotulo'], re.I)][:5]
        if cartoes_i or projetos:
            sl = base('Investimento', [v['fonte']['pagina'] for v in projetos] or todas, notas_valores(projetos) or 'Despesa de capital (agrupamentos 07 a 11).')
            for k, (r, x) in enumerate(cartoes_i[:3]):
                cartao(sl, .75, 1.45 + k * 1.55, 7.3, 1.4, r, x['valor'] + un(x))
            if projetos:
                y0 = 1.45 + min(len(cartoes_i), 3) * 1.55
                caixa(sl, '\n'.join(f'• {v["rotulo"]}: {montante(v)}' for v in projetos), .85, y0, 7.1, max(.8, 6.3 - y0), 14)
            comentario(sl, 'investimento', frase(ind.get('ritmo_investimento')))

        # 7. Comparação com o ano anterior
        homologos = [i for i in (ind.get('variacao_receita_corrente'), ind.get('variacao_despesa_corrente'), ind.get('variacao_orcamento')) if i]
        historia = (comparacoes or [])[:1]
        if homologos or historia:
            sl = base('Evolução', todas, 'Comparação com o mesmo período do ano anterior (demonstração do desempenho orçamental) e com leituras guardadas.')
            y = 1.45
            for i in homologos:
                cartao(sl, .75, y, 7.3, 1.4, i['rotulo'], i['valor'] + un(i), frase(i)); y += 1.55
            for c in historia:
                itens = [x for x in c['itens'] if x['unidade'] == 'EUR'][:max(0, int((6.3 - y) / .45) - 1)]
                if itens:
                    caixa(sl, f'Face a {c["comparacao"]} ({c["data"]}):', .85, y, 7.1, .45, 14)
                    caixa(sl, '\n'.join(f'• {x["valor"]}: {x["antes"]} € → {x["agora"]} €' for x in itens), .85, y + .45, 7.1, 6.3 - y - .45, 12)
            comentario(sl, 'comparacao')

        # 8. Conclusão
        if (secoes.get('conclusao') or '').strip():
            sl = base('Em conclusão', todas, 'Texto revisto antes da exportação; cada número foi comparado com os valores confirmados.')
            painel(sl, .65, 1.6, 12.1, 3.9)
            caixa(sl, secoes['conclusao'].strip(), 1.05, 1.95, 11.3, 3.3, 24 if len(secoes['conclusao']) < 300 else 20)

        sl = base('Anexos: os números em detalhe', todas, 'Valores confirmados, indicadores, quadros por capítulo, contas conferidas e fontes.')
        caixa(sl, 'Valores confirmados com a página de origem, indicadores calculados, quadros por capítulo, contas conferidas, regras e fontes.', .9, 2.2, 11.5, 1.6, 20)

    sl = base(titulo_doc, todas, a['nota'])
    sl.shapes[0].name = 'cc-capa-titulo'
    caixa(sl, ident['entidade'] or '—', 2.2, 3.8, 9, 1, 25, 'cc-capa-entidade')
    caixa(sl, ident['periodo'] or '', 3.4, 5.1, 6.6, .44, 16, 'cc-capa-periodo')
    caixa(sl, 'Situação financeira explicada: receita, despesa, execução, saldo e investimento', 2.2, 5.74, 9, .43, 13, 'cc-capa-descricao')
    narrativa(texto, comparacoes)

    principais = [v for v in valores if not v['grupo']]
    lotes = _lotes(principais)
    for n, lote in enumerate(lotes, 1):
        vs = [v for v, _ in lote]
        sufixo = f' ({n}/{len(lotes)})' if len(lotes) > 1 else ''
        sl = base('Valores principais' + sufixo, [v['fonte']['pagina'] for v in vs], notas_valores(vs))
        tabela(sl, [[v['rotulo'], v['valor'] + unidade_texto(v['unidade']),
                     ('Folha ' if folhas else 'P. ') + str(v['fonte']['pagina'])] for v in vs],
               ['Valor', 'Montante', 'Fonte'], [7.2, 3.3, 1.5], .75, 1.5, [h for _, h in lote])

    indicadores = a['indicadores']
    for n in range(0, len(indicadores), 7):
        parte = indicadores[n:n + 7]
        sufixo = f' ({n // 7 + 1}/{ceil(len(indicadores) / 7)})' if len(indicadores) > 7 else ''
        sl = base('Indicadores calculados' + sufixo, todas,
                  '\n'.join(f'{i["rotulo"]} = {i["formula"]} = {i["valor"]}{unidade_texto(i["unidade"])}. {i.get("explicacao", "")}' for i in parte)
                  + '\nCalculados pela aplicação a partir dos valores confirmados.')
        tabela(sl, [[i['rotulo'], i['valor'] + unidade_texto(i['unidade']).replace(' pontos percentuais', ' p.p.'), i.get('leitura') or '—'] for i in parte],
               ['Indicador', 'Valor', 'Leitura'], [5.2, 2.0, 4.8], .75, 1.5, [max(.42, ceil(max(len(i['rotulo']) / 42, len(i.get('leitura') or '') / 40)) * .26 + .12) for i in parte])

    agregados = a.get('agregados') or []
    if agregados:
        sl = base('Receita e despesa por tipo', todas,
                  '\n'.join(f'{x["rotulo"]}: {x["valor"]}{unidade_texto(x["unidade"])} (soma das linhas com os códigos {", ".join(x["codigos"])})' for x in agregados)
                  + '\nSomas calculadas pela aplicação, pelos códigos do classificador económico (Decreto-Lei n.º 26/2002).')
        tabela(sl, [[x['rotulo'], x['valor'] + unidade_texto(x['unidade'])] for x in agregados[:10]], ['Tipo', 'Montante'], [8.6, 3.4], .75, 1.5,
               [.42] * len(agregados[:10]))

    grupos = {}
    for v in valores:
        if v['grupo']:
            grupos.setdefault(v['grupo'], []).append(v)
    nomes = {g['id']: g['rotulo'] for g in a.get('grupos_regra', [])}
    em_listas = set()
    for lista in a.get('listas_regra', []):
        cols = [c for c in lista['colunas'] if c['id'] in grupos]
        if len(cols) < 2:
            continue
        em_listas.update(c['id'] for c in cols)
        linhas = {}
        for c in cols:
            for v in grupos[c['id']]:
                chave = v['id'][len(c['id']) + 1:]
                linhas.setdefault(chave, {'rotulo': v['rotulo'], 'paginas': set()})[c['id']] = v
                linhas[chave]['paginas'].add(v['fonte']['pagina'])
        ordem = [linhas[k] for k in sorted(linhas)]
        lotes = _lotes(ordem, 4.7, 40)
        for n, lote in enumerate(lotes, 1):
            parte = [x for x, _ in lote]
            sufixo = f' ({n}/{len(lotes)})' if len(lotes) > 1 else ''
            paginas = sorted({p for x in parte for p in x['paginas']})
            sl = base(lista['rotulo'] + sufixo, paginas, notas_valores([v for x in parte for c in cols if (v := x.get(c['id']))]))
            def taxa(x):
                a0, a1 = x.get(cols[0]['id']), x.get(cols[1]['id'])
                if not a0 or not a1 or not decimal(a0['valor']):
                    return '—'
                return f'{decimal(a1["valor"]) / decimal(a0["valor"]) * 100:.2f}%'.replace('.', ',')
            tabela(sl, [[x['rotulo'], *[(x[c['id']]['valor'] if c['id'] in x else '—') for c in cols], taxa(x)] for x in parte],
                   ['Linha', *[c['rotulo'] for c in cols], 'Execução'], [3.5, 1.6, 1.6, 1.05], .75, 1.5, [h for _, h in lote])
            dados = CategoryChartData()
            dados.categories = [x['rotulo'][:24] for x in parte]
            for c in cols:
                dados.add_series(c['rotulo'], [float(decimal(x[c['id']]['valor'])) if c['id'] in x else 0.0 for x in parte])
            chart = sl.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(8.6), Inches(1.5), Inches(4.15), Inches(4.8), dados).chart
            chart.has_legend = True
            chart.legend.include_in_layout = False
            chart.legend.font.size = Pt(9)
            chart.value_axis.tick_labels.font.size = Pt(8)
            chart.category_axis.tick_labels.font.size = Pt(8)

    for g, vs in grupos.items():
        if len(vs) < 2 or g in em_listas:
            continue
        total = sum((decimal(v['valor']) for v in vs), decimal('0'))
        comparaveis = len({v['unidade'] for v in vs}) == 1 and vs[0]['unidade'] in ('EUR', '') and g != 'outros_valores'
        lotes = _lotes(vs, 4.7, 44)
        for n, lote in enumerate(lotes, 1):
            parte = [v for v, _ in lote]
            sufixo = f' ({n}/{len(lotes)})' if len(lotes) > 1 else ''
            sl = base(nomes.get(g, g.replace('_', ' ').capitalize()) + sufixo, [v['fonte']['pagina'] for v in parte], notas_valores(parte))
            linhas = [[v['rotulo'], v['valor'] + unidade_texto(v['unidade']),
                       (f'{decimal(v["valor"]) / total * 100:.2f}%'.replace('.', ',') if total and comparaveis else '—')] for v in parte]
            tabela(sl, linhas, ['Linha', 'Montante', 'Peso'], [4.6, 2.3, 1.1], .75, 1.5, [h for _, h in lote])
            if comparaveis and len(parte) > 1:
                dados = CategoryChartData()
                dados.categories = [v['rotulo'][:28] for v in parte]
                dados.add_series('Montante', [float(decimal(v['valor'])) for v in parte])
                chart = sl.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(8.85), Inches(1.5), Inches(3.9), Inches(4.8), dados).chart
                chart.has_legend = False
                chart.value_axis.minimum_scale = min(0, min(float(decimal(v['valor'])) for v in parte))
                chart.value_axis.tick_labels.font.size = Pt(9)
                chart.category_axis.tick_labels.font.size = Pt(9)

    for comp in (comparacoes or [])[:2]:
        itens = comp['itens'][:9]
        sl = base(f'Evolução: {comp["comparacao"]} ({comp["data"]})', todas,
                  f'Comparação com a leitura confirmada de {comp["documento"]} ({comp["periodo"]}), guardada no histórico local da aplicação.\n'
                  + '\n'.join(f'{x["valor"]}: {x["antes"]} → {x["agora"]}' for x in comp['itens']))
        tabela(sl, [[x['valor'], x['antes'] + unidade_texto(x['unidade']).replace(' pontos percentuais', ' p.p.'),
                     x['agora'] + unidade_texto(x['unidade']).replace(' pontos percentuais', ' p.p.'),
                     x.get('variacao') or (x.get('diferenca', '—').replace(' pontos percentuais', ' p.p.'))] for x in itens],
               ['Valor', comp['data'], 'Agora', 'Variação'], [5.4, 2.2, 2.2, 2.2], .75, 1.5, [max(.4, ceil(len(x['valor']) / 46) * .26 + .12) for x in itens])

    contas = [v for v in a['verificacoes'] if v['estado'] in ('coincide', 'difere')]
    if contas:
        sl = base('Contas conferidas', todas,
                  '\n'.join(f'{c["descricao"]}: {c["formula"]} → {c["calculado"]} / {c["apresentado"]}' for c in contas)
                  + '\nCalculadas pela aplicação.')
        linhas = [[c['descricao'], 'Coincide' if c['estado'] == 'coincide'
                   else f'Não coincide (diferença {c["diferenca"]}); confirmado na revisão'] for c in contas[:8]]
        tabela(sl, linhas, ['Conta', 'Resultado'], [8.3, 3.7], .75, 1.5, [max(.4, ceil(len(c['descricao']) / 70) * .26 + .12) for c in contas[:8]])

    vigor = a['regras']['enquadramento']
    blocos = [f'{a["regras"]["nome"]}: regras revistas em {_data(a["regras"]["revisto_em"])}, aplicadas ao documento submetido a {_data(a["data_submissao"])}.']
    if vigor:
        blocos.append('Enquadramento em vigor: ' + '; '.join(f'{d["diploma"].split(" (")[0]}, {d["disposicao"]}' for d in vigor[:5]) + '.')
    lidas = [p['pagina'] for p in a['paginas_lidas']]
    blocos.append(('Folhas' if folhas else 'Páginas') + ' lidas: ' + ', '.join(map(str, lidas)) + '.')
    decisoes = a.get('decisoes_exigidas', [])
    blocos.append('Cada valor foi conferido na fonte, as contas calculadas pela aplicação '
                  'e tudo confirmado na revisão humana. Não substitui uma auditoria.')
    if any(x['codigo'] == 'sem_regras' for x in a['alertas']):
        blocos.append('Este tipo de documento não tem regras específicas na base: não se afirma cumprimento legal.')
    sl = base('Fontes, regras e limites', lidas,
              '\n\n'.join(f'{d["diploma"]}, {d["disposicao"]}: {d["resumo"]} ({d["ligacao"]})' for d in vigor)
              + '\n\n' + '\n'.join(f'{x["titulo"]}: {x["mensagem"]}' for x in a['alertas'])
              + ''.join(f'\n{d["titulo"]}: {d["motivo"]} Confirmado no documento na revisão.' for d in decisoes if d['tipo'] == 'valor'))
    caixa(sl, '\n\n'.join(blocos), .85, 1.5, 11.8, 4.8, 17 if len(' '.join(blocos)) > 700 else 19)
    aplicar_estilo_visual(prs, animacoes, tema)
    saida = BytesIO()
    prs.save(saida)
    return saida.getvalue()
