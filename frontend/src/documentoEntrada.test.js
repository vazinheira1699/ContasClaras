import test from 'node:test'
import assert from 'node:assert/strict'
import { conferirConteudoDocumento, conferirProjetoBalanco, formatoDocumento, prepararBalancoExcel } from './documentoEntrada.js'

function ficheiro(nome, conteudo) { const b = new Blob([conteudo]); Object.defineProperty(b, 'name', { value: nome }); return b }

test('entrada distingue PDF e XLSX, verifica conteúdo e recusa extensões/limites indevidos', async () => {
  const pdf = ficheiro('Documento.PDF', '%PDF-1.7\n'), excel = ficheiro('Balanco.xlsx', new Uint8Array([80, 75, 3, 4, 0]))
  assert.equal(formatoDocumento(pdf), 'pdf'); assert.equal(formatoDocumento(excel), 'xlsx')
  await conferirConteudoDocumento(pdf, 'pdf'); await conferirConteudoDocumento(excel, 'xlsx')
  await assert.rejects(conferirConteudoDocumento(ficheiro('Falso.pdf', 'PK\x03\x04'), 'pdf'))
  await assert.rejects(conferirConteudoDocumento(ficheiro('Falso.xlsx', '%PDF-1.7'), 'xlsx'))
  for (const f of [{ name: 'macros.xlsm', size: 10 }, { name: 'antigo.xls', size: 10 }, { name: 'vazio.pdf', size: 0 }, { name: 'grande.xlsx', size: 11 * 1024 * 1024 }]) assert.throws(() => formatoDocumento(f))
})

test('projeto de balanço recupera só entidade do mesmo livro, sem provas nem confirmação', () => {
  const hash = 'a'.repeat(64), entidades = [{ id: '123456789' }]
  const p = { versao_formato: 10, modo: 'balanco_excel', sha256: hash, entidade: '123456789', analise: { preparado: true }, confirmado: true }
  assert.equal(conferirProjetoBalanco(p, hash, entidades), '123456789')
  assert.throws(() => conferirProjetoBalanco(p, 'b'.repeat(64), entidades))
  assert.throws(() => conferirProjetoBalanco({ ...p, entidade: '987654321' }, hash, entidades))
  assert.throws(() => conferirProjetoBalanco({ ...p, versao_formato: 7 }, hash, entidades))
})

test('resposta Excel de outro ficheiro não é aceite e o servidor recebe a entidade selecionada', async (t) => {
  const hash = 'a'.repeat(64), f = ficheiro('balanco.xlsx', new Uint8Array([80, 75, 3, 4]))
  t.mock.method(globalThis, 'fetch', async (_, p) => {
    assert.equal(p.body.get('entidade'), '123456789')
    return { ok: true, json: async () => ({ sha256: 'b'.repeat(64), tipo: 'balanco', formato: 'xlsx', entidades: [], alertas: [], pendencias: [] }) }
  })
  await assert.rejects(prepararBalancoExcel(f, hash, '123456789'), /não corresponde/)
})
