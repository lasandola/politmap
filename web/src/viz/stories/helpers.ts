import type { MouseEvent } from 'react'
import type { BusinessAcross, CouncilKey, FinalResult, GroupCode, Lang, LocalizedText, Stories, StoriesCouncil, StoryOverview, StoryStack, StoryVote } from '../../data/types'
import { type Messages, formatDay, pick } from '../../i18n'
import { firstTeaser } from '../../lib/aiTexts'
import { COUNCILS } from '../../lib/combined'
import { type StandHead, standSummary } from '../../lib/dataStatus'
import { businessPath, sessionPagePath } from '../../lib/route'
import { sessionTitle } from '../../lib/sessions'
import { type DecisionSign, type ItemState, type ViewCard, boxCells, boxColumnsFor, decisionSign, isBill, shortName } from '../../lib/stories'

// Hilfen der Clips ohne Komponenten (figures.tsx und Clip.tsx zeichnen): Sitze, Kästchen, Daten, Namen der Folgen

export type SeatMark = 'fill' | 'ring' | 'dash' | 'pale' | 'away'

export interface HallSeat {
  code: GroupCode | null // null: ohne Fraktionsfarbe (Auftakt auf Rot)
  mark: SeatMark
}

// Sitze eines Rats ohne Fraktionsfarbe (Auftakt des Tages: welche Räte tagten): gefüllt, oder gestrichelt,
// wenn der Rat nicht tagte
export function councilSeats(c: StoriesCouncil, sitting: boolean): HallSeat[] {
  return Array.from({ length: c.seats.total }, () => ({ code: null, mark: sitting ? ('fill' as const) : ('dash' as const) }))
}

// Sitze einer Abstimmung: je Fraktion (displayOrder) Ja (gefüllt), Nein (Ring), Enthaltung (blass),
// ohne Stimme (kleiner Punkt)
export function voteSeats(v: StoryVote): HallSeat[] {
  return v.groups.flatMap((g) => [
    ...Array.from({ length: g.yes }, () => ({ code: g.group, mark: 'fill' as const })),
    ...Array.from({ length: g.no }, () => ({ code: g.group, mark: 'ring' as const })),
    ...Array.from({ length: g.abstain }, () => ({ code: g.group, mark: 'pale' as const })),
    ...Array.from({ length: g.absent }, () => ({ code: g.group, mark: 'away' as const })),
  ])
}

// Kästchenfelder: eine Zelle je gezählte Abstimmung, Lücke zwischen Geschäften; gleiche Zellgrösse
// für alle Felder der Karte (gleiche Spalten und Höhe)
export function boxLayout(fields: { perBusiness: { votes: number }[] }[], minCols = 0) {
  const cells = fields.map((f) => boxCells(f.perBusiness))
  const maxCells = Math.max(1, ...cells.map((c) => (c.length ? c[c.length - 1] + 1 : 0)))
  const cols = Math.max(boxColumnsFor(maxCells), minCols)
  const rows = Math.max(1, Math.ceil(maxCells / cols))
  return { cells, cols, rows }
}

const noon = (iso: string) => new Date(`${iso}T12:00:00Z`)
const isoDay = (d: Date) => d.toISOString().slice(0, 10)

// Tag plus n Tage (nur Lage im Kalender, keine Auswertung)
export function addDays(iso: string, n: number): string {
  const d = noon(iso)
  d.setUTCDate(d.getUTCDate() + n)
  return isoDay(d)
}

// Montag der Woche eines Tages (Wochen Montag bis Sonntag wie im Export)
export function mondayOf(iso: string): string {
  return addDays(iso, -((noon(iso).getUTCDay() + 6) % 7))
}

// Felder einer Kalenderwoche: Montag bis Freitag, Samstag und Sonntag nur, wenn dort ein Sitzungstag liegt
export function weekCells(monday: string, sitting: ReadonlySet<string>): { day: string; on: boolean }[] {
  const days = Array.from({ length: 7 }, (_, i) => addDays(monday, i))
  const last = days[6] && sitting.has(days[6]) ? 7 : sitting.has(days[5]) ? 6 : 5
  return days.slice(0, last).map((day) => ({ day, on: sitting.has(day) }))
}

// Wochentag kurz («Do»)
export function weekdayShort(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { weekday: 'short' }).format(new Date(`${iso}T12:00:00`)).replace(/\.$/, '')
}

// Wochentag kurz und Tag, z. B. «Do 10.12.»
// year: Jahr der Session; ein Tag aus einem anderen Jahr bekommt das Jahr dazu («Di 28.4.2025»)
export function dayShort(iso: string, m: Messages, year?: string): string {
  const [yy, mm, dd] = iso.split('-')
  return `${weekdayShort(iso, m)} ${Number(dd)}.${Number(mm)}.${year && yy !== year ? yy : ''}`
}

// Wochentag und Tag getrennt, für das grosse Datum im Auftakt («Donnerstag» / «10. Dezember»)
export function weekdayAndDay(iso: string, m: Messages): { weekday: string; day: string } {
  const wd = new Intl.DateTimeFormat(m.locale, { weekday: 'long' }).format(new Date(`${iso}T12:00:00`))
  return { weekday: wd.charAt(0).toUpperCase() + wd.slice(1), day: formatDay(iso, m) }
}

// Wochentag und Tag in einem («Donnerstag, 10. Dezember»), für Sätze
export function weekdayDay(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date(`${iso}T12:00:00`))
}

// Zeitraum ohne Jahr, z. B. «7.–10. Dezember», «30. November – 18. Dezember»; ein Tag allein wie formatDay
export function dayRange(from: string, to: string, m: Messages): string {
  const f = new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'long' })
  return from === to ? f.format(new Date(`${from}T12:00:00`)) : f.formatRange(new Date(`${from}T12:00:00`), new Date(`${to}T12:00:00`))
}

// Adresse eines Clips: Seite seiner Folge mit Sprung zum Clip (#karte-3; der Name des Ankers bleibt, damit
// geteilte Links weiter gelten). Links zum Geschäft tragen ?story=5216.2026-12-10.3, damit die
// Geschäftsseite den Rückweg anbieten kann.
export const cardAnchor = (i: number) => `karte-${i + 1}`
export const storyParam = (sessionId: number | string, stack: string, i: number) => `${sessionId}.${stack}.${i + 1}`

// Datenstand der Bühne: derselbe eine Wert wie die Kapsel im Kopf über alle Räte der Session (Entscheid
// 16.12.2026, lib/standPoint.ts), absolut: vorläufig die jüngste letzte Abstimmung mit Uhrzeit (ohne
// lastVoteAt der letzte Sitzungstag), abgeschlossen der letzte Sitzungstag mit Jahr. Nie die Abrufzeit.
// Nur Tag und Zeit, ohne das Wort «Stand»: Der Fuss schreibt «Daten vom …» (stories.ig.source), weil
// «Stand ‹Tag›» auf der Bühne den Zeitraum der Folge nennt.
export function standOfStories(heads: StandHead[], m: Messages): string | null {
  const point = heads.length ? standSummary(heads, m).point : null
  if (!point) return null
  const day = formatDay(point.day, m, point.withYear)
  return point.time ? m.status.standTime(day, point.time) : day
}

const overviewOf = (stack: StoryStack) => stack.cards.find((c): c is StoryOverview => c.type === 'overview')

// Erster Tag des Zeitraums einer Folge: aus dem Auftakt (ab Regeln 0.20.0), sonst der Beginn der Session
export function stackFrom(stories: Pick<Stories, 'start'>, stack: StoryStack): string {
  return stack.kind === 'day' ? stack.date : (overviewOf(stack)?.from ?? stories.start)
}

// Name einer Folge: Tag «10. Dezember», Woche «Woche 2 von 3», Session «Bisher in dieser Session» bzw.
// «Die ganze Session»
export function stackName(stack: StoryStack, done: boolean, m: Messages): string {
  if (stack.kind === 'sofar') return m.stories.sofar(done)
  if (stack.kind === 'day') return formatDay(stack.date, m)
  const o = overviewOf(stack)
  return o ? m.stories.weekOf(o.week, o.weeks) : m.stories.entry.weekChip(stack.week ?? 0)
}

// Name mit Zeitraum, für den Lead der Seite und den Namen des Dialogs: «Woche 2 von 3 (7.–10. Dezember)»
export function stackNameLong(stories: Pick<Stories, 'start'>, stack: StoryStack, done: boolean, m: Messages): string {
  const name = stackName(stack, done, m)
  return stack.kind === 'week' ? `${name} (${dayRange(stackFrom(stories, stack), stack.date, m)})` : name
}

// Titel der Seite einer Folge (Browser, Vorrendern, Suchmaschinen): Folge, dann Session, kurzer Tag ohne
// Wochentag und Jahr (das Jahr steht im Sessionstitel). «Clips: 10. Dezember · Wintersession 2026 ·
// Politmap», die Folge der Session nur mit ihrem Namen («Clips: Wintersession 2026 · Politmap»). Die Marke
// steht nur am Schluss, wenn der Titel damit höchstens PAGE_TITLE_MAX Zeichen hat.
export const PAGE_TITLE_MAX = 60
export function stackPageTitle(stories: Stories, stack: StoryStack | undefined, done: boolean, lang: Lang, m: Messages): string {
  const session = sessionTitle(stories, lang, m)
  const parts = !stack ? [m.stories.title, session] : stack.kind === 'sofar' ? [m.stories.page.tab(session)] : [m.stories.page.tab(stackName(stack, done, m)), session]
  const full = [...parts, m.brand].join(' · ')
  return [...full].length <= PAGE_TITLE_MAX ? full : parts.join(' · ')
}

// Zahl und Wort eines Katalogtexts der Form «34 Abstimmungen» getrennt, damit die Zahl gross stehen kann
export function numWord(text: string): { num: string; word: string } {
  const i = text.indexOf(' ')
  return i < 0 ? { num: text, word: '' } : { num: text.slice(0, i), word: text.slice(i + 1) }
}

// --- Clips: Zusammenhang, Namen und Absprünge (ohne Komponenten) --------------------------------

export const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

export interface ClipContext {
  stories: Stories
  stack: StoryStack
  done: boolean // Session vorbei: keine «bisher»-Wörter
  today: string // heute in Zürich (JJJJ-MM-TT): vergangener Tag in der Vergangenheitsform
  index: number // Stelle des Clips in der Folge (ab 0), für seine Adresse
  shells: ReadonlyMap<number, BusinessAcross | null> // Schalen der Geschäfte (Anzahl Entwürfe, KI-Satz ausserhalb)
}

export const shortOf = (title: LocalizedText, lang: Lang, type?: { code?: string } | null) => shortName(pick(title, lang), lang, isBill(type))

// Zeichen im Kreis: Entscheid nach Klasse, dazu die Uhr für «noch offen» der Schlussentscheide
export type DiscSign = DecisionSign | 'pending'
export const finalSign = (r: FinalResult): DiscSign => (r === 'adopted' ? 'yes' : r === 'rejected' ? 'no' : 'pending')
// Zeichen zum Zustand eines Entscheids (Clip, Zeile, Liste der Clips): Schlussentscheid vor Klasse
export const stateSign = (s: Pick<ItemState, 'final' | 'cls'>): DiscSign => (s.final ? finalSign(s.final) : decisionSign(s.cls))

// Kurztitel eines Clips (Liste der Clips, Ansage beim Wechsel, Name beim Teilen). Entscheid: am Tag mit dem
// Rat, der entschied; in Woche und Session nur der Kurzname, weil der Clip dort den Stand der Vorlage zeigt
// und nicht den Entscheid eines Rats.
export function clipTitle(card: ViewCard, ctx: Pick<ClipContext, 'done'>, lang: Lang, m: Messages): string {
  switch (card.type) {
    case 'overview':
      return m.stories.feed.name.overview
    case 'decision':
      return card.scope === 'day' ? `${m.council[COUNCIL[card.council]]}${m.punct.colon}${shortOf(card.title, lang, card.businessType).text}` : shortOf(card.title, lang, card.businessType).text
    case 'wholeDay':
      return m.stories.wholeDay.titleBoth
    case 'finals':
      return m.stories.clip.finals.title
    case 'alsoDecided':
      return m.stories.also.title
    case 'sessionDecisions':
      return m.stories.sessionList.title(ctx.done)
    case 'pattern':
      return m.stories.pattern.plain(ctx.done)
    case 'outro':
      return m.stories.feed.name.outro
  }
}

// Absprung eines Clips, ausserhalb der Bühne (Leiste im Feed, unter dem Clip auf der Seite)
export function clipLink(card: ViewCard, ctx: Pick<ClipContext, 'stories' | 'stack' | 'index'>, lang: Lang, m: Messages): { href: string; text: string } | null {
  const biz = (id: number) => `${businessPath(lang, id)}?story=${storyParam(ctx.stories.sessionId, ctx.stack.id, ctx.index)}`
  if (card.type === 'decision') return { href: biz(card.businessId), text: m.stories.toBusiness }
  if (card.type === 'wholeDay') {
    const rows = COUNCILS.flatMap((c) => (card.councils[c] ? [card.councils[c]] : []))
    if (rows.length === 1) return { href: biz(rows[0].businessId), text: m.stories.toBusiness }
  }
  if (card.type === 'wholeDay' || card.type === 'pattern') return { href: sessionPagePath(lang, ctx.stories.sessionId), text: m.stories.toSession }
  return null
}

// KI-Satz zum Geschäft eines Entscheid-Clips: nur exportierte Texte, nie auf der Bühne (A74)
export function clipTeaser(card: ViewCard, shells: ClipContext['shells'], lang: Lang) {
  if (card.type !== 'decision') return null
  return firstTeaser(shells.get(card.businessId)?.business.texts, lang)
}

// Geschäfte, deren Schalen eine Folge braucht: Entscheid-Clips (Anzahl Entwürfe, KI-Satz) und die Liste
// älterer Dateien (Stand «bei dieser Vorlage»)
export function clipBusinessIds(stack: Pick<StoryStack, 'cards'>): number[] {
  return stack.cards.flatMap((c) => (c.type === 'decision' ? [c.businessId] : c.type === 'sessionDecisions' ? c.items.map((x) => x.businessId) : []))
}


// Gesehene Folgen: nur für die offene Seite gemerkt, nichts wird gespeichert
const seen = new Set<string>()
const keyOf = (stories: Pick<Stories, 'sessionId'>, s: Pick<StoryStack, 'id'>) => `${stories.sessionId}/${s.id}`
export const markSeen = (stories: Pick<Stories, 'sessionId'>, s: Pick<StoryStack, 'id'>) => void seen.add(keyOf(stories, s))
export const wasSeen = (stories: Pick<Stories, 'sessionId'>, s: Pick<StoryStack, 'id'>) => seen.has(keyOf(stories, s))

// Klick ohne Zusatztaste: Die Seite fängt ihn ab (Feed); sonst bleibt es ein Link
export const plainClick = (e: MouseEvent) => e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey

