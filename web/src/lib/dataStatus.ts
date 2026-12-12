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

// «Bis Sitzungstag …» einer vorläufigen Session, sonst null. Abruf am letzten Sitzungstag: der Tag ist
// womöglich noch nicht zu Ende, darum die Zeit der letzten Abstimmung nennen (Supervision AL1). Ohne
// Abstimmungen (Kopfdatei, Session-Seite) nur der Tag, ohne «bis».
export function untilText(report: StatusReport, m: Messages): string | null {
  const days = report.sittingDays ?? []
  const lastDay = report.lastSittingDay ?? days.at(-1)
  if (report.status !== 'provisional' || !days.length || !lastDay) return null
  const day = formatDay(lastDay, m)
  if (zurichDay(new Date(report.source.downloadedAt)) !== lastDay) return m.status.until(days.length, day)
  if (!report.votes) return m.status.onDay(days.length, day)
  const lastVote = report.votes.filter((v) => v.start.startsWith(lastDay)).map((v) => v.start).sort().at(-1)
  return lastVote ? m.status.untilTime(days.length, day, lastVote.slice(11, 16)) : m.status.until(days.length, day)
}
