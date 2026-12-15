import type { Headline, PatternItem } from '../data/types'
import { deckSlides } from './deck.ts'

// Was der Hero der Startseite je Rat zeigt (Redesign Etappe 2, Tafeln DSStart und DSStartBeginn). Reine
// Auswahl ohne React, geprüft in scripts/heroScope.test.mjs. Die Seite rechnet nichts nach.
//
// Regel: Ein Rat zeigt die laufende bzw. zuletzt zu Ende gegangene Session, sobald dieser Rat darin
// mindestens so viele gezählte Abstimmungen hat wie die Mindestzahl des Exports (minVotes, aus
// filter.min_counted_votes in config/rules.yaml), und noch bis SESSION_AFTER_END_DAYS Tage nach dem
// Ende der Session. Sonst zeigt er die Legislatur. Fehlen Muster der Legislatur (ältere Exporte), bleibt
// er bei der Session.

// Darstellungsfrist, keine Rechenregel: so viele Tage nach dem Ende der Session zeigt der Hero noch die
// Session (zwei Wochen, Vorgabe Redesign 15.12.2026). Steht nicht in config/, weil sie keine Kennzahl ändert.
export const SESSION_AFTER_END_DAYS = 14

type Item = Omit<PatternItem, 'scale'>

export interface HeroHead {
  end: string // JJJJ-MM-TT
  minVotes: number
  totals: { counted: number }
}

export type HeroScope = 'session' | 'legislature'

// Tag plus n Tage (JJJJ-MM-TT), ohne Zeitzone: gerechnet auf Mittag UTC
export function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

export function heroScope(head: HeroHead | null, today: string, legislatureReady: boolean): HeroScope {
  if (!head) return 'legislature'
  if (!legislatureReady) return 'session'
  const enough = head.totals.counted >= head.minVotes
  const fresh = today <= addDays(head.end, SESSION_AFTER_END_DAYS)
  return enough && fresh ? 'session' : 'legislature'
}

// Die zwei häufigsten Mehrheiten als Folien, in der Folge der Bilanz (lib/deck.ts): das häufigste
// Muster, dann das zweite; bei Gleichstand auf Platz 1 die ersten zwei gleichauf, bei Gleichstand auf
// Platz 2 nur eine Folie.
export function heroItems<T extends Item>(counted: number, headline: Headline | null | undefined, items: T[], otherMaxCount: number | undefined): T[] {
  return deckSlides({ counted, headline, items, otherMaxCount, hasCross: false })
    .flatMap((s) => (s.kind === 'pattern' ? [s.item] : []))
    .slice(0, 2)
}
