import type { Group } from '../data/types'
import { pick, useI18n } from '../i18n'
import { groupColor } from '../lib/groups'
import { usePatternText } from '../lib/usePatternText'
import type { PatternEntry } from '../lib/votes'

// Mehrheitsmuster (V1): eine Spalte pro Fraktion in der festen Folge. Oben steht, wer zur Mehrheit
// gehörte, unten, wer zur Minderheit gehörte. Gespaltene oder sich enthaltende Fraktionen
// liegen als Strich auf der Mittellinie. Die Lage trägt die Bedeutung, die Farbe nur die
// Fraktion; ein Zentrum ist nicht markiert.

type Size = 'word' | 'row' | 'tip'

const SIZES: Record<Size, { cell: number; gap: number; mid: number }> = {
  word: { cell: 7, gap: 2, mid: 3 },
  row: { cell: 9, gap: 3, mid: 4 },
  tip: { cell: 11, gap: 3, mid: 5 },
}

interface Props {
  entries: PatternEntry[]
  groups: Group[]
  size?: Size
  // aria-hidden, wenn derselbe Inhalt schon als Text daneben steht
  decorative?: boolean
}

export function MajorityPattern({ entries, groups, size = 'row', decorative = false }: Props) {
  const text = usePatternText()
  const { cell, gap, mid } = SIZES[size]
  const w = entries.length * (cell + gap) - gap
  const h = cell * 2 + mid
  const y0 = 0
  const y1 = cell + mid
  const ym = cell + mid / 2
  const barH = Math.max(2, Math.round(cell * 0.36))
  const r = Math.max(1.5, cell * 0.2)
  return (
    <svg
      className={`pattern pattern-${size}`}
      width={w}
      height={h}
      viewBox={`0 0 ${w} ${h}`}
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative || undefined}
      aria-label={decorative ? undefined : text(entries, groups)}
    >
      {!decorative && <title>{text(entries, groups)}</title>}
      <line x1={0} x2={w} y1={ym} y2={ym} style={{ stroke: 'var(--muted-line)', strokeWidth: 1 }} />
      {entries.map((e, i) => {
        const x = i * (cell + gap)
        const fill = groupColor(e.code)
        if (e.side === 'mid') return <rect key={e.code} x={x} y={ym - barH / 2} width={cell} height={barH} rx={barH / 2} style={{ fill }} />
        return <rect key={e.code} x={x} y={e.side === 'in' ? y0 : y1} width={cell} height={cell} rx={r} style={{ fill }} />
      })}
    </svg>
  )
}

// Grosse Form mit leeren Plätzen, Zeilenbeschriftung und Kürzeln unter den Spalten.
// HTML-Raster statt SVG, damit lange Kürzel wie «Mitte-EVP» umbrechen können.
export function MajorityPatternLarge({ entries, groups }: { entries: PatternEntry[]; groups: Group[] }) {
  const { lang, m } = useI18n()
  const text = usePatternText()
  const cols = `repeat(${entries.length}, minmax(0, 1fr))`
  return (
    <div className="pattern-large" role="img" aria-label={text(entries, groups)}>
      <span className="pl-row-label">{m.vote.majority}</span>
      <div className="pl-cells" style={{ gridTemplateColumns: cols }}>
        {entries.map((e) => (
          <span key={e.code} className={e.side === 'in' ? 'pl-cell filled' : 'pl-cell'} style={e.side === 'in' ? { background: groupColor(e.code) } : undefined} />
        ))}
      </div>
      <span className="pl-mid-label" />
      <div className="pl-mid" style={{ gridTemplateColumns: cols }}>
        {entries.map((e) => (
          <span key={e.code} className="pl-bar-slot">
            {e.side === 'mid' && <span className="pl-bar" style={{ background: groupColor(e.code) }} />}
          </span>
        ))}
      </div>
      <span className="pl-row-label">{m.vote.minority}</span>
      <div className="pl-cells" style={{ gridTemplateColumns: cols }}>
        {entries.map((e) => (
          <span key={e.code} className={e.side === 'out' ? 'pl-cell filled' : 'pl-cell'} style={e.side === 'out' ? { background: groupColor(e.code) } : undefined} />
        ))}
      </div>
      <span />
      <div className="pl-labels" style={{ gridTemplateColumns: cols }}>
        {entries.map((e) => (
          <span key={e.code}>{pick(groups.find((g) => g.code === e.code)?.abbr, lang) || e.code}</span>
        ))}
      </div>
    </div>
  )
}

// Legende in einer Zeile: Spaltenfolge des Musters mit Farbe und Kürzel
export function PatternLegend({ groups, label }: { groups: Group[]; label: string }) {
  const { lang } = useI18n()
  return (
    <p className="pattern-legend">
      <span>{label}</span>
      {groups.map((g) => (
        <span key={g.code} className="legend-item">
          <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
          {pick(g.abbr, lang)}
        </span>
      ))}
    </p>
  )
}
