import { useRef, useState } from 'react'
import type { ReportHead } from '../data/types'
import { pick, useI18n } from '../i18n'
import { useGlide } from '../lib/glide'
import { groupColor, orderedGroups } from '../lib/groups'

type UnityClass = 'unanimous' | 'deviations' | 'split' | 'notPresent'
const CLASSES: UnityClass[] = ['unanimous', 'deviations', 'split', 'notPresent']

// Geschlossenheit als Anzahl (V4): pro Fraktion, wie viele gezählte Abstimmungen ohne
// abweichende Stimme, mit Abweichungen oder gespalten waren. Fraktionen in der festen Folge,
// keine Rangfolge nach Geschlossenheit. Die Klassen tragen Helligkeit, nicht Farbe; die
// Farbe steht nur beim Kürzel. Unter der Mindestzahl nur Anzahlen, keine Balken.
export function UnityBars({ report }: { report: ReportHead }) {
  const { lang, m } = useI18n()
  const [hover, setHover] = useState<string | null>(null)
  const byGroup = new Map(report.unity.map((u) => [u.group, u]))
  const rows = orderedGroups(report).flatMap((g) => {
    const u = byGroup.get(g.code)
    return u ? [{ g, u }] : []
  })
  const showNotPresent = rows.some((r) => r.u.notPresent > 0)
  const classes = CLASSES.filter((c) => c !== 'notPresent' || showNotPresent)
  const below = report.belowMinimum
  const label = (c: UnityClass) => m.cohesion[c]
  // Bewegung beim Ratswechsel (B1): dasselbe Segment (Fraktion, Klasse) gleitet und dehnt sich von
  // seiner alten Lage im Balken zur neuen (gemessen, FLIP); neue Segmente und Fraktionen blenden ein
  const ref = useRef<HTMLDivElement>(null)
  useGlide(ref, {
    slot: 'unity',
    measure: (el) => {
      const bar = el.parentElement
      if (!bar || !el.classList.contains('unity-seg')) return []
      const h = el as HTMLElement
      const w = bar.offsetWidth || 1
      const left = h.offsetParent === bar ? h.offsetLeft : h.offsetLeft - bar.offsetLeft
      return [left / w, h.offsetWidth / w]
    },
    offset: (el, from, to) => {
      const w = el.parentElement?.offsetWidth ?? 0
      if (!el.classList.contains('unity-seg') || !to[1] || from.length < 2) return null
      return `translateX(${((from[0] - to[0]) * w).toFixed(2)}px) scaleX(${(from[1] / to[1]).toFixed(4)})`
    },
    enter: true,
  })

  return (
    <div className="unity" ref={ref}>
      {!below && (
        <ul className="legend unity-legend" aria-hidden="true">
          {classes.map((c) => (
            <li key={c} className="legend-item">
              <span className={`swatch unity-${c}`} />
              {label(c)}
            </li>
          ))}
        </ul>
      )}
      <ul className="unity-rows" aria-label={m.cohesion.aria}>
        {rows.map(({ g, u }) => {
          const abbr = pick(g.abbr, lang)
          return (
            <li key={g.code} className="unity-row" data-glide={`row:${g.code}`}>
              <span className="unity-group">
                <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                {abbr}
              </span>
              <span className="unity-text">
                <span className="unity-main">{m.cohesion.row(u.unanimous, u.of)}</span>
                <span className="unity-rest">
                  {m.cohesion.rest(u.deviations, u.split)}
                  {u.notPresent > 0 ? m.cohesion.restNotPresent(u.notPresent) : ''}
                </span>
              </span>
              {!below && u.of > 0 && (
                <span className="unity-bar" aria-hidden="true">
                  {classes.map((c) =>
                    u[c] > 0 ? (
                      <span
                        key={c}
                        data-glide={`${g.code}:${c}`}
                        className={`unity-seg unity-${c}${hover?.startsWith(`${g.code}:`) && hover !== `${g.code}:${c}` ? ' dim' : ''}`}
                        style={{ flexGrow: u[c] }}
                        title={m.cohesion.segment(abbr, u[c], u.of, label(c))}
                        onMouseEnter={() => setHover(`${g.code}:${c}`)}
                        onMouseLeave={() => setHover(null)}
                      />
                    ) : null,
                  )}
                </span>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
