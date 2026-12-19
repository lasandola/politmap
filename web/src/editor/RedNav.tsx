import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'
import { ThemeToggle } from '../layout/ThemeToggle'
import type { Session } from './api'
import { ViewSwitch } from './ViewSwitch'
import type { View } from './view'

// Eine Navigation für die Redaktion (17.12.2026): links die Bereiche, rechts die Werkzeuge
// des Bereichs, dann Konto und Hell/Dunkel wie auf der Website. Ohne Logo. In KI-Texte und Status
// als Glas-Pille im roten Kopf; in den Seitentexten dieselbe Folge oben in der Seitenleiste
// (panel), weil dort die Website selbst zu sehen ist.
//
// Klebend (17.12.2026): Nur die Pille bleibt beim Scrollen oben stehen (.rs-head, editor.css), der
// rote Kopf darunter scrollt weg. RedNav misst ihre Höhe als --rn-h am Root (schmal wird sie
// zweizeilig); daraus rechnen der rote Kopf, die klebenden Köpfe in KI-Texte und scroll-padding.
// Solange unter ihr nur der rote Grund liegt, bleibt sie klares Glas wie in der Tafel; sobald Inhalt
// unter ihr durchläuft, schon die Schrift im roten Kopf, wird sie neutrales Milchglas mit dunkler
// Schrift (is-over, wie die Navigation der Website, Entscheid 19.12.2026). Ohne backdrop-filter und
// bei reduzierter Transparenz gibt es kein klares Glas über Inhalt: dann gleich beim Scrollen.

export function Account({ session, className }: { session: Session | null; className: string }) {
  // Konto: Stand der Veröffentlichungen, Notfallcodes, Token, Abmelden (deploy/redaktion/index.php)
  if (session?.mode === 'server')
    return (
      <a className={className} href={`${import.meta.env.BASE_URL}konto`}>
        Konto
      </a>
    )
  return session?.user ? <span className={`${className} is-local`}>{session.user}</span> : null
}

export function RedNav({ view, onSwitch, session, children }: { view: View; onSwitch: (v: View) => void; session: Session | null; children?: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [over, setOver] = useState(false)
  // Vor dem ersten Zeichnen messen (useLayoutEffect), damit der rote Kopf nicht springt
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const root = document.documentElement
    const band = document.querySelector('.rs-band')
    // Erster Inhalt im roten Kopf: der Hero unter dem Abstand für die Pille
    const content = band?.querySelector('.rs-hero-in') ?? band
    const clearGlass = CSS.supports('backdrop-filter', 'blur(1px)') || CSS.supports('-webkit-backdrop-filter', 'blur(1px)')
    const opaque = matchMedia('(prefers-reduced-transparency: reduce)')
    let frame = 0
    // Inhalt unter der Pille, sobald die Oberkante des Heros über ihrer Unterkante liegt
    const check = () => {
      frame = 0
      if (!content) return setOver(false)
      const bottom = el.getBoundingClientRect().bottom
      setOver(!clearGlass || opaque.matches ? window.scrollY > 0 : content.getBoundingClientRect().top < bottom + 2)
    }
    const later = () => {
      if (!frame) frame = requestAnimationFrame(check)
    }
    const measure = () => {
      root.style.setProperty('--rn-h', `${Math.ceil(el.getBoundingClientRect().height)}px`)
      later()
    }
    measure()
    check()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    if (band) ro.observe(band)
    addEventListener('scroll', later, { passive: true })
    addEventListener('resize', later)
    opaque.addEventListener('change', later)
    return () => {
      opaque.removeEventListener('change', later)
      ro.disconnect()
      removeEventListener('scroll', later)
      removeEventListener('resize', later)
      cancelAnimationFrame(frame)
      root.style.removeProperty('--rn-h')
    }
  }, [])
  return (
    <div className={over ? 'rn-pill is-over' : 'rn-pill'} ref={ref}>
      <ViewSwitch view={view} onSwitch={onSwitch} />
      <div className="rn-tools">
        <div className="rn-acts">
          {children}
          <Account session={session} className="rn-btn" />
        </div>
        <ThemeToggle />
      </div>
    </div>
  )
}

// Seitentexte: dieselbe Folge in der Seitenleiste
export function PanelNav({ onSwitch, session }: { onSwitch: (v: View) => void; session: Session | null }) {
  return (
    <div className="ed-head">
      <ViewSwitch view="seiten" onSwitch={onSwitch} panel />
      <div className="rn-tools">
        <Account session={session} className="ed-user" />
        <ThemeToggle />
      </div>
    </div>
  )
}
