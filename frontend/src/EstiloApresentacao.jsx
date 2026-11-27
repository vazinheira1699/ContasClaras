import { useEffect, useState } from 'react'
import { aplicarIdentidade, alterarCor, COR_SEM_ESCOLHA, conferirIdentidade, retirarCor, TEMAS } from './estiloApresentacaoProjeto'

// Leitura das cores por documento (SHA-256), partilhada pelos painéis.
const identidades = new Map()
const NOMES_CORES = ['Cor principal', 'Cor secundária', 'Terceira cor']

export default function EstiloApresentacao({ estilo, setEstilo, ficheiro, hash, desativado }) {
  const pdf = Boolean(ficheiro?.name?.toLowerCase().endsWith('.pdf'))
  const [estado, setEstado] = useState({ hash: null, aLer: false, erro: '' })
  const identidade = pdf ? identidades.get(hash) : null
  const autarquia = estilo.tema === 'autarquia'

  useEffect(() => {
    if (!autarquia || !pdf || !hash) return
    let ativo = true
    const controlo = new AbortController()
    async function ler() {
      await Promise.resolve()
      if (!ativo) return
      if (identidades.has(hash)) { setEstilo((e) => aplicarIdentidade(e, identidades.get(hash), hash)); return }
      setEstado({ hash, aLer: true, erro: '' })
      try {
        const form = new FormData(); form.append('ficheiro', ficheiro)
        const r = await fetch('/api/identidade-visual', { method: 'POST', body: form, signal: controlo.signal })
        const d = await r.json().catch(() => null)
        if (!r.ok) throw new Error(typeof d?.detail === 'string' ? d.detail : 'Não foi possível ler as cores do documento.')
        identidades.set(hash, conferirIdentidade(d, hash))
        if (ativo) { setEstilo((e) => aplicarIdentidade(e, d, hash)); setEstado({ hash, aLer: false, erro: '' }) }
      } catch (e) {
        if (ativo && e.name !== 'AbortError') setEstado({ hash, aLer: false, erro: e.message })
      }
    }
    ler()
    return () => { ativo = false; controlo.abort() }
  }, [autarquia, pdf, hash, ficheiro, setEstilo])

  const tema = TEMAS.find((t) => t.id === estilo.tema) ?? TEMAS[0]
  const aLer = estado.aLer && estado.hash === hash
  const erro = estado.hash === hash ? estado.erro : ''
  const visiveis = estilo.cores.length ? estilo.cores : [null]
  return <fieldset className="estilo-apresentacao" disabled={desativado}>
    <legend>Estilo da apresentação</legend>
    <label>Estilo
      <select value={estilo.tema} onChange={(e) => setEstilo((s) => ({ ...s, tema: e.target.value }))}>
        {TEMAS.map((t) => <option key={t.id} value={t.id}>{t.nome}</option>)}
      </select>
    </label>
    <p className="nota-estilo">{tema.descricao}</p>
    {autarquia && <div className="identidade-autarquia">
      {aLer && <p role="status">A procurar o brasão ou logótipo no documento…</p>}
      {erro && <p className="erro" role="alert">{erro}</p>}
      <div className="identidade-conteudo">
        {identidade?.logotipo && <img src={identidade.logotipo} alt="Brasão ou logótipo encontrado no documento" />}
        <div>
          <p>{identidade ? identidade.nota : pdf ? '' : 'Este ficheiro não inclui um logótipo. Escolha a cor principal da autarquia; sem cor escolhida usa-se a paleta neutra.'}</p>
          <div className="cores-autarquia">
            {visiveis.map((cor, i) => <span key={i} className="cor-autarquia">
              <label>{NOMES_CORES[i]}{!cor && ' (por escolher)'}
                <input type="color" value={cor ?? COR_SEM_ESCOLHA} onChange={(e) => setEstilo((s) => alterarCor(s, i, e.target.value, hash))} />
              </label>
              {i > 0 && <button type="button" className="botao-discreto" aria-label={`Retirar ${NOMES_CORES[i].toLowerCase()}`} onClick={() => setEstilo((s) => retirarCor(s, i, hash))}>Retirar</button>}
            </span>)}
            {estilo.cores.length > 0 && estilo.cores.length < 3 && <button type="button" className="botao-discreto"
              onClick={() => setEstilo((s) => alterarCor(s, s.cores.length, s.cores.at(-1) ?? COR_SEM_ESCOLHA, hash))}>Acrescentar cor</button>}
          </div>
          {identidade && identidade.cores.length > 0 && <button type="button" className="botao-discreto"
            onClick={() => setEstilo((s) => aplicarIdentidade({ ...s, origem: null }, identidade, hash))}>Repor as cores do documento</button>}
        </div>
      </div>
      {identidade?.logotipo && <label className="confirmacao-execucao"><input type="checkbox" checked={estilo.logotipo}
        onChange={(e) => setEstilo((s) => ({ ...s, logotipo: e.target.checked }))} />Incluir o brasão ou logótipo na capa</label>}
      <p className="nota-estilo">As cores são suavizadas e ajustadas para garantir contraste legível. A imagem e as cores são lidas localmente, a partir do próprio PDF.</p>
    </div>}
  </fieldset>
}
