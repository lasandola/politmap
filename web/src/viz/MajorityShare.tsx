import { type CSSProperties, useId } from 'react'
import type { Group, SessionReport } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { groupColor } from '../lib/groups'

interface Props {
  groups: Group[] // in Darstellungsfolge (beim Laden sortiert)
  shares: SessionReport['majorityShare'] | undefined // majorityShare des Berichts; fehlt bei älteren Exporten
  below: boolean // unter der Mindestzahl: nur Anzahlen (M5)
  council?: string // Rat, nur für Leseprogramme im Titel (Seiten mit beiden Räten: eindeutige Überschrift und Gruppe)
}

// Wer war wie oft in der Mehrheit? (Tafel MehrheitLesen, 20.12.2026): je Fraktion eine Säule in der
// festen Folge, Prozent gross darüber, Kürzel und «n von N» klein darunter; darüber ein Satz mit der
// Fraktion, die am häufigsten in der Mehrheit war (bei Gleichstand alle gleichauf). Alle Zahlen aus
// majorityShare des Exports (von checks nachgerechnet), die Seite rechnet nichts. Höhe der Säule nur
// Darstellung (count / of). Unter der Mindestzahl (share null) keine Prozente und keine Säulen, nur
// die Anzahlen. In schmalen Behältern (Container Query, styles.css) waagrechte Balken, eine Zeile
// je Fraktion. Vorgelesen ein Satz je Fraktion; Säulen und Ziffern sind Schmuck.
export function MajorityShare({ groups, shares, below, council }: Props) {
  const { lang, m } = useI18n()
  const id = useId()
  if (!shares?.length) return null
  const rows = groups.flatMap((g) => {
    const s = shares.find((x) => x.group === g.code)
    return s && s.of > 0 ? [{ code: g.code, abbr: pick(g.abbr, lang), count: s.count, of: s.of, share: below ? null : s.share }] : []
  })
  if (!rows.length) return null
  const t = m.majorityShare
  const top = Math.max(...rows.map((r) => r.count))
  const leaders = rows.filter((r) => r.count === top)
  const lead = leaders[0]
  const withPct = rows.every((r) => r.share != null)
  return (
    <div className="ms" role="group" aria-labelledby={`${id}-h`}>
      <h3 className="rd-h3" id={`${id}-h`}>
        {t.title}
        {council && <span className="visually-hidden">{` (${council})`}</span>}
      </h3>
      <p className="rd-small ms-lead">
        {t.lead(
          listJoin(
            leaders.map((r) => r.abbr),
            m,
          ),
          lead.count,
          lead.of,
          withPct && lead.share != null ? pct(lead.share, m) : null,
        )}
      </p>
      <ul className={`ms-list${withPct ? '' : ' is-below'}`} style={{ '--n': rows.length } as CSSProperties}>
        {rows.map((r) => (
          <li key={r.code} className="ms-item" style={{ '--v': r.count / r.of, '--c': groupColor(r.code) } as CSSProperties}>
            <span className="visually-hidden">{t.item(r.abbr, r.count, r.of, withPct && r.share != null ? Math.round(r.share * 100) : null)}</span>
            <span className="ms-val num" aria-hidden="true">
              {withPct && r.share != null ? pct(r.share, m) : r.count}
            </span>
            {withPct && (
              <span className="ms-track" aria-hidden="true">
                <i />
              </span>
            )}
            <span className="ms-name" aria-hidden="true">
              {r.abbr}
            </span>
            <span className="ms-count num" aria-hidden="true">
              {withPct ? t.of(r.count, r.of) : m.patterns.of(r.of)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
