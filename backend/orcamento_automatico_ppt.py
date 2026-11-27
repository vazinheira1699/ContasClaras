"""Exportação editável da revisão automática, com o tema existente."""
from io import BytesIO
from math import ceil

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from orcamento_automatico import euros, montante
from powerpoint_estilo import aplicar_estilo_visual, painel, LARGURA, ALTURA


def construir_apresentacao(analise, animacoes=True, tema=None):
    prs=Presentation();prs.slide_width=Inches(LARGURA);prs.slide_height=Inches(ALTURA)
    prs.core_properties.title=f'Orçamento {analise["ano"]} — {analise["entidade"]["valor"]}'
    prs.core_properties.author='ContasClaras'
    prs.core_properties.subject='Valores previstos com fontes e revisão humana'
    grupos=analise['grupos'];receita=grupos['receitas']['total']['valor'];despesa=grupos['despesas']['total']['valor']

    def texto(sl,t,x,y,w,h,size=22,nome=None):
        sh=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
        if nome:sh.name=nome
        sh.text_frame.word_wrap=True
        sh.text_frame.margin_top=sh.text_frame.margin_bottom=Inches(.03)
        for i,linha in enumerate(t.split('\n')):
            p=sh.text_frame.paragraphs[0] if i==0 else sh.text_frame.add_paragraph()
            p.text=linha;p.font.size=Pt(size);p.space_after=Pt(8)
        return sh

    def base(titulo,paginas,notas):
        sl=prs.slides.add_slide(prs.slide_layouts[6])
        texto(sl,titulo,.65,.38,12.1,.9,32)
        origem=f'Fonte: {analise["ficheiro"]} · Páginas '+', '.join(map(str,sorted(set(paginas))))
        texto(sl,origem,.65,6.67,12.1,.45,9)
        texto(sl,'Valores previstos · Revisão humana confirmada',.65,7.12,12.1,.22,9)
        sl.notes_slide.notes_text_frame.text=notas+'\n\n'+origem
        return sl

    paginas=sorted({p for g in grupos.values() for p in g['paginas']})
    sl=base('Orçamento inicial',paginas,analise['nota'])
    sl.shapes[0].name='cc-capa-titulo'
    texto(sl,analise['entidade']['valor'],2.2,3.8,9,1,25,'cc-capa-entidade')
    texto(sl,str(analise['ano']),3.4,5.1,6.6,.44,16,'cc-capa-periodo')
    texto(sl,'Receitas e despesas previstas',2.2,5.74,9,.43,13,'cc-capa-descricao')

    sl=base('Receitas e despesas previstas',paginas,'Totais publicados nos quadros de receitas e despesas, conferidos com a soma dos capítulos. Não são montantes cobrados ou pagos.')
    for nome,valor,x in [('Receita prevista',receita,.7),('Despesa prevista',despesa,6.9)]:
        painel(sl,x,1.65,5.8,2.65)
        texto(sl,nome,x+.3,2,5.2,.5,23)
        texto(sl,valor+' €',x+.3,2.8,5.2,.8,34,'cc-receita' if nome.startswith('Receita') else 'cc-despesa')
    texto(sl,'Diferença entre os totais: '+euros(montante(receita)-montante(despesa))+' €',.95,4.75,11.5,.7,25)
    texto(sl,f'Previsões para {analise["ano"]}. As somas conferidas não substituem a revisão das fontes.',.95,5.6,11.5,.7,20)

    for tipo in ['receitas','despesas']:
      g=grupos[tipo]
      lotes=[];lote=[];altura=.42
      for r in g['rubricas']:
        h=max(.34,ceil(len(r['designacao'])/42)*.22+.10)
        if altura+h>4.35 and lote:lotes.append(lote);lote=[];altura=.42
        lote.append((r,h));altura+=h
      if lote:lotes.append(lote)
      for numero,lote in enumerate(lotes,1):
        rs=[r for r,h in lote]
        sufixo=f' ({numero}/{len(lotes)})' if len(lotes)>1 else ''
        sl=base(('Receitas' if tipo=='receitas' else 'Despesas')+' por capítulo'+sufixo,g['paginas'],
                '\n'.join(f'{r["codigo"]} {r["designacao"]}: {r["valor"]} €. Página {r["fonte"]["pagina"]}. Excerto: {r["fonte"]["excerto"]}' for r in rs))
        texto(sl,'Total previsto: '+g['total']['valor']+' €',.75,1.25,11.9,.5,24)
        tabela=sl.shapes.add_table(len(rs)+1,3, Inches(.75),Inches(2),Inches(7.7),Inches(.42+sum(h for r,h in lote))).table
        tabela.rows[0].height=Inches(.42)
        for row,(_,h) in zip(list(tabela.rows)[1:],lote):row.height=Inches(h)
        for c,w in zip(tabela.columns,[.8,4.75,2.15]):c.width=Inches(w)
        for j,h in enumerate(['Código','Capítulo','Previsto (€)']):tabela.cell(0,j).text=h
        for i,r in enumerate(rs,1):
            for j,v in enumerate([r['codigo'],r['designacao'],r['valor']]):tabela.cell(i,j).text=v
        for row in tabela.rows:
            for cell in row.cells:
                for p in cell.text_frame.paragraphs:p.font.size=Pt(13 if len(rs)>8 else 16)
        for cell in tabela.rows[0].cells:
            for p in cell.text_frame.paragraphs:p.font.size=Pt(13)
        dados=CategoryChartData();dados.categories=[r['codigo'] for r in rs]
        dados.add_series('Previsto',[float(montante(r['valor'])) for r in rs])
        chart=sl.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED,Inches(8.75),Inches(2),Inches(3.9),Inches(4.3),dados).chart
        chart.has_legend=False;chart.value_axis.minimum_scale=0
        chart.value_axis.tick_labels.font.size=Pt(10);chart.category_axis.tick_labels.font.size=Pt(12)
        texto(sl,'Gráfico dos capítulos desta página',8.75,1.65,3.9,.3,13)

    if analise['comparacao']:
        c=analise['comparacao']
        sl=base('Comparação dos orçamentos iniciais',[c['fonte']['pagina']],c['fonte']['excerto']+'\nA comparação usa a receita total prevista, com o mesmo âmbito confirmado no documento.')
        texto(sl,'Receita total prevista (€)',.95,1.15,7.1,.3,15)
        dados=CategoryChartData();dados.categories=[str(c['ano_anterior']),str(analise['ano'])]
        dados.add_series('Receita total prevista',[float(montante(c['anterior'])),float(montante(c['atual']))])
        chart=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(.9),Inches(1.5),Inches(7.3),Inches(4.55),dados).chart
        chart.has_legend=False;chart.value_axis.minimum_scale=0
        texto(sl,'Diferença\n'+c['diferenca']+' €',8.7,2.15,3.8,1.35,28)
        texto(sl,'Variação\n'+(c['variacao']+'%' if c['variacao'] is not None else 'Base zero: não calculável'),8.7,4,3.8,1.35,26)

    fontes=paginas+[analise['entidade']['fonte']['pagina']]+[f['pagina'] for f in analise['fontes_ano']]
    fontes += [f['pagina'] for g in grupos.values() for f in g['fontes_ano']]
    if analise['comparacao']:fontes.append(analise['comparacao']['fonte']['pagina'])
    blocos=[f'Quadros de receitas e despesas: páginas '+', '.join(map(str,paginas))+'.',
            'Capítulos conferidos com os totais publicados. Valores previstos, em euros.']
    if analise['comparacao'] is None:blocos.append('Comparação entre anos omitida: não foi confirmado o mesmo âmbito nas fontes disponíveis.')
    divergentes=[a for a in analise['alertas'] if a['bloqueia']]
    if divergentes:
        ps=sorted({f['pagina'] for a in divergentes for f in a['fontes']})
        fontes+=ps
        blocos.append('Há diferenças de valores ou de âmbito entre as fontes das páginas '+', '.join(map(str,ps))+'. Por decisão da revisão, usam-se os quadros e omite-se a comparação. A causa não foi determinada.')
    if any(a['codigo']=='rotulo_total_despesas' for a in analise['alertas']):blocos.append('No quadro de despesas, a linha do total tem um rótulo de receitas. O âmbito foi revisto com os capítulos e as fontes.')
    sl=base('Fontes e limites da leitura',fontes,'\n\n'.join(a['mensagem']+'\n'+json_fontes(a['fontes']) for a in analise['alertas']))
    texto(sl,'\n\n'.join(blocos),.85,1.6,11.8,4.6,21)
    aplicar_estilo_visual(prs,animacoes,tema)
    saida=BytesIO();prs.save(saida);return saida.getvalue()


def json_fontes(fontes):
    return '\n'.join(f'Página {f["pagina"]}: {f["excerto"]}' for f in fontes)
