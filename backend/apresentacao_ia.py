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
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from documento_ia import decimal, unidade_texto
from powerpoint_estilo import ALTURA, LARGURA, aplicar_estilo_visual, painel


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
    sl = base(titulo_doc, todas, a['nota'])
    sl.shapes[0].name = 'cc-capa-titulo'
    caixa(sl, ident['entidade'] or '—', 2.2, 3.8, 9, 1, 25, 'cc-capa-entidade')
    caixa(sl, ident['periodo'] or '', 3.4, 5.1, 6.6, .44, 16, 'cc-capa-periodo')
    caixa(sl, 'Valores principais e breve análise', 2.2, 5.74, 9, .43, 13, 'cc-capa-descricao')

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
    ordem_tom = {'positivo': 0, 'neutro': 1, 'atencao': 2}  # primeiro os pontos positivos
    com_leitura = sorted((i for i in indicadores if i.get('leitura')), key=lambda i: ordem_tom.get(i.get('tom'), 1))[:3]
    if com_leitura:
        sl = base('Leitura em números', todas,
                  '\n'.join(f'{i["rotulo"]} = {i["formula"]} = {i["valor"]}{unidade_texto(i["unidade"])}: {i["leitura"]}. {i.get("explicacao", "")}'
                            for i in com_leitura) + '\nCalculados pela aplicação a partir dos valores confirmados.')
        largura = 12.1 / len(com_leitura)
        for k, i in enumerate(com_leitura):
            x = .65 + k * largura
            painel(sl, x + .1, 1.55, largura - .2, 4.35)
            caixa(sl, i['rotulo'], x + .35, 1.8, largura - .7, 1.0, 16)
            caixa(sl, i['valor'] + unidade_texto(i['unidade']).replace(' pontos percentuais', ' p.p.'), x + .35, 2.85, largura - .7, .8, 28)
            caixa(sl, i['leitura'][:1].upper() + i['leitura'][1:] + '.', x + .35, 3.8, largura - .7, 1.9, 15)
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

    if texto:
        corpo = '\n'.join('• ' + p for p in texto['pontos'])
        n = len(corpo)
        tamanho = 24 if n <= 300 else 22 if n <= 450 else 20 if n <= 650 else 18 if n <= 850 else 16 if n <= 1050 else 15
        notas = 'Cada número do texto foi comparado com os valores confirmados abaixo.'
        if texto['numeros_confirmados']:
            notas += '\nNúmeros que não constam desses valores, verificados no documento na revisão: ' + ', '.join(texto['numeros_confirmados'])
        notas += '\n\nValores confirmados:\n' + json.dumps(texto['factos'], ensure_ascii=False, indent=1)
        sl = base(texto['titulo'], todas, notas)
        painel(sl, .65, 1.40, 12.1, 4.75)
        caixa_pontos = caixa(sl, corpo, 1.0, 1.65, 11.4, 4.25, tamanho)
        caixa_pontos.name = 'cc-pontos-analise'
        for p in caixa_pontos.text_frame.paragraphs:
            p.space_after = Pt(round(tamanho * (.6 if tamanho >= 18 else .45)))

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
    blocos.append('Cada valor foi conferido na fonte, as contas calculadas pela aplicação '
                  'e tudo confirmado na revisão humana. Não substitui uma auditoria.')
    if any(x['codigo'] == 'sem_regras' for x in a['alertas']):
        blocos.append('Este tipo de documento não tem regras específicas na base: não se afirma cumprimento legal.')
    sl = base('Fontes, regras e limites', lidas,
              '\n\n'.join(f'{d["diploma"]}, {d["disposicao"]}: {d["resumo"]} ({d["ligacao"]})' for d in vigor)
              + '\n\n' + '\n'.join(f'{x["titulo"]}: {x["mensagem"]}' for x in a['alertas']))
    caixa(sl, '\n\n'.join(blocos), .85, 1.5, 11.8, 4.8, 17 if len(' '.join(blocos)) > 700 else 19)
    aplicar_estilo_visual(prs, animacoes, tema)
    saida = BytesIO()
    prs.save(saida)
    return saida.getvalue()
