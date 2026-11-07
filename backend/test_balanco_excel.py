import asyncio
import hashlib
import json
import struct
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import httpx
from fastapi import FastAPI, HTTPException
from pptx import Presentation

from balanco_excel import (ATIVO_C, ATIVO_NC, CAMPOS, ESQUEMAS, NS, PASSIVO_C,
                          PASSIVO_NC, PATRIMONIO, TIPO_XLSX, analisar_balanco_excel,
                          criar_rotas_balanco_excel)

X = '{' + NS['x'] + '}'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
app = FastAPI()
criar_rotas_balanco_excel(app)


def coluna(n):
    s = ''
    while n:
        n, a = divmod(n - 1, 26)
        s = chr(65 + a) + s
    return s


def partes(duas=True, inverso=True, ano=2027):
    resultado = {}
    livro = ET.Element(X + 'workbook')
    folhas = ET.SubElement(livro, X + 'sheets')
    rels = ET.Element('Relationships', xmlns='http://schemas.openxmlformats.org/package/2006/relationships')
    ct = ET.Element('Types', xmlns='http://schemas.openxmlformats.org/package/2006/content-types')
    ET.SubElement(ct, 'Override', PartName='/xl/workbook.xml', ContentType=TIPO_XLSX)
    identidades = [('100000001', 'Município de Exemplo'), ('200000002', 'Município de Outro')] if duas else [('100000001', 'Município de Exemplo')]
    for i, (tipo, nome) in enumerate([('ativo', 'Ativos'), ('passivo', 'Património')], 1):
        ET.SubElement(folhas, X + 'sheet', name=nome, sheetId=str(i), attrib={'{' + R + '}id': f'rId{i}'})
        ET.SubElement(rels, 'Relationship', Id=f'rId{i}', Type=R + '/worksheet', Target=f'worksheets/sheet{i}.xml')
        raiz = ET.Element(X + 'worksheet')
        dados = ET.SubElement(raiz, X + 'sheetData')
        rows = {}
        def cel(n, col, valor, numerico=False):
            if n not in rows: rows[n] = ET.SubElement(dados, X + 'row', r=str(n))
            c = ET.SubElement(rows[n], X + 'c', r=f'{col}{n}', t='n' if numerico else 'inlineStr')
            if numerico: ET.SubElement(c, X + 'v').text = str(valor)
            else: ET.SubElement(ET.SubElement(c, X + 'is'), X + 't').text = str(valor)
        cel(1, 'A', 'BALANÇO')
        if tipo == 'ativo': cel(2, 'A', f'Período Mensal Após Apuramento de Resultados / {ano} Data Extração 02/03/2030 10:00:00')
        cel(4, 'A', 'Designação');cel(4, 'B', 'NIF')
        codigos = sorted(ESQUEMAS[tipo])
        labels = {codigo: rotulo for _, codigo, rotulo in CAMPOS.values()}
        for j, codigo in enumerate(codigos, 3):
            cel(3, coluna(j), labels.get(codigo, 'Rubrica ' + codigo));cel(4, coluna(j), codigo)
        entidades = list(reversed(identidades)) if tipo == 'passivo' and inverso else identidades
        for n, (nif, nome_entidade) in enumerate(entidades, 5):
            multiplicador = 2 if nif == '200000002' else 1
            valores = {c: 0 for c in codigos}
            valores.update({'B01': 80, 'B23': 20, 'AT11': 80, 'AT12': 20, 'AT1': 100} if tipo == 'ativo' else
                           {'B24': 70, 'PL1': 70, 'B36': 10, 'P11': 10, 'B43': 20, 'P12': 20, 'P1': 30, 'PL1P1': 100})
            cel(n, 'A', nome_entidade);cel(n, 'B', nif)
            for j, codigo in enumerate(codigos, 3): cel(n, coluna(j), valores[codigo] * multiplicador, True)
        resultado[f'xl/worksheets/sheet{i}.xml'] = ET.tostring(raiz)
    resultado['xl/workbook.xml'] = ET.tostring(livro)
    resultado['xl/_rels/workbook.xml.rels'] = ET.tostring(rels)
    resultado['[Content_Types].xml'] = ET.tostring(ct)
    return resultado


def xlsx(p=None):
    saida = BytesIO()
    with ZipFile(saida, 'w', ZIP_DEFLATED) as z:
        for k, v in (p or partes()).items(): z.writestr(k, v)
    return saida.getvalue()


def alterar(p, tipo, codigo, valor=None, formula=None, t=None):
    caminho = 'xl/worksheets/sheet' + ('1' if tipo == 'ativo' else '2') + '.xml'
    r = ET.fromstring(p[caminho])
    cs = r.findall('x:sheetData/x:row/x:c', NS)
    cab = next(c for c in cs if c.get('r').endswith('4') and ''.join(c.itertext()) == codigo)
    endereco = cab.get('r')[:-1] + '5'
    c = next(c for c in cs if c.get('r') == endereco)
    if valor is None:
        for v in list(c): c.remove(v)
    else:
        c.find(X + 'v').text = str(valor)
    if formula: ET.SubElement(c, X + 'f').text = formula
    if t: c.set('t', t)
    p[caminho] = ET.tostring(r)


async def post(url, b, revisao=None, entidade=None):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://teste') as c:
        data = {'revisao': json.dumps(revisao)} if revisao is not None else {'entidade': entidade} if entidade else {}
        return await c.post(url, files={'ficheiro': ('balanco.xlsx', b, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}, data=data)


class TestBalancoExcel(unittest.TestCase):
    def test_catalogo_periodo_do_conteudo_sem_inventar_entidade_moeda_ou_data(self):
        b = xlsx();a = analisar_balanco_excel(b, 'ficheiro_2024.xlsx')
        self.assertEqual(a['ano'], 2027);self.assertIn('/ 2027', a['periodo']['rotulo'])
        self.assertNotIn('2030', a['periodo']['rotulo'])
        self.assertIsNone(a['unidade_monetaria']);self.assertIsNone(a['balanco'])
        self.assertFalse(a['preparado']);self.assertEqual(len(a['entidades']), 2)
        self.assertEqual(a['sha256'], hashlib.sha256(b).hexdigest())
        self.assertEqual(a['periodo']['fonte']['celula'], 'A2')

    def test_entidade_por_nif_mesmo_com_folhas_em_ordem_diferente_e_fontes_dinamicas(self):
        a = analisar_balanco_excel(xlsx(), 'balanco.xlsx', '100000001')
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual(len(a['balanco']['verificacoes']), 9)
        self.assertTrue(a['balanco']['coincide'])
        self.assertEqual(a['balanco']['campos']['ativo_total']['valor'], '100,00')
        self.assertEqual(a['balanco']['campos']['passivo_total']['valor'], '30,00')
        self.assertTrue(a['balanco']['campos']['ativo_total']['fonte']['celula'].endswith('5'))
        self.assertTrue(a['balanco']['campos']['passivo_total']['fonte']['celula'].endswith('6'))
        a = analisar_balanco_excel(xlsx(partes(duas=False)), 'balanco.xlsx')
        self.assertTrue(a['preparado']);self.assertEqual(a['balanco']['entidade']['nif'], '100000001')

    def test_formula_cache_ausencia_texto_ou_diferenca_nao_se_tornam_zero(self):
        for tipo in ('vazio', 'formula', 'texto', 'diferenca'):
            with self.subTest(tipo=tipo):
                p = partes(duas=False)
                if tipo == 'vazio': alterar(p, 'ativo', 'AT1')
                if tipo == 'formula': alterar(p, 'ativo', 'AT1', 100, 'SUM(C5:D5)')
                if tipo == 'texto': alterar(p, 'ativo', 'AT1', 100, t='str')
                if tipo == 'diferenca': alterar(p, 'ativo', 'AT1', 101)
                a = analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
                self.assertFalse(a['preparado']);self.assertTrue(a['pendencias'])
                if tipo != 'diferenca': self.assertIsNone(a['balanco']['campos']['ativo_total']['valor'])
        p = partes(duas=False)
        alterar(p, 'passivo', 'PL1', -10);alterar(p, 'passivo', 'B24', -10)
        alterar(p, 'passivo', 'P1', 110);alterar(p, 'passivo', 'P12', 100);alterar(p, 'passivo', 'B43', 100)
        a = analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        self.assertTrue(a['preparado'], a['pendencias']);self.assertEqual(a['balanco']['campos']['patrimonio_liquido']['valor'], '-10,00')

    def test_periodos_identidades_e_entidade_estranha_nao_sao_juntados(self):
        p = partes()
        p['xl/worksheets/sheet2.xml'] = p['xl/worksheets/sheet2.xml'].replace(b'<ns0:sheetData>', b'<ns0:sheetData><ns0:row r="2"><ns0:c r="A2" t="inlineStr"><ns0:is><ns0:t>Periodo / 2028</ns0:t></ns0:is></ns0:c></ns0:row>')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        p = partes();p['xl/worksheets/sheet2.xml'] = p['xl/worksheets/sheet2.xml'].replace(b'Munic', b'Outro Munic')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(), 'balanco.xlsx', '999999999')
        p = partes(duas=False);p['xl/worksheets/sheet1.xml'] = p['xl/worksheets/sheet1.xml'].replace(b'/ 2027', b'/ ausente')
        a = analisar_balanco_excel(xlsx(p), '2027.xlsx')
        self.assertIsNone(a['ano']);self.assertFalse(a['preparado'])

    def test_cabecalhos_e_periodos_do_mesmo_ano_nao_sao_confundidos(self):
        p = partes()
        p['xl/worksheets/sheet2.xml'] = p['xl/worksheets/sheet2.xml'].replace(b'<ns0:sheetData>', b'<ns0:sheetData><ns0:row r="2"><ns0:c r="A2" t="inlineStr"><ns0:is><ns0:t>Periodo Mensal de janeiro / 2027</ns0:t></ns0:is></ns0:c></ns0:row>')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        p = partes()
        p['xl/worksheets/sheet1.xml'] = p['xl/worksheets/sheet1.xml'].replace(b'Total do Ativo', b'Receita cobrada')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        for codigo in ('B1', 'B100', 'B57', 'b100', 'B01X'):
            p = partes(duas=False)
            raiz = ET.fromstring(p['xl/worksheets/sheet1.xml'])
            row = raiz.find('.//x:row[@r="4"]', NS)
            c = ET.SubElement(row, X + 'c', r='BC4', t='inlineStr')
            ET.SubElement(ET.SubElement(c, X + 'is'), X + 't').text = codigo
            p['xl/worksheets/sheet1.xml'] = ET.tostring(raiz)
            with self.subTest(codigo=codigo), self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')

    def test_datas_tecnicas_nao_substituem_exercicio_financeiro(self):
        for rotulo in ('Data Impressão', 'Data Atualização', 'Data Referência'):
            p = partes(duas=False)
            r = ET.fromstring(p['xl/worksheets/sheet1.xml'])
            r.find('.//x:c[@r="A2"]/x:is/x:t', NS).text = 'Período por confirmar; ' + rotulo + ' 02/03/2030'
            p['xl/worksheets/sheet1.xml'] = ET.tostring(r)
            a = analisar_balanco_excel(xlsx(p), '2027.xlsx')
            self.assertIsNone(a['ano']);self.assertFalse(a['preparado'])

    def test_fracoes_de_centimo_nao_ocultam_diferencas_e_expoentes_nao_causam_erro(self):
        p = partes(duas=False)
        alterar(p, 'ativo', 'B01', '80.004');alterar(p, 'ativo', 'B02', '.004');alterar(p, 'ativo', 'AT11', '80.001')
        a = analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        self.assertFalse(a['preparado']);self.assertTrue(any('precisão' in p for p in a['pendencias']))
        for valor in ('1e999999999', '-1e999999999', '1e-999999999', 'NaN', 'Infinity'):
            p = partes(duas=False);alterar(p, 'ativo', 'AT1', valor)
            a = analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
            self.assertFalse(a['preparado']);self.assertIsNone(a['balanco']['campos']['ativo_total']['valor'])
        p = partes(duas=False);alterar(p, 'ativo', 'AT1', '100.00000000000001')
        self.assertTrue(analisar_balanco_excel(xlsx(p), 'balanco.xlsx')['preparado'])

    def test_deflate_corrompido_tem_erro_controlado(self):
        b = bytearray(xlsx())
        with ZipFile(BytesIO(b)) as z:
            info = z.getinfo('xl/workbook.xml')
            nome, extra = struct.unpack_from('<HH', b, info.header_offset + 26)
            inicio = info.header_offset + 30 + nome + extra
        b[inicio:inicio + 2] = b'\xff\xff'
        with self.assertRaises(HTTPException) as ctx: analisar_balanco_excel(bytes(b), 'balanco.xlsx')
        self.assertEqual(ctx.exception.status_code, 400)

    def test_partes_xml_e_limites_rejeitam_macros_ligacoes_entidades_e_expansao(self):
        for tipo in ('macro', 'ligacao', 'doctype', 'caminho'):
            p = partes()
            if tipo == 'macro': p['xl/vbaProject.bin'] = b'nao executar'
            if tipo == 'ligacao': p['xl/_rels/externo.rels'] = b'<Relationships><Relationship TargetMode="External" Target="https://exemplo.invalid"/></Relationships>'
            if tipo == 'doctype': p['xl/workbook.xml'] = b'<!DOCTYPE foo [<!ENTITY x "valor">]>' + p['xl/workbook.xml']
            if tipo == 'caminho': p['../fora.xml'] = b'<a/>'
            with self.subTest(tipo=tipo), self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(p), 'balanco.xlsx')
        with patch('balanco_excel.MAX_EXPANDIDO', 100), self.assertRaises(HTTPException) as ctx:
            analisar_balanco_excel(xlsx(), 'balanco.xlsx')
        self.assertEqual(ctx.exception.status_code, 413)
        with self.assertRaises(HTTPException): analisar_balanco_excel(b'nao e zip', 'balanco.xlsx')
        with self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(), 'balanco.xlsm')
        with patch('balanco_excel.MAX_CELULAS', 5), self.assertRaises(HTTPException): analisar_balanco_excel(xlsx(), 'balanco.xlsx')

    def test_endpoint_exportacao_rele_original_confirmacao_assinatura_e_valores_cliente(self):
        b = xlsx()
        r = asyncio.run(post('/preparar-balanco-excel', b));self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['preparado'])
        r = asyncio.run(post('/preparar-balanco-excel', b, entidade='100000001'))
        a = r.json();self.assertTrue(a['preparado'])
        pedido = {'entidade': '100000001', 'assinatura': a['assinatura'], 'confirmado': False, 'animacoes': False}
        self.assertEqual(asyncio.run(post('/gerar-balanco-excel', b, pedido)).status_code, 400)
        pedido['confirmado'] = True;pedido['balanco'] = {'ativo_total': '999,00'};pedido['unidade_monetaria'] = 'EUR'
        r = asyncio.run(post('/gerar-balanco-excel', b, pedido));self.assertEqual(r.status_code, 200)
        prs = Presentation(BytesIO(r.content));self.assertEqual(len(prs.slides), 5)
        self.assertEqual(sum(sh.has_table for sl in prs.slides for sh in sl.shapes), 3)
        textos = '\n'.join(sh.text if sh.has_text_frame else '\n'.join(c.text for row in sh.table.rows for c in row.cells) if sh.has_table else '' for sl in prs.slides for sh in sl.shapes)
        self.assertIn('100,00', textos);self.assertNotIn('999,00', textos);self.assertNotIn('€', textos)
        self.assertIn('Unidade monetária não', textos)
        self.assertTrue(any('Ativos!' in sl.notes_slide.notes_text_frame.text for sl in prs.slides))
        self.assertFalse(any(sl._element.xpath('./p:timing') for sl in prs.slides))
        pedido['assinatura'] = 'b' * 64
        self.assertEqual(asyncio.run(post('/gerar-balanco-excel', b, pedido)).status_code, 409)
        pedido['assinatura'] = a['assinatura'];pedido['entidade'] = '200000002'
        self.assertEqual(asyncio.run(post('/gerar-balanco-excel', b, pedido)).status_code, 409)
        alterado = partes();alterar(alterado, 'ativo', 'AT1', 99)
        self.assertEqual(asyncio.run(post('/gerar-balanco-excel', xlsx(alterado), pedido)).status_code, 409)
        invalido = xlsx(alterado)
        a = analisar_balanco_excel(invalido, 'balanco.xlsx', '100000001')
        pedido.update(entidade='100000001', assinatura=a['assinatura'])
        self.assertEqual(asyncio.run(post('/gerar-balanco-excel', invalido, pedido)).status_code, 422)

    def test_ficheiro_real_preserva_periodo_entidades_e_nove_equacoes(self):
        p = Path(__file__).resolve().parents[1] / 'documentos-teste' / 'BLC_2025_19.10.2026.xlsx'
        if not p.exists(): self.skipTest('XLSX privado indisponível')
        a = analisar_balanco_excel(p.read_bytes(), p.name)
        self.assertEqual(a['ano'], 2025);self.assertEqual(len(a['entidades']), 308)
        entidade = next(e for e in a['entidades'] if e['designacao'] == 'SOUSEL')
        b = analisar_balanco_excel(p.read_bytes(), p.name, entidade['id'])
        self.assertTrue(b['preparado'], b['pendencias']);self.assertTrue(b['balanco']['coincide'])
        self.assertEqual(len(b['balanco']['verificacoes']), 9)


if __name__ == '__main__': unittest.main()
