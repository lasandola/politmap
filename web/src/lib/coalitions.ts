import type { SessionReport } from '../data/types'

export type Coalition = SessionReport['coalitions'][number]

// Höchstens so viele Mehrheiten zeigt die Zeilenansicht zuerst, der Rest ist eine Zeile «weitere»
export const FIRST_ROWS = 5

// Schlüssel einer Mehrheit, unabhängig von der Reihenfolge im Export
export const coalitionKey = (c: Coalition) => [c.majority, c.minority, c.split].map((s) => [...s].sort().join(',')).join('|')

// Nach Häufigkeit, bei Gleichstand nach Schlüssel, damit die Folge fest ist. Sortiert werden
// Mehrheiten, nie Fraktionen.
export function byFrequency(coalitions: Coalition[]): Coalition[] {
  return [...coalitions].sort((a, b) => b.count - a.count || coalitionKey(a).localeCompare(coalitionKey(b)))
}

// Wie viele Zeilen zuerst: höchstens FIRST_ROWS, gleich häufige Mehrheiten werden nie getrennt.
// Liegt schon die erste Zeile im Gleichstand über die Grenze, zeigt die Ansicht alle.
export function firstRows(sorted: Coalition[], limit = FIRST_ROWS): number {
  if (sorted.length <= limit) return sorted.length
  let n = limit
  while (n > 0 && sorted[n - 1].count === sorted[n].count) n--
  return n > 0 ? n : sorted.length
}
