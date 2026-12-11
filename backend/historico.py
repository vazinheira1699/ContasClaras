"""Histórico local das leituras confirmadas, para comparar relatórios da mesma entidade.

Quando se gera uma apresentação, os valores confirmados e os indicadores ficam em
backend/historico/<entidade>/<tipo>_<data>.json (ou em CONTASCLARAS_HISTORICO).
Ao ler um documento novo da mesma entidade e do mesmo tipo, a análise compara-o com
o relatório anterior e com o do mesmo período do ano anterior, se existirem.
Os ficheiros ficam só neste computador e não vão para o Git.
"""
import json
import os
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

PASTA = Path(__file__).resolve().parent / 'historico'


def pasta():
    return Path(os.environ.get('CONTASCLARAS_HISTORICO') or PASTA)


def _slug(texto):
    t = ''.join(c for c in unicodedata.normalize('NFD', str(texto).casefold()) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')[:80]


def _decimal(texto):
    try:
        return Decimal(str(texto).replace(' ', '').replace(',', '.'))
    except InvalidOperation:
        return None


def _formatar(v):
    return f'{v:,.2f}'.replace(',', ' ').replace('.', ',')


def _data(a):
    try:
        return date.fromisoformat(a['identificacao'].get('data_referencia') or '')
    except ValueError:
        return None


def guardar(a):
    """Guarda a leitura confirmada; devolve o caminho, ou None se faltar a entidade ou a data."""
    d, entidade = _data(a), (a['identificacao'].get('entidade') or '').strip()
    if d is None or not entidade:
        return None
    registo = {
        'entidade': entidade, 'regra_id': a['identificacao']['regra_id'], 'tipo_documento': a['identificacao']['tipo_documento'],
        'periodo': a['identificacao']['periodo'], 'data_referencia': d.isoformat(), 'ficheiro': a['ficheiro'], 'sha256': a['sha256'],
        'guardado_em': datetime.now().isoformat(timespec='seconds'),
        'valores': {v['id']: {'rotulo': v['rotulo'], 'valor': v['valor'], 'unidade': v['unidade']}
                    for v in a['valores'] if v['estado'] == 'conferido' and not v['grupo']},
        'indicadores': {i['id']: {'rotulo': i['rotulo'], 'valor': i['valor'], 'unidade': i['unidade']} for i in a['indicadores']},
    }
    destino = pasta() / _slug(entidade) / f'{registo["regra_id"]}_{d.isoformat()}.json'
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix('.tmp')
    temporario.write_text(json.dumps(registo, ensure_ascii=False, indent=1), encoding='utf-8')
    temporario.replace(destino)
    return destino


def _registos(a):
    entidade = (a['identificacao'].get('entidade') or '').strip()
    if not entidade:
        return []
    registos = []
    for f in sorted((pasta() / _slug(entidade)).glob(f'{a["identificacao"]["regra_id"]}_*.json')):
        try:
            r = json.loads(f.read_text(encoding='utf-8'))
            r['_data'] = date.fromisoformat(r['data_referencia'])
            registos.append(r)
        except (OSError, ValueError, KeyError):
            continue
    return registos


def _itens(antes, a):
    """Valores e indicadores presentes nas duas leituras, com a diferença (e a variação, nos montantes)."""
    itens = []
    atuais = {v['id']: v for v in a['valores'] if v['estado'] == 'conferido' and not v['grupo']}
    atuais.update({i['id']: i for i in a['indicadores'] if i['id'] != 'tempo_decorrido'})
    anteriores = {**antes.get('valores', {}), **antes.get('indicadores', {})}
    for i, v in atuais.items():
        if i not in anteriores:
            continue
        x, y = _decimal(anteriores[i]['valor']), _decimal(v['valor'])
        if x is None or y is None:
            continue
        item = {'valor': v['rotulo'], 'antes': anteriores[i]['valor'], 'agora': v['valor'], 'unidade': v['unidade']}
        if v['unidade'] == 'EUR':
            item['diferenca'] = _formatar(y - x)
            if x:
                item['variacao'] = _formatar((y / x - 1) * 100) + '%'
        elif v['unidade'] in ('%', 'p.p.'):
            item['diferenca'] = _formatar(y - x) + ' pontos percentuais'
        itens.append(item)
    return itens


def comparar(a):
    """Comparações com o relatório anterior e com o do mesmo período do ano anterior (se diferente)."""
    d = _data(a)
    if d is None:
        return []
    anteriores = [r for r in _registos(a) if r['_data'] < d]
    resultado = []
    if anteriores:
        r = max(anteriores, key=lambda r: r['_data'])
        resultado.append(('relatório anterior', r))
    try:
        alvo = d.replace(year=d.year - 1)
    except ValueError:  # 29 de fevereiro
        alvo = d.replace(year=d.year - 1, day=28)
    homologos = [r for r in anteriores if abs((r['_data'] - alvo).days) <= 20]
    if homologos:
        r = min(homologos, key=lambda r: abs((r['_data'] - alvo).days))
        if not resultado or resultado[0][1] is not r:
            resultado.append(('mesmo período do ano anterior', r))
        else:
            resultado[0] = ('relatório anterior (mesmo período do ano anterior)', r)
    saida = []
    for nome, r in resultado:
        itens = _itens(r, a)
        if itens:
            saida.append({'comparacao': nome, 'data': r['_data'].strftime('%d/%m/%Y'), 'periodo': r.get('periodo', ''),
                          'documento': r.get('ficheiro', ''), 'itens': itens})
    return saida
