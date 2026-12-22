import type { GroupCode } from '../data/types'
import { type HallGroup, type HallSeat, hallSeats, rng } from './hall.ts'

// Lage der Bilder in den Häppchen («Kurz erklärt», viz/Nugget.tsx). Ohne Laufzeit-Abhängigkeiten
// ausser hall.ts und arc.ts: Die Node-Tests (scripts/nuggets.test.mjs) prüfen Anzahl, Folge und Grau.
// Alle Grössen in Einheiten des viewBox; die Beschriftungen stehen als HTML neben dem Bild, damit sie
// am Handy lesbar bleiben. Die Spalten (cols) geben die Breiten für das HTML-Raster darunter.

export interface NuggetHallInput {
  council: 'NR' | 'SR'
  total: number // councilSeats.total der jüngsten Session
  groups: readonly HallGroup[] // Folge wie im Bericht (Darstellungsfolge)
}

export interface NuggetSeat extends HallSeat {
  key: string
  council: 'NR' | 'SR'
  dx: number // Abstand der gestreuten Startlage zum Platz
  dy: number
  order: number // 0 bis 1, Platz im Halbrund von links nach rechts (Reihenfolge beim Einfärben)
}

export interface NuggetHallBox {
  council: 'NR' | 'SR'
  total: number
  rest: number
  cx: number
  cy: number
  R: number
  r: number
}

export interface HallsLayout {
  W: number
  H: number
  top: number // Platz über den Halbrunden
  halls: NuggetHallBox[]
  seats: NuggetSeat[]
  cols: number[] // Breiten für das HTML-Raster: Rat, Abstand, Rat
}

const R_MAX = 140 // Radius des grösseren Rats
const GAP = 44 // Abstand zwischen den Halbrunden (Standard)

// Räte nebeneinander, der grössere links. Fläche pro Sitz in beiden Räten etwa gleich: Radius nach
// der Wurzel des Grössenverhältnisses. Ohne gültige Sitzdaten fällt ein Rat weg; ohne Rat null.
// even: jeder Rat in einer gleich breiten Spalte (Platz für längere Beschriftungen und Bögen dazwischen).
export function hallsLayout(input: readonly NuggetHallInput[], top = 8, gap = GAP, even = false): HallsLayout | null {
  const max = Math.max(0, ...input.map((h) => h.total))
  if (!max) return null
  const rand = rng(7)
  const placed = input.flatMap((h) => {
    const R = R_MAX * Math.max(0.4, Math.sqrt(h.total / max))
    const s = hallSeats(h.total, h.groups, R, 0, 0)
    return s ? [{ h, R, s }] : []
  })
  if (!placed.length) return null
  const pad = Math.max(...placed.map((p) => p.s.r)) + 2
  const cy = top + R_MAX + pad
  const H = cy + pad
  let x = 0
  const halls: NuggetHallBox[] = []
  const seats: NuggetSeat[] = []
  const cols: number[] = []
  placed.forEach(({ h, R, s }, n) => {
    if (n) {
      x += gap
      cols.push(gap)
    }
    const w = 2 * ((even ? R_MAX : R) + pad)
    const cx = x + w / 2
    cols.push(w)
    halls.push({ council: h.council, total: h.total, rest: s.rest, cx, cy, R, r: s.r })
    x += w
  })
  const W = x
  placed.forEach(({ h, s }, n) => {
    const { cx } = halls[n]
    for (const p of s.seats) {
      const sx = 4 + rand() * (W - 8)
      const sy = 4 + rand() * (H - 8)
      seats.push({ ...p, key: `${h.council}-${p.i}`, council: h.council, x: cx + p.x, y: cy + p.y, dx: sx - cx - p.x, dy: sy - cy - p.y, order: p.i / Math.max(1, s.seats.length - 1) })
    }
  })
  return { W, H, top, halls, seats, cols }
}

// Sitze nach Fraktion (für Tests und Textalternative): Anzahl pro Code in der Folge der Lage
export function seatCounts(seats: readonly { code: GroupCode | null }[]): [GroupCode | null, number][] {
  const out: [GroupCode | null, number][] = []
  for (const s of seats) {
    const last = out.at(-1)
    if (last && last[0] === s.code) last[1]++
    else out.push([s.code, 1])
  }
  return out
}

// --- Mehrheit: Schema zweier Abstimmungen -----------------------------------------------------

export type VoteDot = 'yes' | 'no' | 'out'

export interface SchemaRow {
  yes: number
  out: number
  no: number
  dots: { k: number; kind: VoteDot; c: number; x: number; y: number }[]
}

export interface MajoritySchema {
  W: number
  H: number // Höhe einer Reihe
  pitch: number
  r: number
  rows: number
  cols: number
  half: number // x der Hälfte der Sitze
  rowsOf: [SchemaRow, SchemaRow]
}

// Schema, keine echte Abstimmung: reine Darstellung, keine Zahl aus Regeln oder Daten. Oben stimmen
// fast alle (mehr Ja als die Hälfte der Sitze), unten fehlen viele oder enthalten sich (weniger Ja
// als die Hälfte der Sitze, aber mehr Ja als Nein). Nur die Anzahl Punkte kommt aus den Daten.
const SCHEMA_ALL = { yes: 0.52, out: 0.04 } // Schema
const SCHEMA_SOME = { yes: 0.35, out: 0.35 } // Schema
const ROWS = 5
const PITCH = 12

function schemaRow(total: number, share: { yes: number; out: number }): SchemaRow {
  const yes = Math.round(total * share.yes)
  const out = Math.round(total * share.out)
  const no = total - yes - out
  const dots = Array.from({ length: total }, (_, k) => {
    const c = Math.floor(k / ROWS)
    const kind: VoteDot = k < yes ? 'yes' : k < yes + out ? 'out' : 'no'
    return { k, kind, c, x: c * PITCH + PITCH / 2, y: (k % ROWS) * PITCH + PITCH / 2 }
  })
  return { yes, out, no, dots }
}

export function majoritySchema(total: number): MajoritySchema | null {
  if (!(total > 0)) return null
  const cols = Math.ceil(total / ROWS)
  return {
    W: cols * PITCH,
    H: ROWS * PITCH,
    pitch: PITCH,
    r: PITCH * 0.36,
    rows: ROWS,
    cols,
    half: (total / 2 / ROWS) * PITCH,
    rowsOf: [schemaRow(total, SCHEMA_ALL), schemaRow(total, SCHEMA_SOME)],
  }
}

// --- Reise eines Geschäfts: Schema der Stationen durch beide Räte ---------------------------------

// Reines Schema (Entwurf designer, N5): keine Daten, keine Zahl aus Regeln. Die Bühne hat eine feste
// Höhe in px und die Breite des Bilds; x in Prozent der Bühne (0 = Spur Nationalrat, 100 = Spur
// Ständerat), y in px. So bleiben die HTML-Beschriftungen bei jeder Breite gleich gross. Die Zeiten
// (s) steuern die einmalige Bewegung; der Marker läuft über die statischen Keyframes nug-trip-move in
// styles.css, die scripts/nuggets.test.mjs gegen route und markerTotal prüft.
export type TripSide = 0 | 100
export type TripLabelKey = 'commission' | 'entry' | 'articles' | 'whole' | 'diff' | 'diffSub' | 'final'

export interface TripPoint {
  x: TripSide
  y: number
  t: number // Ankunft des Markers
}
export interface TripLine {
  x1: number
  y1: number
  x2: number
  y2: number
  d: number
  dur: number
}
export interface TripBox {
  side: TripSide
  x: number // px um die Spur
  y: number
  size: number
  d: number
  whole?: boolean
}
export interface TripLabel {
  side: TripSide | 50
  y: number
  key: TripLabelKey
  sub: boolean // Unterzeile (nur beim ersten Rat und bei der Schlussabstimmung)
  d: number
}
export interface TripSchema {
  H: number
  y: typeof TRIP_Y
  route: TripPoint[]
  lines: TripLine[] // gefahrene Route, beide Spuren zur Schlussabstimmung, Linien zur Pille
  boxes: TripBox[] // Abstimmungen
  commissions: { side: TripSide; y: number; d: number }[] // nicht in den Abstimmungsdaten
  labels: TripLabel[]
  final: number // beide Haken
  law: number
  ref: number
  markerTotal: number
  end: number // Ende der ganzen Bewegung
}

const TRIP_Y = {
  start: 2,
  k1: 14, e1: 42, a1: [62, 98] as const, g1: 118, // Erstrat
  off1: 132, on2: 150, // Querung zum Zweitrat
  k2: 166, e2: 194, a2: [214, 250] as const, g2: 270, // Zweitrat
  d1: 292, d2: 322, d3: 352, // Differenzen: hin und her
  final: 388, // Schlussabstimmung in beiden Räten
  law: 434, // Pille «Gesetz»
  ref: 486, // Pille «Referendum möglich»
}
const TRIP_H = 503
const TRIP_T0 = 0.06 // kleiner Vorlauf, bis die Karte steht
const TRIP_FADE = 0.3 // Einblenden des Referendums

export function tripSchema(): TripSchema {
  const Y = TRIP_Y
  // (Spur, y, Dauer des Abschnitts bis hierher)
  const legs: [TripSide, number, number][] = [
    [0, Y.start, 0],
    [0, Y.off1, 0.56], // Erstrat hinunter
    [100, Y.on2, 0.22], // quer zum Zweitrat
    [100, Y.d1, 0.56], // Zweitrat hinunter
    [0, Y.d1, 0.16], // Differenzen: zurück
    [0, Y.d2, 0.05],
    [100, Y.d2, 0.16], // wieder hin
    [100, Y.d3, 0.05],
    [0, Y.d3, 0.16], // und zurück
  ]
  let t = TRIP_T0
  const route = legs.map(([x, y, d]) => ({ x, y, t: (t += d) }))
  const at = (side: TripSide, y: number): number => {
    for (let i = 1; i < route.length; i++) {
      const a = route[i - 1]
      const b = route[i]
      if (a.x === side && b.x === side && a.y !== b.y && Math.min(a.y, b.y) <= y && y <= Math.max(a.y, b.y)) {
        return a.t + ((b.t - a.t) * (y - a.y)) / (b.y - a.y)
      }
    }
    return route[0].t
  }
  const tRoute = route[route.length - 1].t
  const fork = { d: tRoute, dur: 0.14 }
  const final = fork.d + fork.dur
  const join = { d: final + 0.1, dur: 0.18 }
  const law = join.d + join.dur - 0.04
  const ref = law + 0.18

  const lines: TripLine[] = []
  for (let i = 1; i < route.length; i++) {
    const a = route[i - 1]
    const b = route[i]
    lines.push({ x1: a.x, y1: a.y, x2: b.x, y2: b.y, d: a.t, dur: b.t - a.t })
  }
  for (const x of [0, 100]) lines.push({ x1: x, y1: Y.d3, x2: x, y2: Y.final, ...fork })
  for (const x of [0, 100]) lines.push({ x1: x, y1: Y.final + 13, x2: 50, y2: Y.law, ...join })

  const boxes: TripBox[] = []
  const labels: TripLabel[] = []
  const councils = [
    { side: 0 as const, k: Y.k1, e: Y.e1, a: Y.a1, g: Y.g1, first: true },
    { side: 100 as const, k: Y.k2, e: Y.e2, a: Y.a2, g: Y.g2, first: false },
  ]
  for (const { side, k, e, a, g, first } of councils) {
    boxes.push({ side, x: 0, y: e, size: 12, d: at(side, e) })
    const rows = 4
    for (let i = 0; i < rows; i++) {
      const y = a[0] + (i * (a[1] - a[0])) / (rows - 1)
      boxes.push({ side, x: -5, y, size: 7.5, d: at(side, y) }, { side, x: 5, y, size: 7.5, d: at(side, y) + 0.04 })
    }
    boxes.push({ side, x: 0, y: g, size: 15, d: at(side, g), whole: true })
    labels.push(
      { side, y: k, key: 'commission', sub: first, d: Math.max(TRIP_T0, at(side, k) - 0.05) },
      { side, y: e, key: 'entry', sub: false, d: at(side, e) },
      { side, y: (a[0] + a[1]) / 2, key: 'articles', sub: first, d: at(side, a[0]) },
      { side, y: g, key: 'whole', sub: false, d: at(side, g) },
    )
  }
  // Differenzen: je ein Kästchen, wo die Vorlage ankommt
  boxes.push(
    { side: 0, x: 0, y: Y.d1, size: 10, d: route[4].t },
    { side: 100, x: 0, y: Y.d2, size: 10, d: route[6].t },
    { side: 0, x: 0, y: Y.d3, size: 10, d: route[8].t },
  )
  labels.push(
    { side: 50, y: (Y.d1 + Y.d2) / 2, key: 'diff', sub: false, d: route[4].t - 0.1 },
    { side: 50, y: (Y.d2 + Y.d3) / 2, key: 'diffSub', sub: false, d: route[6].t - 0.1 },
    { side: 50, y: Y.final, key: 'final', sub: true, d: final },
  )
  return {
    H: TRIP_H,
    y: Y,
    route,
    lines,
    boxes,
    commissions: [
      { side: 0, y: Y.k1, d: TRIP_T0 },
      { side: 100, y: Y.k2, d: Math.max(TRIP_T0, at(100, Y.k2) - 0.05) },
    ],
    labels,
    final,
    law,
    ref,
    markerTotal: tRoute + 0.18,
    end: ref + TRIP_FADE,
  }
}

// --- Differenzen, Schlussabstimmung, Motion und Postulat: Schemata in der Sprache der Reise ----------

// Reine Schemata (21.12.2026): keine Daten, keine Zahl aus Regeln. Bühne wie bei der Reise:
// x in Prozent, y in px, Zeiten in Sekunden, jede Bewegung einmal und unter drei Sekunden.
export interface SchemaLine extends TripLine {
  muted?: boolean // grau statt lila: dieser Weg führt nicht zum Beschluss
}
export interface SchemaMark {
  x: number
  y: number
  d: number
}

const DIFF_H = 326
const DIFF_FINAL = 306 // beide Haken
const DIFF_PILL = 244 // Pille «Einigungskonferenz»
const DIFF_STEP = 0.22 // eine Querung

export interface DiffSchema {
  H: number
  final: number
  pill: SchemaMark
  lines: SchemaLine[]
  boxes: SchemaMark[] // Beratungen, abwechselnd in beiden Räten
  labels: { round: number | null; y: number; d: number }[] // Beratung 1 bis 3, null: beide sagen Ja
  ok: number // beide Haken
  end: number
}

// Bis zu drei Beratungen je Rat (ParlG Art. 89 und 91), dann die Einigungskonferenz und beide Räte
export function diffSchema(): DiffSchema {
  const at = (i: number) => TRIP_T0 + i * DIFF_STEP
  const boxes: SchemaMark[] = [16, 52, 88, 124, 160, 196].map((y, i) => ({ x: i % 2 ? 100 : 0, y, d: at(i) }))
  const lines: SchemaLine[] = boxes.slice(1).map((b, i) => ({ x1: boxes[i].x, y1: boxes[i].y, x2: b.x, y2: b.y, d: at(i), dur: DIFF_STEP }))
  const last = boxes[boxes.length - 1]
  const conf = last.d + 0.16
  lines.push({ x1: last.x, y1: last.y, x2: 50, y2: DIFF_PILL - 4, d: last.d, dur: 0.16 })
  const fork = { d: conf + 0.3, dur: 0.22 }
  for (const x of [0, 100]) lines.push({ x1: 50, y1: DIFF_PILL - 4, x2: x, y2: DIFF_FINAL, ...fork })
  const ok = fork.d + fork.dur
  return {
    H: DIFF_H,
    final: DIFF_FINAL,
    pill: { x: 50, y: DIFF_PILL, d: conf },
    lines,
    boxes,
    labels: [
      { round: 1, y: 34, d: at(0) },
      { round: 2, y: 106, d: at(2) },
      { round: 3, y: 178, d: at(4) },
      { round: null, y: DIFF_FINAL, d: ok },
    ],
    ok,
    end: ok + TRIP_FADE,
  }
}

export interface FinalCase {
  key: 'passed' | 'failed'
  marks: (SchemaMark & { council: 'NR' | 'SR'; yes: boolean })[]
  lines: SchemaLine[]
  label: SchemaMark
  pill: SchemaMark
}

const FINAL_H = 106

// Zwei Fälle untereinander: zweimal Ja, danach ein Nein (hier im Nationalrat, die Notiz nennt beide Räte)
export function finalSchema(): { H: number; cases: FinalCase[]; end: number } {
  const cases = (['passed', 'failed'] as const).map((key, n): FinalCase => {
    const t = TRIP_T0 + n * 1.1
    const failed = key === 'failed'
    const marks = [
      { council: 'NR' as const, x: 15, y: 18, d: t, yes: !failed },
      { council: 'SR' as const, x: 85, y: 18, d: t + 0.15, yes: true },
    ]
    return {
      key,
      marks,
      lines: marks.map((k) => ({ x1: k.x, y1: k.y, x2: 50, y2: 86, d: t + 0.45, dur: 0.25, ...(failed && { muted: true }) })),
      label: { x: 50, y: 18, d: t + 0.3 },
      pill: { x: 50, y: 86, d: t + 0.7 },
    }
  })
  return { H: FINAL_H, cases, end: cases[1].pill.d + TRIP_FADE }
}

export interface MotionSchema {
  H: number
  marks: (SchemaMark & { key: 'NR' | 'SR' | 'one' })[] // Haken mit Beschriftung darunter
  subY: number // Oberkante dieser Beschriftungen
  lines: SchemaLine[]
  pills: (SchemaMark & { key: 'motion' | 'postulat' })[]
  results: (SchemaMark & { key: 'motion' | 'postulat' })[] // Bundesrat handelt bzw. berichtet
  end: number
}

// Links die Motion mit zwei Haken (in der Regel beide Räte, ParlG Art. 121), rechts das Postulat mit einem
export function motionSchema(): MotionSchema {
  const y = 20
  const pill = 92
  const marks = [
    { key: 'NR' as const, x: 10, y, d: TRIP_T0 },
    { key: 'SR' as const, x: 40, y, d: TRIP_T0 + 0.15 },
    { key: 'one' as const, x: 75, y, d: TRIP_T0 + 0.9 },
  ]
  const pills = [
    { key: 'motion' as const, x: 25, y: pill, d: TRIP_T0 + 0.55 },
    { key: 'postulat' as const, x: 75, y: pill, d: TRIP_T0 + 1.35 },
  ]
  const lines = marks.map((k) => {
    const to = k.key === 'one' ? pills[1] : pills[0]
    return { x1: k.x, y1: y, x2: to.x, y2: pill - 8, d: to.d - 0.25, dur: 0.25 }
  })
  const results = pills.map((p) => ({ key: p.key, x: p.x, y: 132, d: p.d + 0.2 }))
  return { H: 150, marks, subY: 38, lines, pills, results, end: results[1].d + TRIP_FADE }
}

// Amtlicher Typ (type.code der Rohdaten) der Geschäfte, die das Häppchen «Motion oder Postulat» erklärt
const MOTION_POSTULATE: readonly string[] = ['MOTION', 'POSTULAT']
export const isMotionOrPostulate = (type: { code?: string } | null | undefined): boolean => MOTION_POSTULATE.includes(type?.code ?? '')

// Typen mit einem Erlass auf dem Weg durch beide Räte: nur dort erklärt das Häppchen «Reise» die Seite
const WITH_BILL: readonly string[] = ['GESCHAEFTDESBUNDESRA', 'PARLAMENTARISCHEINIT']
export const isWithBill = (type: { code?: string } | null | undefined): boolean => WITH_BILL.includes(type?.code ?? '')

// --- Was macht eine Kommission? Schema beider Räte mit je einer eigenen Kommission ----------------

// Reines Schema (Entwurf designer, Häppchen Kommission, A50): Nur die Ratsgrössen kommen aus den Daten (councilSeats.total),
// alles andere ist feste Darstellung. Zwei getrennte, gleich gestaltete Spalten: Jede Kommission stellt
// nur ihrem eigenen Rat Antrag (ParlG Art. 44), darum keine Linie zwischen den Spalten. Bühne wie bei
// der Reise ohne viewBox: x in Prozent (25 = Spalte Nationalrat, 75 = Spalte Ständerat), y in px um
// die Spaltenmitte; nur die beiden Halbrunde skalieren (gleicher viewBox, gleicher Massstab).
// Winkel für n Punkte in gleichen Bogenabständen auf einer Ellipse (Halbachsen ax, ay), ab oben im
// Uhrzeigersinn, der erste einen halben Abstand nach oben
export function ellipseAngles(ax: number, ay: number, n: number): number[] {
  const steps = 720
  const at = (i: number) => -Math.PI / 2 + (2 * Math.PI * i) / steps
  const cum = [0]
  for (let i = 1; i <= steps; i++) {
    const a0 = at(i - 1)
    const a1 = at(i)
    cum.push(cum[i - 1] + Math.hypot(ax * (Math.cos(a1) - Math.cos(a0)), ay * (Math.sin(a1) - Math.sin(a0))))
  }
  const total = cum[steps]
  return Array.from({ length: n }, (_, k) => {
    const target = (total * (k + 0.5)) / n
    let i = 1
    while (cum[i] < target) i++
    const f = (target - cum[i - 1]) / (cum[i] - cum[i - 1])
    return at(i - 1) + f * (at(i) - at(i - 1))
  })
}

export const KOM_SIZE = { NR: 25, SR: 13 } as const // Geschäftsreglement NR Art. 9, SR Art. 6; Schema
export const KOM_MINORITY = { NR: 9, SR: 5 } as const // Schema: kleinere Gruppe am Tisch, keine echte Abstimmung

const KOM_Y = {
  hall: 74, // Höhe des Bands der Halbrunde (unten bündig)
  table: 124, // Mitte des Tischs
  label: 174, // Mitte von «Kommission / vertraulich»
  fork: [194, 206] as const, // Gabel zu den beiden Anträgen
  chip: 206, // Oberkante der Antrags-Pillen
  base: 240, // Rücklinie unter den Anträgen
  tip: 62, // Pfeilspitze am Rat
}
const KOM_H = KOM_Y.base + 4
const KOM_CHIP = { w: 28, h: 20, dx: 18, dot: 3.6 }
const KOM_HOOK = { r: 8, l: 13 }
const KOM_TABLES = {
  NR: { rx: 27, ry: 12, ring: [35, 20] as const },
  SR: { rx: 15, ry: 8, ring: [23, 16] as const },
}
const KOM_DOT_R = 2.7
// Startlage der fliegenden Punkte: Anteil am grössten möglichen Massstab der Halbrunde (Höhe 74 px).
// Am Handy ist er kleiner; die Abweichung sieht man in der Bewegung nicht.
const KOM_FLY_SCALE = 0.9
// Zeitplan (s)
export const KOM_T = {
  table: 0.05, // Tische blenden ein
  fly: 0.15, // erster Punkt löst sich
  flyStep: 0.022,
  flyDur: 0.55,
  label: 0.92, // «Kommission / vertraulich»
  lock: 1.02, // Schloss ploppt
  split: 1.28, // Minderheit wird hohl
  splitStep: 0.03,
  splitDur: 0.3,
  fork: [1.6, 0.3] as const, // Gabel zu den Anträgen
  chips: [1.82, 1.94] as const, // ● Mehrheit, ○ Minderheit
  loop: [2.08, 0.5] as const, // Rücklinie in den eigenen Rat
  tip: 2.5, // Pfeilspitzen
  fade: 0.3,
  pop: 0.28,
}

export interface KomLine {
  x1: number
  y1: number
  x2: number
  y2: number
  d: number
  dur: number
}
export interface KomSeat {
  x: number // px um die Spaltenmitte
  y: number
  dx: number // Abstand der Startlage im Halbrund zum Platz am Tisch
  dy: number
  d: number // Abflug
  minority: boolean
  t: number // Beginn des Hohlwerdens (nur Minderheit)
}
export interface KomColumn {
  council: 'NR' | 'SR'
  x: 25 | 75 // Spaltenmitte in Prozent der Bühne
  edge: 0 | 100 // Rand, an dem die Rücklinie hinaufführt
  hall: { x: 0 | 50; viewBox: string; r: number; seats: { key: string; x: number; y: number }[] }
  table: { rx: number; ry: number; seats: KomSeat[] }
  inner: KomLine[] // px um die Spaltenmitte: Gabel, Stiele, Stummel zur Mitte
  outer: KomLine[] // x in Prozent der Bühne: nach aussen, am Rand hinauf
  hook: { d: string; dl: number; dur: number } // px um den Rand: Bogen nach innen
  head: { d: string; dl: number } // Pfeilspitze in den eigenen Rat
  chips: { dx: number; minority: boolean; d: number }[]
}
export interface KomSchema {
  H: number
  y: typeof KOM_Y
  chip: typeof KOM_CHIP
  dotR: number
  t: typeof KOM_T
  columns: [KomColumn, KomColumn]
  end: number // Ende der ganzen Bewegung
}

// null ohne gültige Sitzzahl eines der beiden Räte (dann kein Bild, keine erfundene Zahl)
export function kommissionSchema(nr: number, sr: number): KomSchema | null {
  const layout = hallsLayout(
    [
      { council: 'NR', total: nr, groups: [] },
      { council: 'SR', total: sr, groups: [] },
    ],
    0,
    0,
    true,
  )
  if (!layout || layout.halls.length !== 2) return null
  const Y = KOM_Y
  const T = KOM_T
  const w = layout.W / 2 // beide Spalten gleich breit (even)
  const scale = (KOM_FLY_SCALE * Y.hall) / layout.H
  const columns = layout.halls.map((h, n): KomColumn => {
    const council = h.council
    const k = n ? 1 : -1 // links Nationalrat, rechts Ständerat
    const x0 = h.cx - w / 2
    const hallSeatsOf = layout.seats.filter((s) => s.council === council)
    const size = KOM_SIZE[council]
    const shape = KOM_TABLES[council]
    const [ax, ay] = shape.ring
    // Plätze am Tisch ab oben im Uhrzeigersinn, in gleichen Abständen auf der Ellipse (nicht gleichen
    // Winkeln, sonst rücken sie an den Seiten zusammen, 11.12.2026); die Minderheit sitzt unten
    const ring = ellipseAngles(ax, ay, size).map((a) => ({ x: ax * Math.cos(a), y: Y.table + ay * Math.sin(a), a }))
    const low = new Set(
      ring
        .map((p, i) => ({ i, d: Math.abs(Math.sin(p.a) - 1) }))
        .sort((p, q) => p.d - q.d || ring[p.i].x - ring[q.i].x)
        .slice(0, KOM_MINORITY[council])
        .map((p) => p.i),
    )
    const lowByX = [...low].sort((p, q) => ring[p].x - ring[q].x)
    // Abflug: Sitze gleichmässig über das Halbrund (von links nach rechts), Ziel nach Winkel am Tisch
    const step = hallSeatsOf.length / size
    const order = ring.map((_, i) => i).sort((p, q) => Math.atan2(ring[p].y - Y.table, ring[p].x) - Math.atan2(ring[q].y - Y.table, ring[q].x))
    const seats: KomSeat[] = order.map((i, j) => {
      const from = hallSeatsOf[Math.floor(j * step + step / 2)]
      const sx = (from.x - h.cx) * scale
      const sy = Y.hall - (layout.H - from.y) * scale
      const p = ring[i]
      const minority = low.has(i)
      return { x: p.x, y: p.y, dx: sx - p.x, dy: sy - p.y, d: T.fly + j * T.flyStep, minority, t: minority ? T.split + lowByX.indexOf(i) * T.splitStep : 0 }
    })
    const [y0, y1] = Y.fork
    const yc = Y.chip + KOM_CHIP.h
    const inner: KomLine[] = []
    for (const dx of [-KOM_CHIP.dx, KOM_CHIP.dx]) {
      inner.push({ x1: 0, y1: y0, x2: dx, y2: y1, d: T.fork[0], dur: T.fork[1] })
      inner.push({ x1: dx, y1: yc, x2: dx, y2: Y.base, d: T.loop[0], dur: 0.08 })
    }
    // Stummel von der inneren Pille zur Spaltenmitte, danach in Prozent bis zum Rand
    inner.push({ x1: -k * KOM_CHIP.dx, y1: Y.base, x2: 0, y2: Y.base, d: T.loop[0] + 0.08, dur: 0.04 })
    const x = n ? 75 : 25
    const edge = n ? 100 : 0
    const outer: KomLine[] = [
      { x1: x, y1: Y.base, x2: edge, y2: Y.base, d: T.loop[0] + 0.12, dur: 0.14 },
      { x1: edge, y1: Y.base, x2: edge, y2: Y.tip + KOM_HOOK.r, d: T.loop[0] + 0.26, dur: T.loop[1] - 0.26 - 0.08 },
    ]
    const j = -k // oben nach innen, die Spitze zeigt in den eigenen Rat
    const ty = Y.tip
    const { r, l } = KOM_HOOK
    return {
      council,
      x,
      edge,
      hall: {
        x: n ? 50 : 0,
        viewBox: `${x0.toFixed(2)} 0 ${w.toFixed(2)} ${layout.H.toFixed(2)}`,
        r: h.r,
        seats: hallSeatsOf.map((s) => ({ key: s.key, x: s.x, y: s.y })),
      },
      table: { rx: shape.rx, ry: shape.ry, seats },
      inner,
      outer,
      hook: { d: `M0 ${ty + r}Q0 ${ty} ${j * r} ${ty}H${j * l}`, dl: T.loop[0] + T.loop[1] - 0.08, dur: 0.12 },
      head: { d: `M${j * (l - 7)} ${ty - 5.5}L${j * l} ${ty}L${j * (l - 7)} ${ty + 5.5}`, dl: T.tip },
      chips: [
        { dx: -KOM_CHIP.dx, minority: false, d: T.chips[0] },
        { dx: KOM_CHIP.dx, minority: true, d: T.chips[1] },
      ],
    }
  })
  return { H: KOM_H, y: Y, chip: KOM_CHIP, dotR: KOM_DOT_R, t: T, columns: [columns[0], columns[1]], end: T.tip + T.fade }
}

// --- Was ist eine Session? Zeitstreifen über zwölf Monate aus dem Rats-Index ----------------------
// Entwurf designer (Welle 3, N4): Bühne mit fester Höhe in px, x als Anteil (0 bis 1) des Fensters,
// Beschriftungen als HTML. Jede Session als Balken in echter Dauer, Ende inklusive. Alle Daten als
// UTC-Tage (Date.UTC), damit keine Zeitzone einen Tag verschiebt.

import { SESSION_TYPE_SPECIAL } from './season.ts'
export { SESSION_TYPE_SPECIAL }
const DAY = 86_400_000

export interface DatedSession {
  id: string
  start: string // JJJJ-MM-TT
  end: string // JJJJ-MM-TT, letzter Sitzungstag (inklusive)
  sessionType: string | null
}

// Sessionen beider Räte vereint: gleiche Session (gleiche Nummer der Parlamentsdienste) einmal, eine
// Session nur eines Rats bleibt. Die id ist danach die Nummer ohne Rat, councils nennt die Räte.
// Zeitraum über beide Räte; vorläufig, sobald ein Rat vorläufig ist.
export type MergedSession<S extends DatedSession = DatedSession> = S & { councils: ('NR' | 'SR')[] }

export function mergeSessions<S extends DatedSession & { status?: string }>(nr: readonly S[], sr: readonly S[]): MergedSession<S>[] {
  const out = new Map<string, MergedSession<S>>()
  for (const [council, list] of [['NR', nr], ['SR', sr]] as const) {
    for (const s of list) {
      const id = s.id.slice(s.id.indexOf('-') + 1)
      const x = out.get(id)
      if (!x) out.set(id, { ...s, id, councils: [council] })
      else
        out.set(id, {
          ...x,
          start: s.start < x.start ? s.start : x.start,
          end: s.end > x.end ? s.end : x.end,
          ...(s.status === 'provisional' && { status: s.status }),
          councils: [...x.councils, council],
        })
    }
  }
  return [...out.values()].sort((a, b) => a.start.localeCompare(b.start))
}

// Rat, den alle gezeigten Sondersessionen allein betreffen (Schlüssel «Sondersession, nur Nationalrat»);
// null ohne Sondersession, bei gemischten oder ohne Angabe der Räte
export function onlyCouncil(sessions: readonly { sessionType: string | null; councils?: readonly ('NR' | 'SR')[] }[]): 'NR' | 'SR' | null {
  const special = sessions.filter((s) => s.sessionType === SESSION_TYPE_SPECIAL)
  const first = special[0]?.councils?.[0]
  return first && special.every((s) => s.councils?.length === 1 && s.councils[0] === first) ? first : null
}

// UTC-Mitternacht eines Datums JJJJ-MM-TT
export function utcDay(iso: string): number {
  const [y, mo, d] = iso.slice(0, 10).split('-').map(Number)
  return Date.UTC(y, mo - 1, d)
}

// Erster Tag des Monats von t, k Monate verschoben
function monthStart(t: number, k = 0): number {
  const d = new Date(t)
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + k, 1)
}

// Zeitplan der Bewegung (s): übrige Balken nacheinander nach Datum, die gezeigte zuletzt, dann Stift
// und Name, dann Klammer und Beschriftung der längsten Pause
export const SES_T = { first: 0.1, step: 0.22, dur: 0.35, shownPause: 0.1, shownDur: 0.45, name: 0.3, gap: 0.5, gapDur: 0.3 } as const

export interface SesBar<S extends DatedSession = DatedSession> {
  session: S
  x0: number
  x1: number
  special: boolean
  shown: boolean
  d: number // Beginn der Bewegung (s)
  dur: number
}

export interface SesMonth {
  t: number // UTC, erster Tag des Monats (für Intl, timeZone UTC)
  x: number
  w: number
}

export interface SesStrip<S extends DatedSession = DatedSession> {
  w0: number // Beginn des Fensters, UTC, erster Tag eines Monats
  w1: number // Ende des Fensters (exklusive), erster Tag des Monats danach
  months: SesMonth[]
  bars: SesBar<S>[] // nach Beginn
  shown: SesBar<S>
  gap: { x0: number; x1: number } | null // längste Pause zwischen zwei Balken
  tName: number // Stift und Name
  tGap: number // Klammer der längsten Pause
  end: number // Ende der Bewegung (s)
}

// Fenster: zwölf Kalendermonate bis und mit dem Monat, in dem die gezeigte Session endet. Liegen davor
// keine Daten (frühe Sessionen im Index), beginnt es mit dem Monat der frühesten Session und reicht
// höchstens zwölf Monate weit, nie über den Monat hinaus, in dem die jüngste Session endet.
export function sessionWindow(shown: DatedSession, sessions: readonly DatedSession[]): { w0: number; w1: number } {
  let w1 = monthStart(utcDay(shown.end), 1)
  let w0 = monthStart(w1, -12)
  const first = monthStart(Math.min(...sessions.map((s) => utcDay(s.start))))
  if (w0 < first) {
    w0 = first
    const last = monthStart(Math.max(...sessions.map((s) => utcDay(s.end))), 1)
    w1 = Math.min(monthStart(w0, 12), last)
  }
  return { w0, w1 }
}

// null, wenn die gezeigte Session nicht im Index steht (dann kein Häppchen)
export function sessionStrip<S extends DatedSession>(shownId: string, sessions: readonly S[]): SesStrip<S> | null {
  const shownSession = sessions.find((s) => s.id === shownId)
  if (!shownSession) return null
  const { w0, w1 } = sessionWindow(shownSession, sessions)
  const span = w1 - w0
  if (!(span > 0)) return null
  const bars: SesBar<S>[] = []
  for (const s of [...sessions].sort((a, b) => utcDay(a.start) - utcDay(b.start))) {
    const a = Math.max(utcDay(s.start), w0)
    const b = Math.min(utcDay(s.end) + DAY, w1) // Ende inklusive
    if (b <= a) continue
    bars.push({ session: s, x0: (a - w0) / span, x1: (b - w0) / span, special: s.sessionType === SESSION_TYPE_SPECIAL, shown: s.id === shownId, d: 0, dur: SES_T.dur })
  }
  let k = 0
  for (const b of bars) if (!b.shown) b.d = SES_T.first + k++ * SES_T.step
  const tShown = SES_T.first + k * SES_T.step + SES_T.shownPause
  const shown = bars.find((b) => b.shown)
  if (!shown) return null
  shown.d = tShown
  shown.dur = SES_T.shownDur
  const months: SesMonth[] = []
  for (let t = w0; t < w1; t = monthStart(t, 1)) {
    months.push({ t, x: (t - w0) / span, w: (Math.min(monthStart(t, 1), w1) - t) / span })
  }
  let gap: SesStrip<S>['gap'] = null
  for (let i = 1; i < bars.length; i++) {
    const g = { x0: bars[i - 1].x1, x1: bars[i].x0 }
    if (g.x1 > g.x0 && (!gap || g.x1 - g.x0 > gap.x1 - gap.x0)) gap = g
  }
  const tName = tShown + SES_T.name
  const tGap = tShown + SES_T.gap
  return { w0, w1, months, bars, shown, gap, tName, tGap, end: Math.max(tShown + SES_T.shownDur, tName + 0.3, gap ? tGap + SES_T.gapDur : 0) }
}

// --- Stimmt eine Fraktion immer gleich? Schema: dieselbe Fraktion in drei Abstimmungen ------------
// Entwurf designer (Welle 3, N6). Schema, keine echte Abstimmung: eine erfundene Fraktion mit zwölf
// Mitgliedern (6 × 2 Punkte), keine Fraktionsfarbe, keine Zahl aus Regeln oder Daten. Die Nein-Plätze
// (Spalte, Reihe) sind verstreut, damit nichts nach Flügel oder Lager aussieht. Feld 2: Die Position
// steht, einzelne stimmen anders (mit Abweichungen); Feld 3: Gleichstand, also keine Position
// (gespalten, docs/methode.md). Die Wörter sind die der Geschlossenheit (m.cohesion).
export const UNI_SCHEMA = {
  cols: 6,
  rows: 2,
  pitch: 12, // Abstand der Punkte im SVG (1:1 in px)
  pad: 5,
  fields: [
    { key: 'unanimous', no: [] },
    {
      key: 'deviations',
      no: [
        [2, 1],
        [4, 0],
      ],
    },
    {
      key: 'split',
      no: [
        [1, 0],
        [3, 0],
        [4, 0],
        [0, 1],
        [2, 1],
        [5, 1],
      ],
    },
  ],
} as const satisfies {
  cols: number
  rows: number
  pitch: number
  pad: number
  fields: readonly { key: 'unanimous' | 'deviations' | 'split'; no: readonly (readonly [number, number])[] }[]
}

// Zeitplan (s): Feld für Feld kippen die Punkte wie eine Münze auf, Spalte für Spalte von links
export const UNI_T = { first: 0.1, field: 0.75, step: 0.045, flip: 0.3 } as const

export interface UniDot {
  x: number
  y: number
  no: boolean
  d: number
}

export interface UniSchema {
  W: number
  H: number
  members: number
  fields: { key: 'unanimous' | 'deviations' | 'split'; yes: number; no: number; dots: UniDot[] }[]
  end: number
}

export function uniSchema(): UniSchema {
  const { cols, rows, pitch, pad } = UNI_SCHEMA
  const fields = UNI_SCHEMA.fields.map((f, n) => {
    const no = new Set(f.no.map(([c, r]) => `${c},${r}`))
    const dots: UniDot[] = []
    for (let c = 0; c < cols; c++) {
      for (let r = 0; r < rows; r++) {
        dots.push({ x: pad + c * pitch, y: pad + r * pitch, no: no.has(`${c},${r}`), d: UNI_T.first + n * UNI_T.field + dots.length * UNI_T.step })
      }
    }
    const nNo = dots.filter((d) => d.no).length
    return { key: f.key, yes: dots.length - nNo, no: nNo, dots }
  })
  const last = fields.at(-1)?.dots.at(-1)?.d ?? 0
  return { W: pad * 2 + (cols - 1) * pitch, H: pad * 2 + (rows - 1) * pitch, members: cols * rows, fields, end: last + UNI_T.flip }
}

// --- Was ist eine Legislatur? Zeitachse von Wahl zu Wahl aus dem Rats-Index -----------------------
// Entwurf designer (Welle 3, N7): Achse vom Beginn der Legislatur (from) bis TERM_YEARS Jahre danach,
// jede ausgewertete Session als Kästchen an ihrem Datum, danach gestrichelt bis zur nächsten Wahl.
// Abgeschlossene Legislatur (final): Achse durchgezogen bis zum Ende, keine Marke, nichts gestrichelt.
// Keine künftigen Sessionen, keine erfundenen Daten. x als Anteil (0 bis 1) der Achse.

export const TERM_YEARS = 4 // BV Art. 145, Amtsdauer

// Zeitplan (s): Achse wischt bis zur zuletzt ausgewerteten Session, Kästchen wachsen beim Erreichen,
// dann Marke, dann die gestrichelte Strecke und die Urne der nächsten Wahl
export const LEG_T = { axis: 0.15, axisDur: 1.1, box: 0.22, lead: 0.08, label: 0.25, openPause: 0.15, openDur: 0.5, urn: 0.3 } as const
const LEG_YEAR_MIN = 0.12 // Jahreszahl nur in Jahresstücken ab diesem Anteil der Achse (Platz, keine Regel)

// Breite der Kästchen in px (gleiche Werte in styles.css, .nug-leg-box): mindestens min, aber bis zum
// nächsten Kästchen bleiben immer gap frei; floor nur, damit ein Kästchen nie verschwindet.
export const LEG_BOX = { min: 5, gap: 3, floor: 1 } as const

// Lage eines Kästchens in px bei einer Bühnenbreite von stage px, wie die CSS-Formel sie rechnet
export function legBoxPx(box: { x0: number; x1: number; gap: number | null }, stage: number): { left: number; width: number } {
  const w = Math.max(LEG_BOX.min, (box.x1 - box.x0) * stage)
  const room = box.gap == null ? Infinity : box.gap * stage - LEG_BOX.gap
  return { left: box.x0 * stage, width: Math.max(LEG_BOX.floor, Math.min(w, room)) }
}

export interface LegBox<S extends DatedSession = DatedSession> {
  session: S
  x0: number
  x1: number
  special: boolean
  gap: number | null // Abstand bis zum Beginn des nächsten Kästchens (Anteil), null beim letzten
  d: number
}

export interface LegYear {
  year: number
  tick: number | null // 1. Januar, nur innerhalb der Achse
  mid: number // Mitte des Jahresstücks
  label: boolean // breit genug für die Jahreszahl
}

export interface LegAxis<S extends DatedSession = DatedSession> {
  a: number // Beginn der Legislatur, UTC
  b: number // Beginn plus TERM_YEARS Jahre, UTC
  electionYear: number
  nextElectionYear: number
  final: boolean // Legislatur abgeschlossen
  boxes: LegBox<S>[] // nach Beginn
  latest: LegBox<S> | null // zuletzt ausgewertet (jüngste Session im Index), null bei abgeschlossener Legislatur
  xEnd: number // Ende der jüngsten Session (0 ohne Session)
  xAxis: number // Ende der durchgezogenen Achse: 1 bei abgeschlossener Legislatur, sonst xEnd
  years: LegYear[]
  tLabel: number
  tOpen: number
  tUrn: number
  end: number
}

export function legislatureAxis<S extends DatedSession>(from: string, sessions: readonly S[], final = false): LegAxis<S> | null {
  const a = utcDay(from)
  if (Number.isNaN(a)) return null
  const y0 = new Date(a).getUTCFullYear()
  const b = Date.UTC(y0 + TERM_YEARS, new Date(a).getUTCMonth(), new Date(a).getUTCDate())
  const span = b - a
  const clamp = (v: number) => Math.min(1, Math.max(0, v))
  const boxes: LegBox<S>[] = [...sessions]
    .sort((p, q) => utcDay(p.start) - utcDay(q.start))
    .map((s) => ({ session: s, x0: clamp((utcDay(s.start) - a) / span), x1: clamp((utcDay(s.end) + DAY - a) / span), special: s.sessionType === SESSION_TYPE_SPECIAL, gap: null, d: 0 }))
    .filter((x) => x.x1 > x.x0)
  for (let i = 0; i + 1 < boxes.length; i++) boxes[i].gap = boxes[i + 1].x0 - boxes[i].x0
  const xEnd = boxes.at(-1)?.x1 ?? 0
  const xAxis = final ? 1 : xEnd
  for (const x of boxes) x.d = Math.max(0, LEG_T.axis + (LEG_T.axisDur * ((x.x0 + x.x1) / 2)) / Math.max(xAxis, 1e-9) - LEG_T.lead)
  const years: LegYear[] = []
  for (let y = y0; y <= y0 + TERM_YEARS; y++) {
    const j = Date.UTC(y, 0, 1)
    const s0 = Math.max(j, a)
    const s1 = Math.min(Date.UTC(y + 1, 0, 1), b)
    if (s1 <= s0) continue
    const tick = j > a && j < b ? (j - a) / span : null
    years.push({ year: y, tick, mid: ((s0 + s1) / 2 - a) / span, label: (s1 - s0) / span >= LEG_YEAR_MIN })
  }
  const latest = final ? null : (boxes.at(-1) ?? null)
  const tLabel = latest ? latest.d + LEG_T.label : 0
  const axisDone = xAxis > 0 ? LEG_T.axis + LEG_T.axisDur : 0
  // Abgeschlossen: keine gestrichelte Strecke, die Urne der nächsten Wahl erscheint, wenn die Achse ankommt
  const tOpen = final ? axisDone : axisDone + LEG_T.openPause
  const tUrn = final ? axisDone : tOpen + LEG_T.openDur
  return { a, b, electionYear: y0, nextElectionYear: y0 + TERM_YEARS, final, boxes, latest, xEnd, xAxis, years, tLabel, tOpen, tUrn, end: Math.max(tUrn + LEG_T.urn, tLabel + 0.3) }
}
