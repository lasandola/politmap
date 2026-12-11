import { usePages } from '../../i18n/pages'

// Ablauf von der Schnittstelle bis zur Website als Folge von Stationen; die Nachrechnung (id «check») hervorgehoben
export function PipelineScheme() {
  const d = usePages().data.pipeline
  return (
    <ol className="pipeline" aria-label={d.schemeLabel}>
      {d.steps.map(({ id, title, sub }) => (
        <li key={id} className={id === 'check' ? 'check' : undefined}>
          <strong>{title}</strong>
          <span>{sub}</span>
        </li>
      ))}
    </ol>
  )
}
