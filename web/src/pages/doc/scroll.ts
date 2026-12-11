export function scrollToId(id: string, smooth = true) {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(id)?.scrollIntoView({ behavior: smooth && !reduce ? 'smooth' : 'auto', block: 'start' })
}

// Sprung zu einem Abschnitt, ohne «Genauer» zu öffnen: Adresse ersetzen statt hashchange auslösen.
// Ein geteilter Link mit Anker (#cohesion) öffnet dagegen die Details (useReveal beim Laden).
export function jumpTo(id: string) {
  history.replaceState(history.state, '', `#${id}`)
  scrollToId(id)
}

