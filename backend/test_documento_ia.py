"""Percurso único com um Ollama simulado (respostas ideais tiradas da leitura por regras)."""
import json
import os
import tempfile
import unittest
from datetime import date
from decimal import Decimal as D
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
import pymupdf
from fastapi.testclient import TestClient
from pptx import Presentation

import formulas
import ia_local
import ia_local_simulada
import regras_base
from main import app

PASTA = Path(__file__).resolve().parents[1] / 'documentos-teste'
EXECUCAO, ORCAMENTO, EXCEL = 'RF 24102025.pdf', 'Orcamento Inicial 2024.pdf', 'BLC_2025_19.10.2026.xlsx'


def pdf_sintetico(linhas):
    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.insert_text((50, 60), '\n'.join(linhas), fontsize=10)
    return doc.tobytes()


class Base(unittest.TestCase):
    def setUp(self):
        self.cache = tempfile.TemporaryDirectory()
        self.addCleanup(self.cache.cleanup)
        self.historico = tempfile.TemporaryDirectory()
        self.addCleanup(self.historico.cleanup)
        e = patch.dict(os.environ, {'CONTASCLARAS_CACHE_IA_LOCAL': self.cache.name, 'CONTASCLARAS_HISTORICO': self.historico.name})
        e.start(); self.addCleanup(e.stop)
        self.sim = ia_local_simulada.OllamaSimulado()
        p = patch.object(ia_local, '_enviar', self.sim)
        p.start(); self.addCleanup(p.stop)
        self.c = TestClient(app)

    def ficheiro(self, nome, conteudo=None):
        return {'ficheiro': (nome, conteudo if conteudo is not None else (PASTA / nome).read_bytes())}

    def ler(self, nome, conteudo=None, entidade=None):
        r = self.c.post('/documento-ia/ler', files=self.ficheiro(nome, conteudo), data={'entidade': entidade} if entidade else {})
        self.assertEqual(r.status_code, 200)
        return [json.loads(l) for l in r.text.splitlines() if l.strip()]

    def revisao(self, a, **extra):
        valores = [{'id': v['id'], 'rotulo': v['rotulo'], 'valor': v['valor'], 'unidade': v['unidade'], 'grupo': v['grupo'],
                    'pagina': v['fonte']['pagina'], 'excerto': v['fonte']['excerto']} for v in a['valores']]
        return {'assinatura_origem': a.get('assinatura_origem', a['assinatura']), 'data_submissao': a['data_submissao'],
                'entidade': a.get('entidade_escolhida'), 'valores': valores, **extra}


class TestFormulasERegras(unittest.TestCase):
    def test_formulas(self):
        v = {'a': D('10.00'), 'b': D('5.50'), 'c': D('4.50')}
        self.assertEqual(formulas.verificar('a - b = c', v, {})['estado'], 'coincide')
        self.assertEqual(formulas.verificar('soma(g) = a', v, {'g': [D('6'), D('4')]})['estado'], 'coincide')
        self.assertEqual(formulas.verificar('a = b', v, {})['estado'], 'difere')
        self.assertEqual(formulas.verificar('x = a', v, {})['estado'], 'nao_aplicavel')
        self.assertEqual(formulas.verificar('__import__("os") = a', v, {})['estado'], 'invalida')
        self.assertIsNone(formulas.calcular_indicador('a / (b - b)', v, {}))
        self.assertEqual(formulas.ids_da_formula('soma(grupo_x) + a = b'), (['a', 'b'], ['grupo_x']))

    def test_regras_em_vigor_na_data_de_submissao(self):
        r = regras_base.regra('execucao_orcamental')
        diplomas = lambda d: ' '.join(x.diploma for x in regras_base.em_vigor(r, d))
        self.assertIn('42/2026', diplomas(date(2026, 12, 10)))
        self.assertNotIn('42/2026', diplomas(date(2027, 1, 1)))
        self.assertIn('generico', regras_base.todas())
        self.assertEqual(regras_base.regra('inexistente').id, 'generico')
        texto = regras_base.texto_para_ia(r, date(2026, 12, 10))
        self.assertIn('receita_cobrada', texto)
        self.assertIn('10/12/2026', texto)


@unittest.skipUnless((PASTA / EXECUCAO).exists() and (PASTA / ORCAMENTO).exists(), 'documentos de teste privados indisponíveis')
class TestDocumentosPdf(Base):
    def test_execucao_identificada_extraida_e_conferida(self):
        eventos = self.ler(EXECUCAO)
        fases = [e['fase'] for e in eventos if e['tipo'] == 'progresso']
        self.assertEqual(fases[-1], 'conferencia')
        self.assertLess(fases.index('identificacao'), fases.index('extracao'))
        self.assertGreaterEqual(fases.count('extracao'), 3)  # principal, complementar e restantes páginas
        a = eventos[-1]['analise']
        self.assertEqual(a['identificacao']['regra_id'], 'execucao_orcamental')
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 5)
        indicadores = {i['id']: i for i in a['indicadores']}
        self.assertLessEqual({'tempo_decorrido', 'taxa_execucao_receita', 'ritmo_receita', 'saldo_periodo', 'peso_transferencias',
                              'saldo_corrente', 'execucao_investimento'}, set(indicadores))
        self.assertEqual(indicadores['tempo_decorrido']['valor'], '81,37')  # 24 de outubro de 2025
        self.assertIn(indicadores['ritmo_receita']['leitura'], ('abaixo do ritmo do ano', 'em linha com o tempo decorrido do ano', 'acima do ritmo do ano'))
        tipos = {x['id']: x['valor'] for x in a['agregados']}
        self.assertEqual(tipos['transferencias_cobradas'], '158 667,34')  # capítulos 06 (152 517,34) e 10 (6 150,00)
        self.assertTrue(all(v['estado'] == 'conferido' for v in a['valores']))
        self.assertGreaterEqual(a['uso_ia']['novas'], 4)  # identificação, extração principal, complementar e restantes páginas
        self.assertEqual(a['paginas_lidas'], [{'pagina': p['pagina'], 'titulo': p['titulo']} for p in a['paginas_lidas']])
        self.assertNotIn('paginas_omitidas', [x['codigo'] for x in a['alertas']])
        de_novo = self.ler(EXECUCAO)[-1]['analise']
        self.assertEqual(de_novo['uso_ia']['novas'], 0)  # mesmas respostas, vindas da cache
        self.assertEqual(de_novo['assinatura'], a['assinatura'])
        self.assertEqual(len(self.sim.pedidos), a['uso_ia']['chamadas'])

    def test_orcamento_com_equilibrio_e_variacao(self):
        a = self.ler(ORCAMENTO)[-1]['analise']
        self.assertEqual(a['identificacao']['regra_id'], 'orcamento_inicial')
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertIn('Receita total prevista = despesa total prevista', a['verificacoes'][0]['descricao'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 3)
        self.assertEqual(a['indicadores'][0]['id'], 'variacao_orcamento')

    def test_valor_errado_fica_por_corrigir_e_revisao_confere_na_fonte(self):
        self.sim.erro = True
        a = self.ler(EXECUCAO)[-1]['analise']
        self.assertFalse(a['preparado'])
        self.assertIn('1 111,11', a['pendencias'][0])
        correto = ia_local_simulada.OllamaSimulado()  # sem erro, para obter o valor certo
        correto.identificacao(EXECUCAO)
        certo = correto.extracao(self.sim.pedidos[-1]['messages'][-1]['content'], '')['valores'][1]['valor']
        rev = self.revisao(a)
        rev['valores'][1]['valor'] = certo
        b = self.c.post('/documento-ia/rever', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(rev)}).json()
        self.assertTrue(b['preparado'], b['pendencias'])
        self.assertEqual(b['alteracoes'], ['corrigido: ' + rev['valores'][1]['rotulo']])
        rev['valores'][1]['valor'] = '1 234,56'
        c = self.c.post('/documento-ia/rever', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(rev)}).json()
        self.assertFalse(c['preparado'])

    def test_analise_e_apresentacao(self):
        a = self.ler(EXECUCAO)[-1]['analise']
        rev = self.revisao(a, assinatura=a['assinatura'])
        t = self.c.post('/documento-ia/analise', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(rev)}).json()
        self.assertEqual(t['numeros_nao_conferidos'], [])
        self.assertEqual(set(t['secoes']), {'receita', 'despesa', 'execucao', 'saldo', 'investimento', 'comparacao', 'conclusao'})
        exportar = {**rev, 'confirmado': False, 'analise': {'titulo': t['titulo'], 'pontos': t['pontos'], 'secoes': t['secoes']}}
        r = self.c.post('/documento-ia/apresentacao', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(exportar)})
        self.assertEqual(r.status_code, 400)
        exportar['confirmado'] = True
        exportar['analise']['pontos'].append('Um valor de 123 456,78 € que não consta.')
        r = self.c.post('/documento-ia/apresentacao', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(exportar)})
        self.assertEqual(r.status_code, 400)
        self.assertIn('123 456,78', r.json()['detail'])
        exportar['analise']['numeros_confirmados'] = True
        r = self.c.post('/documento-ia/apresentacao', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(exportar)})
        self.assertEqual(r.status_code, 200, r.text[:300])
        titulos = [next((s.text_frame.text for s in sl.shapes if s.has_text_frame and s.text_frame.text.strip()), '') for sl in Presentation(BytesIO(r.content)).slides]
        self.assertEqual(titulos[0], 'Informação da situação financeira')
        for esperado in ('Síntese dos valores', 'De onde vem a receita', 'Em que se aplica a despesa', 'Execução do orçamento', 'Saldo e tesouraria',
                         'Investimento', 'Em conclusão', 'Anexos', 'Valores principais', 'Indicadores calculados', 'Receita e despesa por tipo',
                         'Receita por capítulo', 'Despesa por agrupamento', 'Contas conferidas', 'Fontes, regras e limites'):
            self.assertTrue(any(x.startswith(esperado) for x in titulos), (esperado, titulos))
        self.assertEqual(len(list(Path(self.historico.name).rglob('*.json'))), 1)  # leitura guardada no histórico
        exportar['assinatura'] = '0' * 64
        self.assertEqual(self.c.post('/documento-ia/apresentacao', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(exportar)}).status_code, 409)

    def test_ollama_fechado(self):
        def sem_ligacao(pedido):
            raise httpx.ConnectError('recusada')
        with patch.object(ia_local, '_enviar', sem_ligacao):
            fim = self.ler(EXECUCAO)[-1]
        self.assertEqual(fim['tipo'], 'erro')
        self.assertIn('Abra a aplicação Ollama', fim['mensagem'])

    def test_erro_do_ollama_e_resposta_cortada(self):
        def sem_memoria(pedido):
            resposta = httpx.Response(500, json={'error': 'model requires more system memory than is available'},
                                      request=httpx.Request('POST', ia_local.URL_CHAT))
            raise httpx.HTTPStatusError('500', request=resposta.request, response=resposta)
        with patch.object(ia_local, '_enviar', sem_memoria):
            fim = self.ler(EXECUCAO)[-1]
        self.assertEqual(fim['tipo'], 'erro')
        self.assertIn('model requires more system memory', fim['mensagem'])

        def cortada(pedido):
            return {'message': {'content': '{"valores": {'}, 'done_reason': 'length', 'prompt_eval_count': 900, 'eval_count': 4096}
        with patch.object(ia_local, '_enviar', cortada):
            fim = self.ler(EXECUCAO)[-1]
        self.assertIn('limite de tamanho', fim['mensagem'])

    def test_pedidos_com_limite_de_resposta_e_campos_fixos(self):
        self.ler(EXECUCAO)
        identificacao, extracao = self.sim.pedidos[:2]
        complementar = next(p for p in self.sim.pedidos if 'Total de disponibilidades' in p['messages'][0]['content'])
        outras = [p for p in self.sim.pedidos if p['messages'][0]['content'].startswith('Estas páginas')]
        self.assertTrue(outras and all(p['options']['num_predict'] == 1536 for p in outras + [complementar]))
        self.assertEqual(identificacao['options']['num_predict'], 1024)
        self.assertEqual(extracao['options']['num_predict'], 3072)
        esquema = extracao['format']
        self.assertEqual(set(esquema['properties']), {'valores', 'listas', 'verificacoes', 'observacoes'})
        campos = esquema['$defs'][esquema['properties']['valores']['$ref'].split('/')[-1]]['properties']
        self.assertEqual(list(campos), [v.id for v in regras_base.regra('execucao_orcamental').valores if v.secao == 'principal'])
        linha = esquema['$defs'][esquema['$defs'][esquema['properties']['listas']['$ref'].split('/')[-1]]['properties']['receita_capitulo']['items']['$ref'].split('/')[-1]]
        self.assertLessEqual({'receita_prevista_capitulo', 'receita_cobrada_capitulo'}, set(linha['properties']))


@unittest.skipUnless((PASTA / EXECUCAO).exists(), 'documentos de teste privados indisponíveis')
class TestContexto(Base):
    def test_pedidos_cabem_num_contexto_menor(self):
        with patch.dict(os.environ, {'CONTASCLARAS_OLLAMA_CONTEXTO': '12288'}):
            a = self.ler(EXECUCAO)[-1]['analise']
        self.assertEqual(self.sim.pedidos[0]['options']['num_ctx'], 12288)
        for pedido in self.sim.pedidos:
            caracteres = sum(len(m['content']) for m in pedido['messages'])
            # pedido + resposta dentro do contexto, com 1,8 caracteres por token (quadros: cerca de 1,4 só no texto do documento)
            self.assertLess(caracteres / 1.8, 12288 - pedido['options']['num_predict'])
        self.assertIn('valores', a)

    def test_pedido_cortado_pelo_ollama_repete_com_menos_paginas(self):
        simulado, vezes = self.sim, []
        def corta_a_primeira(pedido):
            resposta = simulado(pedido)
            if pedido['messages'][0]['content'].startswith('Extraia') and not vezes:
                vezes.append(1)  # como o Ollama quando o pedido não cabe: guarda só metade do contexto
                resposta['prompt_eval_count'] = pedido['options']['num_ctx'] // 2 + 2
            return resposta
        with patch.object(ia_local, '_enviar', corta_a_primeira):
            eventos = self.ler(EXECUCAO)
        self.assertEqual(sum(p['messages'][0]['content'].startswith('Extraia') for p in simulado.pedidos), 3)  # 2 da principal e 1 complementar
        a = eventos[-1]['analise']
        self.assertTrue(a['preparado'])
        self.assertEqual(len(os.listdir(self.cache.name)), len(simulado.pedidos))  # a resposta cortada também fica em cache, marcada como cortada
        enviados = len(simulado.pedidos)
        r = self.c.post('/documento-ia/rever', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(self.revisao(a))})
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertEqual(len(simulado.pedidos), enviados)  # a revisão não volta a enviar o pedido cortado ao Ollama


class TestReconciliacao(Base):
    def test_saldo_anterior_da_rubrica_16_corrigido_pela_conta(self):
        nome = 'RF 2024 31032024.pdf'
        if not (PASTA / nome).exists():
            self.skipTest('Documento de teste indisponível')
        def rubrica_16(conteudo):  # o que o qwen3:14b fez com este relatório
            v = next(v for v in conteudo['valores'] if v['id'] == 'saldo_anterior')
            v.update(valor='0,00', pagina=2, excerto='1600000000 Saldo da Gerência Anterior na posse 0,00 0,00 0,00 100%')
            return conteudo
        self.sim.ajuste = rubrica_16
        a = self.ler(nome)[-1]['analise']
        saldo = next(v for v in a['valores'] if v['id'] == 'saldo_anterior')
        self.assertEqual((saldo['valor'], saldo['fonte']['pagina']), ('639 959,10', 5))
        self.assertIn('Corrigido pela aplicação: a IA indicou 0,00', saldo['aviso'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 5)
        self.assertIn('valores_corrigidos', [x['codigo'] for x in a['alertas']])
        self.assertIn('valor:saldo_anterior', [d['id'] for d in a['decisoes_exigidas']])  # escolhido pela conta: confirmação explícita
        self.assertTrue(a['preparado'], a['pendencias'])


@unittest.skipUnless((PASTA / EXECUCAO).exists(), 'documentos de teste privados indisponíveis')
class TestLeituraCompleta(Base):
    def test_restantes_paginas_lidas_e_outros_valores(self):
        from ancoragem import NUMERO
        from documento_ia import documento_pdf, formatar, decimal
        from leitura_pdf import ler_documento
        primeira = self.ler(EXECUCAO)[-1]['analise']
        lidas_antes = {p['pagina'] for p in primeira['paginas_lidas']}
        doc = documento_pdf(ler_documento((PASTA / EXECUCAO).read_bytes(), EXECUCAO))
        self.assertEqual(lidas_antes, {p['pagina'] for p in doc['paginas'] if len(p['texto'].strip()) >= 200})  # todas as páginas com texto
        pedidos = [p for p in self.sim.pedidos if p['messages'][0]['content'].startswith('Estas páginas')]
        import re
        textos = {p['pagina']: p['texto'] for p in doc['paginas']}
        ja = {v['valor'] for v in primeira['valores']}
        pagina, numero = next((n, m.group('num')) for q in pedidos for n in map(int, re.findall(r'=== PÁGINA FÍSICA (\d+) ===', q['messages'][1]['content']))
                              for m in NUMERO.finditer(textos[n]) if len(m.group('num').replace(' ', '').replace('.', '')) >= 6
                              and formatar(decimal(m.group('num').replace('.', ''))) not in ja)
        recebida = next(v['valor'] for v in primeira['valores'] if v['id'] == 'receita_cobrada')
        self.sim.outros = [
            {'rotulo': 'Total de um quadro de detalhe', 'valor': numero, 'unidade': 'EUR', 'pagina': pagina, 'excerto': ''},
            {'rotulo': 'Receita cobrada (repetida)', 'valor': recebida, 'unidade': 'EUR', 'pagina': 3, 'excerto': ''},
            {'rotulo': 'Valor inventado', 'valor': '987 654,32', 'unidade': 'EUR', 'pagina': pagina, 'excerto': ''}]
        with patch.dict(os.environ, {'CONTASCLARAS_CACHE_IA_LOCAL': tempfile.mkdtemp()}):
            a = self.ler(EXECUCAO)[-1]['analise']
        outros = [v for v in a['valores'] if v['grupo'] == 'outros_valores']
        self.assertEqual([(v['rotulo'], v['valor']) for v in outros][:1], [('Total de um quadro de detalhe', formatar(decimal(numero)))])
        self.assertNotIn('Valor inventado', [v['rotulo'] for v in outros])  # não consta do documento: não é usado
        self.assertTrue(a['preparado'], a['pendencias'])


@unittest.skipUnless((PASTA / EXECUCAO).exists(), 'documentos de teste privados indisponíveis')
class TestEssenciais(Base):
    def test_so_os_dados_essenciais_dao_erro(self):
        def ajuste(conteudo):
            for v in conteudo['valores']:
                if v['id'] == 'saldo_execucao':
                    v['valor'] = '987 654,32'  # não é essencial e não consta: não é usado, não dá erro
            return conteudo
        self.sim.ajuste = ajuste
        a = self.ler(EXECUCAO)[-1]['analise']
        self.assertNotIn('saldo_execucao', [v['id'] for v in a['valores']])
        self.assertTrue(a['preparado'], a['pendencias'])
        aviso = next(x for x in a['alertas'] if x['codigo'] == 'dados_complementares')
        self.assertIn('Saldo de execução orçamental', aviso['mensagem'])
        self.assertFalse(aviso['bloqueia'])

        def sem_receita(conteudo):
            conteudo['valores'] = [v for v in conteudo['valores'] if v['id'] != 'receita_cobrada']
            return conteudo
        self.sim.ajuste = sem_receita
        with patch.dict(os.environ, {'CONTASCLARAS_CACHE_IA_LOCAL': tempfile.mkdtemp()}):
            b = self.ler(EXECUCAO)[-1]['analise']
        self.assertFalse(b['preparado'])
        self.assertTrue(any(p.startswith('Dado essencial em falta: Receita cobrada') for p in b['pendencias']), b['pendencias'])

    def test_analise_adaptada_aos_dados_e_construtiva(self):
        from documento_ia import factos
        a = self.ler(EXECUCAO)[-1]['analise']
        f = factos(a, regras_base.regra('execucao_orcamental'))
        self.assertIn('pontos_positivos', f)
        despesa = f['Despesa por agrupamento — pago']
        self.assertEqual(despesa[0]['para_que_serve'], 'as pessoas que asseguram os serviços prestados à população')
        rev = self.revisao(a, assinatura=a['assinatura'])
        self.c.post('/documento-ia/analise', files=self.ficheiro(EXECUCAO), data={'revisao': json.dumps(rev)})
        sistema = self.sim.pedidos[-1]['messages'][0]['content']
        self.assertIn('valorize os PONTOS POSITIVOS', sistema)
        self.assertNotIn('Se houver comparação com o mesmo período do ano anterior', sistema)  # sem esses dados, não se pede


class TestHistorico(Base):
    def test_comparacao_com_relatorio_anterior_da_mesma_entidade(self):
        primeiro, segundo = 'RF 2024 31032024.pdf', 'RF 2024 30062024.pdf'  # Samora Correia, março e junho de 2024
        if not ((PASTA / primeiro).exists() and (PASTA / segundo).exists()):
            self.skipTest('Documentos de teste indisponíveis')
        def exportar(nome):
            a = self.ler(nome)[-1]['analise']
            rev = self.revisao(a, assinatura=a['assinatura'], confirmado=True)
            t = self.c.post('/documento-ia/analise', files=self.ficheiro(nome), data={'revisao': json.dumps(rev)}).json()
            rev['analise'] = {'titulo': t['titulo'], 'pontos': t['pontos'], 'numeros_confirmados': True}
            r = self.c.post('/documento-ia/apresentacao', files=self.ficheiro(nome), data={'revisao': json.dumps(rev)})
            self.assertEqual(r.status_code, 200, r.text[:300])
            return t, Presentation(BytesIO(r.content))
        exportar(primeiro)
        t, prs = exportar(segundo)
        self.assertEqual(t['comparacoes'][0]['comparacao'], 'relatório anterior')
        self.assertEqual(t['comparacoes'][0]['data'], '31/03/2024')
        receita = next(x for x in t['comparacoes'][0]['itens'] if x['valor'].startswith('Receita cobrada'))
        self.assertEqual(receita['antes'], '362 369,14')
        titulos = [next((s.text_frame.text for s in sl.shapes if s.has_text_frame and s.text_frame.text.strip()), '') for sl in prs.slides]
        self.assertIn('Evolução: relatório anterior (31/03/2024)', titulos)


class TestModeloPequeno(Base):
    """Respostas como as de um modelo pequeno: outro formato numérico, excerto escrito por ele e página errada."""

    @unittest.skipUnless((PASTA / EXECUCAO).exists(), 'documentos de teste privados indisponíveis')
    def test_valores_ancorados_no_documento(self):
        from ancoragem import _numeros
        from documento_ia import documento_pdf
        from execucao import normalizar
        from leitura_pdf import ler_documento
        self.sim.imperfeito = True
        a = self.ler(EXECUCAO)[-1]['analise']
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 5)
        paginas = {p['pagina']: normalizar(p['texto']) for p in documento_pdf(ler_documento((PASTA / EXECUCAO).read_bytes(), EXECUCAO))['paginas']}
        for v in a['valores']:
            self.assertIn(v['fonte']['excerto'], paginas[v['fonte']['pagina']])  # o excerto é sempre texto do documento
            self.assertIn(D(v['valor'].replace(' ', '').replace(',', '.')), _numeros(v['fonte']['excerto']))
        self.assertTrue(any((v['aviso'] or '').startswith('A IA indicou a página') for v in a['valores']))

    def test_excel_com_cabecalhos_no_excerto(self):
        if not (PASTA / EXCEL).exists():
            self.skipTest('Excel de teste indisponível')
        self.sim.imperfeito = True
        a = self.ler(EXCEL, entidade='ABRANTES')[-1]['analise']
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 4)
        total = next(v for v in a['valores'] if v['fonte']['excerto'].endswith('AJ10 = 224 009 432,08'))
        self.assertIn('AJ8 = Total do Ativo', total['fonte']['excerto'])
        self.assertIn('C10 = ABRANTES', total['fonte']['excerto'])


class TestAncoragem(unittest.TestCase):
    def setUp(self):
        from ancoragem import Localizador
        self.L = Localizador({'formato': 'pdf', 'paginas': [
            {'pagina': 1, 'titulo': 'Página 1', 'texto': 'Índice\nRelatório 2025'},
            {'pagina': 2, 'titulo': 'Página 2', 'texto': 'Mapa resumo\nReceitas correntes\n1 500 000,00 1 234 567,89 82,30%\n'
                                                       'Receitas de capital 300 000,00 120 000,00 40,00%\nTotal 1 800 000,00 1 354 567,89\n12'},
            {'pagina': 3, 'titulo': 'Página 3', 'texto': 'Despesas correntes 900 000,00 750 000,00\nSaldo da gerência anterior 25 000,00'}]})

    def test_formatos_e_paginas(self):
        from ancoragem import ler_numero_ia
        for texto in ('1 234 567,89', '1.234.567,89', '1234567.89', '1,234,567.89', '€ 1 234 567,89'):
            self.assertEqual(ler_numero_ia(texto), D('1234567.89'))
        self.assertEqual(ler_numero_ia('(5,00)'), D('-5.00'))
        r = self.L.localizar('1234567.89', 2, 'Receitas correntes cobradas', 'Receitas correntes: 1.234.567,89')
        self.assertEqual((r['pagina'], r['excerto'], r['aviso'], r['confirmar']),
                         (2, 'Receitas correntes 1 500 000,00 1 234 567,89 82,30%', None, None))
        r = self.L.localizar('25 000,00', 2, 'Saldo anterior', '')
        self.assertEqual(r['pagina'], 3)
        self.assertIn('o valor está na 3', r['aviso'])
        self.assertIsNone(r['confirmar'])

    def test_valor_de_outra_linha_exige_confirmacao(self):
        # O número existe, mas na linha da receita: indicado como despesa, não pode passar por conferido sem mais.
        r = self.L.localizar('1 234 567,89', 2, 'Despesa paga', 'Receitas correntes 1 500 000,00 1 234 567,89')
        self.assertEqual(r['excerto'], 'Receitas correntes 1 500 000,00 1 234 567,89 82,30%')
        self.assertIn('não tem a designação «Despesa paga»', r['confirmar'])
        # Palavras comuns a todas as linhas («Total») não bastam para dar a designação por encontrada.
        r = self.L.localizar('1 800 000,00', 2, 'Total da despesa', '')
        self.assertIn('não tem a designação', r['confirmar'])

    def test_parte_de_um_numero_exige_confirmacao(self):
        # Um modelo pequeno que perde os primeiros algarismos: 345 678,90 está dentro de 12 345 678,90.
        L = type(self.L)({'formato': 'pdf', 'paginas': [{'pagina': 1, 'titulo': 'Página 1', 'texto': 'Total da despesa 12 345 678,90\n'}]})
        r = L.localizar('345 678,90', 1, 'Total da despesa', '')
        self.assertEqual(r['valor'], D('345678.90'))
        self.assertIn('«12 345 678,90»', r['confirmar'])
        self.assertIsNone(L.localizar('12 345 678,90', 1, 'Total da despesa', '')['confirmar'])

    def test_designacao_dos_valores(self):
        from documento_ia import valores_da_ia
        L = __import__('ancoragem').Localizador({'formato': 'pdf', 'paginas': [{'pagina': 3, 'titulo': 'Página 3', 'texto':
            'No que se refere às receitas correntes, o capítulo das receitas mais representativo foi o das Transferências correntes, '
            'com o montante de 334 904,34 euros\nDespesa total executada 224 920,18 euros\nSaldo Ano Anterior (1)\n639 959,10\n'
            'Receitas correntes 1 500 000,00 733 659,01'}]})
        def item(i, rotulo, valor, palavras, obrigatorio):
            return {'id': i, 'rotulo': rotulo, 'valor': valor, 'unidade': 'EUR', 'grupo': '', 'pagina': 3, 'excerto': '',
                    'designacao': palavras, 'obrigatorio': obrigatorio}
        valores, repetidos, sem = valores_da_ia([
            item('receita_corrente_cobrada', 'Receita corrente cobrada', '334 904,34', ['receita', 'corrente'], False),  # frase: capítulo junto do número
            item('despesa_corrente_paga', 'Despesa corrente paga', '224 920,18', ['despesa', 'corrente'], True),
            item('saldo_anterior', 'Saldo da gerência anterior', '639 959,10', ['saldo', 'anterior'], True),
            item('receita_corrente_prevista', 'Receita corrente prevista', '1 500 000,00', ['receita', 'corrente'], False)], L)
        self.assertEqual(sem, ['Receita corrente cobrada'])  # facultativo: não é usado
        self.assertEqual([(v['id'], v['estado']) for v in valores],
                         [('despesa_corrente_paga', 'por_corrigir'), ('saldo_anterior', 'conferido'), ('receita_corrente_prevista', 'conferido')])

    def test_valores_recusados(self):
        with self.assertRaisesRegex(ValueError, 'não consta'):
            self.L.localizar('999,99', 2)
        with self.assertRaisesRegex(ValueError, 'demasiado comum'):
            self.L.localizar('12', 2, 'Despesa paga', 'Despesa paga 12')
        with self.assertRaisesRegex(ValueError, 'não é um número'):
            self.L.localizar('n/d', 2)


@unittest.skipUnless((PASTA / EXCEL).exists(), 'Excel de teste indisponível')
class TestExcel(Base):
    def test_escolha_da_entidade_e_balanco(self):
        primeiro = self.ler(EXCEL)[-1]
        self.assertEqual(primeiro['tipo'], 'escolher_entidade')
        self.assertIn('ABRANTES', primeiro['opcoes'])
        a = self.ler(EXCEL, entidade='ABRANTES')[-1]['analise']
        self.assertEqual(a['identificacao']['regra_id'], 'balanco')
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual([v['estado'] for v in a['verificacoes']], ['coincide'] * 4)
        self.assertEqual(a['entidade_escolhida'], 'ABRANTES')
        self.assertEqual(self.ler(EXCEL, entidade='NÃO EXISTE')[-1]['tipo'], 'erro')


class TestDocumentoGenerico(Base):
    def test_tipo_sem_regras_com_conta_proposta_pela_ia(self):
        conteudo = pdf_sintetico(['Relatório de atividades da Associação Exemplo', 'Ano 2026', 'Quotas 100,00', 'Donativos 200,00', 'Total das receitas 300,00'])
        vazio = {'pagina': 1, 'excerto': 'Associação Exemplo'}
        self.sim.generico = {'atividades.pdf': {
            'marca': 'Associação Exemplo',
            'identificacao': {'regra_id': 'generico', 'tipo_documento': 'Relatório de atividades', 'entidade': 'Associação Exemplo',
                              'fonte_entidade': vazio, 'periodo': 'Ano 2026', 'data_referencia': '', 'fonte_periodo': {'pagina': 1, 'excerto': 'Ano 2026'},
                              'paginas_relevantes': [1], 'varias_entidades': False, 'coluna_entidades': '', 'linha_cabecalho': 0, 'observacoes': []},
            'extracao': {'valores': [
                {'id': 'quotas', 'rotulo': 'Quotas', 'valor': '100,00', 'unidade': 'EUR', 'grupo': 'receitas', 'pagina': 1, 'excerto': 'Quotas 100,00'},
                {'id': 'donativos', 'rotulo': 'Donativos', 'valor': '200,00', 'unidade': 'EUR', 'grupo': 'receitas', 'pagina': 1, 'excerto': 'Donativos 200,00'},
                {'id': 'total_receitas', 'rotulo': 'Total das receitas', 'valor': '300,00', 'unidade': 'EUR', 'grupo': '', 'pagina': 1, 'excerto': 'Total das receitas 300,00'}],
                'verificacoes': [{'descricao': 'Soma das receitas = total', 'formula': 'soma(receitas) = total_receitas'},
                                 {'descricao': 'Conta com id desconhecido', 'formula': 'inventado = total_receitas'}],
                'observacoes': []}}}
        a = self.ler('atividades.pdf', conteudo)[-1]['analise']
        self.assertEqual(a['identificacao']['regra_id'], 'generico')
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertEqual([(v['descricao'], v['estado'], v['origem']) for v in a['verificacoes']], [('Soma das receitas = total', 'coincide', 'ia')])
        self.assertIn('sem_regras', [x['codigo'] for x in a['alertas']])
        self.assertEqual(a['regras']['enquadramento'], [])


def pdf_paginas(paginas):
    doc = pymupdf.open()
    for linhas in paginas:
        doc.new_page().insert_text((50, 60), '\n'.join(linhas), fontsize=10)
    return doc.tobytes()


ENTIDADE_SINTETICA = 'Freguesia de Exemplo'
LINHAS_EXECUCAO = [ENTIDADE_SINTETICA, 'Situação financeira a 30/06/2026', 'Receita prevista 2.400.000,00',
                   'Dotações corrigidas da despesa 2.450.000,00', 'Saldo da gerência anterior 50.000,00',
                   'Receita cobrada líquida 1.234.567,89', 'Despesa paga 987.654,32', 'Saldo de execução orçamental 296.913,57']


def respostas_execucao(despesa_paga, saldo_execucao=('296.913,57', 'Saldo de execução orçamental 296.913,57')):
    """IA simulada para uma execução orçamental sintética, com os dados essenciais e sem listas por capítulo."""
    def valor(id, texto, excerto):
        return {'id': id, 'rotulo': id, 'valor': texto, 'unidade': 'EUR', 'grupo': '', 'pagina': 1, 'excerto': excerto}
    return {'marca': ENTIDADE_SINTETICA,
            'identificacao': {'regra_id': 'execucao_orcamental', 'tipo_documento': 'Situação financeira', 'entidade': ENTIDADE_SINTETICA,
                              'fonte_entidade': {'pagina': 1, 'excerto': ENTIDADE_SINTETICA}, 'periodo': 'até 30/06/2026',
                              'data_referencia': '2026-06-30', 'fonte_periodo': {'pagina': 1, 'excerto': 'Situação financeira a 30/06/2026'},
                              'paginas_relevantes': [1, 2, 3], 'varias_entidades': False, 'coluna_entidades': '', 'linha_cabecalho': 0, 'observacoes': []},
            'extracao': {'valores': [valor('receita_prevista', '2.400.000,00', 'Receita prevista 2.400.000,00'),
                                     valor('despesa_dotacoes', '2.450.000,00', 'Dotações corrigidas da despesa 2.450.000,00'),
                                     valor('saldo_anterior', '50.000,00', 'Saldo da gerência anterior 50.000,00'),
                                     valor('receita_cobrada', '1.234.567,89', 'Receita cobrada líquida 1.234.567,89'),
                                     valor('despesa_paga', *despesa_paga),
                                     valor('saldo_execucao', *saldo_execucao)],
                         'verificacoes': [], 'observacoes': []}}


class TestDecisoesAntesDeExportar(Base):
    """Encontrar o número no documento não chega: um dado essencial assinalado exige confirmação explícita."""

    def exportar(self, a, decisoes):
        rev = self.revisao(a, assinatura=a['assinatura'], confirmado=True, decisoes=decisoes)
        return self.c.post('/documento-ia/apresentacao', files=self.ficheiro('execucao.pdf', self.pdf), data={'revisao': json.dumps(rev)})

    def test_valor_essencial_trocado_exige_confirmacao(self):
        self.pdf = pdf_sintetico(LINHAS_EXECUCAO)
        # A IA indica como despesa paga o valor da receita cobrada: o número existe no documento, noutra linha.
        self.sim.generico = {'execucao.pdf': respostas_execucao(('1.234.567,89', 'Receita cobrada líquida 1.234.567,89'))}
        a = self.ler('execucao.pdf', self.pdf)[-1]['analise']
        self.assertTrue(a['preparado'], a['pendencias'])
        despesa = next(v for v in a['valores'] if v['id'] == 'despesa_paga')
        self.assertEqual(despesa['estado'], 'conferido')
        self.assertIn('não tem a designação «Despesa paga»', despesa['confirmar'])
        self.assertEqual(despesa['fonte']['excerto'], 'Receita cobrada líquida 1.234.567,89')
        # Para a conta do saldo coincidir, a reconciliação troca o saldo de execução (certo) pelo saldo anterior, que está
        # numa linha com «saldo». A conta passa a coincidir por construção, por isso esse valor também exige confirmação.
        saldo = next(v for v in a['valores'] if v['id'] == 'saldo_execucao')
        self.assertEqual(saldo['valor'], '50 000,00')
        self.assertIn('por isso essa conta já não o confirma', saldo['confirmar'])
        self.assertEqual([v['estado'] for v in a['verificacoes'] if v['estado'] in ('coincide', 'difere')], ['coincide'])
        exigidas = [d['id'] for d in a['decisoes_exigidas']]
        self.assertEqual(sorted(exigidas), ['valor:despesa_paga', 'valor:saldo_execucao'])

        for incompletas in ([], ['valor:saldo_execucao'], ['valor:despesa_paga']):
            r = self.exportar(a, incompletas)
            self.assertEqual(r.status_code, 400, incompletas)
            self.assertIn('cada valor assinalado', r.json()['detail'])
        self.assertEqual(self.exportar(a, exigidas + ['inventada']).status_code, 400)
        r = self.exportar(a, exigidas)
        self.assertEqual(r.status_code, 200, r.text[:300])
        slides = Presentation(BytesIO(r.content)).slides
        notas = ' '.join(sl.notes_slide.notes_text_frame.text for sl in slides if sl.has_notes_slide)
        self.assertIn('Despesa paga: A linha onde o número foi encontrado não tem a designação', notas)

        # Corrigidos na revisão, os valores deixam de exigir confirmação e a conta coincide com os valores certos.
        rev = self.revisao(a)
        for vid, valor, excerto in (('despesa_paga', '987.654,32', 'Despesa paga 987.654,32'),
                                    ('saldo_execucao', '296.913,57', 'Saldo de execução orçamental 296.913,57')):
            next(v for v in rev['valores'] if v['id'] == vid).update(valor=valor, excerto=excerto)
        b = self.c.post('/documento-ia/rever', files=self.ficheiro('execucao.pdf', self.pdf), data={'revisao': json.dumps(rev)}).json()
        self.assertEqual([v['confirmar'] for v in b['valores'] if v['id'] in ('despesa_paga', 'saldo_execucao')], [None, None])
        self.assertEqual([v['estado'] for v in b['verificacoes'] if v['estado'] in ('coincide', 'difere')], ['coincide'])
        self.assertEqual(b['decisoes_exigidas'], [])
        self.assertEqual(self.exportar(b, []).status_code, 200)

    def test_valor_complementar_assinalado_nao_e_usado(self):
        # Um dado que não é essencial e não se confirma no documento não é usado (como os outros complementares).
        self.pdf = pdf_sintetico(LINHAS_EXECUCAO)
        self.sim.generico = {'execucao.pdf': respostas_execucao(('987.654,32', 'Despesa paga 987.654,32'),
                                                                ('1.234.567,89', 'Receita cobrada líquida 1.234.567,89'))}
        a = self.ler('execucao.pdf', self.pdf)[-1]['analise']
        self.assertTrue(a['preparado'], a['pendencias'])
        self.assertNotIn('saldo_execucao', [v['id'] for v in a['valores']])
        self.assertEqual(a['decisoes_exigidas'], [])
        aviso = next(x for x in a['alertas'] if x['codigo'] == 'dados_complementares')
        self.assertIn('Saldo de execução orçamental', aviso['mensagem'])

    def test_sem_dados_essenciais_nao_ha_decisao_que_dispense(self):
        # Um dado essencial em falta é uma pendência: não há confirmação que permita exportar sem ele.
        self.pdf = pdf_sintetico(LINHAS_EXECUCAO)
        respostas = respostas_execucao(('987.654,32', 'Despesa paga 987.654,32'))
        respostas['extracao']['valores'] = [v for v in respostas['extracao']['valores'] if v['id'] != 'despesa_dotacoes']
        self.sim.generico = {'execucao.pdf': respostas}
        a = self.ler('execucao.pdf', self.pdf)[-1]['analise']
        self.assertFalse(a['preparado'])
        self.assertTrue(any(p.startswith('Dado essencial em falta: Dotações corrigidas da despesa') for p in a['pendencias']), a['pendencias'])
        self.assertEqual(a['decisoes_exigidas'], [])
        self.assertEqual(self.exportar(a, []).status_code, 422)

    def test_documento_sem_decisoes(self):
        conteudo = pdf_sintetico(['Relatório de atividades da Clube Exemplo', 'Ano 2026', 'Total das receitas 300,00'])
        vazio = {'pagina': 1, 'excerto': 'Clube Exemplo'}
        self.sim.generico = {'atividades.pdf': {
            'marca': 'Clube Exemplo',
            'identificacao': {'regra_id': 'generico', 'tipo_documento': 'Relatório de atividades', 'entidade': 'Clube Exemplo',
                              'fonte_entidade': vazio, 'periodo': 'Ano 2026', 'data_referencia': '', 'fonte_periodo': {'pagina': 1, 'excerto': 'Ano 2026'},
                              'paginas_relevantes': [1], 'varias_entidades': False, 'coluna_entidades': '', 'linha_cabecalho': 0, 'observacoes': []},
            'extracao': {'valores': [{'id': 'total_receitas', 'rotulo': 'Total das receitas', 'valor': '300,00', 'unidade': 'EUR', 'grupo': '',
                                      'pagina': 1, 'excerto': 'Total das receitas 300,00'}], 'verificacoes': [], 'observacoes': []}}}
        # Entidade sem acentos: o cliente de testes (httpx) não aceita acentos no nome do ficheiro descarregado.
        a = self.ler('atividades.pdf', conteudo)[-1]['analise']
        self.assertEqual(a['decisoes_exigidas'], [])
        rev =self.revisao(a, assinatura=a['assinatura'], confirmado=True, decisoes=[])
        r = self.c.post('/documento-ia/apresentacao', files=self.ficheiro('atividades.pdf', conteudo), data={'revisao': json.dumps(rev)})
        self.assertEqual(r.status_code, 200, r.text[:300])


class TestPedidoCortadoEmCache(Base):
    def test_revisao_nao_repete_o_pedido_cortado(self):
        texto = [f'Texto descritivo da execução orçamental do período em análise, sem quadros, linha {n}.' for n in range(1, 36)]
        conteudo = pdf_paginas([LINHAS_EXECUCAO + texto, texto, texto])
        self.sim.generico = {'longo.pdf': respostas_execucao(('987.654,32', 'Despesa paga 987.654,32'))}
        simulado, vezes = self.sim, []

        def corta_a_primeira(pedido):
            resposta = simulado(pedido)
            if pedido['messages'][0]['content'].startswith('Extraia') and not vezes:
                vezes.append(1)  # como o Ollama quando o pedido não cabe: guarda só metade do contexto
                resposta['prompt_eval_count'] = pedido['options']['num_ctx'] // 2 + 2
            return resposta
        extracoes = lambda: sum(p['messages'][0]['content'].startswith('Extraia') for p in simulado.pedidos)
        with patch.object(ia_local, '_enviar', corta_a_primeira):
            eventos = self.ler('longo.pdf', conteudo)
            a = eventos[-1]['analise']
            self.assertEqual(extracoes(), 3)  # 2 da principal (a cortada e a repetida com menos páginas) e 1 complementar
            self.assertTrue(a['preparado'], a['pendencias'])
            for caminho in ('rever', 'analise'):
                rev = self.revisao(a, assinatura=a['assinatura'])
                r = self.c.post(f'/documento-ia/{caminho}', files=self.ficheiro('longo.pdf', conteudo), data={'revisao': json.dumps(rev)})
                self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertEqual(extracoes(), 3)  # nem a revisão nem a análise voltam a enviar o pedido cortado
        self.assertEqual(len(os.listdir(self.cache.name)), len(simulado.pedidos))  # cada pedido enviado uma só vez, o cortado incluído

    def test_analise_cortada_avisa_e_nao_fica_em_cache(self):
        conteudo = pdf_sintetico(LINHAS_EXECUCAO)
        self.sim.generico = {'execucao.pdf': respostas_execucao(('987.654,32', 'Despesa paga 987.654,32'))}
        a = self.ler('execucao.pdf', conteudo)[-1]['analise']
        simulado, cortar, escritas = self.sim, [True], []

        def enviar(pedido):
            resposta = simulado(pedido)
            if 'FACTOS' in pedido['messages'][-1]['content']:
                escritas.append(pedido)
                if cortar[0]:
                    resposta['prompt_eval_count'] = pedido['options']['num_ctx']
            return resposta

        def analise():
            r = self.c.post('/documento-ia/analise', files=self.ficheiro('execucao.pdf', conteudo),
                            data={'revisao': json.dumps(self.revisao(a, assinatura=a['assinatura']))})
            self.assertEqual(r.status_code, 200, r.text[:300])
            return r.json()
        with patch.object(ia_local, '_enviar', enviar), patch.dict(os.environ, {'CONTASCLARAS_OLLAMA_PENSAR': '0'}):
            self.assertIn('excedeu o contexto', analise()['aviso'])
            cortar[0] = False
            self.assertIsNone(analise()['aviso'])  # pedida de novo: a cortada não ficou em cache
            self.assertEqual(len(escritas), 2)
            self.assertIsNone(analise()['aviso'])
            self.assertEqual(len(escritas), 2)  # a completa ficou em cache


if __name__ == '__main__':
    unittest.main()
