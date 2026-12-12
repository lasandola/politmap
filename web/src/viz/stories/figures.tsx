import type { CouncilKey, GroupCode, StoryVote } from '../../data/types'
import { arcPoints } from '../../lib/arc'
import { groupColor } from '../../lib/groups'
import { spreadLabels } from '../../lib/stories'
import type { HallSeat, SeatMark } from './helpers'

// Bilder der Session-Stories (Tafeln StoriesTag, StoriesQuer, Runde 4). React zeichnet, keine
// Chart-Bibliothek; Halbrund aus lib/arc.ts wie viz/Hemicycle.tsx. Alle SVG skalieren über viewBox mit
// der Karte; Farben aus den Variablen der Karte (--c-*, Fraktionen --g-* in der Stufe der Fläche).
// Jedes Bild trägt role="img" und ein aria-label in Worten (vom Aufrufer).

const FONT = 11


export interface HallLabel {
  code: GroupCode
  text: string
}

interface HallProps {
  seats: HallSeat[] // im Bogen in Darstellungsfolge, danach die Sitze vorne
  labels: HallLabel[]
  front: { mark: 'other' | 'president'; n: number; text: string }[]
  width?: number
  dim?: boolean
  className?: string
  label: string
  showLabels?: boolean
  arcAll?: boolean // auch Sitze ohne Fraktion im Bogen (grau, am Ende)
  labelSize?: number // Schrift der Kürzel in Einheiten der Grafik (kleine Halbrunde grösser, damit sie lesbar bleibt)
}

// Halbrund: Sitze der Fraktionen im Bogen (Winkel von links nach rechts), Kürzel aussen in der Mitte
// des Sektors; Sitze ohne ausgewertete Fraktion und Präsidium vorne in der Mitte, beschriftet
export function StoryHall({ seats, labels, front, width = 320, dim = false, className, label, showLabels = true, labelSize = FONT, arcAll = false }: HallProps) {
  const arc = arcAll ? seats : seats.filter((s) => s.code !== null)
  // Rand für die Kürzel an den Bogenenden: nach der Länge des ersten und letzten Kürzels
  const charW = labelSize * 0.62
  const ends = labels.length ? [labels[0].text.length, labels[labels.length - 1].text.length] : [0]
  const margin = showLabels ? Math.max(...ends) * charW + 12 : 6
  const R = width / 2 - margin
  const top = showLabels ? 20 * (labelSize / FONT) : 6
  const cx = width / 2
  const cy = top + R
  const { pts, pitch } = arcPoints(Math.max(arc.length, 1), R, cx, cy)
  const r = Math.min(pitch * 0.42, 10)
  const frontN = front.reduce((a, f) => a + f.n, 0)
  const fr = Math.min(r, 7)
  const fy = cy + Math.max(r, fr) + 14
  const textW = (t: string) => t.length * 5.9
  const parts = front.filter((f) => f.n > 0).map((f) => ({ ...f, w: f.n * (fr * 2 + 3) + 6 + textW(f.text) }))
  const totalW = parts.reduce((a, p) => a + p.w, 0) + Math.max(0, parts.length - 1) * 16
  const starts = parts.map((_, j) => cx - totalW / 2 + parts.slice(0, j).reduce((a, p) => a + p.w + 16, 0))
  const H = frontN ? fy + fr + 6 : cy + r + 4
  // Sektoren je Fraktion: Mitte der Winkel ihrer Sitze
  const sectors = labels.flatMap((l) => {
    const idx = arc.map((s, i) => (s.code === l.code ? i : -1)).filter((i) => i >= 0)
    if (!idx.length) return []
    const as = idx.map((i) => pts[i].a)
    return [{ ...l, a: (Math.max(...as) + Math.min(...as)) / 2 }]
  })
  const placed = placeArcLabels(sectors, cx, cy, R + r + labelSize * 0.6, labelSize)
  return (
    <svg className={`st-svg st-hall${dim ? ' dim' : ''}${className ? ` ${className}` : ''}`} viewBox={`0 0 ${width} ${H.toFixed(1)}`} role="img" aria-label={label}>
      <g className="st-seats">
        {arc.map((s, i) => (
          <Seat key={i} mark={s.mark} code={s.code} x={pts[i].x} y={pts[i].y} r={r} />
        ))}
        {parts.map((p, j) => {
          const x0 = starts[j]
          return (
            <g key={j}>
              {Array.from({ length: p.n }, (_, i) => (
                <Seat key={i} mark={p.mark} code={null} x={x0 + fr + i * (fr * 2 + 3)} y={fy} r={fr} />
              ))}
              <text className="st-t-sec" x={x0 + p.n * (fr * 2 + 3) + 4} y={fy + 3.5} fontSize={FONT - 0.5}>
                {p.text}
              </text>
            </g>
          )
        })}
      </g>
      {showLabels &&
        placed.map((l) => (
          <text key={l.code} className="st-t-ink" x={l.x} y={l.y} textAnchor={l.anchor} fontSize={labelSize} fontWeight={600}>
            {l.text}
          </text>
        ))}
    </svg>
  )
}

// Kürzel aussen am Bogen; überdeckt ein Kürzel das vorige (geschätzte Breite), rückt es nach aussen
function placeArcLabels(sectors: { code: GroupCode; text: string; a: number }[], cx: number, cy: number, rr: number, size: number) {
  type Placed = { code: GroupCode; text: string; x: number; y: number; anchor: 'start' | 'middle' | 'end' }
  const out: Placed[] = []
  const box = (l: Placed) => {
    const w = l.text.length * size * 0.62
    const x0 = l.anchor === 'end' ? l.x - w : l.anchor === 'middle' ? l.x - w / 2 : l.x
    return { x0, x1: x0 + w, y0: l.y - size, y1: l.y + 2 }
  }
  const hits = (a: Placed, b: Placed) => {
    const p = box(a)
    const q = box(b)
    return p.x0 < q.x1 + 2 && q.x0 < p.x1 + 2 && p.y0 < q.y1 && q.y0 < p.y1
  }
  for (const s of sectors) {
    const c = Math.cos(s.a)
    const anchor: Placed['anchor'] = c < -0.3 ? 'end' : c > 0.3 ? 'start' : 'middle'
    let l: Placed = { code: s.code, text: s.text, x: 0, y: 0, anchor }
    for (let k = 0; k < 4; k++) {
      const rad = rr + k * size * 1.15
      l = { ...l, x: cx + rad * c, y: cy - rad * Math.sin(s.a) + (Math.sin(s.a) < 0.35 ? size * 0.36 : 0) }
      if (!out.some((o) => hits(o, l))) break
    }
    out.push(l)
  }
  return out
}

function Seat({ mark, code, x, y, r }: { mark: SeatMark; code: GroupCode | null; x: number; y: number; r: number }) {
  const color = code ? groupColor(code) : 'var(--g-other)'
  const cx = x.toFixed(1)
  const cy = y.toFixed(1)
  switch (mark) {
    case 'fill':
      return <circle cx={cx} cy={cy} r={r} fill={color} />
    case 'ring':
      return <circle cx={cx} cy={cy} r={r - 0.75} fill="var(--c-bg)" stroke={color} strokeWidth={1.5} />
    case 'small':
      return <circle cx={cx} cy={cy} r={Math.max(1.6, r * 0.4)} fill={color} />
    case 'dash':
      return <circle cx={cx} cy={cy} r={r - 0.75} fill="none" stroke="var(--c-dash)" strokeWidth={1.2} strokeDasharray="2 2" />
    case 'president':
      return <circle cx={cx} cy={cy} r={r} fill="var(--one)" />
    default:
      return <circle cx={cx} cy={cy} r={r} fill="var(--g-other)" />
  }
}



// Zeichenerklärung als kleine Marke
export function KeyMark({ mark, code }: { mark: SeatMark; code?: GroupCode }) {
  return (
    <svg className="st-key-mark" width={12} height={12} viewBox="0 0 12 12" aria-hidden="true" focusable="false">
      {mark === 'fill' && <circle cx={6} cy={6} r={5} fill={code ? groupColor(code) : 'var(--c-ink)'} />}
      {mark === 'ring' && <circle cx={6} cy={6} r={4.25} fill="none" stroke="var(--c-ink)" strokeWidth={1.5} />}
      {mark === 'small' && <circle cx={6} cy={6} r={2.2} fill="var(--c-ink)" />}
      {mark === 'dash' && <circle cx={6} cy={6} r={4.25} fill="none" stroke="var(--c-dash)" strokeWidth={1.2} strokeDasharray="2 2" />}
      {mark === 'other' && <circle cx={6} cy={6} r={5} fill="var(--g-other)" />}
      {mark === 'president' && <circle cx={6} cy={6} r={5} fill="var(--one)" />}
    </svg>
  )
}

// Säulen Ja und Nein, gestapelt nach Fraktion in Darstellungsfolge (oben die erste), Kürzel seitlich.
// Linie «Hälfte» nur, wenn die Fraktionssummen dem Resultat entsprechen (groupSumsMatch).
export function StoryBars({
  vote,
  abbr,
  labels,
  label,
}: {
  vote: StoryVote
  abbr: (code: GroupCode) => string
  labels: { yes: string; no: string; half: string }
  label: string
}) {
  const W = 340
  const top = 24
  const colH = 196
  const base = top + colH
  const yes = vote.groups.reduce((a, g) => a + g.yes, 0)
  const no = vote.groups.reduce((a, g) => a + g.no, 0)
  const half = vote.groupSumsMatch ? (vote.result.yes + vote.result.no) / 2 : null
  const max = Math.max(yes, no, half ?? 0, 1)
  const k = colH / max
  const cols = [
    { key: 'yes' as const, x: 114, w: 52, total: yes, side: 'left' as const, name: labels.yes },
    { key: 'no' as const, x: 192, w: 52, total: no, side: 'right' as const, name: labels.no },
  ]
  return (
    <svg className="st-svg st-bars" viewBox={`0 0 ${W} ${base + 22}`} role="img" aria-label={label}>
      {cols.map((c) => {
        const segs = vote.groups.filter((g) => g[c.key] > 0)
        let y = base - c.total * k
        const rects = segs.map((g) => {
          const h = g[c.key] * k
          const r = { code: g.group, n: g[c.key], y, h }
          y += h
          return r
        })
        const ys = spreadLabels(
          rects.map((r) => r.y + r.h / 2 + 4),
          13,
          top + 10,
          base,
        )
        return (
          <g key={c.key}>
            {rects.map((r) => (
              <rect key={r.code} x={c.x} y={r.y.toFixed(1)} width={c.w} height={Math.max(0.5, r.h - 1.5).toFixed(1)} rx={1.5} fill={groupColor(r.code)} />
            ))}
            {rects.map((r, i) => (
              <text
                key={r.code}
                x={c.side === 'left' ? c.x - 7 : c.x + c.w + 7}
                y={ys[i].toFixed(1)}
                textAnchor={c.side === 'left' ? 'end' : 'start'}
                fontSize={FONT}
                className="st-t-ink"
              >
                <tspan fontWeight={600}>{abbr(r.code)}</tspan>
                <tspan className="st-t-sec"> {r.n}</tspan>
              </text>
            ))}
            <text x={c.x + c.w / 2} y={base + 17} textAnchor="middle" fontSize={FONT + 1} fontWeight={600} className="st-t-ink">
              {c.name}
            </text>
          </g>
        )
      })}
      <line x1={104} x2={254} y1={base + 0.5} y2={base + 0.5} className="st-axis" />
      {half != null && (
        <g>
          <line x1={104} x2={254} y1={(base - half * k).toFixed(1)} y2={(base - half * k).toFixed(1)} className="st-half" />
          <text x={180} y={(base - half * k - 5).toFixed(1)} textAnchor="middle" fontSize={FONT - 0.5} className="st-t-ink">
            {labels.half}
          </text>
        </g>
      )}
    </svg>
  )
}


export function StoryBoxes({ cells, cols, rows, label }: { cells: number[]; cols: number; rows: number; label: string }) {
  const step = 17
  return (
    <svg className="st-svg st-boxes" viewBox={`0 0 ${cols * step - 3} ${rows * step - 3}`} preserveAspectRatio="xMinYMin meet" role="img" aria-label={label}>
      {cells.map((i) => (
        <rect key={i} x={(i % cols) * step} y={Math.floor(i / cols) * step} width={14} height={14} rx={1.5} className="st-box" />
      ))}
    </svg>
  )
}

// Band früherer Sessionen (min bis max) mit Punkt für den Wert, Achse von 0 bis domainMax
export function StoryBand({ value, min, max, domainMax }: { value: number; min: number; max: number; domainMax: number }) {
  const W = 120
  const x = (v: number) => 6 + (Math.max(0, Math.min(domainMax, v)) / domainMax) * (W - 12)
  return (
    <svg className="st-band" viewBox={`0 0 ${W} 14`} aria-hidden="true" focusable="false">
      <rect x={6} y={5} width={W - 12} height={4} rx={2} className="st-band-track" />
      <rect x={x(min)} y={4} width={Math.max(2, x(max) - x(min))} height={6} rx={3} className="st-band-range" />
      <circle cx={x(value)} cy={7} r={4.5} className="st-band-dot" />
    </svg>
  )
}

// Ein Thema, beide Räte: Linien vom Themenzeichen zu zwei neutralen Halbrunden (ohne Fraktionsfarben)
export function TopicBothFigure({ councils, label }: { councils: { key: CouncilKey; name: string; total: number; sub: string }[]; label: string }) {
  const W = 300
  const n = councils.length
  const centers = councils.map((_, i) => (n === 1 ? W / 2 : 72 + i * 156))
  const hallW = 110
  return (
    <svg className="st-svg st-topicboth" preserveAspectRatio="xMidYMin meet" viewBox={`0 0 ${W} 168`} role="img" aria-label={label}>
      {centers.map((x, i) => (
        <path key={`l${i}`} d={`M${W / 2} 0 C ${W / 2} 30, ${x} 24, ${x} 52`} className="st-conn" fill="none" />
      ))}
      {councils.map((c, i) => {
        const R = hallW / 2 - 4
        const cy = 62 + R
        const { pts, pitch } = arcPoints(c.total, R, centers[i], cy)
        const r = Math.min(pitch * 0.42, 6)
        return (
          <g key={c.key}>
            {pts.map((p, j) => (
              <circle key={j} cx={p.x.toFixed(1)} cy={p.y.toFixed(1)} r={r.toFixed(2)} className="st-ink-dot" />
            ))}
            <text x={centers[i]} y={cy + 20} textAnchor="middle" fontSize={FONT + 1} fontWeight={600} className="st-t-ink">
              {c.name}
            </text>
            <text x={centers[i]} y={cy + 35} textAnchor="middle" fontSize={FONT} className="st-t-sec">
              {c.sub}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
