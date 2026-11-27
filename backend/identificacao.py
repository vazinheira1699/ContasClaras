"""Sugestões locais de páginas por títulos/cabeçalhos; não extrai montantes.

A ausência de uma sugestão nunca é preenchida com números de página fixos.
A decisão sobre o tipo e a revisão financeira continuam a cargo do utilizador.
"""
import re
import unicodedata
from datetime import date

SECOES = ('orcamento_totais', 'orcamento_receitas', 'orcamento_despesas',
          'execucao_resumo', 'execucao_receitas', 'execucao_despesas',
          'execucao_mapa_receitas', 'execucao_mapa_despesas')
MESES = 'janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro'.split()
NUMERO = re.compile(r'-?(?:\d+|\d{1,3}(?:[ .]\d{3})+),\d{2}')
ANO = re.compile(r'orcamento inicial(?: de (?:receita|despesa))?\s+(19\d{2}|20\d{2}|21\d{2}|2200)\b')
ANO_MUNICIPAL = re.compile(r'orcamento municipal\s*-\s*relatorio\s*\|\s*(19\d{2}|20\d{2}|21\d{2}|2200)\b')


def normalizar(texto):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', texto) if not unicodedata.combining(c)).lower().split())


def fonte(pagina, excerto):
    return {'pagina': pagina, 'excerto': excerto}


def avisos_nome_documento(nome, identificacao):
    """O nome só produz avisos; nunca fornece o período financeiro."""
    datas = [r['valor'] for r in identificacao['referencias'] if r['tipo'] == 'data_execucao']
    if not nome or len(datas) != 1: return []
    texto = normalizar(nome)
    m = re.fullmatch(r'rf\s+(\d{4})\s+(\d{2})(\d{2})(\d{4})(?:\s*\(\d+\))?\.pdf', texto)
    if not m: return []
    try: data_nome = date(int(m[4]), int(m[3]), int(m[2])).isoformat()
    except ValueError: data_nome = None
    if data_nome != datas[0] or int(m[1]) != int(datas[0][:4]):
        return [{'codigo': 'nome_periodo_divergente', 'mensagem': 'O nome do ficheiro contém uma referência temporal diferente ou inválida. Foi utilizado o período identificado no conteúdo: '+datas[0]+'. Confirme a data na fonte.'}]
    return []


def referencia_data(linhas):
    """Só cabeçalho de situação financeira, capa ou Data inicial/Final NCP26.

    Datas de impressão, citações legais e datas de projetos não são referências.
    """
    capa = any(normalizar(l) == 'informacao da situacao financeira' for l in linhas[:5])
    ncp26 = any('demonstracao de execucao orcamental' in normalizar(l) and 'ncp26' in normalizar(l) for l in linhas[:5])
    data_extenso = r'\b(\d{1,2}) de ('+'|'.join(MESES)+r') de (\d{4})\b'
    for linha in linhas[:8]:
        t = normalizar(linha)
        if ncp26 and t.startswith('data inicial:'):
            # Alguns programas escrevem 31/10/2025, outros 31-10-2025.
            m = re.search(r'final:\s*(\d{2})([/-])(\d{2})\2(\d{4})\b', t)
            partes = (int(m[4]), int(m[3]), int(m[1])) if m else None
        elif t.startswith('situacao financeira') or (capa and re.fullmatch(data_extenso, t)):
            m = re.search(data_extenso, t)
            partes = (int(m[3]), MESES.index(m[2])+1, int(m[1])) if m else None
        else:
            continue
        if partes:
            try: return date(*partes).isoformat(), linha
            except ValueError: continue
    return None, None


def total_publicado(linhas):
    # Marcador de fim de mapa; não interpretar nem somar os valores.
    return any(l == 'Total' and len(linhas[i+1:i+14]) == 13 and
               all(NUMERO.fullmatch(v) for v in linhas[i+1:i+14])
               for i, l in enumerate(linhas))


def agrupar(registos):
    grupos = []
    for r in registos:
        if (not grupos or r['pagina'] != grupos[-1][-1]['pagina']+1 or
                r['ambito'] != grupos[-1][-1]['ambito'] or grupos[-1][-1]['fim']):
            grupos.append([])
        grupos[-1].append(r)
    return grupos


PONTES = {('receitas', 'despesas'): 'prosa_receita', ('despesas', 'saldo'): 'classificacao_funcional'}


def agrupar_resumos(registos, pontes):
    """Admite só dois tipos de páginas intermédias reconhecidas:

    - continuação narrativa da receita entre as tabelas de receitas e despesas;
    - a página «Execução da Despesa segundo a Classificação Funcional» entre a
      tabela de despesas e o resultado da execução.
    As páginas intermédias comprovadas não entram na seleção financeira. Páginas
    desconhecidas, outra tabela ou mudança de entidade/período cortam o grupo.
    """
    grupos = []
    for r in registos:
        anterior = grupos[-1][-1] if grupos else None
        intervalo = list(range(anterior['pagina']+1, r['pagina'])) if anterior else []
        tipo_ponte = PONTES.get((anterior['papel'], r['papel'])) if anterior else None
        ponte = (tipo_ponte is not None and 1 <= len(intervalo) <= 2
                 and all(pontes.get(n) == (tipo_ponte, r['ambito']) for n in intervalo))
        if (not anterior or anterior['fim'] or anterior['ambito'] != r['ambito'] or
                (r['pagina'] != anterior['pagina']+1 and not ponte)):
            grupos.append([])
        grupos[-1].append(r)
    return grupos


def candidato(registos, ano=None):
    return {'paginas': [r['pagina'] for r in registos], 'ano': ano,
            'data_referencia': registos[0].get('data'),
            'evidencias': [r['fonte'] for r in registos]}


def identificar_documento(paginas):
    secoes = {s: [] for s in SECOES}
    entidades, referencias, sem_texto = [], [], []
    resumos, mapas = [], {'receitas': [], 'despesas': []}
    tabelas = {'receitas': [], 'despesas': []}
    pontes = {}
    anteriores = []
    pagina_anterior = None
    proposta_orcamental = False
    def referencia(tipo, valor, origem):
        if not any(r['tipo'] == tipo and r['valor'] == valor for r in referencias):
            referencias.append({'tipo': tipo, 'valor': valor, 'fonte': origem})
    for p in paginas:
        n, texto = p['pagina'], p['texto']
        linhas = [l.strip() for l in texto.splitlines() if l.strip()]
        if not linhas:
            sem_texto.append(n); anteriores = []; continue
        normalizadas = [normalizar(l) for l in linhas]
        t, titulo = normalizar(texto), normalizadas[0]
        entidade = None
        for l in linhas[:5]:
            if re.fullmatch(r'(?:freguesia (?:de|da|do|das|dos)|uniao (?:de |das )?freguesias de|municipio de|camara municipal de) .{2,130}', normalizar(l)):
                entidade = l
                if not any(normalizar(e['valor']) == normalizar(l) for e in entidades):
                    entidades.append({'valor': l, 'fonte': fonte(n, l)})
                break
        data, excerto_data = referencia_data(linhas)
        if data: referencia('data_execucao', data, fonte(n, excerto_data))
        ano = None
        # Capa explícita de proposta: datas de assinatura não são anos financeiros.
        capa_proposta = re.search(r'proposta orcamental para o ano (19\d{2}|20\d{2}|21\d{2}|2200)\b', t)
        if capa_proposta:
            proposta_orcamental = True
            for l in linhas[:20]:
                if re.fullmatch(r'ano financeiro\s+(19\d{2}|20\d{2}|21\d{2}|2200)', normalizar(l)):
                    a = int(re.search(r'\d{4}', l)[0])
                    if a == int(capa_proposta[1]):
                        referencia('ano_orcamento', a, fonte(n, l))
                    break
        for l in linhas[:5]:
            m = ANO.search(normalizar(l)) or ANO_MUNICIPAL.fullmatch(normalizar(l))
            if m:
                ano = int(m[1]); referencia('ano_orcamento', ano, fonte(n, l)); break
        origem = fonte(n, '\n'.join(linhas[:min(3, len(linhas))]))
        registo = {'pagina': n, 'fonte': origem, 'data': data, 'fim': False,
                   'ambito': (normalizar(entidade or ''), data)}
        codigos = bool(re.search(r'(?m)^\d{2}0{8}(?:\s|$)', texto))
        tabela = 'codigo descricao previsto' in t
        # Totais dos orçamentos: título próprio e tabela com ambas as naturezas.
        if (re.fullmatch(r'analise orcamento inicial(?: \d{4})?', titulo) and
                all(palavra in t for palavra in ('receitas montante despesas montante', 'total')) and
                sum(bool(NUMERO.fullmatch(l)) for l in linhas) >= 2):
            secoes['orcamento_totais'].append(candidato([registo], ano))
        for tipo, singular in [('receitas', 'receita'), ('despesas', 'despesa')]:
            # Quadros municipais: capítulos de dois dígitos e total explícito.
            # Só sugerir com ano no cabeçalho da própria página, sem o herdar
            # de uma capa distante nem confundir a classificação orgânica.
            quadro = re.search(rf'\bquadro \d+\s*[-–—]?\s*orcamento {singular}\b', t)
            cab_municipal = any(ANO_MUNICIPAL.fullmatch(l) for l in normalizadas[:5])
            if (quadro and cab_municipal and ano is not None and 'total geral' in t and
                    sum(bool(re.match(r'^\d{2}(?:\s|$)', l)) for l in linhas) >= 2):
                secoes['orcamento_'+tipo].append(candidato([registo], ano))
            if re.fullmatch(rf'analise orcamento inicial de {singular}(?: \d{{4}})?', titulo) and tabela and codigos:
                c = candidato([registo], ano)
                # Ano só emprestado de um separador imediatamente anterior do mesmo tipo.
                for l in (anteriores if pagina_anterior == n-1 else []):
                    if re.fullmatch(rf'orcamento inicial de {singular} \d{{4}}', normalizar(l)):
                        c['ano'] = int(ANO.search(normalizar(l))[1]); c['evidencias'].append(fonte(n-1, l)); break
                secoes['orcamento_'+tipo].append(c)
            titulo_mapa = rf'demonstracao de execucao orcamental da {singular} - ncp26'
            if any(re.fullmatch(titulo_mapa, l) for l in normalizadas[:5]):
                # Preservar separação por entidade, datas, âmbito e sequências de páginas.
                periodo = next((l for l in normalizadas[:8] if l.startswith('data inicial:')), '')
                classificacao = next((l for l in normalizadas[:8] if l.startswith('classificacao inicial:')), '')
                mapas[tipo].append({**registo, 'fonte': fonte(n, '\n'.join(linhas[:5])),
                                    'ambito': (*registo['ambito'], periodo, classificacao), 'fim': total_publicado(linhas)})
        papel = None
        # Uma tabela do resumo pode continuar na página seguinte: a primeira
        # parte tem o cabeçalho e capítulos com código, mas ainda não o total.
        if tabela and 'previsto receita cobrada saldo' in t and ('total das receitas' in t or codigos):
            papel = 'receitas'
        elif 'codigo descricao dotacoes despesa paga saldo' in t and ('total das despesas' in t or codigos):
            papel = 'despesas'
        elif ('resultado da execucao orcamental' in t and 'saldo de execucao orcamental' in t and
              all(x in t for x in ('saldo ano anterior', 'receitas', 'despesas'))):
            papel = 'saldo'
        if papel:
            resumos.append({**registo, 'papel': papel, 'fim': papel == 'saldo'})
            if papel in ('receitas', 'despesas') and codigos:
                tabelas[papel].append({**registo, 'fim': ('total das '+papel) in t})
        elif (entidade and data and len(normalizadas) > 2 and normalizadas[1].startswith('situacao financeira')
              and normalizadas[2].startswith('no periodo em referencia, a execucao da receita')
              and not any(x in t for x in ('codigo', 'rubrica', 'descricao montante', 'total das receitas', 'total das despesas', 'resultado da execucao', 'demonstracao de execucao'))
              and not any(re.match(r'^\d{2,10}(?:\s|$)', l) and re.search(NUMERO, l) for l in linhas[2:])
              and not codigos):
            pontes[n] = ('prosa_receita', registo['ambito'])
        elif (entidade and data and len(normalizadas) > 2 and normalizadas[1].startswith('situacao financeira')
              and normalizadas[2] == 'execucao da despesa segundo a classificacao funcional'
              # A prosa desta página fala da «execução total das despesas»: só
              # recusar linhas de total de um quadro, não a expressão no texto.
              and not any(x in t for x in ('codigo', 'rubrica', 'descricao montante', 'resultado da execucao', 'demonstracao de execucao'))
              and not any(l.startswith(('total das receitas', 'total das despesas')) for l in normalizadas)
              and not any(re.match(r'^\d{2,10}(?:\s|$)', l) and re.search(NUMERO, l) for l in linhas[2:])
              and not codigos):
            pontes[n] = ('classificacao_funcional', registo['ambito'])
        anteriores = linhas
        pagina_anterior = n
    for g in agrupar_resumos(resumos, pontes):
        if {r['papel'] for r in g} == {'receitas', 'despesas', 'saldo'}:
            secoes['execucao_resumo'].append(candidato(g))
    for tipo, registos in tabelas.items():
        for g in agrupar(registos):
            secoes['execucao_'+tipo].append(candidato(g))
    for tipo, registos in mapas.items():
        for g in agrupar(registos):
            secoes['execucao_mapa_'+tipo].append(candidato(g))
    tipos = [tipo for tipo in ('orcamento', 'execucao') if any(secoes[k] for k in secoes if k.startswith(tipo+'_'))]
    if proposta_orcamental and 'orcamento' not in tipos:
        tipos.insert(0, 'orcamento')
    return {'tipos': tipos, 'entidades': entidades, 'referencias': referencias, 'secoes': secoes,
            'paginas_sem_texto': sem_texto,
            'nota': 'Sugestões baseadas em títulos e cabeçalhos do texto extraído. Confirme as páginas físicas e o período no PDF antes de extrair. Não constituem validação dos valores nem garantem a completude das tabelas.'}
