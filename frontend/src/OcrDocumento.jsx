import { useEffect, useRef, useState } from 'react'
import BotaoFonte from './BotaoFonte'
import { nomeCopiaOcr, selecionarPaginasOcr } from './ocrProjeto'

export default function OcrDocumento({ documento, ficheiro, ocupado, setOcupado, carregarCopia }) {
  const [estado, setEstado] = useState(null)
  const [selecao, setSelecao] = useState('')
  const [erro, setErro] = useState('')
  const [copia, setCopia] = useState(null)
  const url = useRef(null)
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    const controlo = new AbortController()
    fetch('/api/estado-ocr', { signal: controlo.signal })
      .then((r) => { if (!r.ok) throw new Error(); return r.json() })
      .then((dados) => { if (!controlo.signal.aborted) setEstado(dados) })
      .catch(() => { if (!controlo.signal.aborted) setEstado({ disponivel: false, motivo: 'Não foi possível consultar o OCR local. Confirme o servidor e tente novamente.' }) })
    return () => controlo.abort()
  }, [tentativa])
  useEffect(() => () => { if (url.current) URL.revokeObjectURL(url.current) }, [])

  async function reconhecer() {
    if (ocupado || !estado?.disponivel) return
    setErro('')
    try { selecionarPaginasOcr(selecao, documento.total_paginas) }
    catch (e) { setErro(e.message); return }
    setOcupado('ocr')
    try {
      const dados = new FormData()
      dados.append('ficheiro', ficheiro)
      dados.append('paginas', selecao)
      const resposta = await fetch('/api/criar-pdf-ocr', { method: 'POST', body: dados })
      if (!resposta.ok) {
        const problema = await resposta.json().catch(() => null)
        throw new Error(typeof problema?.detail === 'string' ? problema.detail : `O OCR devolveu um erro (${resposta.status}).`)
      }
      const pdf = new File([await resposta.blob()], nomeCopiaOcr(ficheiro.name), { type: 'application/pdf' })
      if (url.current) URL.revokeObjectURL(url.current)
      url.current = URL.createObjectURL(pdf)
      setCopia({ ficheiro: pdf, url: url.current, paginas: resposta.headers.get('X-Paginas-OCR') })
    } catch (e) {
      setErro(e instanceof TypeError ? 'Não foi possível concluir o pedido ao servidor local. Tente novamente.' : e.message)
    } finally { setOcupado('') }
  }

  return <section className="ocr-documento">
    <h2>Reconhecer texto em imagens (OCR local)</h2>
    {documento.ocr && <p className="aviso">Este PDF contém texto OCR por rever nas páginas {documento.ocr.paginas.join(', ')}. Os metadados indicam OCR em português; não certificam a exatidão do texto nem a autenticidade do documento.</p>}
    <details open={Boolean(documento.ocr || documento.identificacao?.paginas_sem_texto.length)}>
    <summary>Preparar uma cópia com texto pesquisável</summary>
    <p>Cria uma cópia com texto pesquisável nas páginas selecionadas. O original é conservado. Permite reconhecer tabelas em imagem mesmo numa página que já contém algum texto.</p>
    <p className="aviso">O OCR pode trocar algarismos, sinais, vírgulas e a ordem das colunas. Confira todos os montantes na imagem. A cópia serve para análise e não preserva a validade de assinaturas digitais; mantenha o original.</p>
    <p>Processamento apenas neste computador, em português, até 8 páginas e 60 MB por operação. Pode demorar alguns minutos. Nenhum documento é enviado para serviços externos.</p>
    {!estado && <p role="status">A verificar a disponibilidade do OCR local…</p>}
    {estado && !estado.disponivel && <div><p role="status">{estado.motivo}</p><button disabled={Boolean(ocupado)} onClick={() => setTentativa((v) => v + 1)}>Voltar a verificar o OCR</button></div>}
    <label>Páginas físicas para OCR
      <input value={selecao} disabled={Boolean(ocupado)} maxLength={120} placeholder="Ex.: 16,21,33-34" onChange={(e) => setSelecao(e.target.value)} />
    </label>
    <p>Selecione apenas as páginas necessárias. As páginas não selecionadas mantêm o seu conteúdo e a numeração.</p>
    <BotaoFonte fonte={{ pagina: (() => { try { return selecionarPaginasOcr(selecao, documento.total_paginas)[0] } catch { return null } })() }} titulo="Página selecionada para OCR" />
    <button disabled={Boolean(ocupado) || !estado?.disponivel || !selecao.trim()} onClick={reconhecer}>
      {ocupado === 'ocr' ? 'A reconhecer texto localmente…' : 'Criar cópia com OCR'}
    </button>
    {erro && <p role="alert" className="erro">{erro}</p>}
    {copia && <div className="resultado-ocr" role="status">
      <p>Cópia criada: <strong>{copia.ficheiro.name}</strong> — páginas processadas: {copia.paginas}. O documento em análise ainda não foi substituído.</p>
      <a href={copia.url} download={copia.ficheiro.name}>Descarregar PDF com OCR</a>
      <p>Guarde a cópia antes de continuar: será este PDF que deverá carregar ao reabrir o projeto JSON, pois o conteúdo e a identificação digital são diferentes dos do original.</p>
      <button disabled={Boolean(ocupado)} onClick={async () => { setErro(''); try { await carregarCopia(copia.ficheiro) } catch (e) { setErro(e.message) } }}>Carregar cópia e iniciar nova análise</button>
      <p>Esta ação limpa as extrações e verificações atuais. Guarde primeiro o projeto atual, se necessário. Depois da leitura, reveja o texto e extraia novamente.</p>
    </div>}
    </details>
  </section>
}
