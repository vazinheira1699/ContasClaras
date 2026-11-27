import { useEffect, useState } from 'react'
import BotaoFonte from './BotaoFonte'
import EstiloApresentacao from './EstiloApresentacao'
import { estiloParaPedido } from './estiloApresentacaoProjeto'
import { conferirProjetoOrcamento, decisoesPendentesOrcamento, pendenciasOrcamento } from './orcamentoAutomaticoProjeto'

function guardar(conteudo, nome, tipo) {
  const url = URL.createObjectURL(new Blob([conteudo], { type: tipo }))
  const a = document.createElement('a'); a.href = url; a.download = nome; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function Fonte({ fonte, titulo }) {
  return <div className="fonte-auto"><BotaoFonte fonte={fonte} titulo={titulo} /><details><summary>Excerto da fonte</summary><pre>{fonte.excerto}</pre></details></div>
}

export default function OrcamentoAutomatico({ documento, ficheiro, hashPdf, ocupado, setOcupado, estilo, setEstilo }) {
  const [analise, setAnalise] = useState(null)
  const [confirmado, setConfirmado] = useState(false)
  const [decisoes, setDecisoes] = useState([])
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [animacoes, setAnimacoes] = useState(true)
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let ativo = true
    const controlo = new AbortController()
    async function preparar() {
      // A leitura do PDF já terminou e tem o mesmo hash usado nas extrações.
      await Promise.resolve()
      if (!ativo) return
      setOcupado('orcamento-auto'); setErro(''); setAnalise(null); setConfirmado(false); setDecisoes([])
      try {
        const form = new FormData(); form.append('ficheiro', ficheiro)
        const r = await fetch('/api/preparar-orcamento-automatico', { method: 'POST', body: form, signal: controlo.signal })
        const d = await r.json()
        if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível preparar os dados do orçamento.')
        if (d.pdf_sha256 !== hashPdf || !Array.isArray(d.pendencias) || !Array.isArray(d.alertas)) throw new Error('A preparação recebida não corresponde ao PDF carregado.')
        if (ativo) setAnalise(d)
      } catch (e) { if (ativo) setErro(e.message) }
      finally { if (ativo) setOcupado('') }
    }
    preparar()
    return () => { ativo = false; controlo.abort() }
  }, [ficheiro, hashPdf, tentativa, setOcupado])

  const decisoesPendentes = decisoesPendentesOrcamento(analise, decisoes)
  const confirmacaoValida = confirmado && decisoesPendentes.length === 0
  const ps = pendenciasOrcamento(analise, confirmacaoValida, decisoes)
  const bloqueado = Boolean(ocupado)
  function guardarProjeto() {
    guardar(JSON.stringify({ versao_formato: 7, modo: 'orcamento_automatico', pdf_sha256: hashPdf,
      ficheiro_origem: documento.ficheiro, guardado_em: new Date().toISOString(), analise }, null, 2),
    'contasclaras-orcamento-automatico.json', 'application/json')
  }
  async function importar(e) {
    const f = e.target.files?.[0]; e.target.value = ''
    if (!f || bloqueado) return
    setErro('')
    try {
      if (f.size > 2 * 1024 * 1024) throw new Error('O JSON excede o limite de 2 MB.')
      const resultado = conferirProjetoOrcamento(JSON.parse(await f.text()), hashPdf)
      setConfirmado(false); setDecisoes([]); setMensagem(resultado.mensagem); setTentativa((n) => n + 1)
    } catch (e) { setErro(e instanceof SyntaxError ? 'O ficheiro JSON não é válido.' : e.message) }
  }
  async function exportar() {
    if (bloqueado || ps.length) return
    setOcupado('powerpoint-auto'); setErro('')
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      form.append('revisao', JSON.stringify({ assinatura: analise.assinatura, confirmado: confirmacaoValida, decisoes, animacoes, estilo: estiloParaPedido(estilo) }))
      const r = await fetch('/api/gerar-orcamento-automatico', { method: 'POST', body: form })
      if (!r.ok) {
        const d = await r.json().catch(() => null)
        throw new Error(typeof d?.detail === 'string' ? d.detail : 'Não foi possível gerar o PowerPoint.')
      }
      guardar(await r.blob(), `ContasClaras-Orcamento-${analise.ano}.pptx`, 'application/vnd.openxmlformats-officedocument.presentationml.presentation')
    } catch (e) { setErro(e.message); setConfirmado(false) }
    finally { setOcupado('') }
  }

  return <section id="revisao" className="orcamento-automatico">
    <h2>Preparação automática do orçamento</h2>
    {!analise && !erro && <p role="status">A extrair os quadros reconhecidos e a conferir totais, capítulos e fontes…</p>}
    {erro && <p className="erro" role="alert">{erro}</p>}
    {mensagem && <p className="aviso" role="status">{mensagem}</p>}
    <button disabled={bloqueado} onClick={() => setTentativa((n) => n + 1)}>Repetir preparação automática</button>
    <label className="importacao-auto">Reabrir preparação automática (.json)<input type="file" accept=".json,application/json" disabled={bloqueado} onChange={importar} /></label>
    {analise && <>
      <p><strong>{analise.entidade?.valor ?? 'Entidade por identificar'}</strong> — {analise.ano ?? 'Ano por identificar'}.</p>
      {decisoesPendentes.length > 0 && <div className="aviso" role="status">
        <h3>A apresentação aguarda {decisoesPendentes.length === 1 ? 'uma decisão' : `${decisoesPendentes.length} decisões`}.</h3>
        <p>Foram detetadas divergências na fonte. Antes da confirmação final, reveja cada alerta e escolha explicitamente como apresentar os dados.</p>
        <a href="#decisoes-orcamento">Rever decisões necessárias para gerar a apresentação ↓</a>
      </div>}
      {analise.entidade && <Fonte fonte={analise.entidade.fonte} titulo="Autarquia do orçamento" />}
      {analise.fontes_ano.map((f, i) => <Fonte key={i} fonte={f} titulo="Ano do orçamento" />)}
      {analise.pendencias.length > 0 && <div role="alert" className="aviso">
        <h3>Dados por resolver</h3><ul>{analise.pendencias.map((p, i) => <li key={i}>{p}</li>)}</ul>
        <p>Consulte as fontes e utilize a preparação manual abaixo para este formato. Os dados reconhecidos continuam disponíveis para consulta e não permitem exportar enquanto houver pendências.</p>
      </div>}
      <div className="totais-automaticos">{['receitas', 'despesas'].map((tipo) => {
        const grupo = analise.grupos[tipo]
        return grupo && <article key={tipo}>
          <h3>{tipo === 'receitas' ? 'Receita prevista' : 'Despesa prevista'}</h3>
          <strong className="valor-auto">{grupo.total.valor} €</strong>
          <p>Soma dos capítulos: {grupo.verificacao.soma} € — coincide com o total publicado.</p>
          <Fonte fonte={grupo.total.fonte} titulo={`Total de ${tipo} previsto`} />
        </article>
      })}</div>
      {analise.comparacao ? <article>
        <h3>Comparação entre orçamentos iniciais</h3>
        <p>{analise.comparacao.ano_anterior}: {analise.comparacao.anterior} €; {analise.ano}: {analise.comparacao.atual} €.</p>
        <p>Diferença: {analise.comparacao.diferenca} €. Variação: {analise.comparacao.variacao === null ? 'não calculável (base zero)' : analise.comparacao.variacao + '%'}.</p>
        <Fonte fonte={analise.comparacao.fonte} titulo="Comparação dos orçamentos iniciais" />
      </article> : <p>Comparação entre anos: não incluída nesta preparação.</p>}
      {analise.alertas.filter((a) => !a.bloqueia).map((a) => <article className="aviso" key={a.codigo}>
        <h3>{a.titulo}</h3><p>{a.mensagem}</p>
        {a.fontes.map((f, i) => <Fonte key={i} fonte={f} titulo={a.titulo} />)}
      </article>)}
      {['receitas', 'despesas'].map((tipo) => {
        const g = analise.grupos[tipo]
        return g && <details key={tipo} className="capitulos-auto"><summary>Rever capítulos de {tipo} ({g.rubricas.length})</summary>
          <p>Ano: {g.ano}. Não se somam novamente os subtotais correntes e de capital.</p>
          <div className="tabela-auto"><table><caption>{tipo === 'receitas' ? 'Receitas previstas' : 'Despesas previstas'} por capítulo</caption>
            <thead><tr><th>Código</th><th>Capítulo</th><th>Previsto (€)</th><th>Fonte</th></tr></thead>
            <tbody>{g.rubricas.map((r) => <tr key={r.codigo}><td>{r.codigo}</td><td>{r.designacao}</td><td>{r.valor}</td><td><Fonte fonte={r.fonte} titulo={`${r.codigo} — ${r.designacao}`} /></td></tr>)}</tbody>
          </table></div>
        </details>
      })}
      <p>{analise.nota}</p>
      <div id="apresentacao" className="acoes-apresentacao">
      <p className="sobretitulo">03 / APRESENTAÇÃO</p>
      <h3>Da revisão à apresentação.</h3>
      <button disabled={bloqueado} onClick={guardarProjeto}>Guardar preparação em JSON</button>
      {analise.alertas.some((a) => a.bloqueia) && <fieldset id="decisoes-orcamento" className="decisoes-orcamento" aria-describedby="explicacao-decisoes-orcamento">
        <legend>Resolver as divergências antes de confirmar</legend>
        <p id="explicacao-decisoes-orcamento">Os quadros e as somas foram conferidos, mas há diferenças face a outras representações do documento. Reveja as fontes de cada alerta. Para gerar com os quadros conferidos e sem comparação entre anos, assinale a decisão em cada um dos alertas abaixo.</p>
        <p role="status"><strong>{decisoesPendentes.length === 0
          ? analise.preparado ? 'Todas as decisões foram registadas. Confirme agora a revisão no PDF.' : 'Todas as decisões foram registadas. Resolva também os dados em falta antes de confirmar.'
          : `Falta resolver ${decisoesPendentes.length === 1 ? 'uma decisão' : `${decisoesPendentes.length} decisões`}. Resolva os alertas e eventuais dados em falta antes da confirmação final.`}</strong></p>
        {analise.alertas.filter((a) => a.bloqueia).map((a) => <article key={a.codigo} className="aviso decisao-orcamento">
          <h4 id={`titulo-${a.codigo}`}>{a.titulo}</h4><p id={`mensagem-${a.codigo}`}>{a.mensagem}</p>
          {a.fontes.map((f, i) => <Fonte key={i} fonte={f} titulo={a.titulo} />)}
          <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={decisoes.includes(a.codigo)} aria-describedby={`titulo-${a.codigo} mensagem-${a.codigo}`}
            onChange={(e) => { setConfirmado(false); setDecisoes((ds) => e.target.checked ? [...ds, a.codigo] : ds.filter((d) => d !== a.codigo)) }} />{a.decisao}</label>
        </article>)}
      </fieldset>}
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado || !analise.preparado || decisoesPendentes.length > 0} checked={confirmacaoValida} onChange={(e) => setConfirmado(e.target.checked)} />Confirmei no PDF os valores, capítulos, anos, fontes e decisões indicadas.</label>
      <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={hashPdf} desativado={bloqueado} />
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={animacoes} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves na apresentação</label>
      {ps.length > 0 && <div role="status" className="pendencias-orcamento"><p>Para disponibilizar a geração da apresentação:</p><ul>{ps.map((p, i) => <li key={i}>{p}</li>)}</ul>{decisoesPendentes.length > 0 && <a href="#decisoes-orcamento">Resolver as decisões em falta ↑</a>}</div>}
      <button disabled={bloqueado || ps.length > 0} onClick={exportar}>{ocupado === 'powerpoint-auto' ? 'A conferir a fonte e a gerar…' : 'Gerar PowerPoint revisto'}</button>
      </div>
      <p>A fonte é novamente conferida no servidor. O PowerPoint usa o estilo escolhido, com gráficos e tabelas editáveis; a comparação só é incluída quando foi confirmada nas fontes.</p>
    </>}
  </section>
}
