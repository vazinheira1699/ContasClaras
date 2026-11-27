import test from 'node:test'
import assert from 'node:assert/strict'
import { aplicarIdentidade, alterarCor, conferirIdentidade, ESTILO_INICIAL, estiloParaNovoDocumento, estiloParaPedido, retirarCor } from './estiloApresentacaoProjeto.js'

const hash = 'a'.repeat(64)
const identidade = { pdf_sha256: hash, encontrado: true, cores: [{ hex: '#e21c2d', proporcao: 0.07 }, { hex: '#FAE109', proporcao: 0.01 }], logotipo: 'data:image/png;base64,AAAA', nota: '' }

test('o estilo predefinido é o neutro e o pedido só leva campos aceites', () => {
  assert.deepEqual(estiloParaPedido(ESTILO_INICIAL), { tema: 'neutro' })
  assert.deepEqual(estiloParaPedido({ tema: 'classico', cores: ['#000000'] }), { tema: 'classico' })
  assert.deepEqual(estiloParaPedido({ tema: 'outro' }), { tema: 'neutro' })
  assert.deepEqual(estiloParaPedido({ tema: 'autarquia', cores: ['#1f5aa6', 'azul', '#000000', '#111111', '#222222'], logotipo: false, origem: hash }),
    { tema: 'autarquia', cores: ['#1F5AA6', '#000000', '#111111'], logotipo: false })
})

test('as cores do documento entram uma vez e não apagam as escolhas do utilizador', () => {
  let e = aplicarIdentidade({ ...ESTILO_INICIAL, tema: 'autarquia' }, identidade, hash)
  assert.deepEqual(e.cores, ['#E21C2D', '#FAE109']); assert.equal(e.logotipo, true)
  e = alterarCor(e, 0, '#2e7d32', hash)
  assert.deepEqual(aplicarIdentidade(e, identidade, hash).cores, ['#2E7D32', '#FAE109'])
  assert.deepEqual(retirarCor(e, 1, hash).cores, ['#2E7D32'])
  assert.equal(alterarCor(e, 3, '#000000', hash), e)
  assert.equal(alterarCor(e, 0, 'vermelho', hash), e)
  const novo = estiloParaNovoDocumento(e)
  assert.equal(novo.tema, 'autarquia'); assert.deepEqual(novo.cores, []); assert.equal(novo.origem, null)
  assert.deepEqual(aplicarIdentidade(novo, { ...identidade, cores: [], logotipo: null }, 'b'.repeat(64)).cores, [])
})

test('a resposta das cores tem de corresponder ao documento carregado', () => {
  assert.equal(conferirIdentidade(identidade, hash), identidade)
  assert.throws(() => conferirIdentidade(identidade, 'b'.repeat(64)))
  assert.throws(() => conferirIdentidade({ ...identidade, cores: [{ hex: 'red' }] }, hash))
  assert.throws(() => conferirIdentidade({ ...identidade, logotipo: 'https://exemplo.pt/logo.png' }, hash))
})
