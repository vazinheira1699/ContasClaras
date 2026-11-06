export function decisoesPendentesOrcamento(analise, decisoes) {
  return analise?.alertas.filter((a) => a.bloqueia && !decisoes.includes(a.codigo)) ?? []
}

export function pendenciasOrcamento(analise, confirmado, decisoes) {
  if (!analise) return ['A preparação ainda não terminou.']
  const ps = [...analise.pendencias]
  for (const alerta of decisoesPendentesOrcamento(analise, decisoes)) ps.push(alerta.titulo)
  if (!confirmado) ps.push('Falta confirmar a revisão dos dados e fontes no PDF.')
  return ps
}

export function conferirProjetoOrcamento(projeto, hashPdf) {
  if (!projeto || projeto.versao_formato !== 7 || projeto.modo !== 'orcamento_automatico') throw new Error('Selecione um projeto da preparação automática de orçamento. Projetos anteriores abrem no percurso manual.')
  if (!/^[a-f0-9]{64}$/.test(projeto.pdf_sha256 ?? '') || projeto.pdf_sha256 !== hashPdf) throw new Error('O JSON não corresponde ao conteúdo do PDF carregado.')
  // O resultado, as decisões e as confirmações guardadas não são prova atual.
  return { mensagem: 'Projeto associado ao PDF. A preparação será novamente conferida a partir da fonte; reveja os alertas e os valores. As confirmações anteriores foram descartadas.' }
}
