import BotaoFonte from './BotaoFonte'

function Fonte({ fonte, titulo }) {
  return <details>
    <summary>{titulo} — página {fonte.pagina}</summary>
    <BotaoFonte fonte={fonte} titulo={titulo} />
    <pre>{fonte.excerto}</pre>
  </details>
}

export default function MapasExecucao({ conferencia, solicitado, paginas, ocupado, alterarPaginas, conferir, retirar, erro, somenteLeitura = false }) {
  const resultado = conferencia?.resultado
  return <section className="mapas-execucao">
    <h3>Conferência com os mapas detalhados</h3>
    <p>{somenteLeitura ? 'Os mapas reconhecidos foram selecionados e conferidos automaticamente com o resumo. Reveja os períodos, colunas, bases das taxas e páginas de origem.' : 'Compare o resumo com os totais publicados nos mapas NCP26 de receitas e despesas. Para Sousel: páginas físicas 10–13 e 15–19. Noutros documentos, confirme e ajuste a seleção.'}</p>
    <p>A conferência compara os totais publicados nas colunas reconhecidas. O tratamento do saldo anterior e os limites da comparação são indicados abaixo; não são auditadas todas as sub-rubricas. Outros formatos de tabela exigem revisão manual.</p>
    {!somenteLeitura && <><div className="campos-totais">
      {['receitas', 'despesas'].map((tipo) => <label key={tipo}>Páginas do mapa de {tipo}
        <input disabled={ocupado} value={paginas[tipo]} onChange={(e) => alterarPaginas(tipo, e.target.value)} />
      </label>)}
    </div>
    <button disabled={ocupado} onClick={conferir}>Conferir mapas no PDF</button>
    {solicitado && <>
      <p>Esta conferência será incluída na apresentação. Se houver alterações, é necessário repeti-la antes de exportar.</p>
      <button disabled={ocupado} onClick={retirar}>Retirar conferência dos mapas da apresentação</button>
    </>}
    {!solicitado && <p>Conferência adicional ainda não incluída. Pode continuar a apresentar o resumo e os capítulos revistos.</p>}</>}
    {erro && <p role="alert" className="erro">{erro}</p>}
    {solicitado && !resultado && !erro && <p role="status">Conferência pendente. Os resultados anteriores não são utilizados para exportar.</p>}
    {resultado && <>
      <p role="status"><strong>{resultado.coincide ? 'Os totais dos mapas coincidem com o resumo.' : 'Há diferenças a rever entre os mapas e o resumo.'}</strong></p>
      <div className="tabela-mapas">
        <table>
          <caption>Comparação dos montantes (€)</caption>
          <thead><tr><th scope="col">Campo</th><th scope="col">Mapa</th><th scope="col">Resumo</th><th scope="col">Diferença</th><th scope="col">Estado</th></tr></thead>
          <tbody>{resultado.verificacoes.map((v) => <tr key={v.nome}>
            <th scope="row">{v.nome}</th><td>{v.mapa}</td><td>{v.resumo}</td><td>{v.diferenca}</td><td>{v.coincide ? 'Coincide' : 'Rever'}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <h4>Conferência das colunas e das taxas</h4>
      {resultado.internos.map((v) => <p key={v.nome}>{v.nome}: períodos anteriores {v.anteriores} € + período corrente {v.corrente} € = {v.calculado} €; total publicado {v.publicado} € — {v.coincide ? 'coincide' : 'rever'}. Página {v.fonte.pagina}.</p>)}
      {resultado.taxas.map((t) => <div key={t.nome}>
        <h4>{t.nome}</h4>
        <p>Taxa publicada na coluna Período corrente: <strong>{t.publicada}%</strong> (página {t.fonte.pagina}).</p>
        <p>Com o período corrente: {t.numerador_corrente} € / {t.base} € = {t.calculada_corrente === null ? 'não calculável (base zero)' : `${t.calculada_corrente}%`}.</p>
        <p>Com o total, incluindo períodos anteriores: {t.numerador_total} € / {t.base} € = {t.calculada_total === null ? 'não calculável (base zero)' : `${t.calculada_total}%`}.</p>
        <BotaoFonte fonte={t.fonte} titulo={`${t.nome} — taxa publicada ${t.publicada}%`} />
      </div>)}
      {resultado.observacoes.map((o, i) => <p className="aviso" key={i}>{o}</p>)}
      <details>
        <summary>Fórmulas e fontes das comparações</summary>
        {resultado.verificacoes.map((v) => <div key={v.nome}>
          <h4>{v.nome}</h4><p>{v.formula}</p>
          {v.fontes_mapa.map((f, i) => <Fonte key={i} fonte={f} titulo="Linha do mapa" />)}
          {v.fonte_resumo && <Fonte fonte={v.fonte_resumo} titulo="Campo do resumo" />}
          {v.fonte_saldo_anterior && <Fonte fonte={v.fonte_saldo_anterior} titulo="Saldo anterior no quadro de resultado" />}
        </div>)}
        {['receitas', 'despesas'].map((tipo) => <div key={tipo}>
          <h4>Cabeçalhos do mapa de {tipo}</h4>
          <p>Data final: {conferencia.mapas[tipo].data_referencia}. Data inicial: {conferencia.mapas[tipo].data_inicial ?? 'não preenchida no documento'}.</p>
          {conferencia.mapas[tipo].cabecalhos.map((f) => <Fonte key={f.pagina} fonte={f} titulo="Cabeçalho e colunas" />)}
        </div>)}
      </details>
    </>}
  </section>
}
