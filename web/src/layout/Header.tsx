import { useEffect, useRef } from 'react'
import { LANGS, catalogs, useI18n } from '../i18n'
import { sectionPath, withLang } from '../lib/route'
import { BrandMark } from './BrandMark'
import { Link } from './Link'
import { SiteSearch } from './SiteSearch'
import { ThemeToggle } from './ThemeToggle'

interface Props {
  path: string
  homeHref: string
  reportHref: string
  votesHref: string
  active: 'report' | 'votes' | 'method' | 'data' | 'about' | 'strategy' | null
}

export function Header({ path, homeHref, reportHref, votesHref, active }: Props) {
  const { lang, m } = useI18n()
  // Oben nur, was man entdecken kann. Methode, Daten und Über uns stehen im Footer (Entscheid).
  // Immer dieselben Punkte, auf jeder Seite (7.12.2026). Strategie auch oben (7.12.2026).
  const items = [
    { key: 'report', href: reportHref, label: m.nav.report },
    { key: 'votes', href: votesHref, label: m.nav.votes },
    { key: 'strategy', href: sectionPath(lang, 'strategy'), label: m.nav.strategy },
  ]
  // Höhe des Kopfs für die fixierte Auswahl darunter (--header-h)
  const ref = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const root = document.documentElement
    const ro = new ResizeObserver(() => root.style.setProperty('--header-h', `${el.offsetHeight}px`))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return (
    <header className="site-header" ref={ref}>
      <a className="skip-link" href="#main">
        {m.skipToContent}
      </a>
      <div className="wrap">
        <div className="brand-group">
          <Link className="brand" href={homeHref}>
            <BrandMark className="brand-mark" />
            <BrandName name={m.brand} />
          </Link>
          {/* Pilotbetrieb kennzeichnen (7.12.2026); führt zur Erklärung auf «Über uns» */}
          <Link className="pilot-badge" href={`${sectionPath(lang, 'about')}#pilot`} title={m.pilot.title}>
            {m.pilot.label}
          </Link>
        </div>
        <nav className="site-nav" aria-label={m.nav.label}>
          {items.map((it) => (
            <Link key={it.key} href={it.href} aria-current={active === it.key ? 'page' : undefined}>
              {it.label}
            </Link>
          ))}
        </nav>
        <div className="header-tools">
          <SiteSearch />
          <div className="lang-switch" role="group" aria-label={m.languages}>
            {LANGS.map((l) => (
              <Link
                key={l}
                href={withLang(path, l)}
                hrefLang={catalogs[l].locale}
                lang={catalogs[l].locale}
                aria-current={l === lang ? 'true' : undefined}
                title={catalogs[l].langName}
              >
                {l.toUpperCase()}
              </Link>
            ))}
          </div>
          <ThemeToggle />
        </div>
      </div>
    </header>
  )
}

// Wortmarke (N9): der i-Punkt ist derselbe kippende Sitz in Akzentfarbe. Der Punkt liegt per CSS
// über dem Punkt des i, der Name bleibt im Text unverändert (Screenreader, Lesemodus, Suche).
function BrandName({ name }: { name: string }) {
  const i = name.indexOf('i')
  if (i < 0) return <span className="brand-name">{name}</span>
  return (
    <span className="brand-name">
      {name.slice(0, i)}
      <span className="brand-i">i</span>
      {name.slice(i + 1)}
    </span>
  )
}
