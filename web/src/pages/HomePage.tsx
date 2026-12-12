import { useEffect, useMemo, useState } from 'react'
import type { ScopeIndex, SessionHead } from '../data/types'
import { formatMonthYear, pct, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { displayOrderOf, orderedGroups } from '../lib/groups'
import { type IntroCouncil, introData, introHall, introPatterns } from '../lib/intro'
import { headlineCoverage } from '../lib/compat'
import { heroItems, heroLead } from '../lib/hub'
import { type CouncilSlug, legislaturePagePath, sectionPath, workshopPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import type { Load } from '../lib/useReport'
import { IntroStory } from '../viz/IntroStory'
import { FraktionFigure, Nugget } from '../viz/Nugget'
import { type HemiSlide, PatternHemicycle } from '../viz/PatternHemicycle'
import { PatternTrend } from '../viz/PatternTrend'

type Latest = { council: CouncilSlug; scope: string } | null

interface Props {
  nr: Load<SessionHead> | null
  sr: Load<SessionHead> | null
  failed: boolean
  empty: boolean
  reportHref: string // Session beider Räte der neusten Session (Ziel von «Bilanz» und a.home-cta)
  newestTitle: string | null
  latest: { nr: Latest; sr: Latest }
}

type Legislature = ScopeIndex['legislatures'][number]
type CouncilKey = 'NR' | 'SR'

// Langfristige Aussagen eines Rats: Legislatur der neusten Session aus dem Index des Rats
// (index-<rat>.json, aus dem Legislaturexport kopiert), Sitze aus dem Kopf der neusten Session
interface CouncilHub {
  council: CouncilKey
  leg: Legislature
  counted: number
  patterns: NonNullable<Legislature['patterns']>
  report: SessionHead
  minVotes: number
}

function hubOf(council: CouncilKey, index: ScopeIndex | null | undefined, latestId: string | null, report: SessionHead | null): CouncilHub | null {
  const leg = index?.legislatures.find((l) => l.sessions.some((s) => s.id === latestId)) ?? index?.legislatures.at(-1)
  const patterns = leg?.patterns
  if (!index || !leg || !report || !patterns?.items.length || !leg.counted) return null
  return { council, leg, counted: leg.counted, patterns, report, minVotes: index.minVotes ?? report.minVotes }
}

// Startseite als Hub (A54, 11.12.2026; Tafeln IAHub, IAHubSR, IAHubMobil): langfristige Aussagen über
// die Legislatur, für Erstbesuch und Wiederkehrende, beide Räte gleichwertig. Hero wie bisher auf der
// Sandstein-Fläche: die Frage, ein Satz mit dem Anteil der gezeigten Muster des Rats im Halbrund, der
// Session-Teaser (a.home-cta, zur Session beider Räte) und das Halbrund, das über je zwei Muster pro
// Rat läuft, Nationalrat vor Ständerat, mit Knopf zum Anhalten. Darunter die häufigsten Mehrheiten der
// Legislatur mit Schalter zwischen den Räten und dem Häppchen «Fraktion», dann die Grundsätze. Aussagen
// zur einzelnen Session und Themen stehen nur auf der Session-Seite; der Sitzrechner in der Werkstatt.
// Die Seite zählt nichts nach. Ohne Muster im Index (ältere Daten) zeigt der Hero die Kernzahl der
// neusten Session.
export function HomePage({ nr, sr, failed, empty, reportHref, newestTitle, latest }: Props) {
  const { lang, m } = useI18n()
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrReport = nr?.state === 'ready' ? nr.data : null
  const srReport = sr?.state === 'ready' ? sr.data : null
  const latestNrId = latest.nr ? `nr-${latest.nr.scope}` : null
  const latestSrId = latest.sr ? `sr-${latest.sr.scope}` : null
  const hubs = useMemo(
    () => [hubOf('NR', nrIndex, latestNrId, nrReport), hubOf('SR', srIndex, latestSrId, srReport)].filter((x) => x !== null),
    [nrIndex, srIndex, latestNrId, latestSrId, nrReport, srReport],
  )

  // Hero: je Rat die zwei Muster der Schlagzeile der Legislatur; der Satz folgt dem Rat im Halbrund
  const slides = useMemo<HemiSlide[]>(
    () =>
      hubs.flatMap((h) =>
        heroItems(h.patterns.items, h.leg.headline).map((item, i) => ({
          council: h.council,
          seatsFrom: h.report,
          item,
          n: i + 1,
          seatsNote: m.home.hemi.seatsAsOf(m.council[h.council], sessionTitle(h.report, lang, m)),
        })),
      ),
    [hubs, lang, m],
  )
  const [heroAt, setHeroAt] = useState(0)
  const heroCouncil = slides[Math.min(heroAt, slides.length - 1)]?.council ?? 'NR'
  const heroHub = hubs.find((h) => h.council === heroCouncil) ?? hubs[0]
  const lead = heroHub ? heroLead(heroHub.patterns.items, heroHub.leg.headline, headlineCoverage(heroHub.leg.headline)) : null

  let state: string | null = null
  if (failed) state = m.state.error
  else if (empty) state = m.state.empty
  // Gegen Springen beim Laden (CLS): Bis Indexe und Köpfe beider Räte da sind, hält der Hero den
  // Platz des Halbrunds frei, und der Inhalt darunter erscheint erst danach in einem Zug.
  const settled = (l: Load<SessionHead> | null) => !l || l.state !== 'loading'
  const loading = !state && (nrIndex === undefined || srIndex === undefined || !settled(nr) || !settled(sr))

  // Intro für den ersten Besuch in sieben Tafeln (A61): Sitze aus dem Kopf der neusten Session je Rat,
  // Mehrheiten aus dem Rats-Index. Erst wenn beide Indexe geladen sind (oder fehlen), damit die Zahl
  // der Tafeln während der Anzeige gleich bleibt. Erscheint einmal von selbst, danach über den Knopf im Hero.
  const intro = useMemo(() => {
    if (!nrReport || !srReport || nrIndex === undefined || srIndex === undefined) return null
    const council = (report: SessionHead, key: CouncilKey): IntroCouncil | null => {
      const hall = introHall(report, lang)
      if (!hall) return null
      const hub = hubs.find((h) => h.council === key)
      const patterns = hub ? introPatterns(hub.patterns.items) : null
      return {
        hall,
        glyphGroups: orderedGroups(report),
        title: sessionTitle(report, lang, m),
        lastDay: report.lastSittingDay ?? report.sittingDays.at(-1) ?? null,
        source: report.source.name,
        leg: hub && patterns ? { number: hub.leg.number, counted: hub.counted, provisional: hub.leg.status === 'provisional', patterns } : null,
      }
    }
    return introData(council(nrReport, 'NR'), council(srReport, 'SR'))
  }, [nrReport, srReport, nrIndex, srIndex, hubs, lang, m])
  const calcLinks = (['nr', 'sr'] as const).flatMap((c) => {
    const l = latest[c]
    return l ? [{ council: (c === 'nr' ? 'NR' : 'SR') as CouncilKey, href: `${workshopPath(lang, l.council, l.scope)}#calculator` }] : []
  })
  // Offen ist das Intro nach Wahl der Besuchenden, sonst von selbst beim ersten Besuch, sobald die
  // Tafeln bereit sind. Gemerkt wird der erste Besuch erst, wenn das Intro wirklich aufgeht.
  const [introChoice, setIntroOpen] = useState<boolean | null>(null)
  const [introAuto] = useState(introWanted)
  const introOpen = introChoice ?? (introAuto && intro !== null)
  useEffect(() => {
    if (introOpen && introChoice === null) markIntroSeen()
  }, [introOpen, introChoice])
  const seatsNote = m.intro.seatsAsOf([...new Set([nrReport, srReport].flatMap((r) => (r ? [sessionTitle(r, lang, m)] : [])))].join(', '))

  // Häppchen «Fraktion» (9.12.2026, Ort seit A54 bei den Mustern): Sitze der jüngsten Session je Rat.
  // Fehlt ein Rat, zeigt es nur den vorhandenen.
  const nuggetHalls = useMemo(
    () => [nrReport, srReport].flatMap((r) => (r ? [introHall(r, lang)] : [])).filter((h) => h !== null),
    [nrReport, srReport, lang],
  )
  const orderFrom = nrReport ?? srReport
  const nuggetOrder = orderFrom ? displayOrderOf(orderFrom) : []

  // Schalter der Muster darunter, unabhängig vom Hero; ohne Wahl der erste vorhandene Rat
  const [picked, setPicked] = useState<CouncilKey>('NR')
  const shown = hubs.find((h) => h.council === picked) ?? hubs[0]

  return (
    <main className="page home" id="main">
      <section className="home-hero" aria-labelledby="home-h">
        <div className={`wrap home-hero-grid${slides.length || loading ? '' : ' no-visual'}`}>
          <h1 id="home-h">{m.home.title}</h1>
          {/* Klasse kpis: die Überwachung prüft, ob die Startseite Zahlen zeigt */}
          <div className="kpis home-kpis" role="group" aria-label={m.home.title}>
            {state ? (
              <p className="state">{state}</p>
            ) : lead && heroHub ? (
              lead.share != null || lead.k === 1 ? (
                <p className="home-lead">
                  <span className="home-lead-value num">{lead.share != null ? pct(lead.share) : m.bilanz.of(lead.counts[0], heroHub.counted)}</span>{' '}
                  <span className="home-lead-text">{m.home.lead[heroHub.council](lead.k, formatMonthYear(heroHub.leg.from, m))}</span>
                </p>
              ) : (
                // Ohne Anteil aus dem Export (ältere Daten, unter minVotes): je Muster die eigene Anzahl, keine Summe
                <p className="home-lead">
                  <span className="home-lead-value num">{lead.counts[0]}</span>{' '}
                  <span className="home-lead-text">{m.home.leadCountsText[heroHub.council](heroHub.counted, formatMonthYear(heroHub.leg.from, m), lead.counts[1])}</span>
                </p>
              )
            ) : nrReport ? (
              <LatestKpis report={nrReport} />
            ) : nr?.state === 'error' ? (
              <p className="state">{m.state.error}</p>
            ) : (
              <p className="state home-lead-wait" aria-busy="true">
                {m.state.loading}
              </p>
            )}
          </div>
          <p className="home-actions">
            {/* Klasse home-cta: die Überwachung folgt diesem Link zur Bilanz (Deploy PR 78), nicht umbenennen.
                Ziel seit 11.12.2026 die Session beider Räte der neusten Session (dort ebenfalls .kpis) */}
            <Link className="home-cta" href={reportHref}>
              {newestTitle ? m.home.toSession(newestTitle) : m.home.toReport}{'\u00a0→'}
            </Link>
            {intro && (
              <button type="button" className="home-intro" onClick={() => setIntroOpen(true)}>
                {m.intro.open}
              </button>
            )}
          </p>
          {slides.length > 0 ? (
            <PatternHemicycle slides={slides} onSlide={setHeroAt} />
          ) : (
            loading && <div className="phemi phemi-wait" aria-hidden="true" />
          )}
        </div>
      </section>
      {introOpen && intro && <IntroStory data={intro} goHref={reportHref} calcLinks={calcLinks} onClose={() => setIntroOpen(false)} />}

      {!state && !loading && (
        <div className="wrap home-body">
          {shown?.leg.perSession && (
            <HubPatterns hub={shown} councils={hubs.map((h) => h.council)} onPick={setPicked}>
              {nuggetHalls.length > 0 && (
                <Nugget id="fraktion" figure={() => <FraktionFigure halls={nuggetHalls} order={nuggetOrder} seatsNote={seatsNote} />} />
              )}
            </HubPatterns>
          )}

          <section className="home-principles" aria-labelledby="home-principles-h">
            <h2 id="home-principles-h" className="visually-hidden">
              {m.home.principlesTitle}
            </h2>
            {/* Karten aus den Inhaltsdateien (content/seiten/home.json): Anzahl und Reihenfolge legt die Redaktion fest.
                Die Karte «data» bekommt die Links auf Methode und Daten. */}
            {m.home.principles.map((p) => (
              <div key={p.id} className="home-principle">
                <h3>{p.title}</h3>
                <p>
                  {p.text}
                  {p.id === 'data' && (
                    <>
                      {' '}
                      <Link href={sectionPath(lang, 'method')}>{m.nav.method}</Link> · <Link href={sectionPath(lang, 'data')}>{m.nav.data}</Link>
                    </>
                  )}
                </p>
              </div>
            ))}
          </section>
        </div>
      )}
    </main>
  )
}

// Die häufigsten Mehrheiten der Legislatur eines Rats: Titel mit Beginn der Legislatur, Schalter
// zwischen den Räten (Knöpfe mit aria-pressed, der Inhalt darunter wechselt an Ort), Satz zur
// Abdeckung, Häppchen, Karten mit Verlauf pro Session und Hinweis zu den Balken
function HubPatterns({ hub, councils, onPick, children }: { hub: CouncilHub; councils: CouncilKey[]; onPick: (c: CouncilKey) => void; children: React.ReactNode }) {
  const { lang, m } = useI18n()
  const { leg, patterns, counted } = hub
  const perSession = leg.perSession ?? []
  const k = patterns.items.length
  const since = formatMonthYear(leg.from, m)
  const id = perSession.at(-1)?.sessionId
  const last = leg.sessions.find((x) => x.id === id)
  const neutral = (patterns.other.maxCount ?? 0) >= (patterns.items.at(-1)?.count ?? 0)
  return (
    <section id="patterns" className="module home-patterns" aria-labelledby="home-patterns-h">
      <div className="module-head">
        <h2 id="home-patterns-h">{neutral ? m.home.patternsTitleNeutral(k, since) : m.home.patternsTitle(k, since)}</h2>
        {councils.length > 1 && (
          <div className="segmented home-council-pick" role="group" aria-label={m.scope.council}>
            {councils.map((c) => (
              <button key={c} type="button" aria-pressed={c === hub.council} onClick={() => onPick(c)}>
                {m.council[c]}
              </button>
            ))}
          </div>
        )}
        {patterns.coverage.share != null && <p className="module-sub">{m.home.patternsSub(pct(patterns.coverage.share), counted, since, k)}</p>}
      </div>
      {children}
      <PatternTrend key={hub.council} groups={orderedGroups(hub.report)} items={patterns.items} perSession={perSession} sessions={leg.sessions} counted={counted} />
      <p className="note">
        {m.home.barsNote(perSession.length, hub.minVotes, last ? sessionTitle(last, lang, m) : '', perSession.at(-1)?.status === 'provisional')}{' '}
        {m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}
      </p>
      {/* Absprung auf die Legislatur beider Räte (Sar, Leinwand IAHub, 12.12.2026) */}
      <p className="home-patterns-more">
        <Link className="sx-cta" href={legislaturePagePath(lang, leg.number)}>
          {m.home.toLegislature(leg.number)}{'\u00a0→'}
        </Link>
      </p>
    </section>
  )
}

// Von selbst nur beim ersten Besuch, nicht in Einbettungen (?theme=, ?embed=, iframe) und nicht für
// automatisierte Browser (Vorrendern, Überwachung). Gemerkt im Browser, kein Cookie.
const INTRO_KEY = 'politmap.intro'

function introWanted(): boolean {
  try {
    const q = new URLSearchParams(location.search)
    if (q.has('theme') || q.has('embed') || window.self !== window.top || navigator.webdriver) return false
    return !localStorage.getItem(INTRO_KEY)
  } catch {
    return false
  }
}

function markIntroSeen() {
  try {
    localStorage.setItem(INTRO_KEY, 'seen')
  } catch {
    // ohne Speicher erscheint das Intro beim nächsten Besuch wieder von selbst
  }
}

function HeroKpi({ value, label }: { value: string; label: string }) {
  return (
    <div className="home-kpi">
      <span className="home-kpi-value num">{value}</span>
      <span className="home-kpi-label">{label}</span>
    </div>
  )
}

// Rückfall ohne Muster im Index: Kernzahl und gezählte Abstimmungen der neusten Session
function LatestKpis({ report }: { report: SessionHead }) {
  const { lang, m } = useI18n()
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const title = sessionTitle(report, lang, m)
  const counted = report.totals.counted
  return (
    <>
      <HeroKpi
        value={cross?.share != null && !report.belowMinimum ? pct(cross.share) : m.bilanz.of(cross?.count ?? 0, counted)}
        label={m.home.latestCross(title)}
      />
      <HeroKpi value={String(counted)} label={m.home.latestCounted(title)} />
    </>
  )
}
