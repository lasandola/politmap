import { useEffect, useMemo, useRef, useState } from 'react'
import type { ScopeIndex, SessionHead } from '../data/types'
import { formatMonthYear, pct, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { displayOrderOf, orderedGroups } from '../lib/groups'
import { introData, introHall } from '../lib/intro'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, reportPath, sectionPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useHeadline } from '../lib/useHeadline'
import type { Load } from '../lib/useReport'
import { IntroStory } from '../viz/IntroStory'
import { MajorityCalculator } from '../viz/MajorityCalculator'
import { FraktionFigure, MajorityFigure, Nugget, RaeteFigure } from '../viz/Nugget'
import { PatternHemicycle } from '../viz/PatternHemicycle'
import { PatternTrend } from '../viz/PatternTrend'
import { ScaleBand } from '../viz/ScaleBand'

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

// Startseite nach der neuen Vision (Vision PR 3, 7.12.2026): Hero auf der Sandstein-Fläche mit
// wenig Text (7.12.2026, 19:57): die Frage «Wer mit wem?», ein Satz mit dem Anteil der vier
// Muster, der Weg zur Bilanz und das Halbrund, in dem die Sitze von Muster zu Muster umkippen;
// darunter die Muster der Legislatur mit Balken pro Session, die neusten Sessionen beider
// Räte, der Sitzrechner und drei Grundsätze. Muster und Verlauf stammen aus dem Index des Rats
// (index-<rat>.json, aus dem Legislaturexport kopiert), Sitze und Sätze der Sessionen aus deren
// Export. Die Seite zählt nichts nach. Ohne Muster im Index (ältere Daten) zeigt der Hero die
// Kernzahl der neusten Session.
export function HomePage({ nr, sr, failed, empty, reportHref, newestTitle, latest }: Props) {
  const { lang, m } = useI18n()
  const nrIndex = useCouncilIndex('nr')
  const nrReport = nr?.state === 'ready' ? nr.data : null
  const latestNrId = latest.nr ? `nr-${latest.nr.scope}` : null
  const leg: Legislature | undefined =
    nrIndex?.legislatures.find((l) => l.sessions.some((s) => s.id === latestNrId)) ?? nrIndex?.legislatures.at(-1)
  const legPatterns = leg?.patterns && leg.patterns.items.length && leg.counted ? leg.patterns : null
  const k = legPatterns?.items.length ?? 0
  const since = leg ? formatMonthYear(leg.from, m) : ''
  // Titel der jüngsten Session im Verlauf (dunkler Balken)
  const lastTitle = (l: Legislature) => {
    const id = l.perSession?.at(-1)?.sessionId
    const s = l.sessions.find((x) => x.id === id)
    return s ? sessionTitle(s, lang, m) : ''
  }
  const nrHref = latest.nr ? reportPath(lang, latest.nr.council, latest.nr.scope) : reportHref
  const visual = legPatterns && nrReport && leg ? { report: nrReport, items: legPatterns.items } : null

  const councils = [
    { key: 'nr' as const, load: nr, latest: latest.nr },
    { key: 'sr' as const, load: sr, latest: latest.sr },
  ].filter((c) => c.latest)
  const ready = councils.flatMap((c) => (c.load?.state === 'ready' ? [{ ...c, report: c.load.data }] : []))

  let state: string | null = null
  if (failed) state = m.state.error
  else if (empty) state = m.state.empty
  // Gegen Springen beim Laden (CLS): Bis Index und Köpfe beider Räte da sind, hält der Hero den
  // Platz des Halbrunds frei, und der Inhalt darunter erscheint erst danach in einem Zug.
  const settled = (l: Load<SessionHead> | null) => !l || l.state !== 'loading'
  const loading = !state && (nrIndex === undefined || !settled(nr) || !settled(sr))

  // Intro für den ersten Besuch (8.12.2026): Sitze der jüngsten Session beider Räte,
  // Beispiele aus den Mustern der Legislatur. Erscheint einmal von selbst, danach über den Knopf im Hero.
  const srIndex = useCouncilIndex('sr')
  const srReport = sr?.state === 'ready' ? sr.data : null
  const latestSrId = latest.sr ? `sr-${latest.sr.scope}` : null
  const srLeg = srIndex?.legislatures.find((l) => l.sessions.some((s) => s.id === latestSrId)) ?? srIndex?.legislatures.at(-1)
  const nrItems = leg?.patterns?.items
  const srItems = srLeg?.patterns?.items
  const intro =
    nrReport && srReport && nrIndex !== undefined && srIndex !== undefined
      ? introData(introHall(nrReport, nrItems, lang), introHall(srReport, srItems, lang))
      : null
  const [introOpen, setIntroOpen] = useState(false)
  const autoOpened = useRef(false)
  useEffect(() => {
    if (!intro || autoOpened.current) return
    autoOpened.current = true
    if (introWanted()) setIntroOpen(true)
  }, [intro])
  const seatsNote = m.intro.seatsAsOf([...new Set([nrReport, srReport].flatMap((r) => (r ? [sessionTitle(r, lang, m)] : [])))].join(', '))

  // Häppchen «Kurz erklärt» (9.12.2026): Sitze der jüngsten Session je Rat, je Abschnitt höchstens
  // eines. Fehlt ein Rat, zeigt «Fraktion» nur den vorhandenen, «Räte» entfällt.
  const nuggetHalls = useMemo(
    () => [nrReport, srReport].flatMap((r) => (r ? [introHall(r, null, lang)] : [])).filter((h) => h !== null),
    [nrReport, srReport, lang],
  )
  const orderFrom = nrReport ?? srReport
  const nuggetOrder = orderFrom ? displayOrderOf(orderFrom) : []
  const raete = nrReport && srReport ? { nr: nrReport.councilSeats.total, sr: srReport.councilSeats.total } : null

  return (
    <main className="page home" id="main">
      <section className="home-hero" aria-labelledby="home-h">
        <div className={`wrap home-hero-grid${visual || loading ? '' : ' no-visual'}`}>
          <h1 id="home-h">{m.home.title}</h1>
          {/* Klasse kpis: die Überwachung prüft, ob die Startseite Zahlen zeigt */}
          <div className="kpis home-kpis" role="group" aria-label={m.home.title}>
            {state ? (
              <p className="state">{state}</p>
            ) : legPatterns && leg?.counted ? (
              <p className="home-lead">
                <span className="home-lead-value num">
                  {legPatterns.coverage.share != null ? pct(legPatterns.coverage.share) : m.bilanz.of(legPatterns.coverage.count, leg.counted)}
                </span>{' '}
                <span className="home-lead-text">{m.home.lead.NR(k, since)}</span>
              </p>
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
              {newestTitle ? m.home.toSession(newestTitle) : m.home.toReport} →
            </Link>
            {intro && (
              <button type="button" className="home-intro" onClick={() => setIntroOpen(true)}>
                {m.intro.open}
              </button>
            )}
          </p>
          {visual ? (
            <PatternHemicycle seatsFrom={visual.report} items={visual.items} seatsNote={m.home.hemi.seatsAsOf(m.council[visual.report.council], sessionTitle(visual.report, lang, m))} />
          ) : (
            loading && <div className="phemi phemi-wait" aria-hidden="true" />
          )}
        </div>
      </section>
      {introOpen && intro && <IntroStory data={intro} seatsNote={seatsNote} onClose={() => setIntroOpen(false)} />}

      {!state && !loading && (
        <div className="wrap home-body">
          {legPatterns && nrReport && leg?.perSession && leg.counted && (
            <section id="patterns" className="module home-patterns" aria-labelledby="home-patterns-h">
              <div className="module-head">
                <h2 id="home-patterns-h">
                  {(legPatterns.other.maxCount ?? 0) >= (legPatterns.items.at(-1)?.count ?? 0) ? m.home.patternsTitleNeutral.NR(k) : m.home.patternsTitle.NR(k)}
                </h2>
                {legPatterns.coverage.share != null && (
                  <p className="module-sub">{m.home.patternsSub(pct(legPatterns.coverage.share), leg.counted, since, k)}</p>
                )}
              </div>
              {nuggetHalls.length > 0 && (
                <Nugget id="fraktion" figure={() => <FraktionFigure halls={nuggetHalls} order={nuggetOrder} seatsNote={seatsNote} />} />
              )}
              <PatternTrend
                groups={orderedGroups(nrReport)}
                items={legPatterns.items}
                perSession={leg.perSession}
                sessions={leg.sessions}
                counted={leg.counted}
              />
              <p className="note">
                {m.home.barsNote(
                  leg.perSession.length,
                  nrIndex?.minVotes ?? nrReport.minVotes,
                  lastTitle(leg),
                  leg.perSession.at(-1)?.status === 'provisional',
                )}{' '}
                {m.bilanz.coverageNote(legPatterns.other.count, legPatterns.other.combinations)}
              </p>
            </section>
          )}

          <section className="module home-latest" aria-labelledby="home-latest-h">
            <h2 id="home-latest-h">{m.home.latestTitle}</h2>
            {raete && <Nugget id="raete" figure={() => <RaeteFigure nr={raete.nr} sr={raete.sr} seatsNote={seatsNote} />} />}
            <div className="home-latest-grid">
              {councils.map(({ key, load, latest: at }) => (
                <LatestCard key={key} load={load} href={at ? reportPath(lang, at.council, at.scope) : reportHref} />
              ))}
            </div>
          </section>

          <section className="module home-seats" aria-labelledby="home-seats-h">
            <div className="module-head">
              <h2 id="home-seats-h">{m.home.seatsTitle}</h2>
              <p className="module-sub">{m.home.seatsIntro}</p>
              {latest.nr && (
                <p className="home-guide-link">
                  <Link href={`${nrHref}#guide`}>{m.home.toGuide} →</Link>
                </p>
              )}
            </div>
            {nrReport && <Nugget id="mehrheit" figure={() => <MajorityFigure total={nrReport.councilSeats.total} />} />}
            <div className="home-seats-grid">
              {ready.map(({ key, report }) => (
                <div key={key} className="home-council">
                  <div className="home-council-head">
                    <h3>{m.council[report.council]}</h3>
                    <p className="module-sub">{m.home.seatsAsOf(sessionTitle(report, lang, m))}</p>
                  </div>
                  <MajorityCalculator report={report} withVotes={false} />
                </div>
              ))}
              {ready.length < councils.length && <p className="state">{councils.some((c) => c.load?.state === 'error') ? m.state.error : m.state.loading}</p>}
            </div>
            <p className="note">{m.home.seatsNote}</p>
          </section>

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

// Von selbst nur beim ersten Besuch, nicht in Einbettungen (?theme=, ?embed=, iframe) und nicht für
// automatisierte Browser (Vorrendern, Überwachung). Gemerkt im Browser, kein Cookie.
const INTRO_KEY = 'politmap.intro'

function introWanted(): boolean {
  try {
    const q = new URLSearchParams(location.search)
    if (q.has('theme') || q.has('embed') || window.self !== window.top || navigator.webdriver) return false
    if (localStorage.getItem(INTRO_KEY)) return false
    localStorage.setItem(INTRO_KEY, 'seen')
    return true
  } catch {
    return false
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

function LatestCard({ load, href }: { load: Load<SessionHead> | null; href: string }) {
  const { m } = useI18n()
  if (!load || load.state !== 'ready')
    return (
      <article className="home-latest-card">
        <p className="state">{load?.state === 'error' ? m.state.error : m.state.loading}</p>
      </article>
    )
  return <LatestCardBody report={load.data} href={href} />
}

// Neuste Session eines Rats: Schlagzeile wie in der Bilanz, Anteil lagerübergreifend mit Band
function LatestCardBody({ report, href }: { report: SessionHead; href: string }) {
  const { lang, m } = useI18n()
  const headline = useHeadline(report, patternsOf(report))
  const provisional = report.status === 'provisional'
  const kicker = [m.council[report.council], sessionTitle(report, lang, m)]
  if (provisional) kicker.push(m.status.provisional)
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const scale = report.crossCampScale ?? null
  const share = scale?.value ?? cross?.share ?? null
  const range = scale
    ? ` · ${m.scale.rangeNote(m.scale.range(pct(scale.min), pct(scale.max)), scale.basis === 'previous_legislature', provisional)}`
    : ''
  return (
    <article className="home-latest-card">
      <p className="kicker">{kicker.join(' · ')}</p>
      <p className="home-latest-headline">{headline}</p>
      {share != null && !report.belowMinimum ? (
        <div className="home-latest-cross">
          <ScaleBand value={share} scale={scale} />
          <span>
            {m.home.crossLine(pct(share))}
            {range}
          </span>
        </div>
      ) : (
        <p className="note">{m.minimum(report.totals.counted, report.minVotes)}</p>
      )}
      <Link className="home-latest-link" href={href}>
        {m.home.toReport} →
      </Link>
    </article>
  )
}
