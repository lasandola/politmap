import { pct } from '../../i18n'
import { usePages } from '../../i18n/pages'
import { examplePosition } from '../../lib/rulesView'

// Rechenbeispiele für die Position einer Fraktion (Ja, Nein, Enthaltung). Das Ergebnis folgt
// aus den geltenden Schwellen (source.rules), damit Text und Beispiel nie auseinanderlaufen.
const EXAMPLES: [number, number, number][] = [
  [25, 2, 0],
  [7, 5, 0],
  [6, 6, 0],
]

export function PositionBars({ sideShare, narrowBelow }: { sideShare: number; narrowBelow: number | null }) {
  const p = usePages().method.position
  const options = [p.options.yes, p.options.no, p.options.abstain]
  return (
    <figure className="pos-examples" aria-label={p.vizLabel}>
      {EXAMPLES.map((c, i) => {
        const n = c[0] + c[1] + c[2]
        const top = Math.max(...c)
        const option = options[c.indexOf(top)]
        const res = examplePosition(c, sideShare, narrowBelow)
        const text = res === 'split' ? p.result.split : res === 'narrow' ? p.result.narrow(option, pct(top / n)) : p.result.clear(option)
        return (
          <div className="pos-row" key={i}>
            <span className="pos-counts num">{p.counts(c[0], c[1])}</span>
            <span className="pos-bar" aria-hidden="true">
              {c[0] > 0 && <span className="pos-seg yes" style={{ flexGrow: c[0] }} />}
              {c[1] > 0 && <span className="pos-seg no" style={{ flexGrow: c[1] }} />}
              {c[2] > 0 && <span className="pos-seg abstain hatched" style={{ flexGrow: c[2] }} />}
              <span className="pos-mark" style={{ left: `${sideShare * 100}%` }}>
                {i === 0 && <span className="pos-mark-label">{pct(sideShare)}</span>}
              </span>
              {narrowBelow != null && narrowBelow > sideShare && (
                <span className="pos-mark dashed" style={{ left: `${narrowBelow * 100}%` }}>
                  {i === 0 && <span className="pos-mark-label">{pct(narrowBelow)}</span>}
                </span>
              )}
            </span>
            <span className={`pos-result ${res}`}>{text}</span>
          </div>
        )
      })}
    </figure>
  )
}
