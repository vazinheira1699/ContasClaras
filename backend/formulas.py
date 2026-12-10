"""Contas das regras, calculadas pelo código (nunca pela IA).

Fórmulas com ids de valores, números, + - * / e parênteses, e soma(grupo) para
somar todos os valores de um grupo. Uma verificação tem um único sinal «=».
"""
import ast
import operator
import re
from decimal import Decimal, ROUND_HALF_UP

OPERACOES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
CENTIMO = Decimal('0.01')


class Falta(Exception):
    """Falta um valor (ou um grupo vazio) para calcular a fórmula."""


def ids_da_formula(formula):
    grupos = sorted(set(re.findall(r'soma\(\s*([a-z][a-z0-9_]*)\s*\)', formula)))
    texto = re.sub(r'soma\(\s*[a-z][a-z0-9_]*\s*\)', ' ', formula)
    return sorted(set(re.findall(r'\b([a-z][a-z0-9_]*)\b', texto))), grupos


def avaliar(expressao, valores, grupos):
    """Calcula a expressão com Decimal. valores: id → Decimal; grupos: id → lista de Decimal."""
    texto = re.sub(r'soma\(\s*([a-z][a-z0-9_]*)\s*\)', r'__soma__("\1")', expressao.strip())
    try:
        arvore = ast.parse(texto, mode='eval')
    except SyntaxError:
        raise ValueError(f'Fórmula inválida: {expressao}')

    def calcular(no):
        if isinstance(no, ast.Expression):
            return calcular(no.body)
        if isinstance(no, ast.BinOp) and type(no.op) in OPERACOES:
            esquerda, direita = calcular(no.left), calcular(no.right)
            if isinstance(no.op, ast.Div) and direita == 0:
                raise ZeroDivisionError
            return OPERACOES[type(no.op)](esquerda, direita)
        if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.USub, ast.UAdd)):
            v = calcular(no.operand)
            return -v if isinstance(no.op, ast.USub) else v
        if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
            return Decimal(str(no.value))
        if isinstance(no, ast.Name):
            if no.id not in valores:
                raise Falta(no.id)
            return valores[no.id]
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == '__soma__'
                and len(no.args) == 1 and isinstance(no.args[0], ast.Constant) and isinstance(no.args[0].value, str)):
            lista = grupos.get(no.args[0].value) or []
            if not lista:
                raise Falta('soma(' + no.args[0].value + ')')
            return sum(lista, Decimal(0))
        raise ValueError(f'Fórmula com elementos não suportados: {expressao}')

    return calcular(arvore)


def verificar(formula, valores, grupos):
    """Devolve {'estado': 'coincide'|'difere'|'nao_aplicavel'|'invalida', 'esquerda', 'direita', 'diferenca', 'faltam'}."""
    partes = formula.split('=')
    if len(partes) != 2:
        return {'estado': 'invalida', 'erro': 'A verificação tem de ter um único sinal «=».', 'faltam': []}
    try:
        esquerda, direita = (avaliar(p, valores, grupos) for p in partes)
    except Falta as f:
        faltam = []
        for p in partes:
            try:
                avaliar(p, valores, grupos)
            except Falta as g:
                faltam.append(str(g))
            except (ValueError, ZeroDivisionError):
                pass
        return {'estado': 'nao_aplicavel', 'faltam': list(dict.fromkeys(faltam or [str(f)]))}
    except ZeroDivisionError:
        return {'estado': 'nao_aplicavel', 'faltam': [], 'erro': 'Divisão por zero.'}
    except ValueError as e:
        return {'estado': 'invalida', 'erro': str(e), 'faltam': []}
    e, d = esquerda.quantize(CENTIMO, rounding=ROUND_HALF_UP), direita.quantize(CENTIMO, rounding=ROUND_HALF_UP)
    return {'estado': 'coincide' if e == d else 'difere', 'esquerda': e, 'direita': d, 'diferenca': e - d, 'faltam': []}


def calcular_indicador(formula, valores, grupos):
    """Valor do indicador, ou None quando faltam dados ou a base é zero."""
    try:
        return avaliar(formula, valores, grupos)
    except (Falta, ZeroDivisionError):
        return None
