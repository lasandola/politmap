import { useState } from 'react'
import { useGlide } from '../lib/glide'
import type { GroupCode, ReportHead } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { groupColor, orderedGroups } from '../lib/groups'
import { useWidth } from '../lib/useWidth'

const TICKS = [0, 0.25, 0.5, 0.75, 1]
// Punkte erst versetzen, wenn zwei weniger als einen Prozentpunkt auseinanderliegen
const SAME = 0.01

interface Mark {
  code: GroupCode
  share: number
  x: number
  dy: number
  lane: number
  lx: number
  label: string
}

// Beschriftungen in Spuren: oben, unten, weiter oben, weiter unten. Eine Spur ist frei, wenn die
// Beschriftung rechts der letzten in dieser Spur beginnt.
function placeLabels(marks: Omit<Mark, 'lane' | 'lx'>[], width: number, charW: number): Mark[] {
  const ends = [-Infinity, -Infinity, -Infinity, -Infinity]
  return marks.map((mk) => {
    const w = mk.label.length * charW + 8
    const lx = Math.min(Math.max(mk.x, w / 2), width - w / 2)
    let lane = ends.findIndex((e) => lx - w / 2 > e + 2)
    if (lane < 0) lane = ends.indexOf(Math.min(...ends))
    ends[lane] = lx + w / 2
    return { ...mk, lane, lx }
  })
}

// Nähe-Leiter (V3): pro Fraktion eine Zeile von 0 bis 100 %, darauf die anderen Fraktionen dort,
// wo der Anteil gleicher Positionen liegt. Zeilen in der festen Folge, kein Zentrum, keine Enden mit
// Namen. Antippen einer Zeile schreibt sie als Satz darüber und hebt die Fraktion in den anderen
// Zeilen hervor.
export function AgreementLadder({ report }: { report: ReportHead }) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(816)
  const [selected, setSelected] = useState<GroupCode | null>(null)
  const groups = orderedGroups(report)
  const narrow = width < 560
  const labelW = narrow ? 78 : 132
  // Rand, damit «0 %» und «100 %» ganz sichtbar bleiben
  const pad = narrow ? 20 : 22
  const trackW = Math.max(160, Math.min(width, 900) - labelW - 8)
  const x = (v: number) => pad + v * (trackW - 2 * pad)
  const charW = narrow ? 6.2 : 6.8
  const r = narrow ? 6 : 7.5
  const lanesY = narrow ? [-13, 22, -27, 36] : [-15, 25, -31, 41]

  const share = new Map<string, number | null>()
  for (const p of report.agreementMatrix) {
    share.set(`${p.a}|${p.b}`, p.share)
    share.set(`${p.b}|${p.a}`, p.share)
  }
  // Bewegung beim Ratswechsel (B1): derselbe Punkt (Fraktion in der Zeile einer Fraktion) gleitet
  // waagrecht zum Wert des anderen Rats; Fraktionen nur in einem Rat blenden ein
  const values: Record<string, number[]> = {}
  for (const p of report.agreementMatrix) {
    if (p.share == null) continue
    values[`${p.a}|${p.b}`] = [p.share]
    values[`${p.b}|${p.a}`] = [p.share]
  }
  useGlide(ref, {
    slot: 'ladder',
    values,
    offset: (el, from, to) => (el.tagName.toLowerCase() === 'circle' ? `translateX(${(x(from[0]) - x(to[0])).toFixed(2)}px)` : null),
    geometry: trackW,
    enter: true,
  })
  const abbr = (code: GroupCode) => pick(groups.find((g) => g.code === code)?.abbr, lang) || code

  const sentence = (code: GroupCode) => {
    const items = groups
      .filter((o) => o.code !== code && share.get(`${code}|${o.code}`) != null)
      .map((o) => m.axis.ladderItem(abbr(o.code), pct(share.get(`${code}|${o.code}`) ?? 0)))
    return m.axis.ladderSentence(abbr(code), listJoin(items, m))
  }

  const rows = groups.map((g) => {
    const others = groups
      .filter((o) => o.code !== g.code)
      .flatMap((o) => {
        const s = share.get(`${g.code}|${o.code}`)
        return s == null ? [] : [{ code: o.code, share: s }]
      })
      .sort((a, b) => a.share - b.share)
    let prev: { share: number; dy: number } | null = null
    const marks = others.map((o) => {
      let dy = 0
      if (prev && Math.abs(o.share - prev.share) < SAME) dy = prev.dy <= 0 ? r * 0.9 : -r * 0.9
      prev = { share: o.share, dy }
      return { code: o.code, share: o.share, x: x(o.share), dy, label: `${abbr(o.code)} ${pct(o.share)}` }
    })
    const placed = placeLabels(marks, trackW, charW)
    const used = new Set(placed.map((p) => p.lane))
    const top = used.has(2) ? -lanesY[2] + 16 : used.has(0) ? -lanesY[0] + 16 : r + 8
    const bottom = used.has(3) ? lanesY[3] + 8 : used.has(1) ? lanesY[1] + 8 : r + 8
    return { g, marks: placed, top, h: top + bottom }
  })

  return (
    <div ref={ref} className="ladder">
      <p className={`ladder-sentence${selected ? '' : ' hint'}`} aria-live="polite">
        {selected ? sentence(selected) : m.axis.ladderHint}
      </p>
      <div className="ladder-ticks" aria-hidden="true" style={{ marginLeft: labelW + 8, width: trackW }}>
        {TICKS.map((t) => (
          <span key={t} style={{ left: x(t) }}>
            {pct(t)}
          </span>
        ))}
      </div>
      <ul className="ladder-rows">
        {rows.map(({ g, marks, top, h }) => {
          const on = selected === g.code
          return (
            <li key={g.code} data-glide={`row:${g.code}`}>
              <button
                type="button"
                className={`ladder-row${on ? ' on' : ''}`}
                aria-pressed={on}
                aria-label={sentence(g.code)}
                onClick={() => setSelected(on ? null : g.code)}
                style={{ gridTemplateColumns: `${labelW}px ${trackW}px` }}
              >
                <span className="ladder-label" style={{ paddingTop: top - 11 }}>
                  <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                  {abbr(g.code)}
                </span>
                <svg width={trackW} height={h} viewBox={`0 0 ${trackW} ${h}`} aria-hidden="true" style={{ display: 'block' }}>
                  {TICKS.map((t) => (
                    <line key={t} x1={x(t)} x2={x(t)} y1={0} y2={h} style={{ stroke: 'var(--rule)' }} />
                  ))}
                  <line x1={x(0)} x2={x(1)} y1={top} y2={top} style={{ stroke: 'var(--muted-line)', strokeWidth: 1.2 }} />
                  {marks.map((mk) => (
                    // B6: gewählte Fraktion in den anderen Zeilen hervorgehoben, die übrigen Punkte verblassen
                    <g key={mk.code} className={`ladder-mk${selected && !on ? (mk.code === selected ? ' is-hi' : ' is-off') : ''}`}>
                      <circle className="ladder-ring" cx={mk.x} cy={top + mk.dy} r={r + 2.5} />
                      <circle data-glide={`${g.code}|${mk.code}`} cx={mk.x} cy={top + mk.dy} r={r} style={{ fill: groupColor(mk.code), stroke: 'var(--bg)', strokeWidth: 1.5 }}>
                        <title>{mk.label}</title>
                      </circle>
                      <text
                        x={mk.lx}
                        y={top + lanesY[mk.lane]}
                        textAnchor="middle"
                        className="num"
                        style={{ font: `400 ${narrow ? 11 : 12.5}px var(--sans)`, fill: 'var(--ink)' }}
                      >
                        {mk.label}
                      </text>
                    </g>
                  ))}
                </svg>
              </button>
            </li>
          )
        })}
      </ul>
      {report.agreementMatrix.some((p) => p.share == null) && <p className="note">{m.axis.ladderMissing(report.minVotes)}</p>}
    </div>
  )
}
