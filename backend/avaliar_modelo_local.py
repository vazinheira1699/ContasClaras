"""Compara modelos do Ollama nas extrações da aplicação, com os documentos de teste.

Uso, na pasta backend e com o Ollama aberto (Windows):
    .venv\\Scripts\\python.exe avaliar_modelo_local.py qwen3:14b qwen3.8:27b
    .venv\\Scripts\\python.exe avaliar_modelo_local.py qwen3.8:27b --todos

Os valores certos vêm da leitura automática por regras, que reconhece estes
documentos e confere as somas. Cada modelo faz as mesmas extrações do percurso
manual (resumo e capítulos da execução; totais e capítulos do orçamento) e o
resultado é comparado valor a valor. Também mede o tempo e quanto do modelo
ficou na placa gráfica. Por omissão usa um documento por entidade; --todos usa
todos. O relatório fica em avaliacao-modelo-local.txt, nesta pasta.
"""
import argparse
import os
import sys
import time
from collections import Counter
from pathlib import Path

os.environ.setdefault('CONTASCLARAS_OLLAMA_TEMPO', '1800')  # um modelo maior pode demorar bastante mais

import httpx
from fastapi.testclient import TestClient

import ia_local
from execucao import ROTULOS
from execucao_automatica import analisar_execucao
from leitura_pdf import ler_documento
from main import app, converter_montante, formatar_decimal
from orcamento_automatico import analisar_orcamento

PASTA_TESTE = Path(__file__).resolve().parents[1] / 'documentos-teste'
RELATORIO = Path(__file__).with_name('avaliacao-modelo-local.txt')
VALIDAR = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
CAMPOS = list(ROTULOS)
linhas_relatorio = []


def escrever(texto=''):
    print(texto, flush=True)
    linhas_relatorio.append(texto)


def numero(texto):
    try:
        return converter_montante(str(texto).replace('€', '').strip(), 'valor') if texto not in (None, '') else None
    except Exception:
        return None


def iguais(a, b):
    na, nb = numero(a), numero(b)
    return na is not None and na == nb


def ollama(caminho, dados=None, tempo=30):
    with httpx.Client(timeout=tempo) as c:
        r = c.post(ia_local.URL_OLLAMA + caminho, json=dados) if dados is not None else c.get(ia_local.URL_OLLAMA + caminho)
        r.raise_for_status()
        return r.json()


def preparar_casos(todos):
    """Documentos de teste com os valores certos, lidos pelas regras."""
    casos, entidades = [], set()
    for f in sorted(PASTA_TESTE.glob('*.pdf')):
        documento = ler_documento(f.read_bytes(), f.name)
        tipos = documento['identificacao']['tipos']
        if tipos == ['execucao']:
            a = analisar_execucao(documento, converter_montante, formatar_decimal, VALIDAR)
            if not a['preparado']:
                continue
            chave = ('execucao', a['resumo']['dados']['entidade'])
        elif tipos == ['orcamento']:
            a = analisar_orcamento(documento)
            if not a['preparado']:
                continue
            chave = ('orcamento', a['entidade']['valor'])
        else:
            continue
        if todos or chave not in entidades:
            entidades.add(chave)
            casos.append((chave[0], f, a))
    return sorted(casos, key=lambda c: c[0])  # execução primeiro: evita recarregar o modelo com outro contexto


def resultado(r, certos, total, extra=''):
    if r.status_code == 200:
        return {'estado': 'ok', 'certos': certos, 'total': total, 'nota': extra}
    detalhe = r.json().get('detail', r.text) if r.headers.get('content-type', '').startswith('application/json') else r.text
    estado = {422: 'recusado pelas conferências', 504: 'tempo esgotado'}.get(r.status_code, f'erro {r.status_code}')
    return {'estado': estado, 'certos': 0, 'total': total, 'nota': str(detalhe).split('. ')[0][:150]}


def avaliar_execucao(cliente, f, a):
    pdf = {'ficheiro': (f.name, f.read_bytes(), 'application/pdf')}
    dados = a['resumo']['dados']
    r = cliente.post('/extrair-execucao', files=pdf, params={'paginas': ','.join(map(str, a['resumo']['paginas']))})
    if r.status_code == 200:
        obtidos = r.json()['dados']
        certos = sum(iguais(obtidos['campos'][k]['valor'], dados['campos'][k]['valor']) for k in CAMPOS)
        certos += obtidos.get('data_referencia') == dados['data_referencia']
        certos += bool(obtidos.get('entidade')) and dados['entidade'].casefold() in obtidos['entidade'].casefold()
        yield 'resumo', resultado(r, certos, len(CAMPOS) + 2)
    else:
        yield 'resumo', resultado(r, 0, len(CAMPOS) + 2)
    for tipo in ('receitas', 'despesas'):
        grupo = a['categorias'][tipo]
        r = cliente.post('/extrair-capitulos-execucao', files=pdf, params={
            'paginas': ','.join(map(str, grupo['paginas'])), 'tipo': tipo, 'data_esperada': dados['data_referencia']})
        certos, extra = 0, ''
        if r.status_code == 200:
            obtidos = {l['codigo'][:2]: l for l in r.json()['rubricas']}
            for ref in grupo['rubricas']:
                l = obtidos.get(ref['codigo'][:2])
                certos += bool(l) and iguais(l['previsto'], ref['previsto']) and iguais(l['executado'], ref['executado'])
            a_mais = len(set(obtidos) - {ref['codigo'][:2] for ref in grupo['rubricas']})
            extra = f'{a_mais} capítulo(s) a mais' if a_mais else ''
        yield f'capítulos {tipo}', resultado(r, certos, len(grupo['rubricas']), extra)


def avaliar_orcamento(cliente, f, a):
    pdf = {'ficheiro': (f.name, f.read_bytes(), 'application/pdf')}
    g, comp = a['grupos'], a['comparacao']
    r = cliente.post('/extrair-totais', files=pdf, params={'pagina': comp['fonte']['pagina']})
    certos = 0
    if r.status_code == 200:
        d = r.json()['dados']
        certos = (iguais(d['receita_total'], g['receitas']['total']['valor']) + iguais(d['despesa_total'], g['despesas']['total']['valor'])
                  + iguais(d['orcamento_inicial_anterior'], comp['anterior']) + (d['ano'] == a['ano']) + (d['ano_anterior'] == comp['ano_anterior']))
    yield 'totais', resultado(r, certos, 5)
    for tipo in ('receitas', 'despesas'):
        grupo = g[tipo]
        r = cliente.post('/extrair-categorias', files=pdf, params={'pagina': grupo['paginas'][0], 'tipo': tipo, 'ano_esperado': a['ano']})
        certos, extra = 0, ''
        if r.status_code == 200:
            obtidos = Counter(numero(x['valor']) for x in r.json()['rubricas'])
            esperados = Counter(numero(x['valor']) for x in grupo['rubricas'])
            certos = sum((obtidos & esperados).values())
            a_mais = sum((obtidos - esperados).values())
            extra = f'{a_mais} valor(es) a mais' if a_mais else ''
        yield f'capítulos {tipo}', resultado(r, certos, len(grupo['rubricas']), extra)


def na_placa(modelo):
    try:
        for m in ollama('/api/ps')['models']:
            if m['name'] == modelo or m.get('model') == modelo:
                return round(100 * m.get('size_vram', 0) / m['size']) if m.get('size') else None
    except Exception:
        return None


def main():
    p = argparse.ArgumentParser(description='Compara modelos do Ollama nas extrações do ContasClaras.')
    p.add_argument('modelos', nargs='*', help='por exemplo: qwen3:14b qwen3.8:27b')
    p.add_argument('--todos', action='store_true', help='usar todos os documentos de teste, não só um por entidade')
    args = p.parse_args()
    modelos = args.modelos or [ia_local.modelo()]
    try:
        versao = ollama('/api/version')['version']
        instalados = {m['name'] for m in ollama('/api/tags')['models']}
    except Exception:
        sys.exit('Não foi possível ligar ao Ollama. Abra a aplicação Ollama e tente de novo.')
    escrever(f'Avaliação de modelos locais · {time.strftime("%Y-%m-%d %H:%M")} · Ollama {versao}')
    escrever('A ler os documentos de teste e os valores certos (leitura por regras)...')
    casos = preparar_casos(args.todos)
    if not casos:
        sys.exit(f'Não há documentos de teste reconhecidos em {PASTA_TESTE}.')
    escrever(f'{len(casos)} documentos: ' + '; '.join(f.name for _, f, _ in casos))
    resumo = {}
    cliente = TestClient(app)
    for modelo in modelos:
        escrever(); escrever(f'=== {modelo} ===')
        if modelo not in instalados and modelo + ':latest' not in instalados:
            escrever(f'Modelo não instalado. Corra: ollama pull {modelo}')
            continue
        os.environ['CONTASCLARAS_OLLAMA_MODELO'] = modelo
        total = {'certos': 0, 'valores': 0, 'chamadas': 0, 'falhas': 0, 'segundos': 0.0, 'placa': None}
        for tipo, f, a in casos:
            avaliar = avaliar_execucao if tipo == 'execucao' else avaliar_orcamento
            inicio = time.monotonic()
            for nome, res in avaliar(cliente, f, a):
                segundos = time.monotonic() - inicio
                inicio = time.monotonic()
                if total['placa'] is None:
                    total['placa'] = na_placa(modelo)
                total['chamadas'] += 1; total['segundos'] += segundos
                total['certos'] += res['certos']; total['valores'] += res['total']
                total['falhas'] += res['estado'] != 'ok'
                nota = f' · {res["nota"]}' if res['nota'] else ''
                escrever(f'  {f.name} · {nome}: {res["certos"]}/{res["total"]} certos · {res["estado"]} · {segundos:.0f} s{nota}')
        try:
            ollama('/api/generate', {'model': modelo, 'keep_alive': 0})  # liberta a memória para o modelo seguinte
        except Exception:
            pass
        resumo[modelo] = total
    escrever(); escrever('=== Resumo ===')
    escrever(f'{"Modelo":<22}{"Valores certos":>16}{"Falhas":>8}{"Tempo médio":>13}{"Total":>9}{"Na placa":>10}')
    for modelo, t in resumo.items():
        if not t['chamadas']:
            continue
        pct = f'{100 * t["certos"] / t["valores"]:.0f}%' if t['valores'] else '-'
        placa = f'{t["placa"]}%' if t['placa'] is not None else '?'
        escrever(f'{modelo:<22}{t["certos"]:>6}/{t["valores"]:<4}{pct:>5}{t["falhas"]:>8}{t["segundos"] / t["chamadas"]:>11.0f} s'
                 f'{t["segundos"] / 60:>7.1f} m{placa:>10}')
    escrever()
    escrever('Valores certos: comparados com a leitura por regras. Falhas: respostas recusadas pelas conferências,')
    escrever('tempo esgotado ou erro. Na placa: parte do modelo na memória da placa gráfica (abaixo de 100% fica mais lento).')
    escrever('O primeiro pedido de cada modelo inclui o tempo de carregamento.')
    RELATORIO.write_text('\n'.join(linhas_relatorio) + '\n', encoding='utf-8')
    print(f'\nRelatório guardado em {RELATORIO}')


if __name__ == '__main__':
    main()
