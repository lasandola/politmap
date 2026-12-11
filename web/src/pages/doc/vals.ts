import type { GroupCode, Lang, SessionReport } from '../../data/types'
import { pct, pick } from '../../i18n'
import { ruleValues } from '../../lib/rulesView'

const DASH = '–'

// Werte der Regeln als Text für die Seiten Methode und Daten, aus source.rules der Bilanz.
// Nie fest im Code: Ändert sich config/rules.yaml, ändert sich der Seitentext mit dem nächsten
// Export. Fehlt ein Wert (älterer Export), steht ein Strich.
export interface Vals {
  rulesVersion: string
  code: string // Git-Commit der Pipeline, gekürzt
  quorumNR: string // outcome.qualified_majority_yes
  quorumSR: string
  minMembersNR: string // group_position.min_members
  minMembersSR: string
  minMinority: string // filter.min_minority_share, als Prozent
  minVotes: string // filter.min_counted_votes
  minBusinesses: string // filter.min_businesses
  sideShare: string // group_position.min_share_for_side, als Prozent
  sideShareHalf: boolean // genau die Hälfte
  narrowBelow: string // group_position.narrow_below, als Prozent
  bootstrap: string // axis.bootstrap_samples
  positiveGroup: string // Kürzel der Fraktion, die rechts liegt (axis.positive_group)
  // Muster und Massstab ab Regeln 0.11.0. Fehlt der Wert (älterer Export), null: Die Seite lässt
  // die Zahl dann weg statt einen Strich in den Satz zu setzen (Supervision BU1).
  patternCount: string | null // patterns.count
  closePoints: string | null // patterns.close_within in Prozentpunkten, z. B. «3»
  scaleMinSessions: string | null // scale.min_sessions
  scaleWhole: boolean // scale.digits 2: Band und Einordnung auf ganze Prozent
}

export function shortCommit(commit: string | null | undefined): string {
  return commit ? commit.slice(0, 7) : DASH
}

export function valsOf(report: SessionReport, lang: Lang): Vals {
  const r = ruleValues(report.source)
  const n = (x: number | null | undefined) => (x == null ? DASH : String(x))
  const p = (x: number | null | undefined) => (x == null ? DASH : pct(x))
  const pos = report.groups.find((g) => g.code === (r.positiveGroup as GroupCode))
  return {
    rulesVersion: r.version,
    code: shortCommit(report.source.codeVersion),
    quorumNR: n(r.quorum?.NR),
    quorumSR: n(r.quorum?.SR),
    minMembersNR: n(r.minMembers?.NR),
    minMembersSR: n(r.minMembers?.SR),
    minMinority: p(r.minMinority),
    minVotes: n(r.minVotes ?? report.minVotes),
    minBusinesses: n(report.minBusinesses),
    sideShare: p(r.sideShare),
    sideShareHalf: r.sideShare === 0.5,
    narrowBelow: p(r.narrowBelow),
    bootstrap: n(r.bootstrapSamples),
    positiveGroup: pos ? pick(pos.abbr, lang) : (r.positiveGroup ?? DASH),
    patternCount: r.patternCount == null ? null : String(r.patternCount),
    closePoints: r.closeWithin == null ? null : String(Math.round(r.closeWithin * 1000) / 10).replace('.', ','),
    scaleMinSessions: r.scaleMinSessions == null ? null : String(r.scaleMinSessions),
    scaleWhole: r.scaleDigits === 2,
  }
}
