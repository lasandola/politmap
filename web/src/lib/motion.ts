import { useSyncExternalStore } from 'react'

// Bewegung (docs/ui.md, Abschnitt «Bewegung», A104): eine Stelle für «Bewegung reduzieren», für
// automatisierte Browser und für Seitenwechsel als View Transition. Die Dauern stehen als Tokens in
// styles.css (--motion-*); hier nur, ob sich etwas bewegen darf.

const REDUCE = '(prefers-reduced-motion: reduce)'

// «Bewegung reduzieren» im System gewählt
export function prefersReducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia(REDUCE).matches
}

// Einbettungen (?theme=, ?embed=, iframe) und automatisierte Browser (Vorrendern, Überwachung,
// Bildvergleiche) zeigen immer das Endbild, ohne Bewegung und ohne Einführung
export function automated(): boolean {
  if (typeof window === 'undefined') return true
  const q = new URLSearchParams(location.search)
  return q.has('theme') || q.has('embed') || window.self !== window.top || navigator.webdriver === true
}

function subscribe(onChange: () => void): () => void {
  if (typeof matchMedia !== 'function') return () => {}
  const q = matchMedia(REDUCE)
  q.addEventListener('change', onChange)
  return () => q.removeEventListener('change', onChange)
}

// Für Komponenten: folgt einer Änderung der Einstellung, ohne neu zu laden. automated ändert sich
// während eines Besuchs nicht.
export function useMotion(): { reduced: boolean; automated: boolean } {
  const reduced = useSyncExternalStore(subscribe, prefersReducedMotion, () => true)
  return { reduced, automated: automated() }
}

// Darf sich gerade etwas bewegen? Nein bei «Bewegung reduzieren» und in automatisierten Browsern
export function motionAllowed(): boolean {
  return !prefersReducedMotion() && !automated()
}

// Name des geteilten Elements eines Seitenwechsels (B7): das angetippte Element auf der alten Seite
// trägt ihn bis zum Bild des alten Zustands, die Gegenseite auf der neuen Seite nur im neuen Bild.
// Die Gegenseite trägt dazu das Attribut SHARED_TARGET (z. B. das Musterzeichen im Kopf der
// Abstimmung); den Namen setzt nur withViewTransition, und nur für einen Wechsel mit from.
export const SHARED_NAME = 'vt-shared'
export const SHARED_TARGET = 'data-vt-target'

// Wert eines Tokens aus styles.css (:root), z. B. '--ease-move'; Dauern in ms (0 bei reduzierter
// Bewegung, Sammelblock). Für Bewegungen mit der Web Animations API, damit die Werte nur dort stehen.
export function motionToken(name: string): string {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

export function motionMs(name: string): number {
  const v = motionToken(name)
  const n = parseFloat(v)
  if (!Number.isFinite(n)) return 0
  return v.endsWith('ms') ? n : v.endsWith('s') ? n * 1000 : n
}

export interface ViewTransitionOptions {
  // Angetipptes Element, das als geteiltes Element zur neuen Seite wandert (B7)
  from?: Element | null
  // Elemente, die stehen bleiben sollen: Selektor und fester Name. Sie bekommen den Namen nur, wenn
  // sie vorher sichtbar sind und danach am selben Ort stehen; sonst gehören sie zur Überblendung.
  keep?: readonly (readonly [selector: string, name: string])[]
  // Ist die neue Ansicht fertig (keine Lade-Platzhalter)? Bis dahin bleibt das alte Bild stehen,
  // höchstens waitMs lang.
  ready?: () => boolean
  waitMs?: number
}

type Snapshot = { el: HTMLElement; name: string; x: number; y: number }

function visible(r: DOMRect): boolean {
  return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight
}

function setName(el: Element, name: string) {
  ;(el as HTMLElement).style.setProperty('view-transition-name', name)
}

function clearName(el: Element) {
  const h = el as HTMLElement
  h.style.removeProperty('view-transition-name')
  if (!h.style.length) h.removeAttribute('style')
}

// Formen in einem SVG (z. B. ein Kästchen der Reise) kann der Browser nicht einzeln als geteiltes
// Element abbilden: dann trägt ein Stellvertreter in Lage und Füllfarbe der Form den Namen, nur bis
// das alte Bild steht
function shareable(el: Element): { el: Element; remove?: () => void } {
  if (!(el instanceof SVGElement) || el instanceof SVGSVGElement) return { el }
  const r = el.getBoundingClientRect()
  const d = document.createElement('div')
  const set = (k: string, v: string) => d.style.setProperty(k, v)
  set('position', 'fixed')
  set('left', `${r.left}px`)
  set('top', `${r.top}px`)
  set('width', `${r.width}px`)
  set('height', `${r.height}px`)
  set('background', getComputedStyle(el).fill)
  set('border-radius', '2px')
  set('pointer-events', 'none')
  d.setAttribute('aria-hidden', 'true')
  document.body.append(d)
  return { el: d, remove: () => d.remove() }
}

function waitUntil(ready: () => boolean, ms: number): Promise<void> {
  return new Promise((resolve) => {
    const start = performance.now()
    const tick = () => {
      if (ready() || performance.now() - start >= ms) resolve()
      else setTimeout(tick, 16)
    }
    tick()
  })
}

// Zustandswechsel als View Transition, wenn der Browser sie kennt und Bewegung erlaubt ist; sonst
// sofort. update() muss den neuen Zustand synchron in den DOM schreiben (React: flushSync).
export function withViewTransition(update: () => void, opts: ViewTransitionOptions = {}): void {
  if (typeof document === 'undefined' || typeof document.startViewTransition !== 'function' || !motionAllowed()) {
    update()
    return
  }
  const named: HTMLElement[] = []
  const before: Snapshot[] = []
  // Ein Name darf nur einmal vorkommen, sonst bricht der Wechsel ab: Reste eines unterbrochenen
  // Wechsels zuerst lösen
  if (opts.from) for (const el of document.querySelectorAll<HTMLElement>('[style*="view-transition-name"]')) if (el.style.getPropertyValue('view-transition-name') === SHARED_NAME) clearName(el)
  for (const [selector, name] of opts.keep ?? []) {
    const el = document.querySelector<HTMLElement>(selector)
    if (!el) continue
    const r = el.getBoundingClientRect()
    if (!visible(r)) continue
    setName(el, name)
    named.push(el)
    before.push({ el, name, x: r.left, y: r.top })
  }
  const from = opts.from ? shareable(opts.from) : null
  if (from) {
    setName(from.el, SHARED_NAME)
    named.push(from.el as HTMLElement)
  }
  const cleanup = () => {
    for (const el of named) clearName(el)
    from?.remove?.()
  }
  let transition: ViewTransition
  try {
    transition = document.startViewTransition(async () => {
      // Das geteilte Element gehört nur zum alten Bild
      if (from) {
        clearName(from.el)
        from.remove?.()
      }
      update()
      if (opts.ready) await waitUntil(opts.ready, opts.waitMs ?? 400)
      // Gegenseite des geteilten Elements (B7): nur sichtbar, sonst blendet das alte Element aus
      if (from) {
        const target = document.querySelector<HTMLElement>(`[${SHARED_TARGET}]`)
        if (target && visible(target.getBoundingClientRect())) {
          setName(target, SHARED_NAME)
          named.push(target)
        }
      }
      // Stehen bleibt nur, was am selben Ort steht; ein anderes Element mit demselben Selektor
      // (neue Seite) übernimmt dann den Namen
      for (const b of before) {
        const sel = opts.keep?.find(([, n]) => n === b.name)?.[0]
        const now = sel ? document.querySelector<HTMLElement>(sel) : null
        if (now !== b.el) clearName(b.el)
        if (!now) continue
        const r = now.getBoundingClientRect()
        if (Math.abs(r.left - b.x) < 1 && Math.abs(r.top - b.y) < 1) {
          setName(now, b.name)
          named.push(now)
        } else clearName(now)
      }
    })
  } catch {
    cleanup()
    update()
    return
  }
  transition.finished.finally(cleanup).catch(() => {})
}
