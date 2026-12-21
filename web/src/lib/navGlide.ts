import { type RefObject, useLayoutEffect, useRef } from 'react'
import { motionAllowed, motionEase, motionMs } from './motion.ts'

// Auswahl der Navigation gleitet (docs/ui.md, Bewegung): Pille im Kopf und getönte Fläche in der
// Tab-Leiste sind das ::before des aktuellen Links (styles.css, --nav-on). Gezeichnet ist immer das
// Endbild; wechselt die Seite, legt das Skript per Web Animations API den Weg vom alten zum neuen Link
// darüber. Jeder Link, unter dem die Fläche gerade durchläuft, bekommt im selben Mass die Schriftfarbe
// der Auswahl (--nav-on 0 bis 1), auch ein übersprungener in der Mitte. Ohne Vorgänger blendet die Fläche
// ein, ohne Nachfolger aus. Ein Wechsel mitten im Gleiten startet vom aktuellen Stand.

export interface Box {
  x: number
  y: number
  w: number
  h: number
}

// Lage der Fläche gegenüber ihrer Ruhelage (Ursprung oben links) und ihre Deckkraft
export interface Pose {
  dx: number
  dy: number
  sx: number
  sy: number
  o: number
}

export const REST: Pose = { dx: 0, dy: 0, sx: 1, sy: 1, o: 1 }
const STEPS = 16 // Stützstellen für Schriftfarbe und Rundung

export function poseFrom(from: Box, to: Box, o = 1): Pose {
  return { dx: from.x - to.x, dy: from.y - to.y, sx: from.w / to.w, sy: from.h / to.h, o }
}

export function mixPose(a: Pose, b: Pose, p: number): Pose {
  const m = (x: number, y: number) => x + (y - x) * p
  return { dx: m(a.dx, b.dx), dy: m(a.dy, b.dy), sx: m(a.sx, b.sx), sy: m(a.sy, b.sy), o: m(a.o, b.o) }
}

export function place(rest: Box, pose: Pose): Box {
  return { x: rest.x + pose.dx, y: rest.y + pose.dy, w: rest.w * pose.sx, h: rest.h * pose.sy }
}

// Anteil der Breite eines Links, der auf der Fläche liegt
export function coverage(area: Box, link: Box): number {
  if (link.w <= 0) return 0
  const over = Math.min(area.x + area.w, link.x + link.w) - Math.max(area.x, link.x)
  return Math.min(1, Math.max(0, over / link.w))
}

// Schriftfarbe eines Links entlang des Wegs (--nav-on), je Stützstelle
export function inkSteps(rest: Box, from: Pose, to: Pose, link: Box, steps = STEPS): number[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const pose = mixPose(from, to, i / steps)
    return Math.round(coverage(place(rest, pose), link) * pose.o * 1000) / 1000
  })
}

// Rundung, die trotz Strecken rund bleibt
export function radiusSteps(r: number, from: Pose, to: Pose, steps = STEPS): string[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const { sx, sy } = mixPose(from, to, i / steps)
    return `${(r / sx).toFixed(2)}px / ${(r / sy).toFixed(2)}px`
  })
}

export function transformOf(p: Pose): string {
  return `translate(${p.dx}px, ${p.dy}px) scale(${p.sx}, ${p.sy})`
}

interface Run {
  el: HTMLElement // Link, dessen ::before sich bewegt
  main: Animation
  all: Animation[]
  from: Pose
  to: Pose
}

// Fläche eines Links in Ruhe, gegenüber der Navigation (scrollt und klebt mit)
function areaBox(el: HTMLElement, origin: DOMRect): Box {
  const r = el.getBoundingClientRect()
  const cs = getComputedStyle(el, '::before')
  return { x: r.left - origin.left + (parseFloat(cs.left) || 0), y: r.top - origin.top + (parseFloat(cs.top) || 0), w: parseFloat(cs.width) || r.width, h: parseFloat(cs.height) || r.height }
}

// Stand der Fläche jetzt: unterwegs, ausblendend oder in Ruhe
function current(run: Run | null, last: HTMLElement | null): { el: HTMLElement; pose: Pose } | null {
  const p = run && run.main.playState !== 'finished' ? run.main.effect?.getComputedTiming().progress : null
  if (run && p != null) return { el: run.el, pose: mixPose(run.from, run.to, p) }
  return last ? { el: last, pose: REST } : null
}

export function useNavGlide(ref: RefObject<HTMLElement | null>, active: string | null) {
  const last = useRef<HTMLElement | null | undefined>(undefined)
  const running = useRef<Run | null>(null)
  useLayoutEffect(() => {
    const nav = ref.current
    if (!nav) return
    const next = nav.querySelector<HTMLElement>('[aria-current="page"]')
    const first = last.current === undefined
    const old = last.current ?? null
    last.current = next
    if (first || next === old) return
    const now = current(running.current, old)
    for (const a of running.current?.all ?? []) a.cancel()
    running.current = null
    const el = next ?? now?.el
    const origin = nav.getBoundingClientRect()
    // Ausgeblendet (Menü am Handy, Tab-Leiste am Desktop) oder keine Bewegung erlaubt: Endbild
    if (!el || !origin.width || !motionAllowed() || typeof el.animate !== 'function') return
    const rest = areaBox(el, origin)
    const start: Pose = now ? (now.el === el ? now.pose : poseFrom(place(areaBox(now.el, origin), now.pose), rest, now.pose.o)) : { ...REST, o: 0 }
    const end: Pose = next ? REST : { ...start, o: 0 }
    const time = { duration: motionMs('--motion-switch'), easing: motionEase('--ease-move') }
    const area = { ...time, pseudoElement: '::before' }
    try {
      const main = el.animate({ transform: [transformOf(start), transformOf(end)], opacity: [start.o, end.o] }, area)
      const all = [main]
      running.current = { el, main, all, from: start, to: end }
      const r = Math.min(parseFloat(getComputedStyle(el, '::before').borderTopLeftRadius) || 0, rest.w / 2, rest.h / 2)
      if (Math.abs(start.sx - 1) > 0.01 || Math.abs(start.sy - 1) > 0.01) all.push(el.animate({ borderRadius: radiusSteps(r, start, end) }, area))
      for (const a of nav.querySelectorAll<HTMLElement>('a')) {
        const ink = inkSteps(rest, start, end, areaBox(a, origin))
        if (ink.some((v) => v !== ink[0]) || ink[0] !== (a === next ? 1 : 0)) all.push(a.animate({ '--nav-on': ink.map(String) } as PropertyIndexedKeyframes, time))
      }
    } catch {
      // Browser ohne Bewegung von Pseudo-Elementen: Endbild
    }
  }, [ref, active])
}
