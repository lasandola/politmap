import type { SessionReport, VoteSummary } from '../data/types'
import { pick, useI18n, voteSubline } from '../i18n'
import { Link } from '../layout/Link'
import { type CouncilSlug, sectionPath, votePath } from '../lib/route'
import { businessRef, chronological, subjectText } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { CellLegend, VoteCell } from './VoteCell'

const WINDOW = 7

interface Props {
  report: SessionReport
  vote: VoteSummary
  council: CouncilSlug
  scope: string
}

// «Zum selben Geschäft» auf der Abstimmungsseite (Vision PR 4): alle Abstimmungen dieses
// Geschäfts in der Session, chronologisch, mit Stelle n/N und einer Linie links wie in der Liste
// (PR 81). Die gezeigte Abstimmung ist markiert. Nur bei mehr als einer Abstimmung.
export function SameBusiness({ report, vote, council, scope }: Props) {
  const { lang, m } = useI18n()
  if (vote.businessId == null) return null
  const list = chronological(report.votes.filter((v) => v.businessId === vote.businessId))
  if (list.length < 2) return null
  // Höchstens sieben Zeilen um die gezeigte Abstimmung, der Rest über die Liste
  const at = list.findIndex((v) => v.id === vote.id)
  const start = Math.max(0, Math.min(at - 3, list.length - WINDOW))
  const shown = list.slice(start, start + WINDOW)
  const listHref = `${sectionPath(lang, 'votes', council, scope)}?q=${encodeURIComponent(businessRef(vote.business, lang))}`
  return (
    <section className="same-business" aria-labelledby="same-h">
      <div className="same-head">
        <h2 id="same-h">{m.detail.sameBusiness.title}</h2>
        <p className="module-sub">{m.detail.sameBusiness.sub(list.length)}</p>
      </div>
      <ol className="same-list">
        {shown.map((v, j) => {
          const i = start + j
          const current = v.id === vote.id
          const sub = voteSubline(v.draft, localSubject(subjectText(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang), lang, m)
          return (
            <li key={v.id} className={current ? 'current' : undefined}>
              <span className="same-cell" aria-hidden="true">
                <VoteCell vote={v} size="small" />
              </span>
              <span className="same-pos num">
                {i + 1}/{list.length} · {v.start.slice(11, 16)}
              </span>
              {current ? (
                <span className="same-text" aria-current="page">
                  <strong>{m.voteType[v.voteType]}</strong>
                  {sub && <span className="same-sub">{sub}</span>}
                </span>
              ) : (
                <Link className="same-text" href={votePath(lang, council, scope, v.id)}>
                  <strong>{m.voteType[v.voteType]}</strong>
                  {sub && <span className="same-sub">{sub}</span>}
                </Link>
              )}
              <span className="same-result num">
                {m.vote[v.result.outcome]} {v.result.yes}:{v.result.no}
              </span>
            </li>
          )
        })}
      </ol>
      <CellLegend
        labels={{
          label: m.flow.legendLabel,
          cross: m.flow.legendCross,
          one: m.flow.legendOne,
          undetermined: shown.some((v) => !v.filtered && v.coalitionType === 'undetermined') ? m.flow.legendUndetermined : undefined,
          filtered: m.flow.legendFiltered,
          final: shown.some((v) => v.voteType === 'final') ? m.flow.legendFinal : undefined,
        }}
      />
      <p className="same-all">
        <Link href={listHref}>{m.detail.sameBusiness.all(list.length)} →</Link>
      </p>
    </section>
  )
}
