import type { CouncilKey, LocalizedText, SessionReport, VoteSummary } from '../data/types'
import { businessKeyRank } from './keyVote.ts'

// Geschäfte der Session beider Räte: reine Helfer ohne
// React, geprüft in scripts/businessList.test.mjs. Es entsteht keine Kennzahl: pro Geschäft nur die
// Anzahl Abstimmungen aus den Berichten, die entscheidende Abstimmung je Rat (lib/keyVote.ts) und die
// Zeit der letzten Abstimmung. Sortiert wird nur für die Anzeige.

export interface ListCouncil {
  council: CouncilKey
  votes: number
  key: VoteSummary | null // jüngste Schlussabstimmung, sonst jüngste Gesamtabstimmung, sonst jüngste über einen Vorstoss
}

export interface ListItem {
  businessId: number
  number: string | null
  title: LocalizedText
  topicFields: string[]
  last: string // Beginn der letzten Abstimmung (beide Räte)
  total: number // Abstimmungen beider Räte
  councils: ListCouncil[] // NR vor SR, nur Räte mit Abstimmungen
  finalBoth: boolean // Schlussabstimmung in beiden Räten in dieser Session
}

export type ListOrder = 'most' | 'new'

type Input = { council: CouncilKey; report: Pick<SessionReport, 'votes' | 'businesses'> }

const later = (a: VoteSummary | null, b: VoteSummary) => (!a || b.start.localeCompare(a.start) > 0 ? b : a)

// Stärkerer Typ gewinnt (final vor overall vor proposal), bei gleichem Typ die spätere Abstimmung
function stronger(a: VoteSummary | null, b: VoteSummary): VoteSummary | null {
  const rb = businessKeyRank(b.voteType)
  if (rb == null) return a
  const ra = a ? businessKeyRank(a.voteType) : null
  if (ra == null || rb < ra) return b
  return rb === ra ? later(a, b) : a
}

export function businessList(reports: readonly Input[]): ListItem[] {
  const map = new Map<number, ListItem>()
  const sorted = [...reports].sort((a, b) => (a.council === b.council ? 0 : a.council === 'nr' ? -1 : 1))
  for (const { council, report } of sorted) {
    for (const v of report.votes) {
      if (v.businessId == null) continue
      let item = map.get(v.businessId)
      if (!item) {
        const b = report.businesses?.[String(v.businessId)]
        item = { businessId: v.businessId, number: v.business.number, title: v.business.title, topicFields: b?.topicFields ?? [], last: v.start, total: 0, councils: [], finalBoth: false }
        map.set(v.businessId, item)
      } else if (!item.topicFields.length) {
        item.topicFields = report.businesses?.[String(v.businessId)]?.topicFields ?? []
      }
      let c = item.councils.find((x) => x.council === council)
      if (!c) {
        c = { council, votes: 0, key: null }
        item.councils.push(c)
      }
      c.votes++
      item.total++
      if (v.start > item.last) item.last = v.start
      c.key = stronger(c.key, v)
    }
  }
  for (const item of map.values()) item.finalBoth = item.councils.length === 2 && item.councils.every((c) => c.key?.voteType === 'final')
  return [...map.values()]
}

// «Meiste Abstimmungen» (beide Räte zusammen) oder «Neueste zuerst»; bei Gleichstand die jüngere
// letzte Abstimmung, dann die Nummer
export function sortList(items: readonly ListItem[], order: ListOrder): ListItem[] {
  const byNumber = (a: ListItem, b: ListItem) => (a.number ?? '').localeCompare(b.number ?? '') || a.businessId - b.businessId
  return [...items].sort((a, b) =>
    order === 'most' ? b.total - a.total || b.last.localeCompare(a.last) || byNumber(a, b) : b.last.localeCompare(a.last) || byNumber(a, b),
  )
}
