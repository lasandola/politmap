import { useI18n } from '../i18n'
import { type StandHead, standSummary } from '../lib/dataStatus'
import { Sep } from './DataStatus'
import { StatusIcon } from './StatusIcon'

export type { StandHead }

// Datenstand-Kapsel im Kopf jeder Seite (docs/ui.md, Wortlaut): «Vorläufig · Stand 15. Dezember,
// 13:15 Uhr» bzw. «Abgeschlossen · Stand 2. Oktober 2026». Vorläufig der letzte Sitzungstag mit Daten,
// am Sitzungstag selbst mit der Zeit der letzten Abstimmung, sofern die Abstimmungen geladen sind
// (lib/dataStatus.ts). Räte mit verschiedenem Stand: beide genannt. Die Abrufzeit steht nicht hier,
// sondern im Fuss (Quellenzeile) und auf der Seite Daten. Das Vorrendern liest .stand-cap-status und
// .stand-cap-line für die Beschreibung vorläufiger Seiten (scripts/prerender.mjs).
export function StandCapsule({ heads, className }: { heads: StandHead[]; className?: string }) {
  const { m } = useI18n()
  if (!heads.length) return null
  const { provisional, line } = standSummary(heads, m)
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
