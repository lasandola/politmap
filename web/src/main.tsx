import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { pendingLoads } from './data/load'
import { initKeep } from './lib/keep'
import { watchPreloadErrors } from './lib/reload'

// Fehlende Teile nach einem Upload: einmal neu laden statt leerer Seite (lib/reload.ts)
watchPreloadErrors()
// Zurück an dieselbe Stelle (lib/keep.ts): Schlüssel des Eintrags vor dem ersten Zeichnen, Wiederherstellen
// erst nach dem Tausch des vorgerenderten Inhalts (data-ready)
initKeep({ busy: () => pendingLoads() > 0 })

// Vorgerenderte Seiten (web/scripts/prerender.mjs) bringen ihren Inhalt schon im HTML mit, für
// Suchmaschinen, KI-Dienste und Linkvorschauen. Die App startet dann unsichtbar daneben und ersetzt
// den vorgerenderten Inhalt erst, wenn sie bereit ist: keine Datenanfrage mehr offen und kein
// Lade-Platzhalter (aria-busy) mehr im Baum. So erscheint kein «Lädt…» und nichts springt.
// Ohne vorgerenderten Inhalt startet die App wie bisher direkt in #root.
// Bereit heisst auch: #root trägt data-ready (render-check wartet darauf) und das Ereignis
// politmap:ready wird ausgelöst.

const QUIET_MS = 150 // so lange muss alles ruhig sein
const MAX_MS = 15_000 // spätestens dann tauschen, damit die Seite bedienbar wird

function whenSettled(el: HTMLElement): Promise<void> {
  return new Promise((resolve) => {
    const start = performance.now()
    let quietSince = -1
    const tick = () => {
      const now = performance.now()
      const busy = pendingLoads() > 0 || el.querySelector('[aria-busy="true"]') !== null || !el.firstChild
      if (busy) quietSince = -1
      else if (quietSince < 0) quietSince = now
      if ((quietSince >= 0 && now - quietSince >= QUIET_MS) || now - start >= MAX_MS) resolve()
      else setTimeout(tick, 30)
    }
    tick()
  })
}

function markReady(el: HTMLElement) {
  el.dataset.ready = ''
  document.dispatchEvent(new CustomEvent('politmap:ready'))
}

// Hatte jemand im vorgerenderten Inhalt schon ein Element im Fokus (Tastatur), bekommt das
// gleiche Element der App den Fokus, sonst fiele er beim Tausch auf den Seitenanfang zurück.
function focusKey(root: HTMLElement): string | null {
  const el = document.activeElement
  if (!(el instanceof HTMLElement) || !root.contains(el)) return null
  if (el.id) return `#${CSS.escape(el.id)}`
  const href = el.getAttribute('href')
  return href ? `${el.tagName.toLowerCase()}[href="${CSS.escape(href)}"]` : null
}

const app = (
  <StrictMode>
    <App />
  </StrictMode>
)
const root = document.getElementById('root')!

if (root.hasAttribute('data-prerendered')) {
  // Unsichtbar, aber mit Layout: Grafiken messen ihre Breite wie im sichtbaren Zustand (Supervision CF5).
  // Vor #root eingefügt: Bei doppelten ids findet getElementById zuerst die App, nicht den
  // vorgerenderten Inhalt, der gleich verschwindet (Inhaltsverzeichnis, Anker).
  const next = document.createElement('div')
  next.setAttribute('style', 'position:absolute;top:0;left:0;width:100%;visibility:hidden;pointer-events:none;z-index:-1')
  next.setAttribute('aria-hidden', 'true')
  next.inert = true // kein Fokus, keine Klicks, solange unsichtbar
  root.before(next)
  createRoot(next).render(app)
  void whenSettled(next).then(() => {
    const focus = focusKey(root)
    next.removeAttribute('style')
    next.removeAttribute('aria-hidden')
    next.inert = false
    root.replaceWith(next)
    next.id = 'root'
    if (focus) next.querySelector<HTMLElement>(focus)?.focus({ preventScroll: true })
    markReady(next)
  })
} else {
  createRoot(root).render(app)
  void whenSettled(root).then(() => markReady(root))
}
