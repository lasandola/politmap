import { type CSSProperties, type KeyboardEvent, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { scaleLinear } from 'd3'
import type { PatternSessionPoint } from '../data/types'
import { pct, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { baselineShift } from '../lib/highlight'

export interface ColumnSession {
  title: string
  year: string // Jahr des Beginns, für die Jahresachse
  href: string | null
}

interface Props {
  names: string[] // Namen der Muster (lib/majorityName.ts), in der Folge der Muster (Stufe 1 bis 4)
  spoken?: string[] // ganze Zusammensetzung für Leseprogramme; ohne Angabe names
  points: PatternSessionPoint[] // perSession des Exports, älteste zuerst
  sessionOf: (id: string) => ColumnSession
  label: string // Name der Grafik
  // Liste der Abstimmungen eines Musters (Stelle j) in einer Session, Ziel der Anzahl in der Karte
  countHref?: (sessionId: string, j: number) => string | null
  // Gewähltes Muster (Stelle j): sein Anteil rutscht in jeder Säule an die Grundlinie, der Rest verblasst
  pick?: number | null
}

const H = 120 // Höhe einer Säule bei 100 %
const STACK_GAP = 1 // Lücke zwischen den Teilen einer Säule (styles.css, .pcol-stack)

// Muster Session für Session: eine Säule pro Session, gestapelt die Anteile der
// Muster (vier Stufen Cornflower), schraffiert vorläufig, gestrichelt unter der Mindestzahl (kein
// Anteil). Darunter eine waagrechte Jahresachse mit einer Klammer pro Jahr, keine gedrehten Texte.
// Zeigen, Fokus oder Antippen einer Säule blendet eine Karte mit Session, Anzahl und Anteil je Muster
// ein; die Karte bleibt beim Zeigen darauf stehen, Escape schliesst sie, Zurück und Weiter darin
// blättern (auch am Handy, wo die Säulen schmal sind). Tastatur: eine Tabulatorstelle, Pfeile wechseln.
// Jede Säule ist mindestens 20 px breit, ihre Trefferfläche reicht über die halbe Lücke (24 px, WCAG
// 2.5.8); passen nicht alle, rollt die Grafik waagrecht, zu Beginn bei der neusten Session.
// D3 nur für die Skala; alle Werte aus dem Export, die Seite rechnet keine Anteile nach.
export function PatternColumns({ names, spoken = names, points, sessionOf, label, countHref, pick = null }: Props) {
  const { m } = useI18n()
  const [active, setActive] = useState<number | null>(null)
  const [pinned, setPinned] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const [tipX, setTipX] = useState(0)
  const cols = useRef<(HTMLButtonElement | null)[]>([])
  const tipId = useId()
  const n = points.length
  const y = scaleLinear().domain([0, 1]).range([0, H]).clamp(true)

  // Angeheftete Karte (Antippen): Tippen ausserhalb schliesst sie, auch wo Knöpfe keinen Fokus bekommen
  useEffect(() => {
    if (!pinned) return
    const off = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) {
        setPinned(false)
        setActive(null)
      }
    }
    document.addEventListener('pointerdown', off)
    return () => document.removeEventListener('pointerdown', off)
  }, [pinned])

  // Neuste Session sichtbar, wenn die Grafik rollt
  useLayoutEffect(() => {
    const el = scroller.current
    if (el) el.scrollLeft = el.scrollWidth
  }, [n])

  // Lage der Karte: Mitte der gewählten Säule im Rahmen, auch nach dem Rollen
  useLayoutEffect(() => {
    const el = scroller.current
    const place = () => {
      const col = active != null ? cols.current[active] : null
      const box = wrap.current?.getBoundingClientRect()
      if (!col || !box) return
      const r = col.getBoundingClientRect()
      setTipX(r.left + r.width / 2 - box.left)
    }
    place()
    el?.addEventListener('scroll', place, { passive: true })
    return () => el?.removeEventListener('scroll', place)
  }, [active])

  if (!n) return null

  const close = () => {
    setPinned(false)
    setActive(null)
  }
  const focusCol = (i: number) => {
    const to = Math.max(0, Math.min(n - 1, i))
    setActive(to)
    cols.current[to]?.focus()
  }
  const onColKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const map: Record<string, number> = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: n - 1 }
    if (!(e.key in map)) return
    e.preventDefault()
    focusCol(map[e.key])
  }
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'Escape' || active == null) return
    e.preventDefault()
    e.stopPropagation()
    const at = active
    close()
    cols.current[at]?.focus()
  }

  // Jahresachse: aufeinanderfolgende Sessionen desselben Jahres unter einer Klammer
  const years: { year: string; span: number }[] = []
  for (const p of points) {
    const yr = sessionOf(p.sessionId).year
    const last = years.at(-1)
    if (last && last.year === yr) last.span++
    else years.push({ year: yr, span: 1 })
  }

  const rest = (p: PatternSessionPoint) => Math.max(0, p.counted - p.patterns.reduce((a, x) => a + x.count, 0))
  const rowsOf = (p: PatternSessionPoint) => p.patterns.slice(0, names.length).map((x, j) => ({ j, count: x.count, share: p.belowMinimum ? null : x.share }))
  const aria = (p: PatternSessionPoint) => {
    const s = sessionOf(p.sessionId)
    const parts = rowsOf(p).map((r) => `${spoken[r.j]}${m.punct.colon}${r.count}${r.share != null ? ` (${pct(r.share, m)})` : ''}`)
    return `${s.title}${m.punct.colon}${m.legBoth.tipCounted(p.counted, p.status === 'provisional')}. ${parts.join('; ')}`
  }

  const tabStop = active ?? n - 1
  const p = active != null ? points[active] : null
  const ps = p ? sessionOf(p.sessionId) : null

  return (
    <div
      className="pcols"
      ref={wrap}
      style={{ '--n': n } as CSSProperties}
      onMouseLeave={() => !pinned && setActive(null)}
      onKeyDown={onKey}
      onBlur={(e) => {
        if (!wrap.current?.contains(e.relatedTarget as Node | null)) close()
      }}
    >
      <div className="pcols-scroll" ref={scroller}>
      <div className="pcols-plot" role="group" aria-label={label}>
        {points.map((pt, i) => (
          <button
            key={pt.sessionId}
            ref={(el) => void (cols.current[i] = el)}
            type="button"
            tabIndex={i === tabStop ? 0 : -1}
            className={`pcol${pt.status === 'provisional' ? ' prov' : ''}${pt.belowMinimum ? ' below' : ''}${i === active ? ' on' : ''}`}
            aria-label={aria(pt)}
            aria-expanded={i === active}
            aria-controls={tipId}
            onMouseEnter={() => !pinned && setActive(i)}
            onFocus={() => setActive(i)}
            onKeyDown={(e) => onColKey(e, i)}
            onClick={() => {
              if (pinned && active === i) close()
              else {
                setActive(i)
                setPinned(true)
              }
            }}
          >
            <span className="pcol-stack" aria-hidden="true">
              {!pt.belowMinimum &&
                (() => {
                  const rows = rowsOf(pt)
                  const hs = rows.map((r) => Number(y(r.share ?? 0).toFixed(1)))
                  const shift = baselineShift(hs, pick != null && pick < rows.length ? pick : null, STACK_GAP)
                  return rows.map((r, j) => (
                    <i
                      key={r.j}
                      className={`pat-${r.j + 1}${pick != null ? (r.j === pick ? ' pick' : ' off') : ''}`}
                      style={{ height: `${hs[j]}px`, transform: shift[j] ? `translateY(${shift[j].toFixed(1)}px)` : undefined }}
                    />
                  ))
                })()}
            </span>
          </button>
        ))}
      </div>
      <div className="pcols-axis" aria-hidden="true">
        {years.map((x, i) => (
          <span key={`${x.year}-${i}`} style={{ gridColumn: `span ${x.span}` }}>
            <i />
            {x.year}
          </span>
        ))}
      </div>
      </div>
      <div id={tipId} className="pcol-tip" hidden={p == null} style={{ '--x': `${tipX.toFixed(1)}px` } as CSSProperties}>
        {p && ps && (
          <>
            <p className="pcol-tip-h">
              <strong>{ps.title}</strong>
              <span>{m.legBoth.tipCounted(p.counted, p.status === 'provisional')}</span>
            </p>
            <ul>
              {rowsOf(p).map((r) => (
                <li key={r.j}>
                  <i className={`pat-${r.j + 1}`} aria-hidden="true" />
                  <span className="pcol-tip-n">{names[r.j]}</span>
                  <strong className="num">
                    {(() => {
                      const href = r.count > 0 ? (countHref?.(p.sessionId, r.j) ?? null) : null
                      return href ? (
                        <Link className="num-link" href={href} title={m.rd.filter.toList(r.count)}>
                          {r.count}
                        </Link>
                      ) : (
                        r.count
                      )
                    })()}
                  </strong>
                  <span className="num pcol-tip-p">{r.share != null ? pct(r.share, m) : ''}</span>
                </li>
              ))}
              <li>
                <i className="pat-rest" aria-hidden="true" />
                <span className="pcol-tip-n">{m.legBoth.tipOther}</span>
                <strong className="num">{rest(p)}</strong>
                <span className="pcol-tip-p" />
              </li>
            </ul>
            <div className="pcol-tip-foot">
              {ps.href ? <Link href={ps.href}>{m.legBoth.toSession} →</Link> : <span />}
              <span className="pcol-tip-nav">
                <button type="button" aria-label={m.deck.back} disabled={active === 0} onClick={() => focusCol((active ?? 0) - 1)}>
                  ←
                </button>
                <button type="button" aria-label={m.deck.next} disabled={active === n - 1} onClick={() => focusCol((active ?? 0) + 1)}>
                  →
                </button>
                <button type="button" aria-label={m.legBoth.close} onClick={close}>
                  ×
                </button>
              </span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
