import type { ScopeIndex } from '../data/types'

// Ziele des Rats-Umschalters und Auswahl der Fraktionsseite (layout/CouncilSwitch.tsx,
// layout/PeriodPicker.tsx): reine Auswahl aus dem Index eines Rats, ohne React, geprüft in
// scripts/councilTarget.test.mjs.

// report und group gehören zur Bilanz, votes und workshop nicht
export type CouncilPage = 'report' | 'group' | 'votes' | 'workshop'

type Leg = Pick<ScopeIndex['legislatures'][number], 'number' | 'id' | 'patterns'> & { sessions: { id: string; start: string }[] }
export type CouncilIndex = { council: 'nr' | 'sr'; legislatures: Leg[] }

export const isLegScope = (scope: string) => /^leg\d{2}$/.test(scope)

// Gibt es die Fraktion (Code klein, z. B. m-e) in dieser Legislatur? Jedes Muster nennt alle Fraktionen
// des Rats (majority und others). Ohne Muster (ältere Exporte) ist es nicht bekannt: dann ja, die
// Fraktionsseite sagt im Ausnahmefall selbst, dass es sie nicht gibt.
function legHasGroup(leg: Leg, code: string): boolean {
  if (!leg.id) return false // Die Fraktionsseite braucht die Auswertung der Legislatur
  const item = leg.patterns?.items[0]
  return !item || [...item.majority, ...item.others].some((g) => g.toLowerCase() === code)
}

// Führt der Zeitraum-Wähler der Fraktionsseite in diese Legislatur? Bis der Index da ist: ja
export function groupInLegislature(index: CouncilIndex | null | undefined, legislature: number, code: string): boolean {
  const leg = index?.legislatures.find((l) => l.number === legislature)
  return !leg || legHasGroup(leg, code)
}

// Zeitraum, zu dem der Umschalter in einem anderen Rat führt; null: nicht wählbar.
// Bilanz (report, group): nur dieselbe Session oder Legislatur, nie still eine andere (Sondersessionen
// hat oft nur ein Rat). Abstimmungen und Werkstatt: sonst die neuste dieses Rats.
export function councilTarget(index: CouncilIndex | null | undefined, scope: string, page: CouncilPage, group = ''): string | null {
  if (!index) return null
  const exact = page === 'report' || page === 'group'
  if (isLegScope(scope)) {
    // Alle Seiten ausser den Abstimmungen brauchen die Auswertung der Legislatur, jene nur Sessionen darin
    const legs = index.legislatures.filter((l) => (page === 'votes' ? l.sessions.length > 0 : page === 'group' ? legHasGroup(l, group) : !!l.id))
    if (legs.some((l) => `leg${l.number}` === scope)) return scope
    return exact || !legs.length ? null : `leg${Math.max(...legs.map((l) => l.number))}`
  }
  const legs = page === 'group' ? index.legislatures.filter((l) => legHasGroup(l, group)) : index.legislatures
  const sessions = legs.flatMap((l) => l.sessions)
  if (sessions.some((s) => s.id === `${index.council}-${scope}`)) return scope
  if (exact || !sessions.length) return null
  return sessions.reduce((a, b) => (b.start >= a.start ? b : a)).id.split('-')[1]
}
