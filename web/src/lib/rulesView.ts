import type { SourceInfo } from '../data/types'

// Regeln, mit denen eine Bilanz gerechnet wurde (source.rules = config/rules.yaml im Export).
// Die Seiten Methode und Daten nennen Schwellen nur aus diesen Werten, nie fest im Code.
// Fehlt ein Wert (ältere Exporte), steht null, und die Seite lässt die Angabe weg.

type PerCouncil = { NR: number; SR: number }

export interface RuleValues {
  version: string
  quorum: PerCouncil | null // outcome.qualified_majority_yes
  qualifiedPatterns: string[] // outcome.qualified_patterns
  minMinority: number | null // filter.min_minority_share
  sensitivityShares: number[] // filter.sensitivity_shares
  minVotes: number | null // filter.min_counted_votes
  sideShare: number | null // group_position.min_share_for_side
  narrowBelow: number | null // group_position.narrow_below
  sideShareSensitivity: number[] // group_position.side_share_sensitivity
  minMembers: PerCouncil | null // group_position.min_members
  voteTypes: string[] // Schlüssel in vote_types (ohne «detail», das alles Übrige ist)
  // vote_types_by_business_type (ab Regeln 0.17.0): Typ nach Abkürzung des Geschäftstyps, z. B. proposal
  voteTypesByBusinessType: { type: string; codes: string[] }[]
  axisMethod: string | null // axis.method
  positiveGroup: string | null // axis.positive_group
  bootstrapSamples: number | null // axis.bootstrap_samples
  broadShares: number[] // camps.broad_center_shares
  exampleVoteTypes: string[] // example_vote.vote_types
  exampleCountBy: string | null // example_vote.count_by (fehlt bis Regeln 0.9.1: Mehrheit)
  exampleTieBreak: string | null // example_vote.tie_break
  exampleFallback: boolean // example_vote.fallback_any_type
  groupOrder: string[] // display.group_order
  // Muster und Massstab (Regeln ab 0.11.0)
  patternCount: number | null // patterns.count
  closeWithin: number | null // patterns.close_within, Anteil der gezählten Abstimmungen
  scaleMinSessions: number | null // scale.min_sessions
  scaleDigits: number | null // scale.digits
}

type Obj = Record<string, unknown>

const obj = (x: unknown): Obj => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Obj) : {})
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null)
const str = (x: unknown): string | null => (typeof x === 'string' ? x : null)
const nums = (x: unknown): number[] => (Array.isArray(x) ? x.filter((v): v is number => typeof v === 'number') : [])
const strs = (x: unknown): string[] => (Array.isArray(x) ? x.filter((v): v is string => typeof v === 'string') : [])

function perCouncil(x: unknown): PerCouncil | null {
  const o = obj(x)
  const nr = num(o.NR)
  const sr = num(o.SR)
  return nr != null && sr != null ? { NR: nr, SR: sr } : null
}

export function ruleValues(source: Pick<SourceInfo, 'rules' | 'rulesVersion'>): RuleValues {
  const r = obj(source.rules)
  const outcome = obj(r.outcome)
  const filter = obj(r.filter)
  const gp = obj(r.group_position)
  const axis = obj(r.axis)
  const camps = obj(r.camps)
  const ex = obj(r.example_vote)
  const patterns = obj(r.patterns)
  const scale = obj(r.scale)
  return {
    version: source.rulesVersion,
    quorum: perCouncil(outcome.qualified_majority_yes),
    qualifiedPatterns: strs(outcome.qualified_patterns),
    minMinority: num(filter.min_minority_share),
    sensitivityShares: nums(filter.sensitivity_shares),
    minVotes: num(filter.min_counted_votes),
    sideShare: num(gp.min_share_for_side),
    narrowBelow: num(gp.narrow_below),
    sideShareSensitivity: nums(gp.side_share_sensitivity),
    minMembers: perCouncil(gp.min_members),
    voteTypes: Object.keys(obj(r.vote_types)),
    voteTypesByBusinessType: Object.entries(obj(r.vote_types_by_business_type))
      .map(([type, codes]) => ({ type, codes: strs(codes) }))
      .filter((x) => x.codes.length > 0),
    axisMethod: str(axis.method),
    positiveGroup: str(axis.positive_group),
    bootstrapSamples: num(axis.bootstrap_samples),
    broadShares: nums(camps.broad_center_shares),
    exampleVoteTypes: strs(ex.vote_types),
    exampleCountBy: str(ex.count_by),
    exampleTieBreak: str(ex.tie_break),
    exampleFallback: ex.fallback_any_type === true,
    groupOrder: strs(obj(r.display).group_order),
    patternCount: num(patterns.count),
    closeWithin: num(patterns.close_within),
    scaleMinSessions: num(scale.min_sessions),
    scaleDigits: num(scale.digits),
  }
}

// Schlüssel der Varianten im Export ('0.05', '0.50'): zwei Nachkommastellen wie in der Pipeline
export function shareKey(x: number): string {
  return x.toFixed(2)
}

// Position einer Fraktion nach den Regeln, nur für die Rechenbeispiele der Methodenseite.
// Die echten Positionen rechnet allein die Pipeline.
export type ExamplePosition = 'clear' | 'narrow' | 'split'

export function examplePosition(counts: number[], sideShare: number, narrowBelow: number | null): ExamplePosition {
  const n = counts.reduce((s, c) => s + c, 0)
  const top = Math.max(...counts)
  if (n === 0 || counts.filter((c) => c === top).length > 1 || top / n < sideShare) return 'split'
  return narrowBelow != null && top / n < narrowBelow ? 'narrow' : 'clear'
}
