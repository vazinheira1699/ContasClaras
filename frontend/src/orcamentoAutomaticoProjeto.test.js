import test from 'node:test'
import assert from 'node:assert/strict'
import { conferirProjetoOrcamento, decisoesPendentesOrcamento, pendenciasOrcamento } from './orcamentoAutomaticoProjeto.js'

test('confirmar revisão não permite ignorar divergências ou dados em falta', () => {
  const a = { pendencias: [], alertas: [{ codigo: 'grafico_3', titulo: 'Divergência', bloqueia: true }] }
  assert.ok(pendenciasOrcamento(a, true, []).length)
  assert.ok(pendenciasOrcamento(a, false, ['grafico_3']).length)
  assert.deepEqual(pendenciasOrcamento(a, true, ['grafico_3']), [])
  a.pendencias.push('Capítulo por ler')
  assert.ok(pendenciasOrcamento(a, true, ['grafico_3']).length)
})
test('JSON só aceita o PDF correto e não restaura decisões nem provas guardadas', () => {
  const hash = 'a'.repeat(64), projeto = { versao_formato: 7, modo: 'orcamento_automatico', pdf_sha256: hash, confirmado: true, analise: { preparado: true } }
  const resultado = conferirProjetoOrcamento(projeto, hash)
  assert.equal(resultado.confirmado, undefined)
  assert.equal(resultado.analise, undefined)
  assert.throws(() => conferirProjetoOrcamento(projeto, 'b'.repeat(64)))
  assert.throws(() => conferirProjetoOrcamento({ ...projeto, versao_formato: 3 }, hash))
})

test('duas divergências exigem duas decisões explícitas antes da confirmação final', () => {
  const a = { preparado: true, pendencias: [], alertas: [
    { codigo: 'grafico_14', titulo: 'Gráfico divergente na página 14', bloqueia: true },
    { codigo: 'grafico_16', titulo: 'Gráfico divergente na página 16', bloqueia: true },
    { codigo: 'sem_comparacao', titulo: 'Comparação omitida', bloqueia: false },
  ] }
  assert.deepEqual(decisoesPendentesOrcamento(null, []), [])
  assert.equal(decisoesPendentesOrcamento(a, []).length, 2)
  assert.equal(pendenciasOrcamento(a, true, []).length, 2)
  assert.deepEqual(decisoesPendentesOrcamento(a, ['grafico_14']).map((x) => x.codigo), ['grafico_16'])
  assert.ok(pendenciasOrcamento(a, true, ['grafico_14']).length)
  const decisoes = ['grafico_14', 'grafico_16']
  assert.deepEqual(decisoesPendentesOrcamento(a, decisoes), [])
  assert.ok(pendenciasOrcamento(a, false, decisoes).length)
  assert.deepEqual(pendenciasOrcamento(a, true, decisoes), [])
  assert.equal(decisoesPendentesOrcamento(a, ['grafico_16']).length, 1)
  a.pendencias.push('Total por resolver')
  assert.ok(pendenciasOrcamento(a, true, decisoes).length)
})
