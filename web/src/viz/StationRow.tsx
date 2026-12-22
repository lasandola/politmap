import type { CouncilKey, GroupCode, LocalizedText } from '../data/types'
import { formatDayShort, listJoin, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { Chevron } from '../layout/RdParts'
import type { StationVote } from '../lib/businessView'
import { abbrs } from '../lib/groups'
import { isBusinessKey } from '../lib/keyVote'
import { patternOfVoteIndex } from '../lib/patterns'
import { votePath } from '../lib/route'
import { finalSide } from '../lib/sessionView'
import { stationMajorityName, stationVoteText } from '../lib/stationVote'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const formatDateNumeric = (iso: string, m: { locale: string }) =>
  new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'numeric', year: 'numeric' }).format(new Date(`${iso}T12:00:00`))

// Zeile einer Abstimmung der Geschäftsseite («Alle Abstimmungen» pro Station und «Abstimmungen nach
// Vorlage»). withCouncil: Rat über dem Tag, wo Abstimmungen beider Räte gemischt stehen. withMajority: ohne die
// Mehrheit, wo die Gegenseite in der Zeile dasselbe sagt (entscheidende Abstimmungen der Karte je Vorlage).
export function StationRow({
  v,
  lane,
  scope,
  groups,
  majorities,
  withCouncil = false,
  withDraft = true,
  withMajority = true,
}: {
  v: StationVote
  lane: CouncilKey
  scope: string
  groups: { code: GroupCode; abbr: LocalizedText }[]
  majorities: GroupCode[][]
  withCouncil?: boolean
  withDraft?: boolean // ohne «Vorlage n», wo die Zeile schon unter ihrer Vorlage steht
  withMajority?: boolean
}) {
  const { lang, m } = useI18n()
  const text = stationVoteText(v, lang, m)
  const subject = text.subject
  const what = withDraft ? text.what : subject || m.voteType[v.voteType]
  const pi = patternOfVoteIndex(v)
  const key = isBusinessKey(v)
  const sides = key && !!v.groups
  return (
    <li>
      <Link className={`rd-row${key ? ' is-key' : ''}`} href={votePath(lang, lane, scope, v.id)}>
        <span className="rd-row-when">
          {withCouncil && <span className="rd-row-c">{m.council[COUNCIL[lane]]}</span>}
          {`${formatDayShort(v.start.slice(0, 10), m).weekday} ${formatDateNumeric(v.start.slice(0, 10), m)}`}
        </span>
        <span className="rd-row-what">
          <strong>{what}</strong>
          {subject && <span className="rd-row-type">{m.voteType[v.voteType]}</span>}
          {sides && <FinalLine v={v} groups={groups} />}
        </span>
        <span className="rd-row-res">
          <span aria-hidden="true">{m.sessionPage.result(v.result.yes, v.result.no)}</span>
          <span className="visually-hidden">{`${m.sessionPage.resultSpoken(v.result.yes, v.result.no)}, ${m.vote[v.result.outcome]}`}</span>
        </span>
        {/* Mehrheit nach Namen statt «Muster 1» (Sar, 19.12.2026) */}
        {(withMajority || !sides || v.filtered) && (
          <span className="rd-row-pat">
            <span className="rd-row-pat-t">{v.filtered ? m.votes.notCounted : pi != null && majorities[pi] ? m.rd.biz.rowMajority(stationMajorityName(v, groups, majorities[pi], lang, m)) : m.rd.biz.rowRest}</span>
          </span>
        )}
        <Chevron />
      </Link>
    </li>
  )
}

// Entscheidende Abstimmung (Schluss, Gesamt, Vorstoss): Fraktionen auf der Gegenseite (wie die Beschlüsse der Session-Seite)
function FinalLine({ v, groups }: { v: StationVote; groups: { code: GroupCode; abbr: LocalizedText }[] }) {
  const { lang, m } = useI18n()
  const t = m.sessionPage
  const side = finalSide({ result: v.result, groups: v.groups ?? [] }, groups)
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const parts: string[] = []
  if (side.outcome === 'undetermined') parts.push(t.tie)
  else if (side.outcome === 'accepted') parts.push(side.opposite.length ? t.against(names(side.opposite)) : t.noneAgainst)
  else parts.push(side.opposite.length ? t.for(names(side.opposite)) : t.noneFor)
  if (side.split.length) parts.push(t.split(names(side.split)))
  if (side.abstain.length) parts.push(t.abstain(names(side.abstain)))
  return <span className="rd-row-ag">{parts.join('. ')}</span>
}
