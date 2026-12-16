import { prefersReducedMotion } from '../../lib/motion.ts'

export function scrollToId(id: string, smooth = true) {
  document.getElementById(id)?.scrollIntoView({ behavior: smooth && !prefersReducedMotion() ? 'smooth' : 'auto', block: 'start' })
}

// Sprung zu einem Abschnitt, ohne «Genauer» zu öffnen: Adresse ersetzen statt hashchange auslösen.
// Ein geteilter Link mit Anker (#cohesion) öffnet dagegen die Details (useReveal beim Laden).
export function jumpTo(id: string) {
  history.replaceState(history.state, '', `#${id}`)
  scrollToId(id)
}

