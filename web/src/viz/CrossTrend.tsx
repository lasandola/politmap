import { useRef } from 'react'
import type { PatternSessionPoint } from '../data/types'
import { pct, useI18n } from '../i18n'
import { useGlide } from '../lib/glide'
import { splitSessionId } from '../lib/route'

const H = 150

interface Props {
  perSession: PatternSessionPoint[]
  value: number | null // Anteil lagerübergreifend über die Legislatur
  titleOf: (sessionId: string) => string
  axisOf: (sessionId: string) => string
}

// Lagerübergreifend pro Session: ein Balken pro Session auf fester Skala 0 bis 100 %, gestrichelte
// Linie beim Wert der Legislatur. Unter der Mindestzahl kein Balken. Werte aus perSession.
export function CrossTrend({ perSession, value, titleOf, axisOf }: Props) {
  const { m } = useI18n()
  const n = perSession.length
  const first = perSession[0]
  const last = perSession.at(-1)
  // Bewegung beim Ratswechsel (B1): der Balken derselben Session wächst oder schrumpft von der
  // Grundlinie aus zum Wert des anderen Rats, die Linie der Legislatur gleitet; neue Balken blenden ein
  const ref = useRef<HTMLDivElement>(null)
  const height = (v: number) => Math.max(1, v * H)
  const values: Record<string, number[]> = {}
  for (const p of perSession) if (!p.belowMinimum && p.crossCamp.share != null) values[`s:${splitSessionId(p.sessionId).scope}`] = [p.crossCamp.share]
  if (value != null) values.leg = [value]
  useGlide(ref, {
    slot: 'cross-trend',
    values,
    offset: (el, from, to) =>
      el.getAttribute('data-glide') === 'leg' ? `translateY(${((to[0] - from[0]) * H).toFixed(2)}px)` : `scaleY(${(height(from[0]) / height(to[0])).toFixed(4)})`,
    enter: true,
  })
  return (
    <div className="ctrend" ref={ref}>
      <div className="ctrend-plot">
        <span className="ctrend-tick top" aria-hidden="true">
          100 %
        </span>
        <span className="ctrend-tick mid" aria-hidden="true">
          50 %
        </span>
        <svg viewBox={`0 0 ${n * 10} ${H}`} preserveAspectRatio="none" role="img" aria-label={m.home.barsAria(n)}>
          <line className="ctrend-grid" x1={0} x2={n * 10} y1={H / 2} y2={H / 2} vectorEffect="non-scaling-stroke" />
          {perSession.map((p, j) => {
            const share = p.crossCamp.share
            const title = m.legislature.barTitle(titleOf(p.sessionId), share != null && !p.belowMinimum ? pct(share) : null, p.crossCamp.count, p.counted, p.status === 'provisional')
            if (p.belowMinimum || share == null)
              return (
                <rect key={p.sessionId} className="ptrend-empty" x={j * 10 + 1.5} y={H - 12} width={7} height={11} vectorEffect="non-scaling-stroke">
                  <title>{title}</title>
                </rect>
              )
            const h = Math.max(1, share * H)
            return (
              <rect key={p.sessionId} data-glide={`s:${splitSessionId(p.sessionId).scope}`} className={j === n - 1 ? 'ptrend-bar last' : 'ptrend-bar'} x={j * 10 + 1.5} y={H - h} width={7} height={h}>
                <title>{title}</title>
              </rect>
            )
          })}
          {value != null && <line data-glide="leg" className="ctrend-leg" x1={0} x2={n * 10} y1={H - value * H} y2={H - value * H} vectorEffect="non-scaling-stroke" />}
        </svg>
      </div>
      {first && last && (
        <p className="ptrend-axis" aria-hidden="true">
          <span>{axisOf(first.sessionId)}</span>
          <span>{axisOf(last.sessionId)}</span>
        </p>
      )}
    </div>
  )
}
