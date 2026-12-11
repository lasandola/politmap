import { extent, scaleLinear } from 'd3'
import { useState } from 'react'
import type { Group, Report, SessionReport } from '../data/types'
import { pct, pick, useI18n } from '../i18n'
import { groupColor, orderedGroups } from '../lib/groups'
import { useWidth } from '../lib/useWidth'
import { ChartTip, type TipState } from './ChartTip'

interface Placed {
  g: Group
  x: number
  r: number
  lane: number
}

// Fraktionen nahe beieinander kommen in eine eigene Spur, damit sich Kreise nicht verdecken
function placeInLanes(items: { g: Group; x: number; r: number }[]): Placed[] {
  const lanes = [0, 1, -1, 2, -2]
  const placed: Placed[] = []
  for (const it of items) {
    const lane =
      lanes.find((l) => placed.filter((p) => p.lane === l).every((p) => Math.abs(p.x - it.x) > p.r + it.r + 6)) ?? 0
    placed.push({ ...it, lane })
  }
  return placed
}

// Achse aus dem Stimmverhalten. Bewusst ohne Beschriftung der Enden und ohne Zentrum.
export function AxisChart({ report }: { report: SessionReport }) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(816)
  // Die Achse zeigt die gerechneten Positionen; die Beschriftungen werden von links nach rechts
  // verteilt, darum hier die Achsenfolge statt der festen Folge der übrigen Grafiken
  const groups = [...report.groups].sort((a, b) => a.axisOrder - b.axisOrder)
  const W = Math.min(width, 816)
  const k = Math.max(1.6, Math.min(2.7, W / 300))
  const radius = (seats: number) => Math.sqrt(seats) * k
  const maxR = Math.max(...groups.map((g) => radius(g.seats)))
  const [lo, hi] = extent(groups, (g) => g.axisPosition) as [number, number]
  const pad = (hi - lo) * 0.04
  const x = scaleLinear()
    .domain([lo - pad, hi + pad])
    .range([maxR + 8, W - maxR - 8])
  const placed = placeInLanes(groups.map((g) => ({ g, x: x(g.axisPosition), r: radius(g.seats) })))
  const laneGap = maxR * 2 + 26
  const minLane = Math.min(0, ...placed.map((p) => p.lane))
  const maxLane = Math.max(0, ...placed.map((p) => p.lane))
  const axY = 34 + maxR + -minLane * laneGap
  const H = axY + maxR + 30 + maxLane * laneGap

  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={m.axis.aria} style={{ display: 'block' }}>
        <line x1={x.range()[0] - maxR} x2={x.range()[1] + maxR} y1={axY} y2={axY} style={{ stroke: 'var(--ink)' }} />
        {placed.map(({ g, x: cx, r, lane }) => {
          const cy = axY + lane * laneGap
          const below = lane > 0
          return (
            <g key={g.code}>
              {lane !== 0 && <line x1={cx} x2={cx} y1={axY} y2={cy} style={{ stroke: 'var(--muted-line)' }} />}
              <circle cx={cx} cy={cy} r={r} style={{ fill: groupColor(g.code), stroke: 'var(--bg)', strokeWidth: 2 }}>
                <title>{`${pick(g.name, lang)}${m.punct.colon}${m.coalitions.seats(g.seats)}`}</title>
              </circle>
              <text
                x={cx}
                y={below ? cy + r + 16 : cy - r - 10}
                textAnchor="middle"
                style={{ font: '600 13px var(--sans)', fill: 'var(--ink)' }}
              >
                {pick(g.abbr, lang)}
              </text>
              <text
                x={cx}
                y={below ? cy + r + 30 : lane < 0 ? cy - r - 24 : cy + r + 16}
                textAnchor="middle"
                className="num"
                style={{ font: '400 11px var(--sans)', fill: 'var(--sec)' }}
              >
                {g.seats}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

// Übereinstimmung zwischen je zwei Fraktionen als Dreiecksmatrix, eine Farbe von hell nach dunkel
export function AgreementMatrix({ report }: { report: Report }) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(420)
  const [tip, setTip] = useState<TipState | null>(null)
  const groups = orderedGroups(report)
  const n = groups.length - 1
  const labW = 72
  const cell = Math.max(40, Math.min(64, (width - labW - 4) / Math.max(n, 1)))
  const W = labW + n * cell + 2
  const H = n * cell + 30
  const shareOf = (a: string, b: string) =>
    report.agreementMatrix.find((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a))
  return (
    <div ref={ref} style={{ position: 'relative', flex: '1 1 340px', minWidth: 0, maxWidth: labW + 5 * 64 + 2 }} onMouseLeave={() => setTip(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={m.axis.matrixAria} style={{ display: 'block', maxWidth: '100%', height: 'auto' }}>
        {groups.map((a, i) =>
          groups.slice(0, i).map((b, j) => {
            const p = shareOf(a.code, b.code)
            const share = p?.share ?? null
            const x0 = labW + j * cell
            const y0 = (i - 1) * cell
            const label = `${pick(b.abbr, lang)} · ${pick(a.abbr, lang)}${m.punct.colon}${share == null ? '–' : pct(share)}`
            return (
              <g
                key={`${a.code}-${b.code}`}
                onMouseEnter={() => setTip({ x: x0 + cell / 2, y: y0 + cell / 2, content: <p className="tip-meta">{label}{p ? ` (n = ${p.n})` : ''}</p> })}
              >
                <rect x={x0 + 1} y={y0 + 1} width={cell - 2} height={cell - 2} style={{ fill: 'var(--seq-low)' }} />
                {share != null && (
                  <rect x={x0 + 1} y={y0 + 1} width={cell - 2} height={cell - 2} style={{ fill: 'var(--seq-high)', fillOpacity: 0.06 + 0.94 * share }} />
                )}
                <text
                  x={x0 + cell / 2}
                  y={y0 + cell / 2 + 5}
                  textAnchor="middle"
                  className="num"
                  style={{ font: `600 ${cell < 52 ? 13 : 15}px var(--sans)`, fill: share != null && share > 0.55 ? 'var(--bg)' : 'var(--ink)' }}
                >
                  {share == null ? '–' : Math.round(share * 100)}
                </text>
                <title>{label}</title>
              </g>
            )
          }),
        )}
        {groups.slice(1).map((g, k) => (
          <text key={g.code} x={labW - 10} y={k * cell + cell / 2 + 4} textAnchor="end" style={{ font: '600 13px var(--sans)', fill: 'var(--ink)' }}>
            {pick(g.abbr, lang)}
          </text>
        ))}
        {groups.slice(0, -1).map((g, k) => (
          <text key={g.code} x={labW + k * cell + cell / 2} y={n * cell + 20} textAnchor="middle" style={{ font: `600 ${cell < 52 ? 11 : 13}px var(--sans)`, fill: 'var(--ink)' }}>
            {pick(g.abbr, lang)}
          </text>
        ))}
      </svg>
      <ChartTip tip={tip} width={width} />
    </div>
  )
}

export function AgreementScale() {
  return (
    <div className="legend" aria-hidden="true">
      {[0.25, 0.5, 0.75, 1].map((v) => (
        <div key={v} className="legend-item" style={{ color: 'var(--sec)', fontSize: 12 }}>
          <span className="swatch" style={{ background: `color-mix(in oklab, var(--seq-high) ${Math.round((0.06 + 0.94 * v) * 100)}%, var(--seq-low))` }} />
          {pct(v)}
        </div>
      ))}
    </div>
  )
}
