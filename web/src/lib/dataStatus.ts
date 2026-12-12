import type { SessionReport } from '../data/types'
import { type Messages, formatDay } from '../i18n'
import { zurichDay } from './schedule'

// Legislatur- und Sachbereichsberichte haben keine Sitzungstage und keine Abstimmungsliste
// (Supervision AL2): dann nur Status und Abrufzeit.
export interface StatusReport {
  status: SessionReport['status']
  source: Pick<SessionReport['source'], 'downloadedAt'>
  sittingDays?: string[]
  lastSittingDay?: string
  votes?: { start: string }[]
}

// Bis wann die Daten einer vorläufigen Session reichen («10. Dezember»), sonst null. Abruf am letzten
// Sitzungstag: der Tag ist womöglich noch nicht zu Ende, darum die Zeit der letzten Abstimmung nennen
// (Supervision AL1). Ohne Abstimmungen (Kopfdatei, Session-Seite) nur der Tag; die Abrufzeit daneben
// zeigt, dass der Tag noch lief.
// Stand mehrerer Räte (Session-Seite): gleicher Stand nur einmal, sonst je Rat
export function standLine(dates: { council: string; date: string }[], m: Messages): string | null {
  if (!dates.length) return null
  if (dates.every((d) => d.date === dates[0].date)) return m.status.stand(dates[0].date)
  return m.status.standCouncils(dates.map((d) => m.status.inCouncil(d.council, d.date)))
}

export function standDate(report: StatusReport, m: Messages): string | null {
  const days = report.sittingDays ?? []
  const lastDay = report.lastSittingDay ?? days.at(-1)
  if (report.status !== 'provisional' || !days.length || !lastDay) return null
  const day = formatDay(lastDay, m)
  if (zurichDay(new Date(report.source.downloadedAt)) !== lastDay || !report.votes) return day
  const lastVote = report.votes.filter((v) => v.start.startsWith(lastDay)).map((v) => v.start).sort().at(-1)
  return lastVote ? m.status.standTime(day, lastVote.slice(11, 16)) : day
}
