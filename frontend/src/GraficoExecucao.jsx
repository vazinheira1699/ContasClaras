import { numeroExecucao } from './execucaoProjeto'

export default function GraficoExecucao({ titulo, linhas, etiquetas, fonte }) {
  const valores = linhas.map((r) => ({ ...r, numeros: r.valores.map(numeroExecucao) }))
  if (!valores.length || valores.some((r) => r.numeros.some((n) => !Number.isFinite(n) || n < 0))) return null
  const maximo = Math.max(...valores.flatMap((r) => r.numeros), 1)
  const euros = (v) => new Intl.NumberFormat('pt-PT', { style: 'currency', currency: 'EUR' }).format(v)
  return <figure className="grafico-execucao">
    <figcaption><h3>{titulo}</h3></figcaption>
    {valores.map((r, i) => <div key={i} className="linha-grafico-execucao">
      <strong>{r.nome}</strong>
      {r.numeros.map((n, j) => <div key={j}>
        <p>{etiquetas[j]}: {euros(n)}</p>
        <div className="escala-execucao" aria-hidden="true"><div style={{ width: `${n/maximo*100}%`, background: j === 0 ? '#607d9b' : '#12695c' }} /></div>
      </div>)}
    </div>)}
    <p>Escala comum iniciada em zero. Fonte: {fonte}.</p>
  </figure>
}
