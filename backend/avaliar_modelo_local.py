"""Compara modelos do Ollama no percurso único, com os documentos de teste.

Uso, na pasta backend e com o Ollama aberto (Windows):
    .venv\\Scripts\\python.exe avaliar_modelo_local.py qwen3:14b qwen3.8:27b
    .venv\\Scripts\\python.exe avaliar_modelo_local.py qwen3.8:27b --todos

Para cada documento, o modelo identifica o tipo e extrai os valores, como na
aplicação. O resultado é comparado com uma leitura ideal, obtida da leitura por
regras (que reconhece estes documentos): tipo certo, valores principais certos,
valores das listas (capítulos) certos, contas que coincidem, valores recusados
pelas conferências e tempo. Por omissão usa um documento por entidade e o Excel
do balanço (entidade ABRANTES); --todos usa todos. O relatório fica em
avaliacao-modelo-local.txt e o detalhe de cada documento (pedidos, tokens,
respostas do modelo e valores recusados) em avaliacao-respostas/<modelo>/,
nesta pasta. Nenhum dos dois vai para o Git.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from datetime import date
from pathlib import Path

os.environ.setdefault('CONTASCLARAS_OLLAMA_TEMPO', '3600')  # um modelo maior pode demorar bastante mais

import httpx
from fastapi import HTTPException

import documento_ia as d
import ia_local
import regras_base
import ia_local_simulada
from leitura_pdf import ler_documento

PASTA_TESTE = Path(__file__).resolve().parents[1] / 'documentos-teste'
RELATORIO = Path(__file__).with_name('avaliacao-modelo-local.txt')
DIAGNOSTICO = Path(__file__).with_name('avaliacao-respostas')
EXCEL, ENTIDADE_EXCEL = 'BLC_2025_19.10.2026.xlsx', 'ABRANTES'
linhas = []


def escrever(texto=''):
    print(texto, flush=True)
    linhas.append(texto)


def ollama(caminho, dados=None):
    with httpx.Client(timeout=30) as c:
        r = c.post(ia_local.URL_OLLAMA + caminho, json=dados) if dados is not None else c.get(ia_local.URL_OLLAMA + caminho)
        r.raise_for_status()
        return r.json()


def documentos(todos):
    escolhidos, vistos = [], set()
    for f in sorted(PASTA_TESTE.glob('*.pdf')):
        ident = ler_documento(f.read_bytes(), f.name)['identificacao']
        if ident['tipos'] not in (['execucao'], ['orcamento']):
            continue
        chave = (ident['tipos'][0], tuple(sorted(e['valor'] for e in ident['entidades'])[:1]))
        if todos or chave not in vistos:
            vistos.add(chave)
            escolhidos.append((f.name, None))
    if (PASTA_TESTE / EXCEL).exists():
        escolhidos.append((EXCEL, ENTIDADE_EXCEL))
    return escolhidos


def ideal(nome, entidade):
    """Leitura ideal: o mesmo percurso com respostas tiradas da leitura por regras."""
    with tempfile.TemporaryDirectory() as cache:
        antes = os.environ.get('CONTASCLARAS_CACHE_IA_LOCAL')
        os.environ['CONTASCLARAS_CACHE_IA_LOCAL'] = cache
        enviar = ia_local._enviar
        ia_local._enviar = ia_local_simulada.OllamaSimulado()
        try:
            a, _ = d.preparar((PASTA_TESTE / nome).read_bytes(), nome, entidade, date.today())
        finally:
            ia_local._enviar = enviar
            if antes is None:
                os.environ.pop('CONTASCLARAS_CACHE_IA_LOCAL', None)
            else:
                os.environ['CONTASCLARAS_CACHE_IA_LOCAL'] = antes
    return a


def comparar(a, ref):
    principais = {v['id']: v['valor'] for v in ref['valores'] if not v['grupo']}
    obtidos = {v['id']: v['valor'] for v in a['valores'] if not v['grupo'] and v['estado'] == 'conferido'}
    certos_p = sum(obtidos.get(k) == v for k, v in principais.items())
    lista_ref = Counter((v['grupo'], v['valor']) for v in ref['valores'] if v['grupo'])
    lista = Counter((v['grupo'], v['valor']) for v in a['valores'] if v['grupo'] and v['estado'] == 'conferido')
    certos_l = sum((lista & lista_ref).values())
    contas = [v for v in a['verificacoes'] if v['origem'] == 'regra']
    complementares = [v.id for v in regras_base.regra(a['identificacao']['regra_id']).valores if v.secao != 'principal']
    return {'tipo_certo': a['identificacao']['regra_id'] == ref['identificacao']['regra_id'],
            'principais': (certos_p, len(principais)), 'listas': (certos_l, sum(lista_ref.values())),
            'recusados': sum(v['estado'] != 'conferido' for v in a['valores']),
            'contas': (sum(v['estado'] == 'coincide' for v in contas), len(ref['verificacoes'])),
            'complementares': (sum(v['id'] in complementares and v['estado'] == 'conferido' for v in a['valores']), len(complementares))}


chamadas = []


def registar_chamadas():
    """Guarda cada pedido ao Ollama (operação, tokens, tempo e resposta) para o detalhe da avaliação."""
    original = ia_local.pedir_json

    def pedir_json(operacao, versao, pedido, modelo_saida, pensar=False, guardar_cortado=True):
        inicio = time.monotonic()
        try:
            objeto, uso = original(operacao, versao, pedido, modelo_saida, pensar, guardar_cortado)
        except HTTPException as e:
            chamadas.append({'operacao': operacao, 'erro': e.detail, 'segundos': round(time.monotonic() - inicio, 1),
                             'caracteres_pedido': sum(len(m['content']) for m in pedido['messages'])})
            raise
        chamadas.append({'operacao': operacao, 'uso': uso, 'caracteres_pedido': sum(len(m['content']) for m in pedido['messages']),
                         'resposta': objeto.model_dump()})
        return objeto, uso
    ia_local.pedir_json = pedir_json


def resumo_chamadas(lista):
    partes = []
    for c in lista:
        if 'erro' in c:
            partes.append(f'{c["operacao"]}: erro ao fim de {c["segundos"]:.0f} s ({c["caracteres_pedido"]} caracteres pedidos)')
        else:
            u = c['uso']
            partes.append(f'{c["operacao"]}: {u.get("tokens_entrada")} → {u.get("tokens_saida")} tokens, {u.get("segundos")} s')
    return 'pedidos: ' + ('; '.join(partes) or 'nenhum')


def guardar(pasta, nome, detalhe):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f'{Path(nome).stem}.json').write_text(json.dumps(detalhe, ensure_ascii=False, indent=1, default=str), encoding='utf-8')


def na_placa(modelo):
    try:
        for m in ollama('/api/ps')['models']:
            if m['name'] == modelo or m.get('model') == modelo:
                return round(100 * m.get('size_vram', 0) / m['size']) if m.get('size') else None
    except Exception:
        return None


def main():
    p = argparse.ArgumentParser(description='Compara modelos do Ollama no percurso único do ContasClaras.')
    p.add_argument('modelos', nargs='*', help='por exemplo: qwen3:14b qwen3.8:27b')
    p.add_argument('--todos', action='store_true', help='usar todos os documentos de teste')
    args = p.parse_args()
    modelos = args.modelos or [ia_local.modelo()]
    try:
        versao = ollama('/api/version')['version']
        instalados = {m['name'] for m in ollama('/api/tags')['models']}
    except Exception:
        sys.exit('Não foi possível ligar ao Ollama. Abra a aplicação Ollama e tente de novo.')
    registar_chamadas()
    escrever(f'Avaliação de modelos locais · {time.strftime("%Y-%m-%d %H:%M")} · Ollama {versao} · contexto {ia_local.contexto()} tokens')
    escrever('A preparar a leitura ideal dos documentos de teste (leitura por regras)...')
    docs = [(n, e, ideal(n, e)) for n, e in documentos(args.todos)]
    escrever(f'{len(docs)} documentos: ' + '; '.join(n + (f' ({e})' if e else '') for n, e, _ in docs))
    resumo = {}
    for modelo in modelos:
        escrever(); escrever(f'=== {modelo} ===')
        if modelo not in instalados and modelo + ':latest' not in instalados:
            escrever(f'Modelo não instalado. Corra: ollama pull {modelo}')
            continue
        os.environ['CONTASCLARAS_OLLAMA_MODELO'] = modelo
        pasta = DIAGNOSTICO / re.sub(r'[^A-Za-z0-9._-]+', '_', modelo)
        shutil.rmtree(pasta, ignore_errors=True)  # cache e detalhe novos: cada execução mede o tempo real
        os.environ['CONTASCLARAS_CACHE_IA_LOCAL'] = str(pasta / 'cache')
        t = {'tipos': 0, 'p': [0, 0], 'l': [0, 0], 'c': [0, 0], 'recusados': 0, 'falhas': 0, 'segundos': 0.0, 'placa': None}
        analisadas = set()
        for nome, entidade, ref in docs:
            chamadas.clear()
            inicio = time.monotonic()
            detalhe = {'modelo': modelo, 'documento': nome, 'entidade': entidade, 'contexto': ia_local.contexto(), 'chamadas': chamadas}
            try:
                a, _ = d.preparar((PASTA_TESTE / nome).read_bytes(), nome, entidade, date.today())
            except HTTPException as e:
                t['falhas'] += 1
                detalhe['erro'] = e.detail
                guardar(pasta, nome, detalhe)
                escrever(f'  {nome}: falhou · {e.detail} · {time.monotonic() - inicio:.0f} s')
                escrever('    ' + resumo_chamadas(chamadas))
                continue
            segundos = time.monotonic() - inicio
            if t['placa'] is None:
                t['placa'] = na_placa(modelo)
            r = comparar(a, ref)
            t['tipos'] += r['tipo_certo']; t['recusados'] += r['recusados']; t['segundos'] += segundos
            for k, chave in (('p', 'principais'), ('l', 'listas'), ('c', 'contas')):
                t[k][0] += r[chave][0]; t[k][1] += r[chave][1]
            detalhe.update(identificacao=a['identificacao'], paginas_lidas=a['paginas_lidas'], valores=a['valores'],
                           verificacoes=a['verificacoes'], alertas=a['alertas'],
                           ideal=[{k: v[k] for k in ('id', 'valor', 'grupo')} | {'pagina': v['fonte']['pagina']} for v in ref['valores']])
            escrever(f'  {nome}: tipo {"certo" if r["tipo_certo"] else "ERRADO (" + a["identificacao"]["regra_id"] + ")"} · '
                     f'principais {r["principais"][0]}/{r["principais"][1]} · listas {r["listas"][0]}/{r["listas"][1]} · '
                     f'contas {r["contas"][0]}/{r["contas"][1]} · complementares {r["complementares"][0]}/{r["complementares"][1]} · '
                     f'outros {sum(v["grupo"] == "outros_valores" for v in a["valores"])} · '
                     f'páginas lidas {len(a["paginas_lidas"])} · recusados {r["recusados"]} · {segundos:.0f} s')
            escrever('    ' + resumo_chamadas(chamadas))
            entidade_doc = a['identificacao']['entidade']
            if a['preparado'] and (entidade_doc, a['identificacao']['regra_id']) not in analisadas:  # uma análise por entidade e tipo (a parte mais lenta)
                analisadas.add((entidade_doc, a['identificacao']['regra_id']))
                inicio_analise = time.monotonic()
                try:
                    texto = d.escrever_analise(a, regras_base.regra(a['identificacao']['regra_id']))
                    detalhe['analise'] = texto
                    escrever(f'    análise: {len(texto["pontos"])} pontos, {time.monotonic() - inicio_analise:.0f} s'
                             f'{" (com raciocínio)" if texto["uso"].get("pensou") else ""}'
                             f'{" · números não conferidos: " + ", ".join(texto["numeros_nao_conferidos"]) if texto["numeros_nao_conferidos"] else ""}')
                except HTTPException as e:
                    detalhe['analise_erro'] = e.detail
                    escrever(f'    análise: falhou · {e.detail}')
            guardar(pasta, nome, detalhe)
            for v in [v for v in a['valores'] if v['estado'] != 'conferido'][:3]:
                escrever(f'    recusado: {v["rotulo"]} = {v["valor"]} (p. {v["fonte"]["pagina"]}) · {v["erro"]}')
            for x in a['alertas']:
                if x['codigo'] in ('contexto_cheio', 'paginas_omitidas'):
                    escrever(f'    aviso: {x["mensagem"]}')
        try:
            ollama('/api/generate', {'model': modelo, 'keep_alive': 0})
        except Exception:
            pass
        resumo[modelo] = t
    escrever(); escrever('=== Resumo ===')
    escrever(f'{"Modelo":<20}{"Tipo":>7}{"Principais":>13}{"Listas":>11}{"Contas":>9}{"Recus.":>8}{"Falhas":>8}{"Tempo/doc":>11}{"Placa":>7}')
    for modelo, t in resumo.items():
        n = len(docs) - t['falhas']
        escrever(f'{modelo:<20}{t["tipos"]:>4}/{len(docs):<2}{t["p"][0]:>8}/{t["p"][1]:<4}{t["l"][0]:>6}/{t["l"][1]:<4}{t["c"][0]:>5}/{t["c"][1]:<3}'
                 f'{t["recusados"]:>8}{t["falhas"]:>8}{(t["segundos"] / n if n else 0):>9.0f} s{(str(t["placa"]) + "%") if t["placa"] is not None else "?":>7}')
    escrever()
    escrever('Tipo: documentos identificados com o tipo certo. Principais e Listas: valores iguais aos da leitura ideal')
    escrever('(listas = capítulos). Contas: contas das regras que coincidem. Recus.: valores recusados pelas conferências')
    escrever('(o número não consta do documento). Placa: parte do modelo na memória da placa gráfica (abaixo de 100% fica mais lento).')
    escrever('O primeiro documento de cada modelo inclui o tempo de carregamento do modelo.')
    escrever(f'Detalhe de cada documento (pedidos, respostas do modelo, valores): {DIAGNOSTICO}')
    RELATORIO.write_text('\n'.join(linhas) + '\n', encoding='utf-8')
    print(f'\nRelatório guardado em {RELATORIO}')


if __name__ == '__main__':
    main()
