import { type ReactNode, useEffect } from 'react'
import type { SessionReport } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { DataStatus } from '../layout/DataStatus'
import { Disclosure } from '../layout/Disclosure'
import { Link } from '../layout/Link'
import { available } from '../lib/compat'
import { councilCrumbs } from '../lib/crumbs'
import { groupColor, orderedGroups } from '../lib/groups'
import { patternsOf, usePatternParam } from '../lib/patterns'
import { groupPath, navigate, sectionPath, splitSessionId, workshopPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { activeTopic, useTopicParam } from '../lib/topics'
import { useReveal } from '../lib/useReveal'
import { barValues } from '../lib/deck'
import { ruleValues } from '../lib/rulesView'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { BusinessCards } from '../viz/BusinessCards'
import { CompareBars } from '../viz/CompareBars'
import { GuidedIntro } from '../viz/GuidedIntro'
import { Nugget, ReiseFigure } from '../viz/Nugget'
import { PatternRows } from '../viz/PatternRows'
import { SessionDeck } from '../viz/SessionDeck'
import { SessionFlow } from '../viz/SessionFlow'
import { CellLegend } from '../viz/VoteCell'

// Anker der früheren Detailgrafiken: Sie stehen jetzt in der Werkstatt, geteilte Links führen dorthin
const MOVED = ['by-type', 'calculator', 'axis', 'axis-experts', 'cohesion']

function Kpi({ value, label, children, note }: { value: string; label: string; children?: ReactNode; note: ReactNode }) {
  return (
    <div className="kpi">
      <p className="kpi-top">
        <span className="kpi-value">{value}</span>
        <span className="kpi-label">{label}</span>
      </p>
      {children}
      {note && <p className="kpi-note">{note}</p>}
    </div>
  )
}

// Bilanz einer Session nach der neuen Vision (7.12.2026): Kopf als Folienfolge mit fester
// Faktenzeile (PLAN M3.10, 11.12.2026), die vier Muster, Entscheide nach Geschäft, Ablauf, die
// Fraktionen (Tafel IARat, 11.12.2026). Alle Detailgrafiken stehen in der Werkstatt. Häppchen nie
// im Kopf: «Session» steht auf der Session-Seite, hier nur «Reise» bei den Geschäften.
export function ReportPage({ report }: { report: SessionReport }) {
  const { lang, m } = useI18n()
  const patterns = patternsOf(report)
  const groups = orderedGroups(report)
  const [selectedParam, setSelected] = usePatternParam()
  const selected = patterns && selectedParam != null && patterns.items.some((it) => it.index === selectedParam) ? selectedParam : null
  const [topicParam] = useTopicParam()
  const topic = activeTopic(report, topicParam)
  const { open, toggle } = useReveal(['guide'])

  const { council: councilSlug, scope } = splitSessionId(report.id)
  const council = m.council[report.council]
  const title = sessionTitle(report, lang, m)
  const counted = report.totals.counted
  const below = report.belowMinimum
  const workshop = workshopPath(lang, councilSlug, scope)

  // Geteilte Links auf frühere Detailgrafiken (#axis, #cohesion …) öffnen die Werkstatt
  useEffect(() => {
    const hash = decodeURIComponent(location.hash.slice(1))
    if (MOVED.includes(hash)) navigate(`${workshop}#${hash}`, true)
  }, [workshop])

  // Geschäft mit den meisten gezählten Abstimmungen: Faktenkarte 3 (Spec Bilanz-Kopf, Abschnitt 6)
  const tb = report.topBusiness
  const bizLabel = (id: number) => {
    // Leerraum am Rand des amtlichen Titels kürzen, der Wortlaut bleibt (Supervision BT5)
    const b = report.businesses?.[String(id)]
    return b ? `${b.number} ${pick(b.title, lang).trim()}` : String(id)
  }
  // Kennzahlen
  const total = report.totals.votes
  const near = report.votes.filter((v) => v.filtered && v.filterReason !== 'tie').length
  const tie = report.votes.filter((v) => v.filtered && v.filterReason === 'tie').length
  const k = patterns?.items.length ?? 0
  const cov = patterns?.coverage
  // Balken der Kleingrafiken aus dem Rats-Index (11.12.2026); ohne Index Bereichsbalken
  const index = useCouncilIndex(councilSlug)
  const leg = index?.legislatures.find((l) => l.number === report.legislature)
  const perSession = leg?.perSession ?? null
  const rules = ruleValues(report.source)
  const scaleDigits = rules.scaleDigits
  const minSessions = rules.scaleMinSessions
  const has = available(report)
  const exampleVote = has.guide ? report.votes.find((v) => v.id === report.exampleVote?.voteId) : undefined

  return (
    <main className="page bilanz wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="b-h">
        <Breadcrumbs items={councilCrumbs(lang, m, report, councilSlug, scope)} />
        <DataStatus report={report} />
        {/* Rat am Titel (11.12.2026, Tafel IARat), nicht mehr im Auswahlband */}
        <div className="ia-title">
          <h1 id="b-h" className="bk-h1">
            {m.bilanz.kicker(council, title)}
          </h1>
          <CouncilSwitch council={councilSlug} scope={scope} />
        </div>
        {counted > 0 && <p className="bk-core">{m.deck.core}</p>}
        {counted > 0 ? (
          <SessionDeck report={report} patterns={patterns} groups={groups} perSession={perSession} indexItems={leg?.patterns?.items ?? null} />
        ) : (
          <h2 className="bk-h bk-lead">{m.bilanz.headlineNone}</h2>
        )}

        {/* Faktenzeile: fest ausserhalb der Folien, enthält immer eine Ziffer (Überwachung, Rauchtest) */}
        <div className="kpis b-kpis" role="group" aria-label={m.sections.overview}>
          <Kpi value={String(counted)} label={m.bilanz.counted} note={m.bilanz.countedNote(total, near, tie)} />
          {cov && counted > 0 && (
            <Kpi value={m.bilanz.of(cov.count, counted)} label={m.bilanz.coverage(k)} note={below ? m.bilanz.belowNote(report.minVotes) : m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}>
              <CompareBars
                value={cov.scale?.value ?? cov.share}
                scale={cov.scale}
                bars={barValues(cov.scale, perSession, (p) => p.coverage.share, scaleDigits)}
                provisional={report.status === 'provisional'}
                belowMinimum={below}
                minSessions={minSessions}
                size="card"
              />
            </Kpi>
          )}
          {tb && counted > 0 && (
            <Kpi
              value={tb.tiedWith.length ? m.deck.eachOf(tb.counted, counted) : m.bilanz.of(tb.counted, counted)}
              label={m.deck.topLabel}
              note={
                tb.tiedWith.length ? (
                  m.bilanz.topBusinessTied(listJoin([tb.businessId, ...tb.tiedWith].map(bizLabel), m), tb.counted, counted)
                ) : (
                  <a href={`#biz-${tb.businessId}`}>{bizLabel(tb.businessId)}</a>
                )
              }
            />
          )}
        </div>

        {exampleVote && (
          <div className="guide-wrap">
            <Disclosure
              id="guide"
              label={m.guide.label}
              finding={m.guide.finding}
              open={open.has('guide')}
              onToggle={() => toggle('guide')}
              icon={<GuideIcon />}
              showLabel={m.guide.start}
            >
              <GuidedIntro report={report} vote={exampleVote} />
            </Disclosure>
          </div>
        )}
      </section>

      {patterns && (
        <section id="patterns" className="b-block" aria-labelledby="patterns-h">
          <div className="b-block-head">
            <div>
              <h2 id="patterns-h">{m.patterns.title(k)}</h2>
              <p className="b-sub">{m.patterns.sub}</p>
            </div>
            <details className="b-howto">
              <summary>{m.patterns.howTo}</summary>
              <p>{m.patterns.howToText}</p>
              {/* Abschnitte der Methode (PR 90): #patterns und #scale */}
              <p className="b-howto-links">
                <Link href={`${sectionPath(lang, 'method')}#patterns`}>{m.patterns.toMethodPatterns}</Link>
                <Link href={`${sectionPath(lang, 'method')}#scale`}>{m.patterns.toMethodScale}</Link>
              </p>
            </details>
          </div>
          <PatternRows report={report} patterns={patterns} groups={groups} selected={selected} onSelect={setSelected} />
          <p className="b-note">{m.patterns.other(patterns.other.count, patterns.other.combinations)}</p>
        </section>
      )}

      <section id="businesses" className="b-block" aria-labelledby="businesses-h">
        <div className="b-block-head">
          <div>
            <h2 id="businesses-h">{m.cards.title}</h2>
            <p className="b-sub">{m.cards.intro(new Set(report.votes.filter((v) => !v.filtered && v.businessId != null).map((v) => v.businessId)).size)}</p>
          </div>
          <CellLegend
            labels={{
              label: m.flow.legendLabel,
              cross: m.flow.legendCross,
              one: m.flow.legendOne,
              undetermined: report.votes.some((v) => !v.filtered && v.coalitionType === 'undetermined') ? m.flow.legendUndetermined : undefined,
              filtered: m.flow.legendFiltered,
              final: report.votes.some((v) => v.voteType === 'final') ? m.flow.legendFinal : undefined,
            }}
          />
        </div>
        <Nugget id="reise" figure={() => <ReiseFigure />} />
        <BusinessCards report={report} patterns={patterns} groups={groups} selected={selected} topic={topic} />
      </section>

      <section id="flow" className="b-block" aria-labelledby="flow-h">
        <div className="b-block-head">
          <div>
            <h2 id="flow-h">{m.flow.title}</h2>
            <p className="b-sub">{m.flow.intro}</p>
          </div>
        </div>
        <SessionFlow report={report} selected={selected} topic={topic} />
      </section>

      {groups.length > 0 && (
        <section id="groups" className="b-block" aria-labelledby="groups-h">
          <div className="b-block-head">
            <div>
              <h2 id="groups-h">{m.bilanz.groupsTitle}</h2>
              <p className="b-sub">{m.bilanz.groupsSub}</p>
            </div>
          </div>
          <ul className="ia-groups">
            {groups.map((g) => (
              <li key={g.code}>
                <Link href={groupPath(lang, councilSlug, scope, g.code)}>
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
        <Link className="workshop-teaser" href={workshop}>
          <span className="wt-kicker">{m.workshopTeaser.kicker}</span>
          <span className="wt-title">{m.workshopTeaser.title}</span>
          <span className="wt-text">{m.workshopTeaser.text}</span>
          <span className="wt-cta">{m.workshopTeaser.cta} →</span>
        </Link>
      </section>

      {report.excludedGroups?.length > 0 && (
        <p className="note">
          {m.excluded(report.excludedGroups.map((g) => `${g.abbr ? pick(g.abbr, lang) : g.code} (${g.members})`).join(', '))}
        </p>
      )}
    </main>
  )
}

// Bild vor dem Einstieg: vier Schritte als Punkte auf einem kleinen Halbrund (rein dekorativ)
function GuideIcon() {
  const pts = [0.92, 0.64, 0.36, 0.08].map((t) => ({ x: 28 + 22 * Math.cos(Math.PI * t), y: 30 - 22 * Math.sin(Math.PI * t) }))
  return (
    <svg width="70" height="45" viewBox="0 0 56 36">
      <path d="M6 30 A22 22 0 0 1 50 30" fill="none" stroke="currentColor" strokeOpacity={0.25} strokeWidth={1.5} />
      {pts.map((p, i) => (
        <circle key={i} cx={p.x} cy={p.y} r={i === 0 ? 5 : 4} fill={i === 0 ? 'currentColor' : 'var(--hero-bg)'} stroke="currentColor" strokeWidth={1.5} />
      ))}
    </svg>
  )
}
