"""Valores derivados e leituras dos indicadores, calculados pela aplicação.

- Códigos do classificador económico (Decreto-Lei n.º 26/2002) nas linhas das listas:
  com eles somam-se, por exemplo, a receita corrente (capítulos 01 a 08) ou a despesa
  de capital (agrupamentos 07 a 11).
- Tempo decorrido do ano na data de referência, para comparar com as taxas de execução.
- Leitura de cada indicador pelas faixas das regras (texto simples, sem juízos).
O modelo de linguagem não faz nenhuma destas contas: só as redige na análise.
"""
import calendar
import re
import unicodedata
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

NOMES = {
    'receita': {'01': 'impostos diretos', '02': 'impostos indiretos', '03': 'contribuicoes', '04': 'taxas multas',
                '05': 'rendimentos da propriedade', '06': 'transferencias correntes', '07': 'venda de bens e servicos',
                '08': 'outras receitas correntes', '09': 'venda de bens de investimento', '10': 'transferencias de capital',
                '11': 'ativos financeiros', '12': 'passivos financeiros', '13': 'outras receitas de capital',
                '14': 'recursos proprios comunitarios', '15': 'reposicoes nao abatidas', '16': 'saldo da gerencia anterior'},
    'despesa': {'01': 'despesas com o pessoal', '02': 'aquisicao de bens e servicos', '03': 'juros e outros encargos',
                '04': 'transferencias correntes', '05': 'subsidios', '06': 'outras despesas correntes',
                '07': 'aquisicao de bens de capital', '08': 'transferencias de capital', '09': 'ativos financeiros',
                '10': 'passivos financeiros', '11': 'outras despesas de capital'},
}


def _simples(t):
    t = ''.join(c for c in unicodedata.normalize('NFD', str(t).casefold()) if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^a-z0-9 ]+', ' ', t.replace('directos', 'diretos').replace('indirectos', 'indiretos')).split())


def codigo_economico(textos, classificacao):
    """Capítulo (receita) ou agrupamento (despesa) de uma linha: «0600000000», «06 - …», «06 …» ou o nome."""
    for t in textos:
        t = str(t or '')
        m = re.search(r'(?<!\d)(\d{2})0{8}(?!\d)', t) or re.match(r'\s*(\d{2})(?:\s*[-–.]|\s+[A-Za-zÀ-ÿ])', t)
        if m and m.group(1) in NOMES.get(classificacao, {}):
            return m.group(1)
    nomes = NOMES.get(classificacao, {})
    for t in textos:
        s = _simples(t)
        for codigo, nome in sorted(nomes.items(), key=lambda x: -len(x[1])):
            if nome in s:
                return codigo
    return None


def tempo_decorrido(data_referencia):
    """Percentagem do ano decorrida até à data de referência (inclusive), ou None."""
    try:
        d = date.fromisoformat(str(data_referencia))
    except ValueError:
        return None
    dias = 366 if calendar.isleap(d.year) else 365
    return (Decimal(d.timetuple().tm_yday) / dias * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def agregados(valores, regra):
    """Somas pelos códigos do classificador. Uma lista só é usada se todas as linhas tiverem código.

    Devolve (valores por id, lista para mostrar, avisos).
    """
    classificacao, codigos_lista = {}, {}
    for g in regra.grupos:
        if g.classificacao:
            for c in (g.colunas or [g]):
                classificacao[c.id] = g.classificacao
    linhas, avisos = {}, []
    for v in valores:
        if v['estado'] == 'conferido' and v['grupo'] in classificacao:
            linhas.setdefault(v['grupo'], []).append(v)
    for grupo, vs in linhas.items():
        codigos = [codigo_economico([v['rotulo'], v['fonte']['excerto']], classificacao[grupo]) for v in vs]
        if None in codigos:
            sem = [v['rotulo'] for v, c in zip(vs, codigos) if c is None]
            avisos.append(f'Sem código do classificador em: {"; ".join(sem[:3])}. As somas por tipo de receita ou despesa não foram calculadas.')
            continue
        codigos_lista[grupo] = list(zip(codigos, vs))
    por_id, mostrar = {}, []
    for ag in regra.agregados:
        if ag.grupo not in codigos_lista:
            continue
        total = sum((Decimal(v['valor'].replace(' ', '').replace(',', '.')) for c, v in codigos_lista[ag.grupo] if c in ag.codigos), Decimal(0))
        por_id[ag.id] = total
        mostrar.append({'id': ag.id, 'rotulo': ag.rotulo, 'valor': total, 'unidade': ag.unidade, 'codigos': ag.codigos})
    return por_id, mostrar, avisos


def faixa(indicador, valor):
    """Primeira faixa cujo limite o valor não ultrapassa (texto e tom da leitura), ou None."""
    for f in indicador.faixas:
        if f.ate is None or valor <= Decimal(str(f.ate)):
            return f
    return None


def leitura(indicador, valor):
    f = faixa(indicador, valor)
    return f.texto if f else None
