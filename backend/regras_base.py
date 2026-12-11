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
    designacao: list[str] = []  # palavras que têm de constar da linha do valor no documento


class GrupoRegra(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    descricao: str = ''
    unidade: str = 'EUR'


class Formula(BaseModel):
    descricao: str
    formula: str


class Indicador(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    rotulo: str
    formula: str
    unidade: str = ''


class Regra(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    nome: str
    revisto_em: date
    descricao: str = ''
    indicadores_tipo: list[str] = []
    enquadramento: list[Disposicao] = []
    valores: list[ValorRegra] = []
    grupos: list[GrupoRegra] = []
    verificacoes: list[Formula] = []
    indicadores: list[Indicador] = []
    analise: list[str] = []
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


def texto_para_ia(r, data):
    """Regras do tipo escolhido, só com as disposições em vigor na data de submissão."""
    partes = [f'TIPO: {r.nome} (regras revistas em {r.revisto_em.strftime("%d/%m/%Y")}).',
              f'DATA DE SUBMISSÃO: {data.strftime("%d/%m/%Y")}. Considere apenas as disposições abaixo, em vigor nesta data.']
    vigor = em_vigor(r, data)
    if vigor:
        partes.append('ENQUADRAMENTO EM VIGOR:\n' + '\n'.join(f'- {d.diploma}, {d.disposicao}: {d.resumo}' for d in vigor))
    if r.valores:
        partes.append('VALORES A EXTRAIR (campo valores, um campo por id):\n' + '\n'.join(
            f'- {v.id}: {v.rotulo}{" — " + v.descricao if v.descricao else ""}{" (obrigatório)" if v.obrigatorio else " (se existir)"}' for v in r.valores))
    if r.grupos:
        partes.append('LISTAS (campo listas, um campo por id; uma entrada por linha do quadro):\n'
                      + '\n'.join(f'- {g.id}: {g.rotulo} — {g.descricao}' for g in r.grupos))
    if r.cuidados:
        partes.append('CUIDADOS:\n' + '\n'.join(f'- {c}' for c in r.cuidados))
    return '\n\n'.join(partes)


def resumo_publico(r, data):
    """O que se mostra na aplicação e na apresentação sobre as regras aplicadas."""
    return {'id': r.id, 'nome': r.nome, 'revisto_em': r.revisto_em.isoformat(), 'data_submissao': data.isoformat(),
            'enquadramento': [d.model_dump(mode='json') for d in em_vigor(r, data)]}
