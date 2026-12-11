import type { Scale } from '../data/types'

// Massstab: graue Spur, darauf das Band der abgeschlossenen Sessionen (min bis max), der Punkt
// ist der Wert dieser Auswahl. max: rechtes Ende der Spur als Anteil (gleich für vergleichbare
// Zeilen). Rein dekorativ, der Text daneben sagt dasselbe. Ohne Massstab (scale null, z. B. erste
// Session einer Legislatur) weder Einordnung noch Band: dann zeichnet die Komponente nichts.
export function ScaleBand({ value, scale, max = 1 }: { value: number; scale: Scale | null | undefined; max?: number }) {
  if (!scale) return null
  const x = (v: number) => `${Math.min(100, Math.max(0, (v / max) * 100))}%`
  return (
    <span className="scale-band" aria-hidden="true">
      <span className="sb-track" />
      <span className="sb-range" style={{ left: x(scale.min), width: `calc(${x(scale.max)} - ${x(scale.min)})` }} />
      <span className="sb-dot" style={{ left: x(value) }} />
    </span>
  )
}
