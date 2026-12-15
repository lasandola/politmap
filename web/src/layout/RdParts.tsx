import { type ReactNode, useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n'
import { AiIcon, ShareIcon } from '../icons/ui'
import { patternClass } from '../lib/reise'
import { TopicIcon } from '../viz/Topics'
import { Breadcrumbs, type Crumb } from './Breadcrumbs'

// Bausteine der neu gestalteten Seiten Geschäft, Geschäfte, Abstimmung und Abstimmungen (Redesign
// 15.12.2026): roter Kopf mit Brotkrume, Kapseln, Titel und Aussage rechts als weisse Karte;
// Abschnitte mit Titel, Unterzeile und «Teilen» (nur Link kopieren); KI-Hinweis kurz.

export function RdHero({
  id,
  crumbs,
  chips,
  title,
  titleExtra,
  children,
  aside,
}: {
  id: string
  crumbs: Crumb[]
  chips?: ReactNode
  title: ReactNode
  titleExtra?: ReactNode
  children?: ReactNode
  aside?: ReactNode
}) {
  return (
    <section className="on-brand rd-hero" aria-labelledby={id}>
      <div className={`wrap rd-hero-in${aside ? ' has-aside' : ''}`}>
        <div className="rd-hero-main">
          <Breadcrumbs items={crumbs} />
          {chips && <div className="rd-chips">{chips}</div>}
          <div className="rd-title-row">
            <h1 id={id}>{title}</h1>
            {titleExtra}
          </div>
          {children}
        </div>
        {aside && <div className="rd-hero-aside">{aside}</div>}
      </div>
    </section>
  )
}

export function RdSection({
  id,
  title,
  sub,
  share = false,
  grey = false,
  children,
}: {
  id: string
  title: string
  sub?: ReactNode
  share?: boolean
  grey?: boolean
  children: ReactNode
}) {
  return (
    <section className={`rd-sec${grey ? ' rd-sec-grey' : ''}`} id={id} aria-labelledby={`${id}-h`}>
      <div className="wrap rd-sec-in">
        <div className="rd-sec-head">
          <div className="rd-sec-title">
            <h2 id={`${id}-h`}>{title}</h2>
            {sub && <p className="rd-sub">{sub}</p>}
          </div>
          {share && <ShareButton anchor={id} section={title} />}
        </div>
        {children}
      </div>
    </section>
  )
}

// «Teilen»: kopiert die Adresse des Abschnitts (ohne Bild), Rückmeldung für Screenreader
export function ShareButton({ anchor, section }: { anchor: string; section: string }) {
  const { m } = useI18n()
  const [done, setDone] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const copy = () => {
    const url = `${location.origin}${location.pathname}#${anchor}`
    const ok = () => {
      setDone(true)
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => setDone(false), 2500)
    }
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(ok, () => undefined)
  }
  return (
    <span className="rd-share">
      <button type="button" className="btn-share" onClick={copy} aria-label={m.rd.shareLabel(section)}>
        <ShareIcon />
        <span aria-hidden="true">{done ? m.rd.shareDone : m.rd.share}</span>
      </button>
      <span className="visually-hidden" aria-live="polite">
        {done ? m.rd.shareDone : ''}
      </span>
    </span>
  )
}

// KI-Hinweis kurz mit eigenem Zeichen (Tafel DSGeschaeft)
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
  open,
  onToggle,
  children,
}: {
  id: string
  level?: 2 | 3 | 4
  count?: string
  title: string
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
            <span className="rd-acc-t">{title}</span>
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
