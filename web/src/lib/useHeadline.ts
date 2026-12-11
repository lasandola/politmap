import type { Group, GroupCode, Headline, Lang, Patterns, ReportHead } from '../data/types'
import { listJoin, useI18n } from '../i18n'
import type { Messages } from '../i18n/de'
import { headlineItems } from './deck'
import { abbrs } from './groups'
import { sessionTitle } from './sessions'

export interface HeadlineInput {
  counted: number
  minVotes: number
  belowMinimum: boolean
  provisional: boolean
  headline: Headline | null | undefined
  items: { index: number; majority: GroupCode[]; count: number }[]
  otherMaxCount: number | undefined
  groups: Group[] // Namen der Fraktionen (Fraktionen der Bundesversammlung, in beiden Räten gleich)
}

// Muster der Schlagzeile in der Reihenfolge des Satzes (Konzeptprüfung PR 88, K2): lib/deck.ts
export { headlineItems }

// Schlagzeile aus der Vorlage: häufigstes Muster mit Anzahl, das zweite nur «knapp dahinter»
// (headline.close). Bei Gleichstand alle gleichauf liegenden Muster (headline.tiedWith, auch unter
// minVotes). Kam eine übrige Zusammensetzung mindestens so oft vor (other.maxCount), nicht
// «am häufigsten». null: keine Schlagzeilendaten (ältere Exporte), der Aufrufer wählt den Rückfall.
export function headlineText(x: HeadlineInput, lang: Lang, m: Messages): string | null {
  const { counted, headline: h } = x
  if (!counted) return m.bilanz.headlineNone
  const first = h ? x.items.find((it) => it.index === h.first) : undefined
  if (!h || !first) return x.items.length ? m.bilanz.headlineBelow(counted, x.minVotes, x.provisional) : null
  const names = (codes: GroupCode[]) => listJoin(abbrs(x.groups, codes, lang), m)
  const second = h.second != null ? x.items.find((it) => it.index === h.second) : undefined
  const tied = headlineItems(h, x.items)
  if (tied.length > 1) return m.bilanz.headlineTie(tied.map((it) => names(it.majority)), first.count, counted)
  if ((x.otherMaxCount ?? 0) >= first.count) return m.bilanz.headlineAmong(x.items.length, names(first.majority), first.count, counted)
  if (second && h.close) return `${m.bilanz.headline(names(first.majority), first.count, counted)} ${m.bilanz.headlineClose(names(second.majority), second.count)}`
  return m.bilanz.headline(names(first.majority), first.count, counted)
}

// Schlagzeile einer Session oder Legislatur aus ihrem Export
export function useHeadline(report: ReportHead, patterns: Patterns | null): string {
  const { lang, m } = useI18n()
  const text = patterns
    ? headlineText(
        {
          counted: report.totals.counted,
          minVotes: report.minVotes,
          belowMinimum: report.belowMinimum,
          provisional: report.status === 'provisional',
          headline: report.headline,
          items: patterns.items,
          otherMaxCount: patterns.other.maxCount,
          groups: report.groups,
        },
        lang,
        m,
      )
    : null
  if (text) return text
  const counted = report.totals.counted
  if (!counted) return m.bilanz.headlineNone
  if (report.belowMinimum) return m.bilanz.headlineBelow(counted, report.minVotes, report.status === 'provisional')
  // Älterer Export ohne Muster: bisherige Schlagzeile
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')?.count ?? 0
  return (report.status === 'provisional' ? m.lead.headlineProvisional : m.lead.headline)(sessionTitle(report, lang, m), cross, counted)
}
