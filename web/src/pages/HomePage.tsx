import { useEffect, useMemo, useState } from 'react'
import type { Group, GroupCode, MajoritySide, ScopeIndex, SessionHead } from '../data/types'
import { formatDay, formatMonthYear, listJoin, pct, pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { majoritySideOf } from '../lib/compat'
import { abbrs, displayOrderOf, orderedGroups } from '../lib/groups'
import { heroPattern, legPatternCount, sameSides, sideBar, sideGroups } from '../lib/hub'
import { type IntroCouncil, introData, introHall, introPatterns } from '../lib/intro'
import { type CouncilSlug, legislaturePagePath, reportPath, sectionPath, splitSessionId, workshopPath } from '../lib/route'
import { liveSessions } from '../lib/live'
import { isProvisional, sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { type Load, useLegislatureBoth, useStories } from '../lib/useReport'
import { IntroStory } from '../viz/IntroStory'
import { StoriesEntry } from '../viz/stories/StoriesEntry'
import { FraktionFigure, Nugget } from '../viz/Nugget'
import { type HemiSlide, PatternHemicycle } from '../viz/PatternHemicycle'
import { PatternGlyph } from '../viz/PatternGlyph'

type Latest = { council: CouncilSlug; scope: string } | null

interface Props {
  nr: Load<SessionHead> | null
  sr: Load<SessionHead> | null
  failed: boolean
  empty: boolean
  reportHref: string // Session beider Räte der neusten Session (Ziel von «Bilanz» und a.home-cta)
  newestTitle: string | null
  latest: { nr: Latest; sr: Latest }
  storiesScope: string | null // neuste Session: Session-Stories (stories-<id>.json), während und nach der Session
}

type Legislature = ScopeIndex['legislatures'][number]
type CouncilKey = 'NR' | 'SR'

// Legislatur der neusten Session eines Rats aus dem Index des Rats (index-<rat>.json)
function legOf(index: ScopeIndex | null | undefined, latestId: string | null): Legislature | null {
  return index?.legislatures.find((l) => l.sessions.some((s) => s.id === latestId)) ?? index?.legislatures.at(-1) ?? null
}

// Startseite als Wegweiser (Entscheid 12.12.2026, Karte «Wegweiser, Seiten mit Namen»; Tafeln
// StandStartWegweiser und StandStartWegweiserMobil): Die Startseite weist den Weg, die Bilanz wertet aus.
// Hero auf der Sandstein-Fläche: die Frage, ein Satz zum Rat im Halbrund, der Knopf zur Bilanz der
// neusten Session (a.home-cta, zur Session beider Räte) und das Halbrund mit je Rat dem häufigsten
// Muster der neusten Session (headline.first aus dem Kopf der Session), Nationalrat vor Ständerat. Kein
// Häppchen im Hero. Darunter «Welche Seite setzt sich durch?» seit Beginn der Legislatur je Rat
// (majoritySide aus dem Rats-Index, Regeln 0.13.0) mit dem Häppchen «Fraktion», dann drei Absprünge
// (Session, Legislatur, Abstimmungen) und die Grundsätze. Die häufigsten Mehrheiten mit Verlauf stehen
// auf der Legislatur beider Räte. Die Seite zählt nichts nach; ohne Muster im Kopf (ältere Daten) zeigt
// der Hero die Kernzahl der neusten Session, ohne majoritySide entfällt der Rat bzw. der Abschnitt.
export function HomePage({ nr, sr, failed, empty, reportHref, newestTitle, latest, storiesScope }: Props) {
  const { lang, m } = useI18n()
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrReport = nr?.state === 'ready' ? nr.data : null
  const srReport = sr?.state === 'ready' ? sr.data : null
  const nrLeg = useMemo(() => legOf(nrIndex, latest.nr ? `nr-${latest.nr.scope}` : null), [nrIndex, latest.nr])
  const srLeg = useMemo(() => legOf(srIndex, latest.sr ? `sr-${latest.sr.scope}` : null), [srIndex, latest.sr])

  // Hero: je Rat eine Folie mit dem häufigsten Muster der neusten Session; der Satz folgt dem Rat im Halbrund
  const heroes = useMemo(
    () =>
      ([
        ['NR', nrReport],
        ['SR', srReport],
      ] as const).flatMap(([council, report]) => {
        const hero = heroPattern(report)
        return report && hero ? [{ council, report, hero }] : []
      }),
    [nrReport, srReport],
  )
  const slides = useMemo<HemiSlide[]>(
    () =>
      heroes.map(({ council, report, hero }) => {
        const title = sessionTitle(report, lang, m)
        const day = isProvisional(report) ? report.lastSittingDay : undefined
        return {
          council,
          seatsFrom: report,
          item: hero.item,
          seatsNote: day ? m.home.hemi.until(m.council[council], title, formatDay(day, m)) : m.home.hemi.seatsAsOf(m.council[council], title),
        }
      }),
    [heroes, lang, m],
  )
  const [heroAt, setHeroAt] = useState(0)
  const heroNow = heroes[Math.min(heroAt, heroes.length - 1)]

  let state: string | null = null
  if (failed) state = m.state.error
  else if (empty) state = m.state.empty
  // Gegen Springen beim Laden (CLS): Bis Indexe und Köpfe beider Räte da sind, hält der Hero den
  // Platz des Halbrunds frei, und der Inhalt darunter erscheint erst danach in einem Zug.
  const settled = (l: Load<SessionHead> | null) => !l || l.state !== 'loading'
  const loading = !state && (nrIndex === undefined || srIndex === undefined || !settled(nr) || !settled(sr))

  // Intro für den ersten Besuch in sieben Tafeln (A61): Sitze aus dem Kopf der neusten Session je Rat,
  // Mehrheiten der Legislatur aus dem Rats-Index. Erst wenn beide Indexe geladen sind (oder fehlen), damit
  // die Zahl der Tafeln während der Anzeige gleich bleibt. Erscheint einmal von selbst, danach über den Knopf im Hero.
  const intro = useMemo(() => {
    if (!nrReport || !srReport || nrIndex === undefined || srIndex === undefined) return null
    const council = (report: SessionHead, leg: Legislature | null): IntroCouncil | null => {
      const hall = introHall(report, lang)
      if (!hall) return null
      const patterns = leg?.patterns?.items.length && leg.counted ? introPatterns(leg.patterns.items) : null
      return {
        hall,
        title: sessionTitle(report, lang, m),
        lastDay: report.lastSittingDay ?? report.sittingDays.at(-1) ?? null,
        source: report.source.name,
        leg: leg?.counted && patterns ? { number: leg.number, counted: leg.counted, provisional: leg.status === 'provisional', patterns } : null,
      }
    }
    return introData(council(nrReport, nrLeg), council(srReport, srLeg))
  }, [nrReport, srReport, nrIndex, srIndex, nrLeg, srLeg, lang, m])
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

  // Legislatur für Abschnitt und Absprung: die der neusten Session, Nationalrat vor Ständerat
  const leg = nrLeg ?? srLeg
  const legNumber = nrReport?.legislature ?? srReport?.legislature ?? leg?.number ?? null
  const legEvaluated = [nrLeg, srLeg].some((l) => l?.id && l.number === legNumber)
  // Ziel «Legislatur» wie bei reportHref (App.tsx): die Legislatur beider Räte nur, wenn ihre Datei
  // legislature-<n>.json da ist (dieselbe Anfrage wie die Seite, danach im Speicher); sonst die
  // Legislaturseite des Rats, Nationalrat vor Ständerat. Der Inhalt unter dem Hero wartet auf die
  // Antwort, damit Link und Text nicht nachträglich wechseln.
  const legBoth = useLegislatureBoth(legEvaluated && legNumber != null ? String(legNumber) : null)
  const legOne = nrLeg?.id && nrLeg.number === legNumber ? nrLeg : srLeg?.id && srLeg.number === legNumber ? srLeg : null
  const legOneId = legOne?.id ? splitSessionId(legOne.id) : null
  const legTarget: { href: string; council: CouncilKey | null; patterns: Legislature['patterns'][] } | null =
    !legEvaluated || legNumber == null || legBoth?.state === 'loading'
      ? null
      : legBoth?.state === 'ready' && legBoth.data
        ? { href: legislaturePagePath(lang, legNumber), council: null, patterns: [nrLeg?.patterns, srLeg?.patterns] }
        : legOne && legOneId
          ? { href: reportPath(lang, legOneId.council, legOneId.scope), council: legOneId.council === 'nr' ? 'NR' : 'SR', patterns: [legOne.patterns] }
          : null
  const legK = legPatternCount(legTarget?.patterns ?? [])
  const legCouncil = legTarget?.council ? m.council[legTarget.council] : null
  // Session-Stories der neusten Session (Tafel StoriesEinstieg): während der Session die Tage, danach
  // der Rückblick; ohne Datei (ältere Exporte) kein Einstieg. Der Inhalt unter dem Hero wartet auf die Antwort.
  const stories = useStories(storiesScope)
  const storiesData = stories?.state === 'ready' ? stories.data : null
  const bodyLoading = loading || legBoth?.state === 'loading' || stories?.state === 'loading'

  return (
    <main className="page home" id="main">
      <section className="home-hero" aria-labelledby="home-h">
        <div className={`wrap home-hero-grid${slides.length || loading ? '' : ' no-visual'}`}>
          <h1 id="home-h">{m.home.title}</h1>
          {/* Klasse kpis: die Überwachung prüft, ob die Startseite Zahlen zeigt. Ohne role und Namen: der
              Satz darin nennt Rat und Session selbst, der Name wäre sonst eine Wiederholung des h1 */}
          <div className="kpis home-kpis">
            {state ? (
              <p className="state">{state}</p>
            ) : heroNow ? (
              // Die Sätze aller Räte im selben Feld übereinander, nur der des Rats im Halbrund sichtbar: der
              // Hero ist so hoch wie der längste Satz und behält beim Ratswechsel seine Höhe
              <div className="home-lead-stack">
                {heroes.map((h) => (
                  <p key={h.council} className={`home-lead${h === heroNow ? '' : ' home-lead-ghost'}`} aria-hidden={h === heroNow ? undefined : true}>
                    {/* Anteil aus dem Export; unter minVotes (Anteil null) die exportierten Anzahlen «x von y» */}
                    <span className="home-lead-value num">{h.hero.share != null ? pct(h.hero.share) : m.bilanz.of(h.hero.count, h.hero.counted)}</span>{' '}
                    <span className="home-lead-text">
                      {m.home.heroLead(
                        h.hero.share != null,
                        m.council[h.council],
                        sessionTitle(h.report, lang, m),
                        isProvisional(h.report),
                        listJoin(abbrs(orderedGroups(h.report), h.hero.item.majority, lang), m),
                        h.hero.tied > 0 ? m.sessionPage.majTied(h.hero.tied) : null,
                      )}
                    </span>
                  </p>
                ))}
              </div>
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
              {newestTitle ? m.home.toSession(newestTitle) : m.home.toReport}
              {' →'}
            </Link>
            {intro && (
              <button type="button" className="home-intro" onClick={() => setIntroOpen(true)}>
                {m.intro.open}
              </button>
            )}
          </p>
          {slides.length > 0 ? <PatternHemicycle slides={slides} onSlide={setHeroAt} /> : loading && <div className="phemi phemi-wait" aria-hidden="true" />}
        </div>
      </section>
      {/* Hinweis «Session läuft» (Freigabe 12.12.2026, Tafeln StandStartLaufend und StandStartLaufendMobil):
          nur solange die neuste Session vorläufig ist. Erscheint zusammen mit dem Inhalt darunter, damit
          nichts nachträglich verschoben wird. Kein Häppchen im Band und keines direkt davor oder danach. */}
      {!state && !bodyLoading && <LiveBand nrReport={nrReport} srReport={srReport} href={reportHref} />}
      {/* Session-Stories direkt unter dem Hinweis (während der Session) bzw. unter dem Hero (Rückblick der
          letzten Session), vor dem ersten Abschnitt mit Häppchen («Fraktion» steht unter dessen Kopf) */}
      {!state && !bodyLoading && storiesData && (
        <div className="wrap home-stories">
          {/* Während der Session führt schon der Hinweis darüber zur Session-Übersicht: kein zweiter Link */}
          <StoriesEntry stories={storiesData} home more={liveSessions(nrReport, srReport).length === 0} />
        </div>
      )}
      {introOpen && intro && <IntroStory data={intro} calcLinks={calcLinks} onClose={() => setIntroOpen(false)} />}

      {!state && !bodyLoading && (
        <div className="wrap home-body">
          <HomeSides nrLeg={nrLeg} srLeg={srLeg} nrReport={nrReport} srReport={srReport} legHref={legTarget?.href ?? null} legCouncil={legCouncil} legK={legK} />

          <section className="module home-go-block" aria-labelledby="home-go-h">
            <div className="module-head">
              <h2 id="home-go-h">{m.home.goTitle}</h2>
            </div>
            <div className="home-go">
              {newestTitle && (
                <article className="home-card home-go-card">
                  <p className="home-go-kick">{m.home.goBoth}</p>
                  <h3>
                    <Link className="home-go-link" href={reportHref}>
                      {newestTitle}
                    </Link>
                  </h3>
                  <p className="home-go-text">{m.home.goSessionText}</p>
                  <span className="home-go-arrow">
                    {m.home.goSession}
                    {' →'}
                  </span>
                </article>
              )}
              {legTarget && legNumber != null && (
                <article className="home-card home-go-card">
                  <p className="home-go-kick">{legCouncil ? m.home.goOne(legCouncil) : m.home.goBoth}</p>
                  <h3>
                    <Link className="home-go-link" href={legTarget.href}>
                      {m.scope.legislatureN(legNumber)}
                    </Link>
                  </h3>
                  {leg && <p className="home-go-text">{m.home.goLegText(formatMonthYear(leg.from, m), legK.k, legK.neutral, legCouncil)}</p>}
                  <span className="home-go-arrow">
                    {m.home.goLeg}
                    {' →'}
                  </span>
                </article>
              )}
              <VotesCard nrReport={nrReport} srReport={srReport} latest={latest} />
            </div>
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

// Band unter dem Hero: je laufende Session ein Satz mit Session (fett), Woche und Ende, dazu der Stand
// der Auswertung; ein Link zur Session beider Räte (nicht a.home-cta, an dem hängt die Überwachung).
// Wahl der Räte und Sitzungstage in lib/live.ts.
function LiveBand({ nrReport, srReport, href }: { nrReport: SessionHead | null; srReport: SessionHead | null; href: string }) {
  const { lang, m } = useI18n()
  const live = liveSessions(nrReport, srReport)
  if (!live.length) return null
  // Datum ohne Umbruch zwischen Tag und Monat
  const day = (iso: string) => formatDay(iso, m).replace(/ /g, '\u00a0')
  return (
    <aside className="live-band" aria-label={m.home.live.aria}>
      <div className="wrap">
        <span className="live-dot" aria-hidden="true" />
        <p className="live-text">
          {live.map((l) => {
            const title = sessionTitle(l.head, lang, m)
            const until = l.until?.kind === 'one' ? m.home.live.until(day(l.until.day), l.until.n) : l.until ? m.home.live.untilEach(l.until.days.map((d) => ({ council: d.council, day: day(d.day) }))) : null
            return (
              <span key={l.head.id}>
                <strong>{l.council ? m.home.live.runningIn[l.council](title) : m.home.live.running(title)}</strong>{m.home.live.weekUntil(m.sessionPage.stateWeek(l.week, l.weeks), day(l.end))}
                {until && ` ${until}`}
              </span>
            )
          })}
        </p>
        <Link className="live-cta" href={href}>
          {m.home.live.cta}
          {' →'}
        </Link>
      </div>
    </aside>
  )
}

// Welche Seite setzt sich durch? Je Rat eine Karte aus majoritySide der Legislatur im Rats-Index: Balken
// (Breiten aus count / counted, nur Darstellung), je Seite Anteil, Musterzeichen und Fraktionen, darunter
// ausgeglichen. Seiten nur mit Fraktionsnamen aus dem Export, ohne Etikett und ohne Zentrum (A34). Namen
// und Zeichen aus dem Kopf der neusten Session des Rats. Fehlt das Feld bei beiden Räten, kein Abschnitt.
function HomeSides({
  nrLeg,
  srLeg,
  nrReport,
  srReport,
  legHref,
  legCouncil,
  legK,
}: {
  nrLeg: Legislature | null
  srLeg: Legislature | null
  nrReport: SessionHead | null
  srReport: SessionHead | null
  legHref: string | null
  legCouncil: string | null // Rückfall auf die Legislatur eines Rats
  legK: { k: number | null; neutral: boolean }
}) {
  const { lang, m } = useI18n()
  const cards = (
    [
      ['NR', nrLeg, nrReport],
      ['SR', srLeg, srReport],
    ] as const
  ).flatMap(([council, leg, report]) => {
    const side = majoritySideOf(leg?.majoritySide)
    return leg && side ? [{ council, leg, side, report }] : []
  })
  // Häppchen «Fraktion» (9.12.2026, seit dem Wegweiser in diesem Abschnitt): Sitze der neusten Session je Rat
  const halls = useMemo(() => [nrReport, srReport].flatMap((r) => (r ? [introHall(r, lang)] : [])).filter((h) => h !== null), [nrReport, srReport, lang])
  if (!cards.length) return null

  const orderFrom = nrReport ?? srReport
  const order = orderFrom ? displayOrderOf(orderFrom) : []
  const seatsNote = m.intro.seatsAsOf([...new Set([nrReport, srReport].flatMap((r) => (r ? [sessionTitle(r, lang, m)] : [])))].join(', '))
  // Namen aus den Köpfen beider Räte (Fraktionen und nicht ausgewertete Fraktionen mit Kürzel)
  const named: Pick<Group, 'code' | 'abbr'>[] = [nrReport, srReport].flatMap((r) => (r ? [...r.groups, ...r.excludedGroups.flatMap((g) => (g.abbr ? [{ code: g.code, abbr: g.abbr }] : []))] : []))
  const names = (codes: GroupCode[]) => listJoin(codes.map((c) => pick(named.find((g) => g.code === c)?.abbr, lang) || c), m)
  const sides = cards.map((c) => c.side)
  const since = formatMonthYear(cards[0].leg.from, m)
  return (
    <section className="module home-sides-block" aria-labelledby="home-sides-h">
      <div className="module-head">
        <h2 id="home-sides-h">{m.home.sidesTitle(since)}</h2>
        {/* Fraktionen im Untertitel nur bei gleichen Seiten in allen gezeigten Räten, sonst nur auf den Karten */}
        <p className="module-sub">
          {m.home.sidesSub(sameSides(sides) ? { left: names(sideGroups(sides, 'left', order)), right: names(sideGroups(sides, 'right', order)) } : null, cards.length > 1)}
        </p>
      </div>
      {halls.length > 0 && <Nugget id="fraktion" figure={() => <FraktionFigure halls={halls} order={order} seatsNote={seatsNote} />} />}
      <div className="home-sides">
        {cards.map(({ council, leg, side, report }) => (
          <SideCard key={council} council={council} since={formatMonthYear(leg.from, m)} side={side} groups={report ? orderedGroups(report) : null} names={names} />
        ))}
      </div>
      {legHref && (
        <p className="home-sides-more">
          <Link href={legHref}>
            {m.home.sidesToLeg(legK.k, legK.neutral, legCouncil)}
            {' →'}
          </Link>
        </p>
      )}
    </section>
  )
}

function SideCard({
  council,
  since,
  side,
  groups,
  names,
}: {
  council: CouncilKey
  since: string
  side: MajoritySide
  groups: Group[] | null
  names: (codes: GroupCode[]) => string
}) {
  const { m } = useI18n()
  const w = sideBar(side)
  // Unter der Mindestzahl (Anteile null) nur Anzahlen: grosse Zahl mit Einheit und kein Balken (M5)
  const shares = side.left.share != null && side.right.share != null
  const value = (s: { count: number; share: number | null }) => m.home.sideValue(s.count, s.share != null ? pct(s.share) : null)
  const big = (s: { count: number; share: number | null }) =>
    s.share != null ? (
      pct(s.share)
    ) : (
      <>
        {s.count} <span className="home-side-unit">{m.home.sideUnit(s.count)}</span>
      </>
    )
  const left = names(side.left.groups)
  const right = names(side.right.groups)
  return (
    <article className="home-card home-side-card">
      <h3>{m.council[council]}</h3>
      <p className="home-side-n">{m.home.sidesCounted(side.counted, since)}</p>
      {shares && (
        <div className="home-side-bar" role="img" aria-label={m.home.sidesAria(m.council[council], left, value(side.left), value(side.even), right, value(side.right))}>
          {w.left > 0 && <span className="l" style={{ width: `${w.left}%` }} />}
          {w.even > 0 && <span className="e" style={{ width: `${w.even}%` }} />}
          {w.right > 0 && <span className="r" style={{ width: `${w.right}%` }} />}
        </div>
      )}
      <div className="home-side-legend">
        {(
          [
            ['l', side.left, left],
            ['r', side.right, right],
          ] as const
        ).map(([k, s, who]) => (
          <div key={k} className={`home-side-${k}`}>
            <span className="home-side-num num">{big(s)}</span>
            {groups && <PatternGlyph groups={groups} majority={s.groups} oneRow />}
            <span className="home-side-who">
              <span className={`home-side-sw ${k}`} aria-hidden="true" />
              {m.home.sideMore(who)}
            </span>
          </div>
        ))}
      </div>
      <p className="home-side-even">
        <span className="home-side-sw e" aria-hidden="true" />
        {m.home.sideEven(side.even.count, side.even.share != null ? pct(side.even.share) : null)}
      </p>
    </article>
  )
}

// Alle Abstimmungen der Session: Anzahlen je Rat aus den Köpfen der neusten Sessionen (totals.votes),
// Links auf die Abstimmungsliste der neusten Session des Rats. Sind die neusten Sessionen der Räte
// verschieden, nennt die Karte je Rat die eigene Session statt «der Session» mit gemischten Zahlen.
function VotesCard({ nrReport, srReport, latest }: { nrReport: SessionHead | null; srReport: SessionHead | null; latest: Props['latest'] }) {
  const { lang, m } = useI18n()
  const links = (['nr', 'sr'] as const).flatMap((c) => {
    const l = latest[c]
    const report = c === 'nr' ? nrReport : srReport
    return l ? [{ key: c, council: m.council[c === 'nr' ? 'NR' : 'SR'], href: sectionPath(lang, 'votes', l.council, l.scope), report }] : []
  })
  if (!links.length) return null
  const reports = [nrReport, srReport].filter((r) => r !== null)
  const each = latest.nr != null && latest.sr != null && latest.nr.scope !== latest.sr.scope
  const counts = reports.map((r) => ({ council: m.council[r.council], n: r.totals.votes, session: sessionTitle(r, lang, m), provisional: isProvisional(r) }))
  return (
    <article className="home-card home-go-card">
      <p className="home-go-kick">{m.home.goVotes}</p>
      <h3>{each ? m.home.goVotesTitleEach : m.home.goVotesTitle}</h3>
      <p className="home-go-text">{each && counts.length ? m.home.goVotesTextEach(counts) : m.home.goVotesText(counts, reports.some(isProvisional))}</p>
      <p className="home-go-two">
        {links.map((l) => (
          <Link key={l.key} href={l.href}>
            {l.council}
            {l.report && <span className="visually-hidden">{m.home.goVotesOf(sessionTitle(l.report, lang, m))}</span>}
            {' →'}
          </Link>
        ))}
      </p>
    </article>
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

// Rückfall ohne Muster im Kopf der Session: Kernzahl und gezählte Abstimmungen der neusten Session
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
