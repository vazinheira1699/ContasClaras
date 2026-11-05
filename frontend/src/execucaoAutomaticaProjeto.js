export function pendenciasExecucaoAutomatica(analise, confirmado) {
  if (!analise) return ['A preparação ainda não terminou.']
  const ps = [...analise.pendencias]
  if (!analise.validacao?.coincide) ps.push('O resumo precisa de uma verificação válida.')
  for (const tipo of ['receitas', 'despesas']) if (!analise.categorias[tipo]?.verificacao?.coincide) ps.push(`Falta conferir os capítulos de ${tipo}.`)
  if (analise.conferencia_mapas && !analise.conferencia_mapas.resultado?.coincide) ps.push('Há diferenças nos mapas detalhados.')
  if (!analise.preparado && !ps.length) ps.push('A preparação não está concluída.')
  if (!confirmado) ps.push('Falta confirmar a revisão dos valores, período, colunas e fontes no PDF.')
  return ps
}

export function conferirProjetoExecucaoAutomatica(projeto, hashPdf) {
  if (!projeto || projeto.versao_formato !== 8 || projeto.modo !== 'execucao_automatica') throw new Error('Selecione uma preparação automática de execução versão 8. Os projetos anteriores abrem no percurso manual.')
  if (!/^[a-f0-9]{64}$/.test(projeto.pdf_sha256 ?? '') || projeto.pdf_sha256 !== hashPdf) throw new Error('O projeto não corresponde ao conteúdo do PDF carregado.')
  return { mensagem: 'Projeto associado ao PDF. O resumo, os capítulos e os mapas serão novamente conferidos. As verificações e confirmações guardadas não foram reutilizadas.' }
}
