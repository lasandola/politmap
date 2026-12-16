import type { GroupCode, VoteSummary } from '../data/types'

// Filter der Abstimmungslisten, mit denen eine gezählte Zahl auf ihre Abstimmungen führt (Session-Liste
// /{lang}/{rat}/{session}/votes/ und Legislatur-Liste /{lang}/{rat}/leg{n}/votes/). Reine Helfer ohne
// React, geprüft in scripts/voteFilter.test.mjs (dort auch: Zahl im Export gleich Länge der Liste).
// Es entsteht keine Kennzahl: Der Filter wählt nur aus, welche Abstimmungen die Liste zeigt.
//
//   ?mehrheit=g.s.gl.m-e.rl  gezählte Abstimmungen, in denen genau diese Fraktionen bei der Mehrheit
//                            standen (inMajority), also die Abstimmungen eines Musters; gilt für die
//                            Muster der Session wie für die der Legislatur
//   ?geschaeft=20260023      Abstimmungen zu einem Geschäft
//   ?gezaehlt=1              nur gezählte Abstimmungen (ohne fast einstimmige und Stimmengleichheit)
//   ?geschlossen=m-e         gezählte Abstimmungen, in denen alle Anwesenden der Fraktion gleich stimmten
//   ?lager=uebergreifend     gezählte Abstimmungen mit Fraktionen aus beiden Lagern bei der Mehrheit
//
// Unbekannte Fraktionen (knownGroups): ?mehrheit= passt dann auf keine Abstimmung, ?geschlossen= entfällt.
//
// Codes klein wie in den Adressen der Fraktionsseiten, mehrere mit Punkt getrennt (Codes enthalten «-»).

export interface VoteFilter {
  majority: string[] | null // Codes klein, sortiert
  business: number | null
  counted: boolean
  unanimous: string | null // Code klein
  cross: boolean // lagerübergreifend (coalitionType cross_camp)
  // Nur nach knownGroups: ?mehrheit= nannte eine Fraktion, die es in dieser Auswertung nicht gibt.
  // Dann passt keine Abstimmung (die Liste sagt «keine Abstimmung»), der Code wird nie angezeigt.
  unknown?: true
}

export const FILTER_PARAMS = ['mehrheit', 'geschaeft', 'gezaehlt', 'geschlossen', 'lager'] as const

export const NO_FILTER: VoteFilter = { majority: null, business: null, counted: false, unanimous: null, cross: false }

const code = (c: string) => c.toLowerCase()
const CODE = /^[a-z][a-z-]{0,7}$/

export function parseVoteFilter(search: string | URLSearchParams): VoteFilter {
  const q = typeof search === 'string' ? new URLSearchParams(search) : search
  const maj = q.get('mehrheit')
  const majority = maj
    ? [...new Set(maj.split('.').map((x) => code(x.trim())))].filter((x) => CODE.test(x)).sort()
    : null
  const biz = q.get('geschaeft')
  const un = q.get('geschlossen')
  return {
    majority: majority?.length ? majority : null,
    business: biz && /^[1-9]\d{0,11}$/.test(biz) ? Number(biz) : null,
    counted: q.get('gezaehlt') === '1',
    unanimous: un && CODE.test(code(un)) ? code(un) : null,
    cross: q.get('lager') === 'uebergreifend',
  }
}

export function hasVoteFilter(f: VoteFilter): boolean {
  return f.majority != null || f.business != null || f.counted || f.unanimous != null || f.cross || f.unknown === true
}

// Codes aus der Adresse gegen die Fraktionen der Auswertung prüfen: ?mehrheit= mit einer unbekannten
// Fraktion passt auf keine Abstimmung, ?geschlossen= mit einer unbekannten Fraktion gilt als nicht gesetzt
export function knownGroups(f: VoteFilter, codes: readonly string[]): VoteFilter {
  const known = new Set(codes.map(code))
  const out: VoteFilter = { ...f, unanimous: f.unanimous && known.has(f.unanimous) ? f.unanimous : null }
  if (f.majority && !f.majority.every((c) => known.has(c))) return { ...out, majority: null, unknown: true }
  return out
}

// Adressteil für einen Link, z. B. «?mehrheit=g.s&gezaehlt=1»; leer ohne Filter
export function filterSearch(f: Partial<{ majority: readonly GroupCode[] | readonly string[]; business: number; counted: boolean; unanimous: GroupCode | string; cross: boolean }>): string {
  const q = new URLSearchParams()
  if (f.majority?.length) q.set('mehrheit', [...new Set(f.majority.map(code))].sort().join('.'))
  if (f.business != null) q.set('geschaeft', String(f.business))
  if (f.counted) q.set('gezaehlt', '1')
  if (f.unanimous) q.set('geschlossen', code(f.unanimous))
  if (f.cross) q.set('lager', 'uebergreifend')
  const s = q.toString()
  return s ? `?${s}` : ''
}

// Fraktionen auf der Seite der Mehrheit (inMajority), Codes klein und sortiert
export function majorityOf(v: Pick<VoteSummary, 'groups'>): string[] {
  return v.groups.filter((g) => g.inMajority === true).map((g) => code(g.group)).sort()
}

export function sameMajority(v: Pick<VoteSummary, 'groups'>, majority: readonly string[]): boolean {
  const a = majorityOf(v)
  const b = [...new Set(majority.map(code))].sort()
  return a.length === b.length && a.every((x, i) => x === b[i])
}

// Alle Anwesenden der Fraktion stimmten gleich (Ja, Nein oder Enthaltung), wie unity.unanimous
export function unanimousIn(v: Pick<VoteSummary, 'groups'>, group: string): boolean {
  const g = v.groups.find((x) => code(x.group) === code(group))
  if (!g) return false
  const present = g.yes + g.no + g.abstain
  return present > 0 && Math.max(g.yes, g.no, g.abstain) === present
}

export function matchesVoteFilter(v: Pick<VoteSummary, 'groups' | 'filtered' | 'businessId' | 'coalitionType'>, f: VoteFilter): boolean {
  if (f.unknown) return false
  if ((f.counted || f.majority || f.unanimous || f.cross) && v.filtered) return false
  if (f.cross && v.coalitionType !== 'cross_camp') return false
  if (f.business != null && v.businessId !== f.business) return false
  if (f.majority && !sameMajority(v, f.majority)) return false
  if (f.unanimous && !unanimousIn(v, f.unanimous)) return false
  return true
}

// Anzahl einer Session in der Legislatur-Liste ohne den Bericht zu laden, nur für einen einzelnen
// Filter: gezählt (Kopf), geschlossen (unity im Kopf), Mehrheit eines Musters der Legislatur (perSession
// im Rats-Index, gleiche Stelle wie items). Sonst null: Die Zahl steht erst nach dem Laden fest.
export interface SessionCounts {
  counted: number
  unity?: { group: GroupCode; unanimous: number }[]
  legPatterns?: { majority: readonly GroupCode[]; count: number | null }[] // Muster der Legislatur mit Anzahl dieser Session
  business?: number | null // Abstimmungen zum Geschäft in dieser Session (Suchindex, votes je Bericht)
  cross?: number | null // lagerübergreifend in dieser Session (perSession im Rats-Index)
}

export function sessionCount(f: VoteFilter, x: SessionCounts): number | null {
  if (f.unknown) return 0
  const n = (f.majority ? 1 : 0) + (f.counted ? 1 : 0) + (f.unanimous ? 1 : 0) + (f.business != null ? 1 : 0) + (f.cross ? 1 : 0)
  if (n !== 1) return null
  if (f.counted) return x.counted
  if (f.business != null) return x.business ?? null
  if (f.cross) return x.cross ?? null
  if (f.unanimous) return x.unity?.find((u) => code(u.group) === f.unanimous)?.unanimous ?? null
  if (f.majority) {
    const want = f.majority.join('.')
    const p = x.legPatterns?.find((it) => [...it.majority.map(code)].sort().join('.') === want)
    return p ? p.count : null
  }
  return null
}
