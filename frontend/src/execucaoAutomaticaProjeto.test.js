import test from 'node:test'
import assert from 'node:assert/strict'
import { aplicarRascunhoExecucaoAutomatica, conferirProjetoExecucaoAutomatica, decisoesPendentesExecucaoAutomatica, edicaoExecucaoAutomatica, invalidarExecucaoAutomatica, pendenciasExecucaoAutomatica } from './execucaoAutomaticaProjeto.js'
import { camposExecucao } from './execucaoProjeto.js'

test('confirmar revisão não ignora diferenças dos capítulos ou mapas', () => {
  const a = { pendencias: [], preparado: true, validacao: { coincide: true }, categorias: { receitas: { verificacao: { coincide: true } }, despesas: { verificacao: { coincide: true } } }, conferencia_mapas: { resultado: { coincide: true } } }
  assert.ok(pendenciasExecucaoAutomatica(a, false).length)
  assert.deepEqual(pendenciasExecucaoAutomatica(a, true), [])
  a.conferencia_mapas.resultado.coincide = false
  assert.ok(pendenciasExecucaoAutomatica(a, true).length)
  a.conferencia_mapas = null; a.categorias.receitas.verificacao = null
  assert.ok(pendenciasExecucaoAutomatica(a, true).length)
})
test('alerta bloqueante exige a decisão antes de exportar, mesmo com a revisão confirmada', () => {
  const a = { pendencias: [], preparado: true, validacao: { coincide: true }, categorias: { receitas: { verificacao: { coincide: true } }, despesas: { verificacao: { coincide: true } } }, conferencia_mapas: { resultado: { coincide: true } },
    alertas: [{ codigo: 'data_mapas_diferente', titulo: 'Data dos mapas diferente da data do relatório', bloqueia: true }, { codigo: 'informativo', titulo: 'Só informação', bloqueia: false }] }
  assert.deepEqual(decisoesPendentesExecucaoAutomatica(a, []).map((x) => x.codigo), ['data_mapas_diferente'])
  assert.equal(pendenciasExecucaoAutomatica(a, true).length, 1)
  assert.match(pendenciasExecucaoAutomatica(a, true)[0], /Data dos mapas/)
  assert.equal(pendenciasExecucaoAutomatica(a, true, ['outra']).length, 1)
  assert.deepEqual(pendenciasExecucaoAutomatica(a, true, ['data_mapas_diferente']), [])
  assert.ok(pendenciasExecucaoAutomatica(a, false, ['data_mapas_diferente']).length)
})
test('JSON v8 associa ao original e não restaura dados ou provas guardadas', () => {
  const hash = 'a'.repeat(64), p = { versao_formato: 8, modo: 'execucao_automatica', pdf_sha256: hash, confirmado: true, analise: { preparado: true } }
  const r = conferirProjetoExecucaoAutomatica(p, hash)
  assert.equal(r.confirmado, undefined); assert.equal(r.analise, undefined)
  assert.throws(() => conferirProjetoExecucaoAutomatica(p, 'b'.repeat(64)))
  assert.throws(() => conferirProjetoExecucaoAutomatica({ ...p, versao_formato: 6 }, hash))
})

function analise() {
  const fonte = { pagina: 2, excerto: 'Linha financeira 100,00 50,00' }
  const grupo = { paginas: [2], rubricas: [{ codigo: '0100000000', designacao: 'Capítulo', previsto: '100,00', executado: '50,00', fonte }], verificacao: { coincide: true } }
  return { assinatura: 'a'.repeat(64), preparado: true, pendencias: [], validacao: { coincide: true }, resumo: { dados: { entidade: 'Exemplo', campos: Object.fromEntries(Object.keys(camposExecucao).map((c) => [c, { valor: '100,00', fonte }])) } }, categorias: { receitas: structuredClone(grupo), despesas: structuredClone(grupo) }, conferencia_mapas: { mapas: { dados: 'originais' }, resultado: { coincide: true } } }
}

test('editar retira todas as provas antigas e bloqueia exportação mesmo com confirmação', () => {
  const a = analise(), r = invalidarExecucaoAutomatica(a)
  assert.equal(r.preparado, false); assert.equal(r.por_validar, true)
  assert.equal(r.validacao, null); assert.equal(r.categorias.receitas.verificacao, null)
  assert.equal(r.categorias.despesas.verificacao, null); assert.equal(r.conferencia_mapas.resultado, null)
  assert.equal(r.assinatura_origem, a.assinatura)
  assert.ok(pendenciasExecucaoAutomatica(r, true).length)
  assert.equal(a.preparado, true); assert.equal(a.conferencia_mapas.resultado.coincide, true)
  assert.equal(invalidarExecucaoAutomatica({ ...r, assinatura: 'b'.repeat(64) }).assinatura_origem, a.assinatura)
})

test('JSON v9 preserva apenas a edição como rascunho e obriga nova validação', () => {
  const a = analise(), e = edicaoExecucaoAutomatica(a)
  e.campos.receita_prevista.valor = '120,00'; e.despesas['0100000000'].executado = ''
  const p = { versao_formato: 9, modo: 'execucao_automatica', pdf_sha256: 'c'.repeat(64), edicao: e, confirmado: true, analise: { preparado: true }, mapas: { falso: true } }
  const lido = conferirProjetoExecucaoAutomatica(p, p.pdf_sha256)
  assert.equal(lido.confirmado, undefined); assert.equal(lido.analise, undefined)
  const r = aplicarRascunhoExecucaoAutomatica(a, lido.edicao)
  assert.equal(r.resumo.dados.campos.receita_prevista.valor, '120,00')
  assert.equal(r.categorias.despesas.rubricas[0].executado, '')
  assert.equal(r.resumo.dados.entidade, 'Exemplo'); assert.equal(r.por_validar, true)
  assert.ok(pendenciasExecucaoAutomatica(r, true).length)
  assert.equal(a.resumo.dados.campos.receita_prevista.valor, '100,00')
  assert.throws(() => conferirProjetoExecucaoAutomatica(p, 'd'.repeat(64)))
  delete e.receitas['0100000000']
  assert.throws(() => aplicarRascunhoExecucaoAutomatica(a, e))
  e.campos.receita_prevista.fonte.excerto = 'x'.repeat(2501)
  assert.throws(() => conferirProjetoExecucaoAutomatica(p, p.pdf_sha256))
})
