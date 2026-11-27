"""Leitura local de balanços XLSX com códigos e fontes de célula.

O conteúdo é lido sem executar fórmulas, macros, consultas ou ligações. O
reconhecimento é deliberadamente limitado ao esquema de balanço identificado.
Valores patrimoniais não são interpretados como cobranças ou pagamentos.
"""
import hashlib
import json
import re
import unicodedata
from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED
from zlib import error as ZlibError

from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

NS = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
TIPO_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'
MAX_BYTES = 10 * 1024 * 1024
MAX_EXPANDIDO = 30 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_CELULAS = 150000
MAX_FOLHAS = 8
LIMITE = Decimal('999999999999.99')
ATIVO_NC = ['B01', 'B02', 'B03', 'B04', 'B05', 'B06', 'B54', 'B07', 'B08', 'B09', 'B10', 'B56']
ATIVO_C = [f'B{n:02d}' for n in range(11, 24)]
PATRIMONIO = [f'B{n:02d}' for n in range(24, 36)]
PASSIVO_NC = ['B36', 'B37', 'B38', 'B55', 'B39', 'B40', 'B41', 'B42']
PASSIVO_C = [f'B{n:02d}' for n in range(43, 54)]
ESQUEMAS = {
    'ativo': set(ATIVO_NC + ATIVO_C + ['AT11', 'AT12', 'AT1']),
    'passivo': set(PATRIMONIO + PASSIVO_NC + PASSIVO_C + ['PL1', 'P11', 'P12', 'P1', 'PL1P1']),
}
CAMPOS = {
    'ativo_nao_corrente': ('ativo', 'AT11', 'Ativo não corrente'),
    'ativo_corrente': ('ativo', 'AT12', 'Ativo corrente'),
    'ativo_total': ('ativo', 'AT1', 'Total do Ativo'),
    'patrimonio_liquido': ('passivo', 'PL1', 'Património líquido'),
    'passivo_nao_corrente': ('passivo', 'P11', 'Passivo não corrente'),
    'passivo_corrente': ('passivo', 'P12', 'Passivo corrente'),
    'passivo_total': ('passivo', 'P1', 'Total Passivo'),
    'patrimonio_liquido_passivo_total': ('passivo', 'PL1P1', 'Total Património Líquido e Passivo'),
}


def normalizar(t):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', str(t)) if not unicodedata.combining(c)).casefold().split())


def euros(v):
    return f'{v:,.2f}'.replace(',', ' ').replace('.', ',')


def fonte(folha, celula, texto):
    return {'folha': folha, 'celula': celula, 'excerto': texto}


def erro(texto, codigo=422):
    raise HTTPException(codigo, texto)


def xml(arquivo, nome):
    try:
        info = arquivo.getinfo(nome)
        if info.file_size > MAX_XML: erro('Uma parte XML do XLSX excede o limite de leitura.', 413)
        with arquivo.open(nome) as parte:
            conteudo = parte.read(MAX_XML + 1)
        if len(conteudo) > MAX_XML: erro('Uma parte XML do XLSX excede o limite de leitura.', 413)
        if b'\x00' in conteudo or b'<!DOCTYPE' in conteudo.upper() or b'<!ENTITY' in conteudo.upper():
            erro('O XLSX contém uma declaração XML não suportada.')
        return ET.fromstring(conteudo)
    except (KeyError, ET.ParseError, RuntimeError, BadZipFile, ZlibError, OSError):
        erro('O ficheiro XLSX está incompleto ou contém XML inválido.', 400)


def abrir_partes(conteudo):
    if len(conteudo) > MAX_BYTES: erro('O XLSX excede 10 MB.', 413)
    try: arquivo = ZipFile(BytesIO(conteudo))
    except BadZipFile: erro('O ficheiro não é um XLSX válido.', 400)
    try:
        partes = arquivo.infolist()
        nomes = [p.filename for p in partes]
        if len(partes) > 500 or len(set(nomes)) != len(nomes): erro('O XLSX contém demasiadas partes ou partes repetidas.', 413)
        if sum(p.file_size for p in partes) > MAX_EXPANDIDO: erro('O conteúdo expandido do XLSX excede 30 MB.', 413)
        for p in partes:
            nome = PurePosixPath(p.filename)
            if p.flag_bits & 1 or p.filename.startswith('/') or '..' in nome.parts or '\\' in p.filename:
                erro('O XLSX contém partes encriptadas ou caminhos inválidos.')
            if p.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                erro('O XLSX usa um método de compressão não suportado.', 400)
            if p.file_size > MAX_XML or (p.file_size > 1024 * 1024 and p.file_size > max(1, p.compress_size) * 200):
                erro('Uma parte do XLSX excede os limites de expansão.', 413)
            if any(x in p.filename.lower() for x in ('vbaproject', 'externallinks/', 'embeddings/', 'querytables/', 'connections.xml')):
                erro('Macros, objetos incorporados e ligações ou consultas externas não são suportados.')
            if p.filename.endswith('.rels'):
                for rel in xml(arquivo, p.filename):
                    if rel.get('TargetMode', '').lower() == 'external': erro('O XLSX contém ligações externas não suportadas.')
        tipos = xml(arquivo, '[Content_Types].xml')
        if not any(p.get('PartName') == '/xl/workbook.xml' and p.get('ContentType') == TIPO_XLSX for p in tipos):
            erro('Selecione um XLSX sem macros, com livro de cálculo reconhecido.')
        return arquivo
    except BaseException:
        arquivo.close()
        raise


def ler_folhas(arquivo):
    strings = []
    if 'xl/sharedStrings.xml' in arquivo.namelist():
        for si in xml(arquivo, 'xl/sharedStrings.xml'):
            texto = ''.join(t.text or '' for t in si.findall('.//x:t', NS))
            if len(strings) >= 30000 or len(texto) > 10000: erro('O XLSX excede o limite de textos.', 413)
            strings.append(texto)
    livro = xml(arquivo, 'xl/workbook.xml')
    rels = {r.get('Id'): r for r in xml(arquivo, 'xl/_rels/workbook.xml.rels')}
    declaradas = livro.findall('x:sheets/x:sheet', NS)
    if not 1 <= len(declaradas) <= MAX_FOLHAS: erro('Selecione um XLSX com até oito folhas.', 413)
    resultado = []
    total = 0
    nomes = set()
    for declarada in declaradas:
        nome = declarada.get('name', '')
        if not nome or nome in nomes or len(nome) > 80: erro('Nomes de folhas vazios ou repetidos.')
        nomes.add(nome)
        rel = rels.get(declarada.get(RID))
        if rel is None or not rel.get('Type', '').endswith('/worksheet'): erro('A folha não tem uma relação XLSX válida.')
        alvo = rel.get('Target', '')
        caminho = PurePosixPath(alvo.lstrip('/')) if alvo.startswith('/') else PurePosixPath('xl') / alvo
        if '..' in caminho.parts or not str(caminho).startswith('xl/worksheets/'): erro('Caminho de folha XLSX inválido.')
        raiz = xml(arquivo, str(caminho))
        celulas = {}
        linhas = {}
        for row in raiz.findall('x:sheetData/x:row', NS):
            numero = row.get('r', '')
            if not numero.isdigit() or not 1 <= int(numero) <= 20000: erro('O XLSX excede o limite de linhas.', 413)
            if int(numero) in linhas: erro('O XLSX contém linhas repetidas.')
            linhas[int(numero)] = {}
            for c in row.findall('x:c', NS):
                total += 1
                if total > MAX_CELULAS: erro('O XLSX excede 150 000 células.', 413)
                endereco = c.get('r', '')
                m = re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,4})', endereco)
                if not m or int(m[2]) != int(numero) or endereco in celulas: erro('Endereços de células inválidos ou repetidos.')
                coluna = 0
                for letra in m[1]: coluna = coluna * 26 + ord(letra) - 64
                if coluna > 128: erro('O XLSX excede 128 colunas.', 413)
                tipo = c.get('t', 'n')
                v = c.find('x:v', NS)
                valor = v.text if v is not None and v.text is not None else ''
                if tipo == 's':
                    if not valor.isdigit() or int(valor) >= len(strings): erro('Referência de texto inválida no XLSX.')
                    valor = strings[int(valor)]
                elif tipo == 'inlineStr':
                    valor = ''.join(t.text or '' for t in c.findall('x:is//x:t', NS))
                if len(valor) > 10000: erro('Uma célula excede o limite de texto.', 413)
                celula = {'endereco': endereco, 'coluna': m[1], 'linha': int(numero), 'tipo': tipo,
                          'texto': valor, 'formula': c.find('x:f', NS) is not None}
                celulas[endereco] = celula
                linhas[int(numero)][m[1]] = celula
        resultado.append({'nome': nome, 'celulas': celulas, 'linhas': linhas, 'oculta': declarada.get('state', 'visible') != 'visible'})
    return resultado


def esquema_folha(folha):
    if not any(normalizar(c['texto']) == 'balanco' for c in folha['celulas'].values() if c['linha'] <= 10 and not c['formula']):
        return None
    candidatos = []
    for n, linha in folha['linhas'].items():
        if n > 30: continue
        textos = {normalizar(c['texto']): col for col, c in linha.items() if not c['formula']}
        if 'nif' not in textos or 'designacao' not in textos: continue
        codigos = {}
        for col, c in linha.items():
            codigo = c['texto'].strip()
            if re.match(r'^(?:B|AT|PL|P)\d', codigo, re.I):
                if not re.fullmatch(r'(?:B\d+|AT\d+|PL\d+P?\d*|P\d+)', codigo, re.I):
                    erro('Código de rubrica não reconhecido no cabeçalho do balanço.')
                if codigo in codigos: erro('Uma rubrica de balanço aparece em mais de uma coluna.')
                if c['formula']: erro('O cabeçalho do balanço contém uma fórmula não confirmada.')
                codigos[codigo] = col
        for tipo, esperado in ESQUEMAS.items():
            if esperado <= set(codigos):
                if set(codigos) != esperado: erro('Há códigos adicionais não reconhecidos no balanço. Reveja o âmbito da tabela.')
                for tipo_campo, codigo, rotulo in CAMPOS.values():
                    if tipo_campo != tipo: continue
                    c = folha['celulas'].get(codigos[codigo] + str(n - 1))
                    if c is None or c['formula'] or normalizar(c['texto']) != normalizar(rotulo):
                        erro(f'O código {codigo} e a designação da coluna não correspondem ao esquema de balanço reconhecido.')
                candidatos.append({'tipo': tipo, 'folha': folha, 'linha_cabecalho': n,
                                   'col_nome': textos['designacao'], 'col_nif': textos['nif'], 'codigos': codigos})
    if len(candidatos) > 1: erro('Há várias tabelas de balanço na mesma folha. Confirme o âmbito.')
    return candidatos[0] if candidatos else None


def registos(esquema):
    resultado = {}
    folha = esquema['folha']
    for n, linha in folha['linhas'].items():
        if n <= esquema['linha_cabecalho']: continue
        nif = linha.get(esquema['col_nif'])
        nome = linha.get(esquema['col_nome'])
        if not nif or not nif['texto'].strip():
            # Não ocultar uma entidade sem identificador numa tabela financeira.
            if nome and nome['texto'].strip(): erro('Existe uma linha de entidade sem NIF. Confirme a tabela de balanço.')
            continue
        if nif['formula'] or not re.fullmatch(r'[0-9]{9}', nif['texto'].strip()) or not nome or nome['formula'] or not nome['texto'].strip():
            erro('A identificação de uma entidade no balanço é inválida ou depende de fórmula.')
        chave = nif['texto'].strip()
        if chave in resultado: erro('O balanço contém mais de uma linha para o mesmo NIF.')
        resultado[chave] = {'id': chave, 'nif': chave, 'designacao': nome['texto'].strip(), 'linha': n,
                            'fontes': [fonte(folha['nome'], nome['endereco'], nome['texto']), fonte(folha['nome'], nif['endereco'], nif['texto'])]}
    if not resultado: erro('Não foram encontradas entidades nas tabelas de balanço.')
    return resultado


def ler_montante(esquema, registro, codigo, pendencias):
    folha = esquema['folha']
    coluna = esquema['codigos'][codigo]
    endereco = coluna + str(registro['linha'])
    c = folha['celulas'].get(endereco)
    texto = c['texto'] if c else ''
    cab = coluna + str(esquema['linha_cabecalho'])
    rotulo = folha['celulas'].get(coluna + str(esquema['linha_cabecalho'] - 1))
    if rotulo is None or rotulo['formula'] or not rotulo['texto'].strip(): erro(f'Falta a designação literal da rubrica {codigo}.')
    v = None
    motivo = None
    if c is not None and c['formula']: motivo = 'fórmula não executada; o valor guardado não é confirmação do resultado'
    elif c is None or not texto.strip(): motivo = 'célula vazia; ausência não equivale a zero'
    elif c['tipo'] != 'n': motivo = 'montante não numérico no XLSX'
    else:
        try:
            original = Decimal(texto)
            if not original.is_finite() or original.copy_abs() > LIMITE or (not original.is_zero() and original.adjusted() < -12):
                raise InvalidOperation()
            arredondado = original.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            # Excel conserva números binários com resíduos muito pequenos. Só
            # normalizar esse ruído. Frações reais de cêntimo ficam por resolver
            # em vez de desaparecerem nas somas, ainda que cada célula arredonde.
            tolerancia = min(Decimal('.0001'), max(Decimal('.00000001'), original.copy_abs() * Decimal('5e-16')))
            if (original - arredondado).copy_abs() > tolerancia:
                motivo = 'precisão superior ao cêntimo; o valor não foi arredondado para ocultar uma diferença'
            else: v = arredondado
        except DecimalException: motivo = 'montante fora do âmbito suportado'
    if motivo: pendencias.append(f'{folha["nome"]}!{endereco} ({codigo}): {motivo}.')
    return {'codigo': codigo, 'designacao': rotulo['texto'], 'valor': euros(v) if v is not None else None,
            'fonte': fonte(folha['nome'], endereco, texto),
            'fonte_codigo': fonte(folha['nome'], cab, codigo),
            'fonte_designacao': fonte(folha['nome'], rotulo['endereco'], rotulo['texto'])}, v


def analisar_balanco_excel(conteudo, nome, entidade=None):
    if not isinstance(nome, str) or not nome.lower().endswith('.xlsx') or len(nome) > 180:
        erro('Selecione um ficheiro XLSX com nome até 180 caracteres.', 400)
    if not conteudo: erro('O XLSX está vazio.', 400)
    with abrir_partes(conteudo) as arquivo: folhas = ler_folhas(arquivo)
    candidatos = [e for f in folhas if (e := esquema_folha(f))]
    esquemas = {}
    for e in candidatos:
        if e['tipo'] in esquemas: erro('Há mais de uma folha para o mesmo âmbito de balanço.')
        esquemas[e['tipo']] = e
    if set(esquemas) != {'ativo', 'passivo'}:
        erro('Não foram reconhecidas as duas tabelas de balanço: Ativo e Património Líquido e Passivo.')
    periodos = []
    for e in candidatos:
        for c in e['folha']['celulas'].values():
            if c['linha'] > 20 or c['formula']: continue
            texto = normalizar(c['texto'])
            if 'periodo' in texto:
                # Uma data de impressão/atualização pode também conter /AAAA.
                # Excluir datas documentais antes de procurar o exercício.
                parte = re.split(r'\bdata\b', texto, maxsplit=1)[0]
                anos = re.findall(r'(?<![0-9])/\s*((?:19|20|21)\d{2}|2200)\b', parte)
                if len(anos) == 1:
                    literal = re.split(r'\bData\b', c['texto'], maxsplit=1, flags=re.I)[0].strip()
                    periodos.append({'ano': int(anos[0]), 'rotulo': literal,
                                     'fonte': fonte(e['folha']['nome'], c['endereco'], c['texto'])})
    if len({p['ano'] for p in periodos}) > 1 or len({normalizar(p['rotulo']) for p in periodos}) > 1:
        erro('As folhas indicam períodos financeiros diferentes. Não foram juntados períodos distintos.')
    periodo = periodos[0] if periodos else None
    pendencias = [] if periodo else ['Falta um ano financeiro inequívoco no conteúdo do XLSX.']
    registros = {tipo: registos(e) for tipo, e in esquemas.items()}
    catalogo = []
    for nif in sorted(set(registros['ativo']) | set(registros['passivo'])):
        pares = [r[nif] for r in registros.values() if nif in r]
        if len({normalizar(r['designacao']) for r in pares}) != 1: erro('O mesmo NIF tem designações diferentes nas folhas de balanço.')
        catalogo.append({k: pares[0][k] for k in ('id', 'nif', 'designacao')} |
                        {'fontes': [f for r in pares for f in r['fontes']], 'completo': len(pares) == 2})
    catalogo.sort(key=lambda e: normalizar(e['designacao']))
    if entidade == '': entidade = None
    if entidade is None and len(catalogo) == 1: entidade = catalogo[0]['id']
    selecionada = next((r for r in catalogo if r['id'] == entidade), None)
    if entidade is not None and selecionada is None: erro('Selecione uma entidade identificada neste XLSX.', 400)
    alertas = [{'codigo': 'unidade_nao_explicitada', 'titulo': 'Unidade monetária por confirmar',
                'mensagem': 'A leitura não reconheceu automaticamente uma unidade monetária explícita. Os montantes são apresentados com duas casas decimais, sem presumir euros.', 'bloqueia': False},
               {'codigo': 'ambito_patrimonial', 'titulo': 'Balanço patrimonial',
                'mensagem': 'Ativo, património líquido e passivo são posições patrimoniais. Não representam receita cobrada, despesa paga ou orçamento inicial.', 'bloqueia': False}]
    if any(e['folha']['oculta'] for e in candidatos):
        alertas.append({'codigo': 'folha_oculta', 'titulo': 'Folha de origem oculta', 'mensagem': 'Pelo menos uma tabela reconhecida está numa folha oculta no livro original. Consulte a fonte.', 'bloqueia': False})
    incompletas = sum(not e['completo'] for e in catalogo)
    if incompletas:
        alertas.append({'codigo': 'entidades_sem_par', 'titulo': 'Entidades sem correspondência nas duas folhas',
                        'mensagem': f'{incompletas} entidades não apresentam as duas partes do balanço. A respetiva preparação fica bloqueada.', 'bloqueia': False})
    balanco = None
    if selecionada:
        if not selecionada['completo']: erro('A entidade selecionada não tem correspondência nas duas partes do balanço.')
        campos = {}
        valores = {}
        por_codigo = {}
        for tipo, e in esquemas.items():
            for codigo in sorted(ESQUEMAS[tipo]):
                campo, v = ler_montante(e, registros[tipo][entidade], codigo, pendencias)
                por_codigo[codigo] = campo
                valores[codigo] = v
        for chave, (_, codigo, _) in CAMPOS.items(): campos[chave] = por_codigo[codigo]
        verificacoes = []
        def conferir(titulo, codigos, apresentado):
            calculado = sum((valores[c] for c in codigos), Decimal(0)) if all(valores[c] is not None for c in codigos) else None
            valor = valores[apresentado]
            coincide = calculado is not None and valor is not None and calculado == valor
            verificacoes.append({'nome': titulo, 'calculado': euros(calculado) if calculado is not None else None,
                                 'apresentado': euros(valor) if valor is not None else None,
                                 'diferenca': euros(calculado - valor) if calculado is not None and valor is not None else None,
                                 'coincide': coincide, 'fontes': [por_codigo[c]['fonte'] for c in [*codigos, apresentado]]})
            if not coincide: pendencias.append(f'Por resolver: {titulo}.')
        conferir('Ativo não corrente + corrente = Total do Ativo', ['AT11', 'AT12'], 'AT1')
        conferir('Passivo não corrente + corrente = Total Passivo', ['P11', 'P12'], 'P1')
        conferir('Património líquido + Passivo = Total', ['PL1', 'P1'], 'PL1P1')
        conferir('Total do Ativo = Património Líquido e Passivo', ['AT1'], 'PL1P1')
        for titulo, codigos, total in [('Detalhe do ativo não corrente', ATIVO_NC, 'AT11'),
                                      ('Detalhe do ativo corrente', ATIVO_C, 'AT12'),
                                      ('Detalhe do património líquido', PATRIMONIO, 'PL1'),
                                      ('Detalhe do passivo não corrente', PASSIVO_NC, 'P11'),
                                      ('Detalhe do passivo corrente', PASSIVO_C, 'P12')]:
            conferir(titulo, codigos, total)
        balanco = {'entidade': {k: selecionada[k] for k in ('id', 'nif', 'designacao')}, 'campos': campos,
                   'verificacoes': verificacoes, 'coincide': all(v['coincide'] for v in verificacoes)}
    else:
        pendencias.append('Selecione o município a analisar. O livro contém várias entidades; não foi escolhida uma automaticamente.')
    a = {'ficheiro': nome, 'sha256': hashlib.sha256(conteudo).hexdigest(), 'formato': 'xlsx', 'tipo': 'balanco',
         'ano': periodo['ano'] if periodo else None, 'periodo': periodo, 'unidade_monetaria': None,
         'entidades': catalogo, 'balanco': balanco, 'alertas': alertas, 'pendencias': pendencias,
         'preparado': selecionada is not None and not pendencias,
         'nota': 'Leitura local das células do XLSX sem executar fórmulas. Valores apresentados ao cêntimo; a precisão original conserva-se nas fontes. Datas de extração, emissão ou atualização não substituem o período financeiro. Não houve auditoria da informação publicada.'}
    a['assinatura'] = hashlib.sha256(json.dumps(a, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return a


def criar_rotas_balanco_excel(app):
    @app.post('/preparar-balanco-excel')
    async def preparar(ficheiro: UploadFile = File(...), entidade: str | None = Form(None, max_length=30)):
        conteudo = await ficheiro.read(MAX_BYTES + 1)
        return await run_in_threadpool(analisar_balanco_excel, conteudo, ficheiro.filename, entidade)

    @app.post('/gerar-balanco-excel')
    async def gerar(ficheiro: UploadFile = File(...), revisao: str = Form(..., max_length=10000)):
        try:
            pedido = json.loads(revisao)
            if not isinstance(pedido, dict) or type(pedido.get('confirmado')) is not bool:
                raise ValueError()
            entidade = pedido.get('entidade')
            if not isinstance(entidade, str) or not re.fullmatch(r'[0-9]{9}', entidade): raise ValueError()
            if 'animacoes' in pedido and type(pedido['animacoes']) is not bool: raise ValueError()
        except (ValueError, TypeError):
            erro('Pedido de revisão do balanço inválido. Selecione uma entidade e confirme a revisão.', 400)
        from temas import criar_tema, ler_estilo
        # Sem PDF não há logótipo: usam-se as cores indicadas ou o estilo neutro.
        tema = criar_tema(ler_estilo(pedido.get('estilo')))
        conteudo = await ficheiro.read(MAX_BYTES + 1)
        a = await run_in_threadpool(analisar_balanco_excel, conteudo, ficheiro.filename, entidade)
        if pedido.get('assinatura') != a['assinatura']:
            erro('A fonte ou a entidade mudou. Volte a preparar e rever o balanço.', 409)
        if not a['preparado'] or not a['balanco']['coincide']:
            erro('O balanço tem dados por resolver. Consulte as fontes e as diferenças.', 422)
        if not pedido['confirmado']: erro('Confirme a revisão dos valores, entidade, período e fontes no XLSX.', 400)
        from balanco_powerpoint import construir_apresentacao_balanco
        pptx = await run_in_threadpool(construir_apresentacao_balanco, a, pedido.get('animacoes', True), tema)
        return Response(pptx, media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation',
                        headers={'Cache-Control': 'no-store', 'Content-Disposition': f'attachment; filename="ContasClaras-balanco-{a["ano"]}-{entidade}.pptx"'})
