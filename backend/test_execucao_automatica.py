import asyncio
import copy
import json
import unittest
import textwrap
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pymupdf
from pptx import Presentation

from execucao_automatica import analisar_execucao, aplicar_edicao, ler_tabela
from execucao_mapas import RECEITA_HEADER, DESPESA_HEADER
from identificacao import identificar_documento
from leitura_pdf import CACHE, ler_documento
from main import app, converter_montante, formatar_decimal
from test_execucao import e_referencia_sousel, post

VALIDAR=next(r.endpoint for r in app.routes if r.path=='/validar-execucao')


def analisar(d):return analisar_execucao(d,converter_montante,formatar_decimal,VALIDAR)
def fmt(v):return formatar_decimal(Decimal(v))


def edicao(a):
    return {'campos':copy.deepcopy(a['resumo']['dados']['campos']), **{
        t:{r['codigo']:{k:copy.deepcopy(r[k]) for k in ('previsto','executado','fonte')} for r in a['categorias'][t]['rubricas']}
        for t in ('receitas','despesas')}}


def documento(mapas=False,pago='500',mapa_pago=None,deslocamento=0):
    cab='Freguesia de Exemplo\nSituação Financeira - 31 de agosto de 2027\n'
    rh='Código\nDescrição\nPrevisto\nReceita Cobrada\nSaldo\nGrau de Execução % Receita Total\n'
    dh='Código\nDescrição\nDotações\nDespesa Paga\nSaldo\nGrau de Execução % Depesa Total\n'
    p1=cab+rh+'0100000000\nImpostos\n1 000,00\n600,00\n400,00\n60,00%\n85,71%\n0500000000\nRendimentos\n0,00\n0,00\n0,00\n0,00%\n0,00%\nTotal das Receitas (-saldo)\n1 000,00\n600,00\n400,00\n60,00%\n100%\n1600000000\nSaldo da gerência anterior\n100,00\n100,00\n0,00\n100%'
    p2=cab+rh+'Total das Receitas\n1 100,00\n700,00\n400,00\n63,64%\n100%'
    p3=cab+dh+f'0100000000\nPessoal\n1 100,00\n{fmt(pago)}\n{fmt(Decimal(1100)-Decimal(pago))}\n{fmt(Decimal(pago)/11)}%\n100%\n0200000000\nServiços\n0,00\n0,00\n0,00\n0,00%\n0,00%\nTotal das Despesas\n1 100,00\n{fmt(pago)}\n{fmt(Decimal(1100)-Decimal(pago))}\n{fmt(Decimal(pago)/11)}%\n100%'
    p4=cab+f'Resultado da Execução Orçamental\nExecução Orçamental\nEuros\nSaldo Ano Anterior (1)\n100,00\nReceitas (2)\n600,00\nDespesas (3)\n{fmt(pago)}\nSaldo de Execução Orçamental (1)+(2)-(3)\n{fmt(Decimal(700)-Decimal(pago))}'
    textos=['Capa']*deslocamento+[p1,p2,p3,p4]
    if mapas:
        for tipo in ['receitas','despesas']:
            nome,header=('Receita',RECEITA_HEADER) if tipo=='receitas' else ('Despesa',DESPESA_HEADER)
            t=f'Freguesia de Exemplo\nDemonstração de Execução Orçamental da {nome} - NCP26\nAno: 2027\nClassificação Inicial: 0000000000 Final: 9999999999\nData inicial:   /  /     Final: 31/08/2027\n{header}\n'
            if tipo=='receitas':
                t+='1600000000\nSaldo da gerência anterior\n'+'\n'.join(fmt(v) for v in [100,0,100,0,100,0,0,0,100,100,0,0,100])+'\n'
                vs=[1100,0,700,0,700,0,0,0,700,700,0,0,Decimal('63.64')]
            else:
                mp=Decimal(mapa_pago if mapa_pago is not None else pago)
                vs=[0,1100,0,0,mp,mp,0,mp,mp,0,0,0,mp/11]
            textos.append(t+'Total\n'+'\n'.join(fmt(v) for v in vs))
    paginas=[{'pagina':i+1,'texto':t,'metodo_leitura':'texto'} for i,t in enumerate(textos)]
    return atualizar({'ficheiro':'execucao.pdf','pdf_sha256':'a'*64,'paginas':paginas,'total_paginas':len(paginas)})


def atualizar(d):d['identificacao']=identificar_documento(d['paginas']);return d
def pdf(d):
    with pymupdf.open() as p:
        for pg in d['paginas']:
            t='\n'.join(textwrap.fill(l,width=120,break_long_words=False,break_on_hyphens=False) for l in pg['texto'].replace('—','-').splitlines())
            p.new_page(width=1500,height=1600).insert_text((20,30),t,fontsize=10)
        return p.tobytes()


class TestExecucaoAutomatica(unittest.TestCase):
    def setUp(self):CACHE.clear()

    def test_valores_fontes_saldo_anterior_e_paginas_sem_posicoes_fixas(self):
        d=documento(deslocamento=3);a=analisar(d)
        self.assertTrue(a['preparado'],a['pendencias'])
        self.assertEqual(a['resumo']['paginas'],[4,5,6,7])
        campos=a['resumo']['dados']['campos']
        self.assertEqual(campos['receita_cobrada']['valor'],'600,00')
        self.assertEqual(campos['receita_cobrada_com_saldo']['valor'],'700,00')
        self.assertEqual(campos['saldo_anterior']['valor'],'100,00')
        self.assertEqual(a['categorias']['receitas']['codigos_fonte'],['01','05'])
        self.assertNotIn('16',a['categorias']['receitas']['codigos_fonte'])
        self.assertEqual(a['categorias']['receitas']['rubricas'][1]['executado'],'0,00')
        for c in campos.values():self.assertIn(' '.join(c['fonte']['excerto'].split()),' '.join(d['paginas'][c['fonte']['pagina']-1]['texto'].split()))
        self.assertIsNone(a['conferencia_mapas'])
        self.assertEqual(a['alertas'][0]['codigo'],'sem_mapas')

    def test_periodos_colunas_codigos_e_montantes_incompletos_bloqueiam(self):
        casos=[(0,'0,00\n0,00\n0,00\n0,00%','0,00\n0,00\n0,00%'),
               (0,'0500000000','0100000000'),(0,'0500000000','O500000000'),
               (0,'60,00%','61,00%'),(1,'2027','2028'),(2,'Freguesia de Exemplo','Freguesia de Outra'),
               (0,'Impostos\n1 000,00','Impostos\n500,00\n1 000,00'),
               (3,'Receitas (2)\n600,00','Receitas (2)\n601,00')]
        for n,origem,destino in casos:
            d=documento();d['paginas'][n]['texto']=d['paginas'][n]['texto'].replace(origem,destino)
            self.assertFalse(analisar(atualizar(d))['preparado'],(n,origem))

    def test_mapas_sao_conferidos_e_uma_diferenca_nao_e_omitida(self):
        a=analisar(documento(mapas=True));self.assertTrue(a['preparado'],a['pendencias'])
        self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])
        a=analisar(documento(mapas=True,mapa_pago='501'))
        self.assertFalse(a['preparado'])
        self.assertIsNotNone(a['conferencia_mapas'])
        self.assertFalse(a['conferencia_mapas']['resultado']['coincide'])
        d=documento(mapas=True);d['paginas'].pop();d['total_paginas']-=1
        self.assertFalse(analisar(atualizar(d))['preparado'])

    def test_saldo_negativo_e_sinal_positivo_explicito_preservam_fontes(self):
        d=documento(pago='900');a=analisar(d)
        self.assertTrue(a['preparado'],a['pendencias'])
        self.assertEqual(a['resumo']['dados']['campos']['saldo_execucao']['valor'],'-200,00')
        d=documento();d['paginas'][3]['texto']=d['paginas'][3]['texto'].replace('\n200,00','\n+200,00')
        a=analisar(atualizar(d));self.assertTrue(a['preparado'],a['pendencias'])
        self.assertIn('+200,00',a['resumo']['dados']['campos']['saldo_execucao']['fonte']['excerto'])

    def test_linha_ocr_inline_e_igual_a_linha_nativa(self):
        pg={'pagina':4,'texto':'Freguesia de Exemplo\nCódigo Descrição Previsto Receita Cobrada Saldo Grau de Execução % Receita Total\n0100000000 Impostos 1 000,00 600,00 400,00 60,00% 85,71%\nTotal das Receitas (-saldo) 1 000,00 600,00 400,00 60,00% 100%'}
        rs=ler_tabela(pg,'receitas',converter_montante,formatar_decimal)
        self.assertEqual(rs[0]['executado'],'600,00')
        self.assertEqual(rs[1]['total'],'sem_saldo')

    def test_exportacao_recalcula_origem_confirmacao_e_assinatura(self):
        b=pdf(documento(mapas=True));args={'ficheiro':('execucao.pdf',b,'application/pdf')}
        r=asyncio.run(post('/preparar-execucao-automatica',files=args));self.assertEqual(r.status_code,200)
        a=r.json();self.assertTrue(a['preparado'],a['pendencias'])
        p={'assinatura':a['assinatura'],'confirmado':False,'decisoes':[],'animacoes':False}
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,400)
        p['confirmado']=True;p['dados_falsificados']={'saldo_anterior':'999,00'}
        r=asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)}));self.assertEqual(r.status_code,200)
        prs=Presentation(BytesIO(r.content));self.assertEqual(len(prs.slides),6)
        textos='\n'.join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
        self.assertNotIn('999,00',textos);self.assertIn('100,00',textos)
        self.assertIn('Totais dos mapas conferidos',textos)
        p['assinatura']='b'*64
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,409)

    def test_sousel_real_reproduz_resumo_capitulos_e_bases_das_taxas(self):
        f=next((p for p in (Path(__file__).resolve().parents[1]/'documentos-teste').glob('*.pdf') if p.name.startswith('RF 31-08-2026') and e_referencia_sousel(p)),None)
        if not f:self.skipTest('PDF privado indisponível')
        a=analisar(ler_documento(f.read_bytes(),f.name));self.assertTrue(a['preparado'],a['pendencias'])
        self.assertEqual(a['resumo']['dados']['campos']['saldo_execucao']['valor'],'96 015,36')
        self.assertEqual(len(a['categorias']['receitas']['rubricas']),8)
        self.assertEqual(len(a['categorias']['despesas']['rubricas']),5)
        taxas=a['conferencia_mapas']['resultado']['taxas'];despesa=taxas[1]
        self.assertEqual(despesa['publicada'],'40,79');self.assertEqual(despesa['calculada_total'],'41,06')
        self.assertTrue(despesa['confere_corrente']);self.assertFalse(despesa['confere_total'])

    def test_edicao_com_retificacao_literal_e_exportada_sem_repor_extracao(self):
        d=documento()
        fonte='Retificação das dotações da despesa e do capítulo Pessoal\n1 200,00\n500,00'
        d['paginas'][2]['texto']+='\n'+fonte
        b=pdf(atualizar(d));args={'ficheiro':('execucao.pdf',b,'application/pdf')}
        a=asyncio.run(post('/preparar-execucao-automatica',files=args)).json()
        self.assertTrue(a['preparado'],a['pendencias'])
        e=edicao(a)
        e['campos']['dotacoes_despesa']={'valor':'1200,00','fonte':{'pagina':3,'excerto':fonte}}
        e['despesas']['0100000000'].update(previsto='1.200,00',fonte={'pagina':3,'excerto':fonte})
        p={'assinatura_origem':a['assinatura'],'edicao':e}
        r=asyncio.run(post('/validar-execucao-automatica',files=args,data={'revisao':json.dumps(p)}))
        self.assertEqual(r.status_code,200,r.text)
        v=r.json();self.assertTrue(v['preparado'],v['pendencias'])
        self.assertEqual(v['resumo']['dados']['campos']['dotacoes_despesa']['valor'],'1 200,00')
        self.assertIn('Dotações da despesa',v['alteracoes'])
        self.assertNotEqual(v['assinatura'],a['assinatura'])
        p.update(assinatura=v['assinatura'],confirmado=False,decisoes=[],animacoes=False)
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,400)
        p['confirmado']=True
        r=asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)}))
        self.assertEqual(r.status_code,200,r.text[:100] if r.status_code!=200 else '')
        prs=Presentation(BytesIO(r.content))
        textos='\n'.join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
        self.assertIn('1 200,00',textos)
        self.assertTrue(any('Revisão manual no painel automático' in sl.notes_slide.notes_text_frame.text for sl in prs.slides))
        p['edicao']['campos']['dotacoes_despesa']['fonte']['excerto']='Retificação das dotações da despesa e do capítulo Pessoal\n1 200,00'
        self.assertEqual(asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,409)
        p['edicao']['campos']['dotacoes_despesa']['valor']='1 100,00'
        self.assertNotEqual(asyncio.run(post('/gerar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,200)
        p['assinatura_origem']='b'*64
        self.assertEqual(asyncio.run(post('/validar-execucao-automatica',files=args,data={'revisao':json.dumps(p)})).status_code,409)

    def test_edicao_nao_aceita_montantes_fontes_metadados_ou_codigos_inventados(self):
        d=documento();a=analisar(d)
        for caso in ('montante','excerto','pagina','codigo','campo','metadados','formato','capitulo','limite','negativo'):
            e=edicao(a)
            if caso=='montante':e['campos']['receita_cobrada']['valor']='601,00'
            if caso=='excerto':e['campos']['receita_cobrada']['fonte']['excerto']='Receita cobrada 600,00 inventada'
            if caso=='pagina':e['campos']['receita_cobrada']['fonte']['pagina']=999
            if caso=='codigo':del e['receitas']['0500000000']
            if caso=='campo':del e['campos']['saldo_anterior']
            if caso=='metadados':e['data_referencia']='2028-01-01'
            if caso=='formato':e['campos']['receita_cobrada']['valor']='600.00'
            if caso=='capitulo':e['receitas']['0100000000']['previsto']='999,00'
            if caso=='limite':e['campos']['receita_cobrada']['valor']='9'*30
            if caso=='negativo':e['campos']['receita_cobrada']['valor']='-600,00'
            with self.subTest(caso=caso),self.assertRaises(Exception) as ctx:
                aplicar_edicao(d,a,e,converter_montante,formatar_decimal,VALIDAR)
            self.assertIn(ctx.exception.status_code,(400,422))

    def test_edicao_volta_a_conferir_somas_saldo_e_mapas_sem_aceitar_provas(self):
        d=documento(mapas=True);a=analisar(d);e=edicao(a)
        v=aplicar_edicao(d,a,e,converter_montante,formatar_decimal,VALIDAR)
        self.assertTrue(v['preparado']);self.assertTrue(v['conferencia_mapas']['resultado']['coincide'])
        self.assertEqual(a['assinatura'],v['assinatura_origem'])
        e['campos']['dotacoes_despesa']['valor']='500,00'
        e['despesas']['0100000000']['previsto']='500,00'
        v=aplicar_edicao(d,a,e,converter_montante,formatar_decimal,VALIDAR)
        self.assertTrue(v['categorias']['despesas']['verificacao']['coincide'])
        self.assertFalse(v['preparado']);self.assertFalse(v['conferencia_mapas']['resultado']['coincide'])
        self.assertTrue(a['conferencia_mapas']['resultado']['coincide'])
        e=edicao(a);e['campos']['receita_cobrada']['valor']='400,00'
        v=aplicar_edicao(d,a,e,converter_montante,formatar_decimal,VALIDAR)
        self.assertFalse(v['validacao']['coincide']);self.assertFalse(v['categorias']['receitas']['verificacao']['coincide'])
        self.assertFalse(v['preparado'])


if __name__=='__main__':unittest.main()
