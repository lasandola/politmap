import type { Headline, PatternItem } from '../data/types'

// Startseite (Hub, Entscheid A54, 11.12.2026): Der Hero zeigt je Rat die zwei Muster der
// Schlagzeile der Legislatur (headline.first und second, ohne Schlagzeile die ersten Muster in der
// Rangfolge des Exports), Nationalrat vor Ständerat. Der Satz daneben nimmt den Anteil beider
// zusammen aus dem Export (headline.coverage, Regeln 0.12.0) und rechnet nichts nach. Fehlt das
// Feld (ältere Exporte) oder ist der Anteil null (unter minVotes), nennt der Satz die exportierten
// Anzahlen je Muster, ohne Summe. Mit nur einem Muster gilt dessen eigener Anteil aus dem Export.

export const HERO_PATTERNS = 2 // Muster pro Rat im Hero (A54: «zwei Muster»)

type Item = Pick<PatternItem, 'index' | 'count' | 'share'>
type Coverage = { count: number; share: number | null } | null

export interface HeroLead {
  k: number // gezeigte Muster
  share: number | null // Anteil aus dem Export, sonst null
  counts: number[] // Anzahl je gezeigtem Muster, aus dem Export
}

export function heroItems<T extends Item>(items: readonly T[], headline?: Pick<Headline, 'first' | 'second'> | null): T[] {
  if (headline) {
    const named = [headline.first, headline.second].flatMap((i) => {
      const it = i == null ? undefined : items.find((x) => x.index === i)
      return it ? [it] : []
    })
    if (named.length) return named
  }
  return items.slice(0, HERO_PATTERNS)
}

// coverage: headline.coverage nach lib/compat.ts (headlineCoverage), null wenn es fehlt
export function heroLead(items: readonly Item[], headline: Pick<Headline, 'first' | 'second'> | null | undefined, coverage: Coverage): HeroLead | null {
  const shown = heroItems(items, headline)
  if (!shown.length) return null
  const share = shown.length === 1 ? shown[0].share : (coverage?.share ?? null)
  return { k: shown.length, share, counts: shown.map((it) => it.count) }
}
