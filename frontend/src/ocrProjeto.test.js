import test from 'node:test'
import assert from 'node:assert/strict'
import { nomeCopiaOcr, selecionarPaginasOcr } from './ocrProjeto.js'

test('OCR seleciona páginas físicas, ordena e elimina duplicadas', () => {
  assert.deepEqual(selecionarPaginasOcr(' 21,16,33-34,16 ', 188), [16,21,33,34])
  assert.deepEqual(selecionarPaginasOcr('1-8,1', 8), [1,2,3,4,5,6,7,8])
})
test('OCR rejeita seleção vazia, ambígua, fora do documento e demasiado longa', () => {
  for (const s of ['', '1,', '1.5', '2;3', '0', '-1', '189', '3-2', '1-9', '1-8,10', '1'.repeat(121)]) {
    assert.throws(() => selecionarPaginasOcr(s, 188), Error, s)
  }
})
test('cópia OCR é distinta do original e pode receber mais páginas sem acumular sufixos', () => {
  assert.equal(nomeCopiaOcr('Orçamento.PDF'), 'Orçamento-ocr.pdf')
  assert.equal(nomeCopiaOcr('Orçamento-ocr.pdf'), 'Orçamento-ocr.pdf')
})
