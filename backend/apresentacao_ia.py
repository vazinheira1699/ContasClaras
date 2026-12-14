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


def construir(a, texto=None, animacoes=True, tema=None):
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
    for n in range(0, len(indicadores), 3):
        grupo = indicadores[n:n + 3]
        sl = base('Indicadores calculados', todas,
                  '\n'.join(f'{i["rotulo"]} = {i["formula"]} = {i["valor"]}{unidade_texto(i["unidade"])}' for i in grupo)
                  + '\nCalculados pela aplicação a partir dos valores confirmados.')
        largura = 12.1 / len(grupo)
        for k, i in enumerate(grupo):
            x = .65 + k * largura
            painel(sl, x + .1, 1.7, largura - .2, 2.9)
            caixa(sl, i['rotulo'], x + .35, 1.95, largura - .7, 1.1, 17)
            caixa(sl, i['valor'] + unidade_texto(i['unidade']), x + .35, 3.25, largura - .7, .9, 30)
        caixa(sl, 'Calculados pela aplicação a partir dos valores confirmados.', .95, 5.1, 11.5, .5, 16)

    grupos = {}
    for v in valores:
        if v['grupo']:
            grupos.setdefault(v['grupo'], []).append(v)
    nomes = {g['id']: g['rotulo'] for g in a.get('grupos_regra', [])}
    for g, vs in grupos.items():
        if len(vs) < 2:
            continue
        total = sum((decimal(v['valor']) for v in vs), decimal('0'))
        comparaveis = len({v['unidade'] for v in vs}) == 1 and vs[0]['unidade'] in ('EUR', '')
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
    em_falta = next((d['valores'] for d in decisoes if d['tipo'] == 'em_falta'), None)
    if em_falta:
        blocos.append('Valores que o documento não apresenta (confirmado na revisão): ' + '; '.join(em_falta) + '.')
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
