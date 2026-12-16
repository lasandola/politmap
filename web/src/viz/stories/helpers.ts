import type { CouncilKey, GroupCode, Lang, Stories, StoriesCouncil, StoryStack, StoryVote } from '../../data/types'
import { type Messages, formatDay } from '../../i18n'
import { standLine } from '../../lib/dataStatus'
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

// Sitze einer Abstimmung: je Fraktion Ja (gefüllt), Enthaltung (blass),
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

// Adresse einer Karte: Seite ihres Stapels mit Sprung zur Karte (#karte-3). Links zum Geschäft tragen
// ?story=5216.2026-12-10.3, damit die Geschäftsseite «Zurück zur Story» anbieten kann.
export const cardAnchor = (i: number) => `karte-${i + 1}`
export const storyParam = (sessionId: number | string, stack: string, i: number) => `${sessionId}.${stack}.${i + 1}`

// Stand der Karte (Kom-Konzept «Datenstand»): bis wohin die Daten reichen, der letzte Sitzungstag je Rat,
// abgeschlossen mit Jahr. Gleicher Tag in allen Räten nur einmal, sonst je Rat. Nie die Abrufzeit.
export function standOfStories(stories: Stories, councils: CouncilKey[], m: Messages): string | null {
  const done = stories.status !== 'provisional'
  const dates = councils.flatMap((c) => {
    const day = stories.councils[c]?.sittingDays.at(-1)
    return day ? [{ council: m.council[COUNCIL[c]], date: formatDay(day, m, done) }] : []
  })
  return standLine(dates, m)
}

// Titel der Seite eines Stapels (Browser, Vorrendern): kurzer Tag ohne Wochentag und Jahr (das Jahr steht
// im Sessionstitel), damit der Titel um 60 Zeichen bleibt. «Tag für Tag: 10. Dezember · Wintersession 2026 · Politmap»
export function stackPageTitle(stories: Stories, stack: StoryStack | undefined, done: boolean, lang: Lang, m: Messages): string {
  // «bisher» kurz wie auf der Kachel («Bisher»), nach der Session «Die ganze Session»
  const day = stack ? (stack.kind === 'sofar' ? (done ? m.stories.sofar(true) : m.stories.tileSofar(false)) : formatDay(stack.date, m)) : null
  return [day ? m.stories.page.title(day) : m.stories.title, sessionTitle(stories, lang, m), m.brand].join(' · ')
}
