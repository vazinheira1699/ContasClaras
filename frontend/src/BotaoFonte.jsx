import { useContext } from 'react'
import { PdfFonteContext } from './pdfFonteContext'

export default function BotaoFonte({ fonte, titulo = 'Fonte em revisão' }) {
  const contexto = useContext(PdfFonteContext)
  if (!contexto || !fonte) return null
  const pagina = fonte.pagina
  const valida = Number.isInteger(pagina) && pagina >= 1 && pagina <= contexto.total
  return <button type="button" className="botao-fonte" disabled={!valida || contexto.ocupado}
    onClick={(e) => contexto.abrir({ fonte, titulo, elementoOrigem: e.currentTarget })}>
    Ver página {valida ? pagina : 'de origem'} no PDF
  </button>
}
