// Start der App über vorgerendertem Inhalt (main.tsx): wann die App bereit ist, wann sie als gescheitert
// gilt, und die Hinweiszeile, wenn der vorgerenderte Inhalt stehen bleibt. Ohne React und ohne Kataloge,
// damit scripts/startup.test.mjs es direkt prüfen kann.

export const QUIET_MS = 150 // so lange muss alles ruhig sein
export const MAX_MS = 15_000 // spätestens dann entscheiden, damit die Seite bedienbar wird

// Merkmal des Fehlerzustands (layout/ErrorBoundary.tsx); auch das Vorrendern erkennt ihn daran
// (scripts/prerender-head.mjs, NOT_READY)
export const FAILED_ATTR = 'data-app-failed'

// Der Hauptinhalt selbst lädt noch oder meldet einen Datenfehler (App.tsx, auf der Startseite die
// Kennzahlen, HomePage.tsx); Platzhalter und Fehler in einem Teil einer Seite zählen nicht
export const MAIN_BUSY = '.app-body > [aria-busy="true"], .home-kpis > [aria-busy="true"]'
export const MAIN_ERROR = '.app-body > .state-error, .home-kpis > .state-error'

export interface StartState {
  failed: boolean // Fehlerzustand gezeichnet, Datenfehler als Hauptinhalt oder Fehler ausserhalb der Grenze
  empty: boolean // noch nichts gezeichnet
  mainBusy: boolean // der Hauptinhalt ist nur ein Platzhalter, und vorgerenderter Inhalt steht noch
  quietMs: number // so lange schon ruhig, -1: noch nicht
  waitedMs: number // seit dem Start
}

// failed: Der vorgerenderte Inhalt bleibt stehen. Nach MAX_MS gilt eine App mit Inhalt als bereit, auch
// wenn noch ein Nebenteil lädt; eine leere nie, und auf den Hauptinhalt wartet sie weiter.
export function startOutcome(s: StartState): 'wait' | 'ready' | 'failed' {
  if (s.failed) return 'failed'
  if (!s.empty && s.quietMs >= QUIET_MS) return 'ready'
  if (s.waitedMs < MAX_MS) return 'wait'
  if (s.empty) return 'failed'
  return s.mainBusy ? 'wait' : 'ready'
}

// Hinweiszeile im Fluss vor dem stehen gebliebenen Inhalt. Die Live-Region kommt leer in die Seite und
// bekommt den Satz erst danach, sonst lesen ihn Leseprogramme nicht vor. Der Fokus bleibt, wo er ist.
export function showStaticNote(root: HTMLElement, texts: { note: string; reload: string }, reload: () => void) {
  const doc = root.ownerDocument
  const bar = doc.createElement('div')
  bar.className = 'static-note'
  const wrap = doc.createElement('div')
  wrap.className = 'wrap'
  const status = doc.createElement('p')
  status.setAttribute('role', 'status')
  const button = doc.createElement('button')
  button.type = 'button'
  button.className = 'btn-outline'
  button.textContent = texts.reload
  button.addEventListener('click', reload)
  wrap.append(status, button)
  bar.append(wrap)
  root.before(bar)
  setTimeout(() => {
    status.textContent = texts.note
  }, 60)
}
