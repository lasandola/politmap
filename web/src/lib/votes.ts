import type { Business, Group, GroupCode, Lang, VoteSummary, VoteType } from '../data/types'
import { pick } from '../i18n'

export const VOTE_TYPES: VoteType[] = ['final', 'overall', 'proposal', 'entry', 'detail', 'procedural']

// Wichtige Entscheide der Session (Grafik KeyVotes, Markierung im Teppich): nur Schluss- und
// Gesamtabstimmungen. Vorstösse bewusst nicht, sonst gingen die Gesetze unter den vielen Vorstössen
// unter. Pro Geschäft gilt dagegen isBusinessKey (lib/keyVote.ts).
export const isKeyVote = (v: VoteSummary) => v.voteType === 'final' || v.voteType === 'overall'

// Kurzbezeichnung des Geschäfts einer Abstimmung: die Nummer, ohne Nummer (Abstimmung ohne Geschäft,
// z. B. Ordnungsantrag) der amtliche Titel, wie ihn die Schnittstelle liefert
export function businessRef(business: Pick<VoteSummary['business'], 'number' | 'title'>, lang: Lang): string {
  return business.number ?? pick(business.title, lang).trim()
}

// Kurzbezeichnung mit Abstimmungstyp (Seitentitel, Brotkrumen). Ohne Geschäftsnummer nur der Typ:
// Der amtliche Titel solcher Abstimmungen ist oft nur ein Platzhalter der Schnittstelle (it
// «(Italienisch:) Ordnungsantrag»); er steht unverändert im Seiteninhalt.
export function voteLabel(v: Pick<VoteSummary, 'business'>, typeLabel: string): string {
  return v.business.number ? `${v.business.number} ${typeLabel}` : typeLabel
}

// Nummer und Titel zusammen; ohne Nummer nur der Titel
export function businessLine(business: Pick<VoteSummary['business'], 'number' | 'title'>, lang: Lang): string {
  return [business.number, pick(business.title, lang).trim()].filter(Boolean).join(' ')
}

// Gegenstand als Untertitel, oder leer, wenn er nur den Abstimmungstyp nennt («Gesamtabstimmung»,
// «Vote sur l'ensemble», gleich in welcher Sprache). Geprüft mit den Typmustern aus rules.yaml
// (vote_types, im Export) und der Bezeichnung in der Oberflächensprache.
export function subjectText(subject: string, voteType: VoteType, rules: Record<string, unknown> | undefined, label: string): string {
  const s = subject.trim()
  if (!s || s.toLowerCase() === label.toLowerCase()) return ''
  const pattern = (rules?.vote_types as Partial<Record<VoteType, string>> | undefined)?.[voteType]
  if (!pattern) return s
  let match: RegExpExecArray | null = null
  try {
    match = new RegExp(pattern, 'i').exec(s)
  } catch {
    return s
  }
  return match && match.index === 0 && /^[\s.:]*$/.test(s.slice(match[0].length)) ? '' : s
}

// Darstellungsklasse einer Abstimmung: Mehrheitstyp oder gefiltert
export function voteKind(v: VoteSummary): 'cross' | 'one' | 'undetermined' {
  if (v.filtered) return 'undetermined'
  return v.coalitionType === 'cross_camp' ? 'cross' : v.coalitionType === 'one_camp' ? 'one' : 'undetermined'
}

// Kästchen einer Abstimmung, gleich in den Geschäftskarten und im Ablauf: gefüllt lagerübergreifend,
// umrandet ein Lager, gepunktet nicht gezählt (fast einstimmig oder Stimmengleichheit), schraffiert
// nicht zuzuordnen. Nur Tinte, keine Fraktionsfarben.
export function cellKind(v: Pick<VoteSummary, 'filtered' | 'coalitionType'>): 'cross' | 'one' | 'undetermined' | 'filtered' {
  if (v.filtered) return 'filtered'
  return v.coalitionType === 'cross_camp' ? 'cross' : v.coalitionType === 'one_camp' ? 'one' : 'undetermined'
}

// Links auf parlament.ch in der Sprache der Seite
export function localizedUrl(url: string | null, lang: Lang): string | null {
  if (!url) return null
  return lang === 'de' ? url : url.replace('/de/', `/${lang}/`)
}

export function sidesOf(vote: VoteSummary) {
  const majority: GroupCode[] = []
  const minority: GroupCode[] = []
  const other: GroupCode[] = []
  for (const g of vote.groups) {
    if (g.inMajority === true) majority.push(g.group)
    else if (g.inMajority === false) minority.push(g.group)
    else other.push(g.group)
  }
  return { majority, minority, other }
}

// Seite, die entschieden hat: Ja bei angenommen, Nein bei abgelehnt, sonst offen (Gleichstand)
export function winningChoice(v: VoteSummary): 'yes' | 'no' | null {
  return v.result.outcome === 'accepted' ? 'yes' : v.result.outcome === 'rejected' ? 'no' : null
}

// Mehrheitsmuster (V1): pro ausgewertete Fraktion in der Folge von groups (Darstellungsfolge) oben (Mehrheit),
// unten (Minderheit) oder auf der Mittellinie (gespalten, enthalten oder offen)
export type PatternSide = 'in' | 'out' | 'mid'
export interface PatternEntry {
  code: GroupCode
  side: PatternSide
}

export function patternOfVote(groups: Group[], vote: VoteSummary): PatternEntry[] {
  const pos = new Map(vote.groups.map((g) => [g.group, g.inMajority]))
  return groups
    .filter((g) => pos.has(g.code))
    .map((g) => {
      const im = pos.get(g.code)
      return { code: g.code, side: im === true ? 'in' : im === false ? 'out' : 'mid' }
    })
}

export function patternOfCoalition(groups: Group[], c: { majority: GroupCode[]; minority: GroupCode[] }): PatternEntry[] {
  return groups
    .map((g) => ({ code: g.code, side: c.majority.includes(g.code) ? 'in' : c.minority.includes(g.code) ? 'out' : 'mid' }))
}

// Abstimmungen einer Session in zeitlicher Reihenfolge
export function chronological(votes: VoteSummary[]): VoteSummary[] {
  return [...votes].sort((a, b) => a.start.localeCompare(b.start) || a.id.localeCompare(b.id))
}

// Federführende Kommissionen des eigenen Rats, alle (Export ab PR 63, z. B. fünf beim EU-Paket 26.023).
export function committeeNames(business: Business | undefined, lang: Lang): string[] {
  return (business?.committees ?? []).map((c) => pick(c, lang)).filter(Boolean)
}

// Abstimmungen zum selben Geschäft, die in einer Liste direkt aufeinander folgen, bilden einen
// Strang. Jede bleibt eine eigene Karte, eine Linie links verbindet sie (7.12.2026).
export interface Run<T> {
  items: T[]
  businessNumber: string | null // null ohne Geschäftsnummer: dann businessRef(items[0].business)
}
export function businessRuns<T extends Pick<VoteSummary, 'businessId' | 'business'>>(votes: T[]): Run<T>[] {
  const runs: Run<T>[] = []
  for (const v of votes) {
    const last = runs.at(-1)
    if (last && v.businessId != null && last.items[0].businessId === v.businessId) last.items.push(v)
    else runs.push({ items: [v], businessNumber: v.business.number })
  }
  return runs
}

// Stelle einer Abstimmung unter allen Abstimmungen zu ihrem Geschäft in dieser Session, chronologisch
// und unabhängig von Filtern: dieselbe Zahl in der Liste und bei den Wichtigen Entscheiden
// (Konzeptprüfung PR 81, K1). Nur für Geschäfte mit mehr als einer Abstimmung.
export function businessPositions(votes: VoteSummary[]): Map<string, { i: number; n: number }> {
  const byBusiness = new Map<string, VoteSummary[]>()
  for (const v of chronological(votes)) {
    if (v.businessId == null) continue
    const key = String(v.businessId)
    const list = byBusiness.get(key) ?? []
    list.push(v)
    byBusiness.set(key, list)
  }
  const out = new Map<string, { i: number; n: number }>()
  for (const list of byBusiness.values()) {
    if (list.length < 2) continue
    list.forEach((v, j) => out.set(v.id, { i: j + 1, n: list.length }))
  }
  return out
}

// Art einer Zeile in der Liste (Filter «Mehrheit», Gruppen nach Geschäft). Gezählt: lagerübergreifend
// oder aus einem Lager. Nicht gezählt: fast einstimmig oder Gleichstand.
export type Kind = 'cross' | 'one' | 'undetermined' | 'filtered'
export const KINDS: Kind[] = ['cross', 'one', 'undetermined', 'filtered']
export const kindOf = (v: VoteSummary): Kind => (v.filtered ? 'filtered' : voteKind(v))
