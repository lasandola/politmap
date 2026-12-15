import { useMemo, useState } from 'react'
import type { Group, Patterns, SessionReport, VoteSummary } from '../data/types'
import { formatDay, listJoin, pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { abbrs } from '../lib/groups'
import { patternOfVoteIndex } from '../lib/patterns'
import { sectionPath, splitSessionId, votePath } from '../lib/route'
import { voteInTopic } from '../lib/topics'
import { businessLine, businessRef, chronological } from '../lib/votes'
import { AiTeaser } from './AiText'
import { PatternGlyph } from './PatternGlyph'
import { TopicPills } from './Topics'
import { VoteCell } from './VoteCell'

interface Props {
  report: SessionReport
  patterns: Patterns | null
  groups: Group[]
  selected: number | null
  topic: string | null
}

// So viele Karten zuerst; eine Session hat oft über hundert Geschäfte
const FIRST = 6

interface Card {
  key: string
  votes: VoteSummary[]
  counted: number
}

// Entscheide nach Geschäft: eine Karte pro Geschäft mit gezählten Abstimmungen. Amtlicher Titel
// unverändert (nur per CSS gekürzt, ganzer Titel im Tooltip), KI-Teaser mit Kennzeichnung, die
// Abstimmungen als Strang (gleiche Zeichen wie im Ablauf) und die Anzahl pro Muster.
export function BusinessCards({ report, patterns, groups, selected, topic }: Props) {
  const { lang, m } = useI18n()
  const [all, setAll] = useState(false)
  const { council, scope } = splitSessionId(report.id)

  const { cards, notCounted } = useMemo(() => {
    const byBusiness = new Map<string, VoteSummary[]>()
    for (const v of chronological(report.votes)) {
      if (v.businessId == null) continue
      const k = String(v.businessId)
      byBusiness.set(k, [...(byBusiness.get(k) ?? []), v])
    }
    const list: Card[] = [...byBusiness.entries()].map(([key, votes]) => ({ key, votes, counted: votes.filter((v) => !v.filtered).length }))
    // Meiste gezählte Abstimmungen zuerst, bei Gleichstand in der Reihenfolge des Rats (Map behält sie)
    const cards = list.filter((c) => c.counted > 0).sort((a, b) => b.counted - a.counted)
    return { cards, notCounted: list.filter((c) => c.counted === 0) }
  }, [report])

  const shown = all ? cards : cards.slice(0, FIRST)
  const names = (codes: Group['code'][]) => listJoin(abbrs(groups, codes, lang), m)

  return (
    <div className="biz">
      <div className="biz-grid">
        {shown.map((c) => {
          const first = c.votes[0]
          const b = first.business
          const title = pick(b.title, lang).trim()
          const days = [...new Set(c.votes.map((v) => report.sittingDays[v.sittingDay - 1] ?? v.start.slice(0, 10)))]
          const when = listJoin(
            days.map((d) => formatDay(d, m)),
            m,
          )
          const idx = c.votes.map((v) => patternOfVoteIndex(v))
          const per = (patterns?.items ?? []).map((it) => ({ it, n: idx.filter((i) => i === it.index).length })).filter((x) => x.n > 0)
          const otherN = c.votes.filter((v, j) => !v.filtered && idx[j] == null).length
          const hit = selected != null ? idx.filter((i) => i === selected).length : c.counted
          const dim = (selected != null && hit === 0) || (!!topic && !voteInTopic(report, first, topic))
          const href = c.counted === 1 ? votePath(lang, council, scope, c.votes.find((v) => !v.filtered)!.id) : `${sectionPath(lang, 'votes', council, scope)}?q=${encodeURIComponent(businessRef(b, lang))}`
          return (
            // id: Sprungziel der Faktenkarte «zum selben Geschäft» im Kopf der Bilanz
            <article key={c.key} id={`biz-${c.key}`} className={`biz-card${dim ? ' dim' : ''}`}>
              <p className="biz-meta">
                {b.number && (
                  <>
                    <span className="num">{b.number}</span>
                    <span aria-hidden="true">·</span>
                  </>
                )}
                <span>{when}</span>
                <TopicPills report={report} businessId={first.businessId} max={2} />
              </p>
              <Link className="biz-title" href={href} title={title}>
                {title}
              </Link>
              <AiTeaser business={report.businesses?.[c.key]} />
              <span className="biz-strand" aria-hidden="true">
                {c.votes.map((v, j) => (
                  <VoteCell key={v.id} vote={v} dim={selected != null && idx[j] !== selected} size="small" />
                ))}
              </span>
              {per.length + otherN > 0 && (
                <ul className="biz-mix">
                  {per.map(({ it, n }) => (
                    <li key={it.index} className={selected === it.index ? 'on' : selected != null ? 'off' : ''} title={names(it.majority)}>
                      <PatternGlyph groups={groups} majority={it.majority} size="mini" />
                      <span aria-hidden="true">{n}</span>
                      <span className="visually-hidden">{m.cards.patternCount(names(it.majority), n)}</span>
                    </li>
                  ))}
                  {otherN > 0 && <li className={selected != null ? 'off' : ''}>{m.cards.other(otherN)}</li>}
                </ul>
              )}
              <p className="biz-foot">
                <span>
                  {selected != null ? m.cards.selected(hit, c.counted) : m.cards.counted(c.counted)}
                  {c.votes.some((v) => v.voteType === 'final') && <span className="visually-hidden"> {m.cards.closed}</span>}
                </span>
                <span className="biz-cta" aria-hidden="true">
                  {c.counted > 1 ? m.cards.allVotes(c.votes.length) : m.cards.toVote} →
                </span>
              </p>
            </article>
          )
        })}
      </div>
      {cards.length > FIRST && (
        <button type="button" className="btn-outline show-more" aria-expanded={all} onClick={() => setAll((a) => !a)}>
          {all ? m.cards.showFewer : m.cards.showAll(cards.length)}
        </button>
      )}
      {notCounted.length > 0 && (
        <p className="note biz-not-counted">
          {m.cards.notCounted(notCounted.map((c) => businessLine(c.votes[0].business, lang)).join(' · '))}
        </p>
      )}
    </div>
  )
}
