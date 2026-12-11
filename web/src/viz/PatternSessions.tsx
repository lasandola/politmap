import type { Group, GroupCode, PatternItem, PatternSessionPoint } from '../data/types'
import { listJoin, pct, useI18n } from '../i18n'
import { abbrs } from '../lib/groups'
import { PatternGlyph } from './PatternGlyph'

const BAR_H = 56

interface Props {
  groups: Group[] // Darstellungsfolge
  items: PatternItem[]
  perSession: PatternSessionPoint[]
  titleOf: (sessionId: string) => string
  axisOf: (sessionId: string) => string
}

// Die Muster der Legislatur Session für Session (V9, kleine Vielfache): eine Zeile pro Muster mit
// Zeichen, Balken pro Session (gleiche Skala in allen Zeilen) und dem Anteil über die Legislatur
// mit dem Band der abgeschlossenen Sessionen aus dem Export. Unter der Mindestzahl kein Balken,
// nur ein gestricheltes Feld. Die jüngste Session dunkel (die Notiz darunter nennt sie). Alle Werte aus dem Legislaturexport.
export function PatternSessions({ groups, items, perSession, titleOf, axisOf }: Props) {
  const { lang, m } = useI18n()
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const top = Math.max(0.1, ...perSession.flatMap((p) => (p.belowMinimum ? [] : p.patterns.map((x) => x.share ?? 0))))
  const max = Math.min(1, Math.ceil(top * 10) / 10)
  const n = perSession.length
  const first = perSession[0]
  const last = perSession.at(-1)
  return (
    <div className="psess">
      {items.map((it, i) => (
        <div key={it.index} className="psess-row">
          <PatternGlyph groups={groups} majority={it.majority} />
          <div className="psess-label">
            <span className="psess-groups">{names(it.majority)}</span>
            <span className="psess-sub">{it.others.length ? m.patterns.others(names(it.others)) : m.patterns.othersNone}</span>
          </div>
          <div className="psess-plot">
            <svg className="psess-bars" viewBox={`0 0 ${n * 10} ${BAR_H}`} preserveAspectRatio="none" role="img" aria-label={m.home.barsAria(n)}>
              {perSession.map((p, j) => {
                const v = p.patterns[i]
                const share = v?.share ?? null
                const title = m.legislature.barTitle(
                  titleOf(p.sessionId),
                  share != null && !p.belowMinimum ? pct(share) : null,
                  v?.count ?? 0,
                  p.counted,
                  p.status === 'provisional',
                )
                if (p.belowMinimum || share == null)
                  return (
                    <rect key={p.sessionId} className="ptrend-empty" x={j * 10 + 1.5} y={BAR_H - 12} width={7} height={11} vectorEffect="non-scaling-stroke">
                      <title>{title}</title>
                    </rect>
                  )
                const h = Math.max(1, (share / max) * BAR_H)
                return (
                  <rect key={p.sessionId} className={j === n - 1 ? 'ptrend-bar last' : 'ptrend-bar'} x={j * 10 + 1.5} y={BAR_H - h} width={7} height={h}>
                    <title>{title}</title>
                  </rect>
                )
              })}
            </svg>
            {i === items.length - 1 && first && last && (
              <p className="ptrend-axis" aria-hidden="true">
                <span>{axisOf(first.sessionId)}</span>
                <span>{axisOf(last.sessionId)}</span>
              </p>
            )}
          </div>
          <p className="psess-value">
            <span className="num">{it.share != null ? pct(it.share) : it.count}</span>
            <span>{m.legislature.legShare}</span>
            {it.scale && (
              // Die Vorlage hängt die Spanne immer ans Ende: Vorsatz und Spanne getrennt umbrechen
              <span>
                {m.scale.rangeNote('', it.scale.basis === 'previous_legislature', true).trim()}{' '}
                <span className="psess-range">{m.scale.range(pct(it.scale.min), pct(it.scale.max))}</span>
              </span>
            )}
          </p>
        </div>
      ))}
    </div>
  )
}
