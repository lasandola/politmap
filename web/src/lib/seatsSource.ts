import type { SessionReport } from '../data/types'

// Herkunft der Sitze einer Session (docs/methode.md, Abschnitt Achse): Wird die Session mit ihrer
// Legislatur gerechnet, stammen Sitze und Fraktionen aus der letzten Abstimmung der letzten Session
// der Legislatur, dem letzten Eintrag in axisSessions. Gibt diese Session zurück, wenn sie nicht die
// gezeigte ist, sonst null; dann steht bei den Sitzen «Sitze: Stand ‹Session›» (PLAN M2.3).
export function seatsSourceOf(report: Pick<SessionReport, 'id' | 'axisBasis' | 'axisSessions'>): string | null {
  if (report.axisBasis === report.id) return null
  const last = report.axisSessions?.at(-1)
  return last && last !== report.id ? last : null
}
