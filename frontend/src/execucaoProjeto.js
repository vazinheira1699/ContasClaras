export const camposExecucao = {
  receita_prevista: 'Receita prevista sem saldo anterior',
  receita_cobrada: 'Receita cobrada sem saldo anterior',
  saldo_anterior: 'Saldo da gerência anterior',
  receita_prevista_com_saldo: 'Total previsto incluindo saldo anterior',
  receita_cobrada_com_saldo: 'Total cobrado apresentado incluindo saldo anterior',
  dotacoes_despesa: 'Dotações da despesa',
  despesa_paga: 'Despesa paga',
  saldo_execucao: 'Saldo de execução apresentado',
}

export function rotulosExecucao(dados) {
  return dados?.saldo_integrado_receita === false ? { ...camposExecucao,
    receita_prevista_com_saldo: 'Total previsto publicado sem saldo anterior',
    receita_cobrada_com_saldo: 'Total cobrado publicado sem saldo anterior',
  } : camposExecucao
}


export function conferirProjetoExecucao(projeto, documento, hashPdf) {
  if (![4, 5, 6].includes(projeto?.versao_formato) || projeto?.modo !== 'execucao' || !/^[a-f0-9]{64}$/.test(projeto.pdf_sha256 ?? '') || projeto.pdf_sha256 !== hashPdf) {
    throw new Error('Selecione um projeto de execução versão 4, 5 ou 6 associado a este PDF.')
  }
  const resumo = projeto.resumo
  const texto = (v, max) => typeof v === 'string' && v.length <= max
  const pagina = (p) => Number.isInteger(p) && p >= 1 && p <= documento.total_paginas
  if (!resumo || !Array.isArray(resumo.paginas) || !resumo.paginas.length || resumo.paginas.length > 8 ||
      resumo.paginas.some((p) => !pagina(p)) || new Set(resumo.paginas).size !== resumo.paginas.length) throw new Error('Páginas de origem inválidas.')
  const d = resumo.dados
  const fonte = (f) => f === null || (f && pagina(f.pagina) && resumo.paginas.includes(f.pagina) && texto(f.excerto, 2500) && f.excerto.trim())
  if (!d || !(d.entidade === null || texto(d.entidade, 140)) ||
      !(d.data_referencia === null || (texto(d.data_referencia, 10) && /^\d{4}-\d{2}-\d{2}$/.test(d.data_referencia) && !Number.isNaN(Date.parse(d.data_referencia)) && new Date(d.data_referencia).toISOString().slice(0, 10) === d.data_referencia)) ||
      !fonte(d.fonte_entidade) || !fonte(d.fonte_data) || !d.campos ||
      !Array.isArray(d.observacoes) || d.observacoes.length > 30 || d.observacoes.some((o) => !texto(o, 2500))) throw new Error('Metadados do resumo inválidos.')
  const revistos = {}
  const integrado = d.saldo_integrado_receita ?? true
  if (typeof integrado !== 'boolean' || (d.fonte_saldo_nao_integrado != null && !fonte(d.fonte_saldo_nao_integrado)) ||
      (!integrado && !d.fonte_saldo_nao_integrado)) throw new Error('Falta uma fonte válida para o âmbito do saldo anterior.')
  for (const chave of Object.keys(camposExecucao)) {
    const c = d.campos[chave]
    if (!c || !(c.valor === null || texto(c.valor, 30)) || !fonte(c.fonte)) throw new Error(`Campo inválido: ${camposExecucao[chave]}.`)
    revistos[chave] = { valor: c.valor, fonte: c.fonte }
  }
  return { ficheiro: documento.ficheiro, paginas: resumo.paginas,
    dados: { entidade: d.entidade, fonte_entidade: d.fonte_entidade, data_referencia: d.data_referencia,
      fonte_data: d.fonte_data, campos: revistos, observacoes: d.observacoes,
      saldo_integrado_receita: integrado, fonte_saldo_nao_integrado: d.fonte_saldo_nao_integrado ?? null }, estado: 'Por rever' }
}



export function conferirCategoriasExecucao(projeto, documento, resumo) {
  const resultado = { receitas: null, despesas: null }
  if (projeto.versao_formato === 4) return resultado
  if (!projeto.categorias || typeof projeto.categorias !== 'object' || Array.isArray(projeto.categorias)) throw new Error('Categorias de execução inválidas.')
  const texto = (v, max) => typeof v === 'string' && v.length <= max
  const pagina = (p) => Number.isInteger(p) && p >= 1 && p <= documento.total_paginas
  for (const tipo of ['receitas', 'despesas']) {
    const g = projeto.categorias[tipo]
    if (g == null) continue
    if (g.tipo !== tipo || !Array.isArray(g.paginas) || !g.paginas.length || g.paginas.length > 8 ||
        g.paginas.some((p) => !pagina(p)) || new Set(g.paginas).size !== g.paginas.length ||
        g.data_referencia !== resumo.dados.data_referencia || g.entidade !== resumo.dados.entidade ||
        !Array.isArray(g.rubricas) || g.rubricas.length > 30 || !Array.isArray(g.observacoes) ||
        g.observacoes.length > 30 || g.observacoes.some((o) => !texto(o, 2500))) throw new Error(`Metadados dos capítulos de ${tipo} inválidos.`)
    const fonte = (f) => f === null || (f && pagina(f.pagina) && g.paginas.includes(f.pagina) && texto(f.excerto, 2500) && f.excerto.trim())
    if (!fonte(g.fonte_entidade) || !fonte(g.fonte_data)) throw new Error('Fontes dos capítulos inválidas.')
    const codigosFonte = g.codigos_fonte ?? []
    if (!Array.isArray(codigosFonte) || codigosFonte.length > 30 || codigosFonte.some((c) => typeof c !== 'string' || !/^[0-9]{2}$/.test(c)) || new Set(codigosFonte).size !== codigosFonte.length) throw new Error('Códigos da tabela de origem inválidos.')
    const rubricas = g.rubricas.map((r) => {
      if (!r || !texto(r.codigo, 10) || !/^[0-9]{2}0{0,8}$/.test(r.codigo) || !texto(r.designacao, 140) ||
          !(r.previsto === null || texto(r.previsto, 30)) || !(r.executado === null || texto(r.executado, 30)) || !fonte(r.fonte)) throw new Error('Um dos capítulos tem formato inválido.')
      return { codigo: r.codigo, designacao: r.designacao, previsto: r.previsto, executado: r.executado, fonte: r.fonte }
    })
    resultado[tipo] = { ficheiro: documento.ficheiro, tipo, paginas: g.paginas, entidade: g.entidade,
      fonte_entidade: g.fonte_entidade, data_referencia: g.data_referencia, fonte_data: g.fonte_data,
      rubricas, codigos_fonte: codigosFonte, observacoes: g.observacoes, verificacao: null }
  }
  return resultado
}

export function numeroExecucao(valor) {
  if (typeof valor !== 'string') return NaN
  const t = valor.trim().replace(/[\u00a0\u202f]/g, ' ')
  if (!/^-?(?:[0-9]+|[0-9]{1,3}(?: [0-9]{3})+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]{1,2})?$/.test(t)) return NaN
  return Number(t.replace(/[ .]/g, '').replace(',', '.'))
}

// A revisão humana e as verificações aritméticas são estados independentes.
// Ambos são necessários para exportar; assinalar a revisão não valida cálculos.
export function pendenciasExportacaoExecucao(validacao, categorias, mapasSolicitados = false, mapas = null) {
  const pendencias = []
  if (!validacao) pendencias.push('Verifique os cálculos do resumo.')
  else if (!validacao.coincide) pendencias.push('Corrija as diferenças nos totais ou no saldo, indicadas na Conferência dos totais.')
  if (categorias.receitas || categorias.despesas) {
    for (const tipo of ['receitas', 'despesas']) {
      const grupo = categorias[tipo]
      if (!grupo) pendencias.push(`Extraia os capítulos de ${tipo}, ou remova ambos os grupos para apresentar só os totais.`)
      else if (!grupo.verificacao) pendencias.push(`Verifique as duas somas dos capítulos de ${tipo}.`)
      else if (!grupo.verificacao.coincide) pendencias.push(`Corrija os capítulos de ${tipo}: uma ou ambas as somas não coincidem com o resumo.`)
    }
  }
  if (mapasSolicitados) {
    if (!mapas) pendencias.push('Confira novamente os mapas detalhados, ou retire essa conferência da apresentação.')
    else if (!mapas.resultado?.coincide) pendencias.push('Reveja as diferenças entre os mapas detalhados e o resumo.')
  }
  return pendencias
}

export function conferirEstadoMapas(projeto) {
  if (projeto.versao_formato !== 6) return null
  const c = projeto.conferencia_mapas
  if (!c || typeof c.solicitados !== 'boolean') throw new Error('Estado de conferência dos mapas inválido.')
  const paginas = {}
  for (const tipo of ['receitas', 'despesas']) {
    const valor = c.paginas?.[tipo]
    if (typeof valor !== 'string' || valor.length > 100) throw new Error('Seleção de páginas dos mapas inválida.')
    // São entradas editáveis, não páginas já verificadas; o servidor valida-as ao ler o PDF.
    paginas[tipo] = valor
  }
  // Os resultados guardados nunca são reutilizados como uma validação atual.
  return { solicitados: c.solicitados, paginas }
}
