import type { GroupCode, Lang, Patterns, SessionHead } from '../data/types'
import { type Messages, listJoin } from '../i18n'
import { type DeckSlide, deckSlides } from './deck'
import { abbrs } from './groups'
import { majorityName } from './majorityName'

// Sätze der Folien im Kopf der Bilanz als Text (viz/SessionDeck.tsx), ohne React: für die Ansage im
// Deck und als Beschreibung der Seite (usePageHead auf Rats- und Legislaturseite). Gleicher Satz wie
// die erste Folie, die das Vorrendern als Beschreibung nimmt (.bk-lead, scripts/prerender.mjs).

type Item = Patterns['items'][number]
export type DeckTextReport = Pick<SessionHead, 'totals' | 'headline' | 'coalitionTypes' | 'groups'>

// Folien in ihrer Reihenfolge (lib/deck.ts) aus Bericht und Mustern
export function deckPlan(report: Pick<DeckTextReport, 'totals' | 'headline' | 'coalitionTypes'>, patterns: Patterns | null): DeckSlide<Item>[] {
  return deckSlides({
    counted: report.totals.counted,
    headline: report.headline,
    items: patterns?.items ?? [],
    otherMaxCount: patterns?.other.maxCount,
    hasCross: report.coalitionTypes.some((c) => c.type === 'cross_camp'),
  })
}

// Satzvorlage einer Musterfolie: Namen (oder Platzhalter), Anzahl, gezählte Abstimmungen
export function patternTemplate(s: Extract<DeckSlide<Item>, { kind: 'pattern' }>, k: number, m: Messages): (g: string, n: number, counted: number) => string {
  if (s.role === 'among') return (g, n, c) => m.bilanz.headlineAmong(k, g, n, c)
  if (s.role === 'tiedFirst') return (g, n, c) => m.deck.tiedFirst(g, n, c, s.tied ?? 1)
  return m.deck[s.role]
}

// Name eines Musters im Satz der Folie: mitten im Satz der Name, der mit dem Unterschied beginnt
// («… bildeten alle ausser SVP die Mehrheit», lib/majorityName.ts). Die Vorlage «among» setzt den Namen
// als Einzahl («kam … am häufigsten vor»): dort weiter die Fraktionen der Mehrheit.
export function slideNames(s: Extract<DeckSlide<Item>, { kind: 'pattern' }>, groups: DeckTextReport['groups'], lang: Lang, m: Messages): string {
  const codes: GroupCode[] = s.item.majority
  return s.role === 'among' ? listJoin(abbrs(groups, codes, lang), m) : majorityName(groups, codes, lang, m, true)
}

// Satz einer Folie als Text, Fraktionen als Kürzel in der Folge des Berichts
export function slideText(s: DeckSlide<Item>, report: DeckTextReport, k: number, lang: Lang, m: Messages): string {
  const counted = report.totals.counted
  if (s.kind === 'cross') return m.deck.cross(report.coalitionTypes.find((c) => c.type === 'cross_camp')?.count ?? 0, counted)
  return patternTemplate(s, k, m)(slideNames(s, report.groups, lang, m), s.item.count, counted)
}

// Kernsatz der Seite: Satz der ersten Folie; ohne gezählte Abstimmung der Satz der leeren Karte.
// Gibt es trotz gezählter Abstimmungen keine Folie (ältere Exporte), null.
export function deckLead(report: DeckTextReport, patterns: Patterns | null, lang: Lang, m: Messages): string | null {
  if (report.totals.counted <= 0) return m.bilanz.headlineNone
  const first = deckPlan(report, patterns)[0]
  return first ? slideText(first, report, patterns?.items.length ?? 0, lang, m) : null
}
