import type { CSSProperties } from 'react'
import type { Business, Group, LocalizedText, VoteSummary } from '../data/types'
import { pick, useI18n, voteSubline } from '../i18n'
import { Link } from '../layout/Link'
import { NameList } from '../layout/NameList'
import { abbrs } from '../lib/groups'
import { committeeNames, localizedUrl, patternOfVote, sidesOf, subjectText, voteKind } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { MajorityPattern } from './MajorityPattern'

interface Props {
  vote: VoteSummary
  groups: Group[]
  business?: Business
  topics: Record<string, LocalizedText>
  style: CSSProperties
  pinned: boolean
  detailHref: string
  // Kästchen, zu dem der Tooltip gehört: wächst beim Wechsel zur Abstimmung zu deren Musterzeichen
  detailFrom?: () => Element | null
  rules?: Record<string, unknown> // Typmuster für den Untertitel
  onClose: () => void
}

// Kontext zu einer Abstimmung: Geschäft, Gegenstand, Ergebnis, wer bei der Mehrheit war
export function VoteTip({ vote, groups, business, topics, style, pinned, detailHref, detailFrom, rules, onClose }: Props) {
  const { lang, m } = useI18n()
  const { majority, minority, other } = sidesOf(vote)
  const outcome = m.vote[vote.result.outcome]
  const url = localizedUrl(business?.urls.curiaVista ?? vote.business.url, lang)
  const topicNames = (business?.officialTopics ?? []).map((k) => pick(topics[k], lang)).filter(Boolean)
  const responsible = pick(business?.authority, lang)
  const committees = committeeNames(business, lang)
  // Doppelpunkt nach der Bezeichnung, im Französischen mit schmalem Leerzeichen davor
  const colon = m.punct.colon.trimEnd()
  const subject = voteSubline(vote.draft, localSubject(subjectText(pick(vote.subject, lang), vote.voteType, rules, m.voteType[vote.voteType]), lang), lang, m)
  const kind = voteKind(vote)
  return (
    <div className="tip" role={pinned ? 'dialog' : 'tooltip'} style={style}>
      {pinned && (
        <button type="button" className="tip-close" aria-label={m.vote.close} onClick={onClose}>
          ×
        </button>
      )}
      <p className="tip-meta">
        {[vote.business.number, business ? pick(business.type.label, lang) : pick(vote.business.type, lang)].filter(Boolean).join(' · ')}
      </p>
      <p className="tip-title">{pick(vote.business.title, lang)}</p>
      {pinned && topicNames.length > 0 && (
        <p className="tip-groups">
          <strong>
              {m.vote.topics}
              {colon}
            </strong> {topicNames.join(', ')}
        </p>
      )}
      {pinned && responsible && (
        <p className="tip-groups">
          <strong>
            {m.vote.responsible}
            {colon}
          </strong>{' '}
          {responsible}
        </p>
      )}
      {pinned && committees.length > 0 && (
        <p className="tip-groups">
          <strong>
            {m.vote.committees(committees.length)}
            {colon}
          </strong>{' '}
          {committees.join(m.punct.semicolon)}
        </p>
      )}
      {subject && <p className="tip-subject">{subject}</p>}
      <p className="tip-meta num">
        {m.voteType[vote.voteType]} · {vote.result.yes} : {vote.result.no} · {outcome}
      </p>
      <div className="tip-pattern">
        <MajorityPattern entries={patternOfVote(groups, vote)} groups={groups} size="tip" decorative />
        <span className={`badge ${kind}`}>{vote.filtered ? m.vote.filtered : m.coalitionType[vote.coalitionType]}</span>
      </div>
      <p className="tip-groups">
        {majority.length > 0 && (
          <>
            <strong>
              {m.vote.majority}
              {colon}
            </strong> <NameList items={abbrs(groups, majority, lang)} />
            <br />
          </>
        )}
        {minority.length > 0 && (
          <>
            <strong>
              {m.vote.minority}
              {colon}
            </strong> <NameList items={abbrs(groups, minority, lang)} />
            <br />
          </>
        )}
        {other.length > 0 && (
          <>
            <strong>
              {m.vote.splitOrAbstain}
              {colon}
            </strong> <NameList items={abbrs(groups, other, lang)} />
          </>
        )}
      </p>
      {pinned && (
        <p className="tip-links">
          <Link href={detailHref} share={detailFrom}>{m.votes.open} →</Link>
          {url && (
            <a href={url} target="_blank" rel="noreferrer">
              {m.vote.businessLink}
            </a>
          )}
        </p>
      )}
    </div>
  )
}
