import { camposExecucao } from './execucaoProjeto.js'

export function edicaoExecucaoAutomatica(analise) {
  if (!analise?.resumo || !analise.categorias.receitas || !analise.categorias.despesas) return null
  const fonte = (f) => f && { pagina: f.pagina, excerto: f.excerto }
  const campos = Object.fromEntries(Object.keys(camposExecucao).map((c) => [c, { valor: analise.resumo.dados.campos[c].valor, fonte: fonte(analise.resumo.dados.campos[c].fonte) }]))
  const grupos = Object.fromEntries(['receitas', 'despesas'].map((tipo) => [tipo, Object.fromEntries(analise.categorias[tipo].rubricas.map((r) => [r.codigo, { previsto: r.previsto, executado: r.executado, fonte: fonte(r.fonte) }]))]))
  return { campos, ...grupos }
}

export function invalidarExecucaoAutomatica(analise) {
  return { ...analise, assinatura_origem: analise.assinatura_origem ?? analise.assinatura,
    por_validar: true, preparado: false, pendencias: [], validacao: null,
    categorias: Object.fromEntries(Object.entries(analise.categorias).map(([t, g]) => [t, { ...g, verificacao: null }])),
    conferencia_mapas: analise.conferencia_mapas && { ...analise.conferencia_mapas, resultado: null },
    nota: 'Valores editados por validar. Confirme as fontes e volte a validar antes de gerar a apresentação.' }
}

function conferirEdicao(edicao) {
  const objeto = (v) => v && typeof v === 'object' && !Array.isArray(v)
  const fonte = (f) => objeto(f) && Number.isInteger(f.pagina) && f.pagina >= 1 && f.pagina <= 500 && typeof f.excerto === 'string' && f.excerto.length <= 2500
  const texto = (v) => typeof v === 'string' && v.length <= 30
  if (!objeto(edicao) || !objeto(edicao.campos) || Object.keys(edicao.campos).sort().join() !== Object.keys(camposExecucao).sort().join()) throw new Error('A edição guardada não contém os oito campos do resumo.')
  const campos = Object.fromEntries(Object.keys(camposExecucao).map((c) => {
    const v = edicao.campos[c]
    if (!objeto(v) || !texto(v.valor) || !fonte(v.fonte)) throw new Error('Um valor ou fonte do resumo guardado é inválido.')
    return [c, { valor: v.valor, fonte: { pagina: v.fonte.pagina, excerto: v.fonte.excerto } }]
  }))
  const grupos = Object.fromEntries(['receitas', 'despesas'].map((t) => {
    if (!objeto(edicao[t]) || Object.keys(edicao[t]).length > 30) throw new Error('Capítulos guardados inválidos.')
    return [t, Object.fromEntries(Object.entries(edicao[t]).map(([c, r]) => {
      if (!/^[0-9]{2}0{8}$/.test(c) || !objeto(r) || !texto(r.previsto) || !texto(r.executado) || !fonte(r.fonte)) throw new Error('Um capítulo ou fonte guardado é inválido.')
      return [c, { previsto: r.previsto, executado: r.executado, fonte: { pagina: r.fonte.pagina, excerto: r.fonte.excerto } }]
    }))]
  }))
  return { campos, ...grupos }
}

export function aplicarRascunhoExecucaoAutomatica(analise, rascunho) {
  const edicao = conferirEdicao(rascunho)
  const a = structuredClone(analise)
  if (!edicaoExecucaoAutomatica(a)) throw new Error('O PDF deixou de apresentar tabelas completas para esta edição. Utilize o percurso manual.')
  a.resumo.dados.campos = edicao.campos
  for (const t of ['receitas', 'despesas']) {
    const codigos = a.categorias[t].rubricas.map((r) => r.codigo).sort()
    if (codigos.join() !== Object.keys(edicao[t]).sort().join()) throw new Error('Os capítulos guardados diferem dos códigos reconhecidos no PDF.')
    a.categorias[t].rubricas = a.categorias[t].rubricas.map((r) => ({ ...r, ...edicao[t][r.codigo] }))
  }
  return invalidarExecucaoAutomatica(a)
}

// Alertas que exigem uma decisão explícita antes de exportar (por exemplo,
// mapas com data final diferente da do relatório).
export function decisoesPendentesExecucaoAutomatica(analise, decisoes = []) {
  return analise?.alertas?.filter((a) => a.bloqueia && !decisoes.includes(a.codigo)) ?? []
}

export function pendenciasExecucaoAutomatica(analise, confirmado, decisoes = []) {
  if (!analise) return ['A preparação ainda não terminou.']
  if (analise.por_validar) return ['Valide novamente os valores e fontes editados antes de confirmar a revisão.']
  const ps = [...analise.pendencias]
  for (const alerta of decisoesPendentesExecucaoAutomatica(analise, decisoes)) ps.push(`Falta a decisão: ${alerta.titulo}.`)
  if (!analise.validacao?.coincide) ps.push('O resumo precisa de uma verificação válida.')
  for (const tipo of ['receitas', 'despesas']) if (!analise.categorias[tipo]?.verificacao?.coincide) ps.push(`Falta conferir os capítulos de ${tipo}.`)
  if (analise.conferencia_mapas && !analise.conferencia_mapas.resultado?.coincide) ps.push('Há diferenças nos mapas detalhados.')
  if (!analise.preparado && !ps.length) ps.push('A preparação não está concluída.')
  if (!confirmado) ps.push('Falta confirmar a revisão dos valores, período, colunas e fontes no PDF.')
  return ps
}

export function conferirProjetoExecucaoAutomatica(projeto, hashPdf) {
  if (!projeto || ![8, 9].includes(projeto.versao_formato) || projeto.modo !== 'execucao_automatica') throw new Error('Selecione uma preparação automática de execução versão 8 ou 9. Os projetos anteriores abrem no percurso manual.')
  if (!/^[a-f0-9]{64}$/.test(projeto.pdf_sha256 ?? '') || projeto.pdf_sha256 !== hashPdf) throw new Error('O projeto não corresponde ao conteúdo do PDF carregado.')
  if (projeto.versao_formato === 9 && projeto.edicao != null) return { edicao: conferirEdicao(projeto.edicao), mensagem: 'Edição recuperada como rascunho. A fonte será novamente lida; é necessário validar os valores e confirmar a revisão. As provas e confirmações guardadas não foram reutilizadas.' }
  return { mensagem: 'Projeto associado ao PDF. O resumo, os capítulos e os mapas serão novamente conferidos. As verificações e confirmações guardadas não foram reutilizadas.' }
}
