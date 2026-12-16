// Aufbau der Reise durch beide Räte (B5, docs/ui.md «Bewegung»): einmal beim ersten Sichtbarwerden
// zeichnet sich die Linie Runde für Runde, Knoten und Kästchen erscheinen an ihrem Halt. Hier nur
// reine Rechnungen: ob aufgebaut wird und wann (Anteil 0 bis 1 der gesamten Dauer --motion-build).

export interface Box {
  top: number
  bottom: number
  width: number
  height: number
}

// Aufbau nur, wenn Bewegung erlaubt ist und die Grafik beim Laden nicht im Bild lag (verborgen, also
// ohne Breite, zählt als nicht im Bild). Die Höhe zählt nicht: Beim ersten Messen ist die Grafik
// noch leer. Sonst steht sofort das Endbild.
export function shouldBuild(o: { reduced: boolean; automated: boolean; box: Box; viewHeight: number }): boolean {
  if (o.reduced || o.automated) return false
  const b = o.box
  const onScreen = b.width > 0 && b.bottom >= 0 && b.top < o.viewHeight
  return !onScreen
}

// Zeitpunkt einer Stelle der Zeitachse (Runde u, 0 bis last) als Anteil der Dauer
export function at(u: number, last: number): number {
  return last > 0 ? Math.min(1, Math.max(0, u / last)) : 0
}

type Pt = { x: number; y: number }

// Länge eines Stücks der Linie wie routePath (lib/reise.ts): waagrecht gerade, sonst eine Kurve mit
// den Stützpunkten auf halber Strecke; die Kurve genähert über Stützstellen
function pieceLength(q: Pt, p: Pt): number {
  if (q.y === p.y) return Math.abs(p.x - q.x)
  const mx = (q.x + p.x) / 2
  const c = [q, { x: mx, y: q.y }, { x: mx, y: p.y }, p]
  let len = 0
  let prev = q
  const N = 24
  for (let i = 1; i <= N; i++) {
    const t = i / N
    const s = 1 - t
    const pt = {
      x: s * s * s * c[0].x + 3 * s * s * t * c[1].x + 3 * s * t * t * c[2].x + t * t * t * c[3].x,
      y: s * s * s * c[0].y + 3 * s * s * t * c[1].y + 3 * s * t * t * c[2].y + t * t * t * c[3].y,
    }
    len += Math.hypot(pt.x - prev.x, pt.y - prev.y)
    prev = pt
  }
  return len
}

// Haltepunkte der gezeichneten Linie (pathLength 1): je Knoten Zeitpunkt f und stroke-dashoffset.
// Zwischen zwei Knoten wächst die Linie linear in der Zeit ihrer Runden.
export function routeStops(pts: Pt[], rounds: number[], last: number): { f: number; offset: number }[] {
  if (pts.length < 2 || pts.length !== rounds.length) return []
  const lens = pts.slice(1).map((p, i) => pieceLength(pts[i], p))
  const total = lens.reduce((a, b) => a + b, 0)
  if (total <= 0) return []
  let done = 0
  return pts.map((_, i) => {
    if (i > 0) done += lens[i - 1]
    return { f: at(rounds[i], last), offset: Number((1 - done / total).toFixed(4)) }
  })
}
