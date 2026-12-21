// Regras do percurso único no browser. O servidor volta a conferir tudo.
export const MAX_PONTOS = 5
export const MAX_CARACTERES_PONTO = 260
export const MAX_TITULO = 90

export function mensagemProgresso(e) {
  if (!e) return 'A abrir o documento…'
  if (e.fase === 'reconhecimento') return `A reconhecer conteúdo visual — ${e.concluidas_ocr} de ${e.total_ocr} páginas necessárias concluídas.`
  if (e.fase === 'inspecao') return `A examinar o documento — página ${e.pagina} de ${e.total}.`
  return e.mensagem || 'A preparar o documento…'
}

// Resposta incremental (uma linha JSON por evento).
export function descodificador(receber) {
  const decoder = new TextDecoder()
  let pendente = '', final = null
  function consumir(texto) {
    pendente += texto
    let fim
    while ((fim = pendente.indexOf('\n')) !== -1) {
      const linha = pendente.slice(0, fim).trim()
      pendente = pendente.slice(fim + 1)
      if (!linha) continue
      let evento
      try { evento = JSON.parse(linha) } catch { throw new Error('O servidor devolveu progresso inválido.') }
      if (evento.tipo === 'erro') throw new Error(evento.mensagem || 'Não foi possível ler o documento.')
      if (final) throw new Error('O servidor devolveu dados depois de concluir a leitura.')
      if (evento.tipo === 'concluido') {
        if (!evento.analise || !Array.isArray(evento.analise.valores)) throw new Error('A leitura recebida está incompleta.')
        final = evento
      } else if (evento.tipo === 'escolher_entidade') {
        if (!Array.isArray(evento.opcoes) || !evento.opcoes.length) throw new Error('A lista de entidades está vazia.')
        final = evento
      } else if (evento.tipo !== 'progresso') throw new Error('O servidor devolveu um evento desconhecido.')
      receber(evento)
    }
  }
  return {
    adicionar(bytes) { consumir(decoder.decode(bytes, { stream: true })) },
    terminar() {
      consumir(decoder.decode())
      if (pendente.trim() || !final) throw new Error('A ligação terminou antes de concluir a leitura. Tente novamente.')
      return final
    },
  }
}

export async function lerDocumentoIA(ficheiro, entidade, progresso, signal) {
  const dados = new FormData()
  dados.append('ficheiro', ficheiro)
  if (entidade) dados.append('entidade', entidade)
  const r = await fetch('/api/documento-ia/ler', { method: 'POST', body: dados, signal })
  if (!r.ok) {
    const erro = await r.json().catch(() => null)
    throw new Error(typeof erro?.detail === 'string' ? erro.detail : `Não foi possível ler o documento (${r.status}).`)
  }
  const parser = descodificador((e) => { if (e.tipo === 'progresso') progresso(e) })
  const leitor = r.body.getReader()
  try {
    while (true) {
      const { done, value } = await leitor.read()
      if (done) break
      parser.adicionar(value)
    }
    return parser.terminar()
  } finally { await leitor.cancel().catch(() => {}); leitor.releaseLock() }
}

const CAMPOS = ['rotulo', 'valor', 'unidade', 'grupo', 'pagina', 'excerto']

export function linhaDeValor(v) {
  return { id: v.id, rotulo: v.rotulo, valor: v.valor, unidade: v.unidade, grupo: v.grupo, pagina: v.fonte.pagina,
    excerto: v.fonte.excerto, titulo: v.fonte.titulo, estado: v.estado, erro: v.erro, aviso: v.aviso || null,
    confirmar: v.confirmar || null, remover: false, novo: false }
}

export function linhasIniciais(analise) {
  return analise.valores.map(linhaDeValor)
}

// Depois de conferir no servidor: atualiza estado, valor normalizado e excerto, sem perder as linhas retiradas.
export function atualizarLinhas(linhas, analise) {
  const porId = new Map(analise.valores.map((v) => [v.id, v]))
  return linhas.map((l) => {
    const v = porId.get(l.id)
    return v && !l.remover ? { ...linhaDeValor(v), novo: l.novo } : l
  })
}

export function linhasParaRevisao(linhas) {
  return linhas.map((l) => ({ id: l.id, rotulo: l.rotulo.trim(), valor: l.valor.trim(), unidade: l.unidade.trim(), grupo: l.grupo.trim(),
    pagina: Number(l.pagina), excerto: l.excerto, remover: Boolean(l.remover) }))
}

// Há alterações por conferir quando o que está no ecrã difere da última análise do servidor.
export function haAlteracoes(linhas, analise) {
  const porId = new Map(analise.valores.map((v) => [v.id, linhaDeValor(v)]))
  return linhas.some((l) => {
    const v = porId.get(l.id)
    if (l.remover) return Boolean(v)
    return !v || CAMPOS.some((c) => String(v[c]) !== String(l[c]))
  })
}

export function novaLinha(linhas, pagina = 1) {
  let n = 1
  while (linhas.some((l) => l.id === `valor_acrescentado_${n}`)) n += 1
  return { id: `valor_acrescentado_${n}`, rotulo: '', valor: '', unidade: 'EUR', grupo: '', pagina, excerto: '', titulo: '',
    estado: 'novo', erro: null, remover: false, novo: true }
}

export function intervalos(numeros) {
  const ns = [...new Set(numeros)].sort((a, b) => a - b)
  const partes = []
  for (let i = 0; i < ns.length; i++) {
    let j = i
    while (j + 1 < ns.length && ns[j + 1] === ns[j] + 1) j++
    partes.push(j > i ? `${ns[i]}–${ns[j]}` : `${ns[i]}`)
    i = j
  }
  return partes.join(', ')
}

export function unidadeTexto(u) {
  return u === 'EUR' ? ' €' : u === '%' ? '%' : u ? ` ${u}` : ''
}

export function usoTexto(uso) {
  if (!uso) return ''
  const guardado = uso.novas === 0 ? ' (resultado já guardado, sem nova leitura)' : ''
  return `IA local ${uso.modelo}: ${uso.chamadas} pedidos, ${String(uso.segundos).replace('.', ',')} s${guardado}.`
}

export const SECOES_ANALISE = [['receita', 'De onde vem a receita'], ['despesa', 'Em que se aplica a despesa'], ['execucao', 'Execução do orçamento'],
  ['saldo', 'Saldo e tesouraria'], ['investimento', 'Investimento'], ['comparacao', 'Evolução'], ['conclusao', 'Em conclusão']]
export const MAX_SECAO = 600

export function textoInicial(resposta) {
  return { titulo: resposta.titulo, pontos: [...resposta.pontos], secoes: { ...(resposta.secoes ?? {}) }, comparacoes: resposta.comparacoes ?? [],
    numeros_nao_conferidos: resposta.numeros_nao_conferidos ?? [], aviso: resposta.aviso ?? null,
    numeros_confirmados: false, editado: false, uso: resposta.uso ?? null }
}

export function pendenciasAnalise(texto) {
  if (!texto) return []
  const ps = []
  const pontos = texto.pontos.map((p) => p.trim()).filter(Boolean)
  if (!texto.titulo.trim() || texto.titulo.trim().length > MAX_TITULO) ps.push(`A análise precisa de um título (máximo ${MAX_TITULO} caracteres).`)
  if (!pontos.length || pontos.length > MAX_PONTOS || pontos.some((p) => p.length > MAX_CARACTERES_PONTO)) ps.push(`A análise tem de ter entre 1 e ${MAX_PONTOS} pontos com até ${MAX_CARACTERES_PONTO} caracteres cada.`)
  if (Object.values(texto.secoes ?? {}).some((s) => (s ?? '').trim().length > MAX_SECAO)) ps.push(`Cada comentário da análise tem no máximo ${MAX_SECAO} caracteres.`)
  if (texto.numeros_nao_conferidos.length && !texto.numeros_confirmados) ps.push('Corrija ou confirme os números da análise que não constam dos valores confirmados.')
  return ps
}

export function analiseParaPedido(texto) {
  if (!texto) return null
  const secoes = Object.fromEntries(SECOES_ANALISE.map(([k]) => [k, (texto.secoes?.[k] ?? '').trim()]))
  return { titulo: texto.titulo.trim(), pontos: texto.pontos.map((p) => p.trim()).filter(Boolean), secoes, numeros_confirmados: texto.numeros_confirmados }
}

// Confirmações exigidas pelo servidor: contas que não coincidem e valores assinalados.
export function decisoesExigidas(analise) {
  return analise.decisoes_exigidas ?? []
}

const MENSAGENS_DECISAO = {
  conta: 'Confirme cada conta que não coincide.',
  valor: 'Confirme no documento cada valor assinalado, ou corrija-o.',
}

export function pendenciasExportacao({ analise, alteracoes, confirmado, decisoes, texto }) {
  const ps = []
  if (alteracoes) ps.push('Confira as alterações aos valores antes de continuar.')
  ps.push(...analise.pendencias)
  const tipos = new Set(decisoesExigidas(analise).filter((d) => !decisoes.includes(d.id)).map((d) => d.tipo))
  for (const [tipo, mensagem] of Object.entries(MENSAGENS_DECISAO)) if (tipos.has(tipo)) ps.push(mensagem)
  if (!confirmado) ps.push('Confirme que reviu no documento os valores, as fontes e o período.')
  ps.push(...pendenciasAnalise(texto))
  return ps
}
