// Hervorheben und Verblassen (docs/ui.md, Abschnitt «Bewegung»): reine Rechnungen für die Staffel der
// Muster auf der Rat-Seite und das Rutschen eines Anteils an die Grundlinie der Säulen der Legislatur.
// Dauern stehen als Tokens in styles.css (gelesen in lib/motion.ts); hier nur Reihenfolge und Weg.

// Staffel gesamt höchstens so lang (docs/ui.md, Token --motion-stagger)
export const STAGGER_TOTAL = 400

// Verzögerung je Marke in Zeitfolge: die früheste zuerst, bei gleicher Zeit in der gegebenen Folge.
// Ein Schritt ist `step` lang, ausser die Staffel würde länger als `total`; dann rücken die Schritte
// enger zusammen. Marken ohne Zeit (null) leuchten nicht auf.
export function staggerDelays(times: (string | null)[], step: number, total = STAGGER_TOTAL): (number | null)[] {
  const order = times
    .map((t, i) => ({ t, i }))
    .filter((x): x is { t: string; i: number } => x.t != null)
    .sort((a, b) => (a.t < b.t ? -1 : a.t > b.t ? 1 : a.i - b.i))
  const gap = order.length > 1 ? Math.min(step, total / (order.length - 1)) : 0
  const out: (number | null)[] = times.map(() => null)
  order.forEach((x, rank) => (out[x.i] = rank * gap))
  return out
}

// Säule als Stapel von unten nach oben (Höhen in px, Lücke dazwischen): Weg je Teil, damit der Teil
// `pick` an der Grundlinie steht und die Teile darunter um seine Höhe nach oben rücken. Positiv heisst
// nach unten (translateY). Die Teile darüber bleiben stehen.
export function baselineShift(heights: number[], pick: number | null, gap: number): number[] {
  if (pick == null || pick < 0 || pick >= heights.length) return heights.map(() => 0)
  const below = heights.slice(0, pick).reduce((a, h) => a + h + gap, 0)
  return heights.map((_, j) => (j === pick ? below : j < pick ? -(heights[pick] + gap) : 0))
}
