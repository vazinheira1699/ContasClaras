import BotaoFonte from './BotaoFonte'

const tipos = { orcamento: 'Orçamento Inicial', execucao: 'Execução orçamental' }
const secoes = {
  orcamento_totais: 'Totais do orçamento', orcamento_receitas: 'Categorias de receitas', orcamento_despesas: 'Categorias de despesas',
  execucao_resumo: 'Resumo de execução', execucao_receitas: 'Capítulos de receitas', execucao_despesas: 'Capítulos de despesas',
  execucao_mapa_receitas: 'Mapa detalhado de receitas', execucao_mapa_despesas: 'Mapa detalhado de despesas',
}

function Evidencia({ fonte }) {
  return <div><p>Página {fonte.pagina}</p><BotaoFonte fonte={fonte} titulo="Fonte da identificação" /><pre>{fonte.excerto}</pre></div>
}

export default function IdentificacaoDocumento({ identificacao, modo }) {
  if (!identificacao) return null
  return <section>
    <h2>Identificação do documento</h2>
    <p>Tipo sugerido: <strong>{identificacao.tipos.map((t) => tipos[t]).join(' e ') || 'não identificado'}</strong>.</p>
    {identificacao.tipos.length > 1 && <p className="aviso">Foram identificadas secções de tipos diferentes. Selecione o percurso e confirme as páginas e o período de cada secção.</p>}
    {identificacao.tipos.length === 1 && !identificacao.tipos.includes(modo) && <p className="aviso">O tipo sugerido difere do modo selecionado. Confirme o tipo no PDF e escolha o modo de análise adequado.</p>}
    {identificacao.entidades.map((e, i) => <p key={i}>Entidade identificada: <strong>{e.valor}</strong> — página {e.fonte.pagina}.</p>)}
    {identificacao.referencias.map((r, i) => <p key={i}>{r.tipo === 'ano_orcamento' ? 'Ano do orçamento' : 'Data de referência da execução'}: <strong>{r.valor}</strong> — página {r.fonte.pagina}.</p>)}
    {(identificacao.entidades.length > 1 || identificacao.referencias.filter((r) => r.tipo === 'data_execucao').length > 1 || identificacao.referencias.filter((r) => r.tipo === 'ano_orcamento').length > 1) && <p className="aviso">Há mais de uma entidade ou referência temporal. As sugestões são opções de seleção; confirme que pertencem ao mesmo âmbito.</p>}
    {identificacao.paginas_sem_texto.length > 0 && <div className="aviso">
      <p>{identificacao.paginas_sem_texto.length} páginas sem texto extraível. A identificação não analisa o conteúdo dessas páginas. Utilize o OCR local nas páginas necessárias e confira o resultado no PDF.</p>
      <details><summary>Consultar páginas sem texto</summary><p>{identificacao.paginas_sem_texto.join(', ')}</p></details>
    </div>}
    <p>Uma página com texto pode conter tabelas apenas em imagem. A presença de texto não garante que todos os valores estejam disponíveis para extração.</p>
    <p>{identificacao.nota}</p>
    <details><summary>Fontes da identificação</summary>
      {[...identificacao.entidades, ...identificacao.referencias].map((r, i) => <Evidencia key={i} fonte={r.fonte} />)}
    </details>
  </section>
}

export function SugestoesPaginas({ identificacao, modo, ocupado, aplicar }) {
  if (!identificacao) return null
  const chaves = Object.keys(secoes).filter((s) => s.startsWith(modo+'_'))
  return <details className="sugestoes-paginas" open>
    <summary>Páginas sugeridas para {tipos[modo]}</summary>
    <p>Use uma sugestão para preencher o respetivo campo da próxima operação. Os dados já revistos são conservados; a extração só começa no botão próprio.</p>
    {chaves.map((chave) => <div key={chave}>
      <h4>{secoes[chave]}</h4>
      {!identificacao.secoes[chave]?.length && <p>Sem sugestão segura para esta secção. Selecione as páginas manualmente.</p>}
      {identificacao.secoes[chave]?.map((c, i) => <article key={i}>
        <p>Páginas físicas {c.paginas.join(', ')}{c.ano ? ` — ano ${c.ano}` : ''}{c.data_referencia ? ` — referência ${c.data_referencia}` : ''}.</p>
        <button disabled={ocupado} onClick={() => aplicar(chave, c)}>Usar páginas {c.paginas.join(', ')} para {secoes[chave].toLowerCase()}</button>
        <div className="acoes-fontes">{c.paginas.map((pagina) => <BotaoFonte key={pagina} fonte={c.evidencias.find((f) => f.pagina === pagina) ?? { pagina }} titulo={secoes[chave]} />)}</div>
        <details><summary>Títulos e cabeçalhos encontrados</summary>
          {c.evidencias.map((f, j) => <Evidencia key={j} fonte={f} />)}
        </details>
      </article>)}
    </div>)}
  </details>
}
