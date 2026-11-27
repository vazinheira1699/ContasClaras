import { useState } from 'react'
import { conferirProjetoBalanco, prepararBalancoExcel } from './documentoEntrada'
import EstiloApresentacao from './EstiloApresentacao'
import { estiloParaPedido } from './estiloApresentacaoProjeto'

function FonteCelula({ fonte }) {
  return fonte && <details className="fonte-celula"><summary>{fonte.folha} · {fonte.celula}</summary><pre>{fonte.excerto}</pre><p>Referência no livro Excel original.</p></details>
}
function guardar(conteudo, nome, tipo) {
  const url = URL.createObjectURL(new Blob([conteudo], { type: tipo }))
  const a = document.createElement('a'); a.href = url; a.download = nome; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function BalancoExcel({ inicial, ficheiro, hash, ocupado, setOcupado, estilo, setEstilo }) {
  const [analise, setAnalise] = useState(inicial)
  const [entidade, setEntidade] = useState(inicial.balanco?.entidade.id ?? '')
  const [pesquisa, setPesquisa] = useState('')
  const [confirmado, setConfirmado] = useState(false)
  const [animacoes, setAnimacoes] = useState(true)
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')
  const bloqueado = Boolean(ocupado)
  const b = analise.balanco
  const normalizar = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  const entidades = inicial.entidades.filter((e) => normalizar(`${e.designacao} ${e.nif}`).includes(normalizar(pesquisa)) || e.id === entidade)
  async function selecionar(nif) {
    if (bloqueado) return
    setEntidade(nif); setConfirmado(false); setErro(''); setMensagem('')
    setAnalise({ ...inicial, balanco: null, preparado: false })
    if (!nif) return false
    setOcupado('balanco-leitura')
    try { setAnalise(await prepararBalancoExcel(ficheiro, hash, nif)); return true }
    catch (e) { setErro(e.message); return false }
    finally { setOcupado('') }
  }
  async function importar(e) {
    const f = e.target.files?.[0]; e.target.value = ''
    if (!f || bloqueado) return
    try {
      if (f.size > 2 * 1024 * 1024) throw new Error('O JSON excede 2 MB.')
      const nif = conferirProjetoBalanco(JSON.parse(await f.text()), hash, inicial.entidades)
      if (await selecionar(nif)) setMensagem('Entidade recuperada. Os valores e fontes foram novamente lidos; confirme a revisão. As provas e confirmações guardadas não foram reutilizadas.')
    } catch (e) { setErro(e instanceof SyntaxError ? 'O JSON não é válido.' : e.message) }
  }
  async function exportar() {
    if (bloqueado || !confirmado || !analise.preparado || !b?.coincide || b.entidade.id !== entidade) return
    setOcupado('balanco-powerpoint'); setErro('')
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      form.append('revisao', JSON.stringify({ entidade, assinatura: analise.assinatura, confirmado, animacoes, estilo: estiloParaPedido(estilo) }))
      const r = await fetch('/api/gerar-balanco-excel', { method: 'POST', body: form })
      if (!r.ok) { const d = await r.json().catch(() => null); throw new Error(typeof d?.detail === 'string' ? d.detail : 'Não foi possível gerar a apresentação do balanço.') }
      guardar(await r.blob(), `ContasClaras-balanco-${analise.ano}-${entidade}.pptx`, 'application/vnd.openxmlformats-officedocument.presentationml.presentation')
    } catch (e) { setErro(e.message); setConfirmado(false) }
    finally { setOcupado('') }
  }
  return <section id="revisao" className="orcamento-automatico balanco-excel">
    <p className="sobretitulo">02 / BALANÇO PATRIMONIAL</p>
    <h2>Ativo, património líquido e passivo.</h2>
    <p>O livro foi identificado como balanço. Selecione a autarquia para consultar a posição patrimonial e conferir os valores nas células de origem.</p>
    <p><strong>Período financeiro: {analise.ano ?? 'por confirmar'}.</strong> {analise.periodo?.rotulo}</p>
    <FonteCelula fonte={analise.periodo?.fonte} />
    <p>As datas de extração ou atualização do ficheiro não substituem o período financeiro.</p>
    <div className="campos-totais"><label>Pesquisar autarquia ou NIF<input type="search" disabled={bloqueado} value={pesquisa} onChange={(e) => setPesquisa(e.target.value)} placeholder="Nome ou NIF" /></label>
      <label>Entidade a analisar ({inicial.entidades.length})<select disabled={bloqueado} value={entidade} onChange={(e) => selecionar(e.target.value)}><option value="">Selecione a entidade</option>{entidades.map((e) => <option key={e.id} value={e.id}>{e.designacao} · {e.nif}{e.completo ? '' : ' · dados incompletos'}</option>)}</select></label></div>
    {!entidades.length && <p role="status">Não foram encontradas entidades com essa pesquisa.</p>}
    {erro && <p className="erro" role="alert">{erro}</p>}
    {mensagem && <p className="aviso" role="status">{mensagem}</p>}
    {analise.alertas.map((a) => <p className="aviso" key={a.codigo}><strong>{a.titulo}.</strong> {a.mensagem}</p>)}
    {analise.pendencias.length > 0 && <div role="status"><h3>Por resolver</h3><ul>{analise.pendencias.map((p, i) => <li key={i}>{p}</li>)}</ul></div>}
    <label className="importacao-auto">Reabrir projeto de balanço (.json)<input type="file" accept=".json,application/json" disabled={bloqueado} onChange={importar} /></label>
    {b && <>
      <h3>{b.entidade.designacao} · NIF {b.entidade.nif}</h3>
      <p>Montantes tal como apresentados no ficheiro. Unidade monetária não confirmada automaticamente; não se presume euro.</p>
      <div className="totais-automaticos">{['ativo_total', 'patrimonio_liquido', 'passivo_total'].map((k) => <article key={k}><h3>{b.campos[k].designacao}</h3><strong className="valor-auto">{b.campos[k].valor ?? 'Não disponível'}</strong><FonteCelula fonte={b.campos[k].fonte} /></article>)}</div>
      <div className="tabela-auto"><table><caption>Síntese do balanço — unidade monetária por confirmar</caption><thead><tr><th>Código</th><th>Rubrica</th><th>Montante</th><th>Fonte</th></tr></thead><tbody>{Object.values(b.campos).map((c) => <tr key={c.codigo}><td>{c.codigo}</td><td>{c.designacao}</td><td>{c.valor ?? 'Não disponível'}</td><td><FonteCelula fonte={c.fonte} /></td></tr>)}</tbody></table></div>
      <details><summary>Conferência contabilística ({b.verificacoes.length} verificações)</summary>{b.verificacoes.map((v) => <div key={v.nome}><h4>{v.nome}</h4><p>Calculado: {v.calculado ?? 'não disponível'}; apresentado: {v.apresentado ?? 'não disponível'} — {v.coincide ? 'coincide' : 'rever'}.</p>{v.fontes.map((f, i) => <FonteCelula key={i} fonte={f} />)}</div>)}</details>
      <div id="apresentacao" className="acoes-apresentacao"><p className="sobretitulo">03 / APRESENTAÇÃO</p><h3>Confirmar o balanço selecionado.</h3>
        <button disabled={bloqueado} onClick={() => guardar(JSON.stringify({ versao_formato: 10, modo: 'balanco_excel', sha256: hash, entidade, analise, guardado_em: new Date().toISOString() }, null, 2), 'contasclaras-balanco.json', 'application/json')}>Guardar projeto de balanço</button>
        <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado || !analise.preparado || !b.coincide} checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />Confirmei no Excel a entidade, o período, os valores e as células de origem. A unidade monetária não foi confirmada automaticamente.</label>
        <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={hash} desativado={bloqueado} />
        <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={animacoes} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves na apresentação</label>
        {!confirmado && <p role="status">Confirme a revisão do balanço antes de gerar.</p>}
        <button disabled={bloqueado || !confirmado || !analise.preparado || !b.coincide} onClick={exportar}>{ocupado === 'balanco-powerpoint' ? 'A conferir e a gerar…' : 'Gerar PowerPoint do balanço revisto'}</button>
      </div>
    </>}
    <p>{analise.nota}</p>
  </section>
}
