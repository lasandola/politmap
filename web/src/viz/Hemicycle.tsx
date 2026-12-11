import { useMemo, useState } from 'react'
import type { Group, VoteSummary } from '../data/types'
import { pick, useI18n } from '../i18n'
import { type Point, ROW_ORDER, type Seat, type SeatState, arcPoints, seatsOf } from '../lib/seats'
import { useWidth } from '../lib/useWidth'

// Halbrund mit anonymen Sitzen (Entscheid) und Umschalter «nach Fraktion» / «nach Stimme» (V7).
// Die Sitze sind anonym, innerhalb der Fraktion nach Stimme sortiert, keine echte Sitzordnung.
// Nach Stimme wandern sie in Reihen: oben immer die Mehrheit, ob sie Ja oder Nein stimmte,
// damit niemand die Stimme mit einer politischen Seite verwechselt. Bewegung nur auf Antippen,
// bei «Bewegung reduzieren» wechselt das Bild direkt (styles.css).

type State = SeatState
export type HemicycleMode = 'group' | 'vote'
type Mode = HemicycleMode

function SeatMark({ seat, p, r, delay }: { seat: Seat; p: Point; r: number; delay: number }) {
  const style = { transform: `translate(${p.x}px, ${p.y}px)`, transitionDelay: `${delay}ms` }
  switch (seat.state) {
    case 'top':
      return <circle className="seat" r={r} style={{ ...style, fill: seat.color }} />
    case 'bottom':
      return <circle className="seat" r={r - 0.8} style={{ ...style, fill: 'var(--surface)', stroke: seat.color, strokeWidth: 1.6 }} />
    case 'abstain':
      return <circle className="seat" r={Math.max(1.6, r * 0.38)} style={{ ...style, fill: seat.color }} />
    case 'excluded':
      return <circle className="seat" r={r} style={{ ...style, fill: seat.color }} />
    case 'absent':
      return (
        <circle
          className="seat"
          r={r - 0.8}
          style={{ ...style, fill: 'none', stroke: 'var(--muted-line)', strokeWidth: 1.2, strokeDasharray: '2 2' }}
        />
      )
    default:
      return <circle className="seat" r={r} style={{ ...style, fill: seat.color }} />
  }
}

export function SeatGlyph({ state }: { state: State }) {
  const r = 5.5
  const c = 7
  return (
    <svg width={14} height={14} aria-hidden="true" style={{ flex: 'none' }}>
      {state === 'top' && <circle cx={c} cy={c} r={r} style={{ fill: 'var(--ink)' }} />}
      {state === 'bottom' && <circle cx={c} cy={c} r={r - 0.8} style={{ fill: 'none', stroke: 'var(--ink)', strokeWidth: 1.6 }} />}
      {state === 'abstain' && <circle cx={c} cy={c} r={2.2} style={{ fill: 'var(--ink)' }} />}
      {state === 'absent' && <circle cx={c} cy={c} r={r - 0.8} style={{ fill: 'none', stroke: 'var(--muted-line)', strokeWidth: 1.2, strokeDasharray: '2 2' }} />}
      {state === 'president' && <circle cx={c} cy={c} r={r} style={{ fill: 'var(--one)' }} />}
      {state === 'excluded' && <circle cx={c} cy={c} r={r} style={{ fill: 'var(--g-other)' }} />}
    </svg>
  )
}

// mode von aussen (geführter Einstieg): ohne eigenen Umschalter. bare: ohne Legende und Hinweis.
// neutral: alle Sitze der Fraktionen gefüllt, ohne Stimmzustand (nur «nach Fraktion»).
export function Hemicycle({
  vote,
  groups,
  mode: fixedMode,
  bare = false,
  neutral = false,
}: {
  vote: VoteSummary
  groups: Group[]
  mode?: Mode
  bare?: boolean
  neutral?: boolean
}) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>()
  const [ownMode, setMode] = useState<Mode>('group')
  const mode = fixedMode ?? ownMode
  const { seats, win, rest } = useMemo(() => seatsOf(vote, groups), [vote, groups])
  const W = Math.max(280, Math.min(width || 720, 760))
  const narrow = W < 560
  const choiceLabel = (c: 'yes' | 'no') => (c === 'yes' ? m.detail.yes : m.detail.no)
  const topChoice = win ?? 'yes'
  const bottomChoice = topChoice === 'yes' ? 'no' : 'yes'

  const layout = useMemo(() => {
    const n = seats.length
    // Im Bogen nur die Fraktionen. Übrige und Präsidium stehen vorne in der Mitte, getrennt
    // und beschriftet, damit sie nicht an einem Bogenende politisch eingeordnet wirken.
    const nArc = seats.filter((s) => s.state !== 'excluded' && s.state !== 'president').length
    const margin = narrow ? 34 : 64
    const rowsGuess = Math.max(2, Math.min(10, Math.round(Math.sqrt(nArc / 3.2))))
    // Kleiner Rat (Ständerat, 46 Sitze): grössere Sitze, damit das Halbrund nicht verloren wirkt
    const maxR = ((rowsGuess <= 5 ? 34 : 22) * (rowsGuess - 1)) / 0.62
    const R = Math.min((W - 2 * margin) / 2, maxR)
    const top = 26
    const cx = W / 2
    const cy = top + R
    const { pts: arcPts, pitch } = arcPoints(nArc, R, cx, cy)
    const r = pitch * 0.41

    // Vorne in der Mitte unter dem Bogen: [Übrige] nicht ausgewertet · [Präsidium] Präsidium
    const pts: Point[] = [...arcPts]
    const extraLabels: { text: string; x: number; y: number }[] = []
    const nEx = seats.filter((s) => s.state === 'excluded').length
    const nP = seats.filter((s) => s.state === 'president').length
    const ey = cy + r + pitch * 1.3
    if (nEx + nP > 0) {
      const textW = (t: string) => t.length * 6.6
      const parts = [
        { k: nEx, text: m.detail.notEvaluated },
        { k: nP, text: m.detail.president },
      ].filter((p) => p.k > 0)
      const partW = parts.map((p) => p.k * pitch + 6 + textW(p.text))
      const total = partW.reduce((a, b) => a + b, 0) + (parts.length - 1) * 24
      let x = cx - total / 2
      parts.forEach((p, j) => {
        for (let i = 0; i < p.k; i++) pts.push({ x: x + pitch / 2 + i * pitch, y: ey })
        extraLabels.push({ text: p.text, x: x + p.k * pitch + 6, y: ey + 4 })
        x += partW[j] + 24
      })
    }

    // Beschriftung der Fraktionen aussen am Bogen, in der Mitte ihres Sektors
    const labels: { code: string; x: number; y: number; anchor: 'start' | 'middle' | 'end' }[] = []
    for (const g of groups) {
      const idx = seats.map((s, i) => (s.group === g.code ? i : -1)).filter((i) => i >= 0)
      if (!idx.length) continue
      const angles = idx.map((i) => arcPts[i].a)
      const a = (Math.max(...angles) + Math.min(...angles)) / 2
      const rr = R + r + 10
      const c = Math.cos(a)
      labels.push({
        code: g.code,
        x: cx + rr * c,
        y: cy - rr * Math.sin(a) + (Math.sin(a) < 0.35 ? 4 : 0),
        anchor: c < -0.35 ? 'end' : c > 0.35 ? 'start' : 'middle',
      })
    }
    const groupH = nEx + nP > 0 ? ey + r + 8 : cy + r + 6

    // Nach Stimme: eine Reihe pro Stimme, Fraktionen innerhalb der Reihe in der festen Folge
    const labelW = narrow ? 0 : 132
    const cols = Math.max(8, Math.floor((W - labelW) / pitch))
    const byState = new Map<State, number[]>()
    seats.forEach((s, i) => {
      byState.set(s.state, [...(byState.get(s.state) ?? []), i])
    })
    const votePts: Point[] = new Array(n)
    const rowLabels: { state: State; y: number; count: number }[] = []
    const order: number[] = []
    let y = 6
    for (const st of ROW_ORDER) {
      const idx = byState.get(st) ?? []
      if (!idx.length && st !== 'top' && st !== 'bottom') continue
      rowLabels.push({ state: st, y, count: idx.length })
      if (narrow) y += 38
      idx.forEach((i, j) => {
        votePts[i] = { x: labelW + (j % cols) * pitch + pitch / 2, y: y + Math.floor(j / cols) * pitch + pitch / 2 }
        order.push(i)
      })
      const rowsUsed = Math.ceil(idx.length / cols)
      y += Math.max(rowsUsed * pitch, narrow ? pitch : 40) + 16
    }
    const rank = new Map(order.map((i, k) => [i, k]))
    return { pts, r, labels, extraLabels, groupH, votePts, rowLabels, voteH: y, rank }
  }, [seats, groups, W, narrow, m.detail.notEvaluated, m.detail.president])

  const H = mode === 'group' ? layout.groupH : layout.voteH
  const n = seats.length
  const rowTitle = (st: State) =>
    st === 'top' ? (win ? m.vote.majority : m.detail.yes) : st === 'bottom' ? (win ? m.vote.minority : m.detail.no) : st === 'abstain' ? m.detail.abstain : st === 'excluded' ? m.detail.notEvaluated : st === 'president' ? m.detail.president : m.detail.absent
  const rowSub = (st: State, count: number) =>
    st === 'top' && win ? `${choiceLabel(topChoice)} · ${count}` : st === 'bottom' && win ? `${choiceLabel(bottomChoice)} · ${count}` : String(count)
  const president = vote.result.president

  return (
    <div className="hemicycle" ref={ref}>
      {!fixedMode && (
        <div className="hemi-controls">
          <div className="segmented small" role="radiogroup" aria-label={m.detail.arrange}>
            <button type="button" role="radio" aria-checked={mode === 'group'} onClick={() => setMode('group')}>
              {m.detail.byGroup}
            </button>
            <button type="button" role="radio" aria-checked={mode === 'vote'} onClick={() => setMode('vote')}>
              {m.detail.byVote}
            </button>
          </div>
          <span className="hint">{m.detail.arrangeHint}</span>
        </div>
      )}
      {!bare && (
        <ul className="legend hemi-legend">
          <li className="legend-item">
            <SeatGlyph state="top" />
            {win ? m.detail.legendTop(choiceLabel(topChoice)) : m.detail.yes}
          </li>
          <li className="legend-item">
            <SeatGlyph state="bottom" />
            {win ? m.detail.legendBottom(choiceLabel(bottomChoice)) : m.detail.no}
          </li>
          <li className="legend-item">
            <SeatGlyph state="abstain" />
            {m.detail.abstain}
          </li>
          <li className="legend-item">
            <SeatGlyph state="absent" />
            {m.detail.absent}
          </li>
          {president > 0 && (
            <li className="legend-item">
              <SeatGlyph state="president" />
              {m.detail.president}
            </li>
          )}
          {rest > 0 && (
            <li className="legend-item">
              <SeatGlyph state="excluded" />
              {m.detail.others}
            </li>
          )}
        </ul>
      )}
      <svg
        className="hemi-svg"
        width={W}
        viewBox={`0 0 ${W} ${H}`}
        style={{ height: H }}
        role="img"
        aria-label={m.detail.hemicycleAria(n, vote.result.yes, vote.result.no, vote.result.abstain, vote.result.absent)}
      >
        <g className="hemi-labels" style={{ opacity: mode === 'group' ? 1 : 0 }} aria-hidden="true">
          {layout.labels.map((l) => (
            <text key={l.code} x={l.x} y={l.y} textAnchor={l.anchor} className="hemi-label">
              {pick(groups.find((g) => g.code === l.code)?.abbr, lang)}
            </text>
          ))}
          {layout.extraLabels.map((l) => (
            <text key={l.text} x={l.x} y={l.y} className="hemi-row-label">
              {l.text}
            </text>
          ))}
        </g>
        <g className="hemi-labels" style={{ opacity: mode === 'vote' ? 1 : 0 }} aria-hidden="true">
          {layout.rowLabels.map((rl) => (
            <text key={rl.state} x={0} y={rl.y + 13} className="hemi-row-label">
              <tspan className="strong">{rowTitle(rl.state)}</tspan>
              {narrow ? (
                <tspan dx={8}>{rowSub(rl.state, rl.count)}</tspan>
              ) : (
                <tspan x={0} dy={18}>
                  {rowSub(rl.state, rl.count)}
                </tspan>
              )}
            </text>
          ))}
        </g>
        {seats.map((s, i) => {
          const p = mode === 'group' ? layout.pts[i] : layout.votePts[i]
          const k = mode === 'group' ? i : (layout.rank.get(i) ?? i)
          const shown = neutral && mode === 'group' && s.state !== 'excluded' && s.state !== 'president' ? { ...s, state: 'top' as State } : s
          return <SeatMark key={s.key} seat={shown} p={p} r={layout.r} delay={Math.round((k / n) * 280)} />
        })}
      </svg>
      {!bare && (
        <p className="note">
          {m.detail.seatsNote} {mode === 'group' ? m.detail.deviationGroup : m.detail.deviationVote}
        </p>
      )}
    </div>
  )
}
