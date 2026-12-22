import type { AggregateHead } from '../data/types'
import { formatMonthYear, pct, pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { SwitchFade } from '../components/SwitchFade'
import { ShareButton } from '../layout/ShareButton'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { NumLink } from '../layout/NumLink'
import { PeriodPicker } from '../layout/PeriodPicker'
import { councilCrumbs } from '../lib/crumbs'
import { withStand } from '../lib/dataStatus'
import { deckLead } from '../lib/deckText'
import { useSwitchAnnounce } from '../lib/glide'
import { groupColor, orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, groupPath, legislaturePagePath, reportPath, sectionPath, splitSessionId, workshopPath } from '../lib/route'
import { seasonOf, sessionTitle } from '../lib/sessions'
import { useStandHeads } from '../lib/standHeads'
import { filterSearch } from '../lib/voteFilter'
import { AgreementLadder } from '../viz/AgreementLadder'
import { CouncilPatternCard } from '../viz/CouncilPatternCard'
import { CrossTrend } from '../viz/CrossTrend'
import { GeschlossenFigure, Nugget } from '../viz/Nugget'
import { LegislaturNugget } from '../viz/NuggetPlaces'
import { SessionDeck } from '../viz/SessionDeck'
import type { IndexedSession } from '../lib/sessions'
import { TopicCounts } from '../viz/TopicCounts'
import { UnityBars } from '../viz/UnityBars'

interface Props {
  report: AggregateHead
  council: CouncilSlug
  scope: string // z. B. leg52
  sessions: IndexedSession[] // beide Räte, für Titel der Sessionen
  title: string // Titel der Seite aus App.tsx (wie document.title)
}

// Legislatur als Zeitraum der Bilanz, an Session- und Ratsseite angeglichen (Tafel IALegislatur,
// A59): Rat am Titel, Kopf als Folien wie die Ratsseite (häufigstes Muster, zweithäufigstes,
// lagerübergreifend, je mit Anteilbalken und Balken pro Session), feste Faktenzeile. Darunter die
// Muster Session für Session mit dem Häppchen «Legislatur» (nie im Kopf), Geschlossenheit,
// lagerübergreifend pro Session und Themenfelder, Fraktionspaare, die Fraktionen und die Werkstatt.
// Keine Geschäftsübersicht (A52). Alle Werte aus dem Legislaturexport (perSession, scale).
export function LegislaturePage({ report, council, scope, sessions, title }: Props) {
  const { lang, m } = useI18n()
  const groups = orderedGroups(report)
  const patterns = patternsOf(report)
  const k = patterns?.items.length ?? 0
  const counted = report.totals.counted
  // Datenstand im Kopf: Kapsel wie auf allen Seiten, Sitzungstage aus der jüngsten Session
  const standHeads = useStandHeads({ [council]: { status: report.status, downloadedAt: report.source.downloadedAt, end: report.end, session: report.sessions?.at(-1) ?? null } })
  const provisional = report.status === 'provisional'
  const legNumber = report.legislature ?? Number(scope.slice(3))
  const legLabel = m.scope.legislatureN(legNumber)
  const council_ = m.council[report.council]
  const period = provisional
    ? m.legislature.since(formatMonthYear(report.start, m))
    : m.legislature.span(formatMonthYear(report.start, m), formatMonthYear(report.end, m))

  const ref = (id: string) => sessions.find((s) => s.id === id)
  const titleOf = (id: string) => {
    const s = ref(id)
    return s ? sessionTitle(s, lang, m) : id
  }
  const axisOf = (id: string) => {
    const s = ref(id)
    const season = s ? seasonOf(s) : null
    return s ? (season ? m.home.axis[season](Number(s.start.slice(0, 4))) : s.start.slice(0, 4)) : id
  }
  const perSession = report.perSession ?? []
  const nSessions = report.sessions?.length ?? perSession.length
  const lastPoint = perSession.at(-1)
  const darkNote = lastPoint ? m.legislature.dark(titleOf(lastPoint.sessionId), lastPoint.status === 'provisional') : ''
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const crossShare = report.belowMinimum ? null : (cross?.share ?? null)
  const crossScale = report.crossCampScale ?? null
  useSwitchAnnounce(counted > 0 ? null : m.motion.switched(council_, legLabel, m.bilanz.headlineNone))
  // Kopf zur Laufzeit (nur die neuste Legislatur pro Rat ist vorgerendert; deren Kopf bleibt,
  // lib/pageHead.ts). Beschreibung: Satz der ersten Folie wie beim Vorrendern, mit Stand.
  usePageHead({
    lang,
    path: `${council}/${scope}/`,
    title,
    description: withStand(deckLead({ ...report, groups }, patterns, lang, m) ?? m.bilanz.kicker(council_, legLabel), standHeads, m),
  })

  return (
    <main className="page rd-page legislature" id="main">
      <PageHero
        id="leg-h"
        crumbs={councilCrumbs(lang, m, report, council, scope)}
        tags={<StandCapsule heads={standHeads} />}
        title={m.bilanz.kicker(council_, legLabel)}
        titleAside={<CouncilSwitch council={council} scope={scope} />}
        lead={<PeriodPicker kind="report" sessions={sessions} scope={scope} council={council} />}
        aside={
          counted > 0 ? (
            <SessionDeck
              report={report}
              patterns={patterns}
              groups={groups}
              perSession={perSession}
              indexItems={null}
              mode="legislature"
              countHref={(majority) => `${sectionPath(lang, 'votes', council, scope)}${filterSearch({ majority })}`}
              announce={{ council: council_, period: legLabel }}
            />
          ) : (
            <div className="card card-l rd-hero-empty">
              <h2 className="bk-h bk-lead">{m.bilanz.headlineNone}</h2>
            </div>
          )
        }
      />

      <div className="wrap rd-facts">
        {/* Faktenzeile fest ausserhalb der Folien; Klasse kpis: Ziffern für Überwachung und Rauchtest */}
        <p className="kpis lg-facts">
          {nSessions > 0 && (
            <span>
              <strong className="num">{nSessions}</strong> {m.legislature.sessionsN(nSessions)}
            </span>
          )}
          <span>
            <strong className="num">
              {counted > 0 ? (
                <Link className="num-link" href={`${sectionPath(lang, 'votes', council, scope)}${filterSearch({ counted: true })}`} title={m.rd.filter.toList(counted)}>
                  {counted}
                </Link>
              ) : (
                counted
              )}
            </strong>{' '}
            {m.bilanz.counted}
          </span>
          <span>{period}</span>
        </p>
      </div>

      {patterns && perSession.length > 0 && (
        <PageSection id="patterns" title={m.legislature.patternsTitle(k)} sub={m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}>
          <SwitchFade>
            <CouncilPatternCard
              council={council_}
              groups={groups}
              items={patterns.items}
              counted={counted}
              perSession={perSession}
              sessions={sessions}
              hrefOf={(id) => {
                const x = splitSessionId(id)
                return reportPath(lang, x.council, x.scope)
              }}
              minVotes={report.minVotes}
              shares={report.majorityShare}
              below={report.belowMinimum}
              countHref={(majority) => `${sectionPath(lang, 'votes', council, scope)}${filterSearch({ majority })}`}
              sessionCountHref={(id, majority) => {
                const x = splitSessionId(id)
                return `${sectionPath(lang, 'votes', x.council, x.scope)}${filterSearch({ majority })}`
              }}
            />
          </SwitchFade>
          {/* Häppchen «Legislatur» bei den Mustern, nie im Kopf (Tafel IALegislatur) */}
          <LegislaturNugget council={report.council} legislature={legNumber} />
        </PageSection>
      )}

      <PageSection id="unity" title={m.legislature.unityTitle} sub={m.legislature.unitySub} tone="grey">
        <div className="card card-l rd-pad">
          <UnityBars report={report} />
        </div>
        <Nugget id="geschlossen" figure={() => <GeschlossenFigure />} />
      </PageSection>

      {(perSession.length > 0 || (report.topicFields?.fields.length ?? 0) > 0) && (
        <div className="wrap rd-two">
          {perSession.length > 0 && (
            <section id="cross" className="card card-l rd-pad" aria-labelledby="leg-cross-h">
              <div className="rd-sec-head">
                <div className="rd-sec-text">
                  <h2 id="leg-cross-h">{m.legislature.crossTitle}</h2>
                  {crossShare != null && cross && (
                    <p className="rd-sub">
                      <NumLink
                        text={m.legislature.crossSub(pct(crossShare), cross.count, report.totals.counted)}
                        n={cross.count}
                        href={cross.count > 0 ? `${sectionPath(lang, 'votes', council, scope)}${filterSearch({ cross: true })}` : null}
                      />
                    </p>
                  )}
                </div>
                <ShareButton anchor="cross" title={m.legislature.crossTitle} />
              </div>
              <CrossTrend perSession={perSession} value={crossShare} titleOf={titleOf} axisOf={axisOf} />
              <p className="note">
                {darkNote}
                {crossScale && ` ${m.legislature.crossRange(m.scale.range(pct(crossScale.min), pct(crossScale.max)))}`}
              </p>
            </section>
          )}
          {(report.topicFields?.fields.length ?? 0) > 0 && (
            <section id="topics" className="card card-l rd-pad" aria-labelledby="leg-topics-h">
              <div className="rd-sec-head">
                <div className="rd-sec-text">
                  <h2 id="leg-topics-h">{m.legislature.topicsTitle}</h2>
                  <p className="rd-sub">{m.legislature.topicsSub}</p>
                </div>
                <ShareButton anchor="topics" title={m.legislature.topicsTitle} />
              </div>
              <TopicCounts report={report} />
            </section>
          )}
        </div>
      )}

      <PageSection id="pairs" title={m.legislature.pairsTitle} sub={m.legislature.pairsSub}>
        <div className="card card-l rd-pad">
          <AgreementLadder report={report} />
        </div>
      </PageSection>

      {groups.length > 0 && (
        <PageSection id="groups" title={m.bilanz.groupsTitle} sub={m.bilanz.groupsSub} share={false}>
          <ul className="rd-gchips">
            {groups.map((g) => (
              <li key={g.code}>
                <Link className="btn btn-secondary" href={groupPath(lang, council, scope, g.code)}>
                  <span className="rd-dot" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                  {pick(g.abbr, lang)}
                </Link>
              </li>
            ))}
          </ul>
        </PageSection>
      )}

      <PageSection id="next" title={m.bilanz.nextTitle} share={false} className="rd-next">
        <div className="rd-btns">
          <Link className="btn btn-primary" href={legislaturePagePath(lang, legNumber)}>
            {legLabel} <span aria-hidden="true">→</span>
          </Link>
          <Link className="btn btn-secondary" href={sectionPath(lang, 'votes', council, scope)}>
            {m.bilanz.allVotes} <span aria-hidden="true">→</span>
          </Link>
          <Link className="btn btn-tertiary" href={workshopPath(lang, council, scope)}>
            {m.bilanz.workshopShort} <span aria-hidden="true">→</span>
          </Link>
        </div>
      </PageSection>
    </main>
  )
}
