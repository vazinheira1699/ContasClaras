import { useRef, useState } from 'react'
import './App.css'
import Execucao from './Execucao'
import IdentificacaoDocumento, { SugestoesPaginas } from './IdentificacaoDocumento'
import { configurarOrcamento, orcamentoAutomatico } from './identificacaoProjeto'
import { PdfFonteContext } from './pdfFonteContext'
import BotaoFonte from './BotaoFonte'
import VisualizadorPdf from './VisualizadorPdf'
import OcrDocumento from './OcrDocumento'
import LeituraDocumento from './LeituraDocumento'
import { prepararPdf } from './leituraPdf'
import OrcamentoAutomatico from './OrcamentoAutomatico'
import ExecucaoAutomatica from './ExecucaoAutomatica'
import CabecalhoProjeto, { IconeProjeto } from './CabecalhoProjeto'
import BalancoExcel from './BalancoExcel'
import DocumentoIA from './DocumentoIA'
import EstiloApresentacao from './EstiloApresentacao'
import { ESTILO_INICIAL, estiloParaNovoDocumento, estiloParaPedido } from './estiloApresentacaoProjeto'
import { conferirConteudoDocumento, formatoDocumento, prepararBalancoExcel } from './documentoEntrada'


function GraficoOrcamento({ totais }) {
  const converter = (valor) => {
    if (valor == null) return NaN
    const texto = String(valor).trim().replace(/[\u00a0\u202f]/g, ' ')
    const formato = /^-?(?:[0-9]+|[0-9]{1,3}(?: [0-9]{3})+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]{1,2})?$/
    if (!formato.test(texto)) return NaN
    return Number(texto.replace(/[ .]/g, '').replace(',', '.'))
  }
  const atual = converter(totais.dados.receita_total)
  const anterior = converter(totais.dados.orcamento_inicial_anterior)
  const maximo = Math.max(atual, anterior)
  if (![atual, anterior].every(Number.isFinite) || Math.min(atual, anterior) < 0 || maximo <= 0) return null
  const euros = (v) => new Intl.NumberFormat('pt-PT', { style: 'currency', currency: 'EUR' }).format(v)
  return (
    <figure style={{ margin: '24px 0', padding: 24, background: '#f7f9fc', borderRadius: 12 }}>
      <figcaption><h3>Comparação dos orçamentos iniciais</h3><p>Valores previstos, em euros.</p></figcaption>
      {[[totais.dados.ano_anterior, anterior, '#607d9b'], [totais.dados.ano, atual, '#12695c']].map(([ano, valor, cor], i) => (
        <div key={i} style={{ margin: '24px 0' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
            <strong>{ano || 'Ano não identificado'}</strong><span>{euros(valor)}</span>
          </div>
          <div aria-hidden="true" style={{ height: 36, background: '#e5eaf1', borderRadius: 6, overflow: 'hidden' }}>
            <div style={{ height: '100%', width: `${valor / maximo * 100}%`, background: cor }} />
          </div>
        </div>
      ))}
      <p>Escala iniciada em zero. Fonte: {totais.ficheiro}, página {totais.pagina_fonte}.</p>
      <p>O ano atual usa a receita total prevista. Confirme o mesmo âmbito nos dois anos.</p>
    </figure>
  )
}

function RevisaoCategorias({ grupo, tipo, ocupado, erro, alterar, remover, adicionar, verificar }) {
  if (!grupo) return null
  const estiloInput = { padding: 10, border: '1px solid #b8c4d4', borderRadius: 6, width: '100%', margin: 0 }
  return (
    <section>
      <h2>Categorias de {tipo}</h2>
      <p>Fonte: {grupo.ficheiro} — página {grupo.pagina_fonte}</p>
      <BotaoFonte fonte={{ pagina: grupo.pagina_fonte }} titulo={`Categorias de ${tipo}`} />
      <p className="aviso">Reveja os capítulos no PDF. Não misture subtotais e linhas de detalhe. A soma correta não garante que as designações estão certas.</p>
      <p><strong>Ano das categorias:</strong> {grupo.ano}</p>
      <p><strong>Referência ao ano (página {grupo.pagina_fonte_ano ?? grupo.pagina_fonte}):</strong> {grupo.evidencia_ano || 'Não disponível'}</p>
      <BotaoFonte fonte={{ pagina: grupo.pagina_fonte_ano ?? grupo.pagina_fonte, excerto: grupo.evidencia_ano }} titulo={`Ano das categorias de ${tipo}`} />
      <p>Para corrigir o ano, reveja o ano nos totais e volte a extrair as categorias. Não basta trocar o rótulo do ano.</p>
      <div style={{ overflowX: 'auto', margin: '20px 0' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead><tr><th style={{ textAlign: 'left' }}>Categoria</th><th style={{ textAlign: 'left' }}>Valor (€)</th><th>Ação</th></tr></thead>
          <tbody>{grupo.rubricas.map((r, i) => (
            <tr key={i}>
              <td style={{ padding: 6, minWidth: 240 }}><input aria-label={`Categoria ${i+1} de ${tipo}`} style={estiloInput} disabled={Boolean(ocupado)} value={r.designacao} onChange={(e) => alterar('designacao', e.target.value, i)} /></td>
              <td style={{ padding: 6, minWidth: 160 }}><input aria-label={`Valor da categoria ${i+1} de ${tipo}`} style={estiloInput} disabled={Boolean(ocupado)} value={r.valor} onChange={(e) => alterar('valor', e.target.value, i)} /></td>
              <td style={{ padding: 6 }}><button type="button" disabled={Boolean(ocupado)} onClick={() => remover(i)}>Remover</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <button type="button" disabled={Boolean(ocupado) || grupo.rubricas.length >= 30} onClick={adicionar}>Adicionar categoria</button>{' '}
      <button type="button" disabled={Boolean(ocupado) || !grupo.rubricas.length} onClick={verificar}>Verificar soma das {tipo}</button>
      {grupo.observacoes?.map((o, i) => <p key={i}>{o}</p>)}
      {erro && <p role="alert" className="erro">{erro}</p>}
      {grupo.verificacao ? (
        <div role="status">
          <p><strong>Soma:</strong> {grupo.verificacao.soma} €</p>
          <p><strong>Total esperado:</strong> {grupo.verificacao.total_esperado} €</p>
          <p><strong>Diferença:</strong> {grupo.verificacao.diferenca} €</p>
          <p className="aviso">{grupo.verificacao.coincide ? 'A soma coincide. Mantém-se necessária a revisão no PDF.' : 'A soma não coincide. Corrija os valores ou as categorias antes de exportar.'}</p>
        </div>
      ) : <p>Estado: soma por verificar.</p>}
    </section>
  )
}

function prepararImportacao(projeto, documento, hashPdf) {
  const objeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)
  if (!objeto(projeto) || ![1, 2, 3].includes(projeto.versao_formato)) {
    throw new Error('Este JSON não é uma versão suportada do ContasClaras.')
  }
  if (!documento) throw new Error('Carregue primeiro o PDF original com Ler PDF.')
  if (typeof projeto.ficheiro_origem !== 'string' || !projeto.ficheiro_origem.trim()) {
    throw new Error('O JSON não identifica o PDF de origem.')
  }
  let aviso = ''
  if (projeto.versao_formato === 3) {
    if (!/^[a-f0-9]{64}$/.test(projeto.pdf_sha256 ?? '') || projeto.pdf_sha256 !== hashPdf) {
      throw new Error('O conteúdo do PDF carregado não corresponde ao PDF deste projeto. Carregue o ficheiro original correto.')
    }
  } else {
    if (projeto.ficheiro_origem !== documento.ficheiro) {
      throw new Error('O nome do PDF não corresponde ao nome guardado neste JSON antigo.')
    }
    aviso = 'JSON antigo: foi comparado apenas o nome do PDF. Confirme que é a mesma versão do documento.'
  }
  const paginaValida = (p) => Number.isInteger(p) && p >= 1 && p <= documento.total_paginas
  if (!paginaValida(projeto.pagina_fonte)) throw new Error('A página dos totais não existe neste PDF.')
  if (!objeto(projeto.dados)) throw new Error('Faltam os dados dos totais no JSON.')
  const texto = (v, limite = 200) => {
    if (v === null || v === undefined) return null
    if (typeof v !== 'string' || v.length > limite) throw new Error('O JSON contém um campo de texto inválido ou demasiado longo.')
    return v
  }
  const ano = (v) => {
    if (v === null || v === undefined || v === '') return null
    if (!/^(19|20|21)\d{2}$|^2200$/.test(String(v))) throw new Error('O JSON contém um ano inválido.')
    return Number(v)
  }
  const observacoes = (v) => {
    if (v == null) return []
    if (!Array.isArray(v) || v.length > 100) throw new Error('Lista de observações inválida.')
    return v.map((t) => texto(t, 2000) ?? '')
  }
  const dados = {
    entidade: texto(projeto.dados.entidade, 140),
    ano: ano(projeto.dados.ano),
    tipo_documento: texto(projeto.dados.tipo_documento, 100),
    receita_total: texto(projeto.dados.receita_total, 30),
    despesa_total: texto(projeto.dados.despesa_total, 30),
    ano_anterior: ano(projeto.dados.ano_anterior),
    orcamento_inicial_anterior: texto(projeto.dados.orcamento_inicial_anterior, 30),
    variacao_percentual: texto(projeto.dados.variacao_percentual, 30),
    observacoes: observacoes(projeto.dados.observacoes),
  }
  if (projeto.categorias != null && !objeto(projeto.categorias)) throw new Error('Categorias inválidas no JSON.')
  const categorias = { receitas: null, despesas: null }
  for (const tipo of ['receitas', 'despesas']) {
    const grupo = projeto.categorias?.[tipo]
    if (grupo == null) continue
    if (!objeto(grupo) || !paginaValida(grupo.pagina_fonte) || !Array.isArray(grupo.rubricas) || grupo.rubricas.length > 30) {
      throw new Error(`As categorias de ${tipo} têm um formato inválido.`)
    }
    const anoGrupo = ano(grupo.ano)
    if (anoGrupo === null || anoGrupo !== dados.ano) throw new Error(`O ano das ${tipo} não coincide com o ano dos totais. Não foi importado nenhum dado.`)
    const paginaAno = grupo.pagina_fonte_ano ?? grupo.pagina_fonte
    if (!paginaValida(paginaAno)) throw new Error('Página de referência do ano inválida.')
    categorias[tipo] = {
      ficheiro: documento.ficheiro, tipo, ano: anoGrupo,
      pagina_fonte: grupo.pagina_fonte, pagina_fonte_ano: paginaAno,
      evidencia_ano: texto(grupo.evidencia_ano, 18000) ?? '',
      rubricas: grupo.rubricas.map((r) => {
        if (!objeto(r)) throw new Error('Uma das rubricas do JSON é inválida.')
        return { designacao: texto(r.designacao, 140) ?? '', valor: texto(r.valor, 30) ?? '' }
      }),
      observacoes: observacoes(grupo.observacoes),
      estado: 'Por rever', verificacao: null,
    }
  }
  return {
    totais: { ficheiro: documento.ficheiro, pagina_fonte: projeto.pagina_fonte, dados, estado: 'Por rever' },
    categorias,
    aviso: `Projeto reaberto. Verifique novamente os cálculos e ambas as somas. ${aviso}`,
  }
}

function App() {
  const inputPdf = useRef(null)
  const controloLeitura = useRef(null)
  const [progressoLeitura, setProgressoLeitura] = useState(null)
  const [fonteVisualizacao, setFonteVisualizacao] = useState(null)
  const [animacoes, setAnimacoes] = useState(true)
  const [estilo, setEstilo] = useState(ESTILO_INICIAL)
  const [modo, setModo] = useState('orcamento')
  const [configPreparacao, setConfigPreparacao] = useState({ ano: '', totais: '5', receitas: '8', despesas: '15' })
  const [preparacao, setPreparacao] = useState(null)
  const [hashPdf, setHashPdf] = useState('')
  const [mensagemProjeto, setMensagemProjeto] = useState('')
  const [categorias, setCategorias] = useState({ receitas: null, despesas: null })
  const [ficheiro, setFicheiro] = useState(null)
  const [documento, setDocumento] = useState(null)
  const [balancoExcel, setBalancoExcel] = useState(null)
  const [pagina, setPagina] = useState(1)
  const [analise, setAnalise] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState('')
  const [totais, setTotais] = useState(null)
  const [validacao, setValidacao] = useState(null)
  const [aArrastar, setAArrastar] = useState(false)
  // Percurso único (IA local) por omissão; o percurso anterior fica disponível enquanto o novo é testado.
  const [percursoAnterior, setPercursoAnterior] = useState(false)
  const [documentoIA, setDocumentoIA] = useState(null)

  async function fazerPedido(url, pdf = ficheiro) {
    const dados = new FormData()
    dados.append('ficheiro', pdf)

    let resposta

    try {
      resposta = await fetch(url, {
        method: 'POST',
        body: dados,
      })
    } catch {
      throw new Error(
        'Não foi possível ligar ao servidor. Confirme que o Python está a funcionar.'
      )
    }

    const conteudo = await resposta.json().catch(() => null)

    if (!resposta.ok) {
      throw new Error(
        typeof conteudo?.detail === 'string'
          ? conteudo.detail
          : `O servidor devolveu um erro (${resposta.status}).`
      )
    }

    if (!conteudo) {
      throw new Error('O servidor devolveu uma resposta inválida.')
    }

    return conteudo
  }

  async function carregarCopia(pdf) {
    if (ocupado) return
    setOcupado('carregar-ocr')
    try {
      // Preparar tudo antes de substituir a análise. Uma falha conserva o estado.
      const hash = await crypto.subtle.digest('SHA-256', await pdf.arrayBuffer())
      const dados = await fazerPedido('/api/ler-pdf', pdf)
      setFicheiro(pdf)
      setEstilo(estiloParaNovoDocumento)
      if (inputPdf.current) inputPdf.current.value = ''
      setHashPdf(Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, '0')).join(''))
      setDocumento(dados)
      setFonteVisualizacao(null)
      setPagina(1)
      setAnalise(null)
      setTotais(null)
      setValidacao(null)
      setCategorias({ receitas: null, despesas: null })
      setPreparacao(null)
      setConfigPreparacao({ ano: '', totais: '5', receitas: '8', despesas: '15' })
      setMensagemProjeto('')
      setErro('')
    } finally { setOcupado('') }
  }

  async function lerPDF(evento, selecionado) {
    evento?.preventDefault()
    const pdf = selecionado ?? ficheiro
    if (!pdf || ocupado) return
    let formato
    try { formato = formatoDocumento(pdf) }
    catch (e) { setErro(e.message); return }
    if (!percursoAnterior) {
      setErro(''); setFicheiro(pdf); setEstilo(estiloParaNovoDocumento); setDocumento(null); setBalancoExcel(null); setHashPdf('')
      try { await conferirConteudoDocumento(pdf, formato) } catch (e) { setErro(e.message); return }
      setDocumentoIA({ ficheiro: pdf, chave: Date.now() })
      return
    }
    setDocumentoIA(null)
    const controlo = new AbortController()
    controloLeitura.current = controlo
    setProgressoLeitura(null)
    setFicheiro(pdf)
    setEstilo(estiloParaNovoDocumento)

    setOcupado('leitura')
    setErro('')
    setHashPdf('')
    setMensagemProjeto('')
    setPreparacao(null)
    setConfigPreparacao({ ano: '', totais: '5', receitas: '8', despesas: '15' })
    setDocumento(null)
    setBalancoExcel(null)
    setFonteVisualizacao(null)
    setCategorias({ receitas: null, despesas: null })
    setAnalise(null)
    setTotais(null)
    setValidacao(null)

    try {
      await conferirConteudoDocumento(pdf, formato)
      const bytes = await pdf.arrayBuffer()
      const hash = await crypto.subtle.digest('SHA-256', bytes)
      const identificador = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, '0')).join('')
      if (formato === 'xlsx') {
        const dados = await prepararBalancoExcel(pdf, identificador, null, controlo.signal)
        if (controlo.signal.aborted) return
        setHashPdf(identificador); setBalancoExcel(dados)
        return
      }
      const dados = await prepararPdf(pdf, setProgressoLeitura, controlo.signal)
      if (controlo.signal.aborted) return
      if (dados.pdf_sha256 !== identificador) throw new Error('A leitura recebida não corresponde ao PDF selecionado. Volte a carregar o documento.')
      setHashPdf(identificador)
      setDocumento(dados)
      setPagina(1)
      setConfigPreparacao(orcamentoAutomatico(dados.identificacao, dados.total_paginas))
      if (dados.identificacao?.tipos.length === 1) setModo(dados.identificacao.tipos[0])
    } catch (error) {
      setErro(error.name === 'AbortError' ? 'Leitura cancelada. Pode voltar a ler este PDF ou selecionar outro documento.' : error.message)
    } finally {
      controloLeitura.current = null
      setProgressoLeitura(null)
      setOcupado('')
    }
  }

  async function analisarPagina() {
    if (!documento || ocupado) return

    setOcupado('analise')
    setErro('')
    setAnalise(null)

    try {
      const dados = await fazerPedido(
        `/api/analisar-pagina?pagina=${pagina}`
      )
      setAnalise(dados)
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado('')
    }
  }

  async function extrairTotais() {
    if (!documento || ocupado) return

    invalidarSomas()
    setCategorias({ receitas: null, despesas: null })
    setPreparacao(null)
    setOcupado('totais')
    setErro('')
    setTotais(null)
    setValidacao(null)

    try {
      const dados = await fazerPedido(
        `/api/extrair-totais?pagina=${pagina}`
      )
      setTotais(dados)
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado('')
    }
  }

  function invalidarSomas() {
    setCategorias((c) => ({
      receitas: c.receitas ? { ...c.receitas, verificacao: null } : null,
      despesas: c.despesas ? { ...c.despesas, verificacao: null } : null,
    }))
  }

  function alterarTotal(campo, valor) {
    setPreparacao(null)
    if (campo === 'ano') setCategorias({ receitas: null, despesas: null })
    else invalidarSomas()
    setValidacao(null)
    setErro('')

    setTotais((atual) => ({
      ...atual,
      estado: 'Por rever',
      dados: {
        ...atual.dados,
        [campo]: valor,
      },
    }))
  }

  async function validarTotais() {
    if (!totais || ocupado) return

    setPreparacao(null)
    setOcupado('validacao')
    setErro('')
    setValidacao(null)

    try {
      let resposta

      try {
        resposta = await fetch('/api/validar-totais', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            receita_total: totais.dados.receita_total ?? '',
            despesa_total: totais.dados.despesa_total ?? '',
            orcamento_inicial_anterior:
              totais.dados.orcamento_inicial_anterior ?? '',
          }),
        })
      } catch {
        throw new Error(
          'Não foi possível ligar ao servidor. Confirme que o Python está a funcionar.'
        )
      }

      const dados = await resposta.json().catch(() => null)

      if (!resposta.ok) {
        throw new Error(
          typeof dados?.detail === 'string'
            ? dados.detail
            : `Não foi possível verificar os cálculos (${resposta.status}).`
        )
      }

      if (!dados) {
        throw new Error('O servidor devolveu uma resposta inválida.')
      }

      setValidacao(dados)
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado('')
    }
  }
  function descarregarDados() {
    if (!totais || !hashPdf || ocupado) return

    const dadosParaGuardar = {
      versao_formato: 3,
      pdf_sha256: hashPdf,
      categorias,
      guardado_em: new Date().toISOString(),
      ficheiro_origem: totais.ficheiro,
      pagina_fonte: totais.pagina_fonte,
      dados: totais.dados,
      verificacao_aritmetica: validacao,
      estado: totais.estado,
    }

    const conteudo = JSON.stringify(dadosParaGuardar, null, 2)

    const blob = new Blob([conteudo], {
      type: 'application/json;charset=utf-8',
    })

    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')

    link.href = url
    link.download = `contasclaras-pagina-${totais.pagina_fonte}.json`

    document.body.appendChild(link)
    link.click()
    link.remove()

    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  async function descarregarPowerPoint() {
    if (!totais || !validacao || ocupado) return
    const algumGrupo = categorias.receitas || categorias.despesas
    if (algumGrupo && !(categorias.receitas?.verificacao?.coincide && categorias.despesas?.verificacao?.coincide)) {
      setErro('Extraia receitas e despesas e verifique ambas as somas antes de exportar seis diapositivos.')
      return
    }
    setOcupado('powerpoint')
    setErro('')
    try {
      const ano = String(totais.dados.ano ?? '').trim()
      const anterior = String(totais.dados.ano_anterior ?? '').trim()
      if (!/^\d{4}$/.test(ano) || !/^\d{4}$/.test(anterior)) {
        throw new Error('Preencha os dois anos com quatro algarismos.')
      }
      const resposta = await fetch('/api/gerar-powerpoint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          animacoes,
          estilo: estiloParaPedido(estilo),
          receitas: prepararGrupo(categorias.receitas),
          despesas: prepararGrupo(categorias.despesas),
          entidade: totais.dados.entidade ?? '',
          ano: Number(ano),
          ano_anterior: Number(anterior),
          tipo_documento: totais.dados.tipo_documento ?? '',
          receita_total: totais.dados.receita_total ?? '',
          despesa_total: totais.dados.despesa_total ?? '',
          orcamento_inicial_anterior: totais.dados.orcamento_inicial_anterior ?? '',
          ficheiro_origem: totais.ficheiro,
          pagina_fonte: totais.pagina_fonte,
        }),
      })
      if (!resposta.ok) {
        const erroServidor = await resposta.json().catch(() => null)
        const detalhe = erroServidor?.detail
        throw new Error(typeof detalhe === 'string' ? detalhe
          : Array.isArray(detalhe) ? detalhe.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join('; ')
          : `Não foi possível gerar a apresentação (${resposta.status}).`)
      }
      const blob = await resposta.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `ContasClaras-${ano}.pptx`
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setErro(error instanceof TypeError
        ? 'Não foi possível ligar ao servidor. Confirme que o Python está a funcionar.'
        : error.message)
    } finally {
      setOcupado('')
    }
  }


  function prepararGrupo(grupo) {
    if (!grupo) return null
    return { ano: Number(grupo.ano), pagina_fonte: grupo.pagina_fonte, rubricas: grupo.rubricas }
  }

  async function extrairCategorias(tipo) {
    if (!documento || ocupado) return
    const ano = String(totais?.dados.ano ?? '').trim()
    if (!/^\d{4}$/.test(ano) || Number(ano) < 1900 || Number(ano) > 2200) {
      setErro('Extraia primeiro os totais e confirme o campo Ano. Esse ano será usado para escolher a coluna das categorias.')
      return
    }
    setPreparacao(null)
    setOcupado(tipo)
    setErro('')
    setCategorias((atual) => ({ ...atual, [tipo]: null }))
    try {
      const grupo = await fazerPedido(`/api/extrair-categorias?pagina=${pagina}&tipo=${tipo}&ano_esperado=${ano}`)
      setCategorias((atual) => ({ ...atual, [tipo]: { ...grupo, verificacao: null } }))
    } catch (e) {
      setErro(e.message)
    } finally { setOcupado('') }
  }

  function editarCategoria(tipo, campo, valor, indice) {
    setPreparacao(null)
    setErro('')
    setCategorias((atual) => ({
      ...atual,
      [tipo]: {
        ...atual[tipo], verificacao: null,
        ...(campo === 'ano' ? { ano: valor } : {
          rubricas: atual[tipo].rubricas.map((r, i) => i === indice ? { ...r, [campo]: valor } : r),
        }),
      },
    }))
  }

  function mudarLinhas(tipo, indice = null) {
    setPreparacao(null)
    setCategorias((atual) => ({ ...atual, [tipo]: {
      ...atual[tipo], verificacao: null,
      rubricas: indice === null ? [...atual[tipo].rubricas, { designacao: '', valor: '' }]
        : atual[tipo].rubricas.filter((_, i) => i !== indice),
    } }))
  }

  async function verificarCategorias(tipo) {
    if (!totais || ocupado) { setErro('Extraia primeiro os totais, normalmente na página 5 deste PDF.'); return }
    setPreparacao(null)
    setOcupado(`soma-${tipo}`)
    setErro('')
    try {
      const grupo = categorias[tipo]
      const ano = String(grupo.ano ?? '').trim()
      const anoEsperado = String(totais.dados.ano ?? '').trim()
      if (!/^\d{4}$/.test(ano) || !/^\d{4}$/.test(anoEsperado)) throw new Error('Preencha o ano das categorias e o ano dos totais com quatro algarismos.')
      const resposta = await fetch('/api/validar-categorias', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...prepararGrupo(grupo), ano_esperado: Number(anoEsperado),
          total_esperado: totais.dados[tipo === 'receitas' ? 'receita_total' : 'despesa_total'] ?? '' }),
      })
      const dados = await resposta.json().catch(() => null)
      if (!resposta.ok) throw new Error(typeof dados?.detail === 'string' ? dados.detail : 'Verifique o ano, as designações e os valores das categorias.')
      if (!dados) throw new Error('Resposta inválida do servidor.')
      setCategorias((atual) => ({ ...atual, [tipo]: { ...atual[tipo], verificacao: dados } }))
    } catch (e) { setErro(e.message) }
    finally { setOcupado('') }
  }

  async function importarProjeto(evento) {
    const input = evento.target
    const json = input.files?.[0]
    if (!json || ocupado) return
    setPreparacao(null)
    setOcupado('importacao')
    setErro('')
    setMensagemProjeto('')
    try {
      if (json.size > 2 * 1024 * 1024) throw new Error('O JSON excede o limite de 2 MB.')
      let conteudo
      try { conteudo = JSON.parse((await json.text()).replace(/^\uFEFF/, '')) }
      catch { throw new Error('Não foi possível ler o JSON. Selecione um ficheiro exportado pelo ContasClaras.') }
      const preparado = prepararImportacao(conteudo, documento, hashPdf)
      // Só alterar o estado depois de verificar todo o ficheiro.
      setTotais(preparado.totais)
      setCategorias(preparado.categorias)
      setPagina(preparado.totais.pagina_fonte)
      setAnalise(null)
      setValidacao(null)
      setMensagemProjeto(preparado.aviso)
    } catch (e) { setErro(e.message) }
    finally { setOcupado(''); input.value = '' }
  }

  async function pedirJSON(url, dados) {
    let resposta
    try {
      resposta = await fetch(url, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(dados),
      })
    } catch { throw new Error('Não foi possível ligar ao servidor Python.') }
    const resultado = await resposta.json().catch(() => null)
    if (!resposta.ok) {
      const detalhe = resultado?.detail
      throw new Error(typeof detalhe === 'string' ? detalhe
        : Array.isArray(detalhe) ? detalhe.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join('; ')
        : `O servidor devolveu um erro (${resposta.status}).`)
    }
    if (!resultado) throw new Error('O servidor devolveu uma resposta inválida.')
    return resultado
  }

  async function prepararApresentacao() {
    if (!documento || !ficheiro || ocupado) return
    const ano = Number(configPreparacao.ano)
    const paginas = ['totais', 'receitas', 'despesas'].map((tipo) => Number(configPreparacao[tipo]))
    if (!/^\d{4}$/.test(String(configPreparacao.ano).trim()) || ano < 1900 || ano > 2200) {
      setErro('Indique o ano do orçamento que confirmou no PDF, por exemplo 2026.')
      return
    }
    if (paginas.some((p) => !Number.isInteger(p) || p < 1 || p > documento.total_paginas)) {
      setErro(`As três páginas devem estar entre 1 e ${documento.total_paginas}.`)
      return
    }
    const semTexto = paginas.find((p) => !documento.paginas[p - 1]?.texto?.trim())
    if (semTexto !== undefined) {
      setErro(`A página ${semTexto} não tem texto extraível. Selecione outra página.`)
      return
    }

    setOcupado('preparacao')
    setErro('')
    setMensagemProjeto('')
    setAnalise(null)
    setTotais(null)
    setValidacao(null)
    setCategorias({ receitas: null, despesas: null })
    const etapas = [
      'Extrair totais', 'Verificar cálculos dos totais',
      'Extrair receitas', 'Verificar soma das receitas',
      'Extrair despesas', 'Verificar soma das despesas',
    ].map((nome) => ({ nome, estado: 'pendente' }))
    let atual = 0
    const atualizar = (indice, estado) => {
      etapas[indice] = { ...etapas[indice], estado }
      setPreparacao({ etapas: etapas.map((e) => ({ ...e })), concluida: false })
    }

    try {
      atualizar(0, 'a decorrer')
      setPagina(paginas[0])
      const extraidos = await fazerPedido(`/api/extrair-totais?pagina=${paginas[0]}`)
      setTotais(extraidos)
      const dados = extraidos.dados
      if (Number(dados.ano) !== ano) {
        throw new Error(`A IA indicou ${dados.ano ?? 'um ano ausente'} nos totais, mas foi selecionado o ano ${ano}. Reveja os totais no PDF antes de continuar manualmente.`)
      }
      if (!String(dados.tipo_documento ?? '').toLocaleLowerCase('pt-PT').includes('orçamento inicial')) {
        throw new Error('O tipo extraído não identifica um orçamento inicial. Reveja o documento e o campo Tipo de documento antes de continuar.')
      }
      atualizar(0, 'concluída')

      atual = 1
      atualizar(atual, 'a decorrer')
      const calculos = await pedirJSON('/api/validar-totais', {
        receita_total: dados.receita_total ?? '',
        despesa_total: dados.despesa_total ?? '',
        orcamento_inicial_anterior: dados.orcamento_inicial_anterior ?? '',
      })
      setValidacao(calculos)
      atualizar(atual, 'concluída')

      for (const [tipo, numeroPagina, indice] of [
        ['receitas', paginas[1], 2], ['despesas', paginas[2], 4],
      ]) {
        atual = indice
        atualizar(atual, 'a decorrer')
        setPagina(numeroPagina)
        const grupo = await fazerPedido(`/api/extrair-categorias?pagina=${numeroPagina}&tipo=${tipo}&ano_esperado=${ano}`)
        setCategorias((anteriores) => ({ ...anteriores, [tipo]: { ...grupo, verificacao: null } }))
        if (Number(grupo.ano) !== ano) throw new Error(`O ano das ${tipo} não coincide com ${ano}. Reveja o resultado.`)
        if (!Array.isArray(grupo.rubricas) || grupo.rubricas.length === 0) {
          throw new Error(`Não foram encontradas categorias de ${tipo}. Confirme a página e as observações da extração.`)
        }
        atualizar(atual, 'concluída')
        atual = indice + 1
        atualizar(atual, 'a decorrer')
        const verificacao = await pedirJSON('/api/validar-categorias', {
          ...prepararGrupo(grupo), ano_esperado: ano,
          total_esperado: dados[tipo === 'receitas' ? 'receita_total' : 'despesa_total'] ?? '',
        })
        setCategorias((anteriores) => ({ ...anteriores, [tipo]: { ...anteriores[tipo], verificacao } }))
        if (!verificacao.coincide) {
          throw new Error(`A soma das ${tipo} não coincide com o total. Diferença: ${verificacao.diferenca} €. Reveja as linhas extraídas. Os resultados obtidos foram mantidos.`)
        }
        atualizar(atual, 'concluída')
      }
      setPreparacao({ etapas: etapas.map((e) => ({ ...e })), concluida: true })
      setMensagemProjeto('Preparação concluída. Reveja os totais, categorias, anos e fontes antes de descarregar o PowerPoint. As somas corretas não certificam a extração.')
    } catch (e) {
      atualizar(atual, 'interrompida')
      setErro(`${etapas[atual].nome}: ${e.message} Os dados já extraídos continuam disponíveis para revisão.`)
    } finally { setOcupado('') }
  }

  const paginaAtual = documento?.paginas.find(
    (item) => item.pagina === pagina
  )
  const paginaLegivel = Boolean(paginaAtual?.texto.trim()) && paginaAtual?.metodo_leitura !== 'falha'
  const documentoInterface = documento ?? balancoExcel

  return (
    <PdfFonteContext.Provider value={{ abrir: setFonteVisualizacao, total: documento?.total_paginas ?? 0, ocupado: Boolean(ocupado) }}>
    <a className="saltar-conteudo" href="#carregar-documento">Saltar para carregar documento</a>
    <main>
      <CabecalhoProjeto documento={documentoInterface} ocupado={ocupado} modo={balancoExcel ? 'balanco' : modo} />

      <form id="carregar-documento" className={`carregamento-projeto ${aArrastar ? 'a-arrastar' : ''}`} onSubmit={lerPDF}
        onDragOver={(e) => { e.preventDefault(); if (!ocupado) setAArrastar(true) }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setAArrastar(false) }}
        onDrop={(e) => {
          e.preventDefault(); setAArrastar(false)
          if (ocupado) return
          const ficheiros = Array.from(e.dataTransfer.files)
          if (ficheiros.length !== 1) { setErro('Selecione um único documento PDF ou Excel .xlsx.'); return }
          try { formatoDocumento(ficheiros[0]) } catch (erro) { setErro(erro.message); return }
          if (inputPdf.current) inputPdf.current.files = e.dataTransfer.files
          lerPDF(null, ficheiros[0])
        }}>
        <div className="cabecalho-carregamento"><span className="icone-carregamento"><IconeProjeto nome="carregar" /></span><div><p className="sobretitulo">01 / DOCUMENTO DE ORIGEM</p><h2>{documentoInterface ? 'Continuar com outro documento' : 'O ponto de partida é o documento.'}</h2><p>Arraste um PDF ou Excel .xlsx para esta área ou selecione um ficheiro. {percursoAnterior ? 'A aplicação identifica o percurso de leitura.' : 'A IA local identifica o documento e extrai os valores para confirmar.'}</p></div></div>
        <label htmlFor="pdf">Selecione o documento (PDF ou Excel .xlsx)</label>

        <input
          id="pdf"
          ref={inputPdf}
          type="file"
          accept=".pdf,.xlsx"
          aria-describedby="nota-carregamento"
          disabled={Boolean(ocupado)}
          onChange={(evento) => { const pdf = evento.target.files?.[0]; if (pdf) lerPDF(null, pdf) }}
        />

        <div className="rodape-carregamento"><p id="nota-carregamento"><IconeProjeto nome="verificar" />PDF até 60 MB · Excel até 10 MB · {percursoAnterior ? 'Leitura local e automática.' : 'Lido pela IA local, neste computador.'}</p><button
          type="submit"
          disabled={!ficheiro || Boolean(ocupado)}
        >
          {ocupado === 'leitura' ? 'A preparar documento…' : documentoInterface ? 'Ler novamente' : 'Ler documento'}
        </button></div>
        <label className="percurso-anterior"><input type="checkbox" checked={percursoAnterior} disabled={Boolean(ocupado)}
          onChange={(e) => { setPercursoAnterior(e.target.checked); setDocumentoIA(null); setDocumento(null); setBalancoExcel(null) }} />Usar o percurso anterior (leitura por tipo de documento, sem IA na identificação)</label>
      </form>
      {documentoIA && !percursoAnterior && <DocumentoIA key={documentoIA.chave} ficheiro={documentoIA.ficheiro} estilo={estilo} setEstilo={setEstilo} setOcupadoApp={setOcupado} />}
      {ocupado && ocupado !== 'documento-ia' && <div className="atividade-projeto" role="status"><span aria-hidden="true" />{ocupado === 'leitura' ? 'A preparar o documento…' : ocupado.includes('powerpoint') ? 'A conferir os dados e a gerar a apresentação…' : 'Operação em curso. Aguarde a conclusão antes de continuar.'}</div>}
      {ocupado === 'leitura' && <section className="progresso-projeto" aria-label="Preparação do documento" aria-busy="true">
        <p role="status">{progressoLeitura
          ? progressoLeitura.fase === 'reconhecimento'
            ? `A reconhecer conteúdo visual — ${progressoLeitura.concluidas_ocr} de ${progressoLeitura.total_ocr} páginas necessárias concluídas. Página em processamento: ${progressoLeitura.pagina}.`
            : `A examinar o documento — página ${progressoLeitura.pagina} de ${progressoLeitura.total}.`
          : 'A abrir o documento e a identificar a forma de leitura…'}</p>
        {progressoLeitura && <progress aria-label="Progresso da leitura"
          max={progressoLeitura.fase === 'reconhecimento' ? progressoLeitura.total_ocr : progressoLeitura.total}
          value={progressoLeitura.fase === 'reconhecimento' ? progressoLeitura.concluidas_ocr : progressoLeitura.pagina - 1} />}
        <p>A preparação é automática e decorre neste computador. Documentos digitalizados podem demorar alguns minutos.</p>
        <button type="button" onClick={() => controloLeitura.current?.abort()}>Cancelar leitura</button>
      </section>}
      {documento && <div className="resumo-documento"><LeituraDocumento documento={documento} /><IdentificacaoDocumento identificacao={documento.identificacao} modo={modo} /></div>}
      {documento && <details className="ferramentas-pdf"><summary>Ferramentas avançadas do PDF</summary>
        <OcrDocumento key={hashPdf} documento={documento} ficheiro={ficheiro} ocupado={ocupado}
          setOcupado={setOcupado} carregarCopia={carregarCopia} />
      </details>}

      {documento && <section className="escolha-percurso">
        <div><p className="sobretitulo">02 / REVISÃO DOS DADOS</p><h2>O documento certo. A leitura certa.</h2><p>Confirme o tipo de análise no próprio PDF.</p></div>
        <label>Tipo de análise
          <select value={modo} disabled={Boolean(ocupado)} onChange={(e) => setModo(e.target.value)}>
            <option value="orcamento">Orçamento Inicial</option>
            <option value="execucao">Execução orçamental</option>
          </select>
        </label>
      </section>}

      {documento && modo === 'orcamento' && <OrcamentoAutomatico key={hashPdf} documento={documento} ficheiro={ficheiro}
        hashPdf={hashPdf} ocupado={ocupado} setOcupado={setOcupado} estilo={estilo} setEstilo={setEstilo} />}

      {documento && modo === 'orcamento' && <details className="percurso-manual"><summary>Preparação manual do orçamento e projetos anteriores</summary>
      {(
        <section>
          <h2>Preparar apresentação</h2>
          <SugestoesPaginas identificacao={documento.identificacao} modo="orcamento" ocupado={Boolean(ocupado)}
            aplicar={(secao, candidato) => {
              try {
                const config = configurarOrcamento(configPreparacao, secao, candidato, documento.total_paginas)
                setConfigPreparacao(config); setPreparacao(null); setErro('')
                setMensagemProjeto('Seleção sugerida aplicada. Confirme o ano e as páginas antes de iniciar a preparação.')
              } catch (e) { setErro(e.message) }
            }} />
          <p>As páginas e o ano são preenchidos quando existe uma sugestão única. Confirme as fontes antes de extrair; os campos sem identificação segura ficam em branco.</p>
          <div className="campos-totais">
            {[
              ['ano', 'Ano do orçamento a confirmar no PDF'],
              ['totais', 'Página dos totais'],
              ['receitas', 'Página das categorias de receitas'],
              ['despesas', 'Página das categorias de despesas'],
            ].map(([campo, titulo]) => (
              <label key={campo}>
                {titulo}
                <input type="number" step="1" min={campo === 'ano' ? 1900 : 1}
                  max={campo === 'ano' ? 2200 : documento.total_paginas}
                  value={configPreparacao[campo]} disabled={Boolean(ocupado)}
                  onChange={(e) => { setPreparacao(null); setConfigPreparacao((c) => ({ ...c, [campo]: e.target.value })) }} />
              </label>
            ))}
          </div>
          <p>As páginas 5, 8 e 15 são sugestões para o PDF da Quinta do Conde. Ajuste-as para outros documentos.</p>
          <p className="aviso">Iniciar uma nova preparação substitui os resultados atuais. Guarde primeiro o JSON se pretender conservar o trabalho.</p>
          <button type="button" onClick={prepararApresentacao} disabled={Boolean(ocupado)}>
            {ocupado === 'preparacao' ? 'A preparar...' : 'Preparar apresentação'}
          </button>
          {preparacao && (
            <div aria-live="polite">
              <ol>{preparacao.etapas.map((etapa) => <li key={etapa.nome}>{etapa.nome}: <strong>{etapa.estado}</strong></li>)}</ol>
              <p>{preparacao.concluida ? 'Pronto para revisão. O PowerPoint não foi descarregado automaticamente.'
                : ocupado === 'preparacao' ? 'Aguarde. A IA local pode demorar alguns minutos.'
                : 'Preparação interrompida. Reveja o erro e os dados que já foram extraídos.'}</p>
            </div>
          )}
          {erro && <p role="alert" className="erro">{erro}</p>}
        </section>
      )}

      {modo === 'orcamento' && <section>
        <h2>Reabrir trabalho guardado</h2>
        <p>Primeiro carregue o PDF associado ao projeto, incluindo a cópia com OCR se foi utilizada. Depois selecione o JSON descarregado anteriormente.</p>
        <label htmlFor="projeto-json">Projeto ContasClaras (.json)</label>
        <input id="projeto-json" type="file" accept=".json,application/json"
          disabled={!documento || Boolean(ocupado)} onChange={importarProjeto} />
        {ocupado === 'importacao' && <p role="status">A reabrir projeto...</p>}
        {mensagemProjeto && <p role="status" className="aviso">{mensagemProjeto}</p>}
      </section>}
      </details>}

      {erro && (
        <p role="alert" className="erro">
          {erro}
        </p>
      )}

      {balancoExcel && <BalancoExcel key={hashPdf} inicial={balancoExcel} ficheiro={ficheiro} hash={hashPdf} ocupado={ocupado} setOcupado={setOcupado} estilo={estilo} setEstilo={setEstilo} />}

      {documento && modo === 'execucao' && <ExecucaoAutomatica key={hashPdf} documento={documento} ficheiro={ficheiro} hashPdf={hashPdf} ocupado={ocupado} setOcupado={setOcupado} estilo={estilo} setEstilo={setEstilo} />}
      {documento && <div hidden={modo !== 'execucao'}><details className="percurso-manual"><summary>Extração e revisão manual da execução e projetos anteriores</summary>
        <Execucao key={hashPdf} documento={documento} ficheiro={ficheiro} hashPdf={hashPdf} ocupado={ocupado} setOcupado={setOcupado} estilo={estilo} setEstilo={setEstilo} />
      </details></div>}
      {documento && (
        <>
          <section className="consulta-fonte" id="consulta-fonte">
            <h2>{documento.ficheiro}</h2>
            <p>{documento.total_paginas} páginas</p>

            {documento.aviso && (
              <p role="status">{documento.aviso}</p>
            )}

            <label htmlFor="pagina">Página a analisar</label>

            <select
              id="pagina"
              value={pagina}
              disabled={Boolean(ocupado)}
              onChange={(evento) => {
                setPagina(Number(evento.target.value))
                setAnalise(null)
                setErro('')
              }}
            >
              {documento.paginas.map((item) => (
                <option key={item.pagina} value={item.pagina}>
                  Página {item.pagina}
                </option>
              ))}
            </select>

            <BotaoFonte fonte={{ pagina }} titulo="Página a analisar" />

            <button
              type="button"
              onClick={analisarPagina}
              disabled={
                Boolean(ocupado) || !paginaLegivel
              }
            >
              {ocupado === 'analise'
                ? 'A analisar...'
                : 'Analisar com IA'}
            </button>

            {modo === 'orcamento' && <button
              type="button"
              className="botao-totais"
              onClick={extrairTotais}
              disabled={
                Boolean(ocupado) || !paginaLegivel
              }
            >
              {ocupado === 'totais'
                ? 'A extrair totais...'
                : 'Extrair totais'}
            </button>}

            {modo === 'orcamento' && <div style={{ marginTop: 16 }}>
              <button type="button" disabled={Boolean(ocupado) || !paginaLegivel} onClick={() => extrairCategorias('receitas')}>Extrair categorias de receitas</button>{' '}
              <button type="button" disabled={Boolean(ocupado) || !paginaLegivel} onClick={() => extrairCategorias('despesas')}>Extrair categorias de despesas</button>
              {erro && <p role="alert" className="erro">{erro}</p>}
              <p>No PDF de exemplo: receitas na página 8 e despesas na página 15. Os totais mantêm-se ao mudar de página.</p>
              {(ocupado === 'receitas' || ocupado === 'despesas') && <p role="status">A extrair categorias de {ocupado}...</p>}
            </div>}

            {ocupado === 'analise' && (
              <p role="status">
                A IA local está a analisar a página. Aguarde.
              </p>
            )}

            {ocupado === 'totais' && (
              <p role="status">
                A IA local está a extrair os totais. Aguarde.
              </p>
            )}
          </section>

          <div className="comparacao">
            <section>
              <h2>Texto extraído — página {pagina}</h2>
              <p>Confirme as tabelas e os valores no PDF original.</p>
              {paginaAtual?.metodo_leitura === 'ocr' && <p>Texto reconhecido automaticamente a partir do conteúdo visual desta página. Confira algarismos, sinais e colunas na imagem.</p>}
              {paginaAtual?.metodo_leitura === 'falha' && <p className="aviso">Leitura incompleta: {paginaAtual.aviso_leitura} O texto parcial abaixo não pode ser usado para extração até repetir a leitura com sucesso.</p>}
              <pre>
                {paginaAtual?.texto || 'Página sem texto extraível.'}
              </pre>
            </section>

            <section aria-live="polite">
              <h2>Análise da IA</h2>

              {analise ? (
                <>
                  <p className="aviso">{analise.aviso}</p>
                  <p>
                    Fonte: página {analise.pagina_analisada}
                    {' '}de {analise.ficheiro}
                  </p>
                  <pre>{analise.analise}</pre>
                </>
              ) : (
                <p>
                  Selecione uma página e clique em “Analisar com IA”.
                </p>
              )}
            </section>
          </div>
        </>
      )}

      {modo === 'orcamento' && totais && (
        <section>
          <h2>Revisão dos totais</h2>
          <button type="button" onClick={descarregarDados} disabled={Boolean(ocupado) || !hashPdf}>
            Guardar projeto em JSON
          </button>
          <p>Pode guardar mesmo antes de verificar todos os valores. Não há gravação automática.</p>

          <p>
            Fonte: {totais.ficheiro} — página {totais.pagina_fonte}
          </p>
          <BotaoFonte fonte={{ pagina: totais.pagina_fonte }} titulo="Totais do Orçamento Inicial" />

          <p className="aviso">
            Confirme os valores no PDF original. Os campos podem ser
            corrigidos. Estas alterações ainda não são guardadas ao
            atualizar a página.
          </p>

          <div className="campos-totais">
            {[
              ['entidade', 'Autarquia'],
              ['ano', 'Ano'],
              ['tipo_documento', 'Tipo de documento'],
              ['receita_total', 'Receita total prevista (€)'],
              ['despesa_total', 'Despesa total prevista (€)'],
              ['ano_anterior', 'Ano anterior'],
              [
                'orcamento_inicial_anterior',
                'Orçamento inicial anterior (€)',
              ],
              [
                'variacao_percentual',
                'Variação indicada no documento (%)',
              ],
            ].map(([campo, titulo]) => (
              <div key={campo}>
                <label htmlFor={`total-${campo}`}>{titulo}</label>
                <input
                  id={`total-${campo}`}
                  type="text"
                  disabled={Boolean(ocupado)}
                  value={totais.dados[campo] ?? ''}
                  placeholder="Não identificado"
                  onChange={(evento) =>
                    alterarTotal(campo, evento.target.value)
                  }
                />
              </div>
            ))}
          </div>

          {totais.dados.observacoes?.length > 0 && (
            <>
              <h3>Observações da extração</h3>
              <ul>
                {totais.dados.observacoes.map((observacao, indice) => (
                  <li key={indice}>{observacao}</li>
                ))}
              </ul>
            </>
          )}

          <p>
            <strong>Estado:</strong> {totais.estado}
          </p>

          <button
            type="button"
            onClick={validarTotais}
            disabled={Boolean(ocupado)}
          >
            {ocupado === 'validacao'
              ? 'A verificar...'
              : 'Verificar cálculos'}
          </button>

          {validacao && (
            <div aria-live="polite">
              <GraficoOrcamento totais={totais} />
              <h3>Verificação aritmética</h3>

              <p>
                <strong>Diferença face ao ano anterior:</strong>{' '}
                {validacao.diferenca_entre_anos} €
              </p>

              <p>
                <strong>Variação calculada:</strong>{' '}
                {validacao.variacao_calculada === null
                  ? 'Não calculável'
                  : `${validacao.variacao_calculada}%`}
              </p>

              <p>
                <strong>Diferença entre receita e despesa:</strong>{' '}
                {validacao.diferenca_receita_despesa} €
              </p>

              {validacao.avisos.map((aviso, indice) => (
                <p key={indice} className="aviso">
                  {aviso}
                </p>
              ))}

              <p>{validacao.nota}</p>
              <button
                type="button"
                onClick={descarregarDados}
                disabled={Boolean(ocupado)}
              >
                Guardar projeto em JSON
              </button>
              <button
                type="button"
                style={{ margin: '12px 0 0 12px' }}
                onClick={descarregarPowerPoint}
                disabled={Boolean(ocupado)}
              >
                {ocupado === 'powerpoint' ? 'A gerar PowerPoint...' : 'Descarregar PowerPoint'}
              </button>
              <EstiloApresentacao estilo={estilo} setEstilo={setEstilo} ficheiro={ficheiro} hash={hashPdf} desativado={Boolean(ocupado)} />
              <label className="confirmacao-execucao"><input type="checkbox" disabled={Boolean(ocupado)} checked={animacoes} onChange={(e) => setAnimacoes(e.target.checked)} />Animações suaves no PowerPoint</label>
              <p>Gráficos e tabelas editáveis, no estilo escolhido.</p>
              <p>Exportação: quatro diapositivos sem categorias, ou seis com receitas e despesas cujas somas coincidam. Confirme os dados no PDF.</p>
            </div>
          )}
        </section>
      )}
      {modo === 'orcamento' && ['receitas', 'despesas'].map((tipo) => (
        <RevisaoCategorias key={tipo} tipo={tipo} grupo={categorias[tipo]} ocupado={ocupado} erro={erro}
          alterar={(campo, valor, i) => editarCategoria(tipo, campo, valor, i)}
          adicionar={() => mudarLinhas(tipo)} remover={(i) => mudarLinhas(tipo, i)}
          verificar={() => verificarCategorias(tipo)} />
      ))}
      <footer className="rodape-projeto"><span className="marca-rodape">ContasClaras</span><p>Dados com contexto. Fontes à vista. Revisão humana sempre necessária.</p><a href="#inicio">Voltar ao início ↑</a></footer>
    </main>
    {documento && fonteVisualizacao && <VisualizadorPdf key={hashPdf} ficheiro={ficheiro} total={documento.total_paginas}
      selecao={fonteVisualizacao} fechar={() => setFonteVisualizacao(null)} />}
    </PdfFonteContext.Provider>
  )
}

export default App
