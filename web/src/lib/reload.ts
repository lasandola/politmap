// Neue Version nach einem Upload: Ein offener Tab kennt noch die alten Hash-Namen in assets/.
// Fehlt ein nachgeladener Teil (404), lädt die Seite einmal neu und holt so die neue index.html.
// Eine Sperre in sessionStorage verhindert eine Schleife, wenn die Datei wirklich fehlt. Scheitert sie jedes
// Mal erst nach Ablauf der Sperre, endet die Schleife nach MAX_RELOADS; ein ruhiger Start (main.tsx) zählt neu.

const KEY = 'politmap:reload-at'
const COUNT_KEY = 'politmap:reload-count'
const LOCK_MS = 60_000
const MAX_RELOADS = 3

type Storage = Pick<globalThis.Storage, 'getItem' | 'setItem'>

export interface ReloadDeps {
  storage: () => Storage // darf werfen (Privatmodus, Einbettung)
  reload: () => void
  now: () => number
  online?: () => boolean // ohne Netz hilft Neuladen nicht, der Browser zeigte seine Fehlerseite
}

export function createReloader(deps: ReloadDeps) {
  let reloading = false

  function reloadForNewVersion(): boolean {
    if (reloading) return true
    if (deps.online && !deps.online()) return false
    try {
      const store = deps.storage()
      const now = deps.now()
      const last = Number(store.getItem(KEY))
      if (Number.isFinite(last) && last > 0 && now - last < LOCK_MS) return false
      const count = Number(store.getItem(COUNT_KEY)) || 0
      if (count >= MAX_RELOADS) return false
      store.setItem(COUNT_KEY, String(count + 1))
      store.setItem(KEY, String(now))
    } catch {
      return false // ohne sessionStorage keine Sperre, also kein Neuladen
    }
    reloading = true
    deps.reload()
    return true
  }

  // Start gelungen, nichts lädt mehr: die Zahl der Neuladungen beginnt wieder bei null
  function startedWell() {
    try {
      const store = deps.storage()
      if (store.getItem(COUNT_KEY)) store.setItem(COUNT_KEY, '0')
    } catch {
      // ohne sessionStorage gibt es auch kein Neuladen
    }
  }

  // Bei Neuladen offen bleiben: Der Suspense-Platzhalter steht, bis die neue Seite kommt.
  function orReload<T>(p: Promise<T>): Promise<T> {
    const open = () => new Promise<T>(() => {})
    return p.then(
      // preventDefault auf vite:preloadError (unten) lässt import() leer enden statt scheitern
      (v) => (v === undefined && reloading ? open() : v),
      (err: unknown) => {
        if (reloadForNewVersion()) return open()
        throw err
      },
    )
  }

  return { reloadForNewVersion, startedWell, orReload }
}

const browser = createReloader({
  storage: () => window.sessionStorage,
  reload: () => window.location.reload(),
  now: () => Date.now(),
  online: () => navigator.onLine !== false,
})

export const reloadForNewVersion = browser.reloadForNewVersion
export const startedWell = browser.startedWell
export const orReload = browser.orReload

// Vite meldet fehlgeschlagenes Vorladen über dieses Ereignis; preventDefault unterdrückt den Fehler.
export function watchPreloadErrors(): void {
  window.addEventListener('vite:preloadError', (event) => {
    if (reloadForNewVersion()) event.preventDefault()
  })
}
