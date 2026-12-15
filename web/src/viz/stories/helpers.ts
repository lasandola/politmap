import type { CouncilKey, GroupCode, Lang, Stories, StoriesCouncil, StoryStack, StoryVote } from '../../data/types'
import { type Messages, formatDay } from '../../i18n'
import { sessionTitle } from '../../lib/sessions'
import { boxCells, boxColumnsFor } from '../../lib/stories'

// Hilfen der Story-Karten ohne Komponenten (figures.tsx und StoryCard.tsx zeichnen): Sitze, Kästchen, Daten

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

export type SeatMark = 'fill' | 'ring' | 'small' | 'dash' | 'pale' | 'away' | 'other' | 'president'

export interface HallSeat {
  code: GroupCode | null // null: ohne ausgewertete Fraktion oder Präsidium (vorne in der Mitte)
  mark: SeatMark
}

// Sitze eines Rats nach Fraktion (Einordnung, häufigste Mehrheit)
export function councilSeats(c: StoriesCouncil, mark: (code: GroupCode) => SeatMark = () => 'fill'): HallSeat[] {
  return c.seats.groups.flatMap((g) => Array.from({ length: g.seats }, () => ({ code: g.code, mark: mark(g.code) })))
}

// Sitze einer Abstimmung (Redesign, Tafeln IG2 bis IG4): je Fraktion Ja (gefüllt), Enthaltung (blass),
// Nein (Ring), ohne Stimme (klein grau)
export function voteSeats(v: StoryVote): HallSeat[] {
  return v.groups.flatMap((g) => [
    ...Array.from({ length: g.yes }, () => ({ code: g.group, mark: 'fill' as const })),
    ...Array.from({ length: g.abstain }, () => ({ code: g.group, mark: 'pale' as const })),
    ...Array.from({ length: g.no }, () => ({ code: g.group, mark: 'ring' as const })),
    ...Array.from({ length: g.absent }, () => ({ code: g.group, mark: 'away' as const })),
  ])
}

// Kästchenfelder: eine Zelle je gezählte Abstimmung, Lücke zwischen Geschäften; gleiche Zellgrösse
// für alle Felder der Karte (gleiche Spalten und Höhe)
export function boxLayout(fields: { perBusiness: { votes: number }[] }[]) {
  const cells = fields.map((f) => boxCells(f.perBusiness))
  const maxCells = Math.max(1, ...cells.map((c) => (c.length ? c[c.length - 1] + 1 : 0)))
  const cols = boxColumnsFor(maxCells)
  const rows = Math.max(1, Math.ceil(maxCells / cols))
  return { cells, cols, rows }
}

// Wochentag kurz und Tag, z. B. «Do 10.12.»
// year: Jahr der Session; ein Tag aus einem anderen Jahr bekommt das Jahr dazu («Di 28.4.2025»)
export function dayShort(iso: string, m: Messages, year?: string): string {
  const d = new Date(`${iso}T12:00:00`)
  const wd = new Intl.DateTimeFormat(m.locale, { weekday: 'short' }).format(d).replace(/\.$/, '')
  const [yy, mm, dd] = iso.split('-')
  return `${wd} ${Number(dd)}.${Number(mm)}.${year && yy !== year ? yy : ''}`
}

// Abrufzeit kurz in Zürcher Zeit: Tag «12.12.» und Uhrzeit «13:32»
function fetchedShort(iso: string): { day: string; time: string } {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat('de-CH', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Europe/Zurich' })
      .formatToParts(new Date(iso))
      .map((x) => [x.type, x.value]),
  )
  return { day: `${p.day}.${p.month}.`, time: `${p.hour}:${p.minute}` }
}

// «12.12., 13:32» für einen Rat; mehrere Räte am gleichen Tag «12.12., NR 13:32, SR 07:01»
export function fetchedLine(stories: Stories, councils: CouncilKey[], m: Messages): string | null {
  const list = councils.flatMap((c) => (stories.source[c]?.downloadedAt ? [{ c, ...fetchedShort(stories.source[c].downloadedAt) }] : []))
  if (!list.length) return null
  if (list.length === 1) return `${list[0].day}, ${list[0].time}`
  if (list.every((x) => x.day === list[0].day)) return [list[0].day, ...list.map((x) => `${m.stories.councilShort[COUNCIL[x.c]]} ${x.time}`)].join(', ')
  return list.map((x) => `${m.stories.councilShort[COUNCIL[x.c]]} ${x.day}, ${x.time}`).join(', ')
}

// Titel der Seite eines Stapels (Browser, Vorrendern): kurzer Tag ohne Wochentag und Jahr (das Jahr steht
// im Sessionstitel), damit der Titel um 60 Zeichen bleibt. «Tag für Tag: 10. Dezember · Wintersession 2026 · Politmap»
export function stackPageTitle(stories: Stories, stack: StoryStack | undefined, done: boolean, lang: Lang, m: Messages): string {
  // «bisher» kurz wie auf der Kachel («Bisher»), nach der Session «Die ganze Session»
  const day = stack ? (stack.kind === 'sofar' ? (done ? m.stories.sofar(true) : m.stories.tileSofar(false)) : formatDay(stack.date, m)) : null
  return [day ? m.stories.page.title(day) : m.stories.title, sessionTitle(stories, lang, m), m.brand].join(' · ')
}
