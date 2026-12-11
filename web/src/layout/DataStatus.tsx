import type { SessionReport } from '../data/types'
import { formatDateTime, formatDay, useI18n } from '../i18n'
import { zurichDay } from '../lib/schedule'

// Legislatur- und Sachbereichsberichte haben keine Sitzungstage und keine Abstimmungsliste
// (Supervision AL2): dann nur Status und Abrufzeit.
interface StatusReport {
  status: SessionReport['status']
  source: Pick<SessionReport['source'], 'downloadedAt'>
  sittingDays?: string[]
  lastSittingDay?: string
  votes?: { start: string }[]
}

// Datenstand oben auf der Seite (7.12.2026): vorläufig oder abgeschlossen, bis zu welchem
// Sitzungstag, wann die Daten abgerufen wurden. Der Fuss nennt zusätzlich Quelle und Regeln.
// Die geplanten Abrufe nennt nur die Seite Daten (10.12.2026). compact (Abstimmungsseite):
// nur die Abrufzeit.
export function DataStatus({ report, compact = false }: { report: StatusReport; compact?: boolean }) {
  const { m } = useI18n()
  const { source } = report
  const fetched = <time dateTime={source.downloadedAt}>{formatDateTime(source.downloadedAt, m)}</time>
  if (compact) {
    return (
      <p className="data-status">
        {m.status.asOf} {fetched}
      </p>
    )
  }

  const provisional = report.status === 'provisional'
  const days = report.sittingDays ?? []
  const lastDay = report.lastSittingDay ?? days.at(-1)
  // Abruf am letzten Sitzungstag: der Tag ist womöglich noch nicht zu Ende, darum die Zeit der
  // letzten Abstimmung nennen (Supervision AL1)
  let until: string | null = null
  if (provisional && days.length && lastDay) {
    const sameDay = zurichDay(new Date(source.downloadedAt)) === lastDay
    const lastVote = sameDay ? (report.votes ?? []).filter((v) => v.start.startsWith(lastDay)).map((v) => v.start).sort().at(-1) : undefined
    until = lastVote
      ? m.status.untilTime(days.length, formatDay(lastDay, m), lastVote.slice(11, 16))
      : m.status.until(days.length, formatDay(lastDay, m))
  }

  return (
    <p className="data-status">
      <span className="badge status">{provisional ? m.status.provisional : m.status.final}</span>
      <span>
        {until && (
          <>
            {until}
            <span aria-hidden="true"> · </span>
          </>
        )}
        {m.status.asOf} {fetched}
      </span>
    </p>
  )
}
