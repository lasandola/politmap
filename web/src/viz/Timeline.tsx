import { useLayoutEffect, useRef } from 'react'
import type { ScopeIndex } from '../data/types'
import { useI18n } from '../i18n'
import { motionAllowed, motionEase, motionMs } from '../lib/motion'
import { giveHandoff, takeHandoff } from '../lib/timelineHandoff'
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
  const legsKey = legs.join(',')
  // Feld der gewählten Session über alle Legislaturen (null: Legislatur gewählt oder nicht ausgewertet)
  const selSlot = (() => {
    const s = sessions.find((x) => x.id === selectedId)
    const sl = s ? slotOf(s) : null
    if (!s || !sl) return null
    const ci = cals.findIndex((c) => c.n === s.legislature)
    const i = ci >= 0 ? cals[ci].slots.findIndex((x) => x.season === sl.season && x.year === sl.year) : -1
    return i >= 0 ? starts[ci] + i : null
  })()

  // Der Rahmen der gewählten Session ist ein eigenes, stabiles Element über den Feldern. Wechselt die
  // Session, gleitet er vom alten Feld zum neuen (transform, --motion-data, --ease-move); ein neuer
  // Wechsel startet vom aktuellen Stand. Bei reduzierter Bewegung und automatisiert steht er sofort.
  // Kam die Seite per Tastatur aus der Zeitleiste, bekommt das Feld der neuen Session den Fokus immer
  // zurück, auch ohne Gleiten.
  const svgRef = useRef<SVGSVGElement>(null)
  const selRef = useRef<SVGGElement>(null)
  const last = useRef<{ slot: number | null; pitch: number } | undefined>(undefined)
  useLayoutEffect(() => {
    const before = last.current
    last.current = { slot: selSlot, pitch }
    const el = selRef.current
    if (!el || selSlot == null) return
    let from: number | null = null
    if (!before) {
      const h = takeHandoff(legsKey)
      if (h?.focus) svgRef.current?.querySelector<SVGAElement>('a[aria-current]')?.focus({ preventScroll: true })
      from = h?.slot ?? null
    } else from = before.slot
    if (!motionAllowed()) return
    const running = el.getAnimations()
    // Nur die Breite änderte sich (erstes Messen nach dem Aufbau): ein laufendes Gleiten behält seinen
    // Stand in Feldern und läuft zu Ende
    if (before && before.slot === selSlot) {
      if (before.pitch === pitch || !running.length) return
      const a = running[0]
      const left = Math.max(0, Number(a.effect?.getTiming().duration ?? 0) - Number(a.currentTime ?? 0))
      const dx = (new DOMMatrix(getComputedStyle(el).transform).e * pitch) / before.pitch
      for (const x of running) x.cancel()
      el.animate([{ transform: `translateX(${dx}px)` }, { transform: 'translateX(0px)' }], { duration: left, easing: motionEase('--ease-move') })
      return
    }
    if (from == null || from === selSlot) return
    // Ein neuer Wechsel startet vom aktuellen Stand
    let dx = (from - selSlot) * pitch
    if (running.length) {
      dx += new DOMMatrix(getComputedStyle(el).transform).e
      for (const a of running) a.cancel()
    }
    el.animate([{ transform: `translateX(${dx}px)` }, { transform: 'translateX(0px)' }], {
      duration: motionMs('--motion-data'),
      easing: motionEase('--ease-move'),
    })
  }, [selSlot, pitch, legsKey])
  const selX = selSlot != null ? selSlot * pitch : null

  return (
    <svg ref={svgRef} className="timeline" viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="group" aria-label={m.scope.timeline}>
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
                      giveHandoff({ path: new URL(href, location.href).pathname, legs: legsKey, slot: selSlot, focus: e.currentTarget.matches(':focus-visible') })
                      navigate(href)
                    }}
                  >
                    {/* Gewählt: darüber liegt der Rahmen mit dem Fokusring (unten) */}
                    <rect
                      className="cell"
                      x={x + 0.5}
                      y={y0 + 0.5}
                      width={cell - 1}
                      height={17}
                      rx={2}
                      style={{ fill: 'var(--surface)', stroke: 'var(--sec)', strokeWidth: 1 }}
                    />
                    <title>{sessionTitle(s, lang, m)}</title>
                  </a>
                  {yearLabel}
                </g>
              )
            })}
          </g>
        )
      })}
      {selX != null && (
        <g ref={selRef} className="tl-sel" aria-hidden="true" pointerEvents="none">
          <rect x={selX} y={y0} width={cell} height={18} rx={2} style={{ fill: 'var(--ink)' }} />
          <circle cx={selX + cell / 2} cy={y0 + 9} r={2.2} style={{ fill: 'var(--bg)' }} />
          {/* Fokusring des gewählten Felds: liegt mit Abstand um den Rahmen, sichtbar nur mit Fokus (styles.css) */}
          <rect className="tl-ring" x={selX - 2.5} y={y0 - 2.5} width={cell + 5} height={23} rx={4} />
        </g>
      )}
    </svg>
  )
}
