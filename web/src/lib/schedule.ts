import type { SessionReport } from '../data/types'

// Kalendertag in Zürich, z. B. '2026-12-07'
export const zurichDay = (d: Date) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Zurich' }).format(d)

type ScheduleReport = Pick<SessionReport, 'status' | 'end' | 'updates'>

// Geplante Abrufe aus dem Export (config/schedule.yaml, Feld updates), nur solange eine der
// Sessionen läuft: vorläufig und heute in Zürich nicht nach dem letzten Tag (Supervision AL3).
// Sonst und bei älteren Exporten ohne Zeitplan leer. Geplant heisst geplant: ein Lauf kann
// ausfallen oder an der Prüfung scheitern, dann bleibt der letzte gute Stand.
export function plannedUpdates(reports: ScheduleReport[], today: string): string[] {
  const running = reports.find((r) => r.status === 'provisional' && today <= r.end && r.updates?.duringSession.length)
  return running?.updates?.duringSession ?? []
}
