import type { Lang, SessionRef, SessionReport } from '../data/types'
import type { Messages } from '../i18n/de'
import { type Season, seasonOf } from './season.ts'
import { splitSessionId } from './route'

export { type Season, seasonOf }

// Session-ID der Parlamentsdienste: die ersten zwei Ziffern sind die Legislatur (5216 -> 52).
// Sobald der Index pro Rat die Legislatur liefert, kommt sie von dort.
export function legislatureOf(id: string): number {
  const num = Number(splitSessionId(id).scope)
  return Math.floor(num / 100)
}

// Titel aus den Daten; fehlt er in der Sprache der Seite, aus Jahreszeit und Jahr. Die Stationen
// eines Geschäfts führen keine Sessionsart: dort fällt eine Sommersession mit Beginn im Mai auf
// den deutschen Titel zurück.
export function sessionTitle(s: Pick<SessionRef, 'title' | 'start'> & { sessionType?: string | null }, lang: Lang, m: Messages): string {
  const own = s.title[lang]
  if (own) return own
  const season = seasonOf({ start: s.start, sessionType: s.sessionType ?? null })
  return season ? m.season[season](Number(s.start.slice(0, 4))) : s.title.de
}

export interface CalendarSlot {
  season: Season
  year: number
}

// Ordentliche Sessionen einer Legislatur: Winter des Wahljahrs bis Herbst vier Jahre später (16)
export function legislatureCalendar(n: number): { years: string; slots: CalendarSlot[] } {
  const y0 = 2019 + (n - 51) * 4
  const slots: CalendarSlot[] = [{ season: 'winter', year: y0 }]
  for (let y = y0 + 1; y <= y0 + 4; y++) {
    const seasons: Season[] = y === y0 + 4 ? ['spring', 'summer', 'autumn'] : ['spring', 'summer', 'autumn', 'winter']
    for (const season of seasons) slots.push({ season, year: y })
  }
  return { years: `${y0}–${y0 + 4}`, slots }
}

export function slotOf(s: Pick<SessionRef, 'start'> & { sessionType: string | null }): CalendarSlot | null {
  const season = seasonOf(s)
  return season ? { season, year: Number(s.start.slice(0, 4)) } : null
}

export function isProvisional(r: Pick<SessionReport, 'status'>): boolean {
  return r.status === 'provisional'
}
