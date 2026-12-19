import type { SessionReport } from '../data/types'
import { formatDayShort, pick, useI18n, voteSubline } from '../i18n'
import { Link } from '../layout/Link'
import { NameList } from '../layout/NameList'
import { abbrs, orderedGroups } from '../lib/groups'
import { splitSessionId, votePath } from '../lib/route'
import { businessPositions, businessRef, businessRuns, isKeyVote, patternOfVote, sidesOf, subjectText, voteKind } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { AiTeaser } from './AiText'
import { MajorityPattern } from './MajorityPattern'
import { useKept } from '../lib/keep'

// Wichtige Entscheide: Gesamt- und Schlussabstimmungen chronologisch, mit Geschäft und Gegenstand.
// Zuerst die gezählten (dieselben wie im Titel), die fast einstimmigen auf Abruf darunter.
export function KeyVotes({ report }: { report: SessionReport }) {
  const { lang, m } = useI18n()
  const [all, setAll] = useKept(`more:keyvotes:${report.id}`, false)
  const groups = orderedGroups(report)
  const positions = businessPositions(report.votes)
  const votes = report.votes.filter(isKeyVote).sort((a, b) => a.start.localeCompare(b.start))
  const { council, scope } = splitSessionId(report.id)
  if (!votes.length) return <p className="note">{m.keyVotes.none}</p>
  const counted = votes.filter((v) => !v.filtered)
  const rest = votes.filter((v) => v.filtered)
  // Aufgeklappt (oder keine gezählten) wieder alle chronologisch, wie es die Einleitung sagt
  const shown = all || !counted.length ? votes : counted
  // Derselbe KI-Teaser nur bei der ersten gezeigten Abstimmung eines Geschäfts (Supervision AH4)
  const teaserAt = new Set<string>()
  const seen = new Set<string>()
  for (const v of shown) {
    if (v.businessId == null || seen.has(String(v.businessId))) continue
    seen.add(String(v.businessId))
    teaserAt.add(v.id)
  }
  return (
    <div className="key-votes">
      <p className="note thread-note">
        <span className="thread-key" aria-hidden="true" />
        {m.thread.legend}
      </p>
      <div className="key-list">
        {businessRuns(shown).map((run) => {
          const n = run.items.length
          const cards = run.items.map((v, j) => {
            const pos = n > 1 ? j + 1 : 0
            const at = positions.get(v.id)
            const day = formatDayShort(report.sittingDays[v.sittingDay - 1] ?? v.start.slice(0, 10), m)
            const subject = voteSubline(v.draft, localSubject(subjectText(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang), lang, m)
            const { majority } = sidesOf(v)
            const kind = voteKind(v)
            // Ganze Karte anklickbar wie in der Abstimmungsliste: der Titel ist der Link, seine Fläche deckt die Karte
            return (
              <article
                key={v.id}
                className={`key-row${pos ? ' linked' : ''}`}
                data-pos={pos ? (pos === 1 ? 'first' : pos === n ? 'last' : 'mid') : undefined}
              >
                {pos > 0 && <span className="thread" aria-hidden="true" />}
                <div className="key-when">
                  {`${day.weekday} ${day.date}`}
                  <span className="num">{v.start.slice(11, 16)}</span>
                  <span>{m.voteTypeShort[v.voteType]}</span>
                  {at && (
                    <span className="run-pos" aria-hidden="true">
                      {`${at.i}/${at.n}`}
                    </span>
                  )}
                </div>
                <div className="key-main">
                  <p className="meta">
                    {[v.business.number, pick(v.business.type, lang)].filter(Boolean).join(' · ')}
                  </p>
                  <Link className="title" href={votePath(lang, council, scope, v.id)}>
                    {pick(v.business.title, lang)}
                  </Link>
                  {subject && <p className="subject">{subject}</p>}
                  {at && <p className="visually-hidden">{m.thread.pos(at.i, at.n)}</p>}
                  {teaserAt.has(v.id) && <AiTeaser business={report.businesses?.[String(v.businessId)]} />}
                </div>
                <div className="key-side">
                  <span className="key-result">
                    {v.result.yes} : {v.result.no}
                  </span>
                  <span className={`badge ${kind}`}>{v.filtered ? m.vote.filtered : m.coalitionType[v.coalitionType]}</span>
                  <MajorityPattern entries={patternOfVote(groups, v)} groups={groups} size="row" />
                  {majority.length > 0 && (
                    <span className="tip-groups">
                      {m.vote.majority}: <NameList items={abbrs(report.groups, majority, lang)} />
                    </span>
                  )}
                </div>
              </article>
            )
          })
          return n > 1 ? (
            <div key={`run-${run.items[0].id}`} className="run" role="group" aria-label={m.thread.run(n, run.businessNumber ?? businessRef(run.items[0].business, lang))}>
              {cards}
            </div>
          ) : (
            cards
          )
        })}
      </div>
      {counted.length > 0 && rest.length > 0 && (
        <button type="button" className="btn-outline show-more" aria-expanded={all} onClick={() => setAll((a) => !a)}>
          {all
            ? m.keyVotes.showFewer
            : rest.some((v) => v.filterReason === 'tie')
              ? m.keyVotes.showNotCounted(rest.length)
              : m.keyVotes.showFiltered(rest.length)}
        </button>
      )}
    </div>
  )
}
