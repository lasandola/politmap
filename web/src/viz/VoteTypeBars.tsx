import type { ReportHead } from '../data/types'
import { pct, useI18n } from '../i18n'
import { VOTE_TYPES } from '../lib/votes'

// Kernzahl nach Abstimmungstyp, ungewichtet, immer mit Anzahl (Entscheid W3).
// Unter der Mindestzahl gezählter Abstimmungen nur Anzahlen, keine Balken.
export function VoteTypeBars({ report }: { report: Pick<ReportHead, 'byVoteType' | 'minVotes'> }) {
  const { m } = useI18n()
  const rows = VOTE_TYPES.flatMap((k) => {
    const r = report.byVoteType[k]
    return r && r.votes > 0 ? [{ k, ...r }] : []
  })
  return (
    <div className="type-rows">
      {rows.map((r) => (
        <div key={r.k} className="type-row">
          <span className="label">{m.voteType[r.k]}</span>
          <span className="n num">{m.carpet.votesN(r.votes)}</span>
          {r.share != null ? (
            <div className="bar" role="img" aria-label={`${m.voteType[r.k]}${m.punct.colon}${m.kpi.of(r.cross, r.votes)}`}>
              <span style={{ width: `${r.share * 100}%` }} />
            </div>
          ) : (
            <span className="n num">{m.carpet.rowSummary(r.cross, r.votes)}</span>
          )}
          <span className="pct num">{r.share != null ? pct(r.share) : ''}</span>
        </div>
      ))}
    </div>
  )
}
