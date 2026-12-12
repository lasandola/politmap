// Neue Version nach einem Upload: Ein offener Tab kennt noch die alten Hash-Namen in assets/.
// Fehlt ein nachgeladener Teil (404), lädt die Seite einmal neu und holt so die neue index.html.
// Eine Sperre in sessionStorage verhindert eine Schleife, wenn die Datei wirklich fehlt.

const KEY = 'politmap:reload-at'
const LOCK_MS = 60_000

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
      store.setItem(KEY, String(now))
    } catch {
      return false // ohne sessionStorage keine Sperre, also kein Neuladen
    }
    reloading = true
    deps.reload()
    return true
  }

  // Bei Neuladen offen bleiben: Der Suspense-Platzhalter steht, bis die neue Seite kommt.
  function orReload<T>(p: Promise<T>): Promise<T> {
    return p.catch((err: unknown) => {
      if (reloadForNewVersion()) return new Promise<T>(() => {})
      throw err
    })
  }

  return { reloadForNewVersion, orReload }
}

const browser = createReloader({
  storage: () => window.sessionStorage,
  reload: () => window.location.reload(),
  now: () => Date.now(),
  online: () => navigator.onLine !== false,
})

export const reloadForNewVersion = browser.reloadForNewVersion
export const orReload = browser.orReload

// Vite meldet fehlgeschlagenes Vorladen über dieses Ereignis; preventDefault unterdrückt den Fehler.
export function watchPreloadErrors(): void {
  window.addEventListener('vite:preloadError', (event) => {
    if (reloadForNewVersion()) event.preventDefault()
  })
}
