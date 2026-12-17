import { useEffect, useRef, useState } from 'react'
import { DocIcon, HemiIcon, ListIcon, OverviewIcon, SearchIcon } from '../icons/nav'
import { LANGS, catalogs, useI18n } from '../i18n'
import { sectionPath, withLang } from '../lib/route'
import { BrandMark, BrandName } from './BrandMark'
import { Link } from './Link'
import { SiteSearch } from './SiteSearch'
import { ThemeToggle } from './ThemeToggle'

interface Props {
  path: string
  homeHref: string
  reportHref: string
  votesHref: string
  businessesHref: string // Geschäftsliste der neusten Session beider Räte
  active: 'home' | 'report' | 'businesses' | 'votes' | 'method' | 'data' | 'about' | 'strategy' | 'privacy' | null
}

export function Header({ path, homeHref, reportHref, votesHref, businessesHref, active }: Props) {
  const { lang, m } = useI18n()
  // Oben nur, was man entdecken kann: Bilanz, Geschäfte, Abstimmungen.
  // Methode, Daten, Angebot und Über uns stehen im Fuss. Immer dieselben Punkte, auf jeder Seite.
  const items = [
    { key: 'report', href: reportHref, label: m.nav.report },
    { key: 'businesses', href: businessesHref, label: m.nav.businesses },
    { key: 'votes', href: votesHref, label: m.nav.votes },
  ]
  // Höhe des Kopfs (--header-h) für Sprungziele (scroll-padding), Inhaltsverzeichnisse und Suchfeld
  const ref = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const root = document.documentElement
    const ro = new ResizeObserver(() => root.style.setProperty('--header-h', `${el.offsetHeight}px`))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  // Kopf klebt auf allen Breiten oben (Sar, 17.12.2026). Ganz oben steht die Navigation ohne eigene
  // Fläche auf dem Rot; sobald die Seite gescrollt ist (is-stuck), malt der Kopf kein Rot mehr und nur
  // die Navigation schwebt als Glas-Pille (styles.css, «Kopf und Statusleiste»).
  const [stuck, setStuck] = useState(false)
  useEffect(() => {
    let frame = 0
    const check = () => {
      frame = 0
      setStuck(window.scrollY > 0)
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(check)
    }
    check()
    window.addEventListener('scroll', schedule, { passive: true })
    return () => {
      if (frame) cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
    }
  }, [])
  return (
    <header className={stuck ? 'site-header is-stuck' : 'site-header'} ref={ref}>
      <a className="skip-link" href="#main">
        {m.skipToContent}
      </a>
      {/* Kopf ohne eigene Fläche auf dem roten Verlauf, gescrollt als Glas-Pille (Sar, 17.12.2026):
          Logo, Menü, Suche, Sprachen, Thema */}
      <div className="wrap">
        <div className="site-pill">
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
      </div>
      {/* Handy: Tab-Leiste unten, dieselben Ziele wie oben plus Übersicht und Suche.
          Unter 641 px ersetzt sie das Menü im Kopf (styles.css). */}
      <nav className="tabbar" aria-label={m.nav.tabs}>
        <Link className="tab" href={homeHref} aria-current={active === 'home' ? 'page' : undefined}>
          <OverviewIcon />
          {m.nav.home}
        </Link>
        {items.map((it) => (
          <Link key={it.key} className="tab" href={it.href} aria-current={active === it.key ? 'page' : undefined}>
            {it.key === 'report' ? <HemiIcon /> : it.key === 'businesses' ? <DocIcon /> : <ListIcon />}
            {it.label}
          </Link>
        ))}
        <button
          type="button"
          className="tab"
          aria-haspopup="dialog"
          onClick={() => ref.current?.querySelector<HTMLButtonElement>('.search-btn')?.click()}
        >
          <SearchIcon />
          {m.nav.search}
        </button>
      </nav>
    </header>
  )
}
