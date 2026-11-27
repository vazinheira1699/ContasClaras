"""Preparação de execução com tabelas reconhecidas e validadores existentes."""
import hashlib
import json
import re
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP

from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from execucao import Campo, Fonte, PedidoExecucao, ROTULOS, conferir_fontes
from execucao_categorias import (GrupoExecucao, PedidoApresentacaoExecucao,
                                conferir_extracao_capitulos, validar_capitulos)
from execucao_mapas import MapasExecucao, assinatura_resumo, comparar_mapas, datas_finais_mapa, ler_mapa_ncp26
from identificacao import normalizar, referencia_data
from leitura_pdf import exigir_leitura
from orcamento_automatico import conferir_revisao

DINHEIRO = r'[+-]?(?:\d{1,3}(?:[ .]\d{3})+|\d+),\d{2}'
PERCENTAGEM = r'(?:\d{1,3}(?:[ .]\d{3})+|\d+)(?:,\d{1,3})?%'
LINHA = re.compile(r'^(.+?)\s+('+DINHEIRO+r')\s+('+DINHEIRO+r')\s+('+DINHEIRO+r')\s+('+PERCENTAGEM+r')(?:\s+('+PERCENTAGEM+r'))?(.*)$')
TOTAIS = {'total das receitas (-saldo)':'sem_saldo', 'total das receitas':'com_saldo', 'total das despesas':'despesa'}


class MontanteRevisto(BaseModel):
    model_config = ConfigDict(extra='forbid')
    valor: str = Field(max_length=30)
    fonte: Fonte


class CapituloRevisto(BaseModel):
    model_config = ConfigDict(extra='forbid')
    previsto: str = Field(max_length=30)
    executado: str = Field(max_length=30)
    fonte: Fonte


class EdicaoExecucao(BaseModel):
    model_config = ConfigDict(extra='forbid')
    campos: dict[Campo, MontanteRevisto]
    receitas: dict[str, CapituloRevisto] = Field(max_length=30)
    despesas: dict[str, CapituloRevisto] = Field(max_length=30)


def assinar(analise):
    analise.pop('assinatura', None)
    analise['assinatura'] = hashlib.sha256(json.dumps(analise, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return analise


def fonte(pagina, excerto):
    return {'pagina':pagina,'excerto':excerto}


def cabecalho(pagina):
    linhas=[l.strip() for l in pagina['texto'].splitlines() if l.strip()]
    if not linhas or not re.fullmatch(r'(?:freguesia (?:de|da|do|das|dos)|municipio de|camara municipal de|uniao (?:de |das )?freguesias de) .{2,130}',normalizar(linhas[0])):
        raise ValueError(f'Falta uma entidade no cabeçalho da página {pagina["pagina"]}.')
    data, excerto=referencia_data(linhas)
    if not data:raise ValueError(f'Falta uma data de situação financeira na página {pagina["pagina"]}.')
    return {'entidade':linhas[0],'data_referencia':data,'fonte_entidade':fonte(pagina['pagina'],linhas[0]),'fonte_data':fonte(pagina['pagina'],excerto)}


def selecao(documento, secao, limite):
    cs=documento['identificacao']['secoes'][secao]
    if len(cs)!=1:raise ValueError(f'Não existe uma única seleção reconhecida para {secao.replace("execucao_", "").replace("_", " ")}.')
    ps=cs[0]['paginas']
    if not 1<=len(ps)<=limite or len(set(ps))!=len(ps) or any(not 1<=p<=documento['total_paginas'] for p in ps):
        raise ValueError('Seleção de páginas inválida ou demasiado extensa.')
    exigir_leitura(documento,ps)
    return ps


def conferir_cabecalhos(documento, paginas, esperado=None):
    h=None
    for n in paginas:
        atual=cabecalho(documento['paginas'][n-1])
        ref=esperado or h or atual
        if normalizar(atual['entidade'])!=normalizar(ref['entidade']) or atual['data_referencia']!=ref['data_referencia']:
            raise ValueError(f'Entidade ou data diferente na página {n}. Não foram juntados períodos distintos.')
        if h is None:h=atual
    return h


def ler_tabela(pagina, tipo, converter, formatar):
    linhas=[l.strip() for l in pagina['texto'].splitlines() if l.strip()]
    indices=[i for i,l in enumerate(linhas) if re.match(r'^codigo(?:\s|$)',normalizar(l))]
    if len(indices)!=1:raise ValueError(f'Cabeçalho tabular não reconhecido na página {pagina["pagina"]}.')
    inicio=indices[0]
    def primeira(l):
        return bool(re.match(r'^[0-9OoIl]{10}(?:\s|$)',l)) or any(normalizar(l).startswith(t) for t in TOTAIS)
    comeco=next((i for i in range(inicio+1,len(linhas)) if primeira(linhas[i])),None)
    if comeco is None:raise ValueError('Não foram encontradas linhas financeiras após o cabeçalho.')
    header=normalizar(' '.join(linhas[inicio:comeco]))
    esperado='codigo descricao '+('previsto receita cobrada' if tipo=='receitas' else 'dotacoes despesa paga')+' saldo grau de execucao % '+('receita' if tipo=='receitas' else 'depesa')+' total'
    if header not in (esperado,esperado.replace('% depesa','% despesa')):
        raise ValueError('A ordem das colunas do resumo não é suportada. Não foram atribuídos montantes por aproximação.')
    pontos=[i for i in range(comeco,len(linhas)) if primeira(linhas[i])]+[len(linhas)]
    resultado=[];terminou=False
    for a,b in zip(pontos,pontos[1:]):
        excerto='\n'.join(linhas[a:b]);texto=' '.join(linhas[a:b]);codigo=None
        if terminou:raise ValueError('Existem linhas financeiras depois do total. Confirme o âmbito da tabela.')
        if re.match(r'^[0-9OoIl]{10}(?:\s|$)',texto):
            codigo=texto[:10]
            if not re.fullmatch(r'[0-9]{2}0{8}',codigo) or codigo.startswith('00'):raise ValueError('Código de capítulo ilegível ou nível de detalhe não suportado.')
            texto=texto[10:].strip()
        m=LINHA.match(texto)
        if not m:raise ValueError(f'Uma linha financeira da página {pagina["pagina"]} está incompleta.')
        nome,p,e,s,g,parte,resto=m.groups()
        if re.search(DINHEIRO,nome):raise ValueError('A linha contém mais colunas monetárias do que o formato reconhecido.')
        total=TOTAIS.get(normalizar(nome)) if codigo is None else None
        if codigo is None and total is None:raise ValueError('Rótulo de total não reconhecido.')
        if resto.strip() and (total not in ('com_saldo','despesa') or re.match(r'^[0-9+\-€%]',resto.strip())):raise ValueError('A linha financeira contém colunas ou conteúdo adicional não reconhecido.')
        if codigo != '1600000000' and parte is None:raise ValueError('Falta uma das colunas percentuais. Não foi presumido um valor zero.')
        if codigo=='1600000000' and (tipo!='receitas' or not re.fullmatch(r'saldo da gerencia anterior(?: na posse)?',normalizar(nome))):
            raise ValueError('A rubrica 16 não identifica inequivocamente o saldo anterior.')
        valores=[converter(v.removeprefix('+'),'Coluna do resumo') for v in (p,e,s)]
        if any(abs(v)>Decimal('999999999999.99') for v in valores) or min(valores[:2])<0:
            raise ValueError('Montante do quadro de execução fora do âmbito suportado.')
        if valores[0]-valores[1]!=valores[2]:raise ValueError(f'O saldo da linha «{nome}» não coincide com previsto menos executado.')
        if valores[0]:
            casas=len(g[:-1].split(',')[1]) if ',' in g else 0
            calculado=(valores[1]/valores[0]*100).quantize(Decimal(1).scaleb(-casas),rounding=ROUND_HALF_UP)
            if calculado!=Decimal(g[:-1].replace(' ','').replace('.','').replace(',','.')):raise ValueError(f'O grau de execução da linha «{nome}» não coincide com as colunas.')
        # Não incluir prosa após o total na evidência da linha.
        if resto.strip():excerto=excerto[:len(excerto)-len(resto)].rstrip()
        resultado.append({'codigo':codigo,'designacao':nome,'previsto':formatar(valores[0]),'executado':formatar(valores[1]),'fonte':fonte(pagina['pagina'],excerto),'total':total})
        terminou=total in ('com_saldo','despesa')
    return resultado


ALERTA_DATA_MAPAS='data_mapas_diferente'
PENDENCIA_MAPAS='Os mapas detalhados não coincidem com o resumo. A conferência não foi retirada automaticamente.'


def data_mapas_divergente(textos_mapas, data_relatorio):
    """Data final comum aos dois mapas quando difere da do relatório.

    Só no mesmo ano. Datas diferentes entre páginas ou entre mapas não são
    tratadas aqui: a leitura do mapa recusa-as com a mensagem habitual.
    """
    datas=set().union(*(datas_finais_mapa(t) for t in textos_mapas.values()))
    if len(datas)!=1:return None
    (data,)=datas
    return data if data!=data_relatorio and data.year==data_relatorio.year else None


def pendencia_mapas(data_mapa, data_relatorio):
    if not data_mapa:return PENDENCIA_MAPAS
    return (f'Os mapas detalhados indicam o período até {data_mapa.strftime("%d/%m/%Y")}, diferente do relatório '
            f'({data_relatorio.strftime("%d/%m/%Y")}), e os totais não coincidem com o resumo. A conferência não foi retirada automaticamente.')


def alerta_data_mapas(mapas, h):
    relatorio=mapas.receitas.data_referencia.strftime('%d/%m/%Y')
    publicada=mapas.receitas.data_final_publicada.strftime('%d/%m/%Y')
    fontes=[h['fonte_data']]
    for mapa in (mapas.receitas,mapas.despesas):
        c=mapa.cabecalhos[0];linha=next((l.strip() for l in c.excerto.splitlines() if l.strip().startswith('Data inicial')),None)
        if linha:fontes.append(fonte(c.pagina,linha))
    return {'codigo':ALERTA_DATA_MAPAS,'titulo':'Data dos mapas diferente da data do relatório',
            'mensagem':(f'O relatório apresenta a situação a {relatorio}, mas os mapas detalhados NCP26 indicam o período até {publicada}. '
                        'Todos os totais dos mapas coincidem com o resumo. Confirme no PDF que as duas datas se referem à mesma situação financeira. '
                        f'A apresentação usa a data do relatório e indica nas notas a data dos mapas.'),
            'bloqueia':True,
            'decisao':f'Confirmo que os mapas, com data final {publicada}, correspondem à situação a {relatorio} apresentada no relatório.',
            'fontes':fontes}


def analisar_execucao(documento, converter, formatar, validar_resumo):
    pendencias=[];alertas=[];resumo=None;categorias={};validacao=None;conferencia=None
    try:
        if documento['identificacao']['tipos']!=['execucao']:raise ValueError('O documento não identifica exclusivamente uma execução orçamental.')
        # A data dos mapas NCP26 é conferida com o resumo na conferência dos
        # mapas; aqui só contam as referências do relatório.
        secoes=documento['identificacao']['secoes']
        paginas_mapas={n for k in ('execucao_mapa_receitas','execucao_mapa_despesas') for c in secoes[k] for n in c['paginas']}
        referencias=[r for r in documento['identificacao']['referencias'] if r['tipo']=='data_execucao' and r['fonte']['pagina'] not in paginas_mapas]
        if len(referencias)!=1:raise ValueError('Há mais de um período ou falta uma referência inequívoca de execução.')
        ps=selecao(documento,'execucao_resumo',8)
        h=conferir_cabecalhos(documento,ps)
        if referencias[0]['valor']!=h['data_referencia']:raise ValueError('A referência documental difere do período do resumo.')
        filas={'receitas':[],'despesas':[]};resultados=[]
        for n in ps:
            pg=documento['paginas'][n-1];t=normalizar(pg['texto'])
            tipo='receitas' if 'codigo descricao previsto receita cobrada saldo' in t else 'despesas' if 'codigo descricao dotacoes despesa paga saldo' in t else None
            if tipo:filas[tipo]+=ler_tabela(pg,tipo,converter,formatar)
            elif 'resultado da execucao orcamental' in t:resultados.append(pg)
            else:raise ValueError('Uma página do resumo não corresponde às tabelas ou ao resultado reconhecidos.')
        def unica(predicado, linhas):
            rs=[r for r in linhas if predicado(r)]
            if len(rs)!=1:raise ValueError('Falta uma linha financeira inequívoca no resumo, ou existem linhas repetidas.')
            return rs[0]
        r=unica(lambda r:r['total']=='sem_saldo',filas['receitas'])
        rt=unica(lambda r:r['total']=='com_saldo',filas['receitas'])
        s=unica(lambda r:r['codigo']=='1600000000',filas['receitas'])
        d=unica(lambda r:r['total']=='despesa',filas['despesas'])
        if s['previsto']!=s['executado']:raise ValueError('O saldo anterior não coincide nas duas colunas do resumo.')
        if len(resultados)!=1:raise ValueError('Falta um resultado de execução inequívoco.')
        pg=resultados[0]
        rotulos=[r'Saldo Ano Anterior\s*\(1\)',r'Receitas\s*\(2\)',r'Despesas\s*\(3\)',r'Saldo de Execução Orçamental\s*\(1\)\+\(2\)-\(3\)']
        saldo=[]
        for rotulo in rotulos:
            ms=list(re.finditer(rotulo+r'\s+('+DINHEIRO+r')',pg['texto'],re.I))
            if len(ms)!=1:raise ValueError('O quadro de resultado está incompleto ou tem valores repetidos.')
            m=ms[0];v=converter(m[1].removeprefix('+'),'Resultado da execução')
            if abs(v)>Decimal('999999999999.99'):raise ValueError('Resultado da execução fora do limite suportado.')
            saldo.append({'valor':formatar(v),'fonte':fonte(pg['pagina'],m[0])})
        integrado = True
        if saldo[0]['valor'] != s['previsto']:
            # Alguns relatórios anteriores à integração do saldo publicam a
            # rubrica 16 a zero e mantêm os totais sem esse saldo. O montante
            # transitado só consta do resultado: preservar ambas as fontes e
            # nunca fabricar um total inclusivo que o documento não apresenta.
            integrado = not (
                converter(s['previsto'], 'Saldo na receita') == 0
                and converter(s['executado'], 'Saldo nas cobranças') == 0
                and converter(saldo[0]['valor'], 'Saldo no resultado') > 0
                and r['previsto'] == rt['previsto']
                and r['executado'] == rt['executado']
            )
        if [v['valor'] for v in saldo[1:3]] != [r['executado'], d['executado']] or (integrado and saldo[0]['valor'] != s['previsto']):
            raise ValueError('Saldo anterior, receita ou despesa do quadro de resultado diferem das tabelas do resumo.')
        campos={}
        for chave,linha,coluna in [('receita_prevista',r,'previsto'),('receita_cobrada',r,'executado'),('saldo_anterior',s,'previsto'),
                ('receita_prevista_com_saldo',rt,'previsto'),('receita_cobrada_com_saldo',rt,'executado'),('dotacoes_despesa',d,'previsto'),('despesa_paga',d,'executado')]:
            campos[chave]={'valor':linha[coluna],'fonte':linha['fonte']}
        campos['saldo_execucao']=saldo[3]
        observacoes = ['Preparação automática de tabelas reconhecidas. Valores acumulados à data de referência; saldo anterior separado da receita do período.']
        if not integrado:
            campos['saldo_anterior'] = saldo[0]
            observacoes.append('O saldo anterior consta do quadro de resultado e ainda não está integrado nos totais publicados de receitas. Os totais previsto e cobrado foram preservados sem adicionar esse saldo.')
        resumo=PedidoExecucao(ficheiro=documento['ficheiro'],paginas=ps,dados={**h,'campos':campos,
            'saldo_integrado_receita': integrado, 'fonte_saldo_nao_integrado': s['fonte'] if not integrado else None,
            'observacoes':observacoes})
        conferir_fontes(resumo.dados,{n:documento['paginas'][n-1]['texto'] for n in ps})
        validacao=validar_resumo(resumo)
        if not validacao['coincide']:pendencias.append('Os totais ou o saldo de execução não coincidem. Confirme as fontes no percurso manual.')
        for tipo in ('receitas','despesas'):
            ns=selecao(documento,'execucao_'+tipo,8);gh=conferir_cabecalhos(documento,ns,h)
            linhas=[r for n in ns for r in ler_tabela(documento['paginas'][n-1],tipo,converter,formatar) if r['codigo'] and r['codigo']!='1600000000']
            grupo=GrupoExecucao(ficheiro=documento['ficheiro'],tipo=tipo,paginas=ns,**gh,
                rubricas=[{k:v for k,v in r.items() if k!='total'} for r in linhas],codigos_fonte=[r['codigo'][:2] for r in linhas],observacoes=[])
            conferir_extracao_capitulos(grupo,{n:documento['paginas'][n-1]['texto'] for n in ns},resumo.dados.data_referencia)
            v=validar_capitulos(resumo,grupo,converter,formatar)
            categorias[tipo]={**grupo.model_dump(mode='json'),'verificacao':v}
            if not v['coincide']:pendencias.append(f'As somas dos capítulos de {tipo} não coincidem com o resumo.')
        candidatos=documento['identificacao']['secoes']
        if candidatos['execucao_mapa_receitas'] or candidatos['execucao_mapa_despesas']:
            try:
                mapas={};textos_mapas={}
                for tipo in ('receitas','despesas'):
                    ns=selecao(documento,'execucao_mapa_'+tipo,12)
                    textos_mapas[tipo]={n:documento['paginas'][n-1]['texto'] for n in ns}
                data_mapa=data_mapas_divergente(textos_mapas,resumo.dados.data_referencia)
                for tipo in ('receitas','despesas'):
                    mapas[tipo]=ler_mapa_ncp26(textos_mapas[tipo],tipo,h['entidade'],resumo.dados.data_referencia,
                        exigir_saldo=resumo.dados.saldo_integrado_receita,data_mapa=data_mapa)
                m=MapasExecucao(pdf_sha256=documento['pdf_sha256'],assinatura_resumo=assinatura_resumo(resumo),**mapas)
                v=comparar_mapas(resumo,m,converter,formatar,documento['pdf_sha256'],aceitar_data_mapa=True)
                conferencia={'mapas':m.model_dump(mode='json'),'resultado':v}
                if not v['coincide']:pendencias.append(pendencia_mapas(data_mapa,resumo.dados.data_referencia))
                elif data_mapa:alertas.append(alerta_data_mapas(m,h))
            except (HTTPException,ValueError,ValidationError) as e:
                pendencias.append('Conferência dos mapas por resolver: '+(str(e.detail) if isinstance(e,HTTPException) else str(e)))
        else:
            alertas.append({'codigo':'sem_mapas','titulo':'Mapas detalhados não incluídos','mensagem':'Não foi identificado um par de mapas NCP26 reconhecidos. A apresentação abrange o resumo e os capítulos, sem afirmar essa conferência adicional.','bloqueia':False})
    except (HTTPException,ValueError,ValidationError) as e:
        pendencias.append(str(e.detail) if isinstance(e,HTTPException) else str(e))
    a={'ficheiro':documento['ficheiro'],'pdf_sha256':documento['pdf_sha256'],'resumo':resumo.model_dump(mode='json') if resumo else None,
       'categorias':categorias,'validacao':validacao,'conferencia_mapas':conferencia,'alertas':alertas,'pendencias':pendencias,'preparado':not pendencias,
       'nota':'Resumo e capítulos reconhecidos com fontes. A conferência aritmética e dos mapas não substitui a revisão humana nem a auditoria das sub-rubricas.'}
    return assinar(a)


def aplicar_edicao(documento, original, edicao, converter, formatar, validar_resumo):
    """Revisão manual dos valores; nenhuma prova ou metadado vem do cliente."""
    try:
        edicao = EdicaoExecucao.model_validate(edicao)
    except ValidationError:
        raise HTTPException(422, 'A edição deve conter os oito campos, todos os capítulos e respetivas fontes, sem outros dados.')
    if not original['resumo'] or any(t not in original['categorias'] for t in ('receitas', 'despesas')):
        raise HTTPException(422, 'Faltam tabelas reconhecidas completas. Utilize o percurso manual para este documento.')
    if set(edicao.campos) != set(ROTULOS):
        raise HTTPException(422, 'Preencha os oito campos do resumo. Não foram presumidos valores em falta.')
    a = deepcopy(original)
    alteracoes = []
    def normalizar_valor(texto, rotulo, negativo=False):
        v = converter(texto, rotulo)
        if abs(v) > Decimal('999999999999.99') or (v < 0 and not negativo):
            raise HTTPException(400, f'Montante fora do âmbito deste resumo: {rotulo}.')
        return formatar(v)
    for chave, campo in edicao.campos.items():
        anterior = a['resumo']['dados']['campos'][chave]
        novo = campo.model_dump(mode='json')
        novo['valor'] = normalizar_valor(campo.valor, ROTULOS[chave], chave == 'saldo_execucao')
        if novo != anterior: alteracoes.append(ROTULOS[chave])
        a['resumo']['dados']['campos'][chave] = novo
    resumo = PedidoExecucao.model_validate(a['resumo'])
    # Fontes conferidas só nas páginas do resumo reconhecido, nunca em páginas
    # arbitrárias ou em texto fornecido sem correspondência com o PDF original.
    conferir_fontes(resumo.dados, {n: documento['paginas'][n-1]['texto'] for n in resumo.paginas})
    a['validacao'] = validar_resumo(resumo)
    recalculadas = {
        'Os totais ou o saldo de execução não coincidem. Confirme as fontes no percurso manual.',
        'As somas dos capítulos de receitas não coincidem com o resumo.',
        'As somas dos capítulos de despesas não coincidem com o resumo.',
        'Os mapas detalhados não coincidem com o resumo. A conferência não foi retirada automaticamente.',
    }
    a['pendencias'] = [p for p in a['pendencias'] if p not in recalculadas and not p.startswith('Os mapas detalhados indicam o período até')]
    if not a['validacao']['coincide']:
        a['pendencias'].append('Os totais ou o saldo de execução não coincidem. Reveja os valores editados.')
    for tipo in ('receitas', 'despesas'):
        grupo = GrupoExecucao.model_validate(a['categorias'][tipo])
        revistos = getattr(edicao, tipo)
        if set(revistos) != {r.codigo for r in grupo.rubricas}:
            raise HTTPException(422, f'A edição deve preservar todos os códigos de {tipo}, incluindo os de valor zero.')
        for r in grupo.rubricas:
            novo = revistos[r.codigo]
            valores = {c: normalizar_valor(getattr(novo, c), r.designacao) for c in ('previsto', 'executado')}
            if any(getattr(r, c) != v for c, v in valores.items()) or r.fonte != novo.fonte:
                alteracoes.append(f'{tipo}, capítulo {r.codigo[:2]}')
            r.previsto, r.executado, r.fonte = valores['previsto'], valores['executado'], novo.fonte
        conferir_extracao_capitulos(grupo, {n: documento['paginas'][n-1]['texto'] for n in grupo.paginas}, resumo.dados.data_referencia)
        v = validar_capitulos(resumo, grupo, converter, formatar)
        a['categorias'][tipo] = {**grupo.model_dump(mode='json'), 'verificacao': v}
        if not v['coincide']: a['pendencias'].append(f'As somas dos capítulos de {tipo} não coincidem com o resumo.')
    if alteracoes:
        resumo.dados.observacoes.append('Revisão manual no painel automático: ' + '; '.join(alteracoes) + '. Valores e fontes revistos; a presença literal e as somas não certificam a interpretação das colunas.')
    a['resumo'] = resumo.model_dump(mode='json')
    if a['conferencia_mapas']:
        # Reutilizar apenas mapas lidos no servidor. A assinatura anterior deixou
        # de ser válida após editar; associar e comparar de novo com este resumo.
        mapas = MapasExecucao.model_validate(a['conferencia_mapas']['mapas'])
        mapas.assinatura_resumo = assinatura_resumo(resumo)
        v = comparar_mapas(resumo, mapas, converter, formatar, documento['pdf_sha256'], aceitar_data_mapa=True)
        a['conferencia_mapas'] = {'mapas': mapas.model_dump(mode='json'), 'resultado': v}
        # O alerta da data afirma que os totais coincidem: refazê-lo a partir
        # desta comparação, nunca o herdar da análise anterior.
        a['alertas'] = [x for x in a['alertas'] if x['codigo'] != ALERTA_DATA_MAPAS]
        if not v['coincide']:
            a['pendencias'].append('Os mapas detalhados não coincidem com os valores editados. A conferência continua obrigatória.')
        elif mapas.receitas.data_final_publicada:
            a['alertas'].append(alerta_data_mapas(mapas, {'fonte_data': resumo.dados.fonte_data.model_dump()}))
    a['alteracoes'] = alteracoes
    a['assinatura_origem'] = original['assinatura']
    a['preparado'] = not a['pendencias']
    a['nota'] = 'Revisão dos valores editados: fontes literais, cálculos, capítulos e mapas reconhecidos conferidos no servidor. É necessário confirmar no PDF a rubrica, a coluna e o período; esta verificação não substitui a revisão humana.'
    return assinar(a)


def ler_revisao(texto):
    try:
        p = json.loads(texto)
        if not isinstance(p, dict): raise ValueError()
        return p
    except (ValueError, TypeError):
        raise HTTPException(400, 'Pedido de revisão inválido.')


def criar_rotas_execucao_auto(app,ler_pdf,converter,formatar,validar_resumo):
    async def rever(ficheiro, pedido):
        documento = await ler_pdf(ficheiro)
        a = analisar_execucao(documento, converter, formatar, validar_resumo)
        if 'edicao' in pedido:
            if pedido.get('assinatura_origem') != a['assinatura']:
                raise HTTPException(409, 'A análise da fonte mudou. Repita a preparação antes de validar as alterações.')
            a = aplicar_edicao(documento, a, pedido['edicao'], converter, formatar, validar_resumo)
        return a

    @app.post('/preparar-execucao-automatica')
    async def preparar(ficheiro:UploadFile=File(...)):
        return analisar_execucao(await ler_pdf(ficheiro),converter,formatar,validar_resumo)

    @app.post('/validar-execucao-automatica')
    async def validar(ficheiro: UploadFile = File(...), revisao: str = Form(..., max_length=250000)):
        p = ler_revisao(revisao)
        if 'edicao' not in p: raise HTTPException(400, 'Falta a edição a validar.')
        return await rever(ficheiro, p)

    @app.post('/gerar-execucao-automatica')
    async def exportar(ficheiro:UploadFile=File(...),revisao:str=Form(...,max_length=250000)):
        p=ler_revisao(revisao)
        if type(p.get('confirmado')) is not bool: raise HTTPException(400, 'Pedido de revisão inválido.')
        from temas import ler_estilo, tema_do_pedido
        estilo=ler_estilo(p.get('estilo'))
        a=await rever(ficheiro, p)
        conferir_revisao(a,p.get('assinatura'),p.get('confirmado'),p.get('decisoes',[]))
        conf=a['conferencia_mapas']
        pedido=PedidoApresentacaoExecucao(**a['resumo'],receitas=a['categorias']['receitas'],despesas=a['categorias']['despesas'],
            confirmado=True,animacoes=p.get('animacoes') is not False,mapas_solicitados=conf is not None,mapas=conf['mapas'] if conf else None,pdf_sha256=a['pdf_sha256'])
        tema=await tema_do_pedido(estilo,ficheiro)
        from execucao_powerpoint import construir_powerpoint_execucao
        return Response(construir_powerpoint_execucao(pedido,converter,formatar,validar_resumo,tema,aceitar_data_mapa=True),
            media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation',headers={'Cache-Control':'no-store',
            'Content-Disposition':f'attachment; filename="ContasClaras-execucao-{pedido.dados.data_referencia}.pptx"'})
