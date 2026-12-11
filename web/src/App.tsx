import { Suspense, lazy, useEffect, useMemo, useState } from 'react'
import { loadCouncilIndex } from './data/load'
import type { ScopeIndex } from './data/types'
import { I18nContext, catalogs } from './i18n'
import { Footer } from './layout/Footer'
import { Header } from './layout/Header'
import { ScopePanel } from './layout/ScopePanel'
import { trackPage } from './lib/analytics'
import { type CouncilSlug, navigate, parseRoute, preferredLang, reportPath, sectionPath, sessionId, splitSessionId, useLocationPath } from './lib/route'
import { sessionTitle } from './lib/sessions'
import { type Load, useAggregate, useReport, useReportHead } from './lib/useReport'
import { HomePage } from './pages/HomePage'
import { PageLinksContext } from './pages/doc/links'
import { ReportPage } from './pages/ReportPage'
import { VotePage } from './pages/VotePage'
import { VotesPage } from './pages/VotesPage'
import type { IndexedSession } from './viz/Timeline'

// Begleitseiten mit Texten in drei Sprachen erst bei Bedarf laden
const MethodPage = lazy(() => import('./pages/MethodPage').then((x) => ({ default: x.MethodPage })))
const DataPage = lazy(() => import('./pages/DataPage').then((x) => ({ default: x.DataPage })))
const AboutPage = lazy(() => import('./pages/AboutPage').then((x) => ({ default: x.AboutPage })))
const StrategyPage = lazy(() => import('./pages/StrategyPage').then((x) => ({ default: x.StrategyPage })))
const LegislaturePage = lazy(() => import('./pages/LegislaturePage').then((x) => ({ default: x.LegislaturePage })))
const GroupPage = lazy(() => import('./pages/GroupPage').then((x) => ({ default: x.GroupPage })))
const WorkshopPage = lazy(() => import('./pages/WorkshopPage').then((x) => ({ default: x.WorkshopPage })))

function useIndexes(): Load<IndexedSession[]> {
  const [res, setRes] = useState<Load<IndexedSession[]>>({ state: 'loading' })
  useEffect(() => {
    Promise.all([loadCouncilIndex('nr'), loadCouncilIndex('sr')])
      .then((idx) => {
        const sessions = idx
          .filter((x): x is ScopeIndex => x !== null)
          .flatMap((x) => x.legislatures.flatMap((l) => l.sessions))
          .sort((a, b) => a.start.localeCompare(b.start))
        setRes({ state: 'ready', data: sessions })
      })
      .catch(() => setRes({ state: 'error' }))
  }, [])
  return res
}

export default function App() {
  const path = useLocationPath()
  const route = useMemo(() => parseRoute(path), [path])
  const lang = route.lang ?? 'de'
  const m = catalogs[lang]
  const index = useIndexes()

  const latestNr = index.state === 'ready' ? (index.data.filter((s) => s.id.startsWith('nr-')).at(-1) ?? index.data.at(-1)) : undefined
  const latestSr = index.state === 'ready' ? index.data.filter((s) => s.id.startsWith('sr-')).at(-1) : undefined
  const isHome = route.page === 'home' && route.lang !== null
  const sessionRoute =
    route.page === 'report' || route.page === 'votes' || route.page === 'vote' || route.page === 'workshop' || route.page === 'group' ? route : null
  const reportId = sessionRoute && /^\d{4}$/.test(sessionRoute.scope) ? sessionId(sessionRoute.council, sessionRoute.scope) : null
  // Legislatur (Vision PR 4): Bilanz /nr/leg52/ und Fraktionsseiten; bei einer Session deren Legislatur
  const legScope = sessionRoute && /^leg\d{2}$/.test(sessionRoute.scope) ? sessionRoute.scope : null
  const legOfSession =
    route.page === 'group' && reportId && index.state === 'ready' ? index.data.find((s) => s.id === reportId)?.legislature : undefined
  const legId =
    (route.page === 'report' || route.page === 'group') && sessionRoute
      ? legScope
        ? `${sessionRoute.council}-${legScope}`
        : legOfSession != null
          ? `${sessionRoute.council}-leg${legOfSession}`
          : null
      : null
  const aggregate = useAggregate(legId)
  const agg = aggregate?.state === 'ready' ? aggregate.data : null
  // Begleitseiten (Methode, Daten, Über uns, Strategie) und Startseite: Quelle und Abruf im Fuss aus der neusten Bilanz
  // des Nationalrats; die Startseite zeigt ihre Zahlen auch.
  const docSection = route.page === 'later' && route.section !== 'votes' ? route.section : null
  const report = useReport(reportId)
  // Startseite und Begleitseiten brauchen nur den Kopf (Sitze, Sätze, Quelle), nicht die Abstimmungen
  const nrHead = useReportHead(!reportId && (docSection || isHome) ? (latestNr?.id ?? null) : null)
  const srHead = useReportHead(isHome ? (latestSr?.id ?? null) : null)

  // Adresse ohne Sprache: Startseite in der bevorzugten Sprache
  useEffect(() => {
    if (route.page === 'home' && route.lang === null) navigate(`${import.meta.env.BASE_URL}${preferredLang()}/`, true)
  }, [route])

  const data = report?.state === 'ready' ? report.data : null
  const voteId = route.page === 'vote' ? route.voteId : null
  useEffect(() => {
    document.documentElement.lang = m.locale
    if (docSection) {
      document.title = [m.nav[docSection], m.brand].join(' · ')
      return
    }
    if (isHome) {
      document.title = [m.brand, m.home.title].join(' · ')
      return
    }
    if (legScope && agg && route.page === 'report') {
      document.title = [m.council[agg.council], m.scope.legislatureN(agg.legislature ?? 0), m.brand].join(' · ')
      return
    }
    const parts = data ? [m.council[data.council], sessionTitle(data, lang, m)] : []
    if (data && route.page === 'votes') parts.unshift(m.nav.votes)
    if (data && route.page === 'workshop') parts.unshift(m.workshop.title)
    const v = data && voteId ? data.votes.find((x) => x.id === voteId) : undefined
    if (v) parts.unshift(`${v.business.number} ${m.voteType[v.voteType]}`)
    document.title = [...parts, m.brand].join(' · ')
  }, [m, lang, data, route.page, voteId, docSection, isHome, legScope, agg])

  // Besuchszählung (nur mit Matomo-Werten beim Bau): ein Aufruf pro Seite, sobald der Titel
  // feststeht, also nach dem Laden der Session. Die Adresse ohne Sprache leitet nur weiter.
  const titleReady = !(reportId && (!report || report.state === 'loading')) && !(legScope && (!aggregate || aggregate.state === 'loading'))
  useEffect(() => {
    if (titleReady && !(route.page === 'home' && route.lang === null)) trackPage(path, document.title)
  }, [path, route, titleReady])

  const council: CouncilSlug | undefined = sessionRoute ? sessionRoute.council : route.page === 'later' ? route.council : undefined
  const scope = sessionRoute ? sessionRoute.scope : route.page === 'later' ? route.scope : undefined
  const latest = latestNr ? splitSessionId(latestNr.id) : null
  // Zuletzt angesehene Session, nur im Speicher der Seite (kein Browser-Speicher, Supervision AX1)
  const [lastSession, setLastSession] = useState<{ council: CouncilSlug; scope: string } | null>(null)
  if (council && scope && (lastSession?.council !== council || lastSession.scope !== scope)) setLastSession({ council, scope })
  // Navigation auf jeder Seite gleich (7.12.2026): ohne eigene Session (Methode, Daten,
  // Über uns, Startseite) führen Bilanz und Abstimmungen zur zuletzt angesehenen Session, sonst
  // zur neusten Session des Nationalrats.
  const navTarget = council && scope ? { council, scope } : (lastSession ?? latest)
  const reportHref = navTarget ? reportPath(lang, navTarget.council, navTarget.scope) : `${import.meta.env.BASE_URL}${lang}/`
  const votesHref = navTarget ? sectionPath(lang, 'votes', navTarget.council, navTarget.scope) : `${import.meta.env.BASE_URL}${lang}/`
  const sessions = index.state === 'ready' ? index.data : null
  const links = {
    method: sectionPath(lang, 'method'),
    data: sectionPath(lang, 'data'),
    about: sectionPath(lang, 'about'),
    strategy: sectionPath(lang, 'strategy'),
    report: reportHref,
  }
  const active = route.page === 'report' || route.page === 'workshop' || route.page === 'group' ? 'report' : route.page === 'votes' || route.page === 'vote' ? 'votes' : route.page === 'later' ? route.section : null

  let body: React.ReactNode
  if (route.page === 'notFound') body = <p className="state wrap">{m.state.notFound}</p>
  else if (docSection === 'method') body = <MethodPage sessions={sessions} failed={index.state === 'error'} />
  else if (docSection === 'data') body = <DataPage sessions={sessions} failed={index.state === 'error'} />
  else if (docSection === 'about') body = <AboutPage />
  else if (docSection === 'strategy') body = <StrategyPage />
  else if (route.page === 'later') body = <p className="state wrap">{m.state.later}</p>
  else if (isHome)
    body = (
      <HomePage
        nr={nrHead}
        sr={srHead}
        failed={index.state === 'error'}
        empty={index.state === 'ready' && !latestNr && !latestSr}
        reportHref={reportHref}
        latest={{ nr: latestNr ? splitSessionId(latestNr.id) : null, sr: latestSr ? splitSessionId(latestSr.id) : null }}
      />
    )
  else if (route.page === 'home') body = <p className="state wrap" aria-busy="true">{m.state.loading}</p>
  else if (route.page === 'report' && legScope)
    body =
      aggregate?.state === 'ready' ? (
        <LegislaturePage key={aggregate.data.id} report={aggregate.data} council={route.council} scope={legScope} sessions={index.state === 'ready' ? index.data : []} />
      ) : aggregate?.state === 'error' ? (
        <p className="state wrap">{m.state.error}</p>
      ) : (
        <p className="state wrap" aria-busy="true">{m.legislature.loading}</p>
      )
  else if (route.page === 'group' && (legScope || reportId))
    body =
      aggregate?.state === 'error' || report?.state === 'error' ? (
        <p className="state wrap">{m.state.error}</p>
      ) : aggregate?.state === 'ready' && (legScope || report?.state === 'ready') ? (
        <GroupPage
          report={aggregate.data}
          session={report?.state === 'ready' ? report.data : null}
          council={route.council}
          scope={route.scope}
          code={route.group}
          sessions={index.state === 'ready' ? index.data : []}
        />
      ) : (
        <p className="state wrap" aria-busy="true">{m.legislature.loading}</p>
      )
  else if (!reportId) body = <p className="state wrap">{m.state.later}</p>
  else if (!report || report.state === 'loading') body = <p className="state wrap" aria-busy="true">{m.state.loading}</p>
  else if (report.state === 'error') body = <p className="state wrap">{m.state.error}</p>
  else if (route.page === 'votes') body = (
      <VotesPage key={report.data.id} report={report.data} council={route.council} scope={route.scope} sessions={index.state === 'ready' ? index.data : []} />
    )
  else if (route.page === 'vote')
    body = <VotePage key={`${report.data.id}-${route.voteId}`} report={report.data} council={route.council} scope={route.scope} voteId={route.voteId} />
  else if (route.page === 'workshop') body = <WorkshopPage key={report.data.id} report={report.data} />
  else body = <ReportPage key={report.data.id} report={report.data} />

  return (
    <I18nContext.Provider value={{ lang, m }}>
      <PageLinksContext.Provider value={links}>
        <Header path={path} homeHref={`${import.meta.env.BASE_URL}${lang}/`} reportHref={reportHref} votesHref={votesHref} active={active} />
        {(route.page === 'report' || route.page === 'workshop') &&
          (index.state === 'ready' ? (
            <ScopePanel sessions={index.data} council={route.council} scope={route.scope} report={data} page={route.page} />
          ) : (
            // Platz des Auswahlbands, bis der Index da ist (CLS)
            index.state === 'loading' && <div className="scope scope-wait" aria-hidden="true" />
          ))}
        {/* Mindestens so hoch wie das Fenster: Die Fusszeile steht beim Laden unter dem Rand und springt nicht (CLS) */}
        <div className="app-body">
          <Suspense fallback={<p className="state wrap" aria-busy="true">{m.state.loading}</p>}>{body}</Suspense>
        </div>
        <Footer source={legScope ? agg?.source : (data?.source ?? (nrHead?.state === 'ready' ? nrHead.data.source : undefined))} />
      </PageLinksContext.Provider>
    </I18nContext.Provider>
  )
}
