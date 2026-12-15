import type { CouncilKey, GroupCode, Lang, LocalizedText, SessionBothFinal, StoryStack, VoteType } from '../data/types'
import { COUNCILS } from './combined.ts'
import { decisiveVote, finalSide, finalsForDisplay } from './sessionView.ts'
import { scoreMode } from './stories.ts'

// «Entschieden in dieser Session» und «Zuletzt entschieden» auf der Startseite (Redesign Etappe 2, Tafeln
// DSStart und DSStartBeginn). Reine Auswahl ohne React, geprüft in scripts/decided.test.mjs. Zahlen und
// Fraktionen kommen unverändert aus dem Export; sortiert wird nur für die Anzeige.

export interface DecidedRow {
  council: CouncilKey
  yes: number
  no: number
  outcome: 'accepted' | 'rejected' | 'undetermined'
  against: GroupCode[] // Fraktionen gegen das Ergebnis (bei angenommen dagegen, bei abgelehnt dafür)
}

export interface DecidedItem {
  key: string
  businessId: number
  number: string | null
  title: LocalizedText // Titel des Geschäfts (amtlich, unverändert)
  draft: Partial<Record<Lang, string | null>> | null // Titel der Vorlage, nur in der Sprache der Seite gezeigt
  date: string // Tag der Abstimmung (JJJJ-MM-TT)
  voteType: VoteType | null // null, wenn der Export die Art nicht nennt
  rows: DecidedRow[] // NR vor SR
}

type Item = { yes: number; no: number }

// Knappheit: Abstand von Ja und Nein im Verhältnis zu den Stimmenden, kleiner = umstrittener
const margin = (r: Item) => (r.yes + r.no > 0 ? Math.abs(r.yes - r.no) / (r.yes + r.no) : 1)
const closest = (d: DecidedItem) => Math.min(...d.rows.map(margin))

// Entscheide der Session aus den Tagesstapeln der Stories: Entscheidkarten (mit Abstimmung und
// Fraktionen) und «Ausserdem entschieden» (mit Abstimmung und den Fraktionen dagegen). Je Rat, Geschäft
// und Vorlage nur der jüngste Eintrag. Nur Einträge, deren Ja das Ergebnis trägt (scoreMode normal):
// sonst wäre «angenommen» missverständlich. Die umstrittensten zuerst, bei Gleichstand die jüngsten.
export function sessionDecided(stacks: readonly StoryStack[]): DecidedItem[] {
  const seen = new Map<string, DecidedItem>()
  const days = stacks.filter((s) => s.kind === 'day').sort((a, b) => b.date.localeCompare(a.date))
  for (const s of days) {
    for (const card of s.cards) {
      if (card.type === 'decision' && card.vote) {
        const v = card.vote
        if (scoreMode(card.class, card.yesMeans, v.result.outcome) !== 'normal') continue
        const key = `${card.council}-${card.businessId}-${card.draft.number ?? ''}`
        if (seen.has(key)) continue
        const lose = v.result.outcome === 'accepted' ? 'no' : v.result.outcome === 'rejected' ? 'yes' : null
        seen.set(key, {
          key,
          businessId: card.businessId,
          number: card.number,
          title: card.title,
          draft: card.draft.title,
          date: s.date,
          voteType: v.voteType,
          rows: [{ council: card.council, yes: v.result.yes, no: v.result.no, outcome: v.result.outcome, against: lose ? v.groups.filter((g) => g.position === lose).map((g) => g.group) : [] }],
        })
      } else if (card.type === 'alsoDecided') {
        for (const it of card.items) {
          if (!it.vote || scoreMode(it.class, it.yesMeans, it.vote.outcome) !== 'normal') continue
          const key = `${it.council}-${it.businessId}-${it.draft.number ?? ''}`
          if (seen.has(key)) continue
          seen.set(key, {
            key,
            businessId: it.businessId,
            number: it.number,
            title: it.title,
            draft: it.draft.title,
            date: s.date,
            voteType: null,
            rows: [{ council: it.council, yes: it.vote.yes, no: it.vote.no, outcome: it.vote.outcome, against: [...it.vote.against] }],
          })
        }
      }
    }
  }
  return [...seen.values()].sort((a, b) => closest(a) - closest(b) || b.date.localeCompare(a.date) || a.key.localeCompare(b.key))
}

// Schlussabstimmungen einer Session (session-<id>.json), knappste zuerst wie auf der Session-Seite;
// je Rat die massgebliche Abstimmung. groups: Fraktionen je Rat in Darstellungsfolge.
export function finalsDecided(finals: readonly SessionBothFinal[], groups: Partial<Record<CouncilKey, readonly { code: GroupCode }[]>>): DecidedItem[] {
  return finalsForDisplay(finals).flatMap((f) => {
    const rows = COUNCILS.flatMap((c): DecidedRow[] => {
      const v = decisiveVote(f, c)
      if (!v) return []
      const side = finalSide(v, groups[c] ?? [])
      return [{ council: c, yes: side.yes, no: side.no, outcome: side.outcome, against: side.opposite }]
    })
    if (!rows.length) return []
    const dates = COUNCILS.flatMap((c) => (decisiveVote(f, c) ? [decisiveVote(f, c)!.start.slice(0, 10)] : []))
    return [
      {
        key: `${f.businessId}-${f.draft?.number ?? ''}`,
        businessId: f.businessId,
        number: f.number,
        title: f.title,
        draft: f.draft?.title ?? null,
        date: dates.sort().at(-1) ?? '',
        voteType: 'final' as VoteType,
        rows,
      },
    ]
  })
}
