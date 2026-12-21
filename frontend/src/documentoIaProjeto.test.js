import assert from 'node:assert/strict'
import test from 'node:test'
import { analiseParaPedido, atualizarLinhas, descodificador, haAlteracoes, linhasIniciais, linhasParaRevisao, mensagemProgresso,
  novaLinha, pendenciasExportacao, textoInicial, intervalos } from './documentoIaProjeto.js'

const analise = {
  valores: [
    { id: 'receita_cobrada', rotulo: 'Receita cobrada', valor: '179 606,82', unidade: 'EUR', grupo: '', estado: 'conferido', erro: null,
      fonte: { pagina: 3, titulo: 'Página 3', excerto: 'Receita 179.606,82' } },
    { id: 'despesa_paga', rotulo: 'Despesa paga', valor: '1,00', unidade: 'EUR', grupo: '', estado: 'por_corrigir', erro: 'Não consta.',
      fonte: { pagina: 4, titulo: 'Página 4', excerto: 'Despesa' } },
  ],
  verificacoes: [{ id: 'verificacao_1', estado: 'difere' }, { id: 'verificacao_2', estado: 'coincide' }],
  decisoes_exigidas: [{ id: 'verificacao_1', tipo: 'conta' }],
  pendencias: ['Despesa paga: Não consta.'],
}

test('linhas da revisão: sem alterações, alterar, retirar e acrescentar', () => {
  const linhas = linhasIniciais(analise)
  assert.equal(haAlteracoes(linhas, analise), false)
  assert.equal(haAlteracoes(linhas.map((l, i) => i === 1 ? { ...l, valor: '225 337,79' } : l), analise), true)
  assert.equal(haAlteracoes(linhas.map((l, i) => i === 1 ? { ...l, remover: true } : l), analise), true)
  const nova = novaLinha(linhas)
  assert.equal(nova.id, 'valor_acrescentado_1')
  assert.equal(haAlteracoes([...linhas, nova], analise), true)
  const pedido = linhasParaRevisao([...linhas, { ...nova, rotulo: ' Novo ', pagina: '2' }])
  assert.deepEqual(pedido[2], { id: 'valor_acrescentado_1', rotulo: 'Novo', valor: '', unidade: 'EUR', grupo: '', pagina: 2, excerto: '', remover: false })
})

test('depois de conferir, as linhas retiradas continuam na revisão', () => {
  const linhas = linhasIniciais(analise).map((l, i) => i === 1 ? { ...l, remover: true } : l)
  const revista = { ...analise, valores: [analise.valores[0]] }
  const atualizadas = atualizarLinhas(linhas, revista)
  assert.equal(atualizadas.length, 2)
  assert.equal(atualizadas[1].remover, true)
  assert.equal(haAlteracoes(atualizadas, revista), false)
})

test('pendências da exportação e da análise', () => {
  const ps = pendenciasExportacao({ analise, alteracoes: true, confirmado: false, decisoes: [], texto: textoInicial({ titulo: '', pontos: ['x'], numeros_nao_conferidos: ['12,5'] }) })
  assert.equal(ps.length, 6)
  assert.deepEqual(pendenciasExportacao({ analise: { ...analise, pendencias: [] }, alteracoes: false, confirmado: true, decisoes: ['verificacao_1'], texto: null }), [])
  assert.deepEqual(analiseParaPedido({ titulo: ' T ', pontos: [' a ', ''], secoes: { receita: ' r ' }, numeros_confirmados: true }),
    { titulo: 'T', pontos: ['a'], secoes: { receita: 'r', despesa: '', execucao: '', saldo: '', investimento: '', comparacao: '', conclusao: '' }, numeros_confirmados: true })
})

test('valores assinalados exigem confirmação antes de exportar', () => {
  const assinalado = { ...analise.valores[0], confirmar: 'A linha não tem a designação «Receita cobrada».' }
  const a = { ...analise, pendencias: [], valores: [assinalado],
    decisoes_exigidas: [{ id: 'verificacao_1', tipo: 'conta' }, { id: 'valor:receita_cobrada', tipo: 'valor' }] }
  assert.equal(linhasIniciais(a)[0].confirmar, assinalado.confirmar)
  const pendencias = (decisoes) => pendenciasExportacao({ analise: a, alteracoes: false, confirmado: true, decisoes, texto: null })
  assert.deepEqual(pendencias(['verificacao_1']), ['Confirme no documento cada valor assinalado, ou corrija-o.'])
  assert.deepEqual(pendencias(['valor:receita_cobrada']), ['Confirme cada conta que não coincide.'])
  assert.deepEqual(pendencias(['verificacao_1', 'valor:receita_cobrada']), [])
})

test('aviso de análise cortada chega ao ecrã', () => {
  assert.equal(textoInicial({ titulo: 'T', pontos: ['a'], aviso: 'Texto cortado.' }).aviso, 'Texto cortado.')
  assert.equal(textoInicial({ titulo: 'T', pontos: ['a'] }).aviso, null)
})

test('progresso e eventos da leitura', () => {
  assert.match(mensagemProgresso({ fase: 'inspecao', pagina: 2, total: 9 }), /página 2 de 9/)
  assert.equal(mensagemProgresso({ fase: 'extracao', mensagem: 'A extrair' }), 'A extrair')
  const recebidos = []
  const p = descodificador((e) => recebidos.push(e.tipo))
  const enc = new TextEncoder()
  p.adicionar(enc.encode('{"tipo":"progresso","fase":"identificacao","mensagem":"x"}\n{"tipo":"escolher_'))
  p.adicionar(enc.encode('entidade","opcoes":["A","B"]}\n'))
  assert.equal(p.terminar().tipo, 'escolher_entidade')
  assert.deepEqual(recebidos, ['progresso', 'escolher_entidade'])
  const erro = descodificador(() => {})
  assert.throws(() => erro.adicionar(enc.encode('{"tipo":"erro","mensagem":"Abra o Ollama"}\n')), /Abra o Ollama/)
  const cortado = descodificador(() => {})
  cortado.adicionar(enc.encode('{"tipo":"progresso"}\n'))
  assert.throws(() => cortado.terminar(), /terminou antes/)
})

test('intervalos de páginas', () => {
  assert.equal(intervalos([2, 3, 4, 5, 8, 10, 11, 12, 22]), '2–5, 8, 10–12, 22')
})
