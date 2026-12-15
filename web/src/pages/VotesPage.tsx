import { useMemo, useState } from 'react'
import type { SessionReport, VoteType } from '../data/types'
import { pick, useI18n } from '../i18n'
import { DataStatus } from '../layout/DataStatus'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { councilCrumbs } from '../lib/crumbs'
import { orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, useSearchParam } from '../lib/route'
import { textMatches } from '../lib/search'
import { KINDS, type Kind, VOTE_TYPES, businessPositions, chronological, kindOf } from '../lib/votes'
import { aiTeaserText } from '../lib/aiTexts'
import { activeTopic, topicLabel, topicStat, useTopicParam, voteInTopic } from '../lib/topics'
import { PatternLegend } from '../viz/MajorityPattern'
import { ScopePanel } from '../layout/ScopePanel'
import type { IndexedSession } from '../viz/Timeline'
import { VoteDays } from './VoteDays'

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
  // ?q= aus den Geschäftskarten der Bilanz: Liste schon nach der Geschäftsnummer gefiltert. Die Eingabe
  // steht in der Adresse, damit sie beim Sprachwechsel bleibt und noindex zur Anzeige passt
  const [query, setQuery] = useSearchParam('q')
  // Reihenfolge: ohne Angabe neuste zuerst (Standard seit 15.12.2026), ?order=old älteste zuerst. In
  // der Adresse, damit sie beim Sprachwechsel bleibt
  const [order, setOrder] = useSearchParam('order')
  const newestFirst = order !== 'old'
  // Gruppen nach Geschäft: offen oder zu, Schlüssel = erste Abstimmung der Gruppe
  const [openRuns, setOpenRuns] = useState<Record<string, boolean>>({})
  const [topicParam, setTopic] = useTopicParam()
  const topic = activeTopic(report, topicParam)
  const groups = useMemo(() => orderedGroups(report), [report])
  const all = useMemo(() => chronological(report.votes), [report])
  const positions = useMemo(() => businessPositions(report.votes), [report])

  const q = query.trim()
  // Gefilterte Ansicht (?q=) nicht in Suchmaschinen; die Liste wird nicht vorgerendert, darum hier
  usePageHead(
    q || !newestFirst
      ? { lang, path: `${council}/${scope}/votes/`, title: document.title, description: m.votes.title(report.votes.length), noindex: true }
      : null,
  )
  const shown = all.filter((v) => {
    if (type && v.voteType !== type) return false
    if (kind && kindOf(v) !== kind) return false
    // Ohne Geschäft oder Sachbereich gehört eine Abstimmung zu keinem Thema
    if (topic && !voteInTopic(report, v, topic)) return false
    if (!q) return true
    // Auch im KI-Teaser suchen (z. B. «Mietzins»), angezeigt wird er in der Liste nicht
    const teaser = aiTeaserText(v.businessId != null ? report.businesses?.[String(v.businessId)] : undefined, lang)
    // Ohne Akzente und Gross/klein, alle Wörter (wie die Suche im Kopf, lib/search.ts)
    return textMatches([v.business.number, pick(v.business.title, lang), pick(v.subject, lang), teaser].join(' '), q)
  })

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
        <div className="list-order segmented small" role="radiogroup" aria-label={m.votes.order}>
          <button type="button" role="radio" aria-checked={newestFirst} onClick={() => setOrder('')}>
            {m.votes.orderNew}
          </button>
          <button type="button" role="radio" aria-checked={!newestFirst} onClick={() => setOrder('old')}>
            {m.votes.orderOld}
          </button>
        </div>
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

      {shown.length === 0 && <p className="state">{m.votes.none}</p>}
      <VoteDays
        report={report}
        council={council}
        scope={scope}
        votes={shown}
        groups={groups}
        positions={positions}
        openRuns={openRuns}
        setOpenRuns={setOpenRuns}
        runsOpen={q !== ''}
        newestFirst={newestFirst}
      />
    </main>
    </>
  )
}
