// Aplicar sugestões só altera a configuração da próxima operação; nunca os
// montantes revistos. A conferência dos mapas é invalidada pelo seu formulário.
export function paginasSugeridas(candidato, total, limite = 8) {
  const ps = candidato?.paginas
  if (!Array.isArray(ps) || !ps.length || ps.length > limite ||
      new Set(ps).size !== ps.length || ps.some((p) => !Number.isInteger(p) || p < 1 || p > total)) {
    throw new Error('A sugestão excede o limite de páginas ou contém páginas inválidas. Ajuste a seleção manualmente.')
  }
  return ps.join(',')
}

export function configurarOrcamento(configuracao, secao, candidato, total) {
  const campo = { orcamento_totais: 'totais', orcamento_receitas: 'receitas', orcamento_despesas: 'despesas' }[secao]
  if (!campo) throw new Error('Secção de orçamento desconhecida.')
  const paginas = paginasSugeridas(candidato, total, 1)
  const ano = candidato.ano
  return { ...configuracao, [campo]: paginas,
    ...(campo === 'totais' && Number.isInteger(ano) && ano >= 1900 && ano <= 2200 ? { ano: String(ano) } : {}) }
}

// Preencher apenas candidatos únicos; ambiguidades ficam para revisão.
export function paginaAutomatica(identificacao, secao, total, limite = 8) {
  const candidatos = identificacao?.secoes?.[secao]
  if (candidatos?.length !== 1) return ''
  try { return paginasSugeridas(candidatos[0], total, limite) } catch { return '' }
}

export function orcamentoAutomatico(identificacao, total) {
  const config = { ano: '', totais: '', receitas: '', despesas: '' }
  for (const campo of ['totais', 'receitas', 'despesas']) config[campo] = paginaAutomatica(identificacao, 'orcamento_' + campo, total, 1)
  const anos = identificacao?.referencias?.filter((r) => r.tipo === 'ano_orcamento') ?? []
  if (anos.length === 1 && Number.isInteger(anos[0].valor) && anos[0].valor >= 1900 && anos[0].valor <= 2200) config.ano = String(anos[0].valor)
  return config
}
