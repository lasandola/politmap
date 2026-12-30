// Geometrie des Halbrunds, ohne Laufzeit-Abhängigkeiten: wird von der Website (über lib/seats.ts) und
// von den Node-Tests (scripts/nuggets.test.mjs) geladen.

export interface ArcPoint {
  x: number
  y: number
  a: number // Winkel, Pi = links, 0 = rechts
  r: number // relativer Radius der Reihe (innen 0.38, aussen 1)
}

// Klassisches Halbrund: Reihen mit gleichem Abstand, Sitze pro Reihe nach Bogenlänge,
// dann nach Winkel von links nach rechts vergeben
// fixedRows: feste Zahl Reihen (Darstellung, z. B. Ständerat in drei Reihen), sonst nach Sitzzahl
// inner: relativer Radius der innersten Reihe (grösser, wenn im hohlen Innern eine Zahl steht)
export function arcPoints(n: number, R: number, cx: number, cy: number, fixedRows?: number, inner = 0.38) {
  const rows = fixedRows ?? Math.max(2, Math.min(10, Math.round(Math.sqrt(n / 3.2))))
  const radii = Array.from({ length: rows }, (_, i) => inner + ((1 - inner) * i) / (rows - 1))
  const total = radii.reduce((a, b) => a + b, 0)
  const raw = radii.map((r) => (n * r) / total)
  const counts = raw.map(Math.floor)
  let left = n - counts.reduce((a, b) => a + b, 0)
  const byFrac = raw.map((v, i) => [v - Math.floor(v), i] as const).sort((a, b) => b[0] - a[0])
  for (const [, i] of byFrac) {
    if (left-- <= 0) break
    counts[i]++
  }
  const pts: ArcPoint[] = []
  radii.forEach((r, i) => {
    const k = counts[i]
    for (let j = 0; j < k; j++) {
      const a = k === 1 ? Math.PI / 2 : Math.PI - (Math.PI * j) / (k - 1)
      pts.push({ a, r, x: cx + R * r * Math.cos(a), y: cy - R * r * Math.sin(a) })
    }
  })
  pts.sort((p, q) => q.a - p.a || p.r - q.r)
  return { pts, pitch: (R * (1 - inner)) / (rows - 1) }
}
