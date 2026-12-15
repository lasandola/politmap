import type { ReactNode } from 'react'
import { formatFetched, useI18n } from '../i18n'
import { type StatusReport, standDate } from '../lib/dataStatus'
import { StatusIcon } from './StatusIcon'

// Datenstand oben auf der Seite: vorläufig oder abgeschlossen, bis wann die Daten reichen, wann sie
// abgerufen wurden (Methode, P8). Kurzform seit 12.12.2026 (kurz, mit Symbol):
// «◐ Vorläufig · Stand 10. Dezember · abgerufen 12.12.2026, 07:01». Der Fuss nennt zusätzlich Quelle
// und Regeln, die geplanten Abrufe nur die Seite Daten. compact (Abstimmungsseite): nur die Abrufzeit.
export function DataStatus({ report, compact = false }: { report: StatusReport; compact?: boolean }) {
  const { m } = useI18n()
  const { source } = report
  const time = <time dateTime={source.downloadedAt}>{formatFetched(source.downloadedAt)}</time>
  if (compact) {
    return <p className="data-status">{fetchedParts(m.status.fetchedStart, time)}</p>
  }

  const provisional = report.status === 'provisional'
  const date = standDate(report, m)

  return (
    <p className="data-status">
      <StatusBadge provisional={provisional} />{' '}
      <span>
        {date && (
          <>
            {m.status.stand(date)}
            <Sep />
          </>
        )}
        {fetchedParts(date ? m.status.fetched : m.status.fetchedStart, time)}
      </span>
    </p>
  )
}

// Trenner: sichtbar «·», vorgelesen als Komma (Pause zwischen Stand und Abrufzeit)
export function Sep() {
  return (
    <>
      <span className="visually-hidden">,</span>
      <span aria-hidden="true"> · </span>
    </>
  )
}

// Kapsel: abgeschlossen gefüllt (entschieden), vorläufig gestrichelt (unterwegs); nur die Gestalt
export function StatusBadge({ provisional }: { provisional: boolean }) {
  const { m } = useI18n()
  return (
    <span className={provisional ? 'badge status is-open' : 'badge status'}>
      <StatusIcon provisional={provisional} />
      {provisional ? m.status.provisional : m.status.final}
    </span>
  )
}

// «abgerufen 12.12.2026, 07:01» mit der Zeit als <time>, ohne Umbruch: Text vor und nach dem Platzhalter
export function fetchedParts(text: (time: string) => string, time: ReactNode) {
  const [before, after] = text('\u0000').split('\u0000')
  return (
    <span className="data-fetched">
      {before}
      {time}
      {after}
    </span>
  )
}
