import { Breadcrumbs } from '../../layout/Breadcrumbs'
import { NewHere } from '../../layout/NewHere'
import { type ReactNode, useEffect, useState } from 'react'
import { usePages } from '../../i18n/pages'
import { NAV_EVENT } from '../../lib/route'
import { Rich } from './Rich'
import { jumpTo, scrollToId } from './scroll'

export interface TocEntry {
  id: string
  title: string
}

// Abschnitt, der gerade oben im Fenster steht, für die Markierung im Inhaltsverzeichnis.
// Ist das Ende des Inhalts sichtbar, gilt der angesprungene Abschnitt (Anker), sonst der letzte sichtbare.
function useActive(ids: string[]): string | null {
  const [active, setActive] = useState<string | null>(null)
  const key = ids.join(' ')
  useEffect(() => {
    const els = key
      .split(' ')
      .map((id) => document.getElementById(id))
      .filter((x): x is HTMLElement => x !== null)
    if (!els.length) return
    let frame = 0
    const update = () => {
      frame = 0
      const line = 96
      let current: string | null = null
      for (const el of els) if (el.getBoundingClientRect().top <= line) current = el.id
      const end = els[0].closest('main')?.getBoundingClientRect().bottom ?? Infinity
      if (current && end <= window.innerHeight) {
        const hash = decodeURIComponent(location.hash.slice(1))
        const target = els.find((el) => el.id === hash)
        const seen = els.filter((el) => el.getBoundingClientRect().top < window.innerHeight)
        current = target && target.getBoundingClientRect().top < window.innerHeight ? target.id : (seen.at(-1)?.id ?? current)
      }
      setActive(current)
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    window.addEventListener('hashchange', onScroll)
    return () => {
      if (frame) cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      window.removeEventListener('hashchange', onScroll)
    }
  }, [key])
  return active
}

// Anker beim Öffnen der Seite und bei internen Links (auch auf dieselbe Seite, z. B. «Datenschutz» im Fuss)
function useHashTarget(ids: string[]) {
  const key = ids.join(' ')
  useEffect(() => {
    const go = (smooth: boolean) => {
      const h = decodeURIComponent(location.hash.slice(1))
      if (key.split(' ').includes(h)) requestAnimationFrame(() => scrollToId(h, smooth))
    }
    go(false)
    // Schriften ändern die Höhe noch einmal: danach erneut ausrichten
    let live = true
    document.fonts?.ready.then(() => live && go(false))
    const onNav = () => go(true)
    window.addEventListener(NAV_EVENT, onNav)
    return () => {
      live = false
      window.removeEventListener(NAV_EVENT, onNav)
    }
  }, [key])
}

interface PageProps {
  kicker: string
  title: string
  intro: string
  meta?: ReactNode
  toc: TocEntry[]
  top?: ReactNode // zwischen Kopf und Abschnitten, volle Breite (Schritte, Kacheln)
  children: ReactNode
  className?: string
  crumb?: string // Name der Seite im Pfad (wie im Fuss)
}

// Gemeinsamer Aufbau von Methode, Daten und Über uns: Kopf, Überblick, dann die Abschnitte mit
// einem Inhaltsverzeichnis daneben (am Desktop mitlaufend).
export function DocPage({ kicker, title, intro, meta, toc, top, children, className, crumb }: PageProps) {
  const p = usePages()
  const ids = toc.map((t) => t.id)
  const active = useActive(ids)
  useHashTarget(ids)
  return (
    <main className={`page doc wrap${className ? ` ${className}` : ''}`} id="main">
      {crumb && <Breadcrumbs items={[{ label: crumb }]} />}
      <header className="doc-hero">
        <p className="kicker">{kicker}</p>
        <h1>{title}</h1>
        <p className="hero-intro">
          <Rich text={intro} />
        </p>
        {meta}
        {p.common.draft && <p className="doc-draft">{p.common.draft}</p>}
      </header>
      <NewHere inline />
      {top}
      <div className="doc-body">
        <nav className="doc-toc" aria-label={p.common.toc}>
          <p className="field-label">{p.common.toc}</p>
          <ol>
            {toc.map((t) => (
              <li key={t.id}>
                <a
                  href={`#${t.id}`}
                  aria-current={active === t.id ? 'location' : undefined}
                  onClick={(e) => {
                    e.preventDefault()
                    jumpTo(t.id)
                  }}
                >
                  {t.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>
        <div className="doc-main">{children}</div>
      </div>
    </main>
  )
}

interface SectionProps {
  id: string
  title: string
  lead?: string
  children?: ReactNode // Grafik oder Beispiel, immer sichtbar
  more?: ReactNode // «Genauer», zugeklappt
  open?: boolean
  onToggle?: () => void
}

export function DocSection({ id, title, lead, children, more, open = false, onToggle }: SectionProps) {
  const p = usePages()
  return (
    <section id={id} className="doc-sec" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>{title}</h2>
      {lead && (
        <p className="doc-lead">
          <Rich text={lead} />
        </p>
      )}
      {children}
      {more && (
        <div className={`doc-more${open ? ' open' : ''}`}>
          <button type="button" className="btn-outline" aria-expanded={open} aria-controls={`${id}-more`} onClick={onToggle}>
            {open ? p.common.less : p.common.more}
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
              <path d="M2 4l4 4 4-4" fill="none" strokeWidth={1.5} />
            </svg>
          </button>
          <div id={`${id}-more`} className="doc-more-body" hidden={!open}>
            {more}
          </div>
        </div>
      )}
    </section>
  )
}

// Liste von Absätzen aus dem Katalog, mit Auszeichnung
export function RichList({ items }: { items: (string | null | false | undefined)[] }) {
  return (
    <ul className="doc-list">
      {items.filter((x): x is string => !!x).map((t, i) => (
        <li key={i}>
          <Rich text={t} />
        </li>
      ))}
    </ul>
  )
}

export function RichP({ text, className = 'doc-p' }: { text: string; className?: string }) {
  return (
    <p className={className}>
      <Rich text={text} />
    </p>
  )
}
