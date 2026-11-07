import asyncio
import copy
import hashlib
import json
import unittest
from io import BytesIO
from pathlib import Path

import pymupdf
from fastapi import HTTPException
from pptx import Presentation

from identificacao import identificar_documento, normalizar
from leitura_pdf import CACHE, ler_documento
from orcamento_automatico import analisar_orcamento, conferir_revisao
from orcamento_automatico_ppt import construir_apresentacao
from test_execucao import post


def documento(grafico=False, comparacao=False):
    paginas=[]
    for n,tipo,codigos in [(1,'Receita',['01','04']),(2,'Despesa',['01','02'])]:
        t=f'Município de Exemplo\nOrçamento Municipal - Relatório | 2027\nQuadro {n} — Orçamento {tipo}\n{tipo.upper()}\nValor %\n{codigos[0]} Capítulo principal 100,00 66,67%\n{codigos[1]} Outro capítulo 50,00 33,33%\nTOTAL GERAL 150,00 100%'
        paginas.append({'pagina':n,'texto':t,'metodo_leitura':'texto'})
    if grafico:paginas.append({'pagina':3,'texto':'Orçamento Municipal - Relatório | 2027\nGráfico 1 - Despesa 2026 vs. 2027\nDespesa Corrente | Despesa Capital\n| E 2027 100 | 40','metodo_leitura':'texto'})
    if comparacao:paginas.append({'pagina':len(paginas)+1,'texto':'Variação dos valores do Orçamento Inicial\nAno de 2026: 140,00 €\nAno de 2027: 150,00 €','metodo_leitura':'texto'})
    return atualizar({'ficheiro':'exemplo.pdf','pdf_sha256':'a'*64,'total_paginas':len(paginas),'paginas':paginas})


def atualizar(d):
    d['identificacao']=identificar_documento(d['paginas'])
    return d


def pdf(d):
    with pymupdf.open() as p:
        for pagina in d['paginas']:p.new_page().insert_text((30,40),pagina['texto'].replace('—','-'),fontsize=11)
        return p.tobytes()


class TestOrcamentoAutomatico(unittest.TestCase):
    def setUp(self):CACHE.clear()

    def test_quadros_fontes_e_somas_sem_inventar_comparacao(self):
        d=documento();a=analisar_orcamento(d)
        self.assertTrue(a['preparado'],a['pendencias'])
        self.assertIsNone(a['comparacao'])
        self.assertEqual(a['ano'],2027)
        for tipo,g in a['grupos'].items():
            self.assertEqual(g['total']['valor'],'150,00')
            self.assertEqual(len(g['rubricas']),2)
            for r in [g['total'],*g['rubricas']]:self.assertIn(r['fonte']['excerto'],d['paginas'][r['fonte']['pagina']-1]['texto'])
        self.assertTrue(all(not x['bloqueia'] for x in a['alertas']))

    def test_erros_em_capitulos_percentagens_zeros_e_anos_nao_desaparecem(self):
        alteracoes=[('04 Outro capítulo 50,00 33,33%','01 Outro capítulo 50,00 33,33%'),
                    ('04 Outro capítulo 50,00 33,33%','04 Outro capítulo 40,00 33,33%'),
                    ('66,67%','66,60%'),
                    ('TOTAL GERAL','0I Capítulo ilegível 0,00 0%\nTOTAL GERAL')]
        for origem,destino in alteracoes:
            d=documento();d['paginas'][0]['texto']=d['paginas'][0]['texto'].replace(origem,destino)
            self.assertFalse(analisar_orcamento(atualizar(d))['preparado'])
        d=documento();d['paginas'][1]['texto']=d['paginas'][1]['texto'].replace('2027','2028')
        self.assertFalse(analisar_orcamento(atualizar(d))['preparado'])

    def test_espacos_ocr_nao_alteram_digitos_e_fonte_literal_e_preservada(self):
        d=documento();d['paginas'][0]['texto']=d['paginas'][0]['texto'].replace('100,00 66','1 00,00 66');d['paginas'][0]['metodo_leitura']='ocr'
        a=analisar_orcamento(atualizar(d))
        self.assertTrue(a['preparado'],a['pendencias'])
        self.assertEqual(a['grupos']['receitas']['rubricas'][0]['valor'],'100,00')
        self.assertIn('1 00,00',a['grupos']['receitas']['rubricas'][0]['fonte']['excerto'])

    def test_comparacao_explicita_e_divergencia_exigem_decisao_diferente(self):
        a=analisar_orcamento(documento(comparacao=True))
        self.assertEqual(a['comparacao']['diferenca'],'10,00')
        self.assertEqual(a['comparacao']['variacao'],'7,14')
        a=analisar_orcamento(documento(grafico=True,comparacao=True))
        self.assertIsNone(a['comparacao'])
        codigos=[x['codigo'] for x in a['alertas'] if x['bloqueia']]
        self.assertTrue(codigos)
        for confirmado,decisoes,assinatura in [(False,codigos,a['assinatura']),(True,[],a['assinatura']),(True,[{}],a['assinatura']),(True,codigos,'b'*64)]:
            with self.assertRaises(HTTPException):conferir_revisao(a,assinatura,confirmado,decisoes)
        conferir_revisao(a,a['assinatura'],True,codigos)

    def test_comparacoes_incompativeis_e_entidade_no_rodape_nao_sao_ignoradas(self):
        d=documento(comparacao=True)
        d['paginas'].append({'pagina':4,'texto':d['paginas'][2]['texto'].replace('140,00','130,00'),'metodo_leitura':'texto'})
        a=analisar_orcamento(atualizar(d))
        self.assertIsNone(a['comparacao'])
        self.assertTrue(any(x['codigo']=='comparacoes_incompativeis' and x['bloqueia'] for x in a['alertas']))
        d=documento();d['paginas'][1]['texto']+='\nMunicípio de Outro Página 19'
        self.assertFalse(analisar_orcamento(atualizar(d))['preparado'])

    def test_sintese_com_total_diferente_bloqueia_mesmo_com_capitulos_certos(self):
        d=documento();d['paginas'].append({'pagina':3,'texto':'Análise Orçamento Inicial 2027\nReceitas\nMontante\nDespesas\nMontante\nTotal\n140,00\nTotal\n150,00','metodo_leitura':'texto'})
        a=analisar_orcamento(atualizar(d))
        self.assertFalse(a['preparado'])
        self.assertTrue(any('síntese' in p for p in a['pendencias']))

    def test_exportacao_rele_pdf_nao_confia_em_montantes_enviados(self):
        b=pdf(documento());args={'ficheiro':('exemplo.pdf',b,'application/pdf')}
        r=asyncio.run(post('/preparar-orcamento-automatico',files=args));self.assertEqual(r.status_code,200)
        a=r.json();self.assertTrue(a['preparado'],a['pendencias'])
        revisao={'assinatura':a['assinatura'],'confirmado':True,'decisoes':[],'animacoes':False,'analise_falsificada':{'total':'999,00'}}
        r=asyncio.run(post('/gerar-orcamento-automatico',files=args,data={'revisao':json.dumps(revisao)}))
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        p=Presentation(BytesIO(r.content));textos='\n'.join(s.text for sl in p.slides for s in sl.shapes if s.has_text_frame)
        self.assertIn('150,00 €',textos);self.assertNotIn('999,00',textos)
        self.assertEqual(len(p.slides),5)
        self.assertEqual(sum(sh.has_chart for sl in p.slides for sh in sl.shapes),2)
        self.assertEqual(sum(sh.has_table for sl in p.slides for sh in sl.shapes),2)
        self.assertFalse(any(sl._element.xpath('./p:timing') for sl in p.slides))
        revisao['confirmado']=False
        self.assertEqual(asyncio.run(post('/gerar-orcamento-automatico',files=args,data={'revisao':json.dumps(revisao)})).status_code,400)

    def test_exportacao_com_dois_alertas_exige_ambas_as_decisoes_e_confirmacao(self):
        d=documento(grafico=True)
        d['paginas'].append({**d['paginas'][2],'pagina':4})
        b=pdf(d);args={'ficheiro':('exemplo.pdf',b,'application/pdf')}
        a=asyncio.run(post('/preparar-orcamento-automatico',files=args)).json()
        codigos=[x['codigo'] for x in a['alertas'] if x['bloqueia']]
        self.assertEqual(len(codigos),2);self.assertIsNone(a['comparacao'])
        revisao={'assinatura':a['assinatura'],'confirmado':True,'decisoes':[],'animacoes':False}
        for decisoes in ([],codigos[:1],codigos[1:]):
            revisao['decisoes']=decisoes
            r=asyncio.run(post('/gerar-orcamento-automatico',files=args,data={'revisao':json.dumps(revisao)}))
            self.assertEqual(r.status_code,400)
        revisao['decisoes']=codigos;revisao['confirmado']=False
        self.assertEqual(asyncio.run(post('/gerar-orcamento-automatico',files=args,data={'revisao':json.dumps(revisao)})).status_code,400)
        revisao['confirmado']=True
        r=asyncio.run(post('/gerar-orcamento-automatico',files=args,data={'revisao':json.dumps(revisao)}))
        self.assertEqual(r.status_code,200,r.text[:200] if r.status_code!=200 else '')
        prs=Presentation(BytesIO(r.content));self.assertEqual(len(prs.slides),5)
        notas='\n'.join(sl.notes_slide.notes_text_frame.text for sl in prs.slides)
        self.assertIn('Página 3:',notas);self.assertIn('Página 4:',notas)

    def test_apresentacao_comparacao_geometria_e_paginacao(self):
        a=analisar_orcamento(documento(comparacao=True));p=Presentation(BytesIO(construir_apresentacao(a,True)))
        self.assertEqual(len(p.slides),6)
        self.assertEqual(sum(sh.has_chart for sl in p.slides for sh in sl.shapes),3)
        for sl in p.slides:
            self.assertTrue(sl._element.xpath('./p:timing'))
            for sh in sl.shapes:
                self.assertGreaterEqual(sh.left,0);self.assertGreaterEqual(sh.top,0)
                self.assertLessEqual(sh.left+sh.width,p.slide_width+20)
                self.assertLessEqual(sh.top+sh.height,p.slide_height+20)
        for g in a['grupos'].values():g['rubricas']=[{**g['rubricas'][0],'codigo':str(i).zfill(2),'designacao':'Descrição longa para verificar a preservação dos capítulos na tabela e a paginação sem cortar o conteúdo'} for i in range(1,21)]
        p=Presentation(BytesIO(construir_apresentacao(a,False)))
        self.assertGreater(len(p.slides),6)
        self.assertEqual(sum(len(sh.table.rows)-1 for sl in p.slides for sh in sl.shapes if sh.has_table),40)

    def test_quinta_do_conde_real_mantem_valores_comparacao_e_fontes(self):
        pasta=Path(__file__).resolve().parents[1]/'documentos-teste'
        # O corpus inclui agora vários Orçamentos Iniciais; selecionar a
        # referência deste teste sem depender da ordem do sistema de ficheiros.
        f=next((p for p in pasta.glob('*.pdf') if normalizar(p.stem)=='orc inicial'),None)
        if not f:self.skipTest('PDF privado indisponível')
        a=analisar_orcamento(ler_documento(f.read_bytes(),f.name))
        self.assertTrue(a['preparado'],a['pendencias'])
        self.assertEqual(a['grupos']['receitas']['total']['valor'],'865 944,77')
        self.assertEqual(a['grupos']['despesas']['rubricas'][0]['valor'],'624 422,81')
        self.assertEqual(a['comparacao']['anterior'],'858 922,86')
        self.assertEqual(a['comparacao']['variacao'],'0,82')


if __name__=='__main__':unittest.main()
