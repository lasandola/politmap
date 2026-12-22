import { StrictMode } from 'react'
import { type Root, createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { pendingLoads } from './data/load'
import { catalogs, isLang } from './i18n'
import { CrashScreen } from './layout/ErrorBoundary'
import { embedAnchor } from './lib/embed'
import { initKeep, settleStatic } from './lib/keep'
import { startedWell, watchPreloadErrors } from './lib/reload'
import { FAILED_ATTR, MAIN_BUSY, MAIN_ERROR, MAX_MS, QUIET_MS, showStaticNote, startOutcome } from './lib/startup'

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

// Scheitert die App beim ersten Laden, bleibt der vorgerenderte Inhalt stehen, mit einer Hinweiszeile
// darüber und ohne data-ready (Regeln in lib/startup.ts).

let crashed = false // Fehler ausserhalb der Fehlergrenze (layout/ErrorBoundary.tsx)

function whenSettled(el: HTMLElement): Promise<'ready' | 'failed'> {
  return new Promise((resolve) => {
    const start = performance.now()
    let quietSince = -1
    const tick = () => {
      const now = performance.now()
      const busy = pendingLoads() > 0 || el.querySelector('[aria-busy="true"]') !== null || !el.firstChild
      if (busy) quietSince = -1
      else if (quietSince < 0) quietSince = now
      const broken = crashed || el.querySelector(`[${FAILED_ATTR}], ${MAIN_ERROR}`) !== null
      const quietMs = quietSince < 0 ? -1 : now - quietSince
      const waitedMs = now - start
      const outcome = startOutcome({
        failed: keepStatic && broken,
        empty: !el.firstChild,
        mainBusy: keepStatic && el.querySelector(MAIN_BUSY) !== null,
        quietMs,
        waitedMs,
      })
      if (outcome === 'wait') return void setTimeout(tick, waitedMs < MAX_MS ? 30 : 250)
      if (!broken && quietMs >= QUIET_MS) startedWell()
      resolve(outcome)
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
const prerendered = root.hasAttribute('data-prerendered')
// Vorgerenderten Inhalt bei einem Fehler behalten, bis die App ihn ersetzt hat. Nicht in einer Einbettung:
// Dort ist er ausgeblendet (html.emb), die App zeigt ihren Fehlerzustand.
let keepStatic = prerendered && embedAnchor(location.search) === null
// Zurück oder Vor auf eine andere Seite, bevor die App übernommen hat: Der vorgerenderte Inhalt gehört nicht
// mehr zur Adresse, die App zeigt dann ihren Stand, auch «Lädt…» oder den Fehler.
const startPath = location.pathname
window.addEventListener('popstate', () => {
  if (!crashed && location.pathname !== startPath) keepStatic = false
})

// Wirft etwas ausserhalb der Fehlergrenze, baut React alles ab: dann den Fehlerzustand allein zeigen,
// ausser der vorgerenderte Inhalt steht noch. Auch gefangene Fehler gehen über reportError, damit
// Vorrendern und Überwachung sie sehen, jeder nur einmal: Fehlt ein Teil, scheitern mehrere Stellen an
// demselben Fehler (viz/stories/lazy.tsx).
const reported = new Set<unknown>()
function report(error: unknown) {
  if (reported.has(error)) return
  reported.add(error)
  reportError(error)
}

function start(el: HTMLElement): Root {
  const r = createRoot(el, {
    onCaughtError: report,
    onUncaughtError: (error) => {
      report(error)
      if (crashed) return
      crashed = true
      if (!keepStatic) setTimeout(() => r.render(<CrashScreen />))
    },
  })
  r.render(app)
  return r
}

if (prerendered) {
  // Unsichtbar, aber mit Layout: Grafiken messen ihre Breite wie im sichtbaren Zustand (Supervision CF5).
  // Vor #root eingefügt: Bei doppelten ids findet getElementById zuerst die App, nicht den
  // vorgerenderten Inhalt, der gleich verschwindet (Inhaltsverzeichnis, Anker).
  const next = document.createElement('div')
  next.setAttribute('style', 'position:absolute;top:0;left:0;width:100%;visibility:hidden;pointer-events:none;z-index:-1')
  next.setAttribute('aria-hidden', 'true')
  next.inert = true // kein Fokus, keine Klicks, solange unsichtbar
  root.before(next)
  const title = document.title
  const appRoot = start(next)
  void whenSettled(next).then((outcome) => {
    if (outcome === 'failed' && keepStatic) {
      appRoot.unmount()
      next.remove()
      document.title = title // die App kann ihn schon geändert haben
      const lang = document.documentElement.lang.slice(0, 2)
      const m = catalogs[isLang(lang) ? lang : 'de']
      showStaticNote(root, { note: m.state.staticNote, reload: m.state.reloadPage }, () => location.reload())
      settleStatic()
      return
    }
    keepStatic = false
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
  start(root)
  void whenSettled(root).then(() => markReady(root))
}
