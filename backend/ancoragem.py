"""Conferência dos valores indicados pela IA local, ancorada no documento.

A IA diz o valor e a página; é o código que procura esse número no documento e
retira o excerto que se mostra à pessoa. Assim o excerto é sempre texto do
documento, nunca texto escrito pelo modelo, e um modelo pequeno que não copie o
trecho à letra, escreva o número noutro formato ou erre a página por uma não
perde o valor. Um número que não está no documento é recusado.

Encontrar o número prova apenas que ele consta do documento, não que é o valor
pedido. Por isso o resultado traz «confirmar» quando a linha encontrada não tem
nenhuma palavra da designação (por exemplo, o valor da receita indicado como
despesa paga) ou quando o número é só parte de outro maior (por exemplo,
345 678,90 dentro de 12 345 678,90). A pessoa tem de o confirmar na revisão.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

LINHA_DE_DADOS = 3  # no Excel, uma linha com pelo menos 3 números é uma linha de dados; as outras são cabeçalhos
EXCERTO_MAX = 300
# Palavras que aparecem em quase todas as linhas de um quadro e não distinguem a designação.
PALAVRAS_COMUNS = {'total', 'geral', 'das', 'dos', 'nas', 'nos', 'sem', 'com', 'para', 'por', 'pela', 'pelo',
                   'que', 'uma', 'valor', 'montante'}
ESPACOS = re.compile(r'[ \t   ]+')
NUMERO = re.compile(r'(?<![0-9.,])(?P<sinal>[-−])?(?P<num>(?:[0-9]{1,3}(?:[ .][0-9]{3})+|[0-9]+)(?:,[0-9]+)?)(?![0-9]|[.,][0-9])')
CELULA = re.compile(r'^([A-Z]{1,3})([0-9]+) = (.*)$')
LETRAS = re.compile(r'[A-Za-zÀ-ÿ]')


def ler_numero_ia(texto):
    """Número escrito pela IA, em formato português ou com ponto decimal."""
    t = str(texto).strip().replace(' ', ' ').replace(' ', ' ').replace('−', '-')
    t = re.sub(r'(?i)eur(os?)?|€|%', '', t).strip()
    negativo = False
    if t.startswith('(') and t.endswith(')'):
        negativo, t = True, t[1:-1].strip()
    if t[:1] in '+-' and t:
        negativo, t = negativo or t[0] == '-', t[1:].strip()
    t = t.replace(' ', '')
    if not re.fullmatch(r'[0-9][0-9.,]*', t) or t[-1] in '.,':
        raise ValueError(f'O valor «{texto}» não é um número.')
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif ',' in t:
        t = t.replace(',', '') if t.count(',') > 1 else t.replace(',', '.')
    elif '.' in t and (t.count('.') > 1 or re.fullmatch(r'[0-9]{1,3}\.[0-9]{3}', t)):
        t = t.replace('.', '')  # 1.234.567 ou 1.234: milhares, como nos documentos portugueses
    try:
        v = Decimal(t)
    except InvalidOperation:
        raise ValueError(f'O valor «{texto}» não é um número.')
    return -v if negativo else v


def _decimal(sinal, num):
    v = Decimal(num.replace(' ', '').replace('.', '').replace(',', '.'))
    return -v if sinal else v


def _casas(num):
    return len(num.split(',')[1]) if ',' in num else 0


def _leituras(m):
    """O número tal como está e, se os milhares estiverem separados por espaços,
    as partes que podem ser colunas vizinhas coladas pela leitura do PDF."""
    sinal, num = m.group('sinal'), m.group('num')
    yield _decimal(sinal, num), _casas(num), True
    if '.' in num:
        return
    inteiro, _, dec = num.partition(',')
    grupos = inteiro.split(' ')
    n = len(grupos)
    for i in range(n):
        for j in range(i + 1, n + 1):
            if (i, j) != (0, n):
                parte = ' '.join(grupos[i:j]) + (',' + dec if dec and j == n else '')
                yield _decimal(sinal if i == 0 else None, parte), _casas(parte), False


def _palavras(t):
    """Palavras sem acentos e sem o plural simples (receitas = receita)."""
    t = ''.join(c for c in unicodedata.normalize('NFD', str(t).casefold()) if not unicodedata.combining(c))
    return {w[:-1] if len(w) > 4 and w.endswith('s') else w for w in re.findall(r'[a-z]{3,}', t)}


def _numeros(t):
    return {_decimal(m['sinal'], m['num']) for m in NUMERO.finditer(ESPACOS.sub(' ', str(t)))}


def _ocorrencias_pdf(texto):
    norm = '\n'.join(ESPACOS.sub(' ', linha).strip() for linha in texto.split('\n'))
    res = []
    for m in NUMERO.finditer(norm):
        ini, fim = m.span()
        a = norm.rfind('\n', 0, ini) + 1
        b = norm.find('\n', fim)
        b = len(norm) if b < 0 else b
        atras = 0
        while a > 0 and atras < 12 and not LETRAS.search(norm[a:ini]):  # quadros largos: uma célula por linha
            a = norm.rfind('\n', 0, a - 1) + 1  # linha só com números: juntar a designação das linhas anteriores
            atras += 1
        a2, b2 = max(a, ini - 200), min(b, fim + 90)
        if a2 > a:
            k = norm.find(' ', a2, ini)
            a2 = k + 1 if k >= 0 else ini
        if b2 < b:
            k = norm.rfind(' ', fim, b2)
            b2 = k if k >= 0 else fim
        excerto, janela, antes = ' '.join(norm[a2:b2].split()), ' '.join(norm[a:b].split()), ' '.join(norm[a:ini].split())
        for valor, casas, inteiro in _leituras(m):
            res.append({'valor': valor, 'casas': casas, 'inteiro': inteiro, 'numero': m.group(0).strip(), 'excerto': excerto,
                        'janela': janela, 'antes': antes, 'posicao': ini})
    return res


def _ocorrencias_excel(p):
    visiveis = set(p['texto'].split('\n'))
    cabecalhos = {}
    for n in sorted(p['linhas']):
        if p['numericas'][n] < LINHA_DE_DADOS:
            for seg in p['linhas'][n].split(' | '):
                c = CELULA.match(seg)
                if c and LETRAS.search(c[3]):
                    cabecalhos.setdefault(c[1], []).append((n, seg))
    res = []
    for n in sorted(p['linhas']):
        linha = p['linhas'][n]
        if linha not in visiveis:
            continue
        segs = linha.split(' | ')
        nome = next((s for s in segs if (c := CELULA.match(s)) and LETRAS.search(c[3].replace(' [fórmula]', ''))), '')
        for seg in segs:
            c = CELULA.match(seg)
            m = c and NUMERO.fullmatch(c[3].replace(' [fórmula]', '').strip())
            if not m:
                continue
            partes = [s for h, s in cabecalhos.get(c[1], []) if h < n][-2:] + ([nome] if nome else []) + [seg]
            while len(' · '.join(partes)) > EXCERTO_MAX and len(partes) > 1:
                partes.pop(0)
            excerto = ' · '.join(partes)
            res.append({'valor': _decimal(m['sinal'], m['num']), 'casas': _casas(m['num']), 'inteiro': True, 'numero': m.group(0).strip(),
                        'excerto': excerto, 'janela': excerto, 'antes': excerto.rsplit(' = ', 1)[0], 'endereco': c[1] + c[2], 'posicao': n})
    return res


class Localizador:
    """Índice dos números de um documento já lido (PDF ou Excel)."""

    def __init__(self, doc):
        self.excel = doc['formato'] == 'xlsx'
        self.titulos = {p['pagina']: p['titulo'] for p in doc['paginas']}
        self.paginas = {p['pagina']: (_ocorrencias_excel(p) if self.excel else _ocorrencias_pdf(p['texto']))
                        for p in doc['paginas'] if p['texto'].strip()}

    def localizar(self, valor, pagina, rotulo='', excerto=''):
        """Procura o valor no documento e escolhe a ocorrência que melhor corresponde à designação.

        Conta sobretudo a designação e os números vizinhos indicados pela IA; a página indicada
        só desempata. Devolve {'valor', 'casas', 'pagina', 'excerto', 'antes', 'aviso', 'confirmar'}:
        'aviso' é informativo; 'confirmar' (ou None) explica porque a pessoa tem de confirmar
        que o número encontrado é o valor pedido. Levanta ValueError se o número não estiver
        no documento.
        """
        if not str(valor).strip():
            raise ValueError('Valor vazio.')
        alvo = ler_numero_ia(valor)
        try:
            pagina = int(pagina)
        except (TypeError, ValueError):
            pagina = 0
        achados = [(pg, o) for pg in sorted(self.paginas) for o in self.paginas[pg] if o['valor'] == alvo]
        if not achados:
            raise ValueError(f'O valor {valor} não consta do documento (procurado em todas as páginas/folhas lidas).')
        pista, numeros_pista = _palavras(f'{rotulo} {excerto}'), _numeros(excerto) - {alvo}
        enderecos = set(re.findall(r'\b([A-Z]{1,3}[0-9]+)\b', str(excerto))) if self.excel else set()

        def nota(achado):
            pg, o = achado
            palavras = len(pista & _palavras(o['janela']))
            pontos = (2 * palavras + 2 * len(numeros_pista & _numeros(o['janela'])) + (3 if o.get('endereco') in enderecos else 0)
                      + (1 if pg == pagina else 0) + (1 if o['inteiro'] else 0))
            return pontos, palavras, -abs(pg - pagina), -o['posicao']

        melhor = max(achados, key=nota)
        pg, o = melhor
        if (alvo == 0 or (abs(alvo) < 1000 and o['casas'] == 0)) and nota(melhor)[1] == 0:
            raise ValueError(f'O valor {valor} é demasiado comum para o associar a uma linha sem a designação; '
                             'indique a página e um excerto com a designação, ou retire-o.')
        avisos = []
        if pg != pagina:
            avisos.append(f'A IA indicou a página/folha {pagina}; o valor está na {pg}.')
        empatados = {(p, x['excerto']) for p, x in achados if nota((p, x))[:2] == nota(melhor)[:2]}
        if len(empatados) > 1 and nota(melhor)[1] == 0:  # sem designação que distinga as linhas
            avisos.append(f'O valor aparece em {len({(p, x["excerto"]) for p, x in achados})} sítios; confirme que o excerto é a linha certa.')
        return {'valor': alvo, 'casas': o['casas'], 'pagina': pg, 'excerto': o['excerto'], 'antes': o['antes'],
                'aviso': ' '.join(avisos) or None, 'confirmar': motivo_confirmar(o, valor, rotulo)}

    def ocorrencias(self, valor):
        """Todas as ocorrências de um número (Decimal) no documento, como (página, ocorrência)."""
        return [(pg, o) for pg in sorted(self.paginas) for o in self.paginas[pg] if o['valor'] == valor]


def motivo_confirmar(o, valor, rotulo):
    """Porque é que a pessoa tem de confirmar que a ocorrência o é o valor pedido, ou None.

    Encontrar o número não prova que é o valor pedido: a linha pode não ter a designação
    (o valor de outra linha) ou o número pode ser só parte de outro maior.
    """
    confirmar = []
    if not o['inteiro']:
        confirmar.append(f'Na fonte, o número é «{o["numero"]}»: {valor} é só uma parte dele. '
                         'Confirme que não faltam algarismos e que não é outra coluna.')
    designacao = _palavras(rotulo) - PALAVRAS_COMUNS
    if designacao and not designacao & _palavras(o['janela']):
        confirmar.append(f'A linha onde o número foi encontrado não tem a designação «{str(rotulo).strip()}». '
                         'Confirme que é este o valor pedido e não o de outra linha.')
    return ' '.join(confirmar) or None


def designacao_antes(antes, palavras, alcance=8):
    """As palavras da designação estão entre as últimas palavras antes do número?

    Num quadro, a designação vem imediatamente antes dos números da linha; numa frase
    («as receitas correntes… o capítulo das Transferências correntes, com 334 904,34»)
    a designação certa tem de estar junto do número, não apenas na mesma frase.
    """
    perto = _palavras(' '.join(re.findall(r'[A-Za-zÀ-ÿ]{3,}', str(antes))[-alcance:]))
    return {w for p in palavras for w in _palavras(p)} <= perto
