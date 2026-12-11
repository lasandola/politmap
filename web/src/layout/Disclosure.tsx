import type { ReactNode } from 'react'
import { useI18n } from '../i18n'

interface Props {
  id: string
  label: string // Thema des Abschnitts, klein
  finding: string // Befund in einem Satz, sichtbar auch zugeklappt
  open: boolean
  onToggle: () => void
  children: ReactNode
  nested?: boolean // Abschnitt in einem Abschnitt, eine Stufe tiefer (h4, kleiner)
  icon?: ReactNode // Bild vor dem Text (nur beim hervorgehobenen Einstieg)
  showLabel?: string // Knopftext zugeklappt, sonst «Anzeigen»
}

// Ein Abschnitt «Im Detail»: zugeklappt nur Thema und Befund, aufgeklappt die Grafik.
// Die Grafik wird erst beim Öffnen gezeichnet (Breite messen, weniger Arbeit beim Laden).
export function Disclosure({ id, label, finding, open, onToggle, children, nested = false, icon, showLabel }: Props) {
  const { m } = useI18n()
  const H = nested ? 'h4' : 'h3'
  return (
    <section id={id} className={`di${nested ? ' nested' : ''}${open ? ' open' : ''}`} aria-labelledby={`${id}-h`}>
      <H id={`${id}-h`}>
        <button type="button" className="di-btn" aria-expanded={open} aria-controls={`${id}-body`} onClick={onToggle}>
          {icon && (
            <span className="di-icon" aria-hidden="true">
              {icon}
            </span>
          )}
          <span className="di-text">
            <span className="di-label">{label}</span>
            <span className="di-finding">{finding}</span>
          </span>
          <span className="di-toggle">
            <span className="di-toggle-text">{open ? m.deeper.hide : (showLabel ?? m.deeper.show)}</span>
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
              <path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth={1.5} />
            </svg>
          </span>
        </button>
      </H>
      <div id={`${id}-body`} className="di-body" hidden={!open}>
        {open && children}
      </div>
    </section>
  )
}
