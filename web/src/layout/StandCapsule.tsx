import { formatDay, useI18n } from '../i18n'
import { type StatusReport, standDate, standLine } from '../lib/dataStatus'
import { Sep } from './DataStatus'
import { StatusIcon } from './StatusIcon'

// Datenstand-Kapsel im Kopf einer Seite (Redesign Etappe 2, Tafeln DSStart, DSStartBeginn, DSSession):
// «Vorläufig · Stand 15. Dezember, 13:15 Uhr» bzw. «Abgeschlossen · Stand 2. Oktober 2026». Vorläufig der
// letzte Sitzungstag mit Daten, am Sitzungstag selbst mit der Zeit der letzten Abstimmung, sofern die
// Abstimmungen geladen sind (lib/dataStatus.ts). Räte mit verschiedenem Stand: beide genannt. Die
// Abrufzeit steht nicht hier, sondern im Fuss (Quellenzeile) und auf der Seite Daten.
export interface StandHead extends StatusReport {
  council: 'NR' | 'SR'
  end?: string
}

export function StandCapsule({ heads, className }: { heads: StandHead[]; className?: string }) {
  const { m } = useI18n()
  if (!heads.length) return null
  const provisional = heads.some((h) => h.status === 'provisional')
  const dates = heads.flatMap((h) => {
    if (provisional) {
      const d = h.status === 'provisional' ? standDate(h, m) : null
      return d ? [{ council: m.council[h.council], date: d }] : []
    }
    // Abgeschlossen: letzter Sitzungstag mit Jahr, ohne Sitzungstage das Ende der Session
    const day = h.lastSittingDay ?? h.sittingDays?.at(-1) ?? h.end
    return day ? [{ council: m.council[h.council], date: formatDay(day, m, true) }] : []
  })
  const line = standLine(dates, m)
  return (
    <p className={`stand-cap${className ? ` ${className}` : ''}`}>
      <StatusIcon provisional={provisional} />
      <span>
        <span className="stand-cap-status">{provisional ? m.status.provisional : m.status.final}</span>
        {line && (
          <>
            <Sep />
            <span className="stand-cap-line">{line}</span>
          </>
        )}
      </span>
    </p>
  )
}
