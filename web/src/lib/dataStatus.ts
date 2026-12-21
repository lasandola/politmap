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

// Datenstand je Rat für die Kapsel im Kopf (layout/StandCapsule.tsx) und die Beschreibung der Seite
export interface StandHead extends StatusReport {
  council: 'NR' | 'SR'
  end?: string
  // Session, aus deren Kopfdatei lastVoteAt stammt (z. B. 'nr-5216'): Ziel der Abfrage auf neue Daten
  // (lib/standUpdate.ts). Ohne id keine Abfrage.
  id?: string
}

// Wortlaut eines Stands: absolut «Stand 15. Dezember, 13:15 Uhr» bzw. «Stand 2. Oktober 2026»;
// mit rel (nur im Browser nach dem Laden, layout/StandCapsule.tsx) «Stand heute, 13:15 Uhr»
export function standText(point: StandPoint, m: Messages, rel: 'today' | 'yesterday' | null = null): string {
  if (rel) return m.status.standRelative(rel, point.time)
  const day = formatDay(point.day, m, point.withYear)
  return m.status.stand(point.time ? m.status.standTime(day, point.time) : day)
}

// Ein Wert für alle Räte (Entscheid 16.12.2026, lib/standPoint.ts): «Daten vorläufig» mit dem jüngsten
// Zeitpunkt der letzten Abstimmung, «Daten vollständig» mit dem letzten Sitzungstag samt Jahr. Immer
// absolut (Beschreibungen, Vorrendern). Ohne Abrufzeit (die steht im Fuss und auf der Seite Daten).
// withYear: auch vorläufig mit Jahr (Zitat und Einbettung, die ohne die Seite weitergereicht werden)
export function standSummary(heads: StandHead[], m: Messages, withYear = false): { provisional: boolean; line: string | null; point: StandPoint | null } {
  const { provisional, point } = standPoint(heads)
  return { provisional, point, line: point ? standText(withYear ? { ...point, withYear: true } : point, m) : null }
}

// Beschreibung einer Seite mit vorläufigen Daten: «Satz. (Daten vorläufig, Stand 15. Dezember)», gleiches
// Muster wie beim Vorrendern (scripts/prerender-head.mjs, bilanzDescription)
export function withStand(text: string, heads: StandHead[], m: Messages): string {
  const s = standSummary(heads, m)
  if (!s.provisional) return text
  return `${text} (${[m.status.dataProvisional, s.line].filter(Boolean).join(', ')})`
}
