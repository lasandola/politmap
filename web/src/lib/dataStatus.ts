import type { SessionReport } from '../data/types'
import { type Messages, formatDay } from '../i18n'
import { type StandPoint, standPoint } from './standPoint'

// Legislatur- und Sachbereichsberichte haben keine Sitzungstage (Supervision AL2): dann nur Status
// und Ende des Zeitraums.
export interface StatusReport {
  status: SessionReport['status']
  source: Pick<SessionReport['source'], 'downloadedAt'>
  sittingDays?: string[]
  lastSittingDay?: string
  lastVoteAt?: string | null
}

// Stand mehrerer Räte je Rat («Stand Nationalrat 10. Dezember, Ständerat 9. Dezember»), nur noch für
// die Karten der Session-Stories; die Kapsel im Kopf zeigt einen einzigen Wert (standSummary)
export function standLine(dates: { council: string; date: string }[], m: Messages): string | null {
  if (!dates.length) return null
  if (dates.every((d) => d.date === dates[0].date)) return m.status.stand(dates[0].date)
  return m.status.standCouncils(dates.map((d) => m.status.inCouncil(d.council, d.date)))
}

// Datenstand je Rat für die Kapsel im Kopf (layout/StandCapsule.tsx) und die Beschreibung der Seite
export interface StandHead extends StatusReport {
  council: 'NR' | 'SR'
  end?: string
}

// Wortlaut eines Stands: absolut «Stand 15. Dezember, 13:15 Uhr» bzw. «Stand 2. Oktober 2026»;
// mit rel (nur im Browser nach dem Laden, layout/StandCapsule.tsx) «Stand heute, 13:15 Uhr»
export function standText(point: StandPoint, m: Messages, rel: 'today' | 'yesterday' | null = null): string {
  if (rel) return m.status.standRelative(rel, point.time)
  const day = formatDay(point.day, m, point.withYear)
  return m.status.stand(point.time ? m.status.standTime(day, point.time) : day)
}

// Ein Wert für alle Räte (Entscheid 16.12.2026, lib/standPoint.ts): «Vorläufig» mit dem jüngsten
// Zeitpunkt der letzten Abstimmung, «Abgeschlossen» mit dem letzten Sitzungstag samt Jahr. Immer
// absolut (Beschreibungen, Vorrendern). Ohne Abrufzeit (die steht im Fuss und auf der Seite Daten).
export function standSummary(heads: StandHead[], m: Messages): { provisional: boolean; line: string | null; point: StandPoint | null } {
  const { provisional, point } = standPoint(heads)
  return { provisional, point, line: point ? standText(point, m) : null }
}

// Beschreibung einer Seite mit vorläufigen Daten: «Satz. (Vorläufig, Stand 15. Dezember)», gleiches
// Muster wie beim Vorrendern (scripts/prerender-head.mjs, bilanzDescription)
export function withStand(text: string, heads: StandHead[], m: Messages): string {
  const s = standSummary(heads, m)
  if (!s.provisional) return text
  return `${text} (${[m.status.provisional, s.line].filter(Boolean).join(', ')})`
}
