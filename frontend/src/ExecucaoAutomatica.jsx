import { useEffect, useState } from 'react'
import BotaoFonte from './BotaoFonte'
import EstiloApresentacao from './EstiloApresentacao'
import { estiloParaPedido } from './estiloApresentacaoProjeto'
import GraficoExecucao from './GraficoExecucao'
import MapasExecucao from './MapasExecucao'
import { rotulosExecucao } from './execucaoProjeto'
import { aplicarRascunhoExecucaoAutomatica, conferirProjetoExecucaoAutomatica, decisoesPendentesExecucaoAutomatica, edicaoExecucaoAutomatica, invalidarExecucaoAutomatica, pendenciasExecucaoAutomatica } from './execucaoAutomaticaProjeto'

function guardar(conteudo, nome, tipo) {
  const url = URL.createObjectURL(new Blob([conteudo], { type: tipo }))
  const a = document.createElement('a'); a.href = url; a.download = nome; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function Fonte({ fonte, titulo, editar, ocupado, paginas }) {
  return fonte && <div className="fonte-auto"><BotaoFonte fonte={fonte} titulo={titulo} /><details><summary>{editar ? 'Rever ou corrigir a fonte' : 'Excerto da fonte'}</summary>{editar ? <>
    <label>Página de origem de {titulo}<select disabled={ocupado} value={fonte.pagina} onChange={(e) => editar({ ...fonte, pagina: Number(e.target.value) })}>{paginas.map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
    <label>Excerto literal de {titulo}<textarea rows={5} maxLength={2500} disabled={ocupado} value={fonte.excerto} onChange={(e) => editar({ ...fonte, excerto: e.target.value })} /></label>
  </> : <pre>{fonte.excerto}</pre>}</details></div>
}

export default function ExecucaoAutomatica({ documento, ficheiro, hashPdf, ocupado, setOcupado, estilo, setEstilo }) {
  const [analise, setAnalise] = useState(null)
  const [confirmado, setConfirmado] = useState(false)
  const [decisoes, setDecisoes] = useState([])
  const [animacoes, setAnimacoes] = useState(true)
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [tentativa, setTentativa] = useState(0)
  const [importacao, setImportacao] = useState(null)
  useEffect(() => {
    let ativo = true
    const controlo = new AbortController()
    async function preparar() {
      await Promise.resolve()
      if (!ativo) return
      setOcupado('execucao-auto'); setAnalise(null); setConfirmado(false); setDecisoes([]); setErro('')
      try {
        const form = new FormData(); form.append('ficheiro', ficheiro)
        const r = await fetch('/api/preparar-execucao-automatica', { method: 'POST', body: form, signal: controlo.signal })
        const d = await r.json()
        if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível preparar a execução.')
        if (d.pdf_sha256 !== hashPdf || !Array.isArray(d.pendencias) || !Array.isArray(d.alertas)) throw new Error('A preparação não corresponde ao PDF carregado.')
        if (ativo) setAnalise(importacao ? aplicarRascunhoExecucaoAutomatica(d, importacao) : d)
      } catch (e) { if (ativo) setErro(e.message) }
      finally { if (ativo) setOcupado('') }
    }
    preparar()
    return () => { ativo = false; controlo.abort() }
  }, [ficheiro, hashPdf, tentativa, importacao, setOcupado])
  const bloqueado = Boolean(ocupado)
  const decisoesPendentes = decisoesPendentesExecucaoAutomatica(analise, decisoes)
  const ps = pendenciasExecucaoAutomatica(analise, confirmado, decisoes)
  const dados = analise?.resumo?.dados
  const editavel = Boolean(dados && analise.categorias.receitas && analise.categorias.despesas)
  const dataReferencia = dados?.data_referencia?.split('-').reverse().join('/')
  function editarCampo(chave, propriedade, valor) {
    if (bloqueado) return
    setConfirmado(false); setDecisoes([]); setErro(''); setMensagem('')
    setAnalise((a) => invalidarExecucaoAutomatica({ ...a, resumo: { ...a.resumo, dados: { ...a.resumo.dados, campos: { ...a.resumo.dados.campos, [chave]: { ...a.resumo.dados.campos[chave], [propriedade]: valor } } } } }))
  }
  function editarCapitulo(tipo, codigo, propriedade, valor) {
    if (bloqueado) return
    setConfirmado(false); setDecisoes([]); setErro(''); setMensagem('')
    setAnalise((a) => invalidarExecucaoAutomatica({ ...a, categorias: { ...a.categorias, [tipo]: { ...a.categorias[tipo], rubricas: a.categorias[tipo].rubricas.map((r) => r.codigo === codigo ? { ...r, [propriedade]: valor } : r) } } }))
  }
  async function validarEdicao() {
    if (bloqueado || !analise?.por_validar) return
    setOcupado('execucao-auto-validar'); setErro(''); setConfirmado(false); setDecisoes([])
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      form.append('revisao', JSON.stringify({ assinatura_origem: analise.assinatura_origem, edicao: edicaoExecucaoAutomatica(analise) }))
      const r = await fetch('/api/validar-execucao-automatica', { method: 'POST', body: form })
      const d = await r.json()
      if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível validar os valores editados.')
      if (d.pdf_sha256 !== hashPdf) throw new Error('A validação não corresponde ao PDF carregado.')
      setAnalise(d); setMensagem(d.preparado ? 'Valores e fontes validados. Confirme novamente a revisão no PDF para gerar a apresentação.' : 'A validação encontrou diferenças. Reveja os dados indicados abaixo.')
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  async function importar(e) {
    const f = e.target.files?.[0]; e.target.value = ''
    if (!f || bloqueado) return
    setErro('')
    try {
      if (f.size > 2 * 1024 * 1024) throw new Error('O JSON excede 2 MB.')
      const r = conferirProjetoExecucaoAutomatica(JSON.parse(await f.text()), hashPdf)
      setMensagem(r.mensagem); setConfirmado(false); setImportacao(r.edicao ?? null); setTentativa((n) => n + 1)
    } catch (e) { setErro(e instanceof SyntaxError ? 'O JSON não é válido.' : e.message) }
  }
  async function exportar() {
    if (bloqueado || ps.length) return
    setOcupado('execucao-auto-powerpoint'); setErro('')
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      form.append('revisao', JSON.stringify({ assinatura: analise.assinatura, confirmado, animacoes, estilo: estiloParaPedido(estilo), decisoes, ...(analise.assinatura_origem ? { assinatura_origem: analise.assinatura_origem, edicao: edicaoExecucaoAutomatica(analise) } : {}) }))
      const r = await fetch('/api/gerar-execucao-automatica', { method: 'POST', body: form })
      if (!r.ok) { const d = await r.json().catch(() => null); throw new Error(typeof d?.detail === 'string' ? d.detail : 'Não foi possível gerar o PowerPoint.') }
      guardar(await r.blob(), `ContasClaras-execucao-${dados.data_referencia}.pptx`, 'application/vnd.openxmlformats-officedocument.presentationml.presentation')
    } catch (e) { setErro(e.message); setConfirmado(false) }
    finally { setOcupado('') }
  }
  return <section id="revisao" className="orcamento-automatico execucao-automatica">
    <h2>Preparação automática da execução orçamental</h2>
    {!analise && !erro && <p role="status">A extrair o resumo e os capítulos e a conferir os mapas reconhecidos…</p>}
    {erro && <p role="alert" className="erro">{erro}</p>}
    {mensagem && <p role="status" className="aviso">{mensagem}</p>}
    <button disabled={bloqueado} onClick={() => { setImportacao(null); setTentativa((n) => n + 1); setMensagem('') }}>Repetir preparação e repor valores extraídos</button>
    <label className="importacao-auto">Reabrir preparação automática de execução (.json)<input type="file" accept=".json,application/json" disabled={bloqueado} onChange={importar} /></label>
    {analise && <>
      {decisoesPendentes.length > 0 && !analise.por_validar && <div className="aviso" role="status">
        <h3>A apresentação aguarda {decisoesPendentes.length === 1 ? 'uma decisão' : `${decisoesPendentes.length} decisões`}.</h3>
        <p>Os valores foram conferidos, mas há uma diferença no documento que tem de ser confirmada por si antes de exportar.</p>
        <a href="#decisoes-execucao">Rever a decisão necessária ↓</a>
      </div>}
      {analise.pendencias.length > 0 && <div role="alert" className="aviso"><h3>Dados por resolver</h3><ul>{analise.pendencias.map((p, i) => <li key={i}>{p}</li>)}</ul><p>A exportação fica bloqueada. Consulte as fontes e utilize o percurso manual abaixo para outros formatos ou para rever o âmbito.</p></div>}
      {dados && <>
        <h3>{dados.entidade} — situação a {dataReferencia}</h3>
        <Fonte fonte={dados.fonte_entidade} titulo="Entidade da execução" /><Fonte fonte={dados.fonte_data} titulo="Data de referência" />
        <p className="aviso">Valores acumulados à data indicada. O saldo anterior fica separado da receita cobrada no período; os valores previstos não são tratados como um orçamento inicial.</p>
        {dados.saldo_integrado_receita === false && <div className="aviso"><p>O saldo da gerência anterior está apresentado no quadro de resultado, mas ainda não está integrado nas receitas orçamentais. Os totais abaixo conservam os valores publicados, sem lhes somar o saldo anterior. O saldo de execução inclui esse valor transitado.</p><Fonte fonte={dados.fonte_saldo_nao_integrado} titulo="Rubrica do saldo anterior ainda não integrado" /></div>}
        <p>Os valores podem ser editados, utilizando vírgula decimal. As correções têm de estar sustentadas pelo PDF. Se necessário, corrija também a página e o excerto da fonte. Depois, valide novamente e confirme as rubricas e colunas no documento.</p>
        <div className="totais-automaticos">{Object.entries(rotulosExecucao(dados)).map(([chave, titulo]) => <article key={chave}>
          <label htmlFor={`exec-auto-${chave}`}>{titulo} (€)</label><input id={`exec-auto-${chave}`} className="valor-auto" inputMode="decimal" maxLength={30} disabled={bloqueado || !editavel} value={dados.campos[chave].valor ?? ''} onChange={(e) => editarCampo(chave, 'valor', e.target.value)} />
          <Fonte fonte={dados.campos[chave].fonte} titulo={titulo} ocupado={bloqueado} paginas={analise.resumo.paginas} editar={editavel ? (f) => editarCampo(chave, 'fonte', f) : undefined} />
        </article>)}</div>
        {analise.validacao && <>
          <h3>Conferência dos totais e do saldo</h3>
          {analise.validacao.verificacoes.map((v) => <p key={v.nome}>{v.nome}: calculado {v.calculado} €; apresentado {v.apresentado} € — {v.coincide ? 'coincide' : 'rever'}.</p>)}
          {analise.validacao.taxas.map((t) => <p key={t.nome}>{t.nome}: {t.numerador} € / {t.denominador} € = {t.percentagem === null ? 'não calculável (base zero)' : t.percentagem + '%'}.</p>)}
          <p>{analise.validacao.nota}</p>
        </>}
        {!analise.por_validar && <><GraficoExecucao titulo="Receita do período, sem saldo anterior" linhas={[{ nome: 'Receitas', valores: [dados.campos.receita_prevista.valor, dados.campos.receita_cobrada.valor] }]} etiquetas={['Previsto', 'Cobrado']} fonte={documento.ficheiro} />
        <GraficoExecucao titulo="Dotações e despesa paga" linhas={[{ nome: 'Despesas', valores: [dados.campos.dotacoes_despesa.valor, dados.campos.despesa_paga.valor] }]} etiquetas={['Dotações', 'Pago']} fonte={documento.ficheiro} /></>}
      </>}
      {['receitas', 'despesas'].map((tipo) => {
        const g = analise.categorias[tipo]
        return g && <details key={tipo}><summary>Rever capítulos de {tipo} ({g.rubricas.length})</summary>
          <div className="tabela-auto"><table><caption>{tipo === 'receitas' ? 'Receitas do período sem saldo anterior' : 'Despesas por capítulo'}</caption>
            <thead><tr><th>Código</th><th>Capítulo</th><th>{tipo === 'receitas' ? 'Previsto' : 'Dotações'} (€)</th><th>{tipo === 'receitas' ? 'Cobrado' : 'Pago'} (€)</th><th>Fonte</th></tr></thead>
            <tbody>{g.rubricas.map((r) => <tr key={r.codigo}><td>{r.codigo.slice(0, 2)}</td><td>{r.designacao}</td>{['previsto', 'executado'].map((coluna) => <td key={coluna}><input aria-label={`${tipo}, ${r.designacao}, ${coluna === 'previsto' ? (tipo === 'receitas' ? 'previsto' : 'dotações') : (tipo === 'receitas' ? 'cobrado' : 'pago')} (€)`} inputMode="decimal" maxLength={30} disabled={bloqueado || !editavel} value={r[coluna] ?? ''} onChange={(e) => editarCapitulo(tipo, r.codigo, coluna, e.target.value)} /></td>)}<td><Fonte fonte={r.fonte} titulo={`${tipo}, ${r.designacao}`} ocupado={bloqueado} paginas={g.paginas} editar={editavel ? (f) => editarCapitulo(tipo, r.codigo, 'fonte', f) : undefined} /></td></tr>)}</tbody>
          </table></div>
          {g.verificacao?.verificacoes.map((v) => <p key={v.coluna}>{v.coluna}: soma {v.soma} €; resumo {v.total} € — {v.coincide ? 'coincide' : 'rever'}.</p>)}
        </details>
      })}
      {analise.conferencia_mapas && <MapasExecucao conferencia={analise.conferencia_mapas} solicitado somenteLeitura />}
      {analise.alertas.filter((a) => !a.bloqueia).map((a) => <p className="aviso" key={a.codigo}>{a.titulo}: {a.mensagem}</p>)}
      {analise.alertas.some((a) => a.bloqueia) && !analise.por_validar && <fieldset id="decisoes-execucao" className="decisoes-orcamento" aria-describedby="explicacao-decisoes-execucao">
        <legend>Confirmar a diferença antes de exportar</legend>
        <p id="explicacao-decisoes-execucao">Os totais foram conferidos, mas o documento tem uma diferença que a aplicação não decide sozinha. Reveja as fontes no PDF e assinale a decisão para poder gerar a apresentação.</p>
        <p role="status"><strong>{decisoesPendentes.length === 0 ? 'Decisão registada. Confirme agora a revisão no PDF.' : `Falta ${decisoesPendentes.length === 1 ? 'uma decisão' : `${decisoesPendentes.length} decisões`}.`}</strong></p>
        {analise.alertas.filter((a) => a.bloqueia).map((a) => <article key={a.codigo} className="aviso decisao-orcamento">
          <h4 id={`titulo-${a.codigo}`}>{a.titulo}</h4><p id={`mensagem-${a.codigo}`}>{a.mensagem}</p>
          {(a.fontes ?? []).map((f, i) => <Fonte key={i} fonte={f} titulo={`${a.titulo} — fonte ${i + 1}`} />)}
          <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={decisoes.includes(a.codigo)} aria-describedby={`titulo-${a.codigo} mensagem-${a.codigo}`}
            onChange={(e) => { setConfirmado(false); setDecisoes((ds) => e.target.checked ? [...ds, a.codigo] : ds.filter((d) => d !== a.codigo)) }} />{a.decisao}</label>
        </article>)}
      </fieldset>}
      <p>{analise.nota}</p>
      <div id="apresentacao" className="acoes-apresentacao">
      <p className="sobretitulo">03 / APRESENTAÇÃO</p>
      <h3>Rever, confirmar, apresentar.</h3>
      {analise.assinatura_origem && <button disabled={bloqueado || !analise.por_validar} onClick={validarEdicao}>{ocupado === 'execucao-auto-validar' ? 'A validar valores e fontes…' : 'Validar valores e fontes editados'}</button>}
      <button disabled={bloqueado} onClick={() => guardar(JSON.stringify({ versao_formato: 9, modo: 'execucao_automatica', pdf_sha256: hashPdf, ficheiro_origem: documento.ficheiro, guardado_em: new Date().toISOString(), edicao: analise.assinatura_origem ? edicaoExecucaoAutomatica(analise) : null, analise }, null, 2), 'contasclaras-execucao-automatica.json', 'application/json')}>Guardar preparação em JSON</button>
      <label className="confirmacao-execucao"><input type="checkbox" checked={confirmado} disabled={bloqueado || !analise.preparado || decisoesPendentes.length > 0} onChange={(e) => setConfirmado(e.target.checked)} />Confirmei no PDF os valores, período, colunas, saldo anterior e fontes{analise.alertas.some((a) => a.bloqueia) ? ', e as decisões indicadas' : ''}.</label>
      <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={hashPdf} desativado={bloqueado} />
      <label className="confirmacao-execucao"><input type="checkbox" checked={animacoes} disabled={bloqueado} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves na apresentação</label>
      {ps.length > 0 && <p role="status">Antes de exportar: {ps.join(' ')}</p>}
      <button disabled={bloqueado || ps.length > 0} onClick={exportar}>{ocupado === 'execucao-auto-powerpoint' ? 'A conferir a fonte e a gerar…' : 'Gerar PowerPoint de execução revisto'}</button>
      <p>O servidor volta a conferir a fonte. O PowerPoint usa o estilo escolhido e mantém os gráficos e as tabelas editáveis da execução.</p>
      </div>
    </>}
  </section>
}
