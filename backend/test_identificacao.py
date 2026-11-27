"""Regressão das sugestões: páginas físicas, âmbito e ausência de adivinhação."""
import asyncio
import unittest
from pathlib import Path

from identificacao import identificar_documento, normalizar, avisos_nome_documento
from test_execucao import e_referencia_sousel, post

PASTA = Path(__file__).resolve().parents[1] / 'documentos-teste'


def pagina(n, texto):
    return {'pagina': n, 'texto': texto}


def resumo(tipo, data='31 de agosto de 2026', entidade='Freguesia de Sousel'):
    cab = f'{entidade}\nSituação Financeira – {data}\n'
    if tipo == 'receitas':
        return cab + 'Código\nDescrição\nPrevisto\nReceita Cobrada\nSaldo\n0100000000\nImpostos\n1,00\n1,00\nTotal das Receitas'
    if tipo == 'despesas':
        return cab + 'Código\nDescrição\nDotações\nDespesa Paga\nSaldo\n0100000000\nPessoal\n1,00\n1,00\nTotal das Despesas'
    return cab + 'Resultado da Execução Orçamental\nSaldo Ano Anterior\nReceitas\nDespesas\nSaldo de Execução Orçamental'


def mapa(tipo, final=False, data='31/08/2026', entidade='Freguesia de Sousel', classificacao='9999999999'):
    return f'{entidade}\nDemonstração de Execução Orçamental da {tipo} - NCP26\nAno: 2026\nClassificação Inicial: 0000000000 Final: {classificacao}\nData inicial:   /  /     Final: {data}\nRubrica\nDescrição\n' + ('Total\n'+'\n'.join(['0,00']*13) if final else '0100000000\nImpostos\n0,00') + '\n10-09-2026\nPágina 99 de 100'


class TestIdentificacao(unittest.TestCase):
    def test_nome_nao_substitui_data_documental_e_divergencia_e_sinalizada(self):
        idoc={'referencias':[{'tipo':'data_execucao','valor':'2024-09-30'}]}
        self.assertEqual(avisos_nome_documento('RF 2024 30092024.pdf',idoc),[])
        self.assertEqual(avisos_nome_documento('Documento.pdf',idoc),[])
        self.assertEqual(avisos_nome_documento('RF 2026 30092024.pdf',idoc)[0]['codigo'],'nome_periodo_divergente')
        self.assertEqual(idoc['referencias'][0]['valor'],'2024-09-30')
        self.assertTrue(avisos_nome_documento('RF 2024 31022024.pdf',idoc))

    def test_continuacao_narrativa_so_entre_receita_e_despesa_do_mesmo_ambito(self):
        prosa = 'Freguesia de Sousel\nSituação Financeira – 31 de agosto de 2026\nNo período em referência, a execução da receita atingiu 20%.\nNo que se refere às receitas correntes, confira o detalhe.'
        paginas = [pagina(7,resumo('receitas')),pagina(8,prosa),pagina(9,resumo('despesas')),pagina(10,resumo('saldo'))]
        self.assertEqual(identificar_documento(paginas)['secoes']['execucao_resumo'][0]['paginas'],[7,9,10])
        for texto in [prosa.replace('Sousel','Outra'),prosa.replace('31 de agosto','30 de setembro'),
                      prosa+'\nCódigo\n0100000000',prosa+'\nRubrica Montante\n01 Impostos 100,00',
                      prosa+'\n01 Impostos 100,00',prosa.replace('No período em referência','Conteúdo desconhecido')]:
            ps=[{**p} for p in paginas];ps[1]['texto']=texto
            self.assertEqual(identificar_documento(ps)['secoes']['execucao_resumo'],[])

    def test_proposta_municipal_nao_usa_datas_assinaturas_nem_legal(self):
        capa = 'APROVAÇÕES\nCâmara Municipal\nAssembleia Municipal\nANO FINANCEIRO 2027\nPROPOSTA\nORÇAMENTAL PARA\nO ANO 2027\nCâmara Municipal de Outro Município\nData: 2026.12.18'
        r = identificar_documento([pagina(1, capa)])
        self.assertEqual(r['tipos'], ['orcamento'])
        self.assertEqual([r['valor'] for r in r['referencias']], [2027])
        self.assertTrue(all(not cs for cs in r['secoes'].values()))

    def test_quadro_municipal_com_ano_explicito_sem_inferir_totais(self):
        quadro = 'Orçamento Municipal - Relatório | 2027\nQuadro 9 — Orçamento Receita\nRECEITA\nValor\n%\n01\nImpostos\n100\n04\nTaxas\n50\nTOTAL GERAL\n150'
        r = identificar_documento([pagina(21, quadro)])
        self.assertEqual(r['secoes']['orcamento_receitas'][0]['paginas'], [21])
        self.assertEqual(r['secoes']['orcamento_receitas'][0]['ano'], 2027)
        self.assertEqual(r['secoes']['orcamento_totais'], [])
        for texto in [quadro.replace('Orçamento Municipal - Relatório | 2027','Município de Outro'), quadro.replace('Orçamento Receita','Despesa por Orgânica'), quadro.replace('TOTAL GERAL','Total da categoria')]:
            self.assertEqual(identificar_documento([pagina(21,texto)])['secoes']['orcamento_receitas'], [])

    def test_paginas_deslocadas_e_capitulos_distintos_dos_mapas(self):
        r = identificar_documento([pagina(6, resumo('receitas')), pagina(7, resumo('despesas')), pagina(8, resumo('saldo')),
                                  pagina(12, mapa('Receita')), pagina(13, mapa('Receita', True)), pagina(17, mapa('Despesa', True))])
        s = r['secoes']
        self.assertEqual(s['execucao_resumo'][0]['paginas'], [6,7,8])
        self.assertEqual(s['execucao_receitas'][0]['paginas'], [6])
        self.assertEqual(s['execucao_mapa_receitas'][0]['paginas'], [12,13])
        self.assertEqual(s['execucao_mapa_despesas'][0]['paginas'], [17])
        self.assertEqual(r['referencias'][0]['valor'], '2026-08-31')
        self.assertEqual(r['tipos'], ['execucao'])

    def test_nao_junta_periodos_entidades_ou_paginas_intercaladas(self):
        for chave, valor in [('data', '30/09/2026'), ('entidade', 'Freguesia de Outra'), ('classificacao', '0699999999')]:
            with self.subTest(campo=chave):
                r = identificar_documento([pagina(4, mapa('Receita')), pagina(5, mapa('Receita', True, **{chave: valor}))])
                self.assertEqual([c['paginas'] for c in r['secoes']['execucao_mapa_receitas']], [[4],[5]])
        r = identificar_documento([pagina(3, resumo('receitas')), pagina(4, resumo('despesas', data='30 de setembro de 2026')), pagina(5, resumo('saldo'))])
        self.assertEqual(r['secoes']['execucao_resumo'], [])
        r = identificar_documento([pagina(4, mapa('Receita')), pagina(6, mapa('Receita', True))])
        self.assertEqual([c['paginas'] for c in r['secoes']['execucao_mapa_receitas']], [[4],[6]])

    def test_dois_mapas_consecutivos_nao_sao_fundidos(self):
        r = identificar_documento([pagina(10, mapa('Receita', True)), pagina(11, mapa('Receita', True))])
        self.assertEqual([c['paginas'] for c in r['secoes']['execucao_mapa_receitas']], [[10],[11]])

    def test_indice_tesouraria_data_impressao_e_pagina_sem_texto(self):
        r = identificar_documento([pagina(1, 'Índice\nDemonstração de Execução Orçamental da Receita - NCP26 ..... 10\n'),
                                  pagina(2, ''), pagina(3, 'Resumo Diário Tesouraria\nAcumulado de 01/01/2026 a 31/08/2026\n10-09-2026')])
        self.assertEqual(r['tipos'], [])
        self.assertEqual(r['referencias'], [])
        self.assertTrue(all(v == [] for v in r['secoes'].values()))
        self.assertEqual(r['paginas_sem_texto'], [2])
        # Sem data de capa válida, uma citação legal não se torna a referência.
        r = identificar_documento([pagina(1, 'Freguesia de Sousel\nINFORMAÇÃO DA SITUAÇÃO FINANCEIRA\n31 de fevereiro de 2026\nLei de 12 de setembro de 2013')])
        self.assertEqual(r['referencias'], [])

    def test_ano_das_categorias_so_no_separador_adjacente_correto(self):
        tabela = 'Análise Orçamento Inicial de Receita\nCódigo\nDescrição\nPrevisto\n0100000000\nReceita Fiscal\n0,00'
        r = identificar_documento([pagina(7, 'Orçamento Inicial de Receita 2027'), pagina(8, tabela)])
        self.assertEqual(r['secoes']['orcamento_receitas'][0]['ano'], 2027)
        self.assertEqual(r['secoes']['orcamento_receitas'][0]['evidencias'][1]['pagina'], 7)
        r = identificar_documento([pagina(7, 'Orçamento Inicial de Despesa 2027'), pagina(8, tabela)])
        self.assertIsNone(r['secoes']['orcamento_receitas'][0]['ano'])
        # A página anterior da lista não equivale à página física anterior.
        r = identificar_documento([pagina(6, 'Orçamento Inicial de Receita 2027'), pagina(8, tabela)])
        self.assertIsNone(r['secoes']['orcamento_receitas'][0]['ano'])

    @unittest.skipUnless(PASTA.exists(), 'PDFs privados não disponíveis')
    def test_dois_pdfs_reais_e_contrato_ler_pdf(self):
        encontrados = 0
        for caminho in PASTA.glob('*.pdf'):
            if not ((caminho.name.startswith('RF 31-08-2026') and e_referencia_sousel(caminho)) or normalizar(caminho.stem) == 'orc inicial'): continue
            encontrados += 1
            resposta = asyncio.run(post('/ler-pdf', files={'ficheiro': (caminho.name, caminho.read_bytes(), 'application/pdf')}))
            self.assertEqual(resposta.status_code, 200)
            documento = resposta.json(); r = documento['identificacao']; s = r['secoes']
            self.assertEqual(len(documento['paginas']), documento['total_paginas'])
            if caminho.name.startswith('RF'):
                esperadas = {'execucao_resumo': [2,3,4,5], 'execucao_receitas': [2], 'execucao_despesas': [4], 'execucao_mapa_receitas': [10,11,12,13], 'execucao_mapa_despesas': [15,16,17,18,19]}
                self.assertEqual(r['tipos'], ['execucao'])
            else:
                esperadas = {'orcamento_totais': [5], 'orcamento_receitas': [8], 'orcamento_despesas': [15]}
                self.assertEqual(r['tipos'], ['orcamento'])
                self.assertEqual(s['orcamento_receitas'][0]['ano'], 2026)
            for chave, ps in esperadas.items(): self.assertEqual([c['paginas'] for c in s[chave]], [ps])
            for c in [c for grupos in s.values() for c in grupos]:
                for f in c['evidencias']:
                    self.assertIn(' '.join(f['excerto'].split()), ' '.join(documento['paginas'][f['pagina']-1]['texto'].split()))
        if not encontrados: self.skipTest('PDFs privados de referência não disponíveis')


if __name__ == '__main__': unittest.main()
