export function IconeProjeto({ nome, ...props }) {
  const caminhos = {
    documento: <><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z" /><path d="M14 3v6h6M8 13h8M8 17h5" /></>,
    carregar: <><path d="M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5" /></>,
    verificar: <><path d="m9 12 2 2 4-4M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z" /></>,
    grafico: <><path d="M4 3v17h17M8 15V9m5 6V5m5 10v-4" /></>,
    seta: <path d="M4 12h16m-6-6 6 6-6 6" />,
  }
  return <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...props}>{caminhos[nome]}</svg>
}

export default function CabecalhoProjeto({ documento, ocupado, modo }) {
  const gerando = ocupado.includes('powerpoint')
  const etapa = !documento ? 0 : gerando ? 2 : 1
  const passos = [
    ['carregar', 'Documento', 'Carregar e interpretar', '#carregar-documento'],
    ['verificar', 'Revisão', 'Conferir valores e fontes', '#revisao'],
    ['grafico', 'Apresentação', 'Confirmar e gerar', '#apresentacao'],
  ]
  const entidade = documento?.identificacao?.entidades
  const excel = documento?.formato === 'xlsx'
  return <>
    <header className="barra-projeto" id="inicio">
      <a className="marca-projeto" href="#inicio" aria-label="ContasClaras — início">
        <span className="simbolo-projeto"><IconeProjeto nome="grafico" /></span>
        <span>Contas<span className="marca-destaque">Claras</span><small>FINANÇAS AUTÁRQUICAS</small></span>
      </a>
      <div className="nota-local"><span aria-hidden="true" />Processamento local</div>
    </header>
    <div className={`abertura-projeto ${documento ? 'com-documento' : ''}`}>
      <div>
        <p className="sobretitulo">DOS DOCUMENTOS À COMPREENSÃO</p>
        <h1>Contas públicas.<br /><span>Leitura mais clara.</span></h1>
        <p className="introducao-projeto">Interprete orçamentos, relatórios de execução e balanços, reveja os valores na fonte e prepare apresentações com rigor.</p>
        <a className="atalho-projeto" href={documento ? '#revisao' : '#carregar-documento'}>{documento ? 'Rever o documento' : 'Começar com um documento'}<IconeProjeto nome="seta" /></a>
      </div>
      {documento ? <aside className="documento-em-foco" aria-label="Documento em análise">
        <span className="etiqueta-projeto"><IconeProjeto nome="documento" />DOCUMENTO EM ANÁLISE</span>
        <h2>{documento.ficheiro}</h2>
        <p>{excel ? 'Selecione e reveja a entidade no painel de balanço.' : entidade?.length === 1 ? entidade[0].valor : 'Confirme a entidade nas fontes identificadas.'}</p>
        <dl><div><dt>{excel ? 'Entidades' : 'Páginas'}</dt><dd>{excel ? documento.entidades.length : documento.total_paginas}</dd></div><div><dt>Percurso selecionado</dt><dd>{excel ? 'Balanço patrimonial' : modo === 'execucao' ? 'Execução orçamental' : 'Orçamento Inicial'}</dd></div></dl>
        <span className="estado-documento">{excel ? `Livro identificado · período ${documento.ano ?? 'por confirmar'}` : documento.leitura?.completo ? 'Leitura concluída · revisão necessária' : 'Consulte o resultado da leitura'}</span>
      </aside> : <aside className="ilustracao-projeto" aria-label="Previsões, cobranças e pagamentos são analisados separadamente">
        <span className="etiqueta-projeto"><IconeProjeto nome="documento" />LEITURA COM CONTEXTO</span>
        <p className="frase-projeto">Previsto é uma coisa.<br /><strong>Executado é outra.</strong></p>
        <div className="conceitos-projeto"><span><i />Previsões</span><span><i />Cobranças</span><span><i />Pagamentos</span></div>
        <p className="rodape-ilustracao"><IconeProjeto nome="verificar" />Cada valor, a sua fonte.</p>
      </aside>}
    </div>
    <nav className="percurso-projeto" aria-label="Etapas da análise">
      <ol>{passos.map(([icone, titulo, detalhe, destino], i) => <li key={titulo} className={i === etapa ? 'etapa-atual' : i < etapa ? 'etapa-anterior' : ''}>
        {i === 0 || documento ? <a href={destino} aria-current={i === etapa ? 'step' : undefined}><span className="numero-etapa">{String(i + 1).padStart(2, '0')}</span><span><strong>{titulo}</strong><small>{detalhe}</small></span><IconeProjeto nome={icone} /></a> : <span className="etapa-indisponivel"><span className="numero-etapa">{String(i + 1).padStart(2, '0')}</span><span><strong>{titulo}</strong><small>{detalhe}</small></span><IconeProjeto nome={icone} /></span>}
      </li>)}</ol>
    </nav>
  </>
}
