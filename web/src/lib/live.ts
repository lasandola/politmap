import type { SessionHead } from '../data/types'
import { zurichDay } from './schedule.ts'
import { sessionWeek } from './sessionView.ts'

// Hinweis «Session läuft» auf der Startseite (Freigabe 12.12.2026, Tafeln StandStartLaufend und
// StandStartLaufendMobil). Reine Auswahl ohne React, geprüft in scripts/live.test.mjs. Ob eine
// Session läuft, sagt allein der Status im Export (provisional); die Seite rechnet nichts nach.

type Council = SessionHead['council']
export type LiveHead = Pick<SessionHead, 'id' | 'council' | 'start' | 'end' | 'status' | 'lastSittingDay' | 'sittingDays' | 'source'>

// Stand der Auswertung: ein Tag für alle genannten Räte (n: Sitzungstag, 1-basiert, null wenn
// unbekannt oder je Rat verschieden) oder je Rat ein eigener Tag
export type LiveUntil = { kind: 'one'; day: string; n: number | null } | { kind: 'each'; days: { council: Council; day: string }[] }

export interface LiveSession<H extends LiveHead> {
  head: H // Kopf für Titel und Daten der Session (bei beiden Räten der des Nationalrats, dieselbe Session)
  council: Council | null // null: läuft in beiden Räten, Satz ohne Rat
  week: number
  weeks: number
  end: string
  until: LiveUntil | null // null: kein Sitzungstag mit Daten, der Satz entfällt
}

const scopeOf = (id: string) => id.replace(/^[a-z]+-/, '')

// Sitzungstag als Stelle in sittingDays des Rats (1-basiert), null wenn der Tag fehlt
export function sittingDayNumber(h: Pick<LiveHead, 'sittingDays'>, day: string): number | null {
  const i = h.sittingDays.indexOf(day)
  return i < 0 ? null : i + 1
}

// Woche aus dem Abruftag in Zürich (wie «Stand der Session» auf der Session-Seite)
function weekOf(h: Pick<LiveHead, 'start' | 'end'>, downloadedAt: string) {
  return sessionWeek(h.start, h.end, zurichDay(new Date(downloadedAt)))
}

// Laufende Sessionen aus den Köpfen der neusten Session je Rat, Nationalrat vor Ständerat.
// - Beide Räte in derselben Session (gleiche Session-Nummer): ein Eintrag ohne Rat. Gilt für
//   beide Räte derselbe letzte Sitzungstag, ein Satz mit diesem Tag (Nummer nur, wenn sie in
//   beiden Räten gleich ist). Sonst nennt der Satz je Rat den eigenen Tag, ohne Nummer: Der
//   spätere Stand gilt nicht für beide Räte, und keiner der Räte wird bevorzugt. Die Woche kommt
//   aus dem jüngeren Abruf.
// - Läuft nur in einem Rat eine Session oder in den Räten je eine andere: je Rat ein Eintrag
//   mit Rat und dessen Sitzungstag.
export function liveSessions<H extends LiveHead>(nr: H | null, sr: H | null): LiveSession<H>[] {
  const running = [nr, sr].filter((h): h is H => h != null && h.status === 'provisional')
  const [a, b] = running
  if (a && b && scopeOf(a.id) === scopeOf(b.id)) {
    const fetched = Date.parse(a.source.downloadedAt) >= Date.parse(b.source.downloadedAt) ? a.source.downloadedAt : b.source.downloadedAt
    const days = running.flatMap((h) => (h.lastSittingDay ? [{ council: h.council, day: h.lastSittingDay }] : []))
    let until: LiveUntil | null = null
    // Nur ein Rat mit Sitzungstag: der Satz nennt diesen Rat und seinen Tag
    if (days.length === 1) until = { kind: 'each', days }
    else if (days.length === 2) {
      if (days[0].day === days[1].day) {
        const ns = running.map((h) => sittingDayNumber(h, days[0].day))
        until = { kind: 'one', day: days[0].day, n: ns[0] != null && ns[0] === ns[1] ? ns[0] : null }
      } else until = { kind: 'each', days }
    }
    return [{ head: a, council: null, ...weekOf(a, fetched), end: a.end, until }]
  }
  return running.map((h) => ({
    head: h,
    council: h.council,
    ...weekOf(h, h.source.downloadedAt),
    end: h.end,
    until: h.lastSittingDay ? { kind: 'one', day: h.lastSittingDay, n: sittingDayNumber(h, h.lastSittingDay) } : null,
  }))
}
