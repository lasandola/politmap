import { useMemo, useState } from 'react'
import type { SessionReport, VoteSummary, VoteType } from '../data/types'
import { formatDayLong, pick, useI18n, voteSubline } from '../i18n'
import { DataStatus } from '../layout/DataStatus'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { councilCrumbs } from '../lib/crumbs'
import { orderedGroups } from '../lib/groups'
import { type CouncilSlug, votePath } from '../lib/route'
import { VOTE_TYPES, businessPositions, businessRuns, chronological, patternOfVote, subjectText, voteKind } from '../lib/votes'
import { aiTeaserText } from '../lib/aiTexts'
import { activeTopic, topicLabel, topicStat, useTopicParam, voteInTopic } from '../lib/topics'
import { MajorityPattern, PatternLegend } from '../viz/MajorityPattern'
import { TopicPills } from '../viz/Topics'
import { VoteCell } from '../viz/VoteCell'
import { ScopePanel } from '../layout/ScopePanel'
import type { IndexedSession } from '../viz/Timeline'

// Gezählt: lagerübergreifend oder aus einem Lager. Nicht gezählt: fast einstimmig oder Gleichstand.
type Kind = 'cross' | 'one' | 'undetermined' | 'filtered'
const KINDS: Kind[] = ['cross', 'one', 'undetermined', 'filtered']
const kindOf = (v: VoteSummary): Kind => (v.filtered ? 'filtered' : voteKind(v))

// Liste aller Abstimmungen einer Session, nach Sitzungstag gruppiert, darin aufeinanderfolgende
// Abstimmungen zum selben Geschäft zugeklappt (A58). Jede Zeile führt zum Abstimmungsdetail und
// trägt das Mehrheitsmuster (V1). Rat bleibt im Auswahlband, wie die Tafel ListeGruppiert zeigt.
export function VotesPage({
  report,
  council,
  scope,
  sessions,
}: {
  report: SessionReport
  council: CouncilSlug
  scope: string
  sessions: IndexedSession[]
}) {
  const { lang, m } = useI18n()
  const [type, setType] = useState<VoteType | null>(null)
  const [kind, setKind] = useState<Kind | null>(null)
  // ?q= aus den Geschäftskarten der Bilanz: Liste schon nach der Geschäftsnummer gefiltert
  const [query, setQuery] = useState(() => new URLSearchParams(location.search).get('q') ?? '')
  // Gruppen nach Geschäft: offen oder zu, Schlüssel = erste Abstimmung der Gruppe
  const [openRuns, setOpenRuns] = useState<Record<string, boolean>>({})
  const [topicParam, setTopic] = useTopicParam()
  const topic = activeTopic(report, topicParam)
  const groups = useMemo(() => orderedGroups(report), [report])
  const all = useMemo(() => chronological(report.votes), [report])
  const positions = useMemo(() => businessPositions(report.votes), [report])

  const q = query.trim().toLowerCase()
  const shown = all.filter((v) => {
    if (type && v.voteType !== type) return false
    if (kind && kindOf(v) !== kind) return false
    // Ohne Geschäft oder Sachbereich gehört eine Abstimmung zu keinem Thema
    if (topic && !voteInTopic(report, v, topic)) return false
    if (!q) return true
    // Auch im KI-Teaser suchen (z. B. «Mietzins»), angezeigt wird er in der Liste nicht
    const teaser = aiTeaserText(v.businessId != null ? report.businesses?.[String(v.businessId)] : undefined, lang)
    const hay = [v.business.number, pick(v.business.title, lang), pick(v.subject, lang), teaser].join(' ').toLowerCase()
    return hay.includes(q)
  })
  const days = report.sittingDays
    .map((day, i) => ({ day, votes: shown.filter((v) => v.sittingDay === i + 1) }))
    .filter((d) => d.votes.length > 0)

  const typeCounts = VOTE_TYPES.map((k) => ({ k, n: all.filter((v) => v.voteType === k).length })).filter((t) => t.n > 0)
  const kindCounts = KINDS.map((k) => ({ k, n: all.filter((v) => kindOf(v) === k).length })).filter((t) => t.n > 0)
  const kindLabel = (k: Kind) => (k === 'filtered' ? m.votes.notCounted : m.coalitionType[k === 'cross' ? 'cross_camp' : k === 'one' ? 'one_camp' : 'undetermined'])
  const filtering = type !== null || kind !== null || q !== '' || topic !== null
  const topicVotes = topic ? all.filter((v) => voteInTopic(report, v, topic)) : []
  const topicInfo = topic ? topicStat(report, topic) : undefined

  // Filter der Liste im selben Auswahlbereich wie auf der Bilanz (7.12.2026): Rat, Zeitraum und
  // Thema oben, darunter Typ, Mehrheit und Suche.
  const filters = (
    <div className="filters" role="group" aria-label={m.votes.filters}>
      <div className="filter">
        <span className="field-label">{m.carpet.typeFilter}</span>
        <div className="segmented small" role="radiogroup" aria-label={m.carpet.typeFilter}>
          <button type="button" role="radio" aria-checked={type === null} onClick={() => setType(null)}>
            {`${m.votes.kindAll} ${all.length}`}
          </button>
          {typeCounts.map((t) => (
            <button key={t.k} type="button" role="radio" aria-checked={type === t.k} onClick={() => setType(t.k)}>
              {`${m.voteTypeShort[t.k]} ${t.n}`}
            </button>
          ))}
        </div>
      </div>
      <div className="filter">
        <span className="field-label">{m.votes.kindFilter}</span>
        <div className="segmented small" role="radiogroup" aria-label={m.votes.kindFilter}>
          <button type="button" role="radio" aria-checked={kind === null} onClick={() => setKind(null)}>
            {m.votes.kindAll}
          </button>
          {kindCounts.map((t) => (
            <button key={t.k} type="button" role="radio" aria-checked={kind === t.k} onClick={() => setKind(t.k)}>
              {`${kindLabel(t.k)} ${t.n}`}
            </button>
          ))}
        </div>
      </div>
      <label className="filter search">
        <span className="field-label">{m.votes.search}</span>
        <input type="search" value={query} placeholder={m.votes.searchPlaceholder} onChange={(e) => setQuery(e.target.value)} />
      </label>
    </div>
  )
  const filterText = [
    ...(type ? [m.voteType[type]] : []),
    ...(kind ? [kindLabel(kind)] : []),
    ...(q ? [m.votes.searchText(query.trim())] : []),
  ]

  return (
    <>
      <ScopePanel sessions={sessions} council={council} scope={scope} report={report} page="votes" withCouncil filters={filters} filterText={filterText} />
    <main className="page wrap" id="main">
      <Breadcrumbs items={[...councilCrumbs(lang, m, report, council, scope), { label: m.nav.votes }]} />
      {/* Kopf schlank (7.12.2026): Titel, Datenstand, eine Zeile mit Anzahl und «So lesen»;
          Erklärungen nur im Aufklapper, damit die Liste auch mobil gleich sichtbar ist */}
      <section className="lead list-lead">
        <h1>{m.votes.title(report.votes.length)}</h1>
        <DataStatus report={report} />
      </section>

      {topic && (
        <p className="list-topic">
          {m.topics.listActive(topicLabel(report, topic, lang), topicInfo?.businesses ?? 0, topicVotes.length, topicInfo?.counted ?? 0)}{' '}
          {m.topics.filterHint}
        </p>
      )}
      <div className="list-bar">
        <p className="list-status" aria-live="polite">
          {m.votes.shown(shown.length, all.length)}
          {filtering && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setType(null)
                setKind(null)
                setQuery('')
                setTopic(null)
              }}
            >
              {m.votes.reset}
            </button>
          )}
        </p>
        <details className="b-howto list-howto">
          <summary>{m.patterns.howTo}</summary>
          <p>{m.votes.intro}</p>
          <p className="thread-note">
            <span className="thread-key" aria-hidden="true" />
            {m.thread.legend}
          </p>
          <PatternLegend groups={groups} label={m.votes.columns} />
        </details>
      </div>

      {days.length === 0 && <p className="state">{m.votes.none}</p>}
      {days.map(({ day, votes }) => (
        <section key={day} className="vote-day" aria-label={formatDayLong(day, m)}>
          <div className="vote-day-head">
            <h2>{formatDayLong(day, m)}</h2>
            <span className="vd-count">{m.votes.dayCount(votes.length)}</span>
          </div>
          <ol className="vote-list">
            {businessRuns(votes).map((run) => {
              const n = run.items.length
              const rows = run.items.map((v, j) => {
                const k = voteKind(v)
                // In einer Gruppe steht oben die Zusammenfassung; die Linie läuft von ihr bis zur letzten Zeile
                const pos = n > 1 ? j + 1 : 0
                const at = positions.get(v.id)
                // Themenfelder einmal pro Geschäft und Tag, nicht an jeder Abstimmung
                const firstOfBusiness = v.businessId != null && votes.find((x) => x.businessId === v.businessId) === v
                const subject = voteSubline(v.draft, subjectText(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang, m)
                return (
                  <li key={v.id}>
                    <Link
                      className={`vote-row${pos ? ' linked' : ''}`}
                      data-pos={pos ? (pos === n ? 'last' : 'mid') : undefined}
                      href={votePath(lang, council, scope, v.id)}
                    >
                      {pos > 0 && <span className="thread" aria-hidden="true" />}
                      <span className="vr-time">
                        {v.start.slice(11, 16)}
                        {at && <span className="run-pos" aria-hidden="true">{`${at.i}/${at.n}`}</span>}
                      </span>
                      <span className="vr-main">
                        <span className="vr-title">
                          <span className="vr-num">{v.business.number}</span> <strong>{pick(v.business.title, lang)}</strong>
                        </span>
                        <span className="vr-sub">{[subject, m.voteType[v.voteType]].filter(Boolean).join(' · ')}</span>
                        {at && <span className="visually-hidden">{m.thread.pos(at.i, at.n)}</span>}
                        {firstOfBusiness && <TopicPills report={report} businessId={v.businessId} />}
                      </span>
                      <span className="vr-side">
                        <span className="vr-result">
                          {v.result.yes} : {v.result.no}
                        </span>
                        <MajorityPattern entries={patternOfVote(groups, v)} groups={groups} size="row" />
                        <span className={`badge ${k}`}>{v.filtered ? m.vote.filtered : m.coalitionType[v.coalitionType]}</span>
                      </span>
                    </Link>
                  </li>
                )
              })
              if (n < 2) return rows
              // Gruppe nach Geschäft (A58, Tafeln ListeGruppiert): zugeklappt eine Zusammenfassung mit
              // Zeitraum, Anzahl je Art (nur die Zeilen darunter, keine neue Kennzahl) und den Kästchen in
              // der Folge der Abstimmungen. Bei einer Suche offen, damit die Treffer sichtbar sind.
              const key = run.items[0].id
              const open = openRuns[key] ?? q !== ''
              const listId = `run-${key}`
              const byKind = KINDS.map((kd) => ({ kd, n: run.items.filter((v) => kindOf(v) === kd).length })).filter((x) => x.n > 0)
              const first = run.items[0]
              return (
                <li key={`run-${key}`} className="run">
                  <div className="run-sum" data-open={open}>
                    <span className="thread" aria-hidden="true" />
                    <span className="vr-time">
                      {first.start.slice(11, 16)}
                      <span className="run-pos">{m.votes.runUntil(run.items[n - 1].start.slice(11, 16))}</span>
                    </span>
                    <span className="vr-main">
                      <span className="vr-title">
                        <span className="vr-num">{first.business.number}</span> <strong>{pick(first.business.title, lang)}</strong>
                      </span>
                      <span className="vr-sub">
                        <strong>{m.votes.runCount(n)}</strong>
                        {m.votes.runRest(byKind.map((x) => m.votes.runKind[x.kd](x.n)).join(', '))}
                      </span>
                      <span className="run-strand" aria-hidden="true">
                        {run.items.map((v) => (
                          <VoteCell key={v.id} vote={v} size="small" />
                        ))}
                      </span>
                      <TopicPills report={report} businessId={first.businessId} />
                    </span>
                    <button
                      type="button"
                      className="btn-outline run-toggle"
                      aria-expanded={open}
                      aria-controls={listId}
                      onClick={() => setOpenRuns((o) => ({ ...o, [key]: !open }))}
                    >
                      {open ? m.votes.runHide : m.votes.runShow(n)}
                      <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
                        <path d="M2 4l4 4 4-4" fill="none" strokeWidth="1.6" />
                      </svg>
                    </button>
                  </div>
                  <ol className="run-list" id={listId} aria-label={m.thread.run(n, run.businessNumber)} hidden={!open}>
                    {rows}
                  </ol>
                </li>
              )
            })}
          </ol>
        </section>
      ))}
    </main>
    </>
  )
}
