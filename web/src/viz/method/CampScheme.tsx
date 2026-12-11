import type { Group, SessionReport } from '../../data/types'
import { pick, useI18n } from '../../i18n'
import { usePages } from '../../i18n/pages'
import { groupColor } from '../../lib/groups'

// Lager links und rechts des Zentrums, nach der gerechneten Achse. Nur auf der Methodenseite:
// Die übrigen Grafiken zeigen die Fraktionen in fester Folge und ohne Lager.
export function CampScheme({ report, council }: { report: SessionReport; council: string }) {
  const { lang } = useI18n()
  const t = usePages().method.crossCamp
  const byAxis = [...report.groups].sort((a, b) => a.axisOrder - b.axisOrder)
  const cols: { key: Group['side']; label: string }[] = [
    { key: 'left', label: t.scheme.left },
    { key: 'center', label: t.scheme.center },
    { key: 'right', label: t.scheme.right },
  ]
  return (
    <figure className="camps" aria-label={t.schemeLabel(council)}>
      {cols.map((c) => (
        <div key={c.key} className={`camp ${c.key}`}>
          <p className="camp-label">{c.label}</p>
          <ul>
            {byAxis
              .filter((g) => g.side === c.key)
              .map((g) => (
                <li key={g.code} className="chip">
                  <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                  {pick(g.abbr, lang)}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </figure>
  )
}
