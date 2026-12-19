import { PageHero } from '../../components/PageHero'
import { PageSection } from '../../components/PageSection'
import type { Crumb } from '../../layout/Breadcrumbs'
import { type ReactNode, useEffect, useState } from 'react'
import { usePages } from '../../i18n/pages'
import { keptScroll } from '../../lib/keep'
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
    // Zurück oder Neuladen: die gemerkte Stelle gewinnt über den Anker (lib/keep.ts)
    const kept = keptScroll()
    const go = (smooth: boolean) => {
      const h = decodeURIComponent(location.hash.slice(1))
      if (kept && !smooth) return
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
  hero?: ReactNode // im roten Kopf unter der Unterzeile (Glas-Tafel, Schritte, Merkmale)
  top?: ReactNode // Abschnitte der Tafel zwischen Kopf und Einzelheiten, volle Breite (FootSection)
  children?: ReactNode // Einzelheiten mit Inhaltsverzeichnis (DocSection), unter «Genauer»
  detailsTitle?: string
  className?: string
  crumb?: string // Name der Seite im Pfad (wie im Fuss)
  crumbs?: Crumb[] // ganzer Pfad nach der Startseite, z. B. Über uns › Datenschutz
}

// Gemeinsamer Aufbau der Fussseiten (Tafeln DSDaten, DSMethode, DSAngebot, DSUeberUns, DSDatenschutz,
// 16.12.2026): roter Kopf wie alle Unterseiten (components/PageHero.tsx) mit Kapsel der Seite, Titel und
// Unterzeile, darunter die Abschnitte der Tafel auf Weiss und Grau und zuletzt alle Einzelheiten mit
// Inhaltsverzeichnis (am Desktop mitlaufend). Nichts aus den Einzelheiten fällt weg.
export function DocPage({ kicker, title, intro, meta, toc, hero, top, children, detailsTitle, className, crumb, crumbs }: PageProps) {
  const p = usePages()
  const ids = toc.map((t) => t.id)
  const active = useActive(ids)
  useHashTarget(ids)
  return (
    <main className={`page doc${className ? ` ${className}` : ''}`} id="main">
      <PageHero
        id="doc-h"
        className="foot-hero"
        crumbs={crumbs ?? (crumb ? [{ label: crumb }] : [])}
        tags={<span className="tag tag-outline">{kicker}</span>}
        title={title}
        lead={
          <p className="rd-lead">
            <Rich text={intro} />
          </p>
        }
      >
        {meta}
        {p.common.draft && <p className="doc-draft">{p.common.draft}</p>}
        {hero}
      </PageHero>
      {top}
      {children && (
        <section className="rd-sec doc-details" aria-labelledby="doc-details-h">
          <div className="wrap rd-sec-in">
            {detailsTitle && (
              <div className="rd-sec-head">
                <div className="rd-sec-text">
                  <h2 id="doc-details-h">{detailsTitle}</h2>
                </div>
              </div>
            )}
            <div className={`doc-body${toc.length ? '' : ' no-toc'}`}>
              {toc.length > 0 && (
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
              )}
              <div className="doc-main">{children}</div>
            </div>
          </div>
        </section>
      )}
    </main>
  )
}

// Abschnitt der Tafel: volle Breite, Weiss oder Grau, Titel und Unterzeile (wie PageSection, ohne Teilen)
export function FootSection({ id, title, sub, tone = 'white', children, className }: { id: string; title: string; sub?: ReactNode; tone?: 'white' | 'grey'; children: ReactNode; className?: string }) {
  return (
    <PageSection id={id} title={title} sub={sub} tone={tone} share={false} className={`foot-sec${className ? ` ${className}` : ''}`}>
      {children}
    </PageSection>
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
