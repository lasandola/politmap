import { Suspense, lazy, useEffect, useMemo, useState } from 'react'
import { loadCouncilIndex } from './data/load'
import type { ScopeIndex } from './data/types'
import { I18nContext, catalogs, pick } from './i18n'
import { EmbedMissing } from './layout/Embed'
import { EmbedContext } from './layout/embedSlot'
import { ErrorBoundary } from './layout/ErrorBoundary'
import { Footer } from './layout/Footer'
import { Header } from './layout/Header'
import { LiveRegion } from './layout/LiveRegion'
import { PageWait } from './layout/PageWait'
import { StandCapsule } from './layout/StandCapsule'
import { StandSlotContext, lastStand } from './layout/standSlot'
import { useBrandBox } from './lib/useBrandBox'
import { trackPage } from './lib/analytics'
import { embedAnchor, embedFlag, embedSupported, recordFlag } from './lib/embed'
import { latestDownload } from './lib/combined'
import { isBusinessKey } from './lib/keyVote'
import { orReload } from './lib/reload'
import { type CouncilSlug, navigate, parseRoute, preferredLang, reportPath, sectionPath, sessionBusinessesPath, sessionId, sessionPagePath, splitSessionId, useLocationPath } from './lib/route'
import { zurichDay } from './lib/schedule'
import { sessionTitle } from './lib/sessions'
import { isRunning } from './lib/stories'
import { type Load, useAggregate, useBusiness, useLegislatureBoth, useReport, useReportHead, useSessionBoth, useStand, useStories, useVoteBusiness } from './lib/useReport'
import { voteLabel } from './lib/votes'
import { BusinessMissing, BusinessPage } from './pages/BusinessPage'
import { BusinessesMissing, BusinessesPage } from './pages/BusinessesPage'
import { LegBusinessesMissing, LegBusinessesPage } from './pages/LegBusinessesPage'
import { HomePage } from './pages/HomePage'
import { LegislatureBothMissing, LegislatureBothPage } from './pages/LegislatureBothPage'
import { PageLinksContext } from './pages/doc/links'
import { ReportPage } from './pages/ReportPage'
import { SessionMissing, SessionPage } from './pages/SessionPage'
import { StoriesMissing, StoriesPage } from './pages/StoriesPage'
import { stackPageTitle } from './viz/stories/helpers'
import { VotePage } from './pages/VotePage'
import { VotesPage } from './pages/VotesPage'
import type { IndexedSession } from './lib/sessions'
import { ErrorState } from './layout/States'

// Begleitseiten mit Texten in drei Sprachen erst bei Bedarf laden
const MethodPage = lazy(() => orReload(import('./pages/MethodPage')).then((x) => ({ default: x.MethodPage })))
const DataPage = lazy(() => orReload(import('./pages/DataPage')).then((x) => ({ default: x.DataPage })))
const AboutPage = lazy(() => orReload(import('./pages/AboutPage')).then((x) => ({ default: x.AboutPage })))
const StrategyPage = lazy(() => orReload(import('./pages/StrategyPage')).then((x) => ({ default: x.StrategyPage })))
const PrivacyPage = lazy(() => orReload(import('./pages/PrivacyPage')).then((x) => ({ default: x.PrivacyPage })))
const LegislaturePage = lazy(() => orReload(import('./pages/LegislaturePage')).then((x) => ({ default: x.LegislaturePage })))
const GroupPage = lazy(() => orReload(import('./pages/GroupPage')).then((x) => ({ default: x.GroupPage })))
const VotesLegPage = lazy(() => orReload(import('./pages/VotesLegPage')).then((x) => ({ default: x.VotesLegPage })))
const WorkshopPage = lazy(() => orReload(import('./pages/WorkshopPage')).then((x) => ({ default: x.WorkshopPage })))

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
  // Einbettung eines Abschnitts (?embed=<Anker>, lib/embed.ts): ohne Kopf und Fuss, nur der Abschnitt.
  // Die Adresse ändert sich in einer Einbettung nicht (alle Links öffnen ein neues Fenster).
  const [embed] = useState(() => embedAnchor(location.search))
  const [embedNoindex] = useState(() => embedFlag(location.search))
  // Aufnahme-Ansicht der Session-Stories (?aufnahme=1): nur die Bühnen, ohne Kopf und Fuss
  const [recording] = useState(() => recordFlag(location.search))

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
    (route.page === 'report' || route.page === 'group' || route.page === 'workshop' || (route.page === 'votes' && legScope)) && sessionRoute
      ? legScope
        ? `${sessionRoute.council}-${legScope}`
        : legOfSession != null
          ? `${sessionRoute.council}-leg${legOfSession}`
          : null
      : null
  // Abstimmungsliste einer Legislatur ohne Sessionen in diesem Rat: nicht gefunden (wie andere unbekannte Adressen)
  const legVotesMissing =
    route.page === 'votes' && !!legScope && index.state === 'ready' && !index.data.some((s) => splitSessionId(s.id).council === route.council && s.legislature === Number(legScope.slice(3)))
  const aggregate = useAggregate(legId)
  const agg = aggregate?.state === 'ready' ? aggregate.data : null
  // Begleitseiten (Methode, Daten, Über uns, Strategie) und Startseite: Quelle und Abruf im Fuss aus der neusten Bilanz
  // des Nationalrats; die Startseite zeigt ihre Zahlen auch.
  const docSection = route.page === 'later' && route.section !== 'votes' ? route.section : null
  const report = useReport(reportId)
  // Startseite und Begleitseiten brauchen nur den Kopf (Sitze, Sätze, Quelle), nicht die Abstimmungen
  const nrHead = useReportHead(!reportId && (docSection || isHome || route.page === 'business') ? (latestNr?.id ?? null) : null)
  const srHead = useReportHead(!reportId && (docSection || isHome || route.page === 'business') ? (latestSr?.id ?? null) : null)
  // Datenstand der neusten Sessionen beider Räte: Begleitseiten und Geschäftsseite
  const newestHeads = [nrHead, srHead].flatMap((h) => (h?.state === 'ready' && h.data ? [h.data] : []))
  // Bis dahin steht auf den Begleitseiten der zuletzt gezeigte Stand, nach einem Fehler keiner
  const headsLoading = index.state === 'loading' || nrHead?.state === 'loading' || srHead?.state === 'loading'
  // Statusleiste im Kopf (layout/Header.tsx): Ziel der Kapsel Datenstand (layout/StandCapsule.tsx)
  const [standSlot, setStandSlot] = useState<HTMLElement | null>(null)
  useBrandBox()
  // Session beider Räte und Geschäft über Räte und Sessionen (11.12.2026)
  const both = useSessionBoth(route.page === 'session' || route.page === 'businesses' ? route.sessionId : null)
  const business = useBusiness(route.page === 'business' ? route.businessId : null)
  // Legislatur beider Räte (12.12.2026)
  const legBoth = useLegislatureBoth(route.page === 'legislatureBoth' || route.page === 'legBusinesses' ? route.legislature : null)
  const legBothData = legBoth?.state === 'ready' ? legBoth.data : null
  // Seite eines Stapels der Session-Stories (12.12.2026)
  const storiesLoad = useStories(route.page === 'stories' ? route.sessionId : null)
  const storiesData = storiesLoad?.state === 'ready' ? storiesLoad.data : null
  // Sessiontitel für die Brotkrumen und den Titel eines fehlenden Stapels, aus dem Index
  const storiesSession = route.page === 'stories' && index.state === 'ready' ? index.data.find((s) => splitSessionId(s.id).scope === route.sessionId) : undefined
  const storiesSessionName = storiesSession ? sessionTitle(storiesSession, lang, m) : null

  const bothData = both?.state === 'ready' ? both.data : null
  const businessData = business?.state === 'ready' ? business.data : null

  // Adresse ohne Sprache: Startseite in der bevorzugten Sprache
  useEffect(() => {
    if (route.page === 'home' && route.lang === null) navigate(`${import.meta.env.BASE_URL}${preferredLang()}/`, true)
  }, [route])

  const data = report?.state === 'ready' ? report.data : null
  const voteId = route.page === 'vote' ? route.voteId : null
  // Stand heute (lib/stand.ts): Datei der Session für die Abstimmungsliste, Schale des Geschäfts für die Seite einer
  // Gesamt- oder Schlussabstimmung oder eines Vorstosses. Die Seite wartet darauf, damit nichts nachträglich
  // hineinspringt; fehlt es, scheitert das Laden oder dauert es zu lange (lib/inTime.ts), erscheint sie ohne.
  const standLoad = useStand(route.page === 'votes' && reportId ? route.scope : null, !!data)
  const voteShown = data && voteId ? data.votes.find((x) => x.id === voteId) : undefined
  const voteBusiness = useVoteBusiness(!embed && voteShown?.businessId != null && isBusinessKey(voteShown) ? String(voteShown.businessId) : null)
  // Titel der Seite, einmal gebildet: document.title und, als Prop, og:title der Seiten ohne eigene
  // Titelbildung (Ratsseite, Legislatur, Abstimmungen, Abstimmung, Werkstatt, Fraktion; usePageHead)

  // Tag in Zürich für den Titel eines Stapels (läuft die Session noch?), bewusst einmal beim Öffnen
  // der App wie in StoriesPage: Über Mitternacht offen, gilt der neue Tag erst nach dem Neuladen
  const [today] = useState(() => zurichDay(new Date()))
  const pageTitle = ((): string => {
    if (docSection) return [m.nav[docSection], m.brand].join(' · ')
    if (isHome) return [m.brand, m.home.title].join(' · ')
    if (route.page === 'session') {
      const missing = both?.state === 'ready' && !bothData
      return [bothData ? sessionTitle(bothData, lang, m) : missing ? m.sessionPage.missingTitle : null, m.brand].filter(Boolean).join(' · ')
    }
    // Geschäfte der Session beider Räte
    if (route.page === 'businesses') return [bothData ? m.rd.list.title(sessionTitle(bothData, lang, m)) : m.rd.biz.crumb, m.brand].join(' · ')
    if (route.page === 'stories') {
      return storiesData
        ? stackPageTitle(storiesData, storiesData.stacks.find((x) => x.id === route.stack), !isRunning(storiesData, today), lang, m)
        : [m.stories.title, storiesSessionName, m.brand].filter(Boolean).join(' · ')
    }
    if (route.page === 'legislatureBoth') {
      const missing = legBoth?.state === 'ready' && !legBothData
      return [legBothData ? pick(legBothData.title, lang).trim() || m.scope.legislatureN(legBothData.legislature) : missing ? m.legBoth.missingTitle : null, m.brand]
        .filter(Boolean)
        .join(' · ')
    }
    // Geschäfte der Legislatur beider Räte
    if (route.page === 'legBusinesses') {
      const missing = legBoth?.state === 'ready' && !legBothData
      const legTitle = legBothData ? pick(legBothData.title, lang).trim() || m.scope.legislatureN(legBothData.legislature) : null
      return [legTitle ? m.rd.legList.title(legTitle) : missing ? m.rd.biz.crumb : null, m.brand].filter(Boolean).join(' · ')
    }
    if (route.page === 'business') {
      const b = businessData?.business
      const missing = business?.state === 'ready' && !businessData
      return [b ? `${b.number ?? businessData.businessId} ${pick(b.title, lang).trim()}` : missing ? m.businessPage.missingTitle : null, m.brand].filter(Boolean).join(' · ')
    }
    // Abstimmungsliste der Legislatur (12.12.2026): Titel ohne Daten, Rat und Legislatur aus der Adresse
    if (legVotesMissing) return m.brand
    if (legScope && route.page === 'votes') {
      return [m.nav.votes, m.council[route.council === 'nr' ? 'NR' : 'SR'], m.scope.legislatureN(Number(legScope.slice(3))), m.brand].join(' · ')
    }
    // Fraktionsseite: die Fraktion vorn, dann Rat und Zeitraum
    if (route.page === 'group') {
      const src = data ?? agg
      const g = src?.groups.find((x) => x.code.toLowerCase() === route.group)
      const period = data ? sessionTitle(data, lang, m) : agg ? m.scope.legislatureN(agg.legislature ?? 0) : null
      return [g ? m.crumbs.group(pick(g.abbr, lang)) : null, src ? m.council[src.council] : null, period, m.brand].filter(Boolean).join(' · ')
    }
    if (legScope && agg && (route.page === 'report' || route.page === 'workshop')) {
      return [...(route.page === 'workshop' ? [m.workshop.title] : []), m.council[agg.council], m.scope.legislatureN(agg.legislature ?? 0), m.brand].join(' · ')
    }
    const parts = data ? [m.council[data.council], sessionTitle(data, lang, m)] : []
    if (data && route.page === 'votes') parts.unshift(m.nav.votes)
    if (data && route.page === 'workshop') parts.unshift(m.workshop.title)
    const v = data && voteId ? data.votes.find((x) => x.id === voteId) : undefined
    if (v) parts.unshift(voteLabel(v, m.voteType[v.voteType]))
    return [...parts, m.brand].join(' · ')
  })()
  useEffect(() => {
    document.documentElement.lang = m.locale
    document.title = pageTitle
  }, [m.locale, pageTitle])

  // Besuchszählung (nur mit Matomo-Werten beim Bau): ein Aufruf pro Seite, sobald der Titel
  // feststeht, also nach dem Laden der Session. Die Adresse ohne Sprache leitet nur weiter.
  const titleReady =
    !(reportId && (!report || report.state === 'loading')) &&
    !(legScope && (!aggregate || aggregate.state === 'loading')) &&
    both?.state !== 'loading' &&
    business?.state !== 'loading' &&
    legBoth?.state !== 'loading' &&
    storiesLoad?.state !== 'loading'
  useEffect(() => {
    if (titleReady && !(route.page === 'home' && route.lang === null)) trackPage(path, document.title)
  }, [path, route, titleReady])

  const council: CouncilSlug | undefined = sessionRoute ? sessionRoute.council : route.page === 'later' ? route.council : undefined
  const scope = sessionRoute ? sessionRoute.scope : route.page === 'later' ? route.scope : undefined
  const latest = latestNr ? splitSessionId(latestNr.id) : null
  // Zuletzt angesehene Session, nur im Speicher der Seite (kein Browser-Speicher, Supervision AX1)
  const [lastSession, setLastSession] = useState<{ council: CouncilSlug; scope: string } | null>(null)
  if (council && scope && (lastSession?.council !== council || lastSession.scope !== scope)) setLastSession({ council, scope })
  // Navigation auf jeder Seite gleich (7.12.2026): «Bilanz» führt zur Session beider Räte der
  // neusten Session aus den Indexen beider Räte (11.12.2026). «Abstimmungen» führt ohne eigene
  // Session (Methode, Daten, Über uns, Startseite) zur zuletzt angesehenen Session, sonst zur
  // neusten Session des Nationalrats.
  // Auf einer Legislaturseite gibt es keine Liste: dann die neuste Session dieses Rats.
  const latestOf = (c: CouncilSlug) => {
    const s = c === 'nr' ? latestNr : latestSr
    return s ? splitSessionId(s.id) : null
  }
  const toSession = (t: { council: CouncilSlug; scope: string } | null) => (!t ? latest : /^\d{4}$/.test(t.scope) ? t : (latestOf(t.council) ?? latest))
  const navTarget = toSession(council && scope ? { council, scope } : lastSession)
  const newest = index.state === 'ready' ? index.data.at(-1) : undefined
  const newestScope = newest ? splitSessionId(newest.id).scope : null
  // Ziel von «Bilanz» und a.home-cta: die Session-Seite nur, wenn ihre Datei
  // session-<id>.json da ist (dieselbe Anfrage wie die Seite, danach im Speicher); sonst die
  // Ratsseite der neusten Session, Nationalrat vor Ständerat. Beide Ziele zeigen .kpis mit Ziffern.
  const newestBoth = useSessionBoth(newestScope)
  const newestCouncil: CouncilSlug | null =
    newestScope && index.state === 'ready'
      ? index.data.some((s) => s.id === sessionId('nr', newestScope))
        ? 'nr'
        : index.data.some((s) => s.id === sessionId('sr', newestScope))
          ? 'sr'
          : null
      : null
  const newestFallback = newestScope && newestCouncil ? reportPath(lang, newestCouncil, newestScope) : `${import.meta.env.BASE_URL}${lang}/`
  const newestMissing = newestBoth?.state === 'error' || (newestBoth?.state === 'ready' && !newestBoth.data)
  const reportHref = !newestScope ? `${import.meta.env.BASE_URL}${lang}/` : newestMissing ? newestFallback : sessionPagePath(lang, newestScope)
  const votesHref = navTarget ? sectionPath(lang, 'votes', navTarget.council, navTarget.scope) : `${import.meta.env.BASE_URL}${lang}/`
  const sessions = index.state === 'ready' ? index.data : null
  const links = {
    method: sectionPath(lang, 'method'),
    data: sectionPath(lang, 'data'),
    about: sectionPath(lang, 'about'),
    strategy: sectionPath(lang, 'strategy'),
    privacy: sectionPath(lang, 'privacy'),
    report: reportHref,
  }
  // Geschäfte: Geschäftsliste der Session und Seite eines Geschäfts
  const onBusinesses = route.page === 'business' || route.page === 'businesses' || route.page === 'legBusinesses'
  const active = onBusinesses
    ? 'businesses'
    : isHome
      ? 'home'
      : route.page === 'session' || route.page === 'stories' || route.page === 'legislatureBoth' || route.page === 'report' || route.page === 'workshop' || route.page === 'group'
        ? 'report'
        : route.page === 'votes' || route.page === 'vote'
          ? 'votes'
          : route.page === 'later'
            ? route.section
            : null
  const businessesHref = newestScope ? sessionBusinessesPath(lang, newestScope) : `${import.meta.env.BASE_URL}${lang}/`

  // Quelle im Fuss der Seiten beider Räte: Abruf des Rats mit dem jüngsten Stand bzw. des Berichts,
  // aus dem die Angaben zum Geschäft stammen
  const bothFetched = bothData ? latestDownload(bothData) : null
  const bothSource = bothData ? Object.values(bothData.source).find((x) => x.downloadedAt === bothFetched) : undefined
  const storiesFetched = storiesData ? latestDownload(storiesData) : null
  const storiesSource = storiesData ? Object.values(storiesData.source).find((x) => x.downloadedAt === storiesFetched) : undefined
  const legBothFetched = legBothData ? latestDownload(legBothData) : null
  const legBothSource = legBothData ? Object.values(legBothData.source).find((x) => x.downloadedAt === legBothFetched) : undefined
  const businessStation = businessData?.stations.filter((x) => x.report === businessData.source.report).at(-1)
  const businessSource = businessData && businessStation ? { name: businessData.source.name, downloadedAt: businessStation.downloadedAt } : undefined

  // Seiten ohne usePageHead (Startseite, Begleitseiten): noindex für Adressen mit ?embed= selbst setzen
  const embedOk = !!embed && embedSupported(route.page, embed) && !(route.page === 'report' && legScope)
  const ownHead = route.page === 'home' || route.page === 'later' || route.page === 'notFound' || (!!embed && !embedOk)
  useEffect(() => {
    document.documentElement.classList.toggle('emb', !!embed)
    if (!embedNoindex || !ownHead || document.head.querySelector('meta[name="robots"]')) return
    const robots = document.createElement('meta')
    robots.name = 'robots'
    robots.content = 'noindex'
    document.head.appendChild(robots)
    return () => robots.remove()
  }, [embed, embedNoindex, ownHead])

  let body: React.ReactNode
  if (embed && !embedOk) body = <EmbedMissing />
  else if (route.page === 'notFound' || legVotesMissing) body = <h1 className="wrap state-title">{m.state.notFound}</h1>
  else if (docSection === 'method') body = <MethodPage sessions={sessions} failed={index.state === 'error'} />
  else if (docSection === 'data') body = <DataPage sessions={sessions} failed={index.state === 'error'} />
  else if (docSection === 'about') body = <AboutPage />
  else if (docSection === 'strategy') body = <StrategyPage />
  else if (docSection === 'privacy') body = <PrivacyPage />
  else if (route.page === 'later') body = <p className="state wrap">{m.state.later}</p>
  else if (isHome)
    body = (
      <HomePage
        nr={nrHead}
        sr={srHead}
        failed={index.state === 'error'}
        empty={index.state === 'ready' && !latestNr && !latestSr}
        reportHref={reportHref}
        newestTitle={newest ? sessionTitle(newest, lang, m) : null}
        storiesScope={newestScope}
        latest={{ nr: latestNr ? splitSessionId(latestNr.id) : null, sr: latestSr ? splitSessionId(latestSr.id) : null }}
      />
    )
  else if (route.page === 'home') body = <PageWait text={m.state.loading} />
  else if (route.page === 'session')
    body =
      !both || both.state === 'loading' ? (
        <PageWait text={m.sessionPage.loading} />
      ) : both.state === 'error' ? (
        <ErrorState wrap />
      ) : both.data ? (
        <SessionPage key={both.data.id} session={both.data} sessions={index.state === 'ready' ? index.data : []} />
      ) : (
        <SessionMissing
          key={route.sessionId}
          sessionId={route.sessionId}
          councils={(['nr', 'sr'] as const).filter((c) => sessions?.some((s) => s.id === sessionId(c, route.sessionId)))}
        />
      )
  else if (route.page === 'businesses')
    body =
      !both || both.state === 'loading' ? (
        <PageWait text={m.rd.list.loading} />
      ) : both.state === 'error' ? (
        <ErrorState wrap />
      ) : both.data ? (
        <BusinessesPage key={both.data.id} session={both.data} sessions={index.state === 'ready' ? index.data : []} />
      ) : (
        <BusinessesMissing key={route.sessionId} sessionId={route.sessionId} />
      )
  else if (route.page === 'stories')
    body =
      !storiesLoad || storiesLoad.state === 'loading' ? (
        <PageWait text={m.stories.page.loading} />
      ) : storiesLoad.state === 'error' ? (
        <ErrorState wrap />
      ) : storiesLoad.data ? (
        // Vorgerendert und in der Sitemap nur die Stapel der neusten Session (web/seo.ts); ältere ohne Index
        <StoriesPage key={`${route.sessionId}-${route.stack}`} stories={storiesLoad.data} stackId={route.stack} noindex={!!newestScope && newestScope !== route.sessionId} />
      ) : (
        <StoriesMissing key={route.sessionId} sessionId={route.sessionId} stackId={route.stack} sessionName={storiesSessionName} />
      )
  else if (route.page === 'legislatureBoth')
    body =
      !legBoth || legBoth.state === 'loading' ? (
        <PageWait text={m.legBoth.loading} />
      ) : legBoth.state === 'error' ? (
        <ErrorState wrap />
      ) : legBoth.data ? (
        <LegislatureBothPage key={legBoth.data.id} data={legBoth.data} sessions={index.state === 'ready' ? index.data : []} />
      ) : (
        <LegislatureBothMissing
          key={route.legislature}
          legislature={route.legislature}
          councils={(['nr', 'sr'] as const).filter((c) => sessions?.some((s) => s.id.startsWith(`${c}-`) && s.legislature === Number(route.legislature)))}
        />
      )
  else if (route.page === 'legBusinesses')
    body =
      !legBoth || legBoth.state === 'loading' ? (
        <PageWait text={m.rd.legList.loading} />
      ) : legBoth.state === 'error' ? (
        <ErrorState wrap />
      ) : legBoth.data ? (
        <LegBusinessesPage key={legBoth.data.id} data={legBoth.data} sessions={index.state === 'ready' ? index.data : []} />
      ) : (
        <LegBusinessesMissing key={route.legislature} legislature={route.legislature} />
      )
  else if (route.page === 'business')
    body =
      !business || business.state === 'loading' ? (
        <PageWait text={m.businessPage.loading} />
      ) : business.state === 'error' ? (
        <ErrorState wrap />
      ) : business.data ? (
        <BusinessPage key={business.data.businessId} item={business.data} standHeads={newestHeads} />
      ) : (
        <BusinessMissing key={route.businessId} businessId={route.businessId} />
      )
  else if (route.page === 'report' && legScope)
    body =
      aggregate?.state === 'ready' ? (
        <LegislaturePage key={aggregate.data.id} report={aggregate.data} council={route.council} scope={legScope} sessions={index.state === 'ready' ? index.data : []} title={pageTitle} />
      ) : aggregate?.state === 'error' ? (
        <ErrorState wrap />
      ) : (
        <PageWait text={m.legislature.loading} />
      )
  else if (route.page === 'workshop' && legScope)
    // Werkstatt der Legislatur (Teaser der Legislaturseite, Tafel IALegislatur)
    body =
      aggregate?.state === 'ready' ? (
        <WorkshopPage key={aggregate.data.id} report={aggregate.data} title={pageTitle} sessions={index.state === 'ready' ? index.data : []} />
      ) : aggregate?.state === 'error' ? (
        <ErrorState wrap />
      ) : (
        <PageWait text={m.legislature.loading} />
      )
  else if (route.page === 'group' && (legScope || reportId))
    body =
      aggregate?.state === 'error' || report?.state === 'error' ? (
        <ErrorState wrap />
      ) : aggregate?.state === 'ready' && (legScope || report?.state === 'ready') ? (
        <GroupPage
          report={aggregate.data}
          session={report?.state === 'ready' ? report.data : null}
          council={route.council}
          scope={route.scope}
          code={route.group}
          sessions={index.state === 'ready' ? index.data : []}
          title={pageTitle}
        />
      ) : (
        <PageWait text={m.legislature.loading} />
      )
  else if (route.page === 'votes' && legScope)
    // Alle Abstimmungen der Legislatur, nach Session gegliedert (12.12.2026)
    body =
      index.state === 'ready' ? (
        <VotesLegPage key={`${route.council}-${legScope}`} council={route.council} scope={legScope} sessions={index.data} title={pageTitle} />
      ) : index.state === 'error' ? (
        <ErrorState wrap />
      ) : (
        <PageWait text={m.state.loading} />
      )
  else if (!reportId) body = <p className="state wrap">{m.state.later}</p>
  else if (!report || report.state === 'loading' || standLoad?.state === 'loading' || voteBusiness?.state === 'loading') body = <PageWait text={m.state.loading} />
  else if (report.state === 'error') body = <ErrorState wrap />
  else if (route.page === 'votes') body = (
      <VotesPage key={report.data.id} report={report.data} stand={standLoad?.state === 'ready' ? standLoad.data : null} council={route.council} scope={route.scope} sessions={index.state === 'ready' ? index.data : []} title={pageTitle} />
    )
  else if (route.page === 'vote')
    body = <VotePage key={`${report.data.id}-${route.voteId}`} report={report.data} council={route.council} scope={route.scope} voteId={route.voteId} across={voteBusiness?.state === 'ready' ? voteBusiness.data : null} title={pageTitle} />
  else if (route.page === 'workshop') body = <WorkshopPage key={report.data.id} report={report.data} title={pageTitle} sessions={index.state === 'ready' ? index.data : []} />
  else body = <ReportPage key={report.data.id} report={report.data} sessions={index.state === 'ready' ? index.data : []} title={pageTitle} />

  const record = recording && route.page === 'stories'
  return (
    <I18nContext.Provider value={{ lang, m }}>
      <EmbedContext.Provider value={embed}>
      <StandSlotContext.Provider value={standSlot}>
      <PageLinksContext.Provider value={links}>
        {!embed && !record && <Header path={path} homeHref={`${import.meta.env.BASE_URL}${lang}/`} reportHref={reportHref} votesHref={votesHref} businessesHref={businessesHref} active={active} standSlot={setStandSlot} />}
        {/* Begleitseiten: Datenstand der neusten Sessionen beider Räte */}
        {docSection && !embed && (
          <StandCapsule heads={newestHeads.length || !headsLoading ? newestHeads : lastStand()} />
        )}
        {/* Mindestens so hoch wie das Fenster: Die Fusszeile steht beim Laden unter dem Rand und springt nicht (CLS) */}
        <div className="app-body">
          <ErrorBoundary path={path}>
            <Suspense fallback={<PageWait text={m.state.loading} stand={!docSection} />}>{body}</Suspense>
          </ErrorBoundary>
        </div>
        <LiveRegion />
        {!embed && !record && <Footer source={legScope ? agg?.source : (data?.source ?? bothSource ?? storiesSource ?? legBothSource ?? businessSource ?? (nrHead?.state === 'ready' ? nrHead.data.source : undefined))} />}
      </PageLinksContext.Provider>
      </StandSlotContext.Provider>
      </EmbedContext.Provider>
    </I18nContext.Provider>
  )
}
