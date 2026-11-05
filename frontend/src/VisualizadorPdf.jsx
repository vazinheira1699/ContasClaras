import { useEffect, useRef, useState } from 'react'

export default function VisualizadorPdf({ ficheiro, total, selecao, fechar }) {
  const dialogo = useRef(null)
  const origem = useRef(selecao.elementoOrigem)
  const [pagina, setPagina] = useState(selecao.fonte.pagina)
  const [zoom, setZoom] = useState(100)
  const [tentativa, setTentativa] = useState(0)
  const [estado, setEstado] = useState({ imagem: '', erro: '', aCarregar: true })
  useEffect(() => {
    const janela = dialogo.current
    const elementoOrigem = origem.current
    janela.showModal()
    return () => {
      janela.close()
      if (elementoOrigem?.isConnected) elementoOrigem.focus({ preventScroll: true })
    }
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    let ativo = true, url = ''
    async function carregar() {
      // O conteúdo anterior deixa de ser mostrado assim que muda a página.
      const form = new FormData(); form.append('ficheiro', ficheiro)
      try {
        const resposta = await fetch(`/api/previsualizar-pagina?pagina=${pagina}`, { method: 'POST', body: form, signal: controller.signal })
        if (!resposta.ok) {
          const dados = await resposta.json().catch(() => null)
          throw new Error(typeof dados?.detail === 'string' ? dados.detail : 'Não foi possível carregar a página do PDF.')
        }
        if (resposta.headers.get('X-Pagina-Pdf') !== String(pagina) || !resposta.headers.get('Content-Type')?.startsWith('image/png')) throw new Error('A resposta não corresponde à página pedida.')
        const imagem = await resposta.blob()
        if (!ativo) return
        url = URL.createObjectURL(imagem)
        setEstado({ imagem: url, erro: '', aCarregar: false })
      } catch (e) {
        if (ativo) setEstado({ imagem: '', erro: e.name === 'AbortError' ? '' : e.message, aCarregar: false })
      }
    }
    carregar()
    return () => { ativo = false; controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [ficheiro, pagina, tentativa])
  function navegar(valor) {
    if (!Number.isInteger(valor) || valor < 1 || valor > total || valor === pagina) return
    setEstado({ imagem: '', erro: '', aCarregar: true }); setPagina(valor)
  }
  return <dialog ref={dialogo} className="visualizador-pdf" aria-labelledby="titulo-pdf" onCancel={(e) => { e.preventDefault(); fechar() }}>
    <header className="cabecalho-pdf">
      <div><h2 id="titulo-pdf">Conferir página no PDF</h2><p>{ficheiro.name} — página física {pagina} de {total}</p></div>
      <button type="button" onClick={fechar}>Fechar pré-visualização</button>
    </header>
    <div className="controlos-pdf">
      <button type="button" disabled={pagina <= 1} onClick={() => navegar(pagina-1)}>Página anterior</button>
      <label>Ir para a página<select value={pagina} onChange={(e) => navegar(Number(e.target.value))}>
        {Array.from({ length: total }, (_, i) => <option key={i+1} value={i+1}>{i+1}</option>)}
      </select></label>
      <button type="button" disabled={pagina >= total} onClick={() => navegar(pagina+1)}>Página seguinte</button>
      <label>Ampliação<select value={zoom} onChange={(e) => setZoom(Number(e.target.value))}>
        {[100,150,200,300].map((v) => <option key={v} value={v}>{v === 100 ? 'Ajustar à largura' : `${v}%`}</option>)}
      </select></label>
    </div>
    <div className="conteudo-pdf">
      <div className="pagina-pdf" role="region" aria-label={`Imagem da página ${pagina}`} tabIndex="0" aria-busy={estado.aCarregar}>
        {estado.aCarregar && <p role="status">A carregar a página {pagina}…</p>}
        {estado.erro && <div role="alert"><p className="erro">{estado.erro}</p><button type="button" onClick={() => { setEstado({ imagem: '', erro: '', aCarregar: true }); setTentativa((t) => t+1) }}>Tentar novamente</button></div>}
        {estado.imagem && <img src={estado.imagem} alt={`Página física ${pagina} de ${ficheiro.name}`} style={{ width: `${zoom}%` }}
          onError={() => setEstado({ imagem: '', erro: 'Não foi possível mostrar a imagem da página. Tente novamente.', aCarregar: false })} />}
      </div>
      <aside className="referencia-pdf">
        <h3>{selecao.titulo}</h3>
        <p>Fonte selecionada — página {selecao.fonte.pagina}.</p>
        {pagina !== selecao.fonte.pagina && <><p className="aviso">Está a consultar outra página. A referência abaixo continua associada à página {selecao.fonte.pagina}.</p><button type="button" onClick={() => navegar(selecao.fonte.pagina)}>Voltar à página da fonte</button></>}
        {selecao.fonte.excerto && <><h4>Excerto em revisão</h4><pre>{selecao.fonte.excerto}</pre></>}
        <p>Confirme o valor, a coluna e o período na imagem. Abrir esta janela não valida os cálculos nem assinala a confirmação de revisão.</p>
        <p>Pré-visualização local em imagem. Para maior detalhe ou seleção de texto, consulte também o PDF original no leitor habitual.</p>
      </aside>
    </div>
  </dialog>
}
