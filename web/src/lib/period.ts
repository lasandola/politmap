import { type CalendarSlot, type Season, legislatureCalendar, seasonOf } from './season.ts'

// Wähler des Zeitraums (layout/PeriodPicker.tsx, Entwurf ZeitraumWahl, 20.12.2026): reine Auswahl
// ohne React, geprüft in scripts/period.test.mjs. Welche Sessionen der Wähler kennt, wohin ‹ ›
// blättern und wie das Raster aus Jahr und Jahreszeit aussieht. Die Seite rechnet nichts nach.

export interface PeriodSession {
  id: string // 'nr-5216'
  start: string
  end: string
  status: string
  legislature: number
  sessionType: string | null
}

const scopeOf = (id: string) => id.split('-')[1] ?? ''

// Sessionen des Wählers, älteste zuerst: mit Rat nur dessen Sessionen, sonst die Sessionen beider
// Räte, jede einmal (die erste im Index, Nationalrat vor Ständerat)
export function periodSessions<T extends PeriodSession>(all: readonly T[], council: 'nr' | 'sr' | null): T[] {
  const own = council
    ? all.filter((s) => s.id.startsWith(`${council}-`))
    : all.filter((s, i) => all.findIndex((x) => scopeOf(x.id) === scopeOf(s.id)) === i)
  return [...own].sort((a, b) => a.start.localeCompare(b.start))
}

// Vorherige und nächste ausgewertete Session zu einer Session ('5215'); null, wenn es keine gibt
export function sessionSteps<T extends PeriodSession>(own: readonly T[], scope: string): { current: T | null; prev: T | null; next: T | null } {
  const i = own.findIndex((s) => scopeOf(s.id) === scope)
  if (i < 0) return { current: null, prev: null, next: null }
  return { current: own[i], prev: own[i - 1] ?? null, next: own[i + 1] ?? null }
}

// Vorherige und nächste Legislatur unter den verfügbaren (sortiert oder nicht)
export function legSteps(available: readonly number[], n: number): { prev: number | null; next: number | null } {
  const before = available.filter((x) => x < n)
  const after = available.filter((x) => x > n)
  return { prev: before.length ? Math.max(...before) : null, next: after.length ? Math.min(...after) : null }
}

// Läuft die Session? Vorläufig und heute zwischen Beginn und Ende (wie isRunning in lib/stories.ts)
export function sessionRunning(s: Pick<PeriodSession, 'status' | 'start' | 'end'>, today: string): boolean {
  return s.status === 'provisional' && today >= s.start && today <= s.end
}

export const SEASONS: readonly Season[] = ['spring', 'summer', 'autumn', 'winter']
// Monat, für den ein Feld im Raster steht (Beschriftung «März», «Juni», «Sept.», «Dez.»)
export const SEASON_MONTH: Record<Season, number> = { spring: 3, summer: 6, autumn: 9, winter: 12 }

export type CellState = 'none' | 'session' | 'future' | 'missing'
export interface GridCell<T> {
  season: Season
  year: number
  // none: keine ordentliche Session in dieser Legislatur (vor dem ersten Winter, nach dem letzten
  // Herbst); session: ausgewertet; future: noch nicht ausgewertet und nach der neusten Session;
  // missing: vorbei, aber nicht ausgewertet
  state: CellState
  session: T | null
  selected: boolean
  tag: 'newest' | 'running' | null
}
export interface LegGrid<T> {
  legislature: number
  from: CalendarSlot // erste ordentliche Session (Winter des Wahljahrs)
  to: CalendarSlot // letzte ordentliche Session (Herbst vor der nächsten Wahl)
  years: { from: number; to: number }
  rows: { year: number; cells: GridCell<T>[] }[]
  special: { session: T; selected: boolean; tag: 'newest' | 'running' | null }[] // Sondersessionen
}

const monthKey = (year: number, month: number) => year * 12 + month

// Raster einer Legislatur: Spalten Frühling bis Winter, Zeilen die Jahre. selected: gewählte Session
// ('5215') oder null (Legislatur gewählt). Die jüngste ausgewertete Session trägt «neuste», solange
// sie läuft «läuft».
export function legislatureGrid<T extends PeriodSession>(n: number, own: readonly T[], selected: string | null, today: string): LegGrid<T> {
  const cal = legislatureCalendar(n)
  const newest = own.length ? own.reduce((a, b) => (b.start > a.start ? b : a)) : null
  const newestKey = newest ? monthKey(Number(newest.start.slice(0, 4)), Number(newest.start.slice(5, 7))) : -1
  const tagOf = (s: T): 'newest' | 'running' | null => (newest && s.id === newest.id ? (sessionRunning(s, today) ? 'running' : 'newest') : null)
  const inLeg = own.filter((s) => s.legislature === n)
  const rows: LegGrid<T>['rows'] = []
  for (let year = cal.from; year <= cal.to; year++) {
    const cells = SEASONS.map((season): GridCell<T> => {
      const inCal = cal.slots.some((x) => x.season === season && x.year === year)
      if (!inCal) return { season, year, state: 'none', session: null, selected: false, tag: null }
      const s = inLeg.find((x) => seasonOf(x) === season && Number(x.start.slice(0, 4)) === year) ?? null
      if (s) return { season, year, state: 'session', session: s, selected: scopeOf(s.id) === selected, tag: tagOf(s) }
      const state = monthKey(year, SEASON_MONTH[season]) > newestKey ? 'future' : 'missing'
      return { season, year, state, session: null, selected: false, tag: null }
    })
    rows.push({ year, cells })
  }
  const special = inLeg.filter((s) => seasonOf(s) === null).map((s) => ({ session: s, selected: scopeOf(s.id) === selected, tag: tagOf(s) }))
  return { legislature: n, from: cal.slots[0], to: cal.slots[cal.slots.length - 1], years: { from: cal.from, to: cal.to }, rows, special }
}
