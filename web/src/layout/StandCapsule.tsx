import { type ReactNode, useContext, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n } from '../i18n'
import { type StandHead, standSummary, standText } from '../lib/dataStatus'
import { zurichDay } from '../lib/schedule'
import { relativeDay } from '../lib/standPoint'
import { Sep } from './DataStatus'
import { StatusIcon } from './StatusIcon'
import { StandSlotContext } from './standSlot'

export type { StandHead }

// Statusleiste unter dem Kopf (Tafeln DS*, 16.12.2026): Die Seiten bestimmen den Datenstand, gezeigt
// wird er auf jeder Seite am selben Ort, als Glas-Kapsel unter der Kopf-Pille (App.tsx, .stand-bar).
// Die Seiten geben ihn wie bisher als <StandCapsule> ab; er erscheint über ein Portal in der Leiste.

export function InStandBar({ children }: { children: ReactNode }) {
  const slot = useContext(StandSlotContext)
  return slot ? createPortal(children, slot) : null
}

// Zürcher Kalendertag im Browser, erst nach dem Laden: Der erste Render und das Vorrendern (Playwright,
// navigator.webdriver) zeigen immer das absolute Datum, damit die gespeicherte Fassung ohne Browser-Uhr
// stimmt und Beschreibung und Kapsel gleich lauten. Wird die Seite wieder sichtbar (Tab über Nacht
// offen), neu bestimmen, damit «heute» nicht zu «gestern» veraltet.
function useBrowserToday(): string | null {
  const [today, setToday] = useState<string | null>(null)
  useEffect(() => {
    if (navigator.webdriver) return
    const update = () => setToday(zurichDay(new Date()))
    const onVisible = () => document.visibilityState === 'visible' && update()
    update()
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [])
  return today
}

// Datenstand-Kapsel im Kopf jeder Seite (docs/ui.md, Wortlaut, Entscheid 16.12.2026): ein Wert für alle
// Räte, nie getrennt nach Nationalrat und Ständerat. «Vorläufig · Stand 15. Dezember, 13:15 Uhr» (jüngste
// letzte Abstimmung der Räte, ohne lastVoteAt nur der Tag), im Browser «Stand heute, 13:15 Uhr» bzw.
// «gestern»; «Abgeschlossen · Stand 2. Oktober 2026». Abrufzeit und Stand je Rat stehen nur im Fuss und
// auf der Seite Daten. Das Vorrendern liest .stand-cap-status und .stand-cap-line für die Beschreibung
// vorläufiger Seiten (scripts/prerender.mjs).
export function StandCapsule({ heads, className }: { heads: StandHead[]; className?: string }) {
  const { m } = useI18n()
  const today = useBrowserToday()
  if (!heads.length) return null
  const { provisional, point, line } = standSummary(heads, m)
  const rel = provisional && point && today ? relativeDay(point.day, today) : null
  const shown = point && rel ? standText(point, m, rel) : line
  return (
    <InStandBar>
    <p className={`stand-cap${className ? ` ${className}` : ''}`}>
      <StatusIcon provisional={provisional} />
      <span>
        <span className="stand-cap-status">{provisional ? m.status.provisional : m.status.final}</span>
        {shown && (
          <>
            <Sep />
            <span className="stand-cap-line">
              {point ? <time dateTime={point.time ? `${point.day}T${point.time}` : point.day}>{shown}</time> : shown}
            </span>
          </>
        )}
      </span>
    </p>
    </InStandBar>
  )
}
