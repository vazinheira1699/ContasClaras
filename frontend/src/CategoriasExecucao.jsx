import GraficoExecucao from './GraficoExecucao'
import BotaoFonte from './BotaoFonte'

export default function CategoriasExecucao({ tipo, grupo, paginas, setPaginas, ocupado, extrair, alterar, verificar, adicionar, remover }) {
  const etiquetas = tipo === 'receitas' ? ['Previsto', 'Cobrado'] : ['Dotações', 'Pago']
  return <section>
    <h3>Capítulos de {tipo}</h3>
    <label>Páginas dos capítulos (separadas por vírgulas)
      <input value={paginas} disabled={ocupado} onChange={(e) => setPaginas(e.target.value)} />
    </label>
    <button disabled={ocupado} onClick={extrair}>Extrair capítulos de {tipo}</button>
    {grupo && <>
      <p>Fonte: {grupo.ficheiro}, páginas {grupo.paginas.join(', ')}. {grupo.entidade} — referência {grupo.data_referencia}.</p>
      <p className="aviso">Reveja ambas as colunas e os capítulos. Não inclua totais ou subtotais. {tipo === 'receitas' ? 'O saldo anterior fica separado.' : 'Dotações e despesas pagas têm significados diferentes.'}</p>
      {grupo.rubricas.map((r, i) => <fieldset disabled={ocupado} key={i}>
        <legend>Capítulo {i+1}</legend>
        <div className="campos-totais">
          <label>Código<input value={r.codigo} onChange={(e) => alterar(i, 'codigo', e.target.value)} /></label>
          <label>Designação<input value={r.designacao} onChange={(e) => alterar(i, 'designacao', e.target.value)} /></label>
          <label>{etiquetas[0]} (€)<input value={r.previsto ?? ''} placeholder="Não identificado" onChange={(e) => alterar(i, 'previsto', e.target.value || null)} /></label>
          <label>{etiquetas[1]} (€)<input value={r.executado ?? ''} placeholder="Não identificado" onChange={(e) => alterar(i, 'executado', e.target.value || null)} /></label>
        </div>
        <label>Página de origem<input type="number" min="1" value={r.fonte?.pagina ?? ''} onChange={(e) => alterar(i, 'fonte', { excerto: r.fonte?.excerto ?? '', pagina: Number(e.target.value) })} /></label>
        <label>Excerto com as duas colunas<textarea rows="3" value={r.fonte?.excerto ?? ''} onChange={(e) => alterar(i, 'fonte', { pagina: r.fonte?.pagina ?? grupo.paginas[0], excerto: e.target.value })} /></label>
        <BotaoFonte fonte={r.fonte} titulo={`${r.designacao} — ${etiquetas[0]}: ${r.previsto ?? 'não identificado'} €; ${etiquetas[1]}: ${r.executado ?? 'não identificado'} €`} />
        <button onClick={() => remover(i)}>Remover capítulo</button>
      </fieldset>)}
      <button disabled={ocupado || grupo.rubricas.length >= 30} onClick={adicionar}>Adicionar capítulo</button>{' '}
      <button disabled={ocupado} onClick={verificar}>Verificar as duas somas de {tipo}</button>
      {grupo.observacoes.map((o, i) => <p key={i}>{o}</p>)}
      {grupo.verificacao && <div role="status">
        {grupo.verificacao.verificacoes.map((v, i) => <p key={v.coluna}>{etiquetas[i]}: soma {v.soma} €; total {v.total} €; diferença {v.diferenca} € — {v.coincide ? 'coincide' : 'rever'}.</p>)}
        <p>{grupo.verificacao.nota}</p>
        {grupo.verificacao.coincide && <GraficoExecucao titulo={`Capítulos de ${tipo}`} etiquetas={etiquetas}
          linhas={grupo.rubricas.map((r) => ({ nome: `${r.codigo} — ${r.designacao}`, valores: [r.previsto, r.executado] }))}
          fonte={`${grupo.ficheiro}, páginas ${grupo.paginas.join(', ')}`} />}
      </div>}
    </>}
  </section>
}
