import test from 'node:test'
import assert from 'node:assert/strict'
import { conferirProjetoExecucaoAutomatica, pendenciasExecucaoAutomatica } from './execucaoAutomaticaProjeto.js'

test('confirmar revisão não ignora diferenças dos capítulos ou mapas', () => {
  const a = { pendencias: [], preparado: true, validacao: { coincide: true }, categorias: { receitas: { verificacao: { coincide: true } }, despesas: { verificacao: { coincide: true } } }, conferencia_mapas: { resultado: { coincide: true } } }
  assert.ok(pendenciasExecucaoAutomatica(a, false).length)
  assert.deepEqual(pendenciasExecucaoAutomatica(a, true), [])
  a.conferencia_mapas.resultado.coincide = false
  assert.ok(pendenciasExecucaoAutomatica(a, true).length)
  a.conferencia_mapas = null; a.categorias.receitas.verificacao = null
  assert.ok(pendenciasExecucaoAutomatica(a, true).length)
})
test('JSON v8 associa ao original e não restaura dados ou provas guardadas', () => {
  const hash = 'a'.repeat(64), p = { versao_formato: 8, modo: 'execucao_automatica', pdf_sha256: hash, confirmado: true, analise: { preparado: true } }
  const r = conferirProjetoExecucaoAutomatica(p, hash)
  assert.equal(r.confirmado, undefined); assert.equal(r.analise, undefined)
  assert.throws(() => conferirProjetoExecucaoAutomatica(p, 'b'.repeat(64)))
  assert.throws(() => conferirProjetoExecucaoAutomatica({ ...p, versao_formato: 6 }, hash))
})
