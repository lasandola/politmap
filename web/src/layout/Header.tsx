import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { BallotIcon, BalanceIcon, DossierIcon, OverviewIcon, SearchIcon } from '../icons/nav'
import { LANGS, catalogs, useI18n } from '../i18n'
import { keyOf } from '../lib/keepStore'
import { useNavGlide } from '../lib/navGlide'
import { sectionPath, withLang } from '../lib/route'
import { BRAND_AREA_EVENT, brandArea, settleHead } from '../lib/useBrandBox'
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
  standSlot: (el: HTMLDivElement | null) => void // Ziel der Kapsel Datenstand (layout/standSlot.ts)
}

export function Header({ path, homeHref, reportHref, votesHref, businessesHref, active, standSlot }: Props) {
  const { lang, m } = useI18n()
  // Oben nur, was man entdecken kann: Bilanz, Geschäfte, Abstimmungen.
  // Methode, Daten, Angebot und Über uns stehen im Fuss. Immer dieselben Punkte, auf jeder Seite.
  const items = [
    { key: 'report', href: reportHref, label: m.nav.report },
    { key: 'businesses', href: businessesHref, label: m.nav.businesses },
    { key: 'votes', href: votesHref, label: m.nav.votes },
  ]
  // Höhe des Kopfs (--header-h) für Sprungziele (scroll-padding), Inhaltsverzeichnisse und Suchfeld,
  // samt Statusleiste: Die Kapsel Datenstand klebt mit und deckt den Inhalt darunter ab
  const ref = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const root = document.documentElement
    const ro = new ResizeObserver(() => root.style.setProperty('--header-h', `${el.offsetHeight}px`))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  // Kopf klebt auf allen Breiten oben (Entscheid 17.12.2026) und liegt durchsichtig über dem roten
  // Seitenkopf, der Verlauf läuft unter ihm durch (lib/useBrandBox.ts). Glas ohne Farbe (Entscheid
  // 19.12.2026), drei Zustände (styles.css, «Kopf und Statusleiste»):
  // ganz oben ohne Fläche auf dem Rot; gescrollt, solange unter der Pille nur Rot liegt, klares Glas
  // mit weisser Schrift (is-stuck); sobald Inhalt darunter liegt, auch der des roten Kopfs, neutrales
  // Milchglas mit dunkler Schrift (nav-on-page, cap-on-page). Pille und Kapsel Datenstand wechseln
  // zusammen, sobald eine der beiden über Inhalt liegt. Ohne backdrop-filter und bei reduzierter
  // Transparenz gibt es kein klares Glas: gescrollt dann immer die (fast) deckende neutrale Fläche.
  // Layout-Effekt: Die erste Prüfung läuft vor dem Zeichnen, sonst zeigte eine schon gescrollt geladene
  // Seite ein Bild lang weisse Schrift ohne Glas über dem Inhalt. Vor dem ersten Messen der roten Fläche
  // gilt gescrollt das Milchglas; das Messen meldet sich danach (BRAND_AREA_EVENT).
  const [glass, setGlass] = useState('')
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    let frame = 0
    // Letzte Scrollhöhe vor dem Fokus (siehe onFocusIn); die Scroll-Ereignisse kommen erst nach dem Fokus
    let lastY = window.scrollY
    // Bei sehr niedrigem Fenster klebt der Kopf nicht (styles.css, max-height: 500px): dann kein Glas
    const sticky = () => getComputedStyle(el).position === 'sticky'
    const clearGlass = CSS.supports('backdrop-filter', 'blur(1px)') || CSS.supports('-webkit-backdrop-filter', 'blur(1px)')
    const opaque = matchMedia('(prefers-reduced-transparency: reduce)')
    // Liegt unter dem Rechteck etwas anderes als das Rot? Klares Glas nur, solange die Unterkante über
    // dem ersten Inhalt im roten Kopf (in derselben Spalte) und über dem Ende des Rots liegt
    // (lib/useBrandBox.ts); danach bleibt es Milchglas, auch über leerem Rot weiter unten.
    const onPage = (r: DOMRect | undefined) => {
      if (!r || !r.height) return false
      if (!clearGlass || opaque.matches) return true
      const bottom = r.bottom + window.scrollY + 2
      if (bottom > brandArea.bottom) return true
      return brandArea.boxes.some((b) => b.right > r.left && b.left < r.right && b.top < bottom)
    }
    const state = () => {
      if (!(window.scrollY > 0 && sticky())) return ''
      // Pille und Kapsel wechseln zusammen: ein Glas für den ganzen Kopf
      const page = onPage(el.querySelector('.site-pill')?.getBoundingClientRect()) || onPage(el.querySelector('.stand-bar .stand-cap')?.getBoundingClientRect())
      return page ? 'is-stuck nav-on-page cap-on-page' : 'is-stuck'
    }
    const check = () => {
      frame = 0
      setGlass(state())
    }
    // Neue Seite oder neuer Inhalt unter dem Kopf: Zustand im selben Schritt und ohne Farbübergang
    // (data-settle), sonst stünde kurz weisse Schrift auf hellem Grund. Die Klassen setzt React danach
    // gleich noch einmal. Beim Scrollen gilt der Übergang.
    const settle = () => {
      if (frame) cancelAnimationFrame(frame)
      frame = 0
      document.documentElement.style.setProperty('--header-h', `${el.offsetHeight}px`)
      const next = state()
      const cls = next ? `site-header ${next}` : 'site-header'
      if (el.className !== cls) {
        el.setAttribute('data-settle', '')
        el.className = cls
        void getComputedStyle(el.querySelector('.site-pill') ?? el).backgroundColor
        el.removeAttribute('data-settle')
      }
      setGlass(next)
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(check)
    }
    const onScroll = () => {
      lastY = window.scrollY
      schedule()
    }
    // Fokus im klebenden Kopf (Tab, Klick ins Suchfeld) scrollt die Seite nicht: Browser rücken Eingabefelder
    // trotz scroll-margin unter den Abstand oben und werfen die Seite zurück (Chrome: styles.css, Suchfeld
    // im Kopf). Der Kopf ist immer sichtbar, darum als Rückfall die Höhe von vorher wiederherstellen, im
    // nächsten Bild noch vor dem Zeichnen. Nicht bei gesperrtem Scrollen (Dialog der Suche am Handy),
    // nicht in der Trefferliste und der Tab-Leiste.
    const onFocusIn = (e: FocusEvent) => {
      const t = e.target
      if (!(t instanceof Element) || t.closest('.s-panel, .tabbar') || !sticky()) return
      const y = lastY
      const entry = keyOf(history.state)
      if (y <= 0) return
      // Nur, solange der Fokus im Kopf ist und kein Klick inzwischen einen neuen Verlaufseintrag angelegt
      // hat (Schlüssel aus lib/keep.ts; auch ein Klick auf den aktiven Kopflink, bei gleicher Adresse)
      requestAnimationFrame(() => {
        if (keyOf(history.state) !== entry || !el.contains(document.activeElement)) return
        if (document.documentElement.style.overflow === 'hidden' || Math.abs(window.scrollY - y) < 1) return
        window.scrollTo({ top: y, behavior: 'instant' })
      })
    }
    check()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', schedule, { passive: true })
    window.addEventListener(BRAND_AREA_EVENT, settle)
    opaque.addEventListener('change', schedule)
    el.addEventListener('focusin', onFocusIn)
    return () => {
      if (frame) cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', schedule)
      window.removeEventListener(BRAND_AREA_EVENT, settle)
      opaque.removeEventListener('change', schedule)
      el.removeEventListener('focusin', onFocusIn)
    }
  }, [])
  // Seitenwechsel, auch ohne Übergang und mit Zurück: erst der Zustand des Kopfs, dann gleitet die Auswahl
  useLayoutEffect(() => settleHead(), [path])
  const navRef = useRef<HTMLElement>(null)
  const tabsRef = useRef<HTMLElement>(null)
  useNavGlide(navRef, active)
  useNavGlide(tabsRef, active)
  return (
    <header className={glass ? `site-header ${glass}` : 'site-header'} ref={ref}>
      <a className="skip-link" href="#main">
        {m.skipToContent}
      </a>
      {/* Kopf ohne eigene Fläche auf dem roten Verlauf, gescrollt als Glas-Pille (Entscheide 17.12.2026,
          19.12.2026): Logo, Menü, Suche, Sprachen, Thema */}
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
        <nav className="site-nav" ref={navRef} aria-label={m.nav.label}>
          {items.map((it) => (
            <Link key={it.key} href={it.href} press aria-current={active === it.key ? 'page' : undefined}>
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
      {/* Statusleiste: Datenstand als Glas-Kapsel unter der Navigation, auf jeder Seite am selben Ort,
          klebt mit dem Kopf (Entscheid 17.12.2026), im selben Glas wie die Pille. Ohne Kapsel ohne Höhe. */}
      <div className="stand-bar" role="region" aria-label={m.status.standRegion}>
        <div className="wrap" ref={standSlot} />
      </div>
      {/* Handy: Tab-Leiste unten, dieselben Ziele wie oben plus Übersicht und Suche.
          Unter 641 px ersetzt sie das Menü im Kopf (styles.css). */}
      <nav className="tabbar" ref={tabsRef} aria-label={m.nav.tabs}>
        <Link className="tab" press data-label={m.nav.home} href={homeHref} aria-current={active === 'home' ? 'page' : undefined}>
          <OverviewIcon />
          {m.nav.home}
        </Link>
        {items.map((it) => (
          <Link key={it.key} className="tab" press data-label={it.label} href={it.href} aria-current={active === it.key ? 'page' : undefined}>
            {it.key === 'report' ? <BalanceIcon /> : it.key === 'businesses' ? <DossierIcon /> : <BallotIcon />}
            {it.label}
          </Link>
        ))}
        <button
          type="button"
          className="tab"
          data-label={m.nav.search}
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
