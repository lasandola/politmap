import type { Lang, ScopeIndex, SessionRef, SessionReport } from '../data/types'
import type { Messages } from '../i18n/de'
import { type CalendarSlot, type Season, legislatureCalendar, seasonOf, slotOf } from './season.ts'
import { splitSessionId } from './route.ts'

export { type CalendarSlot, type Season, legislatureCalendar, seasonOf, slotOf }

// Session aus dem Index eines Rats (index-<rat>.json), wie sie die Wähler und Seiten bekommen
export type IndexedSession = ScopeIndex['legislatures'][number]['sessions'][number]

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

export function isProvisional(r: Pick<SessionReport, 'status'>): boolean {
  return r.status === 'provisional'
}

// Session eines Rats zur selben Zeit wie at (gleiche Nummer der Parlamentsdienste), sonst die jüngste
// davor: Sitze des anderen Rats für die Häppchen. Ohne Index oder Session null.
export function sessionAtSameTime(index: ScopeIndex | null | undefined, at: { id: string; start: string }): IndexedSession | null {
  if (!index) return null
  const all = index.legislatures.flatMap((l) => l.sessions)
  const { scope } = splitSessionId(at.id)
  const same = all.find((s) => splitSessionId(s.id).scope === scope)
  return same ?? all.filter((s) => s.start <= at.start).sort((a, b) => a.start.localeCompare(b.start)).at(-1) ?? null
}
