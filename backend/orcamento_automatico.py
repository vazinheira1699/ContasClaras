"""Preparação de orçamentos com tabelas reconhecidas e fontes literais.

Não interpreta números de gráficos por posição visual nem completa rubricas
ausentes. Os casos não reconhecidos ficam disponíveis no percurso manual/IA.
"""
import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP

from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from identificacao import normalizar
from leitura_pdf import exigir_leitura

NUMERO = r'-?(?:\d+|\d{1,3}(?:[ .]\d{3})+)(?:,\d{1,2})?'
CELULA = re.compile(NUMERO)
CODIGO = re.compile(r'([0-9]{2})(?:0{8})?')
LIMITE = Decimal('999999999999.99')


def euros(v):
    return f'{v.quantize(Decimal(".01"),rounding=ROUND_HALF_UP):,.2f}'.replace(',',' ').replace('.',',')


def montante(texto, ocr=False):
    t = texto.strip().replace('\xa0',' ').replace('\u202f',' ')
    # A coluna já está delimitada. Só normalizar espaços OCR; nunca dígitos.
    if ocr and re.fullmatch(r'\d[\d ]*(?:,\d{1,2})?',t): t=t.replace(' ','')
    if not CELULA.fullmatch(t): raise ValueError('Montante com formato ambíguo')
    v=Decimal(t.replace(' ','').replace('.','').replace(',','.'))
    if v < 0 or v > LIMITE: raise ValueError('Montante fora do âmbito suportado')
    return v


def fonte(p, texto):
    return {'pagina':p,'excerto':texto}


def valor(v, origem):
    return {'valor':euros(v),'fonte':origem}


def identidade(nome):
    return re.sub(r'^camara municipal de ', 'municipio de ', normalizar(nome))


def conferir_sintese(documento, grupos):
    cs=documento['identificacao']['secoes']['orcamento_totais']
    if not cs:return
    if len(cs)!=1 or len(cs[0]['paginas'])!=1:raise ValueError('Há mais de uma síntese de totais. Confirme o âmbito no percurso manual.')
    if cs[0].get('ano')!=grupos['receitas']['ano']:raise ValueError('O ano da síntese de totais não coincide inequivocamente com os capítulos.')
    n=cs[0]['paginas'][0];exigir_leitura(documento,[n])
    t=documento['paginas'][n-1]['texto']
    if 'receitas montante despesas montante' not in normalizar(t):raise ValueError('As colunas da síntese de totais não foram reconhecidas.')
    t=t.split('Variação dos valores')[0]
    totais=list(re.finditer(r'(?m)^Total\s*\n\s*('+NUMERO+r')\s*$',t))
    if len(totais)!=2:raise ValueError('Os totais da síntese não têm duas colunas inequívocas.')
    for tipo,m in zip(['receitas','despesas'],totais):
        if montante(m[1])!=montante(grupos[tipo]['total']['valor']):
            raise ValueError(f'O total de {tipo} na síntese da página {n} difere do quadro de capítulos. Confirme o âmbito no percurso manual.')


def ler_grupo(documento, candidato, tipo, ano):
    if candidato.get('ano') != ano or len(candidato['paginas']) != 1:
        raise ValueError(f'O quadro de {tipo} não tem um ano e uma página inequívocos.')
    p=candidato['paginas'][0]
    exigir_leitura(documento,[p])
    pagina=documento['paginas'][p-1]; texto=pagina['texto']
    linhas=[l.strip() for l in texto.splitlines() if l.strip()]
    municipal=any('orcamento municipal' in normalizar(l) for l in linhas[:5])
    inicio=next((i for i,l in enumerate(linhas) if
                 re.fullmatch(r'quadro \d+\s*[-–—]?\s*orcamento '+('receita' if tipo=='receitas' else 'despesa'),normalizar(l))
                 if municipal),None) if municipal else next((i for i,l in enumerate(linhas) if
                    normalizar(l)=='codigo' or re.fullmatch(r'codigo descricao previsto % (?:receita|despesa) total',normalizar(l))),None)
    if inicio is None: raise ValueError(f'Cabeçalho do quadro de {tipo} não reconhecido.')
    fim=next((i for i in range(inicio+1,len(linhas)) if
              re.match(r'^total geral(?:\s|$)' if municipal else r'^total das (receitas|despesas)(?:\s|$)',normalizar(linhas[i]))),None)
    if fim is None: raise ValueError(f'Falta o total publicado no quadro de {tipo}.')
    ocr=pagina.get('metodo_leitura')=='ocr'
    rubricas=[]
    i=inicio+1
    while i < fim:
        linha=linhas[i]
        # O reconhecimento de texto pode colocar código, descrição, montante e
        # percentagem numa única linha, também nos quadros de freguesia.
        # Preservar a ordem conhecida das colunas e o excerto literal completo.
        inline=re.fullmatch(r'(\d{2})\s+(.+?)\s+(\d[\d .]*(?:,\d{1,2})?)\s+(\d+(?:,\d+)?%)',linha) if municipal else re.fullmatch(
            r'(\d{2}(?:0{8})?)\s+(.+?)\s+(\d[\d .]*(?:,\d{1,2})?)\s+(\d+(?:,\d+)?%)',linha)
        if inline:
            codigo,nome,numero,percentagem=inline.groups(); excerto=linha
            codigo=codigo[:2]
            if re.search(r'(?<![\w.,])\d[\d .]*,\d{1,2}(?!\d)',nome):
                raise ValueError(f'A rubrica {codigo} de {tipo} tem colunas monetárias adicionais ou ambíguas.')
            v=montante(numero,ocr)
        elif not municipal and CODIGO.fullmatch(linha):
            codigo=CODIGO.fullmatch(linha)[1]
            j=i+1
            while j<fim and not CELULA.fullmatch(linhas[j]):
                if CODIGO.fullmatch(linhas[j]): raise ValueError(f'A rubrica {codigo} de {tipo} ficou sem montante.')
                j+=1
            if j>=fim or j==i+1 or j+1>=fim or not re.fullmatch(r'\d+(?:,\d+)?%',linhas[j+1]):
                raise ValueError(f'A rubrica {codigo} de {tipo} está incompleta.')
            nome=' '.join(linhas[i+1:j]);numero=linhas[j];percentagem=linhas[j+1]
            v=montante(numero,ocr);excerto='\n'.join(linhas[i:j+2]);i=j+1
        elif re.match(r'^\d{2}(?:\s|$)',linha):
            raise ValueError(f'Uma rubrica do quadro de {tipo} não pôde ser lida integralmente: {linha[:100]}')
        else:
            cab=normalizar(linha)
            cabecalhos={'receita','despesa','despesa corrente','despesa capital','receita corrente','receita capital','valor %','valor','%',
                        'descricao','previsto','% receita total','% despesa total'}
            subtotal=re.fullmatch(r'(?:total (?:receitas|despesas) )?(?:correntes|capital)\s+\d[\d .,]*\s+\d+(?:,\d+)?%',cab)
            if cab not in cabecalhos and not (municipal and subtotal):
                raise ValueError(f'Existe uma linha não reconhecida no quadro de {tipo}: {linha[:100]}. Não se pode garantir a lista completa de capítulos.')
            i+=1;continue
        if codigo=='00' or any(r['codigo']==codigo for r in rubricas): raise ValueError(f'Código repetido ou agregado em {tipo}: {codigo}.')
        rubricas.append({'codigo':codigo,'designacao':nome,**valor(v,fonte(p,excerto)),'percentagem_publicada':percentagem})
        i+=1
    if not rubricas: raise ValueError(f'Não foram encontrados capítulos completos de {tipo}.')
    if municipal:
        m=re.fullmatch(r'TOTAL GERAL\s+(\d[\d .]*(?:,\d{1,2})?)\s+\d+(?:,\d+)?%',linhas[fim],re.I)
        if not m: raise ValueError(f'O total geral de {tipo} tem colunas ambíguas.')
        total=montante(m[1],ocr);excerto_total=linhas[fim]
    else:
        m=re.fullmatch(r'Total das (?:Receitas|Despesas)\s+(\d[\d .]*(?:,\d{1,2})?)\s+(\d+(?:,\d+)?%)',linhas[fim],re.I)
        if m:
            total=montante(m[1],ocr);excerto_total=linhas[fim]
            percentual=Decimal(m[2][:-1].replace(',','.'))
            if percentual not in ({Decimal(100)} if total else {Decimal(0),Decimal(100)}):
                raise ValueError(f'A percentagem do total de {tipo} não corresponde ao quadro completo.')
        else:
            if normalizar(linhas[fim]) not in ('total das receitas','total das despesas') or fim+1>=len(linhas):
                raise ValueError(f'O total publicado de {tipo} está incompleto ou tem colunas ambíguas.')
            total=montante(linhas[fim+1],ocr);excerto_total='\n'.join(linhas[fim:fim+2])
    soma=sum((montante(r['valor']) for r in rubricas),Decimal(0))
    if soma != total: raise ValueError(f'A soma dos capítulos de {tipo} ({euros(soma)} €) difere do total publicado ({euros(total)} €).')
    # Também conferir a coluna de percentagens, sem a usar como montante.
    for r in rubricas:
        publicado=r['percentagem_publicada'][:-1]; casas=len(publicado.split(',')[1]) if ',' in publicado else 0
        esperado=montante(r['valor'])/total*100 if total else Decimal(0)
        if esperado.quantize(Decimal(1).scaleb(-casas),rounding=ROUND_HALF_UP)!=Decimal(publicado.replace(',','.')):
            raise ValueError(f'A percentagem do capítulo {r["codigo"]} de {tipo} não coincide com o total do quadro.')
    return {'tipo':tipo,'ano':ano,'paginas':[p],'fontes_ano':candidato['evidencias'],
            'rubricas':rubricas,'total':valor(total,fonte(p,excerto_total)),
            'verificacao':{'soma':euros(soma),'total':euros(total),'coincide':True},'municipal':municipal}


def comparacao_e_alertas(documento, ano, receitas, despesas):
    alertas=[]; comparacao=None
    comparacoes=[]
    rt,dt=montante(receitas['total']['valor']),montante(despesas['total']['valor'])
    for pagina in documento['paginas']:
        if pagina.get('metodo_leitura')=='falha':continue
        texto=pagina['texto'];t=normalizar(texto);n=pagina['pagina']
        # Comparação explícita dos orçamentos iniciais; nunca usar execução anterior.
        if 'variacao dos valores do orcamento inicial' in t:
            pares=list(re.finditer(r'Ano de (\d{4}):\s*('+NUMERO+r')\s*€',texto))
            atuais=[m for m in pares if int(m[1])==ano];anteriores=[m for m in pares if int(m[1])<ano]
            if len(atuais)==len(anteriores)==1 and len(pares)==2:
                atual,anterior=montante(atuais[0][2]),montante(anteriores[0][2])
                if atual==rt==dt:
                    excerto=texto[pares[0].start():pares[-1].end()]
                    c={'ano_anterior':int(anteriores[0][1]),'anterior':euros(anterior),'atual':euros(atual),
                       'diferenca':euros(atual-anterior),'variacao':euros((atual-anterior)/anterior*100) if anterior else None,
                       'fonte':fonte(n,excerto)}
                    comparacoes.append(c)
                else:
                    alertas.append({'codigo':f'comparacao_divergente_{n}','titulo':f'Comparação e quadros com totais diferentes — página {n}',
                        'mensagem':'O total do ano atual na comparação não coincide com os quadros de capítulos. Confirme o âmbito e a leitura.',
                        'bloqueia':True,'decisao':'Usar os quadros conferidos e omitir a comparação entre anos.',
                        'fontes':[fonte(n,texto[pares[0].start():pares[-1].end()]),receitas['total']['fonte'],despesas['total']['fonte']]})
        # Só comparar gráficos com linhas de série e âmbito reconhecidos.
        if 'orcamento municipal' not in t:continue
        quatro='orcamento inicial comparativo' in t
        dois=bool(re.search(r'grafico \d+\s*[-–—]\s*despesa \d{4} vs\.?\s*\d{4}',t))
        if not (quatro or dois):continue
        for linha in texto.splitlines():
            m=re.match(r'^\s*[| ]*[A-Za-zÀ-ÿ]*\s*'+str(ano)+r'[) |]+(.+)$',linha)
            if not m:continue
            partes=[s.strip() for s in m[1].split('|') if s.strip()]
            quantidade=4 if quatro else 2
            tokens=partes if len(partes)==quantidade and all(re.fullmatch(r'\d[\d ,]*',s) for s in partes) else re.findall(r'(?:\d{1,3}(?: \d{3})+|\d+)(?:,\d{1,2})?',m[1])
            if len(tokens)!=(4 if quatro else 2):continue
            try:vs=[montante(v,True) for v in tokens]
            except ValueError:continue
            divergencias=[]
            if quatro and vs[0]+vs[2]!=rt:divergencias.append('Receita no gráfico: '+euros(vs[0]+vs[2])+' €; no quadro: '+euros(rt)+' €.')
            vd=vs[1]+vs[3] if quatro else sum(vs)
            if vd!=dt:divergencias.append('Despesa no gráfico: '+euros(vd)+' €; no quadro: '+euros(dt)+' €.')
            if divergencias:
                alertas.append({'codigo':f'grafico_divergente_{n}','titulo':f'Gráfico e quadros com valores ou âmbitos diferentes — página {n}',
                    'mensagem':' '.join(divergencias)+' Pode haver um âmbito diferente ou erro de leitura. A causa não foi determinada.',
                    'bloqueia':True,'decisao':'Usar os quadros conferidos e omitir a comparação entre anos.',
                    'fontes':[fonte(n,linha),receitas['total']['fonte'],despesas['total']['fonte']]})
    if comparacoes:
        comparacao=comparacoes[0]
        if len({(c['ano_anterior'],c['anterior'],c['atual']) for c in comparacoes})>1:
            alertas.append({'codigo':'comparacoes_incompativeis','titulo':'Comparações entre anos incompatíveis',
                'mensagem':'Foram encontradas comparações com bases diferentes. Não foi escolhida uma base automaticamente.',
                'bloqueia':True,'decisao':'Usar os quadros conferidos e omitir a comparação entre anos.',
                'fontes':[c['fonte'] for c in comparacoes]})
    if alertas:comparacao=None
    return comparacao,alertas


def analisar_orcamento(documento):
    idoc=documento['identificacao'];pendencias=[];grupos={};alertas=[]
    anos={r['valor'] for r in idoc['referencias'] if r['tipo']=='ano_orcamento'}
    entidades={identidade(e['valor']):e for e in reversed(idoc['entidades'])}
    ano=next(iter(anos)) if len(anos)==1 else None
    entidade=next(iter(entidades.values())) if len(entidades)==1 else None
    if idoc['tipos']!=['orcamento']:pendencias.append('O documento não identifica exclusivamente um orçamento inicial.')
    if ano is None:pendencias.append('Falta um ano orçamental inequívoco.')
    if entidade is None:pendencias.append('Falta uma entidade inequívoca.')
    if not pendencias:
        for tipo in ['receitas','despesas']:
            cs=idoc['secoes']['orcamento_'+tipo]
            if len(cs)!=1:pendencias.append(f'Não há uma única tabela reconhecida de {tipo}.');continue
            try:grupos[tipo]=ler_grupo(documento,cs[0],tipo,ano)
            except (ValueError,HTTPException) as e:pendencias.append(e.detail if isinstance(e,HTTPException) else str(e))
    comparacao=None
    if len(grupos)==2:
        r,d=grupos['receitas'],grupos['despesas']
        if r['total']['valor']!=d['total']['valor']:pendencias.append('Receita e despesa previstas têm totais diferentes. Confirme o âmbito no percurso manual.')
        try:conferir_sintese(documento,grupos)
        except (ValueError,HTTPException) as e:pendencias.append(e.detail if isinstance(e,HTTPException) else str(e))
        for g in grupos.values():
            for n in g['paginas']:
                for linha in documento['paginas'][n-1]['texto'].splitlines():
                    nome=re.sub(r'\s+P[aá]g(?:ina|\.)\s*\d+.*$','',linha.strip(),flags=re.I)
                    if re.fullmatch(r'(?:municipio de|camara municipal de|freguesia (?:de|da|do|das|dos)) .{2,130}',normalizar(nome)) and identidade(nome)!=identidade(entidade['valor']):
                        pendencias.append(f'A entidade indicada na página {n} difere da entidade identificada. Confirme o âmbito no percurso manual.')
        comparacao,alertas=comparacao_e_alertas(documento,ano,r,d)
        if 'receitas' in normalizar(d['total']['fonte']['excerto']):
            alertas.append({'codigo':'rotulo_total_despesas','titulo':'Rótulo do total no quadro de despesas',
                'mensagem':'O quadro de despesas apresenta o total com um rótulo de receitas. A soma dos capítulos coincide; confirme o âmbito na fonte.',
                'bloqueia':False,'decisao':None,'fontes':[d['total']['fonte']]})
        if comparacao is None:
            alertas.append({'codigo':'sem_comparacao','titulo':'Comparação entre anos omitida',
                'mensagem':'Não foi confirmada uma comparação entre orçamentos iniciais com o mesmo âmbito. Não se usa zero nem se calcula uma variação sem base.',
                'bloqueia':False,'decisao':None,'fontes':[]})
    resultado={'ficheiro':documento['ficheiro'],'pdf_sha256':documento['pdf_sha256'],
               'ano':ano,'fontes_ano':[r['fonte'] for r in idoc['referencias'] if r['tipo']=='ano_orcamento'],
               'entidade':entidade,'grupos':grupos,'comparacao':comparacao,
               'alertas':alertas,'pendencias':pendencias,'preparado':not pendencias,
               'nota':'Extração de quadros reconhecidos e conferência aritmética. Confirme valores, rubricas, colunas e fontes no PDF original.'}
    resultado['assinatura']=hashlib.sha256(json.dumps(resultado,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return resultado


def conferir_revisao(analise, assinatura, confirmado, decisoes):
    if assinatura!=analise['assinatura']:raise HTTPException(409,'A análise da fonte mudou. Volte a preparar e rever os dados antes de exportar.')
    if not analise['preparado']:raise HTTPException(422,'A preparação tem dados por resolver. Consulte as pendências.')
    if not confirmado:raise HTTPException(400,'Confirme a revisão dos dados e fontes no PDF antes de exportar.')
    exigidas={a['codigo'] for a in analise['alertas'] if a['bloqueia']}
    if (not isinstance(decisoes,list) or any(not isinstance(x,str) for x in decisoes) or
            len(decisoes)!=len(set(decisoes)) or set(decisoes)!=exigidas):
        raise HTTPException(400,'Resolva explicitamente as divergências indicadas antes de exportar.')


def criar_rotas_orcamento_auto(app, ler_pdf):
    @app.post('/preparar-orcamento-automatico')
    async def preparar(ficheiro: UploadFile=File(...)):
        return analisar_orcamento(await ler_pdf(ficheiro))

    @app.post('/gerar-orcamento-automatico')
    async def exportar(ficheiro: UploadFile=File(...), revisao: str=Form(...,max_length=5000)):
        try:
            pedido=json.loads(revisao)
            if not isinstance(pedido,dict) or type(pedido.get('confirmado')) is not bool:raise ValueError()
        except (ValueError,TypeError):raise HTTPException(400,'Pedido de revisão inválido.')
        from temas import ler_estilo, tema_do_pedido
        estilo=ler_estilo(pedido.get('estilo'))
        analise=analisar_orcamento(await ler_pdf(ficheiro))
        conferir_revisao(analise,pedido.get('assinatura'),pedido.get('confirmado'),pedido.get('decisoes'))
        tema=await tema_do_pedido(estilo,ficheiro)
        from orcamento_automatico_ppt import construir_apresentacao
        return Response(construir_apresentacao(analise,pedido.get('animacoes') is not False,tema),
                        media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation',
                        headers={'Content-Disposition':f'attachment; filename="ContasClaras-Orcamento-{analise["ano"]}.pptx"','Cache-Control':'no-store'})
