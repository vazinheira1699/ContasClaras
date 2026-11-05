import test from 'node:test'
import assert from 'node:assert/strict'
import { configurarOrcamento, paginasSugeridas } from './identificacaoProjeto.js'

test('as sugestões usam páginas físicas e respeitam os limites de cada operação', () => {
  assert.equal(paginasSugeridas({ paginas: [7, 8, 9] }, 25), '7,8,9')
  for (const paginas of [[], [0], [26], [2, 2], ['2'], Array.from({ length: 9 }, (_, i) => i+1)]) {
    assert.throws(() => paginasSugeridas({ paginas }, 25))
  }
  assert.equal(paginasSugeridas({ paginas: [10,11,12,13,14,15,16,17,18] }, 25, 12), '10,11,12,13,14,15,16,17,18')
})

test('aplicar uma secção não substitui outras seleções nem o ano por um ano ausente', () => {
  const config = { ano: '2026', totais: '5', receitas: '8', despesas: '15' }
  assert.deepEqual(configurarOrcamento(config, 'orcamento_totais', { paginas: [6], ano: 2027 }, 30), { ...config, totais: '6', ano: '2027' })
  assert.deepEqual(configurarOrcamento(config, 'orcamento_receitas', { paginas: [10], ano: 2027 }, 30), { ...config, receitas: '10' })
  assert.deepEqual(configurarOrcamento(config, 'orcamento_totais', { paginas: [6], ano: null }, 30), { ...config, totais: '6' })
  assert.deepEqual(config, { ano: '2026', totais: '5', receitas: '8', despesas: '15' })
  assert.throws(() => configurarOrcamento(config, 'orcamento_totais', { paginas: [6,7] }, 30))
  assert.throws(() => configurarOrcamento(config, 'execucao_resumo', { paginas: [6] }, 30))
})
