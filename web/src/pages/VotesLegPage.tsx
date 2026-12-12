import { useEffect, useMemo, useState } from 'react'
import { loadSearchIndex, loadSession, loadSessionHead } from '../data/load'
import type { SearchIndex, SessionHead, SessionReport } from '../data/types'
import { formatFetched, formatMonthYear, useI18n } from '../i18n'
import { Sep, StatusBadge, fetchedParts } from '../layout/DataStatus'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { ScopePanel } from '../layout/ScopePanel'
import { orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, reportPath, splitSessionId, useSearchParam } from '../lib/route'
import { searchBusinesses, votesByReport } from '../lib/search'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { businessPositions, chronological } from '../lib/votes'
import type { IndexedSession } from '../viz/Timeline'
import { VoteDays } from './VoteDays'

// Alle Abstimmungen einer Legislatur in einem Rat (12.12.2026, Tafeln ListeLegislatur,
// ListeLegislaturMobil): nach Session gegliedert, neuste zuerst. Ohne Filter sind alle Sessionen
// zugeklappt, die neuste offen; ein Abschnitt lädt beim Aufklappen den Sessionsbericht und zeigt die
// Abstimmungen wie die Liste einer Session, in Portionen. Mit Filter (?q=, teilbar) kommen die Treffer
// je Session aus dem Suchindex (votes je Bericht-ID); Sessionen ohne Treffer sind ausgeblendet, die
// zwei neusten mit Treffern offen. Anzahlen je Session aus den Kopfdateien (totals.votes): Titel, Filter
// und Abschnitte stehen sofort aus dem Index, die Anzahlen kommen mit Platzhaltern gleicher Grösse nach.

const PORTION = 50
const OPEN_WITH_FILTER = 2

// Sessionsberichte einmal pro Seite laden (rund 1 MB je Bericht, gzip rund 80 KB)
const reports = new Map<string, Promise<SessionReport>>()
function loadReport(id: string): Promise<SessionReport> {
  let p = reports.get(id)
  if (!p) {
    p = loadSession(id)
    p.catch(() => reports.delete(id))
    reports.set(id, p)
  }
  return p
}

type Res<T> = { state: 'loading' } | { state: 'error' } | { state: 'ready'; data: T }

// Platzhalter für eine nachgeladene Zahl im Satz (Titel), wird nie angezeigt
const SLOT = '\u2063'

// Lade-Platzhalter in einer Textzeile: trägt einen unsichtbaren Text etwa der späteren Länge, damit die
// Zeile beim Nachladen weder springt noch anders umbricht
const Skel = ({ text }: { text: string }) => (
  <span className="ls-skel-text" aria-hidden="true">
    {text}
  </span>
)

const Chevron = () => (
  <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
    <path d="M2 4l4 4 4-4" fill="none" strokeWidth="1.6" />
  </svg>
)

export function VotesLegPage({ council, scope, sessions }: { council: CouncilSlug; scope: string; sessions: IndexedSession[] }) {
  const { lang, m } = useI18n()
  const legNo = Number(scope.slice(3))
  const legName = m.scope.legislatureN(legNo)
  const councilName = m.council[council === 'nr' ? 'NR' : 'SR']
  const own = useMemo(() => sessions.filter((s) => splitSessionId(s.id).council === council && s.legislature === legNo), [sessions, council, legNo])
  const newestFirst = useMemo(() => [...own].reverse(), [own])
  const councilIndex = useCouncilIndex(council)
  const leg = councilIndex?.legislatures.find((l) => l.number === legNo)

  // Kopfdateien aller Sessionen: Anzahl Abstimmungen je Session und Abrufzeit
  const [heads, setHeads] = useState<Res<Map<string, SessionHead>>>({ state: 'loading' })
  useEffect(() => {
    let alive = true
    Promise.all(own.map((s) => loadSessionHead(s.id)))
      .then((hs) => alive && setHeads({ state: 'ready', data: new Map(hs.map((h, i) => [own[i].id, h])) }))
      .catch(() => alive && setHeads({ state: 'error' }))
    return () => {
      alive = false
    }
  }, [own])

  const [openSec, setOpenSec] = useState<Record<string, boolean>>({})
  const [limits, setLimits] = useState<Record<string, number>>({})
  // Filter immer aus der Adresse (?q=): teilbar, beim Sprachwechsel und Zurück dieselbe Ansicht
  const [query, setQueryParam] = useSearchParam('q')
  const [touched, setTouched] = useState(false)
  const setQuery = (v: string) => {
    setTouched(true)
    setQueryParam(v)
  }
  const q = query.trim()
  // Neuer Filter (Eingabe oder Adresse): Abschnitte wieder nach Standard offen, Portionen von vorn
  const [prevQ, setPrevQ] = useState(q)
  if (prevQ !== q) {
    setPrevQ(q)
    setOpenSec({})
    setLimits({})
  }

  // Suchindex erst mit Filter
  const [index, setIndex] = useState<{ lang: string; res: Res<SearchIndex | null> } | null>(null)
  const needIndex = q !== ''
  useEffect(() => {
    if (!needIndex) return
    let alive = true
    loadSearchIndex(lang)
      .then((data) => alive && setIndex({ lang, res: { state: 'ready', data } }))
      .catch(() => alive && setIndex({ lang, res: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [needIndex, lang])
  const indexRes: Res<SearchIndex | null> | null = !needIndex ? null : index?.lang === lang ? index.res : { state: 'loading' }
  const searchIndex = indexRes?.state === 'ready' ? indexRes.data : null

  const ownIds = useMemo(() => new Set(own.map((s) => s.id)), [own])
  const hits = useMemo(() => (searchIndex && q ? searchBusinesses(searchIndex, q) : []), [searchIndex, q])
  const perReport = useMemo(() => votesByReport(hits, ownIds), [hits, ownIds])
  const found = useMemo(() => new Set(hits.filter((h) => Object.keys(h.row[5]).some((k) => ownIds.has(k))).map((h) => h.row[0])), [hits, ownIds])
  const filtering = q !== '' && !!searchIndex
  const visible = filtering ? newestFirst.filter((s) => (perReport.get(s.id)?.votes ?? 0) > 0) : newestFirst

  // Offen oder zu: eigene Wahl, sonst ohne Filter die neuste, mit Filter die zwei neusten mit Treffern
  const [openRuns, setOpenRuns] = useState<Record<string, boolean>>({})
  const defaultOpen = new Set((filtering ? visible.slice(0, OPEN_WITH_FILTER) : visible.slice(0, 1)).map((s) => s.id))
  const isOpen = (id: string) => openSec[id] ?? defaultOpen.has(id)

  // Berichte der offenen Abschnitte laden
  const [loaded, setLoaded] = useState<Record<string, Res<SessionReport>>>({})
  const openIds = visible.filter((s) => isOpen(s.id) && (!q || searchIndex)).map((s) => s.id)
  const openKey = openIds.join(',')
  useEffect(() => {
    let alive = true
    for (const id of openKey ? openKey.split(',') : []) {
      loadReport(id)
        .then((data) => alive && setLoaded((x) => (x[id]?.state === 'ready' ? x : { ...x, [id]: { state: 'ready', data } })))
        .catch(() => alive && setLoaded((x) => ({ ...x, [id]: { state: 'error' } })))
    }
    return () => {
      alive = false
    }
  }, [openKey])

  // Gefilterte Ansicht nicht in Suchmaschinen (die Liste wird nicht vorgerendert)
  usePageHead(q ? { lang, path: `${council}/${scope}/votes/`, title: document.title, description: legName, noindex: true } : null)

  // Legislatur ohne Sessionen in diesem Rat (z. B. /de/nr/leg51/votes/): wie jede unbekannte Adresse
  if (!own.length) return <p className="state wrap">{m.state.notFound}</p>

  const panel = <ScopePanel sessions={sessions} council={council} scope={scope} report={null} page="votes" withCouncil />
  // Pfad wie im Entwurf ListeLegislatur: Startseite › Legislatur › Rat › Abstimmungen. Eine Seite der
  // Legislatur beider Räte gibt es nicht; «Legislatur» führt darum zur Bilanz der Legislatur des Rats.
  const legHref = leg?.id ? reportPath(lang, council, scope) : undefined
  const crumbs = [{ label: legName, href: legHref }, { label: councilName }, { label: m.nav.votes }]
  if (heads.state === 'error')
    return (
      <>
        {panel}
        <main className="page wrap" id="main">
          <Breadcrumbs items={crumbs} />
          <p className="state">{m.state.error}</p>
        </main>
      </>
    )

  const headData = heads.state === 'ready' ? heads.data : null
  const totalOf = (id: string) => headData?.get(id)?.totals.votes ?? 0
  const total = own.reduce((a, s) => a + totalOf(s.id), 0)
  const fetched = headData ? [...headData.values()].map((h) => h.source.downloadedAt).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1) : undefined
  const status = leg?.status ?? (own.some((s) => s.status === 'provisional') ? 'provisional' : 'final')
  const hitVotes = [...perReport.values()].reduce((a, x) => a + x.votes, 0)
  const titleParts = m.votesLeg.title(headData ? total : SLOT, legName).split(SLOT)
  // Für die Platzhalter: gezählte Abstimmungen aus dem Index (höchstens so viele wie alle), Abrufzeit wie
  // zu Beginn der neusten Session; nur für die Breite, nie angezeigt
  const approx = own.reduce((a, s) => a + s.counted, 0)
  const approxFetched = own.at(-1)?.start

  // Statuszeile: sichtbar sofort, für Screenreader wie im Kopf verzögert (400 ms) und erst nach einer
  // Eingabe oder mit Filter aus der Adresse
  let statusLine: React.ReactNode
  let statusText = ''
  if (!q) {
    statusText = headData ? m.votesLeg.statusAll(total, own.length) : ''
    statusLine = headData ? statusText : <Skel text={m.votesLeg.statusAll(approx, own.length)} />
  } else if (indexRes?.state === 'loading') {
    statusText = m.search.loading
    statusLine = statusText
  } else if (!searchIndex) statusLine = statusText = m.votesLeg.indexMissing
  else if (!visible.length) statusLine = statusText = m.votesLeg.none(q)
  else if (!headData) statusLine = <Skel text={m.votesLeg.status(hitVotes, approx, found.size, visible.length, own.length)} />
  else statusLine = statusText = m.votesLeg.status(hitVotes, total, found.size, visible.length, own.length)
  const liveText = q || touched ? statusText : ''

  return (
    <>
      {panel}
      <main className="page wrap ls-page" id="main">
        <Breadcrumbs items={crumbs} />
        <section className="lead list-lead" aria-busy={headData ? undefined : 'true'}>
          <h1>
            {titleParts.length === 2 ? (
              <>
                {titleParts[0]}
                <Skel text={'0'.repeat(String(approx).length)} />
                {titleParts[1]}
              </>
            ) : (
              titleParts.join('')
            )}
          </h1>
          <p className="data-status">
            <StatusBadge provisional={status === 'provisional'} />{' '}
            <span>
              {own[0] && m.votesLeg.meta(councilName, own.length, formatMonthYear(own[0].start, m))}
              {(fetched || !headData) && (
                <>
                  <Sep />
                  {fetchedParts(
                    m.status.fetched,
                    fetched ? <time dateTime={fetched}>{formatFetched(fetched)}</time> : approxFetched ? <Skel text={formatFetched(`${approxFetched}T12:00:00`)} /> : null,
                  )}
                </>
              )}
            </span>
          </p>
        </section>

        <div className="ls-bar">
          <div className={`list-filter${q ? ' is-active' : ''}`} role="search">
            <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
              <path d="M16 16l4.5 4.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
            <label className="visually-hidden" htmlFor="ls-q">
              {m.votesLeg.filter}
            </label>
            <input id="ls-q" type="search" value={query} placeholder={m.votesLeg.placeholder} autoComplete="off" spellCheck={false} onChange={(e) => setQuery(e.target.value)} />
            {query && (
              <button type="button" className="s-clear" aria-label={m.votesLeg.reset} title={m.votesLeg.reset} onClick={() => setQuery('')}>
                <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
                  <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
              </button>
            )}
          </div>
          <p className="list-status ls-status" aria-busy={statusLine && !statusText ? 'true' : undefined}>
            {statusLine}
          </p>
          <LiveStatus text={liveText} />
        </div>

        {(!q || searchIndex) && visible.length > 0 && (
          <div className="ls-list">
          {visible.map((s) => {
            const open = isOpen(s.id)
            const hid = `ls-h-${s.id}`
            const bid = `ls-b-${s.id}`
            const n = totalOf(s.id)
            const hit = perReport.get(s.id)
            const res = loaded[s.id]
            const sessionScope = splitSessionId(s.id).scope
            let body: React.ReactNode = null
            if (open) {
              if (!res || res.state === 'loading') {
                body = (
                  <div className="ls-loading" aria-busy="true">
                    <span className="visually-hidden">{m.votesLeg.loading}</span>
                    {[0, 1, 2].map((i) => (
                      <div key={i} className="ls-skelrow" aria-hidden="true">
                        <span className="ls-skel" />
                        <span className="ls-skel" />
                        <span className="ls-skel" />
                      </div>
                    ))}
                  </div>
                )
              } else if (res.state === 'error') {
                body = <p className="state">{m.state.error}</p>
              } else {
                const report = res.data
                const all = chronological(report.votes)
                const votes = filtering ? all.filter((v) => v.businessId != null && found.has(v.businessId)) : all
                const limit = limits[s.id] ?? PORTION
                const part = votes.slice(0, limit)
                body = (
                  <>
                    <VoteDays
                      report={report}
                      council={council}
                      scope={sessionScope}
                      votes={part}
                      groups={orderedGroups(report)}
                      positions={businessPositions(report.votes)}
                      openRuns={openRuns}
                      setOpenRuns={setOpenRuns}
                      runsOpen={false}
                      mark={filtering ? q : undefined}
                      level={3}
                    />
                    {votes.length > limit && (
                      <>
                        <p className="ls-load">{m.votesLeg.loaded(limit, votes.length)}</p>
                        <div className="ls-more">
                          <button type="button" className="btn-outline" onClick={() => setLimits((x) => ({ ...x, [s.id]: votes.length }))}>
                            {m.votesLeg.more(votes.length - limit)}
                          </button>
                        </div>
                      </>
                    )}
                  </>
                )
              }
            }
            return (
              <section key={s.id} className="ls-sec" aria-labelledby={hid}>
                <div className="ls-head">
                  <div className="ls-title">
                    <h2 id={hid}>{sessionTitle(s, lang, m)}</h2>
                    {filtering && hit ? (
                      <span className="ls-meta">
                        <span className="ls-hit">{m.votesLeg.hits(hit.votes)}</span> <span className="ls-n">{headData ? m.votesLeg.of(n) : <Skel text={m.votesLeg.of(s.counted)} />}</span>
                      </span>
                    ) : (
                      <span className="ls-meta">
                        <span className="ls-n" aria-busy={headData ? undefined : 'true'}>
                          {headData ? m.votes.dayCount(n) : <Skel text={m.votes.dayCount(s.counted)} />}
                        </span>
                      </span>
                    )}
                  </div>
                  <button type="button" className="btn-outline ls-toggle" aria-expanded={open} aria-controls={bid} onClick={() => setOpenSec((x) => ({ ...x, [s.id]: !open }))}>
                    {open ? m.votesLeg.hide : m.votesLeg.show}
                    <Chevron />
                  </button>
                </div>
                <div className="ls-body" id={bid} hidden={!open}>
                  {body}
                </div>
              </section>
            )
          })}
          {filtering && visible.length < own.length && <p className="ls-hidden">{m.votesLeg.hidden(own.length - visible.length)}</p>}
          </div>
        )}
      </main>
    </>
  )
}

// Hinweis für Screenreader, 400 ms nach der letzten Änderung (wie die Suche im Kopf)
function LiveStatus({ text }: { text: string }) {
  const [live, setLive] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setLive(text), 400)
    return () => clearTimeout(t)
  }, [text])
  return (
    <span className="visually-hidden" role="status" aria-live="polite">
      {live}
    </span>
  )
}
