import { type RefObject, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { GlideMemory, type SwitchKind, type Values, between, differs } from './glideMemory.ts'
import { motionAllowed } from './motion.ts'
import { NAV_EVENT } from './route.ts'

// Gleiten der Marken beim Wechsel von Rat, Session oder Zeitraum (docs/ui.md, Bewegung; B1, B2).
// Die Seite zeichnet immer das Endbild (Vorrendern, reduzierte Bewegung). Erst danach legt das Skript
// eine Bewegung per Web Animations API darüber: vom alten Wert, als Versatz zur neuen Lage, bis
// «none» (FLIP). Nur transform und opacity. Liegt die Grafik ausserhalb des Bildschirms, wartet die
// Bewegung, bis sie sichtbar wird (einmal). Ein neuer Wechsel mitten im Gleiten startet vom Stand,
// den die Marke gerade zeigt.

export const memory = new GlideMemory(typeof location === 'undefined' ? null : location.pathname)

if (typeof window !== 'undefined') {
  const track = () => memory.track(location.pathname)
  window.addEventListener(NAV_EVENT, track)
  window.addEventListener('popstate', track)
}

// Dauer eines Tokens in ms (styles.css, bei reduzierter Bewegung 0)
function token(name: string): number {
  if (typeof document === 'undefined') return 0
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  const n = parseFloat(v)
  return Number.isFinite(n) ? (v.endsWith('ms') ? n : n * 1000) : 0
}

function easing(name: string, fallback: string): string {
  const v = typeof document === 'undefined' ? '' : getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return v || fallback
}

type Mark = HTMLElement | SVGElement

export interface GlideOptions {
  // Grafik und Vergleichbarkeit, z. B. «band|nr|g.s|legislature»; null: kein Gedächtnis, keine Bewegung
  slot: string | null
  // Werte je Marke (data-glide="key") aus den Daten; fehlt einer, misst measure() die Lage im Layout
  values?: Record<string, number[]>
  measure?: (el: Mark) => number[]
  // Versatz der Marke beim alten Wert gegenüber der neuen Lage; null: diese Marke gleitet nicht
  offset: (el: Mark, from: number[], to: number[]) => string | null
  // Lage der Grafik, etwa die Breite: ändert sie sich mitten im Gleiten, rechnet der Weg neu
  geometry?: unknown
  // Marken ohne alten Wert blenden ein, wenn die Grafik vorher da war (z. B. Fraktion nur in einem Rat)
  enter?: boolean
  // Schon gelesene Werte der vorigen Seite (useGlidePrevious), wenn die Grafik sie vor dem Zeichnen braucht
  prev?: Values | null
}

// Werte der vorigen Seite für eine Grafik, beim Anlegen festgehalten (etwa um die Skala auf die
// Vorher-Marke auszulegen); danach an useGlide als prev weitergeben
export function useGlidePrevious(slot: string | null): Values | null {
  const [prev] = useState(() => memory.recall(slot))
  return prev
}

interface Run {
  el: Mark
  anim: Animation
  from: number[]
  to: number[]
}

function progress(a: Animation): number {
  const p = a.effect?.getComputedTiming().progress
  return a.playState === 'finished' ? 1 : (p ?? 0)
}

// Gibt die Werte der vorigen Seite zurück (für die Vorher-Marke), beim Anlegen festgehalten: Sie bleibt
// bis zum nächsten Wechsel, auch ohne Bewegung.
export function useGlide(ref: RefObject<Element | null>, opts: GlideOptions): Values | null {
  const own = useGlidePrevious(opts.prev === undefined ? opts.slot : null)
  const prev = opts.prev === undefined ? own : opts.prev
  const optsRef = useRef(opts)
  // Neueste Angaben für die Effekte (vor dem Zeichnen der Bewegung gesetzt)
  useLayoutEffect(() => {
    optsRef.current = opts
  })
  const last = useRef<Values | null>(null)
  const runs = useRef(new Map<string, Run>())
  const geo = useRef<unknown>(opts.geometry)
  const waiting = useRef<Animation[]>([])
  const io = useRef<IntersectionObserver | null>(null)

  useLayoutEffect(() => {
    const root = ref.current
    const o = optsRef.current
    if (!root || !o.slot) return
    const els: Mark[] = [...(root.matches('[data-glide]') ? [root as Mark] : []), ...root.querySelectorAll<Mark>('[data-glide]')]
    const now: Values = new Map()
    for (const el of els) {
      const key = el.getAttribute('data-glide') ?? ''
      now.set(key, o.values?.[key] ?? o.measure?.(el) ?? [])
    }
    const first = last.current === null
    const geoChanged = geo.current !== o.geometry
    geo.current = o.geometry
    const allowed = motionAllowed()
    const dur = allowed ? token('--motion-data') : 0
    const ease = easing('--ease-move', 'cubic-bezier(0.5, 0, 0.2, 1)')
    const rect = root.getBoundingClientRect()
    const visible = rect.bottom > 0 && rect.top < innerHeight

    const start = (key: string, el: Mark, from: number[], to: number[], ms: number, hold: boolean) => {
      const off = o.offset(el, from, to)
      if (off == null || ms <= 0) return
      const anim = el.animate([{ transform: off }, { transform: 'none' }], { duration: ms, easing: ease, fill: 'backwards' })
      runs.current.set(key, { el, anim, from, to })
      anim.finished.then(() => runs.current.get(key)?.anim === anim && runs.current.delete(key)).catch(() => {})
      if (hold) {
        anim.pause()
        waiting.current.push(anim)
      }
    }

    for (const el of els) {
      const key = el.getAttribute('data-glide') ?? ''
      const to = now.get(key) ?? []
      const run = runs.current.get(key)
      if (run && run.el === el && run.anim.playState !== 'finished') {
        const sameTarget = !differs(run.to, to)
        if (sameTarget && !geoChanged) continue
        // Neuer Wert oder neue Lage mitten im Gleiten: vom aktuellen Stand weiter
        const p = progress(run.anim)
        const at = between(run.from, run.to, p)
        const left = sameTarget ? Math.max(0, (1 - p) * dur) : dur
        const paused = run.anim.playState === 'paused'
        run.anim.cancel()
        runs.current.delete(key)
        waiting.current = waiting.current.filter((a) => a !== run.anim)
        start(key, el, at, to, left, paused)
        continue
      }
      const from = first ? prev?.get(key) : last.current?.get(key)
      if (!dur) continue
      if (from && differs(from, to)) start(key, el, from, to, dur, first && !visible)
      else if (!from && first && prev && o.enter) {
        // Neu am Ziel: einblenden, nachdem das Wegfallende weg ist
        const anim = el.animate([{ opacity: 0 }, { opacity: 1 }], {
          duration: token('--motion-switch'),
          delay: token('--motion-feedback'),
          easing: easing('--ease-out', 'ease-out'),
          fill: 'backwards',
        })
        if (!visible) {
          anim.pause()
          waiting.current.push(anim)
        }
      }
    }

    if (!io.current && waiting.current.length && typeof IntersectionObserver === 'function') {
      io.current = new IntersectionObserver(
        (entries) => {
          if (!entries.some((e) => e.isIntersecting)) return
          for (const a of waiting.current) if (a.playState === 'paused') a.play()
          waiting.current = []
          io.current?.disconnect()
        },
        { threshold: 0.15 },
      )
      io.current.observe(root)
    }
    last.current = now
    memory.record(o.slot, now)
  })

  // Beim Abbauen (Wechsel, dazwischen «Lädt…»): den Stand mitten im Gleiten merken, damit die neue
  // Seite von dort weitergleitet
  useLayoutEffect(() => {
    const live = runs.current
    return () => {
      io.current?.disconnect()
      io.current = null
      const slot = optsRef.current.slot
      const vals = new Map(last.current ?? [])
      for (const [key, run] of live) {
        vals.set(key, between(run.from, run.to, progress(run.anim)))
        run.anim.cancel()
      }
      live.clear()
      waiting.current = []
      // Wird dieselbe Grafik wieder angelegt (StrictMode in der Entwicklung), beginnt sie von vorn
      last.current = null
      if (slot && vals.size) memory.update(slot, vals)
    }
  }, [])

  return prev
}

// Art des Wechsels, der auf diese Seite führte, beim Anlegen festgehalten
export function useSwitchKind(): SwitchKind {
  const [kind] = useState(() => memory.switchKind())
  return kind
}

// Ganzer Block blendet über, wenn der Rat wechselte (Muster sind je Rat eigene, B1): kein Gleiten
export function useSwitchFade(ref: RefObject<Element | null>, on: SwitchKind = 'council') {
  const kind = useSwitchKind()
  useLayoutEffect(() => {
    const el = ref.current
    if (!el || kind !== on || !motionAllowed()) return
    const r = el.getBoundingClientRect()
    if (r.bottom <= 0 || r.top >= innerHeight) return
    const anim = el.animate([{ opacity: 0 }, { opacity: 1 }], {
      duration: token('--motion-switch'),
      delay: token('--motion-feedback'),
      easing: easing('--ease-out', 'ease-out'),
      fill: 'backwards',
    })
    return () => anim.cancel()
  }, [ref, kind, on])
}

// Höfliche Live-Region für Rat- und Sessionwechsel (eine für die ganze Seite, ausserhalb des
// Inhalts, damit sie den Wechsel überdauert und Leseprogramme die Änderung hören)
let said = ''
const listeners = new Set<() => void>()
function setSaid(text: string) {
  said = text
  for (const f of listeners) f()
}

export function announce(text: string) {
  // Erst leeren, dann setzen: Auch derselbe Satz wird nochmals vorgelesen
  setSaid('')
  setTimeout(() => setSaid(text), 60)
}

export function useAnnounced(): string {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f)
      return () => listeners.delete(f)
    },
    () => said,
    () => '',
  )
}

// Liest nach einem Wechsel von Rat, Session oder Zeitraum den neuen ersten Satz vor, einmal
export function useSwitchAnnounce(text: string | null) {
  const kind = useSwitchKind()
  const done = useRef(false)
  useEffect(() => {
    if (done.current || !kind || !text) return
    done.current = true
    announce(text)
  }, [kind, text])
}
