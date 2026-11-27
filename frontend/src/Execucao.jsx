import { useState } from 'react'

import CategoriasExecucao from './CategoriasExecucao'
import GraficoExecucao from './GraficoExecucao'
import MapasExecucao from './MapasExecucao'
import { SugestoesPaginas } from './IdentificacaoDocumento'
import { paginasSugeridas, paginaAutomatica } from './identificacaoProjeto'
import { rotulosExecucao, conferirProjetoExecucao, conferirCategoriasExecucao, conferirEstadoMapas, pendenciasExportacaoExecucao } from './execucaoProjeto'
import BotaoFonte from './BotaoFonte'
import EstiloApresentacao from './EstiloApresentacao'
import { estiloParaPedido } from './estiloApresentacaoProjeto'

async function pedido(url, body, multipart = false) {
  const resposta = await fetch(url, {
    method: 'POST', body: multipart ? body : JSON.stringify(body),
    ...(multipart ? {} : { headers: { 'Content-Type': 'application/json' } }),
  })
  const dados = await resposta.json().catch(() => null)
  if (!resposta.ok || !dados) throw new Error(typeof dados?.detail === 'string' ? dados.detail : 'Não foi possível concluir o pedido. Verifique os campos e a ligação ao servidor.')
  return dados
}

function guardar(conteudo, nome) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(conteudo, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url; a.download = nome; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}


export default function Execucao({ documento, ficheiro, hashPdf, ocupado, setOcupado, estilo, setEstilo }) {
  const [paginas, setPaginas] = useState(() => paginaAutomatica(documento.identificacao, 'execucao_resumo', documento.total_paginas))
  const [resumo, setResumo] = useState(null)
  const [categorias, setCategorias] = useState({ receitas: null, despesas: null })
  const [paginasCategorias, setPaginasCategorias] = useState(() => Object.fromEntries(['receitas','despesas'].map((tipo) => [tipo, paginaAutomatica(documento.identificacao, 'execucao_' + tipo, documento.total_paginas)])))
  const [confirmado, setConfirmado] = useState(false)
  const [animacoes, setAnimacoes] = useState(true)
  const [validacao, setValidacao] = useState(null)
  const [paginasMapas, setPaginasMapas] = useState(() => Object.fromEntries(['receitas','despesas'].map((tipo) => [tipo, paginaAutomatica(documento.identificacao, 'execucao_mapa_' + tipo, documento.total_paginas, 12)])))
  const [mapas, setMapas] = useState(null)
  const [mapasSolicitados, setMapasSolicitados] = useState(false)
  const [erroMapas, setErroMapas] = useState('')
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')
  const bloqueado = Boolean(ocupado)
  const alterar = (transformar) => {
    setResumo((r) => ({ ...r, dados: transformar(r.dados), estado: 'Por rever' }))
    setValidacao(null); setMensagem(''); setErro(''); setConfirmado(false)
    setMapas(null); setErroMapas('')
    setCategorias((c) => Object.fromEntries(Object.entries(c).map(([t, g]) => [t, g ? { ...g, verificacao: null } : null])))
  }
  const alterarPeriodo = (campo, valor) => {
    alterar((d) => ({ ...d, [campo]: valor }))
    setCategorias({ receitas: null, despesas: null })
  }
  const alterarCampo = (chave, valor) => alterar((d) => ({ ...d, campos: { ...d.campos, [chave]: valor } }))

  async function extrair() {
    setOcupado('execucao'); setErro(''); setMensagem(''); setValidacao(null); setConfirmado(false)
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      const resultado = await pedido(`/api/extrair-execucao?paginas=${encodeURIComponent(paginas)}`, form, true)
      setResumo(resultado)
      setMapas(null); setErroMapas('')
      setCategorias({ receitas: null, despesas: null })
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  async function validar() {
    setOcupado('execucao-validacao'); setErro(''); setValidacao(null)
    try { setValidacao(await pedido('/api/validar-execucao', resumo)) }
    catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  async function importar(evento) {
    const input = evento.target
    const file = input.files?.[0]
    if (!file || bloqueado) return
    setOcupado('execucao-importacao')
    setErro('')
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error('O JSON excede 2 MB.')
      const projeto = JSON.parse((await file.text()).replace(/^\uFEFF/, ''))
      const resultado = conferirProjetoExecucao(projeto, documento, hashPdf)
      const grupos = conferirCategoriasExecucao(projeto, documento, resultado)
      const conferencia = conferirEstadoMapas(projeto)
      setResumo(resultado); setCategorias(grupos); setPaginas(resultado.paginas.join(',')); setValidacao(null); setConfirmado(false)
      setMapas(null); setMapasSolicitados(conferencia?.solicitados ?? false); setErroMapas('')
      setPaginasMapas(conferencia?.paginas ?? { receitas: '10,11,12,13', despesas: '15,16,17,18,19' })
      setPaginasCategorias({ receitas: grupos.receitas?.paginas.join(',') ?? '2', despesas: grupos.despesas?.paginas.join(',') ?? '4' })
      setMensagem('Projeto reaberto. Reveja as fontes e volte a verificar os cálculos.' + (conferencia?.solicitados ? ' Volte também a conferir os mapas no PDF.' : ''))
    } catch (e) { setErro(e.message) }
    finally { input.value = ''; setOcupado('') }
  }
  function editarGrupo(tipo, transformar) {
    setCategorias((c) => ({ ...c, [tipo]: { ...transformar(c[tipo]), verificacao: null } }))
    setConfirmado(false); setErro('')
  }
  async function extrairCapitulos(tipo) {
    if (!resumo.dados.data_referencia) { setErro('Confirme a data de referência do resumo.'); return }
    setOcupado(`execucao-${tipo}`); setErro(''); setConfirmado(false)
    try {
      const form = new FormData(); form.append('ficheiro', ficheiro)
      const g = await pedido(`/api/extrair-capitulos-execucao?tipo=${tipo}&paginas=${encodeURIComponent(paginasCategorias[tipo])}&data_esperada=${resumo.dados.data_referencia}`, form, true)
      setCategorias((c) => ({ ...c, [tipo]: { ...g, verificacao: null } }))
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  async function validarCapitulos(tipo) {
    setOcupado('execucao-capitulos-validacao'); setErro('')
    setCategorias((c) => ({ ...c, [tipo]: { ...c[tipo], verificacao: null } }))
    try {
      const verificacao = await pedido('/api/validar-capitulos-execucao', { resumo, grupo: categorias[tipo] })
      setCategorias((c) => ({ ...c, [tipo]: { ...c[tipo], verificacao } }))
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  const algumGrupo = categorias.receitas || categorias.despesas
  const pendencias = pendenciasExportacaoExecucao(validacao, categorias, mapasSolicitados, mapas)
  async function lerMapas() {
    const form = new FormData(); form.append('ficheiro', ficheiro); form.append('resumo', JSON.stringify(resumo))
    const params = new URLSearchParams({ paginas_receitas: paginasMapas.receitas, paginas_despesas: paginasMapas.despesas })
    const resultado = await pedido(`/api/conferir-mapas-execucao?${params}`, form, true)
    if (resultado.mapas.pdf_sha256 !== hashPdf) throw new Error('A conferência não corresponde ao PDF carregado.')
    return resultado
  }
  async function conferirMapas() {
    setOcupado('execucao-mapas'); setErro(''); setErroMapas(''); setMapasSolicitados(true); setMapas(null); setConfirmado(false)
    try { setMapas(await lerMapas()) }
    catch (e) { setErroMapas(e.message) }
    finally { setOcupado('') }
  }
  function alterarPaginasMapas(tipo, valor) {
    setPaginasMapas((p) => ({ ...p, [tipo]: valor })); setMapas(null); setErroMapas(''); setConfirmado(false)
  }
  function aplicarSugestao(secao, candidato) {
    try {
      const valor = paginasSugeridas(candidato, documento.total_paginas, secao.includes('_mapa_') ? 12 : 8)
      if (secao === 'execucao_resumo') setPaginas(valor)
      else if (secao.startsWith('execucao_mapa_')) alterarPaginasMapas(secao.slice('execucao_mapa_'.length), valor)
      else if (secao === 'execucao_receitas' || secao === 'execucao_despesas') setPaginasCategorias((p) => ({ ...p, [secao.slice('execucao_'.length)]: valor }))
      setMensagem('Seleção sugerida aplicada. Confirme as páginas e o período antes de iniciar a operação.'); setErro('')
    } catch (e) { setErro(e.message) }
  }
  async function verificarTudo() {
    if (bloqueado || !resumo) return
    setOcupado('execucao-validacoes'); setErro(''); setValidacao(null)
    setCategorias((c) => Object.fromEntries(Object.entries(c).map(([t, g]) => [t, g ? { ...g, verificacao: null } : null])))
    try {
      const resultado = await pedido('/api/validar-execucao', resumo)
      setValidacao(resultado)
      const erros = []
      for (const tipo of ['receitas', 'despesas']) {
        if (!categorias[tipo]) continue
        try {
          const verificacao = await pedido('/api/validar-capitulos-execucao', { resumo, grupo: categorias[tipo] })
          setCategorias((c) => ({ ...c, [tipo]: { ...c[tipo], verificacao } }))
        } catch (e) { erros.push(`Capítulos de ${tipo}: ${e.message}`) }
      }
      if (mapasSolicitados) {
        setMapas(null); setErroMapas('')
        try { setMapas(await lerMapas()) }
        catch (e) { setErroMapas(e.message); erros.push(`Mapas: ${e.message}`) }
      }
      if (erros.length) setErro(erros.join(' '))
    } catch (e) { setErro(`Resumo: ${e.message}`) }
    finally { setOcupado('') }
  }
  async function exportar() {
    if (bloqueado || !confirmado || pendencias.length) return
    setOcupado('execucao-powerpoint'); setErro('')
    try {
      const revisao = JSON.stringify({ ...resumo, receitas: categorias.receitas, despesas: categorias.despesas, confirmado, animacoes, estilo: estiloParaPedido(estilo),
        mapas_solicitados: mapasSolicitados, mapas: mapas?.mapas ?? null, pdf_sha256: hashPdf })
      const form = new FormData(); form.append('ficheiro', ficheiro); form.append('revisao', revisao)
      const comFonte = resumo.dados.saldo_integrado_receita === false
      const resposta = await fetch(comFonte ? '/api/gerar-powerpoint-execucao-com-fonte' : '/api/gerar-powerpoint-execucao',
        { method: 'POST', ...(comFonte ? { body: form } : { headers: { 'Content-Type': 'application/json' }, body: revisao }) })
      if (!resposta.ok) {
        const d = await resposta.json().catch(() => null)
        throw new Error(typeof d?.detail === 'string' ? d.detail : 'Não foi possível gerar a apresentação. Verifique os campos e as fontes.')
      }
      const url = URL.createObjectURL(await resposta.blob())
      const a = document.createElement('a'); a.href = url; a.download = `ContasClaras-execucao-${resumo.dados.data_referencia}.pptx`; a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }
  return <section>
    <h2>Execução orçamental — resumo</h2>
    <SugestoesPaginas identificacao={documento.identificacao} modo="execucao" ocupado={bloqueado} aplicar={aplicarSugestao} />
    <p>Selecione as páginas com o resumo acumulado. Para Sousel: páginas físicas 2, 3, 4 e 5.</p>
    <label>Páginas a extrair (separadas por vírgulas)
      <input value={paginas} disabled={bloqueado} onChange={(e) => setPaginas(e.target.value)} />
    </label>
    <p>Uma nova extração substitui o resumo quando terminar com sucesso. Guarde o JSON para conservar o trabalho atual.</p>
    <button disabled={bloqueado} onClick={extrair}>Extrair resumo de execução</button>
    <label>Reabrir projeto de execução (.json)<input type="file" accept=".json,application/json" disabled={bloqueado} onChange={importar} /></label>
    {ocupado.startsWith('execucao') && <p role="status">Operação de execução em curso.{['execucao', 'execucao-receitas', 'execucao-despesas'].includes(ocupado) && ' A extração com qwen3:14b local pode demorar alguns minutos.'}</p>}
    {erro && <p role="alert" className="erro">{erro}</p>}
    {mensagem && <p role="status">{mensagem}</p>}
    {resumo && <>
      <p>Fonte: {resumo.ficheiro} — páginas {resumo.paginas.join(', ')}. Estado: por rever.</p>
      <p className="aviso">Confirme rubricas, colunas e período no PDF. Saldo anterior não é receita nova. Os valores previstos não estão identificados aqui como orçamento inicial.</p>
      {resumo.dados.saldo_integrado_receita === false && <p className="aviso">Saldo anterior não integrado nas receitas: os totais publicados mantêm-se sem esse saldo; o valor transitado vem do resultado e entra apenas no cálculo do saldo de execução. A exportação volta a conferir o PDF original.</p>}
      <div className="campos-totais">
        <label>Autarquia<input disabled={bloqueado} value={resumo.dados.entidade ?? ''} onChange={(e) => alterarPeriodo('entidade', e.target.value)} /></label>
        <label>Data de referência<input type="date" disabled={bloqueado} value={resumo.dados.data_referencia ?? ''} onChange={(e) => alterarPeriodo('data_referencia', e.target.value || null)} /></label>
      </div>
      {[['fonte_entidade', 'Entidade'], ['fonte_data', 'Data']].map(([chave, titulo]) => <div key={chave}><p>{titulo}: página {resumo.dados[chave]?.pagina ?? 'não identificada'} — {resumo.dados[chave]?.excerto ?? 'Sem evidência extraída'}</p><BotaoFonte fonte={resumo.dados[chave]} titulo={titulo} /></div>)}
      {Object.entries(rotulosExecucao(resumo.dados)).map(([chave, titulo]) => {
        const campo = resumo.dados.campos[chave]
        return <fieldset key={chave} disabled={bloqueado}>
          <legend>{titulo}</legend>
          <label>Montante (€)<input value={campo?.valor ?? ''} placeholder="Não identificado" onChange={(e) => alterarCampo(chave, { ...campo, valor: e.target.value || null })} /></label>
          <label>Página de origem<input type="number" min="1" max={documento.total_paginas} value={campo?.fonte?.pagina ?? ''} onChange={(e) => alterarCampo(chave, { ...campo, fonte: { excerto: campo?.fonte?.excerto ?? '', pagina: Number(e.target.value) } })} /></label>
          <label>Excerto de origem<textarea rows="3" style={{ width: '100%' }} value={campo?.fonte?.excerto ?? ''} onChange={(e) => alterarCampo(chave, { ...campo, fonte: { pagina: campo?.fonte?.pagina ?? resumo.paginas[0], excerto: e.target.value } })} /></label>
          <BotaoFonte fonte={campo?.fonte} titulo={`${titulo}: ${campo?.valor ?? 'não identificado'} €`} />
        </fieldset>
      })}
      {resumo.dados.observacoes.map((o, i) => <p key={i}>{o}</p>)}
      <button disabled={bloqueado || !hashPdf} onClick={() => guardar({ versao_formato: 6, modo: 'execucao', pdf_sha256: hashPdf, resumo, categorias,
        conferencia_mapas: { solicitados: mapasSolicitados, paginas: paginasMapas, dados: mapas }, guardado_em: new Date().toISOString() }, 'contasclaras-execucao.json')}>Guardar projeto de execução</button>{' '}
      <button disabled={bloqueado} onClick={validar}>Verificar cálculos de execução</button>
      {validacao && <div role="status">
        <h3>Conferência dos totais</h3>
        {validacao.verificacoes.map((v) => <p key={v.nome}>{v.nome}: calculado {v.calculado} €; apresentado {v.apresentado} €; diferença {v.diferenca} € — {v.coincide ? 'coincide' : 'rever'}.</p>)}
        <h3>Taxas calculadas e respetivas bases</h3>
        {validacao.taxas.map((t) => <p key={t.nome}>{t.nome}: {t.numerador} / {t.denominador} = {t.percentagem === null ? 'não calculável (base zero)' : `${t.percentagem}%`}.</p>)}
        <p className="aviso">{validacao.nota}</p>
      </div>}
      {validacao?.coincide && <GraficoExecucao titulo="Previsto e executado" etiquetas={['Previsto / dotações', 'Cobrado / pago']}
        linhas={[
          { nome: 'Receitas sem saldo anterior', valores: [resumo.dados.campos.receita_prevista.valor, resumo.dados.campos.receita_cobrada.valor] },
          { nome: 'Despesas', valores: [resumo.dados.campos.dotacoes_despesa.valor, resumo.dados.campos.despesa_paga.valor] },
        ]} fonte={`${resumo.ficheiro}, páginas ${resumo.paginas.join(', ')}`} />}
      {['receitas', 'despesas'].map((tipo) => <CategoriasExecucao key={tipo} tipo={tipo} grupo={categorias[tipo]}
        paginas={paginasCategorias[tipo]} ocupado={bloqueado}
        setPaginas={(v) => setPaginasCategorias((p) => ({ ...p, [tipo]: v }))}
        extrair={() => extrairCapitulos(tipo)} verificar={() => validarCapitulos(tipo)}
        alterar={(indice, campo, valor) => editarGrupo(tipo, (g) => ({ ...g, rubricas: g.rubricas.map((r, i) => i === indice ? { ...r, [campo]: valor } : r) }))}
        adicionar={() => editarGrupo(tipo, (g) => ({ ...g, rubricas: [...g.rubricas, { codigo: '', designacao: '', previsto: null, executado: null, fonte: null }] }))}
        remover={(indice) => editarGrupo(tipo, (g) => ({ ...g, rubricas: g.rubricas.filter((_, i) => i !== indice) }))} />)}
      <MapasExecucao conferencia={mapas} solicitado={mapasSolicitados} paginas={paginasMapas} ocupado={bloqueado}
        alterarPaginas={alterarPaginasMapas} conferir={conferirMapas} erro={erroMapas}
        retirar={() => { setMapas(null); setMapasSolicitados(false); setErroMapas(''); setConfirmado(false) }} />
      <h3>Apresentação de execução</h3>
      <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={hashPdf} desativado={bloqueado} />
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={animacoes} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves no PowerPoint</label>
      <p>Seis diapositivos editáveis. Pode exportar só os totais; se extrair capítulos, devem estar presentes e verificadas as duas colunas de receitas e despesas.</p>
      <button disabled={bloqueado} onClick={verificarTudo}>
        {ocupado === 'execucao-validacoes' ? 'A verificar...' : 'Verificar tudo para exportar'}
      </button>
      <div role="status" aria-live="polite">
        {pendencias.length > 0 ? <>
          <p>Para disponibilizar o PowerPoint, falta:</p>
          <ul>{pendencias.map((p) => <li key={p}>{p}</li>)}</ul>
        </> : <p>As verificações aritméticas coincidem. Confirme também a revisão no PDF.</p>}
      </div>
      {erro && <p role="alert" className="erro">{erro}</p>}
      {algumGrupo && <button disabled={bloqueado} onClick={() => { setCategorias({ receitas: null, despesas: null }); setConfirmado(false) }}>Remover capítulos da apresentação</button>}
      <p>Esta confirmação regista a revisão no PDF. Os cálculos também têm de estar verificados para descarregar a apresentação.</p>
      <label className="confirmacao-execucao"><input type="checkbox" disabled={bloqueado} checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />Confirmei no PDF os valores, as colunas, o período e as fontes a apresentar.</label>
      <button disabled={bloqueado || !confirmado || pendencias.length > 0} onClick={exportar}>Descarregar PowerPoint de execução</button>
    </>}
  </section>
}
