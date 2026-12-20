import type { ReactNode } from 'react'
import { useI18n } from '../i18n'
import { AiIcon, PenIcon } from '../icons/ui'
import type { AiMark } from '../lib/aiTexts'
import { TopicIcon } from '../viz/Topics'

// Kleine Bausteine der Seiten Geschäft, Geschäfte, Abstimmung und Abstimmungen: KI-Hinweis kurz,
// Musterfeld, Aufklapper, Pfeile, Themen-Chips. Kopf und Abschnitte: components/PageHero.tsx und
// components/PageSection.tsx.

// Wortlaut des kurzen Hinweises nach der Kennzeichnung (lib/aiTexts.ts aiMark): von Menschen geschrieben,
// daraus mit KI übersetzt und die Übersetzung geprüft oder ungeprüft, sonst KI-Zusammenfassung geprüft oder ungeprüft
export function AiMarkName({ mark }: { mark: AiMark }) {
  const { m } = useI18n()
  const r = m.rd
  const names: Record<AiMark, string> = {
    written: r.aiWritten,
    translatedReviewed: r.aiTranslatedReviewed,
    translatedUnreviewed: r.aiTranslatedUnreviewed,
    reviewed: r.aiReviewed,
    unreviewed: r.aiUnreviewed,
  }
  return <>{names[mark]}</>
}

// Zeichen des Hinweises: Stift für Texte der Redaktion, sonst die Funken der KI (auch bei Übersetzungen)
export function AiMarkIcon({ mark, size = 18 }: { mark: AiMark; size?: number }) {
  return mark === 'written' ? <PenIcon size={size} /> : <AiIcon size={size} />
}

// KI-Hinweis kurz mit eigenem Zeichen
export function AiNote({ mark }: { mark: AiMark }) {
  const { m } = useI18n()
  return (
    <p className="rd-ai-note">
      <span className="rd-ai-icon" aria-hidden="true">
        <AiMarkIcon mark={mark} />
      </span>
      <span className="rd-ai-text">
        <strong>
          <AiMarkName mark={mark} />
        </strong>
        <span>{m.rd.aiOfficial}</span>
      </span>
    </p>
  )
}

// Aufklapper wie auf den Tafeln (weisse Karte, Haarlinie): Überschrift mit Knopf, Anzahl klein darüber
export function RdAccordion({
  id,
  level = 3,
  count,
  title,
  icon,
  meta,
  aside,
  asideLabel,
  open,
  onToggle,
  children,
}: {
  id: string
  level?: 2 | 3 | 4
  count?: string
  title: string
  icon?: ReactNode // Zeichen vor dem Titel (Themen)
  meta?: ReactNode // Zeile unter dem Titel (Abstimmungsliste: Sitzungstag, Anzahl)
  aside?: ReactNode // rechts vor dem Pfeil, auch zugeklappt sichtbar (Abstimmungsliste: Mehrheiten des Tages); nur Bild
  asideLabel?: string // dasselbe als Text, als Beschreibung des Knopfs ausserhalb der Überschrift vorgelesen
  open: boolean
  onToggle: () => void
  children: ReactNode
}) {
  const H = `h${level}` as 'h2' | 'h3' | 'h4'
  return (
    <div className={`accordion rd-acc${open ? ' is-open' : ''}`}>
      <H className="rd-acc-h">
        <button
          type="button"
          className="accordion-btn rd-acc-btn"
          aria-expanded={open}
          aria-controls={`${id}-body`}
          aria-describedby={asideLabel ? `${id}-aside` : undefined}
          onClick={onToggle}
        >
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
            {meta && <span className="rd-acc-meta">{meta}</span>}
          </span>
          {aside && (
            <span className="rd-acc-aside" aria-hidden="true">
              {aside}
            </span>
          )}
          <svg className="rd-chev" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </H>
      {asideLabel && (
        <span id={`${id}-aside`} className="visually-hidden">
          {asideLabel}
        </span>
      )}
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
