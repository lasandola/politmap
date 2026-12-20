import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { type Pop, moveByKeys } from '../lib/usePop'

// Pille und Karte (Entwurf ZeitraumWahl, 20.12.2026): ein Bauteil für den Zeitraum, das Thema und die
// Mehrheit. Weisse Karte mit Haarlinie und Schatten unter dem Knopf; schliesst mit Esc (Fokus zurück
// auf den Knopf), mit einem Klick daneben und nach der Wahl. Ersetzt die Auswahlfelder des Systems.

export const Chevron = () => (
  <svg className="pop-chev" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
    <path d="M2.5 4.5l3.5 3.5 3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
)

export const CheckIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
    <path d="M2.5 7.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
)

const CloseIcon = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
    <path d="M2.5 2.5l7 7M9.5 2.5l-7 7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
)

interface PillProps {
  pop: Pop
  label: string // Name des Filters («Thema»)
  value: string // Wert («Alle» bzw. der Name des gewählten Themas)
  colon: string // m.punct.colon
  active?: boolean // ein Wert ist gesetzt: Pille gefüllt, Zeichen und Name, × daneben
  icon?: ReactNode
  onClear?: () => void
  clearLabel?: string
}

// Filterpille «Thema · Alle»; gesetzt gefüllt mit Zeichen und Namen, daneben × zum Aufheben
export function PopPill({ pop, label, value, colon, active = false, icon, onClear, clearLabel }: PillProps) {
  return (
    <>
      <button
        ref={pop.btnRef}
        type="button"
        className={`pop-pill${active ? ' is-on' : ''}`}
        aria-expanded={pop.open}
        aria-controls={pop.id}
        // Name als ein Text («Thema: Alle»): getrennte Knoten liest der Screenreader als «Thema : Alle»
        aria-label={`${label}${colon}${value}`}
        onClick={pop.toggle}
      >
        {active ? (
          <>
            {icon}
            <span className="pop-pill-v pop-pill-name">{value}</span>
          </>
        ) : (
          <>
            <span className="pop-pill-l">{label}</span>
            <span className="pop-pill-v">
              <span aria-hidden="true">{'· '}</span>
              {value}
            </span>
          </>
        )}
        <Chevron />
      </button>
      {active && onClear && (
        <button type="button" className="pop-x" aria-label={clearLabel} title={clearLabel} onClick={onClear}>
          <CloseIcon />
        </button>
      )}
    </>
  )
}

interface CardProps {
  pop: Pop
  title?: string
  className?: string
  // Unter der Pille schwebend (Filter) oder im Fluss (Zeitraum im Kopf)
  float?: boolean
  // Beim Öffnen den Fokus auf die gewählte Option setzen (Listen mit Optionen)
  focusSelected?: boolean
  children: ReactNode
}

// Weisse Karte unter dem Knopf. Schwebend steht sie links bündig mit der Pille, höchstens bis zum
// rechten Rand der Leiste (gemessen nach dem Öffnen)
export function PopCard({ pop, title, className, float = false, focusSelected = false, children }: CardProps) {
  const ref = useRef<HTMLDivElement>(null)
  const [left, setLeft] = useState<number | null>(null)
  useLayoutEffect(() => {
    if (!pop.open || !float) return
    const card = ref.current
    const btn = pop.btnRef.current
    const parent = card?.offsetParent as HTMLElement | null
    if (!card || !btn || !parent) return
    const pr = parent.getBoundingClientRect()
    const x = btn.getBoundingClientRect().left - pr.left
    setLeft(Math.max(0, Math.min(x, pr.width - card.offsetWidth)))
  }, [pop.open, float, pop.btnRef])
  useEffect(() => {
    if (!pop.open || !focusSelected) return
    ref.current?.querySelector<HTMLElement>('[role="option"][aria-selected="true"]')?.focus({ preventScroll: true })
  }, [pop.open, focusSelected])
  if (!pop.open) return null
  return (
    <div
      ref={ref}
      id={pop.id}
      className={`pop-card${float ? ' is-float' : ''}${className ? ` ${className}` : ''}`}
      style={float && left != null ? { left } : undefined}
    >
      {title && <p className="pop-card-h">{title}</p>}
      {children}
    </div>
  )
}

// Liste von Optionen (role listbox): genau eine gewählt, Fokus wandert mit den Pfeiltasten
export function Options({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div role="listbox" aria-label={label} className={className} onKeyDown={moveByKeys}>
      {children}
    </div>
  )
}

export function Option({ selected, onSelect, className, children }: { selected: boolean; onSelect: () => void; className?: string; children: ReactNode }) {
  return (
    <div
      role="option"
      aria-selected={selected}
      tabIndex={selected ? 0 : -1}
      data-opt=""
      className={className}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onSelect()
        }
      }}
    >
      {children}
    </div>
  )
}

// Umschalter mit Segmenten (Reihenfolge, Rat): Knöpfe als Radiogruppe
export function Segments<T extends string>({ label, value, items, onChange }: { label: string; value: T; items: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="rd-seg" role="radiogroup" aria-label={label}>
      {items.map((it) => (
        <button key={it.value} type="button" role="radio" className={`rd-seg-item${value === it.value ? ' is-on' : ''}`} aria-checked={value === it.value} onClick={() => onChange(it.value)}>
          {it.label}
        </button>
      ))}
    </div>
  )
}
