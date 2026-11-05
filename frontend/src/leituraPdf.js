// Resposta incremental: o utilizador vê o avanço durante PDFs longos.
export function descodificadorEventos(receber) {
  const decoder = new TextDecoder()
  let pendente = '', concluido = false
  function consumir(texto) {
    pendente += texto
    let fim
    while ((fim = pendente.indexOf('\n')) !== -1) {
      const linha = pendente.slice(0, fim).trim()
      pendente = pendente.slice(fim + 1)
      if (!linha) continue
      let evento
      try { evento = JSON.parse(linha) } catch { throw new Error('O servidor devolveu progresso inválido.') }
      if (evento.tipo === 'erro') throw new Error(evento.mensagem || 'Não foi possível concluir a leitura.')
      if (concluido) throw new Error('O servidor devolveu dados depois de concluir a leitura.')
      if (evento.tipo === 'concluido') {
        if (!evento.documento || !Number.isInteger(evento.documento.total_paginas) || !Array.isArray(evento.documento.paginas) ||
            evento.documento.paginas.length !== evento.documento.total_paginas) throw new Error('O documento recebido está incompleto.')
        concluido = true
      } else if (evento.tipo !== 'progresso') throw new Error('O servidor devolveu um evento desconhecido.')
      receber(evento)
    }
  }
  return {
    adicionar(bytes) { consumir(decoder.decode(bytes, { stream: true })) },
    terminar() {
      consumir(decoder.decode())
      if (pendente.trim() || !concluido) throw new Error('A ligação terminou antes de concluir a leitura do PDF. Tente novamente.')
    },
  }
}

export async function prepararPdf(ficheiro, progresso, signal) {
  const dados = new FormData()
  dados.append('ficheiro', ficheiro)
  const resposta = await fetch('/api/preparar-pdf', { method: 'POST', body: dados, signal })
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => null)
    throw new Error(typeof erro?.detail === 'string' ? erro.detail : `Não foi possível ler o PDF (${resposta.status}).`)
  }
  if (!resposta.body || !resposta.headers.get('Content-Type')?.startsWith('application/x-ndjson')) throw new Error('O servidor não suporta a leitura automática. Confirme que está atualizado.')
  let documento
  const parser = descodificadorEventos((e) => { if (e.tipo === 'concluido') documento = e.documento; else progresso(e) })
  const leitor = resposta.body.getReader()
  try {
    while (true) {
      const { done, value } = await leitor.read()
      if (done) break
      parser.adicionar(value)
    }
    parser.terminar()
    return documento
  } finally { await leitor.cancel().catch(() => {}); leitor.releaseLock() }
}
