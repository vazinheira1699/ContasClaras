// Estilo visual do PowerPoint. Só muda a aparência: valores, fontes e notas
// são os mesmos em todos os estilos. O servidor volta a validar o pedido.
export const TEMAS = [
  { id: 'neutro', nome: 'Neutro — tons sóbrios (predefinido)',
    descricao: 'Ardósia, pedra e areia sobre fundo branco. Não usa cores associadas à entidade ou a partidos.' },
  { id: 'autarquia', nome: 'Cores da autarquia',
    descricao: 'Usa as cores do brasão ou logótipo encontrado no documento, suavizadas para uma apresentação sóbria. Com vermelho como cor principal, os montantes ficam em cinzento-escuro.' },
  { id: 'classico', nome: 'Clássico (referência anterior)',
    descricao: 'O design anterior: fundo creme, molduras e cores turquesa e coral.' },
]

export const ESTILO_INICIAL = { tema: 'neutro', cores: [], logotipo: true, origem: null }
export const COR_SEM_ESCOLHA = '#3D4F63'

export function corValida(cor) {
  return typeof cor === 'string' && /^#[0-9a-f]{6}$/i.test(cor)
}

// Corpo enviado ao servidor: só os campos aceites pelo modelo EstiloApresentacao.
export function estiloParaPedido(estilo) {
  if (!estilo || !['autarquia', 'classico'].includes(estilo.tema)) return { tema: 'neutro' }
  if (estilo.tema === 'classico') return { tema: 'classico' }
  return { tema: 'autarquia', cores: (estilo.cores ?? []).filter(corValida).slice(0, 3).map((c) => c.toUpperCase()),
    logotipo: estilo.logotipo !== false }
}

export function conferirIdentidade(dados, hash) {
  if (!dados || dados.pdf_sha256 !== hash || typeof dados.encontrado !== 'boolean' || !Array.isArray(dados.cores) ||
      dados.cores.some((c) => !corValida(c?.hex)) || (dados.logotipo !== null && !String(dados.logotipo).startsWith('data:image/png;base64,')))
    throw new Error('A leitura das cores não corresponde ao documento carregado.')
  return dados
}

// Cores do documento só substituem as atuais quando o documento mudou;
// escolhas feitas pelo utilizador para o mesmo documento mantêm-se.
export function aplicarIdentidade(estilo, identidade, hash) {
  if (estilo.origem === hash) return estilo
  return { ...estilo, cores: identidade.cores.map((c) => c.hex.toUpperCase()).slice(0, 3), logotipo: Boolean(identidade.logotipo), origem: hash }
}

export function alterarCor(estilo, indice, cor, hash) {
  if (!corValida(cor) || indice < 0 || indice > 2 || indice > estilo.cores.length) return estilo
  const cores = [...estilo.cores]; cores[indice] = cor.toUpperCase()
  return { ...estilo, cores, origem: hash }
}

export function retirarCor(estilo, indice, hash) {
  return { ...estilo, cores: estilo.cores.filter((_, i) => i !== indice), origem: hash }
}

// Novo documento: mantém o estilo escolhido, mas não as cores do anterior.
export function estiloParaNovoDocumento(estilo) {
  return { ...estilo, cores: [], logotipo: true, origem: null }
}
