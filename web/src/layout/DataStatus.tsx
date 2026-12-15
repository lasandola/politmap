import type { ReactNode } from 'react'
import { useI18n } from '../i18n'
import { StatusIcon } from './StatusIcon'

// Teile des Datenstands. Im Kopf der Seiten steht er als Kapsel (StandCapsule.tsx); die Abrufzeit
// steht im Fuss und auf der Seite Daten.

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
