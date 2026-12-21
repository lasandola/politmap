import { useMemo, useState } from 'react'
import type { GroupCode, SessionHead } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { arcPoints } from '../lib/seats'
import { useWidth } from '../lib/useWidth'

// Mehrheitsrechner (V8): Fraktionen antippen, die Sitze zählen gegen die Grenze «mehr als die
// Hälfte», dazu wie oft alle gewählten Fraktionen gemeinsam bei der Mehrheit standen. Startet
// leer, ohne Vorauswahl und ohne Vorschlag. Alle Zahlen stammen aus dem Export
// (councilSeats, groups[].seats, groupCombinations); das Frontend zählt nichts nach.
// Keine Grenze im Halbrund selbst, damit keine Mitte markiert ist: die Schwelle steht am Balken.
// withVotes = false (Startseite): nur Sitze, ohne «gemeinsam bei der Mehrheit» und ohne Bezug zu Geschäften;
// die Startseite setzt ihren Hinweis einmal unter beide Räte.
// seatsNote: «Sitze: Stand ‹Session›» direkt unter dem Halbrund, wenn die Sitze aus einer anderen Session stammen (M2.3)
export function MajorityCalculator({ report, withVotes = true, seatsNote = null }: { report: SessionHead; withVotes?: boolean; seatsNote?: string | null }) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(640)
  const [picked, setPicked] = useState<Set<GroupCode>>(new Set())
  const groups = orderedGroups(report)
  const { total, absoluteMajority } = report.councilSeats
  const counted = report.totals.counted

  const toggle = (code: GroupCode) =>
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(code)) next.delete(code)
      else next.add(code)
      return next
    })

  const chosen = groups.filter((g) => picked.has(g.code))
  // Über die Menge vergleichen, nicht über die Reihenfolge: die Folge im Export kann von der
  // Achse abweichen, nach der die Seite die Fraktionen ordnet
  const setKey = (codes: GroupCode[]) => [...codes].sort().join('|')
  const chosenKey = setKey(chosen.map((g) => g.code))
  const combo = chosen.length >= 2 ? report.groupCombinations.find((c) => setKey(c.groups) === chosenKey) : undefined
  const seats = chosen.length === 1 ? chosen[0].seats : (combo?.seats ?? 0)
  const names = listJoin(
    abbrs(
      report.groups,
      chosen.map((g) => g.code),
      lang,
    ),
    m,
  )

  const W = Math.max(280, Math.min(width || 640, 640))
  const layout = useMemo(() => {
    const inGroups = groups.reduce((a, g) => a + g.seats, 0)
    const rest = Math.max(0, total - inGroups)
    // Schmale Bildschirme: Platz für die Namen ganz links und rechts, sonst schneidet der Rand sie ab
    const sideChars = Math.max(0, ...[groups[0], groups.at(-1)].map((g) => (g ? pick(g.abbr, lang).length : 0)))
    const margin = W < 420 ? Math.max(30, Math.round(sideChars * 7.5 + 14)) : 56
    const R = Math.min((W - 2 * margin) / 2, 300)
    const top = 24
    const cx = W / 2
    const cy = top + R
    const { pts, pitch } = arcPoints(inGroups, R, cx, cy)
    const r = pitch * 0.41
    const seatsOf: { code: GroupCode; x: number; y: number; a: number }[] = []
    let i = 0
    for (const g of groups) for (let k = 0; k < g.seats; k++, i++) seatsOf.push({ code: g.code, ...pts[i] })
    const labels = groups.map((g) => {
      const own = seatsOf.filter((s) => s.code === g.code)
      const a = own.length ? (Math.max(...own.map((s) => s.a)) + Math.min(...own.map((s) => s.a))) / 2 : Math.PI / 2
      const rr = R + r + 10
      const c = Math.cos(a)
      return {
        code: g.code,
        x: cx + rr * c,
        y: cy - rr * Math.sin(a) + (Math.sin(a) < 0.35 ? 4 : 0),
        anchor: (c < -0.35 ? 'end' : c > 0.35 ? 'start' : 'middle') as 'start' | 'middle' | 'end',
      }
    })
    // Übrige Sitze (fraktionslos, kleine Fraktionen, Präsidium) vorne in der Mitte, nur als Anzahl
    const ey = cy + r + pitch * 1.3
    const restW = rest * pitch
    const restPts = Array.from({ length: rest }, (_, k) => ({ x: cx - restW / 2 + pitch / 2 + k * pitch, y: ey }))
    const H = (rest ? ey : cy) + r + 8
    return { seatsOf, labels, restPts, r, H, cx, ey, restW }
  }, [groups, total, W, lang])

  const pctOf = (n: number) => `${(n / total) * 100}%`
  let x = 0
  const segments = chosen.map((g) => {
    const s = { code: g.code, left: x, width: g.seats }
    x += g.seats
    return s
  })

  let result: string[]
  if (!chosen.length) result = [m.calculator.empty]
  else if (chosen.length === 1 && withVotes) result = [m.calculator.one(names, seats)]
  else if (chosen.length === 1) result = [m.home.oneSeats(names, seats, seats >= absoluteMajority, absoluteMajority)]
  else {
    const seatText =
      seats >= absoluteMajority
        ? m.calculator.seatsMore(names, seats)
        : seats * 2 === total
          ? m.calculator.seatsHalf(names, seats, absoluteMajority)
          : m.calculator.seatsLess(names, seats, absoluteMajority)
    const together =
      withVotes && combo ? (combo.together > 0 ? m.calculator.together(combo.together, counted) : m.calculator.togetherNone(counted)) : ''
    result = [seatText, together].filter(Boolean)
  }

  return (
    <div className="calc" ref={ref}>
      <div className="calc-picks" role="group" aria-label={m.calculator.pick}>
        {groups.map((g) => (
          <button
            key={g.code}
            type="button"
            className="calc-chip"
            aria-pressed={picked.has(g.code)}
            onClick={() => toggle(g.code)}
          >
            <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
            {pick(g.abbr, lang)}
            <span className="calc-chip-seats">{g.seats}</span>
          </button>
        ))}
        {picked.size > 0 && (
          <button type="button" className="calc-clear" onClick={() => setPicked(new Set())}>
            {m.calculator.clear}
          </button>
        )}
      </div>

      <svg
        className="calc-svg"
        width={W}
        height={layout.H}
        viewBox={`0 0 ${W} ${layout.H}`}
        role="img"
        aria-label={m.calculator.aria(seats, total)}
      >
        {groups.map((g) => {
          const on = picked.has(g.code)
          return (
            <g key={g.code} className="calc-group" onClick={() => toggle(g.code)} aria-hidden="true">
              {layout.seatsOf
                .filter((s) => s.code === g.code)
                .map((s, k) => (
                  <circle
                    key={k}
                    cx={s.x}
                    cy={s.y}
                    r={layout.r}
                    style={{ fill: groupColor(g.code), fillOpacity: on ? 1 : 0.2 }}
                  />
                ))}
            </g>
          )
        })}
        {layout.restPts.map((p, k) => (
          <circle key={k} cx={p.x} cy={p.y} r={layout.r} style={{ fill: 'var(--g-other)', fillOpacity: 0.35 }} />
        ))}
        <g aria-hidden="true">
          {layout.labels.map((l) => (
            <text key={l.code} x={l.x} y={l.y} textAnchor={l.anchor} className={`hemi-label${picked.has(l.code) ? '' : ' off'}`}>
              {pick(groups.find((g) => g.code === l.code)?.abbr, lang)}
            </text>
          ))}
          {layout.restPts.length > 0 && (
            <text x={layout.cx + layout.restW / 2 + 8} y={layout.ey + 4} className="hemi-row-label">
              {m.calculator.others}
            </text>
          )}
        </g>
      </svg>
      {seatsNote && <p className="note">{seatsNote}</p>}

      <div className="calc-meter">
        <div className="calc-meter-head">
          <span className="calc-count">{m.calculator.seatsOf(seats, total)}</span>
        </div>
        <div className="calc-track" aria-hidden="true">
          {segments.map((s) => (
            <span
              key={s.code}
              className="calc-seg"
              style={{ left: pctOf(s.left), width: pctOf(s.width), background: groupColor(s.code) }}
            />
          ))}
          <span className="calc-mark" style={{ left: pctOf(absoluteMajority) }} />
        </div>
        <div className="calc-mark-label" style={{ paddingLeft: pctOf(absoluteMajority) }} aria-hidden="true">
          <span>{m.calculator.threshold(absoluteMajority)}</span>
        </div>
      </div>

      <div className="calc-result" aria-live="polite">
        {result.map((t) => (
          <p key={t}>{t}</p>
        ))}
      </div>
      {withVotes && <p className="note">{m.calculator.note}</p>}
    </div>
  )
}
