import type { ReactNode } from 'react'
import { useI18n } from '../i18n'
import { AiIcon } from '../icons/ui'
import { patternClass } from '../lib/reise'
import { TopicIcon } from '../viz/Topics'

// Kleine Bausteine der Seiten Geschäft, Geschäfte, Abstimmung und Abstimmungen: KI-Hinweis kurz,
// Musterfeld, Aufklapper, Pfeile, Themen-Chips. Kopf und Abschnitte: components/PageHero.tsx und
// components/PageSection.tsx.

// KI-Hinweis kurz mit eigenem Zeichen
export function AiNote({ reviewed }: { reviewed: boolean }) {
  const { m } = useI18n()
  return (
    <p className="rd-ai-note">
      <span className="rd-ai-icon" aria-hidden="true">
        <AiIcon size={18} />
      </span>
      <span className="rd-ai-text">
        <strong>{reviewed ? m.rd.aiReviewed : m.rd.aiUnreviewed}</strong>
        <span>{m.rd.aiOfficial}</span>
      </span>
    </p>
  )
}

export function PatternSwatch({ index }: { index: number | null | undefined }) {
  return <span className={`rd-swatch ${patternClass(index)}`} aria-hidden="true" />
}

// Aufklapper wie auf den Tafeln (weisse Karte, Haarlinie): Überschrift mit Knopf, Anzahl klein darüber
export function RdAccordion({
  id,
  level = 3,
  count,
  title,
  icon,
  open,
  onToggle,
  children,
}: {
  id: string
  level?: 2 | 3 | 4
  count?: string
  title: string
  icon?: ReactNode // Zeichen vor dem Titel (Themen)
  open: boolean
  onToggle: () => void
  children: ReactNode
}) {
  const H = `h${level}` as 'h2' | 'h3' | 'h4'
  return (
    <div className={`accordion rd-acc${open ? ' is-open' : ''}`}>
      <H className="rd-acc-h">
        <button type="button" className="accordion-btn rd-acc-btn" aria-expanded={open} aria-controls={`${id}-body`} onClick={onToggle}>
          <span className="rd-acc-label">
            {count && <span className="rd-acc-n">{count}</span>}
            {icon ? (
              <span className="rd-acc-t rd-acc-ti">
                <span className="rd-acc-icon" aria-hidden="true">
                  {icon}
                </span>
                {title}
              </span>
            ) : (
              <span className="rd-acc-t">{title}</span>
            )}
          </span>
          <svg className="rd-chev" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </H>
      <div className="accordion-body rd-acc-body" id={`${id}-body`} hidden={!open}>
        {children}
      </div>
    </div>
  )
}

// Pfeil nach rechts für Zeilen und Knöpfe
export function Chevron() {
  return (
    <svg className="rd-chev-r" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Arrow() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// Themen-Chips in Tacha (nur hier), höchstens max, der Rest als Anzahl
export function TopicChips({ topics, max = 12 }: { topics: { id: string; label: string }[]; max?: number }) {
  const { m } = useI18n()
  if (!topics.length) return null
  const rest = topics.length - max
  return (
    <ul className="rd-topics" aria-label={m.topics.fieldsLabel}>
      {topics.slice(0, max).map((t) => (
        <li key={t.id} className="tag tag-topic">
          <TopicIcon id={t.id} />
          {t.label}
        </li>
      ))}
      {rest > 0 && (
        <li className="tag tag-neutral" title={topics.slice(max).map((t) => t.label).join(', ')}>
          <span aria-hidden="true">+{rest}</span>
          <span className="visually-hidden">{m.rd.list.topicsMore(rest)}</span>
        </li>
      )}
    </ul>
  )
}

// Anzahl im Lead fett wie auf den Tafeln: die erste Zahl mit ihrem Wort («59 Geschäfte», «332 votes»)
export function BoldCount({ text }: { text: string }) {
  const hit = /\d+\s\S+/.exec(text)
  if (!hit) return <>{text}</>
  return (
    <>
      {text.slice(0, hit.index)}
      <strong>{hit[0]}</strong>
      {text.slice(hit.index + hit[0].length)}
    </>
  )
}
