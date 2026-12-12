import { formatDateTime, useI18n } from '../i18n'
import { type StatusReport, untilText } from '../lib/dataStatus'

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
  const until = untilText(report, m)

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
