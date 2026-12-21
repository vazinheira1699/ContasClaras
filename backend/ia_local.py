"""Configuração da IA local (Ollama): modelo e tempo limite.

Por omissão usa o qwen3:14b. Para experimentar outro modelo sem mexer no
código, acrescente a backend/.env (ou defina como variável de ambiente):

    CONTASCLARAS_OLLAMA_MODELO=qwen3.8:27b
    CONTASCLARAS_OLLAMA_TEMPO=900      (segundos; opcional, para modelos lentos)

Os valores são lidos em cada pedido: basta guardar o .env e repetir a extração.

Todos os documentos são identificados e lidos pela IA local (documento_ia.py).
As respostas ficam em cache (backend/.cache-ia-local): o mesmo documento não é
lido duas vezes e a exportação usa exatamente os valores revistos.
"""
import hashlib
import json
import os
import threading
from pathlib import Path

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

PASTA = Path(__file__).resolve().parent
MODELO_PREDEFINIDO = 'qwen3:14b'
URL_OLLAMA = 'http://127.0.0.1:11434'
URL_CHAT = URL_OLLAMA + '/api/chat'


def _ler_env():
    valores = {}
    ficheiro = PASTA / '.env'
    if ficheiro.exists():
        for linha in ficheiro.read_text(encoding='utf-8-sig').splitlines():
            linha = linha.strip()
            if not linha or linha.startswith('#') or '=' not in linha:
                continue
            chave, valor = linha.split('=', 1)
            valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def _obter(nome):
    return os.environ.get(nome) or _ler_env().get(nome) or ''


def modelo():
    """Nome do modelo do Ollama usado em todas as extrações locais."""
    return _obter('CONTASCLARAS_OLLAMA_MODELO') or MODELO_PREDEFINIDO


def tempo_limite(predefinido):
    """Segundos de espera pela resposta do Ollama (o predefinido de cada rota, salvo configuração)."""
    try:
        valor = float(_obter('CONTASCLARAS_OLLAMA_TEMPO') or predefinido)
    except ValueError:
        return predefinido
    return valor if valor > 0 else predefinido


def erro_modelo(detalhe=''):
    m = modelo()
    texto = f'O Ollama devolveu um erro com o modelo {m}'
    texto += f': «{detalhe}».' if detalhe else '.'
    return texto + f' Confirme que o modelo está instalado (ollama pull {m}) e que o computador tem memória livre para ele.'


def _detalhe_ollama(resposta):
    try:
        return str(resposta.json().get('error') or '')[:300]
    except Exception:
        return resposta.text[:300] if resposta is not None else ''


def contexto():
    """Tamanho do contexto pedido ao Ollama (tokens). Modelos e placas maiores aguentam mais."""
    try:
        return max(12288, int(_obter('CONTASCLARAS_OLLAMA_CONTEXTO') or 16384))  # abaixo disto a extração não cabe
    except ValueError:
        return 16384


def pensar():
    """Modo de raciocínio do modelo na análise escrita (CONTASCLARAS_OLLAMA_PENSAR=0 desliga)."""
    return (_obter('CONTASCLARAS_OLLAMA_PENSAR') or '1').strip().lower() not in ('0', 'nao', 'não', 'false', 'off')


def leitura_completa():
    """Ler também as restantes páginas do documento (CONTASCLARAS_LEITURA_COMPLETA=0 desliga; fica mais rápido)."""
    return (_obter('CONTASCLARAS_LEITURA_COMPLETA') or '1').strip().lower() not in ('0', 'nao', 'não', 'false', 'off')


def pasta_cache():
    return Path(_obter('CONTASCLARAS_CACHE_IA_LOCAL') or PASTA / '.cache-ia-local')


_travas = {}
_trava = threading.Lock()


def _trava_de(chave):
    with _trava:
        return _travas.setdefault(chave, threading.Lock())


def _enviar(pedido):
    """Pedido HTTP ao Ollama (substituído nos testes por um Ollama simulado)."""
    with httpx.Client(timeout=tempo_limite(600)) as cliente:
        r = cliente.post(URL_CHAT, json=pedido)
        r.raise_for_status()
        return r.json()


def pedir_json(operacao, versao, pedido, modelo_saida, pensar=False, guardar_cortado=True):
    """Envia um pedido ao Ollama e devolve (objeto validado, uso).

    O modelo e o esquema de resposta são sempre os configurados; a resposta fica
    em cache pela combinação de operação, versão, modelo, mensagens e esquema.
    guardar_cortado=False: uma resposta cortada não fica em cache nem é lida dela (para quem a usa mesmo assim).
    Falhas de ligação, tempo ou formato dão HTTPException com texto para a pessoa.
    """
    m = modelo()
    pedido = {**pedido, 'model': m, 'stream': False, 'think': bool(pensar), 'format': modelo_saida.model_json_schema()}
    chave = hashlib.sha256(json.dumps([operacao, versao, pedido], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    ficheiro = pasta_cache() / f'{chave}.json'
    with _trava_de(chave):
        if ficheiro.exists():
            try:
                guardado = json.loads(ficheiro.read_text(encoding='utf-8'))
                if guardar_cortado or not guardado['uso'].get('cortado'):
                    return modelo_saida.model_validate_json(guardado['conteudo']), {**guardado['uso'], 'nova': False}
            except (ValueError, KeyError, ValidationError):
                pass  # cache antiga ou corrompida: pedir de novo
        try:
            corpo = _enviar(pedido)
        except httpx.ConnectError:
            raise HTTPException(503, 'Não foi possível ligar ao Ollama. Abra a aplicação Ollama e carregue o documento de novo.')
        except httpx.TimeoutException:
            raise HTTPException(504, f'O modelo {m} demorou demasiado tempo a responder. Aumente CONTASCLARAS_OLLAMA_TEMPO em backend/.env ou use um modelo mais pequeno.')
        except httpx.HTTPStatusError as e:
            raise HTTPException(502, erro_modelo(_detalhe_ollama(e.response)))
        except (httpx.RequestError, ValueError):
            raise HTTPException(503, 'Não foi possível comunicar com o Ollama.')
        if corpo.get('done_reason') == 'length':
            raise HTTPException(502, f'A resposta do modelo {m} ficou incompleta ({operacao}): atingiu o limite de tamanho. '
                                     'O documento pode ter valores a mais para este modelo; tente de novo ou use as páginas relevantes.')
        try:
            conteudo = corpo['message']['content']
            objeto = modelo_saida.model_validate_json(conteudo)
        except (KeyError, TypeError, ValueError, ValidationError):
            raise HTTPException(502, f'O modelo {m} não devolveu a resposta no formato esperado ({operacao}). Tente de novo.')
        opcoes = pedido.get('options', {})
        uso = {'modelo': m, 'tokens_entrada': corpo.get('prompt_eval_count'), 'tokens_saida': corpo.get('eval_count'),
               'segundos': round((corpo.get('total_duration') or 0) / 1e9, 1),
               'contexto': opcoes.get('num_ctx'), 'limite_saida': opcoes.get('num_predict'), 'pensou': bool(pensar)}
        # Sem avisar, o Ollama (medido no 0.40.21) guarda só cerca de metade do contexto quando o pedido não
        # cabe (8194 tokens com num_ctx 16384: perde-se o início, onde estão as instruções), e descarta parte
        # do pedido durante a resposta quando pedido + resposta excedem o contexto. Em ambos os casos a
        # resposta não é de confiança: fica marcada como cortada e quem pede repete com menos texto.
        # Fica também em cache, com essa marca: a revisão, a análise e a apresentação voltam a preparar o
        # documento e, sem cache, repetiriam a cada passo este pedido (o mais demorado) só para o descartar.
        e, c, s = uso['tokens_entrada'], uso['contexto'], uso['limite_saida']
        uso['cortado'] = bool(e and c and s) and (e + s > c or abs(e - (c // 2 + 2)) <= 2)
        if uso['cortado'] and not guardar_cortado:
            return objeto, {**uso, 'nova': True}
        try:
            ficheiro.parent.mkdir(parents=True, exist_ok=True)
            temporario = ficheiro.with_suffix('.tmp')
            temporario.write_text(json.dumps({'operacao': operacao, 'conteudo': conteudo, 'uso': uso}, ensure_ascii=False), encoding='utf-8')
            temporario.replace(ficheiro)
        except OSError:
            pass  # sem cache, a leitura continua; só não fica guardada
        return objeto, {**uso, 'nova': True}
