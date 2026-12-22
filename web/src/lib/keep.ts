import { type SetStateAction, useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { KeepStore, filterId, keyOf, newKey, withKey } from './keepStore.ts'
import { settleHead } from './useBrandBox.ts'

// Verlauf merken (docs/ui.md, Navigation): Zurück und Vorwärts landen an derselben Stelle, mit denselben
// offenen Abschnitten wie beim Absprung, auch nach Neuladen. Jeder Verlaufseintrag trägt einen Schlüssel
// in history.state (lib/keepStore.ts); gemerkt werden dazu die Scrollhöhe und die Zustände aus useKept.
// Den Verlauf schreiben nur pushEntry und replaceEntry (navigate in lib/route.ts, Hinweis «Neu hier?»);
// wer die Adresse auf demselben Eintrag ändert, gibt history.state weiter. Flüchtige Bedienelemente
// (Menüs, Suche, Popover, angeheftete Tooltips) bleiben bei useState. Nach dem Setzen der Höhe bekommt
// der Link des Absprungs den Fokus zurück, wenn er sichtbar ist.

const STABLE_FRAMES = 3 // so viele Bilder ohne Höhenänderung, bevor die Höhe gesetzt wird
const WAIT_MS = 3000 // ohne Lade-Platzhalter spätestens dann setzen (Höhe kommt nicht zur Ruhe)
const PLACEHOLDER_MS = 15_000 // mit Lade-Platzhalter spätestens dann (wie main.tsx, MAX_MS)
const GUARD_MS = 1000 // so lange danach Höhenänderungen ausgleichen, solange niemand selbst scrollt
const JUMP_MS = 2000 // so lange gilt ein angeklickter Link als Absprung (navigate läuft teils verzögert)

const store = new KeepStore(() => (typeof sessionStorage === 'undefined' ? null : sessionStorage))
const listeners = new Set<() => void>()
let active = false // initKeep gelaufen (nur die Website, nicht der Editor)
let busy: () => boolean = () => false
let lastKey: string | null = null
let lastPath = ''
let restoring = 0 // Nummer der laufenden Wiederherstellung, 0: keine
let seq = 0
let frame = 0 // Bild der Wiederherstellung
let saveFrame = 0 // Bild des gedrosselten Sicherns beim Scrollen
let stopGuard: (() => void) | null = null
// Dieser Eintrag hat eine gemerkte Höhe, die gilt: bis zum nächsten neuen Eintrag oder bis jemand selbst
// scrollt oder tippt. Seiten, die später erscheinen, springen dann nicht zum Anker (keptScroll)
let kept = false
let fixed = false // die App ist gescheitert, der vorgerenderte Inhalt bleibt (settleStatic)
let focusPending = false // Link des Absprungs nach dem Setzen noch fokussieren
let jump: { f: string; keyboard: boolean; at: number } | null = null // zuletzt angeklickter Link

function emit() {
  for (const l of listeners) l()
}

function subscribe(onChange: () => void): () => void {
  listeners.add(onChange)
  return () => listeners.delete(onChange)
}

// Schlüssel des aktuellen Eintrags; ohne eigenen (gerade erst per Anker entstanden) der zuletzt bekannte
function currentKey(): string {
  if (typeof history === 'undefined') return ''
  return keyOf(history.state) ?? lastKey ?? ''
}

// Eintrag ohne Schlüssel (erster Aufruf, Sprung zu einem Anker): Schlüssel vergeben; bei einem Anker
// gelten die offenen Abschnitte des Eintrags davor weiter
function adopt() {
  let key = keyOf(history.state)
  if (!key) {
    key = newKey()
    store.copyValues(lastKey, key)
    history.replaceState(withKey(history.state, key), '')
    kept = false
  }
  lastKey = key
  lastPath = location.pathname
}

function saveScroll() {
  if (active && !restoring) store.setScroll(currentKey(), window.scrollY)
}

function stopRestore() {
  restoring = 0
  if (frame) cancelAnimationFrame(frame)
  frame = 0
  stopGuard?.()
  stopGuard = null
}

function placeholder(): boolean {
  return !!document.querySelector('.app-body [aria-busy="true"]')
}

// Bereit heisst: die aktuelle Seite zeigt keinen Lade-Platzhalter mehr und ist hoch genug für das Ziel.
// Offene Datenanfragen zählen nur, solange die Seite das Ziel noch nicht erreicht: Sie können auch von
// einer schon verlassenen Seite stammen.
function settled(y: number): boolean {
  if (placeholder()) return false
  const reachable = document.documentElement.scrollHeight - window.innerHeight >= y - 1
  return reachable || !busy()
}

// Link des Absprungs fokussieren, ohne zu scrollen: nur wenn er ganz im sichtbaren Bereich unter dem Kopf
// liegt und nichts anderes den Fokus hat. Fokusring nur, wenn der Absprung von der Tastatur kam.
function refocus() {
  if (!focusPending) return
  const e = store.get(currentKey())
  if (!e?.f) {
    focusPending = false
    return
  }
  const act = document.activeElement
  if (act && act !== document.body && act !== document.documentElement) {
    focusPending = false
    return
  }
  const root = document.getElementById('root')
  if (!root?.hasAttribute('data-ready')) return
  const top = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h')) || 0
  for (const a of root.querySelectorAll<HTMLAnchorElement>('a[href]')) {
    if (filterId(a.getAttribute('href') ?? '') !== e.f) continue
    const r = a.getBoundingClientRect()
    if (r.width === 0 || r.height === 0 || r.top < top || r.bottom > window.innerHeight) continue
    focusPending = false
    a.focus({ preventScroll: true, focusVisible: !!e.k } as FocusOptions)
    return
  }
}

function apply(y: number) {
  if (Math.abs(window.scrollY - y) > 1) window.scrollTo({ top: y, behavior: 'instant' })
}

// Nach dem Setzen: spätere Höhenänderungen (Schriften, Bilder, nachgeladene Abschnitte) und Sprünge
// anderer Skripte ausgleichen, bis GUARD_MS vorbei sind oder jemand selbst eingreift
function guard(token: number, y: number) {
  const fix = () => {
    if (restoring === token) apply(y)
  }
  const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(fix) : null
  ro?.observe(document.body)
  window.addEventListener('scroll', fix, { passive: true })
  const timer = window.setTimeout(() => {
    if (restoring !== token) return
    stopRestore()
    saveScroll()
    refocus()
    focusPending = false
  }, GUARD_MS)
  stopGuard = () => {
    ro?.disconnect()
    window.removeEventListener('scroll', fix)
    clearTimeout(timer)
  }
}

// Gemerkte Höhe setzen, sobald die Seite fertig ist: vorgerenderter Inhalt getauscht (main.tsx,
// data-ready), bereit (settled) und die Höhe einige Bilder lang ruhig
function restore(y: number) {
  stopRestore()
  const token = ++seq
  restoring = token
  kept = true
  focusPending = true
  let start = -1
  let lastH = -1
  let stable = 0
  const tick = () => {
    frame = 0
    if (restoring !== token) return
    const now = performance.now()
    // Die Wartezeit läuft erst ab dem Tausch des vorgerenderten Inhalts
    if (start >= 0 || document.getElementById('root')?.hasAttribute('data-ready')) {
      if (start < 0) start = now
      const h = document.documentElement.scrollHeight
      stable = h === lastH ? stable + 1 : 0
      lastH = h
      const limit = placeholder() ? PLACEHOLDER_MS : WAIT_MS
      if ((stable >= STABLE_FRAMES && settled(y)) || now - start >= limit) {
        apply(y)
        settleHead()
        guard(token, y)
        refocus()
        return
      }
    }
    frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
}

// Die App startet nicht, der vorgerenderte Inhalt bleibt stehen (main.tsx): data-ready kommt nie. Gemerkte
// Höhe einmal setzen, falls noch niemand selbst gescrollt hat, danach stellt der Browser wieder her.
// Gemerkt wird die Höhe weiter, für das nächste Laden.
export function settleStatic() {
  fixed = true
  const y = restoring ? store.scroll(currentKey()) : undefined
  stopRestore()
  focusPending = false
  if (y != null) apply(y)
  try {
    history.scrollRestoration = 'auto'
  } catch {
    // ältere Browser kennen nur das eigene Wiederherstellen
  }
}

// Hat dieser Eintrag eine gemerkte Höhe (Zurück, Vorwärts, Neuladen), die noch gilt? Dann springen Seiten
// beim Anlegen nicht zum Anker der Adresse, auch wenn sie erst nach dem Setzen erscheinen: die gemerkte
// Stelle gewinnt, bis zum nächsten neuen Eintrag oder bis jemand selbst scrollt
export function keptScroll(): boolean {
  return kept
}

// Einmal beim Start der Website (main.tsx), vor dem ersten Zeichnen
export function initKeep(opts: { busy: () => boolean }) {
  if (active || typeof window === 'undefined') return
  active = true
  busy = opts.busy
  try {
    history.scrollRestoration = 'manual'
  } catch {
    // ältere Browser: dann stellt der Browser selbst wieder her
  }
  adopt()
  const y = store.scroll(currentKey())
  if (y != null) restore(y)

  window.addEventListener(
    'scroll',
    () => {
      if (!saveFrame && !restoring) {
        saveFrame = requestAnimationFrame(() => {
          saveFrame = 0
          saveScroll()
        })
      }
    },
    { passive: true },
  )
  window.addEventListener('popstate', () => {
    const fromPath = lastPath
    if (fixed) {
      // Zurück auf eine andere Seite (Eintrag aus der Zeit vor dem Neuladen): Ohne App zeigt sie nur ein
      // neues Laden. Vorher nichts mehr sichern, die Höhe gehört noch zur alten Seite.
      if (location.pathname !== fromPath) {
        active = false
        location.reload()
      } else adopt()
      return
    }
    stopRestore()
    kept = false
    focusPending = false
    adopt()
    emit()
    const y = store.scroll(currentKey())
    if (y != null) restore(y)
    else if (location.pathname !== fromPath && !location.hash) window.scrollTo({ top: 0, behavior: 'instant' })
  })
  window.addEventListener('hashchange', () => {
    if (keyOf(history.state)) return
    adopt()
    emit()
  })
  // Wer selbst scrollt oder tippt, beendet die Wiederherstellung; die gemerkte Stelle gilt dann nicht mehr
  const own = () => {
    kept = false
    focusPending = false
    if (!restoring) return
    stopRestore()
    saveScroll()
  }
  for (const e of ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const) window.addEventListener(e, own, { capture: true, passive: true })
  // Angeklickter Link (Maus, Finger oder Eingabetaste): Absprung für pushEntry, als Prüfwert der Adresse
  document.addEventListener(
    'click',
    (e) => {
      const a = e.target instanceof Element ? e.target.closest('a[href]') : null
      const href = a?.getAttribute('href')
      jump = href ? { f: filterId(href), keyboard: e.detail === 0, at: performance.now() } : null
    },
    { capture: true },
  )
  const flush = () => {
    saveScroll()
    store.flush()
  }
  window.addEventListener('pagehide', flush)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flush()
  })
}

// Fokussierter Link ohne Klick (Tastatur ohne click-Ereignis): als Tastatur-Absprung
function fromFocus(): { f: string; keyboard: boolean } | null {
  const el = document.activeElement
  const href = el instanceof HTMLAnchorElement ? el.getAttribute('href') : null
  return href ? { f: filterId(href), keyboard: true } : null
}

// Neuer Verlaufseintrag (Seitenwechsel): Stelle des alten Eintrags sichern, der neue beginnt leer
// Merkt dazu den Link des Absprungs (zuletzt angeklickt, sonst der fokussierte), damit Zurück ihn wieder
// fokussiert
export function pushEntry(state: unknown, url: string | URL) {
  if (active) {
    stopRestore()
    saveScroll()
    const j = jump && performance.now() - jump.at < JUMP_MS ? jump : fromFocus()
    store.setFocus(currentKey(), j?.f ?? null, j?.keyboard ?? false)
    store.flush()
  }
  jump = null
  kept = false
  focusPending = false
  const key = newKey()
  history.pushState(withKey(state, key), '', url)
  lastKey = key
  lastPath = location.pathname
  emit()
}

// Eintrag ersetzen (Weiterleitung auf eine andere Seite): beginnt leer wie ein neuer
export function replaceEntry(state: unknown, url: string | URL) {
  if (active) stopRestore()
  kept = false
  focusPending = false
  const key = newKey()
  history.replaceState(withKey(state, key), '', url)
  lastKey = key
  lastPath = location.pathname
  emit()
}

// Wie useState, aber pro Verlaufseintrag gemerkt: Zurück zeigt denselben Zustand wie beim Absprung,
// eine neue Seite beginnt mit initial. id eindeutig auf der Seite (z. B. 'biz:stations'); der Wert muss
// als JSON speicherbar sein (keine Set oder Map).
export function useKept<T>(id: string, initial: T | (() => T)): [T, (next: SetStateAction<T>) => void] {
  const [init] = useState(initial)
  const kept = useSyncExternalStore(
    subscribe,
    () => store.value(currentKey(), id),
    () => undefined,
  )
  const value = kept === undefined ? init : (kept as T)
  const set = useCallback(
    (next: SetStateAction<T>) => {
      const key = currentKey()
      const prev = store.value(key, id)
      const base = prev === undefined ? init : (prev as T)
      const v = typeof next === 'function' ? (next as (p: T) => T)(base) : next
      if (Object.is(v, base)) return
      store.setValue(key, id, v)
      store.flush()
      emit()
    },
    [id, init],
  )
  return [value, set]
}

// Gemerkte Werte, die von einem Filter abhängen (id `${scope}|${Prüfwert}:…`): Gibt den Anfang der ids
// zum aktuellen Filter zurück und verwirft auf diesem Eintrag die Werte aller anderen Filter derselben
// Gruppe. So beginnt ein neuer Filter nach Standard, auch beim Wechsel zurück zu einem früheren Filter;
// Zurück zu einem anderen Eintrag zeigt dessen Stand.
export function useKeptFilter(scope: string, filter: string): string {
  const prefix = `${scope}|${filterId(filter)}:`
  useEffect(() => {
    if (store.dropValues(currentKey(), (id) => id.startsWith(`${scope}|`) && !id.startsWith(prefix))) {
      store.flush()
      emit()
    }
  }, [scope, prefix])
  return prefix
}
