import test from 'node:test'
import assert from 'node:assert/strict'
import { camposExecucao, conferirProjetoExecucao, rotulosExecucao } from './execucaoProjeto.js'

const hash = 'a'.repeat(64)
function projeto() {
  return { versao_formato: 4, modo: 'execucao', pdf_sha256: hash, resumo: {
    ficheiro: 'original.pdf', paginas: [2, 3, 4, 5], dados: {
      entidade: 'Sousel', fonte_entidade: { pagina: 2, excerto: 'Sousel' },
      data_referencia: '2026-08-31', fonte_data: { pagina: 2, excerto: '31 de agosto de 2026' },
      observacoes: [], campos: Object.fromEntries(Object.keys(camposExecucao).map((k) => [k, { valor: '0,00', fonte: { pagina: 2, excerto: '0,00' } }])),
    }, verificacao: { coincide: true },
  } }
}
const documento = { ficheiro: 'renomeado.pdf', total_paginas: 25 }
test('JSON conserva âmbito do saldo, exige fonte e usa rótulos adequados sem inventar totais', () => {
  const p = projeto()
  assert.equal(conferirProjetoExecucao(p, documento, hash).dados.saldo_integrado_receita, true)
  p.resumo.dados.saldo_integrado_receita = false
  assert.throws(() => conferirProjetoExecucao(p, documento, hash))
  p.resumo.dados.fonte_saldo_nao_integrado = { pagina: 2, excerto: '1600000000 Saldo da gerência anterior na posse 0,00 0,00 0,00 100%' }
  const r = conferirProjetoExecucao(p, documento, hash)
  assert.equal(r.dados.saldo_integrado_receita, false)
  assert.deepEqual(r.dados.fonte_saldo_nao_integrado, p.resumo.dados.fonte_saldo_nao_integrado)
  assert.match(rotulosExecucao(r.dados).receita_prevista_com_saldo, /sem saldo anterior/)
  assert.match(rotulosExecucao({}).receita_prevista_com_saldo, /incluindo/)
  p.resumo.dados.saldo_integrado_receita = 'false'
  assert.throws(() => conferirProjetoExecucao(p, documento, hash))
})
test('importação associa ao conteúdo do PDF e descarta verificações antigas', () => {
  const p = projeto()
  const r = conferirProjetoExecucao(p, documento, hash)
  assert.equal(r.ficheiro, 'renomeado.pdf')
  assert.equal(r.estado, 'Por rever')
  assert.equal(r.verificacao, undefined)
  assert.equal(r.dados.campos.receita_cobrada.valor, '0,00')
})
test('PDF diferente ou versão desconhecida não é importado', () => {
  assert.throws(() => conferirProjetoExecucao(projeto(), documento, 'b'.repeat(64)))
  const p = projeto(); p.versao_formato = 7
  assert.throws(() => conferirProjetoExecucao(p, documento, hash))
})

test('versão 6 conserva seleção dos mapas mas descarta validações guardadas', async () => {
  const { conferirEstadoMapas } = await import('./execucaoProjeto.js')
  const p = projeto(); p.versao_formato = 6
  p.conferencia_mapas = { solicitados: true, paginas: { receitas: '10,11,12,13', despesas: '15,16,17,18,19' }, dados: { resultado: { coincide: true } } }
  assert.equal(conferirProjetoExecucao(p, documento, hash).estado, 'Por rever')
  assert.deepEqual(conferirEstadoMapas(p), { solicitados: true, paginas: p.conferencia_mapas.paginas })
  p.conferencia_mapas.paginas.receitas = ''
  assert.equal(conferirEstadoMapas(p).paginas.receitas, '') // Entrada editável; não é uma conferência aprovada.
  p.conferencia_mapas.solicitados = 'true'
  assert.throws(() => conferirEstadoMapas(p))
  p.versao_formato = 5
  assert.equal(conferirEstadoMapas(p), null)
})

test('conferência pedida e posteriormente invalidada impede a exportação', async () => {
  const { pendenciasExportacaoExecucao } = await import('./execucaoProjeto.js')
  const v = { coincide: true }, c = { receitas: null, despesas: null }
  assert.equal(pendenciasExportacaoExecucao(v, c, true, null).length, 1)
  assert.equal(pendenciasExportacaoExecucao(v, c, true, { resultado: { coincide: false } }).length, 1)
  assert.deepEqual(pendenciasExportacaoExecucao(v, c, true, { resultado: { coincide: true } }), [])
  assert.deepEqual(pendenciasExportacaoExecucao(v, c, false, null), [])
})
test('páginas inexistentes, repetidas e fontes fora da seleção são rejeitadas', () => {
  for (const paginas of [[2, 26], [2, 2], []]) {
    const p = projeto(); p.resumo.paginas = paginas
    assert.throws(() => conferirProjetoExecucao(p, documento, hash))
  }
  const p = projeto(); p.resumo.dados.campos.receita_cobrada.fonte.pagina = 25
  assert.throws(() => conferirProjetoExecucao(p, documento, hash))
})
test('data impossível é rejeitada; montante ausente mantém-se ausente', () => {
  const p = projeto(); p.resumo.dados.data_referencia = '2026-02-31'
  assert.throws(() => conferirProjetoExecucao(p, documento, hash))
  p.resumo.dados.data_referencia = null
  p.resumo.dados.campos.receita_cobrada = { valor: null, fonte: null }
  assert.equal(conferirProjetoExecucao(p, documento, hash).dados.campos.receita_cobrada.valor, null)
})

test('versão 5 preserva capítulos e elimina verificações antigas', async () => {
  const { conferirCategoriasExecucao } = await import('./execucaoProjeto.js')
  const p = projeto(); p.versao_formato = 5
  const fonte = { pagina: 2, excerto: 'Sousel 31 de agosto de 2026 0,00 0,00' }
  p.categorias = { receitas: { tipo: 'receitas', paginas: [2], entidade: 'Sousel', fonte_entidade: fonte,
    data_referencia: '2026-08-31', fonte_data: fonte, observacoes: [], verificacao: { coincide: true },
    rubricas: [{ codigo: '01', designacao: 'Impostos', previsto: '0,00', executado: '0,00', fonte }] }, despesas: null }
  const r = conferirProjetoExecucao(p, documento, hash)
  const c = conferirCategoriasExecucao(p, documento, r)
  assert.equal(c.receitas.verificacao, null)
  assert.equal(c.receitas.ficheiro, 'renomeado.pdf')
  assert.equal(c.receitas.rubricas[0].executado, '0,00')
  p.categorias.receitas.data_referencia = '2025-08-31'
  assert.throws(() => conferirCategoriasExecucao(p, documento, r))
  p.versao_formato = 4
  assert.deepEqual(conferirCategoriasExecucao(p, documento, r), { receitas: null, despesas: null })
})

test('gráficos recusam números ambíguos e conservam zeros', async () => {
  const { numeroExecucao } = await import('./execucaoProjeto.js')
  assert.equal(numeroExecucao('66 613,26'), 66613.26)
  assert.equal(numeroExecucao('66.613,26'), 66613.26)
  assert.equal(numeroExecucao('0,00'), 0)
  assert.ok(Number.isNaN(numeroExecucao('66613.26')))
  assert.ok(Number.isNaN(numeroExecucao(null)))
})

test('assinalar revisão não substitui os cálculos necessários para exportar', async () => {
  const { pendenciasExportacaoExecucao } = await import('./execucaoProjeto.js')
  const semGrupos = { receitas: null, despesas: null }
  assert.equal(pendenciasExportacaoExecucao(null, semGrupos).length, 1)
  assert.equal(pendenciasExportacaoExecucao({ coincide: false }, semGrupos).length, 1)
  assert.deepEqual(pendenciasExportacaoExecucao({ coincide: true }, semGrupos), [])
  const receitas = { verificacao: { coincide: true } }
  assert.ok(pendenciasExportacaoExecucao({ coincide: true }, { receitas, despesas: null }).some((p) => p.includes('Extraia os capítulos de despesas')))
  assert.ok(pendenciasExportacaoExecucao({ coincide: true }, { receitas, despesas: { verificacao: null } }).some((p) => p.includes('Verifique as duas somas')))
  assert.ok(pendenciasExportacaoExecucao({ coincide: true }, { receitas, despesas: { verificacao: { coincide: false } } }).some((p) => p.includes('Corrija os capítulos de despesas')))
  assert.deepEqual(pendenciasExportacaoExecucao({ coincide: true }, { receitas, despesas: { verificacao: { coincide: true } } }), [])
})
