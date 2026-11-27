"""Apresentação patrimonial editável com o tema existente e fontes de célula."""
from io import BytesIO

from fastapi import HTTPException
from pptx import Presentation
from pptx.util import Inches, Pt

from powerpoint_estilo import ALTURA, LARGURA, aplicar_estilo_visual


def construir_apresentacao_balanco(analise, animacoes=True, tema=None):
    balanco = analise.get('balanco')
    if not analise.get('preparado') or not balanco or not balanco.get('coincide'):
        raise HTTPException(422, 'O balanço precisa de dados completos e verificações coincidentes.')
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(LARGURA), Inches(ALTURA)
    entidade = balanco['entidade']
    prs.core_properties.title = f'Balanço {analise["ano"]} - {entidade["designacao"]}'
    prs.core_properties.author = 'ContasClaras'
    prs.core_properties.subject = 'Posição patrimonial com fontes de célula e revisão humana'

    def texto(slide, conteudo, x, y, w, h, tamanho=20, nome=None):
        sh = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if nome: sh.name = nome
        sh.text_frame.word_wrap = True
        sh.text_frame.margin_top = sh.text_frame.margin_bottom = Inches(.03)
        for i, linha in enumerate(conteudo.split('\n')):
            p = sh.text_frame.paragraphs[0] if i == 0 else sh.text_frame.add_paragraph()
            p.text, p.font.size = linha, Pt(tamanho)
            p.space_after = Pt(8)
        return sh

    def fontes_texto(fontes):
        return '\n'.join(f'{f["folha"]}!{f["celula"]}: {f["excerto"]}' for f in fontes)

    def base(titulo, notas):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        texto(slide, titulo, .65, .38, 12.1, .9, 32)
        texto(slide, 'Fonte: ' + analise['ficheiro'], .65, 6.67, 12.1, .45, 9)
        texto(slide, 'Balanço patrimonial. Unidade monetária não reconhecida automaticamente. Revisão humana confirmada.', .65, 7.12, 12.1, .22, 9)
        slide.notes_slide.notes_text_frame.text = notas + '\n\n' + analise['nota']
        return slide

    origem = next(e for e in analise['entidades'] if e['id'] == entidade['id'])
    notas_identidade = fontes_texto(origem['fontes'] + [analise['periodo']['fonte']])
    slide = base('Balanço patrimonial', notas_identidade)
    slide.shapes[0].name = 'cc-capa-titulo'
    texto(slide, entidade['designacao'], 2.2, 3.8, 9, 1, 25, 'cc-capa-entidade')
    texto(slide, str(analise['ano']), 3.4, 5.1, 6.6, .44, 16, 'cc-capa-periodo')
    texto(slide, 'Ativo, património líquido e passivo', 2.2, 5.74, 9, .43, 13, 'cc-capa-descricao')

    for titulo, chaves in [('Ativo', ['ativo_nao_corrente', 'ativo_corrente', 'ativo_total']),
                           ('Património líquido e passivo', ['patrimonio_liquido', 'passivo_nao_corrente', 'passivo_corrente', 'passivo_total', 'patrimonio_liquido_passivo_total'])]:
        campos = [balanco['campos'][c] for c in chaves]
        fontes = [f for c in campos for f in [c['fonte_codigo'], c['fonte_designacao'], c['fonte']]]
        slide = base(titulo, fontes_texto(fontes))
        texto(slide, 'Período financeiro: ' + str(analise['ano']), .8, 1.35, 11.8, .45, 21)
        texto(slide, 'Folha de origem: ' + campos[0]['fonte']['folha'], .8, 1.8, 11.8, .3, 12)
        altura = .52 + len(campos) * .72
        tabela = slide.shapes.add_table(len(campos) + 1, 3, Inches(.8), Inches(2), Inches(11.8), Inches(altura)).table
        for col, largura in zip(tabela.columns, [6.1, 2.7, 3]): col.width = Inches(largura)
        tabela.rows[0].height = Inches(.52)
        for row in list(tabela.rows)[1:]: row.height = Inches(.72)
        for j, rotulo in enumerate(['Rubrica', 'Montante', 'Célula de origem']): tabela.cell(0, j).text = rotulo
        for i, c in enumerate(campos, 1):
            for j, valor in enumerate([c['designacao'], c['valor'], c['fonte']['celula']]):
                tabela.cell(i, j).text = valor
        for row in tabela.rows:
            for c in row.cells:
                for p in c.text_frame.paragraphs: p.font.size = Pt(17)
        texto(slide, 'Unidade monetária não reconhecida automaticamente.', .85, 6.28, 11.8, .3, 14)

    verificacoes = balanco['verificacoes'][:4]
    notas = '\n\n'.join(v['nome'] + '\n' + fontes_texto(v['fontes']) for v in balanco['verificacoes'])
    slide = base('Conferência do balanço', notas)
    tabela = slide.shapes.add_table(5, 3, Inches(.8), Inches(1.65), Inches(11.8), Inches(3.5)).table
    for c, largura in zip(tabela.columns, [6.4, 2.7, 2.7]): c.width = Inches(largura)
    for j, rotulo in enumerate(['Conferência', 'Calculado', 'Publicado']): tabela.cell(0, j).text = rotulo
    for i, v in enumerate(verificacoes, 1):
        for j, valor in enumerate([v['nome'], v['calculado'], v['apresentado']]): tabela.cell(i, j).text = valor
    for row in tabela.rows:
        row.height = Inches(.7)
        for c in row.cells:
            for p in c.text_frame.paragraphs: p.font.size = Pt(16)
    texto(slide, 'Equações coincidentes ao cêntimo. O detalhe das cinco verificações de subtotais e as fontes constam das notas.', .85, 5.45, 11.8, .8, 19)

    slide = base('Fontes e âmbito', notas_identidade + '\n\n' + '\n'.join(a['mensagem'] for a in analise['alertas']))
    blocos = [f'Entidade: {entidade["designacao"]}. NIF {entidade["nif"]}.',
              'Período indicado na fonte: ' + analise['periodo']['rotulo'] + '.',
              'Dados patrimoniais de Ativo, Património Líquido e Passivo. A origem de cada montante está identificada por folha e célula.',
              'Unidade monetária não reconhecida automaticamente. Não se presume uma moeda.',
              'Datas de extração, emissão ou atualização não substituem o período financeiro. Os valores não representam receita cobrada ou despesa paga.']
    texto(slide, '\n\n'.join(blocos), .85, 1.55, 11.8, 4.8, 20)
    aplicar_estilo_visual(prs, animacoes, tema)
    saida = BytesIO()
    prs.save(saida)
    return saida.getvalue()
