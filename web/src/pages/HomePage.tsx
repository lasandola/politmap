import { useEffect, useMemo, useState } from 'react'
import type { CouncilKey, Group, GroupCode, Lang, MajoritySide, PatternItem, ScopeIndex, SessionBoth, SessionHead, StoryStack } from '../data/types'
import { formatMonthYear, listJoin, pct, pick, useI18n } from '../i18n'
import { ArrowIcon } from '../icons/nav'
import { Link } from '../layout/Link'
import { NumLink, NumLinks } from '../layout/NumLink'
import { ShareButton } from '../layout/ShareButton'
import { EmbedFoot, EmbedFrame, EmbedTop } from '../layout/Embed'
import { type ShareContext, useEmbed } from '../layout/embedSlot'
import { ShareMenu } from '../layout/ShareMenu'
import { StandCapsule } from '../layout/StandCapsule'
import { lastStand } from '../layout/standSlot'
import { majoritySideOf } from '../lib/compat'
import { type DecidedItem, finalsDecided, sessionDecided } from '../lib/decided'
import { abbrs, displayOrderOf, orderedGroups } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { heroItems, heroScope } from '../lib/heroScope'
import { legPatternCount, sameSides, sideBar, sideGroups } from '../lib/hub'
import { type IntroCouncil, introData, introHall, introPatterns } from '../lib/intro'
import { type CouncilSlug, NAV_EVENT, businessPath, legislaturePagePath, reportPath, sectionPath, sessionBusinessesPath, sessionPagePath, splitSessionId, workshopPath } from '../lib/route'
import { zurichDay } from '../lib/schedule'
import { isProvisional, sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { type Load, useLegislatureBoth, useSessionBoth, useStories } from '../lib/useReport'
import { IntroStory } from '../viz/IntroStory'
import { FraktionFigure, Nugget } from '../viz/Nugget'
import { type HemiSlide, PatternHemicycle } from '../viz/PatternHemicycle'
import { TopicIcon } from '../viz/Topics'
import { StoriesEntry } from '../viz/stories/StoriesEntry'
import { dayShort } from '../viz/stories/helpers'
import { INTRO_HASH, introWanted, markIntroSeen } from '../lib/introSeen'
import { filterSearch } from '../lib/voteFilter'
import { sidesSentence } from '../lib/shareSentence'
import { latestSource } from '../lib/combined'
import { legStandSources, useStandHeads } from '../lib/standHeads'
import { ErrorState } from '../layout/States'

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
type CouncilCode = 'NR' | 'SR'
type Item = Omit<PatternItem, 'scale'>

// Entscheide im Abschnitt «Entschieden»: so viele Karten (zwei Reihen am Desktop)
const DECIDED_SHOWN = 4
// Themen je Entscheidkarte
const DECIDED_TOPICS = 2

// Legislatur der neusten Session eines Rats aus dem Index des Rats (index-<rat>.json)
function legOf(index: ScopeIndex | null | undefined, latestId: string | null): Legislature | null {
  return index?.legislatures.find((l) => l.sessions.some((s) => s.id === latestId)) ?? index?.legislatures.at(-1) ?? null
}

// Hero je Rat (lib/heroScope.ts): laufende Session ab der Mindestzahl gezählter Abstimmungen des Exports
// und bis zwei Wochen nach Sessionsende, sonst die Legislatur; dazu die zwei häufigsten Mehrheiten.
interface Hero {
  council: CouncilCode
  head: SessionHead // Sitze und Namen: neuste Session des Rats
  scope: 'session' | 'legislature'
  items: Item[]
  counted: number
  scopeLine: string // Zeitraum der Zahlen, z. B. «Wintersession 2026, bisher»
}

// Startseite. Roter Hero: Datenstand, Frage,
// Unterzeile, Kennzahl links neben den Fraktionen der gezeigten Mehrheit, Knopf zur Bilanz (a.home-cta)
// und Textlink zum Intro; rechts der Ratsschalter über der weissen Karte mit dem Halbrund, das die zwei
// häufigsten Mehrheiten im Wechsel zeigt (wie live, 4,5 s, mit Pause). Kein Erklärtext und kein
// «Kurz erklärt» im Hero. Darunter während der Session zuerst die Stories, dann «Entschieden in dieser
// Session»; sonst zuerst «Zuletzt entschieden» (Schlussabstimmungen der letzten abgeschlossenen
// Session). Dann «Welche Seite war öfter bei der Mehrheit?», Bilanzen und Abstimmungen, «Was Politmap
// zeigt». Die Seite zählt nichts nach.
export function HomePage({ nr, sr, failed, empty, reportHref, newestTitle, latest, storiesScope }: Props) {
  const { lang, m } = useI18n()
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrReport = nr?.state === 'ready' ? nr.data : null
  const srReport = sr?.state === 'ready' ? sr.data : null
  const nrLeg = useMemo(() => legOf(nrIndex, latest.nr ? `nr-${latest.nr.scope}` : null), [nrIndex, latest.nr])
  const srLeg = useMemo(() => legOf(srIndex, latest.sr ? `sr-${latest.sr.scope}` : null), [srIndex, latest.sr])
  const [today] = useState(() => zurichDay(new Date()))

  const heroes = useMemo<Hero[]>(
    () =>
      (
        [
          ['NR', nrReport, nrLeg],
          ['SR', srReport, srLeg],
        ] as const
      ).flatMap(([council, head, leg]): Hero[] => {
        if (!head) return []
        const legItems = leg?.patterns?.items.length && leg.counted ? leg.patterns : null
        const scope = heroScope(head, today, !!legItems)
        if (scope === 'legislature' && leg && legItems && leg.counted) {
          const items = heroItems(leg.counted, leg.headline, legItems.items, legItems.other.maxCount)
          return items.length
            ? [{ council, head, scope, items, counted: leg.counted, scopeLine: m.homeRd.scopeLeg(m.scope.legislatureN(leg.number), formatMonthYear(leg.from, m)) }]
            : []
        }
        const items = heroItems(head.totals.counted, head.headline, head.patterns?.items ?? [], head.patterns?.other.maxCount)
        return items.length ? [{ council, head, scope: 'session' as const, items, counted: head.totals.counted, scopeLine: m.homeRd.scopeSession(sessionTitle(head, lang, m), isProvisional(head)) }] : []
      }),
    [nrReport, srReport, nrLeg, srLeg, today, lang, m],
  )
  const [pickCouncil, setCouncil] = useState<CouncilCode | null>(null)
  const hero = heroes.find((h) => h.council === pickCouncil) ?? heroes[0]
  const slides = useMemo<HemiSlide[]>(
    () =>
      hero
        ? hero.items.map((item) => ({
            council: hero.council,
            seatsFrom: hero.head,
            item,
            seatsNote: m.home.hemi.seatsAsOf(m.council[hero.council], sessionTitle(hero.head, lang, m)),
          }))
        : [],
    [hero, lang, m],
  )
  const [heroAt, setHeroAt] = useState(0)

  let state: string | null = null
  if (failed) state = m.state.error
  else if (empty) state = m.state.empty
  // Gegen Springen beim Laden (CLS): Bis Indexe und Köpfe beider Räte da sind, hält der Hero den Platz
  // frei (ohne Ladebalken), und der Inhalt darunter erscheint erst danach in einem Zug.
  const settled = (l: Load<SessionHead> | null) => !l || l.state !== 'loading'
  const loading = !state && (nrIndex === undefined || srIndex === undefined || !settled(nr) || !settled(sr))

  // Intro für den ersten Besuch (A61), wie bisher; erscheint einmal von selbst, danach über den Textlink im Hero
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
    return l ? [{ council: (c === 'nr' ? 'NR' : 'SR') as CouncilCode, href: `${workshopPath(lang, l.council, l.scope)}#calculator` }] : []
  })
  const [introChoice, setIntroOpen] = useState<boolean | null>(() => (location.hash === INTRO_HASH ? true : null))
  const [introAuto] = useState(introWanted)
  const introOpen = introChoice ?? (introAuto && intro !== null)
  useEffect(() => {
    if (introOpen && intro) markIntroSeen()
  }, [introOpen, intro])
  // Anker #intro (Hinweis «Neu hier?» auf den Unterseiten): öffnet die Einführung, auch wenn die
  // Startseite schon offen ist
  useEffect(() => {
    const onHash = () => location.hash === INTRO_HASH && setIntroOpen(true)
    window.addEventListener('hashchange', onHash)
    window.addEventListener(NAV_EVENT, onHash)
    return () => {
      window.removeEventListener('hashchange', onHash)
      window.removeEventListener(NAV_EVENT, onHash)
    }
  }, [])
  // Schliessen: Anker entfernen; kam man über den Hinweis einer Unterseite, zurück auf diese Seite
  const closeIntro = () => {
    setIntroOpen(false)
    if (location.hash !== INTRO_HASH) return
    const from = (history.state as { introFrom?: string } | null)?.introFrom
    if (from) history.back()
    else history.replaceState(history.state, '', location.pathname + location.search)
  }

  // Legislatur für Abschnitt und Absprung: die der neusten Session, Nationalrat vor Ständerat
  const leg = nrLeg ?? srLeg
  const legNumber = nrReport?.legislature ?? srReport?.legislature ?? leg?.number ?? null
  const legEvaluated = [nrLeg, srLeg].some((l) => l?.id && l.number === legNumber)
  // Ziel «Legislatur»: die Legislatur beider Räte nur, wenn ihre Datei da ist; sonst die Legislaturseite
  // des Rats, Nationalrat vor Ständerat. Der Inhalt unter dem Hero wartet auf die Antwort.
  const legBoth = useLegislatureBoth(legEvaluated && legNumber != null ? String(legNumber) : null)
  const legOne = nrLeg?.id && nrLeg.number === legNumber ? nrLeg : srLeg?.id && srLeg.number === legNumber ? srLeg : null
  const legOneId = legOne?.id ? splitSessionId(legOne.id) : null
  const legTarget: { href: string; council: CouncilCode | null; patterns: Legislature['patterns'][] } | null =
    !legEvaluated || legNumber == null || legBoth?.state === 'loading'
      ? null
      : legBoth?.state === 'ready' && legBoth.data
        ? { href: legislaturePagePath(lang, legNumber), council: null, patterns: [nrLeg?.patterns, srLeg?.patterns] }
        : legOne && legOneId
          ? { href: reportPath(lang, legOneId.council, legOneId.scope), council: legOneId.council === 'nr' ? 'NR' : 'SR', patterns: [legOne.patterns] }
          : null
  const legK = legPatternCount(legTarget?.patterns ?? [])
  const legCouncil = legTarget?.council ? m.council[legTarget.council] : null

  // Während der Session (ein Rat zeigt im Hero die Session) Stories und «Entschieden in dieser Session»
  // der neusten Session; sonst «Zuletzt entschieden» aus der letzten abgeschlossenen Session.
  const inSession = heroes.some((h) => h.scope === 'session')
  const stories = useStories(storiesScope)
  const storiesData = stories?.state === 'ready' ? stories.data : null
  const newestBoth = useSessionBoth(storiesScope)
  const lastFinal = useMemo(() => lastFinalSession([nrIndex, srIndex]), [nrIndex, srIndex])
  const pastBoth = useSessionBoth(!inSession && !loading ? lastFinal : null)
  const decidedFrom = inSession ? newestBoth : pastBoth
  const bodyLoading = loading || legBoth?.state === 'loading' || stories?.state === 'loading' || decidedFrom?.state === 'loading'

  // CTA: zur Bilanz der Session; zeigt der Hero für den gewählten Rat die Legislatur, zu deren Bilanz
  const ctaLeg = hero?.scope === 'legislature' && legTarget
  const ctaHref = ctaLeg ? legTarget.href : reportHref
  // «Bilanz» nur für Seiten beider Räte: fehlt die Legislatur beider Räte, heisst das Ziel nach dem Rat
  const ctaText = ctaLeg ? (legTarget.council ? m.legBoth.toCouncilCta[legTarget.council] : m.homeRd.toLegislature) : newestTitle ? m.home.toSession(newestTitle) : m.home.toReport

  const storiesBlock = !state && !bodyLoading && storiesData && (
    <div className="wrap home-stories">
      <StoriesEntry stories={storiesData} />
    </div>
  )
  const decidedBlock = !state && !bodyLoading && decidedFrom?.state === 'ready' && decidedFrom.data && (
    <HomeDecided session={decidedFrom.data} stories={inSession ? storiesData : null} current={inSession} />
  )

  // Teilen-Menü und Einbettung des Abschnitts «Welche Seite …» (M2.2): Die Zahlen gelten für die ganze
  // Legislatur, darum Datenstand und Quelle der Legislatur wie auf ihrer Seite (LegislatureBothPage); ohne
  // Datei beider Räte Status und Ende aus dem Index des Rats, Abruf aus dessen neuster Session
  const embed = useEmbed()
  const sideCouncils = (
    [
      ['NR', 'nr', nrLeg, nrReport],
      ['SR', 'sr', srLeg, srReport],
    ] as const
  ).filter(([, , l]) => majoritySideOf(l?.majoritySide))
  const legBothData = legBoth?.state === 'ready' ? legBoth.data : null
  const sideKeys = sideCouncils.map(([, key]) => key)
  const sideSources = legBothData
    ? legStandSources(legBothData, sideKeys)
    : Object.fromEntries(
        sideCouncils.flatMap(([, key, l, head]) =>
          l?.status && head ? [[key, { status: l.status, downloadedAt: head.source.downloadedAt, end: l.to, session: l.sessions.at(-1)?.id ?? null }]] : [],
        ),
      )
  const sideHeads = useStandHeads(sideSources)
  const headSources = sideCouncils.flatMap(([, , , head]) => (head ? [head.source] : []))
  const sidesLeg = sideCouncils[0]?.[2] ?? null
  const sidesShare: ShareContext = {
    page: 'home',
    period: sidesLeg ? m.scope.legislatureN(sidesLeg.number) : '',
    councils: sideCouncils.length > 1 ? m.shareMenu.both : sideCouncils.length ? m.council[sideCouncils[0][0]] : '',
    heads: sideHeads,
    source: legBothData ? latestSource(legBothData) : (headSources.sort((x, y) => Date.parse(x.downloadedAt) - Date.parse(y.downloadedAt)).at(-1) ?? null),
    note: 'latest', // die Startseite zeigt immer die laufende Legislatur
  }
  const sides = <HomeSides nrLeg={nrLeg} srLeg={srLeg} nrReport={nrReport} srReport={srReport} legHref={legTarget?.href ?? null} legCouncil={legCouncil} legK={legK} share={sidesShare} />
  if (embed)
    return (
      <EmbedFrame ctx={sidesShare} anchor={embed}>
        {state ? <p className="state wrap">{state}</p> : bodyLoading ? <p className="state wrap" aria-busy="true">{m.state.loading}</p> : <div className="wrap home-body">{sides}</div>}
      </EmbedFrame>
    )

  return (
    <main className="page home" id="main">
      <section className="home-hero on-brand" aria-labelledby="home-h">
        <div className={`wrap home-hero-grid${slides.length || loading ? '' : ' no-visual'}`}>
          <div className="home-hero-text">
            {/* Beim Laden bleibt die Kapsel der vorigen Seite stehen (layout/PageWait.tsx) */}
            {loading && !nrReport && !srReport && <StandCapsule heads={lastStand()} />}
            {(nrReport || srReport) && (
              <StandCapsule
                heads={[nrReport, srReport].flatMap((h) => (h ? [{ council: h.council, status: h.status, source: h.source, sittingDays: h.sittingDays, lastSittingDay: h.lastSittingDay, lastVoteAt: h.lastVoteAt, end: h.end, id: h.id }] : []))}
              />
            )}
            <div className="home-titles">
              <h1 id="home-h">{m.home.title}</h1>
              <p className="home-claim">{m.homeRd.claim}</p>
            </div>
            {/* Klasse kpis: die Überwachung prüft, ob die Startseite Zahlen zeigt. Ohne role und Namen. */}
            <div className="kpis home-kpis">
              {state ? (
                <p className={failed ? 'state state-error' : 'state'}>{state}</p>
              ) : hero ? (
                <>
                  <p className="home-scope">{`${m.council[hero.council]} · ${hero.scopeLine}`}</p>
                  {/* Alle Folien des Rats im selben Feld übereinander, nur die gezeigte sichtbar: gleiche Höhe beim Wechsel */}
                  <div className="home-slides">
                    {hero.items.map((it, i) => {
                      const on = i === Math.min(heroAt, hero.items.length - 1)
                      return (
                        <p key={it.index} className={`home-slide${on ? '' : ' is-ghost'}`} aria-hidden={on ? undefined : true}>
                          {/* Anteil aus dem Export; unter minVotes (Anteil null) die exportierten Anzahlen «x von y» */}
                          {/* Zur Liste genau der Abstimmungen dieser Mehrheit (lib/voteFilter.ts) */}
                          <Link
                            className="home-slide-value num num-link"
                            href={heroListHref(lang, hero, it.majority)}
                            tabIndex={on ? undefined : -1}
                            title={m.rd.filter.toList(it.count)}
                          >
                            {typeof it.share === 'number' ? pct(it.share, m) : m.bilanz.of(it.count, hero.counted)}
                          </Link>{' '}
                          <span className="home-slide-text">
                            <b>{majorityName(orderedGroups(hero.head), it.majority, lang, m)}</b>{' '}
                            <span>{m.homeRd.together}</span>
                          </span>
                        </p>
                      )
                    })}
                  </div>
                </>
              ) : loading ? (
                <div className="home-hero-wait" aria-busy="true" />
              ) : nrReport ? (
                <LatestKpis report={nrReport} />
              ) : (
                <ErrorState />
              )}
            </div>
            <p className="home-actions">
              {/* Klasse home-cta: die Überwachung folgt diesem Link zur Bilanz (Deploy PR 78), nicht umbenennen.
                  Ziel: Session beider Räte der neusten Session bzw. Legislatur (beide mit .kpis) */}
              <Link className="home-cta btn btn-primary" href={ctaHref}>
                {ctaText}
                <ArrowIcon />
              </Link>
              {intro && (
                <button type="button" className="home-intro" onClick={() => setIntroOpen(true)}>
                  {m.intro.open}
                </button>
              )}
            </p>
          </div>
          {slides.length > 0 && hero ? (
            <div className="home-visual">
              {heroes.length > 1 && (
                <div className="home-switch" role="group" aria-label={m.scope.council}>
                  {heroes.map((h) => (
                    <button key={h.council} type="button" aria-pressed={h === hero} onClick={() => setCouncil(h.council)}>
                      {m.council[h.council]}
                    </button>
                  ))}
                </div>
              )}
              <div className="home-hemi-card card card-l">
                <PatternHemicycle key={hero.council} slides={slides} onSlide={setHeroAt} compact />
              </div>
            </div>
          ) : (
            loading && <div className="home-visual phemi-wait" aria-hidden="true" />
          )}
        </div>
      </section>
      {introOpen && intro && <IntroStory data={intro} calcLinks={calcLinks} onClose={closeIntro} />}

      {inSession ? storiesBlock : decidedBlock}
      {inSession ? decidedBlock : storiesBlock}

      {!state && !bodyLoading && (
        <>
          <div className="wrap home-body">
            {sides}
          </div>

          <section className="home-go-block" aria-labelledby="home-go-h">
            <div className="wrap">
              <h2 id="home-go-h" className="type-h2">
                {m.home.goTitle}
              </h2>
              <div className="home-go">
                {newestTitle && (
                  <article className="card home-go-card">
                    <p>
                      <span className="tag tag-neutral">{m.home.goBoth}</span>
                    </p>
                    <h3>{newestTitle}</h3>
                    <p className="home-go-text">{m.home.goSessionText}</p>
                    <p>
                      <Link className="btn btn-primary" href={reportHref}>
                        {m.home.goSession}
                        <span className="visually-hidden">{` ${newestTitle}`}</span>
                        <ArrowIcon />
                      </Link>
                    </p>
                  </article>
                )}
                {legTarget && legNumber != null && (
                  <article className="card home-go-card">
                    <p>
                      <span className="tag tag-neutral">{legCouncil ? m.home.goOne(legCouncil) : m.home.goBoth}</span>
                    </p>
                    <h3>{m.scope.legislatureN(legNumber)}</h3>
                    {leg && <p className="home-go-text">{m.home.goLegText(formatMonthYear(leg.from, m), legK.k, legK.neutral, legCouncil)}</p>}
                    <p>
                      <Link className="btn btn-primary" href={legTarget.href}>
                        {m.home.goLeg}
                        <span className="visually-hidden">{` ${m.scope.legislatureN(legNumber)}`}</span>
                        <ArrowIcon />
                      </Link>
                    </p>
                  </article>
                )}
                <VotesCard nrReport={nrReport} srReport={srReport} latest={latest} />
              </div>
            </div>
          </section>

          <section className="wrap home-principles-block" aria-labelledby="home-principles-h">
            <h2 id="home-principles-h" className="type-h2">
              {m.homeRd.principlesTitle}
            </h2>
            {/* Karten aus den Inhaltsdateien (content/seiten/home.json): Anzahl und Reihenfolge legt die Redaktion fest */}
            <div className="home-principles">
              {m.home.principles.map((p) => (
                <div key={p.id} className="home-principle">
                  <h3>{p.title}</h3>
                  <p>{p.text}</p>
                </div>
              ))}
            </div>
            <p className="home-principles-links">
              <Link className="btn home-btn-grey" href={sectionPath(lang, 'method')}>
                {m.nav.method}
              </Link>
              <Link className="btn home-btn-grey" href={sectionPath(lang, 'data')}>
                {m.nav.data}
              </Link>
            </p>
          </section>
        </>
      )}
    </main>
  )
}

// Letzte abgeschlossene Session aus den Indexen beider Räte (Session-Nummer), null ohne Index
function lastFinalSession(indexes: (ScopeIndex | null | undefined)[]): string | null {
  const done = indexes.flatMap((ix) => ix?.legislatures.flatMap((l) => l.sessions.filter((s) => s.status === 'final')) ?? [])
  const last = done.sort((a, b) => a.end.localeCompare(b.end) || a.id.localeCompare(b.id)).at(-1)
  return last ? splitSessionId(last.id).scope : null
}

// «Entschieden in dieser Session» (laufend: Entscheide aus den Stories, nach den Schlussabstimmungen
// diese) bzw. «Zuletzt entschieden» (Schlussabstimmungen der letzten abgeschlossenen Session). Die
// umstrittensten zuerst (lib/decided.ts), höchstens DECIDED_SHOWN Karten, Teilen-Knopf im Kopf.
function HomeDecided({ session, stories, current }: { session: SessionBoth; stories: { stacks: StoryStack[] } | null; current: boolean }) {
  const { lang, m } = useI18n()
  const groups = { nr: session.councils.nr?.groups, sr: session.councils.sr?.groups }
  const finals = session.finalsSummary.entries > 0
  const items = finals ? finalsDecided(session.finals, groups) : stories ? sessionDecided(stories.stacks) : []
  if (!items.length) return null
  const title = sessionTitle(session, lang, m)
  const h = current ? m.homeRd.decidedTitle : m.homeRd.lastDecidedTitle
  const topicsOf = (id: number) => session.topicFields.filter((f) => f.items.includes(id)).slice(0, DECIDED_TOPICS)
  const abbrOf = (c: CouncilKey, codes: GroupCode[]) => listJoin(abbrs(session.councils[c]?.groups ?? [], codes, lang), m)
  return (
    <section className="wrap home-decided" id="entschieden" aria-labelledby="home-decided-h">
      <div className="home-sec-head">
        <div>
          <p className="home-eyebrow">{m.homeRd.decidedKick(title, !current)}</p>
          <h2 id="home-decided-h" className="type-h2">
            {h}
          </h2>
          <p className="home-sec-sub">{finals ? m.homeRd.decidedSubFinals : m.homeRd.decidedSubVotes}</p>
        </div>
        <ShareButton anchor="entschieden" title={h} />
      </div>
      <div className="home-decided-grid">
        {items.slice(0, DECIDED_SHOWN).map((d) => (
          <DecidedCard key={d.key} d={d} topics={topicsOf(d.businessId)} names={abbrOf} />
        ))}
      </div>
      <p>
        {current ? (
          <Link className="btn btn-primary" href={sessionBusinessesPath(lang, session.sessionId)}>
            {m.homeRd.allBusinesses}
            <ArrowIcon />
          </Link>
        ) : (
          <Link className="btn btn-primary" href={`${sessionPagePath(lang, session.sessionId)}#finals`}>
            {m.homeRd.allFinals(title)}
            <ArrowIcon />
          </Link>
        )}
      </p>
    </section>
  )
}

function DecidedCard({ d, topics, names }: { d: DecidedItem; topics: SessionBoth['topicFields']; names: (c: CouncilKey, codes: GroupCode[]) => string }) {
  const { lang, m } = useI18n()
  const draft = d.draft?.[lang]?.trim()
  const title = draft || pick(d.title, lang).trim()
  const meta = [d.number, [d.voteType ? m.voteType[d.voteType] : null, d.date ? dayShort(d.date, m) : null].filter(Boolean).join(' ')]
    .filter(Boolean)
    .join(' · ')
  return (
    <article className="card home-dcard">
      {topics.length > 0 && (
        <p className="home-dcard-topics">
          {topics.map((t) => (
            <span key={t.id} className="tag tag-topic">
              <TopicIcon id={t.id} />
              {pick(t.label, lang)}
            </span>
          ))}
        </p>
      )}
      <p className="home-dcard-meta">{meta}</p>
      <h3 className="home-dcard-h">
        <Link className="home-dcard-link" href={businessPath(lang, d.businessId)}>
          {title}
        </Link>
      </h3>
      {/* Je Rat ein gleich gebauter Block: Rat und Ergebnis in einer Zeile, darunter der Balken über die
          ganze Kartenbreite, darunter Ausgang und Seite. Der Block sitzt am Kartenfuss, damit Balken über alle
          Karten an derselben Stelle beginnen. Rat immer genannt, auch wenn nur einer entschied. */}
      <div className="home-dcard-results">
        {d.rows.map((r) => {
          const word = m.homeRd.outcome[r.outcome]
          const side = r.outcome === 'undetermined' ? m.sessionPage.tie : r.against.length ? (r.outcome === 'accepted' ? m.homeRd.against : m.homeRd.for)(names(r.council, r.against)) : r.outcome === 'accepted' ? m.sessionPage.noneAgainst : m.sessionPage.noneFor
          const total = r.yes + r.no
          return (
            <div key={r.council} className="home-dcard-row">
              <span className="tag tag-outline home-dcard-council">{m.council[r.council === 'nr' ? 'NR' : 'SR']}</span>
              <span className="home-dcard-score num">
                <span aria-hidden="true">{`${r.yes} : ${r.no}`}</span>
                <span className="visually-hidden">{`${m.sessionPage.resultSpoken(r.yes, r.no)}.`}</span>
              </span>
              {/* Balken: Ja-Anteil an Ja und Nein, nur Darstellung */}
              <span className="home-track" aria-hidden="true">
                <i style={{ width: `${total ? (100 * r.yes) / total : 0}%` }} />
              </span>
              <span className="home-dcard-side">{`${word} · ${side}`}</span>
            </div>
          )
        })}
      </div>
      <span className="home-dcard-cta" aria-hidden="true">
        {m.sessionPage.toBusiness}
        <ArrowIcon />
      </span>
    </article>
  )
}

// Welche Seite war öfter bei der Mehrheit? Je Rat eine Karte aus majoritySide der Legislatur im Rats-Index:
// Balken (Breiten aus count / counted, nur Darstellung; 20 px hoch, 3 px Abstand), je Seite Anteil und
// Fraktionen, darunter ausgeglichen. Seiten nur mit Fraktionsnamen aus dem Export, ohne Etikett und ohne
// Zentrum (A34). Namen aus dem Kopf der neusten Session des Rats. Fehlt das Feld bei beiden Räten, kein
// Abschnitt. Ein Häppchen «Fraktion» (höchstens eines je Abschnitt).
function HomeSides({
  nrLeg,
  srLeg,
  nrReport,
  srReport,
  legHref,
  legCouncil,
  legK,
  share,
}: {
  nrLeg: Legislature | null
  srLeg: Legislature | null
  nrReport: SessionHead | null
  srReport: SessionHead | null
  legHref: string | null
  legCouncil: string | null // Rückfall auf die Legislatur eines Rats
  legK: { k: number | null; neutral: boolean }
  share: ShareContext
}) {
  const { lang, m } = useI18n()
  const embedded = useEmbed() !== null
  const cards = (
    [
      ['NR', nrLeg],
      ['SR', srLeg],
    ] as const
  ).flatMap(([council, leg]) => {
    const side = majoritySideOf(leg?.majoritySide)
    return leg && side ? [{ council, leg, side }] : []
  })
  const halls = useMemo(() => [nrReport, srReport].flatMap((r) => (r ? [introHall(r, lang)] : [])).filter((h) => h !== null), [nrReport, srReport, lang])
  if (!cards.length) return embedded ? <p className="state">{m.shareMenu.embedMissing}</p> : null

  const orderFrom = nrReport ?? srReport
  const order = orderFrom ? displayOrderOf(orderFrom) : []
  const seatsNote = m.intro.seatsAsOf([...new Set([nrReport, srReport].flatMap((r) => (r ? [sessionTitle(r, lang, m)] : [])))].join(', '))
  const named: Pick<Group, 'code' | 'abbr'>[] = [nrReport, srReport].flatMap((r) => (r ? [...r.groups, ...r.excludedGroups.flatMap((g) => (g.abbr ? [{ code: g.code, abbr: g.abbr }] : []))] : []))
  const names = (codes: GroupCode[]) => listJoin(codes.map((c) => pick(named.find((g) => g.code === c)?.abbr, lang) || c), m)
  const sides = cards.map((c) => c.side)
  const since = formatMonthYear(cards[0].leg.from, m)
  const title = m.homeRd.sidesTitle
  return (
    <section className="home-sides-block" id="seiten" aria-labelledby="home-sides-h">
      <div className="home-sec-head">
        <div>
          <EmbedTop />
          <p className="home-eyebrow">{m.homeRd.since(since)}</p>
          <h2 id="home-sides-h" className="type-h2">
            {title}
          </h2>
          {/* Fraktionen im Untertitel nur bei gleichen Seiten in allen gezeigten Räten, sonst nur auf den Karten */}
          <p className="home-sec-sub">
            {m.home.sidesSub(sameSides(sides) ? { left: names(sideGroups(sides, 'left', order)), right: names(sideGroups(sides, 'right', order)) } : null, cards.length > 1)}
          </p>
        </div>
        <ShareMenu
          anchor="seiten"
          title={title}
          ctx={share}
          sentence={sidesSentence(
            cards.map(({ council, leg, side }) => ({ council, since: formatMonthYear(leg.from, m), side })),
            names,
            m,
          )}
        />
      </div>
      <div className="home-sides">
        {cards.map(({ council, leg, side }) => (
          <SideCard
            key={council}
            council={council}
            since={formatMonthYear(leg.from, m)}
            side={side}
            names={names}
            countedHref={side.counted > 0 ? `${sectionPath(lang, 'votes', council === 'SR' ? 'sr' : 'nr', `leg${leg.number}`)}${filterSearch({ counted: true })}` : null}
          />
        ))}
      </div>
      {halls.length > 0 && <Nugget id="fraktion" figure={() => <FraktionFigure halls={halls} order={order} seatsNote={seatsNote} />} />}
      {legHref && (
        <p>
          <Link className="btn home-btn-grey" href={legHref}>
            {m.home.sidesToLeg(legK.k, legK.neutral, legCouncil)}
            <ArrowIcon />
          </Link>
        </p>
      )}
      <EmbedFoot />
    </section>
  )
}

// Gezählte Abstimmungen führen zur Liste der Legislatur (?gezaehlt=1); für die Seiten und «Ausgeglichen»
// gibt es keinen Filter, darum ohne Link
function SideCard({ council, since, side, names, countedHref }: { council: CouncilCode; since: string; side: MajoritySide; names: (codes: GroupCode[]) => string; countedHref: string | null }) {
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
    <article className="card home-side-card">
      <div className="home-side-top">
        <h3 className="tag tag-outline">{m.council[council]}</h3>
        <p className="home-side-n">
          <NumLink text={m.home.sidesCounted(side.counted, since)} n={side.counted} href={countedHref} />
        </p>
      </div>
      <div className="home-side-legend">
        <div className="home-side-l">
          <span className="home-side-num num">{big(side.left)}</span>
          <span className="home-side-who">{m.home.sideMore(left)}</span>
        </div>
        <div className="home-side-r">
          <span className="home-side-num num">{big(side.right)}</span>
          <span className="home-side-who">{m.home.sideMore(right)}</span>
        </div>
      </div>
      {shares && (
        <div className="home-side-bar" role="img" aria-label={m.home.sidesAria(m.council[council], left, value(side.left), value(side.even), right, value(side.right))}>
          {w.left > 0 && <span className="l" style={{ width: `${w.left}%` }} />}
          {w.even > 0 && <span className="e" style={{ width: `${w.even}%` }} />}
          {w.right > 0 && <span className="r" />}
        </div>
      )}
      <p className="home-side-even">{m.home.sideEven(side.even.count, side.even.share != null ? pct(side.even.share) : null)}</p>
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
    <article className="card home-go-card">
      <p>
        <span className="tag tag-neutral">{m.home.goVotes}</span>
      </p>
      <h3>{each ? m.home.goVotesTitleEach : m.home.goVotesTitle}</h3>
      {/* Anzahlen je Rat führen zur Liste der neusten Session dieses Rats (gleiche Zahl wie die Liste) */}
      <p className="home-go-text">
        <NumLinks
          text={each && counts.length ? m.home.goVotesTextEach(counts) : m.home.goVotesText(counts, reports.some(isProvisional))}
          links={reports.map((r) => ({ n: r.totals.votes, href: links.find((l) => l.report === r)?.href ?? null }))}
        />
      </p>
      <p className="home-go-two">
        {links.map((l) => (
          <Link key={l.key} className="btn home-btn-grey" href={l.href}>
            {l.council}
            {l.report && <span className="visually-hidden">{m.home.goVotesOf(sessionTitle(l.report, lang, m))}</span>}
            <ArrowIcon />
          </Link>
        ))}
      </p>
    </article>
  )
}

// Liste der Abstimmungen, die die Zahl im Hero zählt: Session oder Legislatur des gezeigten Rats
function heroListHref(lang: Lang, hero: Hero, majority: GroupCode[]): string {
  const { council, scope } = splitSessionId(hero.head.id)
  const target = hero.scope === 'legislature' ? `leg${hero.head.legislature}` : scope
  return `${sectionPath(lang, 'votes', council, target)}${filterSearch({ majority })}`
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
