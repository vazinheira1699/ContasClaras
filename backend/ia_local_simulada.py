"""Ollama simulado para os testes do percurso único (não é usado pela aplicação).

Responde como uma IA ideal a partir da leitura por regras, que já reconhece os
documentos de teste. Com erro=True troca um valor, para testar as conferências;
com imperfeito=True responde como um modelo pequeno descuidado (ponto decimal,
excerto escrito por ele e, num valor em cada três, a página seguinte).
"""
import json
import re
from decimal import Decimal
from pathlib import Path

from execucao_automatica import analisar_execucao
from identificacao import normalizar
from leitura_pdf import ler_documento
from orcamento_automatico import analisar_orcamento

PASTA = Path(__file__).resolve().parents[1] / 'documentos-teste'


def _cap(codigo):
    return codigo[:2]


def _definicao(esquema, no):
    return esquema['$defs'][no['$ref'].split('/')[-1]] if '$ref' in no else no


def adaptar(conteudo, esquema):
    """Converte a lista de valores para o esquema pedido (campos fixos por tipo de documento)."""
    propriedades = esquema.get('properties', {})
    if propriedades.get('valores', {}).get('type') == 'array':
        return conteudo
    resposta = {}
    if 'valores' in propriedades:
        por_id = {v['id']: v for v in conteudo['valores'] if not v['grupo']}
        resposta['valores'] = {k: ({'valor': por_id[k]['valor'], 'pagina': por_id[k]['pagina'], 'excerto': por_id[k]['excerto'][:200]}
                                   if k in por_id else {'valor': '', 'pagina': 0, 'excerto': ''})
                               for k in _definicao(esquema, propriedades['valores'])['properties']}
    if 'listas' in propriedades:
        resposta['listas'] = {}
        for k, no in _definicao(esquema, propriedades['listas'])['properties'].items():
            campos = [c for c in _definicao(esquema, no['items'])['properties'] if c not in ('rotulo', 'pagina', 'excerto')]
            if campos == ['valor']:
                resposta['listas'][k] = [{'rotulo': v['rotulo'][:120], 'valor': v['valor'], 'pagina': v['pagina'], 'excerto': v['excerto'][:120]}
                                         for v in conteudo['valores'] if v['grupo'] == k][:17]
                continue
            linhas = {}  # uma linha por sufixo do id (por exemplo _01), com um valor por coluna
            for v in conteudo['valores']:
                if v['grupo'] in campos:
                    linha = linhas.setdefault(v['id'][len(v['grupo']) + 1:], {'rotulo': v['rotulo'][:120], 'pagina': v['pagina'],
                                                                              'excerto': v['excerto'][:120], **{c: '' for c in campos}})
                    linha[v['grupo']] = v['valor']
            resposta['listas'][k] = list(linhas.values())[:17]
    if 'verificacoes' in propriedades:
        resposta['verificacoes'] = conteudo['verificacoes'][:3]
    resposta['observacoes'] = conteudo['observacoes'][:3]
    return resposta


class OllamaSimulado:
    def __init__(self, erro=False, generico=None, imperfeito=False):
        self.erro, self.pedidos, self.generico, self.imperfeito = erro, [], generico or {}, imperfeito
        self._analises = {}

    def _analise(self, nome):
        if nome not in self._analises:
            f = PASTA / nome
            if nome.lower().endswith('.xlsx'):
                self._analises[nome] = ('xlsx', f.read_bytes())
            else:
                from main import app, converter_montante, formatar_decimal
                d = ler_documento(f.read_bytes(), nome)
                v = next(r.endpoint for r in app.routes if r.path == '/validar-execucao')
                tipos = d['identificacao']['tipos']
                a = analisar_execucao(d, converter_montante, formatar_decimal, v) if tipos == ['execucao'] else analisar_orcamento(d) if tipos == ['orcamento'] else None
                self._analises[nome] = (tipos, d, a)
        return self._analises[nome]

    def __call__(self, pedido):
        self.pedidos.append(pedido)
        sistema, utilizador = pedido['messages'][0]['content'], pedido['messages'][-1]['content']
        if sistema.startswith('Identifique'):
            nome = re.match(r'Ficheiro: (.+)', utilizador)[1].strip()
            conteudo = self.identificacao(nome)
        elif sistema.startswith('Estas páginas'):
            conteudo = {'valores': list(getattr(self, 'outros', [])), 'observacoes': []}  # restantes páginas: nos testes, o que se definir
        elif sistema.startswith('Extraia'):
            conteudo = self.descuidar(self.extracao(utilizador, sistema))
            if getattr(self, 'ajuste', None):
                conteudo = self.ajuste(conteudo)  # nos testes: trocar um valor como faria o modelo real
            conteudo = adaptar(conteudo, pedido['format'])
        else:
            f = json.loads(utilizador.split('\n', 1)[1])
            numeros = [v['montante'] for v in f['valores']][:2]
            conteudo = {'titulo': 'Síntese dos valores', 'pontos': [f'Os valores referem-se a {f["periodo"]}.'] + [f'Valor confirmado: {n}.' for n in numeros],
                        'secoes': {'receita': f'A receita cobrada foi de {numeros[0]}.' if numeros else '', 'despesa': 'A despesa assegura os serviços à população.',
                                   'execucao': 'A execução acompanha o ano.', 'saldo': '', 'investimento': '', 'comparacao': '',
                                   'conclusao': 'As contas mostram uma situação equilibrada.'}}
        return {'message': {'content': json.dumps(conteudo, ensure_ascii=False)}, 'done_reason': 'stop',
                'prompt_eval_count': 1000, 'eval_count': 200, 'total_duration': 2_000_000_000}

    def descuidar(self, conteudo):
        if not self.imperfeito:
            return conteudo
        for i, v in enumerate(conteudo['valores']):
            v['valor'] = v['valor'].replace(' ', '').replace('.', '').replace(',', '.')
            v['excerto'] = f"{v['rotulo']}: {v['valor']}"
            if i % 3 == 2:
                v['pagina'] += 1
        return conteudo

    # ------------------------------------------------------------ identificação
    def identificacao(self, nome):
        vazio = {'pagina': 0, 'excerto': ''}
        self.ultimo = nome  # a extração que se segue é deste documento
        if nome in self.generico:
            return self.generico[nome]['identificacao']
        if nome.lower().endswith('.xlsx'):
            return {'regra_id': 'balanco', 'tipo_documento': 'Balanço', 'entidade': '', 'fonte_entidade': vazio,
                    'periodo': 'Período Mensal Após Apuramento de Resultados / 2025', 'data_referencia': '',
                    'fonte_periodo': {'pagina': 1, 'excerto': 'C5 = Período Mensal Após Apuramento de Resultados / 2025'},
                    'paginas_relevantes': [1, 2], 'varias_entidades': True, 'coluna_entidades': 'C', 'linha_cabecalho': 9, 'observacoes': []}
        tipos, d, a = self._analise(nome)
        secoes = d['identificacao']['secoes']
        if tipos == ['execucao']:
            dados = a['resumo']['dados']
            paginas = sorted(set(a['resumo']['paginas']) | {p for t in ('receitas', 'despesas') for p in a['categorias'][t]['paginas']})
            return {'regra_id': 'execucao_orcamental', 'tipo_documento': 'Informação da situação financeira',
                    'entidade': dados['entidade'], 'fonte_entidade': dados['fonte_entidade'],
                    'periodo': 'até ' + '/'.join(reversed(dados['data_referencia'].split('-'))), 'data_referencia': dados['data_referencia'],
                    'fonte_periodo': dados['fonte_data'], 'paginas_relevantes': paginas, 'varias_entidades': False,
                    'coluna_entidades': '', 'linha_cabecalho': 0, 'observacoes': []}
        g = a['grupos']
        paginas = sorted({p for t in g.values() for p in t['paginas']} | ({a['comparacao']['fonte']['pagina']} if a['comparacao'] else set()))
        return {'regra_id': 'orcamento_inicial', 'tipo_documento': 'Orçamento inicial', 'entidade': a['entidade']['valor'],
                'fonte_entidade': a['entidade']['fonte'], 'periodo': str(a['ano']), 'data_referencia': f'{a["ano"]}-12-31',
                'fonte_periodo': a['fontes_ano'][0], 'paginas_relevantes': paginas, 'varias_entidades': False,
                'coluna_entidades': '', 'linha_cabecalho': 0, 'observacoes': []}

    # ------------------------------------------------------------ extração
    def extracao(self, utilizador, sistema):
        for nome, g in self.generico.items():
            if g['marca'] in utilizador:
                return g['extracao']
        if '=== FOLHA' in utilizador:
            return self.extracao_excel(utilizador)
        nome = getattr(self, 'ultimo', None)
        if nome not in self._analises or self._analises[nome][0] == 'xlsx' or not self._analises[nome][2]:
            nome = next(n for n, v in self._analises.items() if v[0] != 'xlsx' and v[2] and self._e_deste(v, utilizador))
        tipos, d, a = self._analises[nome]
        valores = []
        if tipos == ['execucao']:
            dados = a['resumo']['dados']
            mapa = {'receita_prevista': 'receita_prevista', 'receita_cobrada': 'receita_cobrada', 'saldo_anterior': 'saldo_anterior',
                    'despesa_dotacoes': 'dotacoes_despesa', 'despesa_paga': 'despesa_paga', 'saldo_execucao': 'saldo_execucao'}
            for novo, antigo in mapa.items():
                c = dados['campos'][antigo]
                valores.append({'id': novo, 'rotulo': novo.replace('_', ' '), 'valor': c['valor'], 'unidade': 'EUR', 'grupo': '',
                                'pagina': c['fonte']['pagina'], 'excerto': c['fonte']['excerto']})
            for tipo, prevista, grupo in (('receitas', 'receita_prevista_capitulo', 'receita_cobrada_capitulo'),
                                          ('despesas', 'despesa_dotacoes_capitulo', 'despesa_paga_capitulo')):
                for r in a['categorias'][tipo]['rubricas']:
                    for g, valor in ((prevista, r['previsto']), (grupo, r['executado'])):
                        valores.append({'id': f'{g}_{_cap(r["codigo"])}', 'rotulo': f'{_cap(r["codigo"])} {r["designacao"]}', 'valor': valor,
                                        'unidade': 'EUR', 'grupo': g, 'pagina': r['fonte']['pagina'], 'excerto': r['fonte']['excerto']})
        else:
            g = a['grupos']
            for novo, tipo in (('receita_total_prevista', 'receitas'), ('despesa_total_prevista', 'despesas')):
                t = g[tipo]['total']
                valores.append({'id': novo, 'rotulo': novo.replace('_', ' '), 'valor': t['valor'], 'unidade': 'EUR', 'grupo': '',
                                'pagina': t['fonte']['pagina'], 'excerto': t['fonte']['excerto']})
            for tipo, grupo in (('receitas', 'receita_prevista_capitulo'), ('despesas', 'despesa_prevista_capitulo')):
                for r in g[tipo]['rubricas']:
                    valores.append({'id': f'{grupo}_{r["codigo"]}', 'rotulo': f'{r["codigo"]} {r["designacao"]}', 'valor': r['valor'],
                                    'unidade': 'EUR', 'grupo': grupo, 'pagina': r['fonte']['pagina'], 'excerto': r['fonte']['excerto']})
            if a['comparacao']:
                c = a['comparacao']
                valores.append({'id': 'orcamento_anterior_total', 'rotulo': f'Orçamento inicial de {c["ano_anterior"]}', 'valor': c['anterior'],
                                'unidade': 'EUR', 'grupo': '', 'pagina': c['fonte']['pagina'], 'excerto': c['fonte']['excerto']})
        if self.erro:
            valores[1]['valor'] = '1 111,11'
        return {'valores': valores, 'verificacoes': [], 'observacoes': []}

    def _e_deste(self, analise, utilizador):
        tipos, d, a = analise
        if tipos == ['execucao']:
            p = a['resumo']['paginas'][0]
        else:
            p = a['grupos']['receitas']['paginas'][0]
        trecho = d['paginas'][p - 1]['texto'][:300]
        return trecho in utilizador

    def extracao_excel(self, utilizador):
        import balanco_excel as b
        conteudo = (PASTA / 'BLC_2025_19.10.2026.xlsx').read_bytes()
        nome_entidade = re.search(r'C\d+ = ([^|\n]+?) \| D\d+ = \d{9}', utilizador.split('=== FOLHA 2')[0])[1].strip()
        catalogo = b.analisar_balanco_excel(conteudo, 'BLC.xlsx')['entidades']
        nif = next(e['nif'] for e in catalogo if normalizar(e['designacao']) == normalizar(nome_entidade))
        a = b.analisar_balanco_excel(conteudo, 'BLC.xlsx', nif)
        folhas = {'Sheet1': 1, 'Sheet2': 2}
        valores = []
        for chave, c in a['balanco']['campos'].items():
            secao = utilizador.split(f'=== FOLHA {folhas[c["fonte"]["folha"]]} ')[1].split('=== FOLHA ')[0]
            linha = next(l for l in secao.splitlines() if c['fonte']['celula'] + ' = ' in l)
            excerto = next(p for p in linha.split(' | ') if p.startswith(c['fonte']['celula'] + ' = '))
            valores.append({'id': chave, 'rotulo': c['designacao'], 'valor': c['valor'], 'unidade': 'EUR', 'grupo': '',
                            'pagina': folhas[c['fonte']['folha']], 'excerto': excerto})
        return {'valores': valores, 'verificacoes': [], 'observacoes': []}
