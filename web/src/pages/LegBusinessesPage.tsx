import { useEffect, useMemo, useState } from 'react'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { loadSearchIndex, loadSession } from '../data/load'
import type { CouncilKey, LegislatureBoth, LegislatureBothSession, SearchIndex, SessionReport } from '../data/types'
import { formatDay, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { RdAccordion } from '../layout/RdParts'
import { StandCapsule } from '../layout/StandCapsule'
import { businessList, sortList } from '../lib/businessList'
import { councilsOf } from '../lib/combined'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { legislaturePagePath, sessionBusinessesPath, useSearchParam } from '../lib/route'
import { searchBusinesses } from '../lib/search'
import { sessionTitle } from '../lib/sessions'
import { useStandHeads } from '../lib/standHeads'
import { BusinessCard } from './BusinessesPage'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const PAGE = 20 // Karten pro Schritt, nur Anzeige
const OPEN_WITH_FILTER = 2

// Sessionsberichte einmal pro Seite laden (rund 1 MB je Bericht, gzip rund 100 KB): erst beim Aufklappen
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

// Geschäfte der Legislatur beider Räte (/de/leg52/businesses/): dieselben Karten wie die Geschäfte einer
// Session (BusinessesPage), nach Session gegliedert, neuste zuerst und offen. Ein Abschnitt lädt beim
// Aufklappen die Berichte beider Räte dieser Session; die Anzahl je Session steht sofort aus
// legislature-<n>.json (businesses.total der Session-Datei, dieselbe Zahl wie die Liste der Session).
// Filter ?q= aus dem Suchindex: Sessionen ohne Treffer ausgeblendet, die zwei neusten mit Treffern offen.
export function LegBusinessesPage({ data }: { data: LegislatureBoth }) {
  const { lang, m } = useI18n()
  const title = pick(data.title, lang).trim() || m.scope.legislatureN(data.legislature)
  const councils = councilsOf(data)
  const provisional = data.status === 'provisional'
  const newestFirst = useMemo(() => [...data.sessions].reverse(), [data.sessions])
  const [query, setQuery] = useSearchParam('q')
  const q = query.trim()
  const [openSec, setOpenSec] = useState<Record<number, boolean>>({})
  const [limits, setLimits] = useState<Record<number, number>>({})
  const [prevQ, setPrevQ] = useState(q)
  if (prevQ !== q) {
    setPrevQ(q)
    setOpenSec({})
    setLimits({})
  }

  // Suchindex erst mit Filter
  const [index, setIndex] = useState<{ lang: string; res: Res<SearchIndex | null> } | null>(null)
  useEffect(() => {
    if (!q) return
    let alive = true
    loadSearchIndex(lang)
      .then((d) => alive && setIndex({ lang, res: { state: 'ready', data: d } }))
      .catch(() => alive && setIndex({ lang, res: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [q, lang])
  const indexRes: Res<SearchIndex | null> | null = !q ? null : index?.lang === lang ? index.res : { state: 'loading' }
  const searchIndex = indexRes?.state === 'ready' ? indexRes.data : null
  const hits = useMemo(() => (searchIndex && q ? searchBusinesses(searchIndex, q) : []), [searchIndex, q])
  const filtering = q !== '' && !!searchIndex
  // Treffer je Session: Geschäfte mit Abstimmungen im Bericht eines der beiden Räte dieser Session
  const hitsOf = (s: LegislatureBothSession) => {
    const keys = s.councils.map((c) => `${c}-${s.sessionId}`)
    return new Set(hits.filter((h) => keys.some((k) => k in h.row[5])).map((h) => h.row[0]))
  }
  const found = new Map(newestFirst.map((s) => [s.sessionId, filtering ? hitsOf(s) : null]))
  const visible = filtering ? newestFirst.filter((s) => (found.get(s.sessionId)?.size ?? 0) > 0) : newestFirst
  const defaultOpen = new Set((filtering ? visible.slice(0, OPEN_WITH_FILTER) : visible.slice(0, 1)).map((s) => s.sessionId))
  const isOpen = (id: number) => openSec[id] ?? defaultOpen.has(id)

  // Berichte der offenen Abschnitte laden
  const [loaded, setLoaded] = useState<Record<string, Res<SessionReport>>>({})
  const openIds = visible.filter((s) => isOpen(s.sessionId) && (!q || searchIndex)).flatMap((s) => s.councils.map((c) => `${c}-${s.sessionId}`))
  const openKey = openIds.join(',')
  useEffect(() => {
    let alive = true
    for (const id of openKey ? openKey.split(',') : []) {
      loadReport(id)
        .then((d) => alive && setLoaded((x) => (x[id]?.state === 'ready' ? x : { ...x, [id]: { state: 'ready', data: d } })))
        .catch(() => alive && setLoaded((x) => ({ ...x, [id]: { state: 'error' } })))
    }
    return () => {
      alive = false
    }
  }, [openKey])

  const standHeads = useStandHeads(
    Object.fromEntries(
      councils.flatMap((c) => {
        const x = data.councils[c]
        const src = data.source[c]
        const last = data.sessions.filter((s) => s.councils.includes(c)).at(-1)
        return x && src ? [[c, { status: x.status, downloadedAt: src.downloadedAt, end: x.end, session: last ? `${c}-${last.sessionId}` : null }]] : []
      }),
    ),
  )
  const lead = m.rd.legList.lead(data.businesses.total, !provisional)
  usePageHead({
    lang,
    path: `leg${data.legislature}/businesses/`,
    title: [m.rd.legList.title(title), m.brand].join(' · '),
    description: withStand(lead, standHeads, m),
    noindex: q !== '',
  })
  const topicNames = new Map(data.topicFields.map((t) => [t.id, pick(t.label, lang)]))

  let status = ''
  if (q && indexRes?.state === 'loading') status = m.search.loading
  else if (q && !searchIndex) status = m.votesLeg.indexMissing
  else if (filtering && !visible.length) status = m.rd.list.none

  return (
    <main className="page rd-page businesses-page leg-businesses" id="main">
      <PageHero
        id="lb-h"
        crumbs={[{ label: title, href: legislaturePagePath(lang, data.legislature) }, { label: m.rd.biz.crumb }]}
        tags={
          <>
            <span className="tag tag-outline">
              {provisional ? m.legBoth.kickerSince(formatDay(data.start, m, true)) : m.legBoth.kicker(formatDay(data.start, m, true), formatDay(data.end, m, true))}
            </span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={m.rd.legList.title(title)}
      >
        <p className="rd-lead-sub rd-lead-l">{lead}</p>
      </PageHero>

      <div className="wrap rd-filters-wrap">
        <div className="rd-filters" role="search">
          <label className="rd-field rd-search">
            <span className="visually-hidden">{m.rd.list.search}</span>
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="M16 16l4.5 4.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <input type="search" value={query} placeholder={`${m.rd.list.search}${m.punct.colon}${m.rd.list.searchPlaceholder}`} onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
        <p className="rd-status-line" aria-live="polite">
          {status}
          {filtering && visible.length > 0 && m.rd.legList.hitsStatus(new Set(visible.flatMap((s) => [...(found.get(s.sessionId) ?? [])])).size, visible.length, data.sessions.length)}
          {q && (
            <button type="button" className="link-button" onClick={() => setQuery('')}>
              {m.votes.reset}
            </button>
          )}
        </p>
      </div>

      <PageSection id="nach-session" title={m.rd.legList.bySession} sub={m.rd.legList.bySessionSub} share={false}>
        <div className="rd-days lb-sessions">
          {visible.map((s) => {
            const open = isOpen(s.sessionId)
            const sid = String(s.sessionId)
            const name = sessionTitle(s, lang, m)
            const hit = found.get(s.sessionId)
            const ids = s.councils.map((c) => `${c}-${s.sessionId}`)
            const res = ids.map((id) => loaded[id])
            let body: React.ReactNode = null
            if (open) {
              if (res.some((x) => x?.state === 'error')) body = <p className="state">{m.state.error}</p>
              else if (res.some((x) => !x || x.state === 'loading'))
                body = (
                  <div className="ls-loading" aria-busy="true">
                    <span className="visually-hidden">{m.rd.legList.loading}</span>
                    {[0, 1, 2].map((i) => (
                      <div key={i} className="ls-skelrow" aria-hidden="true">
                        <span className="ls-skel" />
                        <span className="ls-skel" />
                        <span className="ls-skel" />
                      </div>
                    ))}
                  </div>
                )
              else {
                const reps = res.flatMap((x) => (x?.state === 'ready' ? [x.data] : []))
                const list = sortList(businessList(reps.map((r) => ({ council: (r.council === 'NR' ? 'nr' : 'sr') as CouncilKey, report: r }))), 'most')
                const items = hit ? list.filter((x) => hit.has(x.businessId)) : list
                const limit = limits[s.sessionId] ?? PAGE
                const byCouncil = (c: CouncilKey) => reps.find((r) => r.council === COUNCIL[c])
                body = (
                  <>
                    <ul className="rd-cards">
                      {items.slice(0, limit).map((x) => (
                        <BusinessCard
                          key={x.businessId}
                          item={x}
                          scope={sid}
                          councilSel={null}
                          topics={x.topicFields.flatMap((id) => (topicNames.has(id) ? [{ id, label: topicNames.get(id)! }] : []))}
                          report={byCouncil}
                        />
                      ))}
                    </ul>
                    <p className="rd-more lb-more">
                      {items.length > limit && (
                        <button type="button" className="btn btn-primary" onClick={() => setLimits((x) => ({ ...x, [s.sessionId]: limit + PAGE }))}>
                          {m.rd.list.more(Math.min(PAGE, items.length - limit))}
                        </button>
                      )}
                      <Link className="btn btn-secondary" href={sessionBusinessesPath(lang, sid)}>
                        {m.rd.legList.toSession(name)} <span aria-hidden="true">→</span>
                      </Link>
                    </p>
                  </>
                )
              }
            }
            return (
              <RdAccordion
                key={s.sessionId}
                id={`lb-${s.sessionId}`}
                level={3}
                count={hit ? `${m.votesLeg.hits(hit.size)} ${m.votesLeg.of(s.businesses)}` : m.rd.legList.count(s.businesses)}
                title={name}
                open={open}
                onToggle={() => setOpenSec((x) => ({ ...x, [s.sessionId]: !open }))}
              >
                {body}
              </RdAccordion>
            )
          })}
          {filtering && visible.length < newestFirst.length && <p className="ls-hidden">{m.votesLeg.hidden(newestFirst.length - visible.length)}</p>}
        </div>
      </PageSection>
    </main>
  )
}

// Legislatur ohne Datei beider Räte: eigene Seite mit noindex
export function LegBusinessesMissing({ legislature }: { legislature: string }) {
  const { lang, m } = useI18n()
  usePageHead({ lang, path: `leg${legislature}/businesses/`, title: [m.rd.biz.crumb, m.brand].join(' · '), description: m.rd.legList.missing, noindex: true })
  return (
    <main className="page wrap" id="main">
      <Breadcrumbs items={[{ label: m.rd.biz.crumb }]} />
      <p className="state">{m.rd.legList.missing}</p>
    </main>
  )
}
