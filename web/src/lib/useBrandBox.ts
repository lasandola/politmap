import { useEffect } from 'react'

// Ein Verlauf für Kopf, Statusleiste und roten Seitenkopf (Tafeln DS*, 16.12.2026): Alle drei malen
// denselben Verlauf (--brand) über eine gemeinsame Fläche, jede ihren Ausschnitt. Dafür misst dieses
// Skript die Höhe von Kopf (--hdr-h) und Statusleiste (--top-h) und die Unterkante des roten
// Seitenkopfs direkt darunter (--brand-box); dieser trägt data-brand-top. Ohne roten Seitenkopf reicht
// die Fläche bis unter die Statusleiste. Vor dem Messen gelten die Werte aus styles.css.
export function useBrandBox() {
  useEffect(() => {
    const root = document.documentElement
    let frame = 0
    let marked: Element | null = null
    const measure = () => {
      frame = 0
      const header = document.querySelector<HTMLElement>('.site-header')
      const bar = document.querySelector<HTMLElement>('.stand-bar')
      if (!header) return
      const hdr = header.offsetHeight
      const top = hdr + (bar?.offsetHeight ?? 0)
      // Erster roter Block im Inhalt, der direkt unter der Leiste beginnt
      const body = document.querySelector('.app-body')
      const bodyTop = body ? body.getBoundingClientRect().top : 0
      const hero = [...document.querySelectorAll<HTMLElement>('.app-body .on-brand')].find((el) => Math.abs(el.getBoundingClientRect().top - bodyTop) < 2) ?? null
      if (marked && marked !== hero) marked.removeAttribute('data-brand-top')
      if (hero && !hero.hasAttribute('data-brand-top')) hero.setAttribute('data-brand-top', '')
      marked = hero
      root.style.setProperty('--hdr-h', `${hdr}px`)
      root.style.setProperty('--top-h', `${top}px`)
      root.style.setProperty('--brand-box', `${top + (hero?.offsetHeight ?? 0)}px`)
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(measure)
    }
    measure()
    const ro = new ResizeObserver(schedule)
    const mo = new MutationObserver(schedule)
    for (const sel of ['.site-header', '.stand-bar', '.app-body']) {
      const el = document.querySelector(sel)
      if (el) ro.observe(el)
    }
    const body = document.querySelector('.app-body')
    if (body) mo.observe(body, { childList: true, subtree: true })
    window.addEventListener('resize', schedule)
    return () => {
      if (frame) cancelAnimationFrame(frame)
      ro.disconnect()
      mo.disconnect()
      window.removeEventListener('resize', schedule)
    }
  }, [])
}
