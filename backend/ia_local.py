"""Configuração da IA local (Ollama): modelo e tempo limite.

Por omissão usa o qwen3:14b. Para experimentar outro modelo sem mexer no
código, acrescente a backend/.env (ou defina como variável de ambiente):

    CONTASCLARAS_OLLAMA_MODELO=qwen3.8:27b
    CONTASCLARAS_OLLAMA_TEMPO=900      (segundos; opcional, para modelos lentos)

Os valores são lidos em cada pedido: basta guardar o .env e repetir a extração.
"""
import os
from pathlib import Path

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


def erro_modelo():
    m = modelo()
    return f'O Ollama devolveu um erro. Confirme que o modelo {m} está instalado (ollama pull {m}).'
