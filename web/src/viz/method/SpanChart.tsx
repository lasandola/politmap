import { pct } from '../../i18n'
import { usePages } from '../../i18n/pages'

export interface SpanRow {
  key: string
  label: string
  share: number | null // null: unter der Mindestzahl, nur Anzahl
  count: number
  votes: number
  current: boolean // geltende Regel
}

export interface SpanGroup {
  key: string
  label: string
  rows: SpanRow[]
}

// Spannweite der Kernzahl: pro Variante ein Punkt auf einer Prozentskala, die geltende Regel
// gefüllt, dazu eine Linie beim geltenden Wert. Varianten unter der Mindestzahl nur als Anzahl.
export function SpanChart({ groups, main }: { groups: SpanGroup[]; main: number | null }) {
  const t = usePages()
  const s = t.method.sensitivity
  return (
    <figure className="span" aria-label={s.vizLabel}>
      <div className="span-scale" aria-hidden="true">
        <span />
        <span className="span-ticks">
          {[0, 0.25, 0.5, 0.75, 1].map((x) => (
            <span key={x} style={{ left: `${x * 100}%` }}>
              {pct(x)}
            </span>
          ))}
        </span>
        <span />
      </div>
      {groups.map((g) => (
        <div key={g.key} className="span-group" role="group" aria-label={g.label}>
          <p className="span-group-label">{g.label}</p>
          {g.rows.map((r) => (
            <div key={r.key} className={`span-row${r.current ? ' current' : ''}`}>
              <span className="span-label">
                {r.label}
                {r.current && <span className="span-current"> ({s.current})</span>}
              </span>
              <span className="span-track" aria-hidden="true">
                {main != null && <span className="span-main" style={{ left: `${main * 100}%` }} />}
                {r.share != null && <span className="span-dot" style={{ left: `${r.share * 100}%` }} />}
              </span>
              <span className="span-value num">
                {r.share != null ? pct(r.share) : t.common.of(r.count, r.votes)}
                <span className="span-n"> · {s.votes(r.votes)}</span>
              </span>
            </div>
          ))}
        </div>
      ))}
    </figure>
  )
}
