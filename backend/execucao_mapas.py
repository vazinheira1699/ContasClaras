"""Conferência dos totais publicados em mapas NCP26 com texto extraível.

Leitura estruturada complementar à extração por IA. Só reconhece o cabeçalho
NCP26 com 13 colunas na ordem abaixo; não adivinha colunas noutros layouts e
não soma simultaneamente capítulos, subtotais e linhas de detalhe.
"""
from leitura_pdf import exigir_leitura
import hashlib
import json
import re
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, ValidationError

from execucao import Fonte, PedidoExecucao, normalizar, conferir_fontes, rotulos_execucao

NumeroMapa = Annotated[str, Field(max_length=30)]
RECEITA_HEADER = '''Previsões Receitas por cobrar de Receitas Liquidações Receitas Reembolsos e Restituições Receitas cobradas líquidas Receitas por cobrar Grau de Execução Orçamental Rubrica Descrição Corrigidas períodos anteriores liquidadas anuladas cobradas brutas Emitidos Pagos Períodos anteriores Período corrente Total no final do período Períodos Anteriores Período Corrente'''
DESPESA_HEADER = '''Despesas por pagar Dotações Cativos Descativos Compromissos Obrigações Despesas pagas líquidas Compromissos Obrigações Grau de Execução Orçamental Rubrica Descrição de periodos anteriores corrigidas Períodos anteriores Período corrente Total a transitar por pagar Períodos anteriores Período corrente'''
MONTANTE = re.compile(r'-?(?:[0-9]+|[0-9]{1,3}(?:[ .][0-9]{3})+),[0-9]{2}')


class LinhaMapa(BaseModel):
    colunas: list[NumeroMapa] = Field(min_length=13, max_length=13)
    fonte: Fonte


class MapaNCP26(BaseModel):
    tipo: Literal['receitas', 'despesas']
    entidade: str = Field(min_length=1, max_length=140)
    data_referencia: date
    data_inicial: date | None = None
    # Data final impressa no mapa quando difere da data do relatório. Só é
    # aceite na preparação automática, com decisão explícita antes de exportar.
    data_final_publicada: date | None = None
    paginas: list[int] = Field(min_length=1, max_length=12)
    cabecalhos: list[Fonte] = Field(min_length=1, max_length=12)
    total: LinhaMapa
    saldo_anterior: LinhaMapa | None = None


class MapasExecucao(BaseModel):
    pdf_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    assinatura_resumo: str = Field(pattern=r'^[a-f0-9]{64}$')
    receitas: MapaNCP26
    despesas: MapaNCP26


def assinatura_resumo(resumo):
    # Só os campos de origem/revisão; opções de exportação não afetam a leitura.
    dados = {k: resumo.model_dump(mode='json')[k] for k in ('ficheiro', 'paginas', 'dados')}
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def _paginas(valor, total):
    if not re.fullmatch(r'\d+(?:\s*,\s*\d+)*', valor):
        raise HTTPException(400, 'Indique as páginas dos mapas separadas por vírgulas.')
    ns = [int(n) for n in valor.split(',')]
    if not 1 <= len(ns) <= 12 or len(set(ns)) != len(ns) or any(not 1 <= n <= total for n in ns):
        raise HTTPException(400, 'Selecione até 12 páginas distintas existentes no PDF para cada mapa.')
    return ns


def _ler_linha(linhas, indice):
    valores = linhas[indice+1:indice+14]
    if len(valores) != 13 or not all(MONTANTE.fullmatch(v) for v in valores):
        return None
    # Uma 14.ª coluna numérica indica um layout diferente, nunca truncar.
    if indice+14 < len(linhas) and MONTANTE.fullmatch(linhas[indice+14]):
        return None
    return valores


DATA_MAPA = re.compile(r'Data inicial:\s*(.*?)\s+Final:\s*(\d{2}([/-])\d{2}\3\d{4})')


def _data(texto):
    return datetime.strptime(texto.replace('-', '/'), '%d/%m/%Y').date()


def datas_finais_mapa(textos):
    """Datas finais impressas nas páginas de um mapa, sem as validar."""
    datas = set()
    for texto in textos.values():
        m = DATA_MAPA.search(texto)
        if m:
            try: datas.add(_data(m.group(2)))
            except ValueError: pass
    return datas


def ler_mapa_ncp26(textos, tipo, entidade, data_esperada, exigir_saldo=True, data_mapa=None):
    """data_mapa: data final diferente do relatório, aceite apenas para comparar
    os montantes; fica registada em data_final_publicada."""
    header = RECEITA_HEADER if tipo == 'receitas' else DESPESA_HEADER
    nome = 'Receita' if tipo == 'receitas' else 'Despesa'
    totais, saldos, cabecalhos, datas_iniciais, datas_finais = [], [], [], [], []
    for pagina, texto in textos.items():
        linhas = [l.strip().replace('\u00a0', ' ').replace('\u202f', ' ') for l in texto.splitlines() if l.strip()]
        if not linhas or normalizar(linhas[0]).casefold() != normalizar(entidade).casefold():
            raise HTTPException(422, f'Entidade diferente ou não identificada no cabeçalho da página {pagina}.')
        titulo = f'Demonstração de Execução Orçamental da {nome} - NCP26'
        if normalizar(titulo).casefold() not in normalizar(texto).casefold():
            raise HTTPException(422, f'A página {pagina} não identifica o mapa detalhado NCP26 de {tipo}.')
        if not re.search(r'Classificação Inicial:\s*0000000000\s+Final:\s*9999999999', texto):
            raise HTTPException(422, f'O mapa da página {pagina} não abrange toda a classificação. Não compare um subtotal com o resumo global.')
        # Datas com barras (31/08/2026) ou hífenes (31-10-2025).
        marcador = DATA_MAPA.search(texto)
        if not marcador:
            raise HTTPException(422, f'Não foi encontrada a data final do mapa na página {pagina}.')
        try:
            fim = _data(marcador.group(2))
            inicio_str = marcador.group(1).strip()
            if not re.fullmatch(r'\d{2}([/-])\d{2}\1\d{4}|/\s*/|-\s*-', inicio_str):
                raise ValueError('Data inicial não reconhecida')
            inicio = _data(inicio_str) if re.fullmatch(r'\d{2}([/-])\d{2}\1\d{4}', inicio_str) else None
        except ValueError:
            raise HTTPException(422, f'Data inválida no mapa da página {pagina}.')
        ano = re.search(r'Ano:\s*(\d{4})', texto)
        if fim not in (data_esperada, data_mapa) or not ano or int(ano.group(1)) != fim.year:
            raise HTTPException(422, f'O período da página {pagina} difere da data revista no resumo.')
        datas_finais.append(fim)
        if inicio is not None and inicio > fim:
            raise HTTPException(422, 'A data inicial do mapa é posterior à data final.')
        datas_iniciais.append(inicio)
        primeiro_codigo = re.search(r'(?m)^(?:[RD]\d+(?:\.\d+)*|[0-9]{10})\s*$', texto)
        primeiro_total = re.search(r'(?m)^Total\s*\n(?=-?[0-9][0-9 .]*,[0-9]{2}\s*$)', texto)
        inicios = [m.start() for m in (primeiro_codigo, primeiro_total) if m]
        trecho_header = texto[:min(inicios)] if inicios else texto[:1600]
        if normalizar(header).casefold() not in normalizar(trecho_header).casefold():
            raise HTTPException(422, f'Cabeçalho ou ordem das colunas não suportado na página {pagina}. Não foram atribuídos valores por aproximação.')
        cabecalhos.append(Fonte(pagina=pagina, excerto=trecho_header.strip()))
        for i, linha in enumerate(linhas):
            if linha != 'Total' and not (tipo == 'receitas' and linha == '1600000000'):
                continue
            # A rubrica 16 tem uma linha de designação antes das 13 colunas.
            indice = i+1 if linha == '1600000000' else i
            if indice >= len(linhas): continue
            if linha == '1600000000' and normalizar(linhas[indice]).casefold() != 'saldo da gerência anterior':
                raise HTTPException(422, f'A designação da rubrica 16 não identifica o saldo anterior na página {pagina}.')
            valores = _ler_linha(linhas, indice)
            if valores is None:
                if linha == '1600000000':
                    raise HTTPException(422, f'A rubrica 16 da página {pagina} não apresenta as 13 colunas completas. Não foi tratada como ausente ou zero.')
                continue  # O "Total" do cabeçalho não é uma linha financeira.
            fim_linha = indice+14
            excerto = '\n'.join(linhas[i:fim_linha])
            registro = LinhaMapa(colunas=valores, fonte=Fonte(pagina=pagina, excerto=excerto))
            (saldos if linha == '1600000000' else totais).append(registro)
    if len(set(datas_iniciais)) != 1:
        raise HTTPException(422, 'As páginas do mesmo mapa não indicam a mesma data inicial.')
    if len(set(datas_finais)) != 1:
        raise HTTPException(422, 'As páginas do mesmo mapa não indicam a mesma data final.')
    if len(totais) != 1:
        raise HTTPException(422, f'O mapa de {tipo} deve ter um único Total com as 13 colunas. Inclua a página final do mapa e evite juntar mapas diferentes.')
    if tipo == 'receitas' and (len(saldos) > 1 or (exigir_saldo and len(saldos) != 1)):
        raise HTTPException(422, 'Falta uma linha inequívoca de saldo anterior no mapa de receitas. A ausência não foi tratada como zero.')
    return MapaNCP26(tipo=tipo, entidade=entidade, data_referencia=data_esperada, data_inicial=datas_iniciais[0],
                    data_final_publicada=datas_finais[0] if datas_finais[0] != data_esperada else None,
                    paginas=list(textos), cabecalhos=cabecalhos, total=totais[0], saldo_anterior=saldos[0] if saldos else None)


def comparar_mapas(resumo, mapas, converter, formatar, pdf_sha256=None, aceitar_data_mapa=False):
    """aceitar_data_mapa: só a preparação automática, que exige uma decisão
    explícita antes de exportar, compara mapas com outra data final."""
    integrado = resumo.dados.saldo_integrado_receita
    rotulos = rotulos_execucao(resumo.dados)
    if mapas.assinatura_resumo != assinatura_resumo(resumo):
        raise HTTPException(400, 'O resumo foi alterado depois da conferência. Volte a conferir os mapas detalhados.')
    if pdf_sha256 is not None and mapas.pdf_sha256 != pdf_sha256:
        raise HTTPException(400, 'A conferência dos mapas pertence a outro PDF.')
    if mapas.receitas.data_inicial and mapas.despesas.data_inicial and mapas.receitas.data_inicial != mapas.despesas.data_inicial:
        raise HTTPException(400, 'Receitas e despesas indicam datas iniciais diferentes.')
    publicadas = {mapas.receitas.data_final_publicada, mapas.despesas.data_final_publicada}
    if publicadas != {None}:
        if not aceitar_data_mapa:
            raise HTTPException(400, 'Os mapas indicam uma data final diferente da data do relatório. Utilize a preparação automática para rever e confirmar essa diferença.')
        if len(publicadas) != 1:
            raise HTTPException(400, 'Receitas e despesas indicam datas finais diferentes.')
    for tipo in ('receitas', 'despesas'):
        mapa = getattr(mapas, tipo)
        if mapa.tipo != tipo or mapa.entidade != resumo.dados.entidade or mapa.data_referencia != resumo.dados.data_referencia:
            raise HTTPException(400, 'Os mapas não correspondem à entidade, tipo e data do resumo.')
        if any(p < 1 for p in mapa.paginas) or len(set(mapa.paginas)) != len(mapa.paginas):
            raise HTTPException(400, 'Páginas do mapa inválidas ou repetidas.')
        if [f.pagina for f in mapa.cabecalhos] != mapa.paginas:
            raise HTTPException(400, 'Falta o cabeçalho de uma das páginas do mapa.')
        for linha in [mapa.total] + ([mapa.saldo_anterior] if mapa.saldo_anterior else []):
            if linha.fonte.pagina not in mapa.paginas:
                raise HTTPException(400, 'Fonte fora das páginas do mapa.')
            partes = [l.strip() for l in linha.fonte.excerto.splitlines() if l.strip()]
            valores_fonte = partes[-13:]
            if valores_fonte != linha.colunas or not all(MONTANTE.fullmatch(v) for v in valores_fonte):
                raise HTTPException(400, 'Os valores guardados não correspondem à linha de origem do mapa. Volte a conferir o PDF.')
        # Reinterpretar as fontes recebidas também na exportação: o browser não
        # fornece uma validação nem determina a ordem das colunas.
        textos = {f.pagina: f.excerto for f in mapa.cabecalhos}
        for linha in [mapa.total] + ([mapa.saldo_anterior] if mapa.saldo_anterior else []):
            textos[linha.fonte.pagina] += '\n' + linha.fonte.excerto
        revisto = ler_mapa_ncp26(textos, tipo, mapa.entidade, mapa.data_referencia, exigir_saldo=integrado,
                                 data_mapa=mapa.data_final_publicada)
        saldo_revisto = revisto.saldo_anterior.colunas if revisto.saldo_anterior else None
        saldo_guardado = mapa.saldo_anterior.colunas if mapa.saldo_anterior else None
        if (revisto.data_inicial != mapa.data_inicial or revisto.data_final_publicada != mapa.data_final_publicada
                or revisto.total.colunas != mapa.total.colunas or (tipo == 'receitas' and saldo_revisto != saldo_guardado)):
            raise HTTPException(400, 'As colunas ou o período guardados diferem das fontes do mapa.')
    r = [converter(v, 'Coluna do mapa de receitas') for v in mapas.receitas.total.colunas]
    d = [converter(v, 'Coluna do mapa de despesas') for v in mapas.despesas.total.colunas]
    saldo = mapas.receitas.saldo_anterior
    if integrado and saldo is None: raise HTTPException(400, 'Falta a linha de saldo anterior do mapa de receitas.')
    s = [converter(v, 'Saldo anterior no mapa') for v in saldo.colunas] if saldo else None
    if not integrado and s is not None and any(s[:11]):
        raise HTTPException(400, 'O mapa apresenta saldo anterior não nulo, mas o resumo declara que ainda não está integrado. Reveja o âmbito; a rubrica não foi omitida.')
    verificacoes = []
    def conferir(nome, valor, esperado, fontes, fonte_resumo=None, formula=None):
        verificacoes.append({'nome': nome, 'mapa': formatar(valor), 'resumo': formatar(esperado),
            'diferenca': formatar(valor-esperado), 'coincide': valor == esperado,
            'fontes_mapa': [f.model_dump() for f in fontes],
            'fonte_resumo': fonte_resumo.model_dump() if fonte_resumo else None, 'formula': formula})
    rt, dt = mapas.receitas.total.fonte, mapas.despesas.total.fonte
    saldo_resultado = resumo.dados.campos.get('saldo_anterior')
    if saldo_resultado is None or saldo_resultado.valor is None or saldo_resultado.fonte is None:
        raise HTTPException(400, 'Falta rever no resumo: Saldo da gerência anterior.')
    transitado = converter(saldo_resultado.valor, 'Saldo anterior no resultado')
    verificacoes_receitas = [
        ('receita_prevista', r[0], [rt], 'Total — coluna Previsões corrigidas; saldo anterior ainda não integrado'),
        ('receita_cobrada', r[9], [rt], 'Total — coluna Receitas cobradas líquidas / Total; saldo anterior ainda não integrado'),
    ]
    if integrado:
        st = saldo.fonte
        verificacoes_receitas = [
            ('receita_prevista', r[0]-s[0], [rt, st], 'Previsões corrigidas totais − previsão de saldo anterior'),
            ('receita_cobrada', r[9]-s[9], [rt, st], 'Receitas cobradas líquidas totais − saldo anterior apresentado nas cobranças'),
            ('saldo_anterior', s[0], [st], 'Saldo anterior — coluna Previsões corrigidas'),
        ]
    for chave, valor, fontes, formula in verificacoes_receitas + [
        ('receita_prevista_com_saldo', r[0], [rt], 'Total — coluna Previsões corrigidas'),
        ('receita_cobrada_com_saldo', r[9], [rt], 'Total — coluna Receitas cobradas líquidas / Total'),
        ('dotacoes_despesa', d[1], [dt], 'Total — coluna Dotações corrigidas'),
        ('despesa_paga', d[8], [dt], 'Total — coluna Despesas pagas líquidas / Total'),
        ('saldo_execucao', r[9]-d[8] if integrado else transitado+r[9]-d[8], [rt, dt],
            'Receitas cobradas líquidas totais − despesas pagas líquidas totais' if integrado else 'Saldo anterior do quadro de resultado + receitas cobradas líquidas totais − despesas pagas líquidas totais'),
    ]:
        campo = resumo.dados.campos.get(chave)
        if campo is None or campo.valor is None or campo.fonte is None:
            raise HTTPException(400, f'Falta rever no resumo: {rotulos[chave]}.')
        conferir(rotulos[chave], valor, converter(campo.valor, chave), fontes, campo.fonte, formula)
        if chave == 'saldo_execucao' and not integrado:
            verificacoes[-1]['fonte_saldo_anterior'] = saldo_resultado.fonte.model_dump()
    if integrado:
        conferir('Saldo anterior apresentado nas cobranças', s[9], transitado, [st], saldo_resultado.fonte,
                 'Saldo anterior — coluna Receitas cobradas líquidas / Total')
    internos = []
    for nome, anteriores, corrente, publicado, fonte in [
        ('Receita líquida', r[7], r[8], r[9], rt),
        ('Despesa paga líquida', d[6], d[7], d[8], dt),
    ]:
        internos.append({'nome': nome, 'anteriores': formatar(anteriores), 'corrente': formatar(corrente),
                         'calculado': formatar(anteriores+corrente), 'publicado': formatar(publicado),
                         'coincide': anteriores+corrente == publicado, 'fonte': fonte.model_dump()})
    taxas = []
    for nome, publicado, corrente, total, base, fonte in [
        ('Receita incluindo saldo anterior' if integrado else 'Receita publicada sem saldo anterior integrado', r[12], r[8], r[9], r[0], rt),
        ('Despesa paga face às dotações corrigidas', d[12], d[7], d[8], d[1], dt),
    ]:
        taxa_corrente = None if base == 0 else formatar(corrente/base*100)
        taxa_total = None if base == 0 else formatar(total/base*100)
        taxas.append({'nome': nome, 'publicada': formatar(publicado), 'base': formatar(base),
            'numerador_corrente': formatar(corrente), 'numerador_total': formatar(total),
            'calculada_corrente': taxa_corrente, 'calculada_total': taxa_total,
            'confere_corrente': taxa_corrente == formatar(publicado) if taxa_corrente is not None else None,
            'confere_total': taxa_total == formatar(publicado) if taxa_total is not None else None,
            'fonte': fonte.model_dump()})
    observacoes = ['Conferência dos totais publicados em mapas NCP26. A coincidência dos montantes não substitui a revisão das colunas no PDF nem a auditoria das sub-rubricas.']
    if not integrado:
        observacoes.append(f'O saldo anterior é obtido do quadro de resultado, na página {saldo_resultado.fonte.pagina}, e ainda não está integrado nos totais de receita. Não foi inventada uma rubrica 16 nem um total inclusivo no mapa; o saldo anterior não foi conferido com o mapa de receitas.')
    if mapas.receitas.data_final_publicada:
        observacoes.append(f'Os mapas indicam o período até {mapas.receitas.data_final_publicada.strftime("%d/%m/%Y")}, '
                           f'diferente da data do relatório ({resumo.dados.data_referencia.strftime("%d/%m/%Y")}). '
                           'Os montantes foram comparados com o resumo; a correspondência entre as duas datas exige confirmação na fonte.')
    if mapas.receitas.data_inicial is None or mapas.despesas.data_inicial is None:
        observacoes.append('A data inicial não está preenchida em pelo menos um mapa. Foi confirmada a data final indicada no documento, sem inventar uma data de início.')
    for t in taxas:
        if t['confere_corrente'] and not t['confere_total']:
            observacoes.append(f"{t['nome']}: a taxa publicada coincide com a coluna do período corrente e difere da taxa calculada com o total. As bases devem ser apresentadas separadamente.")
        elif t['confere_corrente'] is False and t['confere_total'] is False:
            observacoes.append(f"{t['nome']}: a taxa publicada não foi reproduzida com estas duas bases. Reveja o cabeçalho e eventuais ajustamentos do mapa.")
    return {'coincide': all(v['coincide'] for v in verificacoes+internos), 'verificacoes': verificacoes,
            'saldo_anterior_conferido_no_mapa': integrado,
            'internos': internos, 'taxas': taxas, 'observacoes': observacoes}


def criar_rota_mapas(app, ler_pdf, converter, formatar):
    @app.post('/conferir-mapas-execucao')
    async def conferir(ficheiro: UploadFile = File(...), resumo: str = Form(..., max_length=524288),
                       paginas_receitas: str = Query(...), paginas_despesas: str = Query(...)):
        try: pedido = PedidoExecucao.model_validate_json(resumo)
        except (ValidationError, ValueError): raise HTTPException(400, 'Resumo inválido para conferir os mapas.')
        if not pedido.dados.entidade or not pedido.dados.data_referencia:
            raise HTTPException(400, 'Confirme a entidade e a data no resumo antes de conferir os mapas.')
        conteudo = await ficheiro.read(); await ficheiro.seek(0)
        documento = await ler_pdf(ficheiro)
        if pedido.ficheiro != documento['ficheiro']:
            raise HTTPException(400, 'O resumo não corresponde ao nome do PDF carregado.')
        if len(set(pedido.paginas)) != len(pedido.paginas) or any(not 1 <= n <= documento['total_paginas'] for n in pedido.paginas):
            raise HTTPException(400, 'Páginas de origem do resumo inválidas.')
        exigir_leitura(documento, pedido.paginas)
        conferir_fontes(pedido.dados, {n: documento['paginas'][n-1]['texto'] for n in pedido.paginas})
        grupos = {}
        for tipo, selecao in [('receitas', paginas_receitas), ('despesas', paginas_despesas)]:
            numeros = _paginas(selecao, documento['total_paginas'])
            exigir_leitura(documento, numeros)
            textos = {n: documento['paginas'][n-1]['texto'] for n in numeros}
            grupos[tipo] = ler_mapa_ncp26(textos, tipo, pedido.dados.entidade, pedido.dados.data_referencia,
                exigir_saldo=pedido.dados.saldo_integrado_receita)
        if grupos['receitas'].data_inicial and grupos['despesas'].data_inicial and grupos['receitas'].data_inicial != grupos['despesas'].data_inicial:
            raise HTTPException(422, 'Receitas e despesas têm datas iniciais diferentes. Confirme a comparabilidade dos mapas.')
        mapas = MapasExecucao(pdf_sha256=hashlib.sha256(conteudo).hexdigest(), assinatura_resumo=assinatura_resumo(pedido), **grupos)
        resultado = comparar_mapas(pedido, mapas, converter, formatar, mapas.pdf_sha256)
        return {'mapas': mapas.model_dump(mode='json'), 'resultado': resultado}
