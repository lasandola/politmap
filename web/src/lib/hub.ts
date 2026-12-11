import type { PatternItem } from '../data/types'

// Startseite (Hub, Entscheid A54, 11.12.2026): Der Hero zeigt je Rat die ersten Muster der
// Legislatur in der Rangfolge des Exports, Nationalrat vor Ständerat. Die Zahl im Satz daneben
// fasst genau diese Muster zusammen: Summe ihrer Anzahlen aus dem Index (gezählte Abstimmungen
// mit genau dieser Mehrheit, ohne Überschneidung, weil jede Abstimmung höchstens ein Muster hat),
// Anteil an den gezählten Abstimmungen der Legislatur, auf die Stellen des Exports gerundet.
// Hat ein gezeigtes Muster keinen Anteil (unter minVotes), gibt es auch keinen Anteil der Summe.

export const HERO_PATTERNS = 2 // Muster pro Rat im Hero (A54: «zwei Muster»)

type Item = Pick<PatternItem, 'count' | 'share'>

export interface HeroLead {
  k: number // gezeigte Muster
  count: number
  share: number | null
}

export function heroItems<T extends Item>(items: readonly T[]): T[] {
  return items.slice(0, HERO_PATTERNS)
}

export function heroLead(items: readonly Item[], counted: number): HeroLead | null {
  const shown = heroItems(items)
  if (!shown.length || !counted) return null
  const count = shown.reduce((a, it) => a + it.count, 0)
  const share = shown.every((it) => it.share != null) ? Math.round((count / counted) * 10_000) / 10_000 : null
  return { k: shown.length, count, share }
}
