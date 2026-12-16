import type { VoteType } from '../data/types'

// Entscheidende Abstimmung beim einzelnen Geschäft (Entscheid vom 16.12.2026): Schlussabstimmung,
// Gesamtabstimmung oder die Abstimmung über einen Vorstoss (proposal, ab Regeln 0.17.0). Folge nach
// Rang: final vor overall vor proposal. Nur für die Hervorhebung pro Geschäft; die wichtigen
// Entscheide der Session bleiben bei Schluss- und Gesamtabstimmungen (isKeyVote in lib/votes.ts).
// Ohne Importe zur Laufzeit, damit die Proben (scripts/*.test.mjs) die Datei direkt laden.

export const BUSINESS_KEY_TYPES: readonly VoteType[] = ['final', 'overall', 'proposal']

// Rang der entscheidenden Abstimmung, kleiner ist stärker; null für alle übrigen Typen
export function businessKeyRank(voteType: string): number | null {
  const i = (BUSINESS_KEY_TYPES as readonly string[]).indexOf(voteType)
  return i < 0 ? null : i
}

export const isBusinessKey = (v: { voteType: string }) => businessKeyRank(v.voteType) != null
