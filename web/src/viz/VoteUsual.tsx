import type { GroupCode, ScopeIndex, SessionReport, VoteSummary } from '../data/types'
import { pct, useI18n } from '../i18n'
import { patternsOf } from '../lib/patterns'
import { ScaleBand } from './ScaleBand'

type Legislature = ScopeIndex['legislatures'][number]

interface Props {
  report: SessionReport
  vote: VoteSummary
  leg: Legislature | undefined // aus index-<rat>.json, Muster der Legislatur
}

// Kasten «Ist das gewöhnlich?» auf der Abstimmungsseite (Vision PR 4, Ort seit A57 im Abschnitt «Wer mit wem»): Gehört die Mehrheit zu
// einem der Muster der Legislatur, wie oft bildete dieses Muster die Mehrheit in der Legislatur
// (Index), in dieser Session (Export) und zu diesem Geschäft (Abstimmungen der Session mit
// demselben Musterindex). Daneben das Band der früheren abgeschlossenen Sessionen. Unter der
// Mindestzahl nur Anzahlen. Ältere Exporte ohne Musterindex zeigen den Kasten nicht.
export function VoteUsual({ report, vote, leg }: Props) {
  const { m } = useI18n()
  const patterns = patternsOf(report)
  if (!patterns || vote.pattern === undefined) return null
  const k = patterns.items.length
  const provisional = report.status === 'provisional'

  let body: React.ReactNode
  if (vote.filtered) body = <p>{m.detail.usual.filtered(vote.filterReason === 'tie')}</p>
  else if (vote.pattern == null) {
    body = (
      <p>
        {m.detail.usual.other(k)} {m.detail.usual.otherSession(patterns.other.count, report.totals.counted)}
      </p>
    )
  } else {
    const item = patterns.items.find((it) => it.index === vote.pattern)
    if (!item) return null
    const legItem = leg?.patterns?.items.find((it) => it.index === vote.pattern && sameSet(it.majority, item.majority))
    const sameBusiness = report.votes.filter((v) => v.businessId != null && v.businessId === vote.businessId && !v.filtered)
    const inBusiness = sameBusiness.filter((v) => v.pattern === vote.pattern).length
    const sessionPart = m.detail.usual.session(item.count, report.totals.counted)
    const businessPart = sameBusiness.length > 1 ? m.detail.usual.business(inBusiness, sameBusiness.length) : ''
    const share = !report.belowMinimum ? (item.scale?.value ?? item.share) : null
    body = (
      <>
        <p>
          {m.detail.usual.pattern(k)}{' '}
          {legItem && leg?.counted ? `${m.detail.usual.legislature(legItem.count, leg.counted, legItem.share != null ? pct(legItem.share) : null)} ` : ''}
          {[sessionPart, businessPart].filter(Boolean).join(', ')}.
        </p>
        {share != null && (
          <div className="usual-band">
            <ScaleBand value={share} scale={item.scale ?? null} />
            <span>
              {m.detail.usual.bandLabel(pct(share))}
              {item.scale &&
                ` · ${m.scale.rangeNote(m.scale.range(pct(item.scale.min), pct(item.scale.max)), item.scale.basis === 'previous_legislature', provisional)}`}
            </span>
          </div>
        )}
      </>
    )
  }
  return (
    // Überschrift steht seit A57 am Abschnitt «Wer mit wem, und ist das gewöhnlich?» der Seite
    <section className="vote-usual" aria-label={m.detail.usual.title}>
      {body}
    </section>
  )
}

function sameSet(a: GroupCode[], b: GroupCode[]): boolean {
  return a.length === b.length && a.every((x) => b.includes(x))
}
