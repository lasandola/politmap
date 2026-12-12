import type { ScopeIndex } from '../data/types'
import { useI18n } from '../i18n'
import { type CouncilSlug, navigate, reportPath, splitSessionId } from '../lib/route'
import { legislatureCalendar, legislatureOf, sessionTitle, slotOf } from '../lib/sessions'

export type IndexedSession = ScopeIndex['legislatures'][number]['sessions'][number]

interface Props {
  sessions: IndexedSession[] // ausgewertete Sessionen dieses Rats
  selectedId: string
  width: number
  // Ziel eines Felds: Bilanz (Standard) oder dieselbe Seite einer anderen Session, z. B. die Abstimmungsliste
  pathFor?: (council: CouncilSlug, scope: string) => string
}

// Zeitleiste: Legislaturen als Bänder, ordentliche Sessionen als Felder.
// Ausgewertete Sessionen sind wählbar, die übrigen gestrichelt.
export function Timeline({ sessions, selectedId, width, pathFor }: Props) {
  const { lang, m } = useI18n()
  // Legislatur gewählt (selectedId wie nr-leg52): keine Session hervorgehoben, keine zusätzliche Legislatur
  const legs = [...new Set([...sessions.map((s) => s.legislature), legislatureOf(selectedId)])].filter(Number.isFinite).sort()
  const cals = legs.map((n) => ({ n, ...legislatureCalendar(n) }))
  const total = cals.reduce((s, c) => s + c.slots.length, 0)
  const W = Math.max(240, width)
  const pitch = W / total
  const cell = Math.max(6, pitch - 3)
  const y0 = 30
  const H = 72
  const starts = cals.map((_, i) => cals.slice(0, i).reduce((s, c) => s + c.slots.length, 0))

  return (
    <svg className="timeline" viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="group" aria-label={m.scope.timeline}>
      {cals.map((cal, ci) => {
        const start = starts[ci]
        const x0 = start * pitch
        const x1 = (start + cal.slots.length - 1) * pitch + cell
        return (
          <g key={cal.n}>
            <rect x={x0} y={14} width={x1 - x0} height={6} rx={3} style={{ fill: 'var(--one)' }} />
            <text x={x0} y={9} style={{ font: '600 11.5px var(--sans)', fill: 'var(--ink)' }}>
              {m.scope.legislatureLabel(cal.n, cal.years)}
            </text>
            {cal.slots.map((slot, i) => {
              const x = (start + i) * pitch
              const s = sessions.find((x) => {
                const sl = slotOf(x)
                return sl && sl.season === slot.season && sl.year === slot.year && x.legislature === cal.n
              })
              const label = m.season[slot.season](slot.year)
              const yearLabel =
                slot.season === 'spring' ? (
                  <text x={x} y={y0 + 36} style={{ font: '400 11px var(--sans)', fill: 'var(--sec)' }}>
                    {slot.year}
                  </text>
                ) : null
              if (!s) {
                return (
                  <g key={i}>
                    <rect
                      className="cell"
                      x={x + 0.5}
                      y={y0 + 0.5}
                      width={cell - 1}
                      height={17}
                      rx={2}
                      style={{ fill: 'none', stroke: 'var(--muted-line)', strokeWidth: 1, strokeDasharray: '2 2' }}
                    >
                      <title>{`${label}${m.punct.colon}${m.scope.notEvaluated}`}</title>
                    </rect>
                    {yearLabel}
                  </g>
                )
              }
              const selected = s.id === selectedId
              const { council, scope } = splitSessionId(s.id)
              const href = pathFor ? pathFor(council, scope) : reportPath(lang, council, scope)
              return (
                <g key={i}>
                  <a
                    href={href}
                    aria-label={sessionTitle(s, lang, m)}
                    aria-current={selected ? 'page' : undefined}
                    onClick={(e) => {
                      e.preventDefault()
                      navigate(href)
                    }}
                  >
                    <rect
                      className="cell"
                      x={selected ? x : x + 0.5}
                      y={selected ? y0 : y0 + 0.5}
                      width={selected ? cell : cell - 1}
                      height={selected ? 18 : 17}
                      rx={2}
                      style={
                        selected
                          ? { fill: 'var(--ink)' }
                          : { fill: 'var(--surface)', stroke: 'var(--sec)', strokeWidth: 1 }
                      }
                    />
                    {selected && <circle cx={x + cell / 2} cy={y0 + 9} r={2.2} style={{ fill: 'var(--bg)' }} />}
                    <title>{sessionTitle(s, lang, m)}</title>
                  </a>
                  {yearLabel}
                </g>
              )
            })}
          </g>
        )
      })}
    </svg>
  )
}
