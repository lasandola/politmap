import { useRef } from 'react'
import type { Scale } from '../data/types'
import { useGlide } from '../lib/glide'
import { beforeValue } from '../lib/glideMemory'

// Massstab: graue Spur, darauf das Band der abgeschlossenen Sessionen (min bis max), der Punkt
// ist der Wert dieser Auswahl. max: rechtes Ende der Spur als Anteil (gleich für vergleichbare
// Zeilen). Rein dekorativ, der Text daneben sagt dasselbe. Ohne Massstab (scale null, z. B. erste
// Session einer Legislatur) weder Einordnung noch Band: dann zeichnet die Komponente nichts.
// glide (B2): Gedächtnis beim Wechsel der Session, z. B. «nr|g.s»; der Punkt gleitet vom vorigen
// Wert, der als hohle, blasse Vorher-Marke stehen bleibt. Nur bei Bändern derselben Grundlage.
export function ScaleBand({ value, scale, max = 1, glide }: { value: number; scale: Scale | null | undefined; max?: number; glide?: string | null }) {
  const ref = useRef<HTMLSpanElement>(null)
  const frac = (v: number) => Math.min(1, Math.max(0, v / max))
  const prev = useGlide(ref, {
    slot: scale && glide ? `band|${glide}|${scale.basis}` : null,
    values: { dot: [value] },
    offset: (el, from, to) => `translateX(${((frac(from[0]) - frac(to[0])) * (el.parentElement?.offsetWidth ?? 0)).toFixed(2)}px)`,
    geometry: max,
  })
  if (!scale) return null
  const x = (v: number) => `${frac(v) * 100}%`
  // Ausserhalb der Spur (alter Wert über ihrem Ende) keine Vorher-Marke: sie stünde am falschen Ort
  const was = beforeValue(prev, 'dot', value)
  const before = was != null && was <= max ? was : null
  return (
    <span className="scale-band" ref={ref} aria-hidden="true">
      <span className="sb-track" />
      <span className="sb-range" style={{ left: x(scale.min), width: `calc(${x(scale.max)} - ${x(scale.min)})` }} />
      {before != null && <span className="sb-dot sb-was" style={{ left: x(before) }} />}
      <span className="sb-dot" data-glide="dot" style={{ left: x(value) }} />
    </span>
  )
}
