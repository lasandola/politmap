import type { Group, GroupCode, Lang, PatternItem, SessionHead } from '../data/types'
import { arcPoints } from './arc.ts'
import { hallSeats } from './hall.ts'

// Intro für den ersten Besuch in sieben Tafeln (A61, Spec «Intro in sieben Plakat-Tafeln»,
// 11.12.2026): je ein Satz und ein Bild, beide Räte immer zugleich und gleich gross.
//   1 chambers  Zwei Räte beschliessen die Gesetze. Halbrunde, alle Sitze schwarz, Sitzzahl gross.
//   2 trip      Ein Gesetz muss durch beide Räte. Reise als Schema.
//   3 alone     Keine Fraktion hat allein mehr als die Hälfte. Farben, Sitzleisten mit Hälfte-Marke.
//   4 blocks    Keine festen Mehrheiten. Jede Fraktion rückt als Block nach aussen.
//   5 mix       Mehrheiten von Geschäft zu Geschäft. Die drei häufigsten Mehrheiten je Rat.
//   6 rows      Politmap zeigt, wer mit wem stimmte. Schema: Sitze werden zu Kästchen, Ja oben, Nein unten.
//   7 go        Jetzt selbst ansehen. Knopf «Los geht’s» schliesst das Intro, die Startseite bleibt.
//
// Keine neue Rechnung, alle Zahlen aus den Exporten (Datenintegrität A43): Sitze, Mehrheitsmarke und
// Fraktionen aus dem Kopf der neusten Session je Rat (councilSeats, groups[] in Darstellungsfolge),
// Mehrheiten, Anzahlen und gezählte Abstimmungen aus dem Rats-Index (legislatures[].patterns).
// Ohne Laufzeit-Abhängigkeiten ausser arc.ts und hall.ts, damit die Node-Tests Bedingungen und Lage
// prüfen können (scripts/intro.test.mjs).

export type IntroSlide = 'chambers' | 'trip' | 'alone' | 'blocks' | 'mix' | 'rows' | 'go'

export interface IntroGroup {
  code: GroupCode
  abbr: string
  seats: number
}

export interface IntroHall {
  council: 'NR' | 'SR'
  total: number // councilSeats.total
  need: number // councilSeats.absoluteMajority: mehr als die Hälfte der Sitze
  groups: IntroGroup[] // Darstellungsfolge wie im Export, nie sortiert
  rest: number // Sitze ohne ausgewertete Fraktion
  largest: IntroGroup
}

export interface IntroPattern {
  majority: GroupCode[]
  count: number
}

export interface IntroLegislature {
  number: number
  counted: number
  provisional: boolean
  patterns: IntroPattern[]
}

export interface IntroCouncil {
  hall: IntroHall
  glyphGroups: Pick<Group, 'code' | 'abbr'>[] // Spalten der Musterzeichen: Fraktionen des Rats aus groups
  title: string // Sessionstitel in der Sprache der Seite (Stand der Sitze)
  lastDay: string | null // letzter Sitzungstag der Session (Stand der Abstimmungen)
  source: string // source.name
  leg: IntroLegislature | null // aus dem Rats-Index; null ohne Index oder ohne Muster
}

export interface IntroData {
  councils: IntroCouncil[] // Nationalrat, dann Ständerat
  slides: IntroSlide[]
}

type HallReport = Pick<SessionHead, 'council' | 'groups' | 'councilSeats'>

// null bei widersprüchlichen Daten (Fraktionen mit mehr Sitzen als der Rat) oder ohne Fraktion
export function introHall(report: HallReport, lang: Lang): IntroHall | null {
  const groups = report.groups.map((g) => ({ code: g.code, abbr: g.abbr[lang] ?? g.abbr.de, seats: g.seats })).filter((g) => g.seats > 0)
  if (!groups.length) return null
  const { total, absoluteMajority: need } = report.councilSeats
  const inGroups = groups.reduce((a, g) => a + g.seats, 0)
  if (!(total > 0) || inGroups > total) return null
  const largest = groups.reduce((a, g) => (g.seats > a.seats ? g : a))
  return { council: report.council, total, need, groups, rest: total - inGroups, largest }
}

// Die drei häufigsten Mehrheiten in der Folge des Exports. Liegt Platz 3 gleichauf mit Platz 4, nur
// die ersten zwei (kein Herausgreifen nach Reihenfolge). Weniger als zwei: null (Tafeln 5 und 6 fallen weg).
export function introPatterns(items: readonly Pick<PatternItem, 'majority' | 'count'>[] | null | undefined): IntroPattern[] | null {
  const list = (items ?? []).map((i) => ({ majority: [...i.majority], count: i.count }))
  let k = Math.min(3, list.length)
  if (k === 3 && list.length > 3 && list[2].count === list[3].count) k = 2
  if (k < 2) return null
  return list.slice(0, k)
}

export function introData(nr: IntroCouncil | null, sr: IntroCouncil | null): IntroData | null {
  if (!nr || !sr) return null
  const councils = [nr, sr]
  const slides: IntroSlide[] = ['chambers', 'trip']
  // «Keine Fraktion über der Hälfte» und «keine festen Mehrheiten» nur, wenn es in beiden Räten stimmt
  if (councils.every((c) => c.hall.largest.seats < c.hall.need)) slides.push('alone', 'blocks')
  // Mehrheiten nur mit Index in beiden Räten, für dieselbe Legislatur
  if (nr.leg && sr.leg && nr.leg.number === sr.leg.number) slides.push('mix', 'rows')
  slides.push('go')
  return { councils, slides }
}

// --- Halbrunde -------------------------------------------------------------------------------
// In Einheiten der Grafik mit Radius UNIT; die Seite skaliert das SVG auf den Radius der Bildschirmform.
// Beide Räte bekommen dieselbe Box (Maximum beider Räte bei gleichem Radius), das Halbrund steht
// unten bündig; der Ständerat hat grössere Punkte.

export const UNIT = 100
export const EXPLODE = 11 // Block-Versatz in Tafel 4 (0,11 × Radius)
export const EXPLODE_PAD = EXPLODE + 2 // Rand der Box, damit die Blöcke nicht abgeschnitten werden

export interface HallSeat {
  i: number
  code: GroupCode | null // null: ohne ausgewertete Fraktion
  x: number
  y: number
  row: number // Reihe von innen nach aussen (für die Bewegung)
}

export interface HallGeom {
  council: 'NR' | 'SR'
  W: number
  H: number
  r: number // Radius eines Punkts
  seats: HallSeat[]
  shift: Partial<Record<GroupCode, { dx: number; dy: number }>> // Block-Versatz je Fraktion
}

function dotRadius(total: number): number {
  return arcPoints(total, UNIT, 0, 0).pitch * 0.4
}

export function hallGeoms(halls: readonly IntroHall[], pad = 0): HallGeom[] {
  const boxes = halls.map((h) => {
    const r = dotRadius(h.total)
    return { w: 2 * (UNIT + r), h: UNIT + 2 * r }
  })
  const wmax = Math.max(...boxes.map((b) => b.w))
  const hmax = Math.max(...boxes.map((b) => b.h))
  const W = wmax + 2 * pad
  const H = hmax + 2 * pad
  return halls.map((h) => {
    const own = dotRadius(h.total)
    const cx = W / 2
    const cy = pad + hmax - own
    const placed = hallSeats(h.total, h.groups, UNIT, cx, cy)
    const { pts } = arcPoints(h.total, UNIT, cx, cy)
    const radii = [...new Set(pts.map((p) => p.r))].sort((a, b) => a - b)
    const seats: HallSeat[] = (placed?.seats ?? []).map((s, i) => ({ i: s.i, code: s.code, x: s.x, y: s.y, row: radii.indexOf(pts[i].r) }))
    const shift: HallGeom['shift'] = {}
    for (const g of h.groups) {
      const a = (placed?.seats ?? []).filter((s) => s.code === g.code).map((s) => s.a)
      if (!a.length) continue
      const mid = (Math.max(...a) + Math.min(...a)) / 2
      shift[g.code] = { dx: EXPLODE * Math.cos(mid), dy: -EXPLODE * Math.sin(mid) }
    }
    return { council: h.council, W, H, r: placed?.r ?? own, seats, shift }
  })
}

// --- Reise (Tafel 2) -------------------------------------------------------------------------
// Stark vereinfacht: zwei gleich starke Spuren, Lila = Weg der Vorlage. Punkte auf der Längsachse
// t = 0 / 0,16 / 0,32 / 0,46 / 0,60 / 0,72 / 0,92, quer 0 = Nationalrat, 1 = Ständerat. Senkrecht
// am Handy hochkant, sonst waagrecht. Lage in px der gemessenen Bühne, Beschriftungen als HTML.

export type TripForm = 'wide' | 'narrow' | 'land'
export type TripLabelKey = 'nr' | 'sr' | 'start' | 'law' | 'diff' | 'both'

export interface TripGeom {
  rails: [number, number, number, number][]
  route: string // Vorlage bis zur letzten Abstimmung
  forks: string[] // zu den beiden Haken
  merges: string[] // von den Haken zum Gesetz
  votes: { x: number; y: number }[]
  oks: { x: number; y: number }[]
  box: number
  ok: number
  compact: boolean // schmale Bühne: Ratsnamen umbrechen (styles.css, .t-compact)
  labels: { key: TripLabelKey; x: number; y: number; anchor: 'c' | 'l' | 'r' }[]
}

const T = { a: 0, b: 0.16, c: 0.32, d: 0.46, e: 0.6, f: 0.72, fin: 0.92 }

// chars: Länge der Ratsnamen und von «Vorlage» in Zeichen. Senkrecht stehen sie in einer Zeile; reicht
// der Platz geschätzt nicht (schmale Bühne, lange Namen in fr und it), rückt «Vorlage» unter die Namen.
export function tripLayout(W: number, H: number, form: TripForm, chars?: { nr: number; sr: number; start: number }): TripGeom {
  const vertical = form === 'narrow'
  const crowded = !!chars && (Math.max(chars.nr, chars.sr) * 6.8 + chars.start * 7.5 + 34) / 2 + 8 > W * 0.3
  const small = vertical && (W < 340 || crowded)
  const tiny = vertical && W < 340
  const box = form === 'wide' ? 18 : form === 'land' ? 13 : tiny ? 12 : 14
  const ok = form === 'wide' ? 30 : form === 'land' ? 24 : tiny ? 22 : 26
  let P: (t: number, s: number) => [number, number]
  let start: [number, number]
  let law: [number, number]
  let labels: TripGeom['labels']
  if (vertical) {
    const xL = W * 0.2
    const xR = W * 0.8
    // Schmale Bühne (320 px): Ratsnamen dürfen umbrechen, «Vorlage» steht darunter statt dazwischen
    const y0 = small ? 70 : 44
    const y1 = H - 46
    P = (t, s) => [xL + s * (xR - xL), y0 + t * (y1 - y0)]
    start = [W / 2, small ? 46 : 14]
    law = [W / 2, H - 16]
    labels = [
      { key: 'nr', x: xL, y: small ? 17 : 12, anchor: 'c' },
      { key: 'sr', x: xR, y: small ? 17 : 12, anchor: 'c' },
    ]
  } else {
    const wide = form === 'wide'
    const yN = H * (wide ? 0.3 : 0.27)
    const yS = H * (wide ? 0.7 : 0.73)
    const x0 = wide ? Math.min(170, W * 0.16) : 110
    const x1 = W - (wide ? Math.min(110, W * 0.1) : 96)
    P = (t, s) => [x0 + t * (x1 - x0), yN + s * (yS - yN)]
    start = [x0 - (wide ? Math.min(100, x0 - 50) : 62), H / 2]
    law = [W - (wide ? 44 : 48), H / 2]
    labels = [
      { key: 'nr', x: x0, y: yN - (wide ? 30 : 22), anchor: 'l' },
      { key: 'sr', x: x0, y: yS + (wide ? 16 : 12), anchor: 'l' },
    ]
  }
  const a = P(T.a, 0)
  const b = P(T.b, 0)
  const c = P(T.c, 1)
  const d = P(T.d, 1)
  const e = P(T.e, 0)
  const f = P(T.f, 1)
  const finN = P(T.fin, 0)
  const finS = P(T.fin, 1)
  const forkN = P(T.f, 0)
  const pt = (p: [number, number]) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`
  const railStart = (s: number) => P(-0.04, s)
  const rails: TripGeom['rails'] = [
    [...railStart(0), ...finN],
    [...railStart(1), ...finS],
  ]
  const route = 'M' + [start, a, b, c, d, e, f].map(pt).join(' L')
  const forks = [`M${pt(forkN)} L${pt(finN)}`, `M${pt(f)} L${pt(finS)}`]
  const merges = [`M${pt(finN)} L${pt(law)}`, `M${pt(finS)} L${pt(law)}`]
  if (vertical) {
    labels.push({ key: 'diff', x: W / 2, y: (e[1] + f[1]) / 2, anchor: 'c' }, { key: 'both', x: W / 2, y: finN[1], anchor: 'c' })
  } else {
    labels.push({ key: 'diff', x: (e[0] + f[0]) / 2, y: labels[0].y, anchor: 'c' })
    // Desktop: zwischen den Haken, rechtsbündig vor dem Gesetz; quer unter der unteren Spur
    labels.push(form === 'wide' ? { key: 'both', x: law[0] - 58, y: H / 2, anchor: 'r' } : { key: 'both', x: finS[0], y: finS[1] + 26, anchor: 'c' })
  }
  labels.push({ key: 'start', x: start[0], y: start[1], anchor: 'c' }, { key: 'law', x: law[0], y: law[1], anchor: 'c' })
  return {
    rails,
    route,
    forks,
    merges,
    votes: [b, d, e, f].map(([x, y]) => ({ x, y })),
    oks: [finN, finS].map(([x, y]) => ({ x, y })),
    box,
    ok,
    compact: small,
    labels,
  }
}
