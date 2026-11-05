import test from 'node:test'
import assert from 'node:assert/strict'
import { descodificadorEventos } from './leituraPdf.js'
import { paginaAutomatica, orcamentoAutomatico } from './identificacaoProjeto.js'

const final = { tipo: 'concluido', documento: { total_paginas: 1, paginas: [{ pagina: 1, texto: 'Orçamento 2026' }] } }
test('progresso funciona com linhas e caracteres UTF-8 repartidos em vários blocos', () => {
  const eventos = [], p = descodificadorEventos((e) => eventos.push(e))
  const bytes = new TextEncoder().encode(JSON.stringify({ tipo: 'progresso', pagina: 1, total: 1 }) + '\n' + JSON.stringify(final) + '\n')
  for (const b of bytes) p.adicionar(new Uint8Array([b]))
  p.terminar()
  assert.equal(eventos.length, 2)
  assert.equal(eventos[1].documento.paginas[0].texto, 'Orçamento 2026')
})
test('ligação interrompida, erros do servidor e documentos incompletos não são sucesso', () => {
  for (const texto of ['{"tipo":"progresso"}\n', '{"tipo":"conclu', JSON.stringify({ tipo: 'erro', mensagem: 'Falha na leitura' }) + '\n', JSON.stringify({ tipo: 'concluido', documento: { total_paginas: 3, paginas: [] } }) + '\n']) {
    assert.throws(() => { const p = descodificadorEventos(() => {}); p.adicionar(new TextEncoder().encode(texto)); p.terminar() })
  }
})
test('preenchimento automático usa apenas sugestões únicas e não escolhe entre alternativas', () => {
  const id = { referencias: [{ tipo: 'ano_orcamento', valor: 2027 }], secoes: { orcamento_totais: [{ paginas: [12] }], orcamento_receitas: [{ paginas: [20] }], orcamento_despesas: [{ paginas: [10] }, { paginas: [16] }] } }
  assert.deepEqual(orcamentoAutomatico(id, 188), { ano: '2027', totais: '12', receitas: '20', despesas: '' })
  assert.equal(paginaAutomatica(id, 'orcamento_totais', 8), '')
  assert.equal(paginaAutomatica({ secoes: { execucao_resumo: [{ paginas: [6, 7, 8] }] } }, 'execucao_resumo', 25), '6,7,8')
  id.referencias.push({ tipo: 'ano_orcamento', valor: 2026 })
  assert.equal(orcamentoAutomatico(id, 188).ano, '')
})
