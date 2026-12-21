import type { GroupCode } from '../data/types'
import { arcPoints } from './arc.ts'

// Sitze eines Rats als Halbrund, ein Punkt pro Sitz (Intro und Häppchen). Ohne Laufzeit-Abhängigkeiten
// ausser arc.ts, damit die Node-Tests die Lage prüfen können (scripts/nuggets.test.mjs).
//
// Grundlage sind councilSeats.total und groups[].seats der jüngsten Session (Datenintegrität A43).
// Sitze ohne ausgewertete Fraktion (Fraktionslose, Fraktionen unter der Mindestgrösse) = Ratsgrösse
// minus Fraktionssitze; sie liegen grau auf den innersten Plätzen in der Mitte, die Fraktionen in der
// Folge von groups darum herum (beim Laden in Darstellungsfolge gebracht, hier nie sortiert).

const DOT = 0.4 // Punktradius im Verhältnis zum Abstand der Reihen

export interface HallGroup {
  code: GroupCode
  seats: number
}

export interface HallSeat {
  i: number // Platz im Halbrund, von links nach rechts
  code: GroupCode | null // null: ohne ausgewertete Fraktion
  x: number
  y: number
  a: number // Winkel des Platzes
}

export interface HallSeats {
  seats: HallSeat[]
  r: number // Radius eines Punkts
  rest: number // Sitze ohne ausgewertete Fraktion
}

// null, wenn die Fraktionen mehr Sitze haben als der Rat (widersprüchliche Daten)
export function hallSeats(total: number, groups: readonly HallGroup[], R: number, cx: number, cy: number): HallSeats | null {
  const inGroups = groups.reduce((a, g) => a + Math.max(0, g.seats), 0)
  if (!(total > 0) || inGroups > total) return null
  const rest = total - inGroups
  const { pts, pitch } = arcPoints(total, R, cx, cy)
  const innerR = Math.min(...pts.map((p) => p.r))
  const middle = new Set(
    pts
      .map((p, i) => ({ i, d: p.r === innerR ? Math.abs(p.a - Math.PI / 2) : Infinity }))
      .sort((a, b) => a.d - b.d)
      .slice(0, rest)
      .map((x) => x.i),
  )
  const codes = groups.flatMap((g) => Array<GroupCode>(Math.max(0, g.seats)).fill(g.code))
  let next = 0
  const seats = pts.map((p, i) => ({ i, code: middle.has(i) ? null : (codes[next++] ?? null), x: p.x, y: p.y, a: p.a }))
  return { seats, r: pitch * DOT, rest }
}

// Lage des Halbrunds in einer Fläche w × h, sodass auch die äussersten Punkte ganz darin liegen. Der
// Punktradius hängt von der Ratsgrösse ab (Ständerat gut doppelt so gross wie Nationalrat), ein fester
// Rand reicht darum nicht.
export function hallFit(total: number, w: number, h: number, pad = 1): { R: number; cx: number; cy: number } {
  const q = arcPoints(total, 1, 0, 0).pitch * DOT
  const R = Math.min((w / 2 - pad) / (1 + q), (h - 2 * pad) / (1 + 2 * q))
  return { R, cx: w / 2, cy: h - pad - R * q }
}

// Gleichmässig verteilte Pseudozufallszahlen, damit das Bild bei jedem Laden gleich ist
export function rng(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 2 ** 32
  }
}
