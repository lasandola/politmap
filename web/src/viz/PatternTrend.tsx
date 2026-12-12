import type { Group, GroupCode, PatternItem, PatternSessionPoint, SessionRef } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { abbrs } from '../lib/groups'
import { seasonOf } from '../lib/sessions'
import { PatternGlyph } from './PatternGlyph'

// Die Muster der Legislatur auf der Startseite (Vision PR 3): eine Karte pro Muster mit Zeichen,
// Fraktionen, Anteil über die Legislatur und Minibalken pro Session. Alle Karten teilen dieselbe
// Skala. Sessionen unter minVotes bekommen keinen Balken, nur ein gestricheltes Feld (Hinweis
// Visualisierung 4). Die jüngste Session ist dunkel. Werte aus dem Index der Legislatur.

type Item = Omit<PatternItem, 'scale'>

interface Props {
  groups: Group[] // in Darstellungsfolge
  items: Item[]
  perSession: PatternSessionPoint[]
  sessions: (SessionRef & { sessionType?: string | null })[] // Titel und Art der Sessionen
  counted: number
}

const BAR_H = 64

export function PatternTrend({ groups, items, perSession, sessions, counted }: Props) {
  const { lang, m } = useI18n()
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const titleOf = (id: string) => {
    const s = sessions.find((x) => x.id === id)
    return s ? pick(s.title, lang) : id
  }
  // Gemeinsame Skala für alle Karten, auf 10 % aufgerundet
  const top = Math.max(0.1, ...perSession.flatMap((p) => (p.belowMinimum ? [] : p.patterns.map((x) => x.share ?? 0))))
  const max = Math.min(1, Math.ceil(top * 10) / 10)
  const axisOf = (id: string) => {
    const s = sessions.find((x) => x.id === id)
    if (!s) return id
    const season = seasonOf(s)
    const year = Number(s.start.slice(0, 4))
    return season ? m.home.axis[season](year) : String(year)
  }
  const n = perSession.length
  const first = perSession[0]
  const last = perSession.at(-1)

  return (
    <div className="ptrend">
      {items.map((it, i) => (
        <article key={it.index} className="ptrend-card">
          <PatternGlyph groups={groups} majority={it.majority} size="row" labels />
          <div className="ptrend-head">
            <h3>{names(it.majority)}</h3>
            <p className="ptrend-sub">{it.others.length ? m.patterns.others(names(it.others)) : m.patterns.othersNone}</p>
          </div>
          <p className="ptrend-value">
            <span className="num">{it.share != null ? pct(it.share) : it.count}</span>
            <span>{m.bilanz.of(it.count, counted)}</span>
          </p>
          <svg className="ptrend-bars" viewBox={`0 0 ${n * 10} ${BAR_H}`} preserveAspectRatio="none" role="img" aria-label={m.home.barsAria(n)}>
            {perSession.map((p, j) => {
              const v = p.patterns[i]
              const share = v?.share ?? null
              const title = m.home.barTitle(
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
          {first && last && (
            <p className="ptrend-axis" aria-hidden="true">
              <span>{axisOf(first.sessionId)}</span>
              <span>{axisOf(last.sessionId)}</span>
            </p>
          )}
        </article>
      ))}
    </div>
  )
}
