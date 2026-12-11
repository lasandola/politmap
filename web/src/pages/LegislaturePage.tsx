import type { AggregateHead, ScopeIndex } from '../data/types'
import { formatMonthYear, pct, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { DataStatus } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { orderedGroups } from '../lib/groups'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, groupPath, reportPath } from '../lib/route'
import { seasonOf, sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { headlineItems, headlineText, useHeadline } from '../lib/useHeadline'
import { AgreementLadder } from '../viz/AgreementLadder'
import { CrossTrend } from '../viz/CrossTrend'
import { LegislaturNugget } from '../viz/NuggetPlaces'
import type { IndexedSession } from '../viz/Timeline'
import { PatternGlyph } from '../viz/PatternGlyph'
import { PatternSessions } from '../viz/PatternSessions'
import { TopicCounts } from '../viz/TopicCounts'
import { UnityBars } from '../viz/UnityBars'

interface Props {
  report: AggregateHead
  council: CouncilSlug
  scope: string // z. B. leg52
  sessions: IndexedSession[] // beide Räte, für Titel der Sessionen
}

// Legislatur als Zeitraum der Bilanz (Vision PR 4): Schlagzeile aus Vorlage, die Muster Session für
// Session (V9), lagerübergreifend pro Session mit Linie der Legislatur und Spannweite aus dem Export,
// der andere Rat als Hinweis, Themenfelder nur als Anzahl, Fraktionspaare und Geschlossenheit.
// Alle Werte aus dem Legislaturexport (Verlauf perSession) und dem Index des anderen Rats.
export function LegislaturePage({ report, council, scope, sessions }: Props) {
  const { lang, m } = useI18n()
  const groups = orderedGroups(report)
  const patterns = patternsOf(report)
  const headline = useHeadline(report, patterns)
  const k = patterns?.items.length ?? 0
  const counted = report.totals.counted
  const provisional = report.status === 'provisional'
  const legLabel = m.scope.legislatureN(report.legislature ?? Number(scope.slice(3)))
  const period = provisional
    ? m.legislature.since(formatMonthYear(report.start, m))
    : m.legislature.span(formatMonthYear(report.start, m), formatMonthYear(report.end, m))

  const h = report.headline
  const headGlyphs = headlineItems(h, patterns?.items ?? [])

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
  const lastPoint = perSession.at(-1)
  const darkNote = lastPoint ? m.legislature.dark(titleOf(lastPoint.sessionId), lastPoint.status === 'provisional') : ''
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const crossShare = report.belowMinimum ? null : (cross?.share ?? null)
  const crossScale = report.crossCampScale ?? null

  const other: CouncilSlug = council === 'nr' ? 'sr' : 'nr'
  const otherIndex = useCouncilIndex(other)
  const otherLeg = otherIndex?.legislatures.find((l) => l.number === report.legislature)

  return (
    <main className="page legislature wrap" id="main">
      <section className="b-head" aria-labelledby="leg-h">
        <Breadcrumbs items={[{ label: m.crumbs.report(m.council[report.council], legLabel) }]} />
        <DataStatus report={report} />
        {/* Rat am Titel (11.12.2026, Tafel IALegislatur), nicht mehr im Auswahlband */}
        <div className="ia-title">
          <p className="kicker">{m.legislature.kicker(m.council[report.council], legLabel, period)}</p>
          <CouncilSwitch council={council} scope={scope} />
        </div>
        <div className="b-headline">
          <h1 id="leg-h">{headline}</h1>
          {headGlyphs.length > 0 && (
            <div className="b-glyphs">
              {headGlyphs.map((it) => (
                <PatternGlyph key={it.index} groups={groups} majority={it.majority} size="head" labels />
              ))}
            </div>
          )}
        </div>
        <p className="b-top-business">
          {m.legislature.lead(report.sessions?.length ?? perSession.length, counted)}{' '}
          {patterns?.coverage.share != null && !report.belowMinimum ? m.legislature.leadCoverage(pct(patterns.coverage.share), k) : ''}
        </p>
        <LegislaturNugget council={report.council} legislature={report.legislature ?? Number(scope.slice(3))} />
      </section>

      {patterns && perSession.length > 0 && (
        <section className="leg-card" aria-labelledby="leg-patterns-h">
          <div className="module-head">
            <h2 id="leg-patterns-h">{m.legislature.patternsTitle(k)}</h2>
            <p className="module-sub">{m.legislature.patternsSub}</p>
          </div>
          <PatternSessions groups={groups} items={patterns.items} perSession={perSession} titleOf={titleOf} axisOf={axisOf} />
          <p className="note">
            {darkNote} {m.legislature.dashed(report.minVotes)} {m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}
          </p>
        </section>
      )}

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

      <section className="leg-card" aria-labelledby="leg-unity-h">
        <div className="module-head">
          <h2 id="leg-unity-h">{m.legislature.unityTitle}</h2>
          <p className="module-sub">{m.legislature.unitySub}</p>
        </div>
        <UnityBars report={report} />
      </section>

      {otherLeg && otherIndex && <OtherCouncil leg={otherLeg} index={otherIndex} council={other} />}
    </main>
  )
}

// Der andere Rat derselben Legislatur: Schlagzeile aus seinem Index, Fraktionsnamen aus seiner
// jüngsten Session. Link zu seiner Legislatur.
function OtherCouncil({
  leg,
  index,
  council,
}: {
  leg: ScopeIndex['legislatures'][number]
  index: ScopeIndex
  council: CouncilSlug
}) {
  const { lang, m } = useI18n()
  const counted = leg.counted ?? 0
  // Namen und Folge der Fraktionen aus dem anderen Rat selbst (jüngste Session der Legislatur),
  // nicht aus diesem Export: dem Ständerat fehlt die GLP (Supervision BX2). Bis sie geladen
  // sind, nur die Anzahl.
  const latest = leg.sessions.at(-1)?.id ?? null
  const otherLoad = useReportHead(latest)
  const otherGroups = otherLoad?.state === 'ready' ? otherLoad.data.groups : null
  const text = leg.patterns && otherGroups
    ? headlineText(
        {
          counted,
          minVotes: index.minVotes,
          belowMinimum: counted < index.minVotes,
          provisional: leg.status === 'provisional',
          headline: leg.headline,
          items: leg.patterns.items,
          otherMaxCount: leg.patterns.other.maxCount,
          groups: otherGroups,
        },
        lang,
        m,
      )
    : null
  const name = m.council[council === 'nr' ? 'NR' : 'SR']
  return (
    <aside className="leg-other" aria-labelledby="leg-other-h">
      <p className="kicker" id="leg-other-h">
        {m.legislature.otherTitle(name, m.scope.legislatureN(leg.number))}
      </p>
      <p className="leg-other-headline">{text ?? m.legislature.otherCounted(counted)}</p>
      <p className="note">{m.legislature.otherNote}</p>
      <p className="leg-more">
        <Link href={reportPath(lang, council, `leg${leg.number}`)}>{m.legislature.toOther(name)} →</Link>
      </p>
    </aside>
  )
}
