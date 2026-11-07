import BotaoFonte from './BotaoFonte'

export default function LeituraDocumento({ documento }) {
  const leitura = documento.leitura
  if (!leitura) return null
  return <section aria-label="Resultado da leitura automática">
    <h2>{leitura.completo ? 'Documento preparado para análise' : 'Documento parcialmente lido'}</h2>
    <p>As {documento.total_paginas} páginas foram examinadas automaticamente. O PDF original foi conservado.</p>
    {documento.avisos_ficheiro?.map((a) => <p key={a.codigo} className="aviso" role="status">{a.mensagem}</p>)}
    {leitura.paginas_ocr.length > 0 && <p>Foi reconhecido texto em conteúdo visual de {leitura.paginas_ocr.length} páginas. A revisão dos montantes, colunas e períodos continua necessária.</p>}
    {leitura.paginas_falhadas.length > 0 && <div className="aviso" role="alert">
      <p>Não foi possível ler integralmente as páginas {leitura.paginas_falhadas.join(', ')}. A extração dessas páginas fica bloqueada. Tente «Ler novamente»; as restantes páginas continuam disponíveis.</p>
      <details><summary>Consultar dificuldades de leitura</summary>{documento.paginas.filter((p) => p.metodo_leitura === 'falha').map((p) => <div key={p.pagina}>
        <p>Página {p.pagina}: {p.aviso_leitura}</p><BotaoFonte fonte={{ pagina: p.pagina }} titulo="Página com leitura incompleta" />
      </div>)}</details>
    </div>}
    <details><summary>Como foi lido o documento</summary>
      <p>A aplicação usa o texto do PDF e recorre ao reconhecimento local em português quando deteta conteúdo visual sem texto suficiente. Não envia documentos para serviços externos. Esta deteção pode ter limitações e não certifica os dados financeiros.</p>
      <p>Páginas com reconhecimento de texto: {leitura.paginas_ocr.join(', ') || 'não foi necessário'}.</p>
      {leitura.paginas_vazias.length > 0 && <p>Páginas sem conteúdo visível identificado: {leitura.paginas_vazias.join(', ')}.</p>}
    </details>
  </section>
}
