"""Base de regras local: um ficheiro JSON por tipo de documento (backend/regras).

As regras dão à IA local o enquadramento legal em vigor, os valores a extrair e
as orientações da análise; as contas e os indicadores são calculados pelo código.
Só entram as disposições em vigor na data em que o documento é submetido.
"""
import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

PASTA = Path(__file__).resolve().parent / 'regras'


class Disposicao(BaseModel):
    diploma: str
    disposicao: str
    resumo: str
    em_vigor_desde: date
    em_vigor_ate: date | None = None
    ligacao: str = ''


class ValorRegra(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    descricao: str = ''
    obrigatorio: bool = False
    unidade: str = 'EUR'
    secao: str = 'principal'  # pedido à IA em que o valor é extraído (ver Regra.secoes)
    designacao: list[str] = []  # palavras que têm de constar da linha do valor no documento


class ColunaGrupo(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')  # id da lista de valores dessa coluna (usado nas fórmulas)
    rotulo: str


class GrupoRegra(BaseModel):
    """Lista de linhas de um quadro. Com colunas, cada linha traz um valor por coluna
    (por exemplo, previsto e cobrado) e cada coluna é uma lista própria nas fórmulas."""
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    descricao: str = ''
    unidade: str = 'EUR'
    secao: str = 'principal'
    colunas: list[ColunaGrupo] = []
    classificacao: str = ''  # 'receita' ou 'despesa': códigos do classificador económico nas linhas


class Secao(BaseModel):
    """Pedido à IA para valores que estão noutras páginas (por exemplo, tesouraria)."""
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    procurar: list[str] = []  # palavras que identificam as páginas a enviar


class Agregado(BaseModel):
    """Soma de linhas de uma lista pelos códigos do classificador (por exemplo, receita corrente = 01 a 08)."""
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    grupo: str
    codigos: list[str]
    unidade: str = 'EUR'


class Formula(BaseModel):
    descricao: str
    formula: str


class Faixa(BaseModel):
    ate: float | None = None  # limite superior (inclusive); a última faixa não tem limite
    texto: str
    tom: str = 'neutro'  # 'positivo', 'neutro' ou 'atencao': a análise começa pelos pontos positivos


class Orientacao(BaseModel):
    """Orientação da análise que só se aplica se existirem os dados indicados (ids de valores, indicadores ou somas)."""
    texto: str
    requer: list[str] = []


class Indicador(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    formula: str
    unidade: str = ''
    explicacao: str = ''  # o que o indicador mede, em linguagem simples
    faixas: list[Faixa] = []  # leitura do valor (a primeira faixa cujo limite não é ultrapassado)


class Regra(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    nome: str
    revisto_em: date
    descricao: str = ''
    indicadores_tipo: list[str] = []
    enquadramento: list[Disposicao] = []
    valores: list[ValorRegra] = []
    grupos: list[GrupoRegra] = []
    secoes: list[Secao] = []
    agregados: list[Agregado] = []
    verificacoes: list[Formula] = []
    indicadores: list[Indicador] = []
    analise: list[str | Orientacao] = []
    finalidades: dict[str, str] = {}  # agrupamento da despesa (código) -> para que serve, em linguagem simples
    cuidados: list[str] = []


@lru_cache(maxsize=1)
def _carregar(pasta=None):
    regras = {}
    for f in sorted(Path(pasta or PASTA).glob('*.json')):
        r = Regra.model_validate_json(f.read_text(encoding='utf-8'))
        regras[r.id] = r
    if 'generico' not in regras:
        raise RuntimeError('Falta a regra «generico» na base de regras.')
    return regras


def todas():
    return _carregar()


def regra(identificador):
    return todas().get(identificador) or todas()['generico']


def em_vigor(r, data):
    return [d for d in r.enquadramento if d.em_vigor_desde <= data and (d.em_vigor_ate is None or data <= d.em_vigor_ate)]


def catalogo_para_ia():
    """Lista curta dos tipos conhecidos, para a identificação."""
    return '\n'.join(f'- {r.id}: {r.nome}. {r.descricao} Palavras típicas: {", ".join(r.indicadores_tipo) or "—"}.'
                     for r in todas().values())


def colunas(g):
    """Colunas de uma lista: as indicadas ou, sem elas, a própria lista."""
    return g.colunas or [ColunaGrupo(id=g.id, rotulo=g.rotulo)]


def texto_para_ia(r, data, secao='principal'):
    """Regras do tipo escolhido, só com as disposições em vigor na data de submissão e os valores da secção."""
    partes = [f'TIPO: {r.nome} (regras revistas em {r.revisto_em.strftime("%d/%m/%Y")}).',
              f'DATA DE SUBMISSÃO: {data.strftime("%d/%m/%Y")}. Considere apenas as disposições abaixo, em vigor nesta data.']
    vigor = em_vigor(r, data)
    if vigor:
        partes.append('ENQUADRAMENTO EM VIGOR:\n' + '\n'.join(f'- {d.diploma}, {d.disposicao}: {d.resumo}' for d in vigor))
    valores = [v for v in r.valores if v.secao == secao]
    grupos = [g for g in r.grupos if g.secao == secao]
    if valores:
        partes.append('VALORES A EXTRAIR (campo valores, um campo por id):\n' + '\n'.join(
            f'- {v.id}: {v.rotulo}{" — " + v.descricao if v.descricao else ""}{" (obrigatório)" if v.obrigatorio else " (se existir)"}' for v in valores))
    if grupos:
        partes.append('LISTAS (campo listas, um campo por id; uma entrada por linha do quadro):\n' + '\n'.join(
            f'- {g.id}: {g.rotulo} — {g.descricao}' + (' Em cada linha, um valor por coluna: '
                                                     + ', '.join(f'{c.id} ({c.rotulo})' for c in g.colunas) + '.' if g.colunas else '')
            for g in grupos))
    if r.cuidados:
        partes.append('CUIDADOS:\n' + '\n'.join(f'- {c}' for c in r.cuidados))
    return '\n\n'.join(partes)


def resumo_publico(r, data):
    """O que se mostra na aplicação e na apresentação sobre as regras aplicadas."""
    return {'id': r.id, 'nome': r.nome, 'revisto_em': r.revisto_em.isoformat(), 'data_submissao': data.isoformat(),
            'enquadramento': [d.model_dump(mode='json') for d in em_vigor(r, data)]}
