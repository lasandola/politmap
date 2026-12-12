import type { AggregateHead } from '../data/types'
import { formatMonthYear, pct, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { DataStatus } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { groupColor, orderedGroups } from '../lib/groups'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, groupPath, workshopPath } from '../lib/route'
import { seasonOf, sessionTitle } from '../lib/sessions'
import { AgreementLadder } from '../viz/AgreementLadder'
import { CrossTrend } from '../viz/CrossTrend'
import { LegislaturNugget } from '../viz/NuggetPlaces'
import { PatternSessions } from '../viz/PatternSessions'
import { SessionDeck } from '../viz/SessionDeck'
import type { IndexedSession } from '../viz/Timeline'
import { TopicCounts } from '../viz/TopicCounts'
import { UnityBars } from '../viz/UnityBars'

interface Props {
  report: AggregateHead
  council: CouncilSlug
  scope: string // z. B. leg52
  sessions: IndexedSession[] // beide Räte, für Titel der Sessionen
}

// Legislatur als Zeitraum der Bilanz, an Session- und Ratsseite angeglichen (Tafel IALegislatur,
// A59): Rat am Titel, Kopf als Folien wie die Ratsseite (häufigstes Muster, zweithäufigstes,
// lagerübergreifend, je mit Anteilbalken und Balken pro Session), feste Faktenzeile. Darunter die
// Muster Session für Session mit dem Häppchen «Legislatur» (nie im Kopf), Geschlossenheit,
// lagerübergreifend pro Session und Themenfelder, Fraktionspaare, die Fraktionen und die Werkstatt.
// Keine Geschäftsübersicht (A52). Alle Werte aus dem Legislaturexport (perSession, scale).
export function LegislaturePage({ report, council, scope, sessions }: Props) {
  const { lang, m } = useI18n()
  const groups = orderedGroups(report)
  const patterns = patternsOf(report)
  const k = patterns?.items.length ?? 0
  const counted = report.totals.counted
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
    const season = s ? seasonOf(s.start) : null
    return s ? (season ? m.home.axis[season](Number(s.start.slice(0, 4))) : s.start.slice(0, 4)) : id
  }
  const perSession = report.perSession ?? []
  const nSessions = report.sessions?.length ?? perSession.length
  const lastPoint = perSession.at(-1)
  const darkNote = lastPoint ? m.legislature.dark(titleOf(lastPoint.sessionId), lastPoint.status === 'provisional') : ''
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const crossShare = report.belowMinimum ? null : (cross?.share ?? null)
  const crossScale = report.crossCampScale ?? null

  return (
    <main className="page legislature wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="leg-h">
        <Breadcrumbs items={[{ label: m.crumbs.report(council_, legLabel) }]} />
        <DataStatus report={report} />
        {/* Rat am Titel (Tafel IALegislatur), nicht im Auswahlband */}
        <div className="ia-title">
          <h1 id="leg-h" className="bk-h1">
            {m.bilanz.kicker(council_, legLabel)}
          </h1>
          <CouncilSwitch council={council} scope={scope} />
        </div>
        {counted > 0 && <p className="bk-core">{m.deck.core}</p>}
        {counted > 0 ? (
          <SessionDeck report={report} patterns={patterns} groups={groups} perSession={perSession} indexItems={null} mode="legislature" />
        ) : (
          <h2 className="bk-h bk-lead">{m.bilanz.headlineNone}</h2>
        )}
        {/* Faktenzeile fest ausserhalb der Folien */}
        <p className="lg-facts">
          {nSessions > 0 && (
            <span>
              <strong className="num">{nSessions}</strong> {m.legislature.sessionsN(nSessions)}
            </span>
          )}
          <span>
            <strong className="num">{counted}</strong> {m.bilanz.counted}
          </span>
          <span>{period}</span>
        </p>
      </section>

      {patterns && perSession.length > 0 && (
        <section id="patterns" className="leg-card" aria-labelledby="leg-patterns-h">
          <div className="module-head">
            <h2 id="leg-patterns-h">{m.legislature.patternsTitle(k)}</h2>
            <p className="module-sub">{m.legislature.patternsSub}</p>
          </div>
          {/* Häppchen «Legislatur» bei den Mustern, nie im Kopf (Tafel IALegislatur) */}
          <LegislaturNugget council={report.council} legislature={legNumber} />
          <PatternSessions groups={groups} items={patterns.items} perSession={perSession} titleOf={titleOf} axisOf={axisOf} />
          <p className="note">
            {darkNote} {m.legislature.dashed(report.minVotes)} {m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}
          </p>
        </section>
      )}

      <section className="leg-card" aria-labelledby="leg-unity-h">
        <div className="module-head">
          <h2 id="leg-unity-h">{m.legislature.unityTitle}</h2>
          <p className="module-sub">{m.legislature.unitySub}</p>
        </div>
        <UnityBars report={report} />
      </section>

      <div className="leg-grid">
        {perSession.length > 0 && (
          <section className="leg-card" aria-labelledby="leg-cross-h">
            <div className="module-head">
              <h2 id="leg-cross-h">{m.legislature.crossTitle}</h2>
              {crossShare != null && <p className="module-sub">{m.legislature.crossSub(pct(crossShare))}</p>}
            </div>
            <CrossTrend perSession={perSession} value={crossShare} titleOf={titleOf} axisOf={axisOf} />
            <p className="note">
              {darkNote}
              {crossScale && ` ${m.legislature.crossRange(m.scale.range(pct(crossScale.min), pct(crossScale.max)))}`}
            </p>
          </section>
        )}
        {(report.topicFields?.fields.length ?? 0) > 0 && (
          <section className="leg-card" aria-labelledby="leg-topics-h">
            <div className="module-head">
              <h2 id="leg-topics-h">{m.legislature.topicsTitle}</h2>
              <p className="module-sub">{m.legislature.topicsSub}</p>
            </div>
            <TopicCounts report={report} />
          </section>
        )}
      </div>

      <section className="leg-card" aria-labelledby="leg-pairs-h">
        <div className="module-head">
          <h2 id="leg-pairs-h">{m.legislature.pairsTitle}</h2>
          <p className="module-sub">{m.legislature.pairsSub}</p>
        </div>
        <AgreementLadder report={report} />
        {groups[0] && (
          <p className="leg-more">
            <Link href={groupPath(lang, council, scope, groups[0].code)}>{m.legislature.toGroup} →</Link>
          </p>
        )}
      </section>

      {groups.length > 0 && (
        <section id="groups" className="b-block" aria-labelledby="leg-groups-h">
          <div className="b-block-head">
            <div>
              <h2 id="leg-groups-h">{m.bilanz.groupsTitle}</h2>
              <p className="b-sub">{m.bilanz.groupsSub}</p>
            </div>
          </div>
          <ul className="ia-groups">
            {groups.map((g) => (
              <li key={g.code}>
                <Link href={groupPath(lang, council, scope, g.code)}>
                  <span className="ia-sw" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                  {pick(g.abbr, lang)}
                  <span aria-hidden="true"> →</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="b-block b-more">
        <Link className="workshop-teaser" href={workshopPath(lang, council, scope)}>
          <span className="wt-kicker">{m.workshopTeaser.kicker}</span>
          <span className="wt-title">{m.workshopTeaser.titleLeg}</span>
          <span className="wt-text">{m.workshopTeaser.text}</span>
          <span className="wt-cta">{m.workshopTeaser.cta} →</span>
        </Link>
      </section>
    </main>
  )
}
