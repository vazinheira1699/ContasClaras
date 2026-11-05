// Mesmo limite do servidor; a seleção usa sempre páginas físicas do PDF.
export function selecionarPaginasOcr(texto, total) {
  if (typeof texto !== 'string' || !texto.trim() || texto.length > 120) {
    throw new Error('Indique páginas físicas, por exemplo 16,21,33-34.')
  }
  const paginas = new Set()
  for (const parte of texto.split(',')) {
    const m = /^\s*([0-9]{1,5})(?:\s*-\s*([0-9]{1,5}))?\s*$/.exec(parte)
    if (!m) throw new Error('Seleção inválida. Utilize números separados por vírgula ou intervalos como 33-34.')
    const inicio = Number(m[1]), fim = Number(m[2] ?? m[1])
    if (inicio < 1 || fim < inicio || fim > total) throw new Error(`As páginas devem estar entre 1 e ${total}, em intervalos crescentes.`)
    if (fim - inicio + 1 > 8) throw new Error('Selecione no máximo 8 páginas por operação.')
    for (let p = inicio; p <= fim; p++) paginas.add(p)
    if (paginas.size > 8) throw new Error('Selecione no máximo 8 páginas por operação.')
  }
  return [...paginas].sort((a, b) => a - b)
}

export function nomeCopiaOcr(nome) {
  return nome.replace(/(?:-ocr)?\.pdf$/i, '') + '-ocr.pdf'
}
