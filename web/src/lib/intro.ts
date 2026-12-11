import type { GroupCode, Lang, PatternItem, SessionHead } from '../data/types'
import { pick } from '../i18n'
import { hallSeats, rng } from './hall'

// Intro für den ersten Besuch (8.12.2026): erzählt in vier Bildern die Grundfrage
// «Wer entscheidet im Parlament, und mit wem?», für beide Räte gleichwertig.
//
// Alle Zahlen kommen aus den Exporten, nichts ist von Hand gesetzt (Datenintegrität A43):
// Sitze pro Fraktion aus groups[].seats der jüngsten Session jedes Rats, Ratsgrösse und
// Mehrheitsmarke aus councilSeats, Beispiele aus den Mustern der Legislatur (Index des Rats).
// Sitze ohne ausgewertete Fraktion (Fraktionslose, Fraktionen unter der Mindestgrösse) erscheinen
// grau vorne in der Mitte, damit das Halbrund die ganze Ratsgrösse zeigt.

export type IntroSlide = 'chambers' | 'alone' | 'together' | 'end'

export interface IntroGroup {
  code: GroupCode
  abbr: string
  seats: number
}

export interface IntroHall {
  council: 'NR' | 'SR'
  total: number // councilSeats.total
  need: number // councilSeats.absoluteMajority: mehr als die Hälfte der Sitze
  groups: IntroGroup[] // Darstellungsfolge wie im Bericht
  rest: number // Sitze ohne ausgewertete Fraktion
  largest: IntroGroup
  // Zwei Mehrheiten für «mal so, mal ganz anders»: das häufigste Muster der Legislatur, das
  // zusammen mehr als die Hälfte der Sitze hat, dann das davon am stärksten abweichende
  // (meiste Sitze in genau einer der beiden Zusammensetzungen). Leer, wenn keins passt.
  examples: GroupCode[][]
}

export interface IntroData {
  halls: IntroHall[] // Nationalrat, dann Ständerat
  slides: IntroSlide[]
  seats: number // beide Räte zusammen
}

type Items = Pick<PatternItem, 'majority'>[] | null | undefined

function seatsOf(groups: IntroGroup[], codes: GroupCode[]): number {
  return groups.reduce((a, g) => a + (codes.includes(g.code) ? g.seats : 0), 0)
}

export function introHall(report: SessionHead, items: Items, lang: Lang): IntroHall | null {
  const groups = report.groups.map((g) => ({ code: g.code, abbr: pick(g.abbr, lang), seats: g.seats })).filter((g) => g.seats > 0)
  if (!groups.length) return null
  const { total, absoluteMajority: need } = report.councilSeats
  const inGroups = groups.reduce((a, g) => a + g.seats, 0)
  if (inGroups > total) return null
  const largest = groups.reduce((a, g) => (g.seats > a.seats ? g : a))
  const fits = (items ?? []).map((i) => i.majority.filter((c) => groups.some((g) => g.code === c))).filter((c) => seatsOf(groups, c) >= need)
  const examples: GroupCode[][] = []
  if (fits.length) {
    const first = fits[0]
    examples.push(first)
    let best: GroupCode[] | null = null
    let bestDiff = 0
    for (const c of fits.slice(1)) {
      const diff = groups.reduce((a, g) => a + (first.includes(g.code) !== c.includes(g.code) ? g.seats : 0), 0)
      if (diff > bestDiff) {
        best = c
        bestDiff = diff
      }
    }
    if (best) examples.push(best)
  }
  return { council: report.council, total, need, groups, rest: total - inGroups, largest, examples }
}

export function introData(nr: IntroHall | null, sr: IntroHall | null): IntroData | null {
  if (!nr || !sr) return null
  const halls = [nr, sr]
  const slides: IntroSlide[] = ['chambers']
  // «Allein hat keine die Mehrheit» nur, wenn das in beiden Räten stimmt
  if (halls.every((h) => h.largest.seats < h.need)) slides.push('alone')
  if (halls.every((h) => h.examples.length > 0)) slides.push('together')
  slides.push('end')
  return { halls, slides, seats: nr.total + sr.total }
}

// Welche Fraktionen in einem Bild gefüllt sind; null = alle
export function filledIn(hall: IntroHall, slide: IntroSlide, phase: number): GroupCode[] | null {
  if (slide === 'alone') return phase ? [hall.largest.code] : null
  if (slide === 'together') return hall.examples[phase ? hall.examples.length - 1 : 0]
  return null
}

export function seatSum(hall: IntroHall, codes: GroupCode[]): number {
  return seatsOf(hall.groups, codes)
}

// Lage der Sitze und Beschriftungen

export interface Seat {
  key: string
  council: 'NR' | 'SR'
  code: GroupCode | null // null: ohne ausgewertete Fraktion
  x: number
  y: number
  sx: number // verstreut (erstes Bild)
  sy: number
  r: number
}

export interface HallLayout {
  council: 'NR' | 'SR'
  cx: number
  cy: number
  R: number
  labels: { code: GroupCode; x: number; y: number; anchor: 'start' | 'middle' | 'end' }[]
  caption: { x: number; y: number; anchor: 'start' | 'middle' }
  counter: { x: number; y: number; w: number } // links oben, in Einheiten der Grafik
}

export interface Layout {
  W: number
  H: number
  seats: Seat[]
  halls: HallLayout[]
}

// wide: Räte nebeneinander (Desktop), sonst untereinander (mobil)
export function introLayout(data: IntroData, wide: boolean): Layout {
  const W = wide ? 1088 : 360
  const H = wide ? 384 : 590
  const spots = wide
    ? [
        { cx: 330, cy: 262, R: 230 },
        { cx: 860, cy: 262, R: 115 },
      ]
    : [
        { cx: 180, cy: 196, R: 150 },
        { cx: 180, cy: 470, R: 78 },
      ]
  const rand = rng(11)
  const seats: Seat[] = []
  const halls: HallLayout[] = data.halls.map((hall, h) => {
    const { cx, cy, R } = spots[h]
    // Grau vorne in der Mitte, Fraktionen in fester Folge darum herum (lib/hall.ts, auch für die Häppchen)
    const placed = hallSeats(hall.total, hall.groups, R, cx, cy)
    const r = placed?.r ?? 0
    const angles = new Map<GroupCode, number[]>()
    for (const p of placed?.seats ?? []) {
      if (p.code) angles.set(p.code, [...(angles.get(p.code) ?? []), p.a])
      seats.push({ key: `${hall.council}-${p.i}`, council: hall.council, code: p.code, x: p.x, y: p.y, sx: 8 + rand() * (W - 16), sy: 8 + rand() * (H - 16), r })
    }
    const labels = hall.groups.map((g) => {
      const own = angles.get(g.code) ?? [Math.PI / 2]
      const a = (Math.max(...own) + Math.min(...own)) / 2
      const c = Math.cos(a)
      // Schmal, grosser Rat: Beschriftungen an den Bogenenden unter das Ende, damit sie nicht aus dem Bild ragen
      if (!wide && R > 100 && Math.abs(c) > 0.8) return { code: g.code, x: cx + R * 0.81 * Math.sign(c), y: cy + r + 15, anchor: 'middle' as const }
      const rr = R + r + 9
      return {
        code: g.code,
        x: cx + rr * c,
        y: cy - rr * Math.sin(a) + (Math.sin(a) < 0.35 ? 4 : 0),
        anchor: (c < -0.35 ? 'end' : c > 0.35 ? 'start' : 'middle') as 'start' | 'middle' | 'end',
      }
    })
    const cw = wide ? (h === 0 ? 380 : 260) : 300
    return {
      council: hall.council,
      cx,
      cy,
      R,
      labels,
      caption: wide ? { x: cx, y: cy + 34, anchor: 'middle' as const } : { x: 0, y: cy - R - 34, anchor: 'start' as const },
      counter: { x: cx - cw / 2, y: cy + (wide ? 48 : 36), w: cw },
    }
  })
  return { W, H, seats, halls }
}
