import { useEffect, useRef, useState } from 'react'
import EstiloApresentacao from './EstiloApresentacao'
import { estiloParaPedido } from './estiloApresentacaoProjeto'
import {
  MAX_CARACTERES_PONTO, MAX_PONTOS, MAX_TITULO, analiseParaPedido, atualizarLinhas, decisoesExigidas, haAlteracoes, lerDocumentoIA, linhasIniciais,
  linhasParaRevisao, mensagemProgresso, novaLinha, pendenciasExportacao, textoInicial, unidadeTexto, usoTexto, intervalos, SECOES_ANALISE, MAX_SECAO } from './documentoIaProjeto'

const data = (iso) => iso ? iso.split('-').reverse().join('/') : ''

function nomeFicheiro(resposta, alternativa) {
  const m = /filename="([^"]+)"/.exec(resposta.headers.get('Content-Disposition') || '')
  return m ? m[1] : alternativa
}

// Percurso único: a IA local identifica o documento e extrai os valores; a pessoa confirma; a IA escreve a análise.
export default function DocumentoIA({ ficheiro, estilo, setEstilo, setOcupadoApp }) {
  const [fase, setFase] = useState('lendo')
  const [progresso, setProgresso] = useState(null)
  const [erro, setErro] = useState('')
  const [opcoes, setOpcoes] = useState(null)
  const [entidade, setEntidade] = useState('')
  const [analise, setAnalise] = useState(null)
  const [origem, setOrigem] = useState('')
  const [linhas, setLinhas] = useState([])
  const [decisoes, setDecisoes] = useState([])
  const [confirmado, setConfirmado] = useState(false)
  const [texto, setTexto] = useState(null)
  const [animacoes, setAnimacoes] = useState(true)
  const [ocupado, setOcupadoLocal] = useState('')
  const controlo = useRef(null)
  const setOcupado = (v) => { setOcupadoLocal(v); setOcupadoApp(v ? 'documento-ia' : '') }

  async function ler(escolhida) {
    controlo.current?.abort()
    const c = new AbortController(); controlo.current = c
    setFase('lendo'); setErro(''); setProgresso(null); setOcupado('lendo')
    try {
      const r = await lerDocumentoIA(ficheiro, escolhida, setProgresso, c.signal)
      if (c.signal.aborted) return
      if (r.tipo === 'escolher_entidade') { setOpcoes(r); setFase('escolher'); return }
      setAnalise(r.analise); setOrigem(r.analise.assinatura); setLinhas(linhasIniciais(r.analise))
      setDecisoes([]); setConfirmado(false); setTexto(null); setFase('revisao')
    } catch (e) {
      if (e.name !== 'AbortError') { setErro(e.message); setFase('erro') }
    } finally { if (controlo.current === c) setOcupado('') }
  }

  useEffect(() => {
    let ativo = true
    Promise.resolve().then(() => { if (ativo) ler(null) })
    return () => { ativo = false; controlo.current?.abort() }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ficheiro])

  const alteracoes = analise ? haAlteracoes(linhas, analise) : false
  const bloqueado = Boolean(ocupado)

  function revisao(extra = {}) {
    return { assinatura_origem: origem, data_submissao: analise.data_submissao, entidade: analise.entidade_escolhida,
      valores: linhasParaRevisao(linhas), ...extra }
  }

  async function pedir(caminho, corpo) {
    const form = new FormData(); form.append('ficheiro', ficheiro); form.append('revisao', JSON.stringify(corpo))
    const r = await fetch(`/api/documento-ia/${caminho}`, { method: 'POST', body: form })
    if (!r.ok) {
      const d = await r.json().catch(() => null)
      throw new Error(typeof d?.detail === 'string' ? d.detail : `O pedido falhou (${r.status}).`)
    }
    return r
  }

  async function conferir() {
    setOcupado('conferir'); setErro('')
    try {
      const a = await (await pedir('rever', revisao())).json()
      setAnalise(a); setLinhas((ls) => atualizarLinhas(ls, a)); setDecisoes([]); setConfirmado(false); setTexto(null)
    } catch (e) { setErro(e.message) } finally { setOcupado('') }
  }

  async function escreverAnalise() {
    setOcupado('analise'); setErro('')
    try { setTexto(textoInicial(await (await pedir('analise', revisao({ assinatura: analise.assinatura }))).json())) }
    catch (e) { setErro(e.message) } finally { setOcupado('') }
  }

  async function gerar() {
    setOcupado('gerar'); setErro('')
    try {
      const r = await pedir('apresentacao', revisao({ assinatura: analise.assinatura, confirmado, decisoes, animacoes,
        analise: analiseParaPedido(texto), estilo: estiloParaPedido(estilo) }))
      const url = URL.createObjectURL(await r.blob())
      const a = document.createElement('a'); a.href = url; a.download = nomeFicheiro(r, 'ContasClaras.pptx'); a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (e) { setErro(e.message) } finally { setOcupado('') }
  }

  const editar = (id, alteracao) => setLinhas((ls) => ls.map((l) => l.id === id ? { ...l, ...alteracao } : l))
  const editarTexto = (alteracao) => setTexto((t) => ({ ...t, ...alteracao, editado: true }))

  if (fase === 'lendo') return <section className="documento-ia" aria-busy="true">
    <p className="sobretitulo">02 / LEITURA PELA IA LOCAL</p>
    <p role="status">{mensagemProgresso(progresso)}</p>
    <p>A IA local identifica o documento, aplica as regras do tipo identificado e extrai os valores com a página de origem. Tudo decorre neste computador; com modelos grandes pode demorar alguns minutos.</p>
    <button type="button" onClick={() => { controlo.current?.abort(); setOcupado(''); setFase('erro'); setErro('Leitura cancelada.') }}>Cancelar</button>
  </section>

  if (fase === 'erro') return <section className="documento-ia">
    <p className="erro" role="alert">{erro}</p>
    <button type="button" onClick={() => ler(opcoes ? entidade : null)}>Tentar de novo</button>
  </section>

  if (fase === 'escolher') return <section className="documento-ia">
    <p className="sobretitulo">02 / ENTIDADE</p>
    <h2>{opcoes.tipo_documento || 'Documento com várias entidades'}</h2>
    <p>{opcoes.mensagem}</p>
    <label>Entidade a analisar<input list="entidades-documento" value={entidade} onChange={(e) => setEntidade(e.target.value)} placeholder="Escreva para procurar" /></label>
    <datalist id="entidades-documento">{opcoes.opcoes.map((o) => <option key={o} value={o} />)}</datalist>
    <button type="button" disabled={!opcoes.opcoes.includes(entidade)} onClick={() => ler(entidade)}>Continuar com {entidade || 'a entidade escolhida'}</button>
  </section>

  const id = analise.identificacao
  const ps = pendenciasExportacao({ analise, alteracoes, confirmado, decisoes, texto })
  const nomesGrupos = Object.fromEntries((analise.grupos_regra || []).map((g) => [g.id, g.rotulo]))
  const grupos = [...new Set(linhas.map((l) => l.grupo))]
  const folhas = analise.formato === 'xlsx'
  // As contas que não coincidem são confirmadas junto das contas; as restantes confirmações ficam juntas.
  const confirmacoes = decisoesExigidas(analise).filter((d) => d.tipo !== 'conta')
  const decidir = (idDecisao, sim) => setDecisoes((d) => sim ? [...d, idDecisao] : d.filter((x) => x !== idDecisao))

  return <section id="revisao" className="documento-ia">
    <p className="sobretitulo">02 / REVISÃO DOS VALORES</p>
    <h2>{id.tipo_documento || analise.regras.nome}</h2>
    <dl className="identificacao-ia">
      <div><dt>Entidade</dt><dd>{id.entidade || '—'}</dd></div>
      <div><dt>Período</dt><dd>{id.periodo || '—'}</dd></div>
      <div><dt>Regras aplicadas</dt><dd>{analise.regras.nome} · revistas em {data(analise.regras.revisto_em)} · em vigor a {data(analise.data_submissao)}</dd></div>
    </dl>
    {analise.regras.enquadramento.length > 0 && <details className="enquadramento-ia"><summary>Enquadramento legal em vigor ({analise.regras.enquadramento.length})</summary>
      <ul>{analise.regras.enquadramento.map((d, i) => <li key={i}><a href={d.ligacao} target="_blank" rel="noreferrer">{d.diploma}</a>, {d.disposicao}: {d.resumo}</li>)}</ul>
    </details>}
    <p className="custo-ia">{usoTexto(analise.uso_ia)} Valores extraídos pela IA local e procurados no documento pela aplicação: o excerto mostrado é sempre texto do documento.</p>
    <p className="custo-ia">A IA local leu {analise.paginas_lidas.length} {folhas ? 'folhas' : 'páginas'} ({intervalos(analise.paginas_lidas.map((p) => p.pagina))}); as {folhas ? 'folhas' : 'páginas'} sem conteúdo, como capas e separadores, não precisam de leitura.</p>
    {erro && <p className="erro" role="alert">{erro}</p>}
    {analise.alertas.map((a) => <article className="aviso" key={a.codigo}><h3>{a.titulo}</h3><p>{a.mensagem}</p></article>)}

    {grupos.map((g) => <div key={g || 'principais'} className="tabela-auto"><table>
      <caption>{g ? (nomesGrupos[g] || g.replaceAll('_', ' ')) : 'Valores principais'}</caption>
      <thead><tr><th>Valor</th><th>Montante</th><th>{folhas ? 'Folha' : 'Página'}</th><th>Excerto da fonte</th><th>Estado</th><th>Retirar</th></tr></thead>
      <tbody>{linhas.filter((l) => l.grupo === g).map((l) => <tr key={l.id} className={l.remover ? 'retirado' : ''}>
        <td><input aria-label={`Designação de ${l.rotulo || l.id}`} value={l.rotulo} disabled={bloqueado || l.remover} onChange={(e) => editar(l.id, { rotulo: e.target.value })} /></td>
        <td><input aria-label={`Montante de ${l.rotulo || l.id}`} className="montante-ia" value={l.valor} disabled={bloqueado || l.remover} onChange={(e) => editar(l.id, { valor: e.target.value })} />{unidadeTexto(l.unidade)}</td>
        <td><input aria-label={`Página de ${l.rotulo || l.id}`} type="number" min="1" className="pagina-ia" value={l.pagina} disabled={bloqueado || l.remover} onChange={(e) => editar(l.id, { pagina: e.target.value })} /></td>
        <td><textarea aria-label={`Excerto de ${l.rotulo || l.id}`} rows={3} value={l.excerto} disabled={bloqueado || l.remover} onChange={(e) => editar(l.id, { excerto: e.target.value })} /></td>
        <td>{l.remover ? 'Retirado' : l.estado === 'conferido' ? <>{l.confirmar ? '⚠ Confirmar no documento' : '✓ Conferido'}{l.confirmar && <span className="aviso-ia">{l.confirmar}</span>}{l.aviso && <span className="aviso-ia">{l.aviso}</span>}</> : l.estado === 'novo' ? 'Por conferir' : <span className="estado-erro">{l.erro}</span>}</td>
        <td><input type="checkbox" aria-label={`Retirar ${l.rotulo || l.id}`} checked={l.remover} disabled={bloqueado} onChange={(e) => editar(l.id, { remover: e.target.checked })} /></td>
      </tr>)}</tbody>
    </table></div>)}
    <button type="button" disabled={bloqueado} onClick={() => setLinhas((ls) => [...ls, novaLinha(ls, analise.paginas_lidas[0]?.pagina || 1)])}>Acrescentar valor</button>
    {alteracoes && <button type="button" disabled={bloqueado} onClick={conferir}>{ocupado === 'conferir' ? 'A conferir…' : 'Conferir alterações na fonte'}</button>}
    {alteracoes && <p role="status">Cada valor corrigido ou acrescentado é procurado no documento, a começar pela {folhas ? 'folha' : 'página'} indicada; o excerto passa a ser o do documento.</p>}

    {confirmacoes.length > 0 && <fieldset id="confirmacoes-ia" className="contas-ia"><legend>Confirmações necessárias</legend>
      <p>Encontrar um número no documento não prova que é o valor pedido. Corrija os valores assinalados ou confirme-os no documento.</p>
      {confirmacoes.map((d) => <div key={d.id} className="conta-ia">
        <p><strong>{d.titulo}</strong>{d.motivo && <span className="aviso-ia">{d.motivo}</span>}</p>
        <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado || alteracoes} checked={decisoes.includes(d.id)}
          onChange={(e) => decidir(d.id, e.target.checked)} />{d.texto}</label>
      </div>)}
    </fieldset>}

    {analise.indicadores.length > 0 && <div className="indicadores-ia"><h3>Indicadores calculados pela aplicação</h3>
      <ul>{analise.indicadores.map((i) => <li key={i.id} title={i.explicacao || undefined}><span>{i.rotulo}</span><strong>{i.valor}{unidadeTexto(i.unidade)}</strong>{i.leitura && <small className="leitura-ia">{i.leitura}</small>}</li>)}</ul></div>}
    {analise.agregados?.length > 0 && <div className="indicadores-ia agregados-ia"><h3>Somas por tipo, pelos códigos do classificador económico</h3>
      <ul>{analise.agregados.map((x) => <li key={x.id}><span>{x.rotulo}</span><strong>{x.valor}{unidadeTexto(x.unidade)}</strong></li>)}</ul></div>}
    {analise.verificacoes.length > 0 && <fieldset id="contas-ia" className="contas-ia"><legend>Contas conferidas pela aplicação</legend>
      {analise.verificacoes.map((v) => <div key={v.id} className={`conta-ia conta-${v.estado}`}>
        <p><strong>{v.estado === 'coincide' ? '✓' : v.estado === 'difere' ? '✗' : '—'}</strong> {v.descricao}{v.origem === 'ia' ? ' (proposta pela IA)' : ''}</p>
        {v.estado === 'difere' && <><p>Calculado {v.calculado}; apresentado {v.apresentado}; diferença {v.diferenca}.</p>
          <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={decisoes.includes(v.id)}
            onChange={(e) => setDecisoes((d) => e.target.checked ? [...d, v.id] : d.filter((x) => x !== v.id))} />Confirmo que esta diferença consta do próprio documento.</label></>}
        {v.estado === 'nao_aplicavel' && <p>Não verificada: faltam {v.faltam.join(', ') || 'valores'}.</p>}
      </div>)}
    </fieldset>}

    <div id="apresentacao" className="acoes-apresentacao">
      <p className="sobretitulo">03 / ANÁLISE E APRESENTAÇÃO</p>
      <section className="analise-ia" aria-labelledby="titulo-analise-ia">
        <h3 id="titulo-analise-ia">Breve análise</h3>
        <p>A IA local escreve o texto só a partir dos valores confirmados, dos indicadores e das regras em vigor. Cada número do texto é comparado com esses valores.</p>
        {!texto && <button type="button" disabled={bloqueado || !analise.preparado || alteracoes} onClick={escreverAnalise}>{ocupado === 'analise' ? 'A IA local está a escrever…' : 'Escrever análise com a IA local'}</button>}
        {texto && <>
          <label>Mensagem principal (título do resumo)<input maxLength={MAX_TITULO} disabled={bloqueado} value={texto.titulo} onChange={(e) => editarTexto({ titulo: e.target.value })} /></label>
          <ol className="pontos-analise">{texto.pontos.map((p, i) => <li key={i}>
            <label>Ponto {i + 1}<textarea rows={3} maxLength={MAX_CARACTERES_PONTO} disabled={bloqueado} value={p}
              onChange={(e) => editarTexto({ pontos: texto.pontos.map((x, j) => j === i ? e.target.value : x) })} /></label>
            <button type="button" disabled={bloqueado || texto.pontos.length <= 1} onClick={() => editarTexto({ pontos: texto.pontos.filter((_, j) => j !== i) })}>Retirar ponto {i + 1}</button>
          </li>)}</ol>
          {texto.pontos.length < MAX_PONTOS && <button type="button" disabled={bloqueado} onClick={() => editarTexto({ pontos: [...texto.pontos, ''] })}>Acrescentar ponto</button>}
          <div className="secoes-analise">{SECOES_ANALISE.map(([k, rotulo]) => <label key={k}>Comentário do diapositivo «{rotulo}» (vazio = sem comentário)
            <textarea rows={3} maxLength={MAX_SECAO} disabled={bloqueado} value={texto.secoes?.[k] ?? ''}
              onChange={(e) => editarTexto({ secoes: { ...texto.secoes, [k]: e.target.value } })} /></label>)}</div>
          {texto.comparacoes?.length > 0 && <p className="custo-ia">Comparado com leituras guardadas neste computador: {texto.comparacoes.map((c) => `${c.comparacao} (${c.data})`).join('; ')}.</p>}
          {texto.aviso && <p className="aviso" role="alert">{texto.aviso}</p>}
          {texto.numeros_nao_conferidos.length > 0 && <p className="aviso" role="alert">Números que não constam dos valores confirmados: <strong>{texto.numeros_nao_conferidos.join(', ')}</strong>. Corrija o texto ou confirme que os verificou no documento.</p>}
          {(texto.numeros_nao_conferidos.length > 0 || texto.editado) && <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={texto.numeros_confirmados}
            onChange={(e) => setTexto((t) => ({ ...t, numeros_confirmados: e.target.checked }))} />Confirmo que verifiquei no documento os números do texto que não constam dos valores confirmados.</label>}
          <button type="button" disabled={bloqueado} onClick={() => setTexto(null)}>Retirar a análise da apresentação</button>
        </>}
      </section>
      <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={analise.sha256} desativado={bloqueado} />
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado || !analise.preparado || alteracoes} checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />Confirmei no documento os valores, as fontes, o período e as contas indicadas.</label>
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={animacoes} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves na apresentação</label>
      {ps.length > 0 && <div role="status" className="pendencias-orcamento"><p>Para gerar a apresentação:</p><ul>{ps.map((p, i) => <li key={i}>{p}</li>)}</ul></div>}
      <button type="button" disabled={bloqueado || ps.length > 0} onClick={gerar}>{ocupado === 'gerar' ? 'A gerar a apresentação…' : 'Gerar apresentação'}</button>
      <p className="custo-ia">Ao gerar a apresentação, os valores confirmados ficam guardados neste computador para comparar com os próximos relatórios da mesma entidade.</p>
    </div>
  </section>
}
