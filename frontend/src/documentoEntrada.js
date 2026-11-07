export function formatoDocumento(ficheiro) {
  const formato = ficheiro?.name?.toLowerCase().endsWith('.pdf') ? 'pdf' : ficheiro?.name?.toLowerCase().endsWith('.xlsx') ? 'xlsx' : null
  if (!formato) throw new Error('Selecione um PDF ou um livro Excel .xlsx. Outros formatos exigem conversão prévia para um destes tipos.')
  const limite = formato === 'pdf' ? 60 : 10
  if (!ficheiro.size || ficheiro.size > limite * 1024 * 1024) throw new Error(`O ${formato.toUpperCase()} está vazio ou excede ${limite} MB.`)
  return formato
}

export async function conferirConteudoDocumento(ficheiro, formato) {
  const bytes = new Uint8Array(await ficheiro.slice(0, 1024).arrayBuffer())
  const valido = formato === 'pdf' ? new TextDecoder('latin1').decode(bytes).includes('%PDF-') : bytes[0] === 80 && bytes[1] === 75 && bytes[2] === 3 && bytes[3] === 4
  if (!valido) throw new Error('O conteúdo do ficheiro não corresponde ao formato indicado no nome. Selecione o documento original no formato correto.')
}

export async function prepararBalancoExcel(ficheiro, hash, entidade, signal) {
  const form = new FormData(); form.append('ficheiro', ficheiro)
  if (entidade) form.append('entidade', entidade)
  const r = await fetch('/api/preparar-balanco-excel', { method: 'POST', body: form, signal })
  const a = await r.json()
  if (!r.ok) throw new Error(typeof a.detail === 'string' ? a.detail : 'Não foi possível ler o balanço Excel.')
  if (a.sha256 !== hash || a.tipo !== 'balanco' || a.formato !== 'xlsx' || !Array.isArray(a.entidades) || !Array.isArray(a.pendencias) || !Array.isArray(a.alertas)) throw new Error('A leitura do balanço não corresponde ao ficheiro carregado.')
  return a
}

export function conferirProjetoBalanco(projeto, hash, entidades) {
  if (!projeto || projeto.versao_formato !== 10 || projeto.modo !== 'balanco_excel' || projeto.sha256 !== hash || !/^[a-f0-9]{64}$/.test(hash)) throw new Error('Selecione um projeto de balanço associado ao conteúdo deste Excel.')
  if (typeof projeto.entidade !== 'string' || !entidades.some((e) => e.id === projeto.entidade)) throw new Error('O projeto não identifica uma entidade deste livro.')
  return projeto.entidade
}
