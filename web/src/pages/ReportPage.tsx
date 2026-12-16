import { type ReactNode, useEffect } from 'react'
import type { SessionReport } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { NumLink } from '../layout/NumLink'
import { councilCrumbs } from '../lib/crumbs'
import { groupColor, orderedGroups } from '../lib/groups'
import { patternsOf, usePatternParam } from '../lib/patterns'
import { type CouncilSlug, groupPath, navigate, reportPath, sectionPath, splitSessionId, workshopPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { activeTopic, useTopicParam } from '../lib/topics'
import { barValues } from '../lib/deck'
import { ruleValues } from '../lib/rulesView'
import { filterSearch } from '../lib/voteFilter'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { BusinessCards } from '../viz/BusinessCards'
import { CompareBars } from '../viz/CompareBars'
import { MajorityFigure, Nugget, ReiseFigure } from '../viz/Nugget'
import { PatternRows } from '../viz/PatternRows'
import { SessionDeck } from '../viz/SessionDeck'

// Anker der früheren Detailgrafiken: Sie stehen jetzt in der Werkstatt, geteilte Links führen dorthin
const MOVED = ['by-type', 'calculator', 'axis', 'axis-experts', 'cohesion', 'flow', 'guide']

// href: Liste genau der Abstimmungen, die die Zahl zählt (lib/voteFilter.ts)
function Kpi({ value, label, children, note, href, title }: { value: string; label: string; children?: ReactNode; note: ReactNode; href?: string | null; title?: string }) {
  return (
    <div className="kpi">
      <p className="kpi-top">
        {href ? (
          <Link className="kpi-value num-link" href={href} title={title}>
            {value}
          </Link>
        ) : (
          <span className="kpi-value">{value}</span>
        )}
        <span className="kpi-label">{label}</span>
      </p>
      {children}
      {note && <p className="kpi-note">{note}</p>}
    </div>
  )
}

// Ratsseite einer Session (Tafel DSRat): roter Kopf mit Titel und Rat-Schalter, rechts die Aussagen
// als weisse Karte (Folien mit Halbrund und Vergleich); feste Faktenzeile darunter (Überwachung), die
// vier Muster, Entscheide nach Geschäft, die Fraktionen, Weiter. Ablauf, geführter Einstieg und alle
// Detailgrafiken stehen in der Werkstatt. Häppchen nie im Kopf, höchstens eines je Abschnitt:
// «Mehrheit» bei den Mustern, «Reise» bei den Geschäften.
export function ReportPage({ report }: { report: SessionReport }) {
  const { lang, m } = useI18n()
  const patterns = patternsOf(report)
  const groups = orderedGroups(report)
  const [selectedParam, setSelected] = usePatternParam()
  const selected = patterns && selectedParam != null && patterns.items.some((it) => it.index === selectedParam) ? selectedParam : null
  const [topicParam] = useTopicParam()
  const topic = activeTopic(report, topicParam)

  const { council: councilSlug, scope } = splitSessionId(report.id)
  const council = m.council[report.council]
  const title = sessionTitle(report, lang, m)
  const counted = report.totals.counted
  const below = report.belowMinimum
  const workshop = workshopPath(lang, councilSlug, scope)
  const votesList = sectionPath(lang, 'votes', councilSlug, scope)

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

  // Weiter: anderer Rat in derselben Session, vorherige Session dieses Rats (aus den Rats-Indexen)
  const other: CouncilSlug = councilSlug === 'nr' ? 'sr' : 'nr'
  const otherIndex = useCouncilIndex(other)
  const otherSession = otherIndex?.legislatures.flatMap((l) => l.sessions).find((s) => s.id === `${other}-${scope}`)
  const ownSessions = (index?.legislatures.flatMap((l) => l.sessions) ?? []).filter((s) => s.start < report.start)
  const prev = ownSessions.length ? ownSessions.reduce((a, b) => (b.start > a.start ? b : a)) : null

  return (
    <main className="page rd-page rd-report" id="main">
      <PageHero
        id="b-h"
        crumbs={councilCrumbs(lang, m, report, councilSlug, scope)}
        tags={<StandCapsule heads={[report]} />}
        title={m.bilanz.kicker(council, title)}
        titleAside={<CouncilSwitch council={councilSlug} scope={scope} />}
        aside={
          counted > 0 ? (
            <SessionDeck
              report={report}
              patterns={patterns}
              groups={groups}
              perSession={perSession}
              indexItems={leg?.patterns?.items ?? null}
              countHref={(majority) => `${votesList}${filterSearch({ majority })}`}
            />
          ) : (
            <div className="card card-l rd-hero-empty">
              <h2 className="bk-h bk-lead">{m.bilanz.headlineNone}</h2>
            </div>
          )
        }
      />

      <div className="wrap rd-facts">
        {/* Faktenzeile: fest ausserhalb der Folien, enthält immer eine Ziffer (Überwachung, Rauchtest) */}
        <div className="kpis b-kpis" role="group" aria-label={m.sections.overview}>
          <Kpi value={String(counted)} label={m.bilanz.counted} note={m.bilanz.countedNote(total, near, tie)} href={counted > 0 ? `${votesList}${filterSearch({ counted: true })}` : null} title={m.rd.filter.toList(counted)} />
          {cov && counted > 0 && (
            <Kpi
              value={m.bilanz.of(cov.count, counted)}
              label={m.bilanz.coverage(k)}
              href={cov.count > 0 ? `${votesList}?muster=alle` : null}
              title={m.rd.filter.toList(cov.count)}
              note={
                below ? (
                  m.bilanz.belowNote(report.minVotes)
                ) : (
                  <NumLink
                    text={m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}
                    n={patterns.other.count}
                    href={patterns.other.count > 0 ? `${votesList}?muster=rest&gezaehlt=1` : null}
                  />
                )
              }
            >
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
              href={tb.tiedWith.length ? null : `${votesList}${filterSearch({ business: tb.businessId, counted: true })}`}
              title={m.rd.filter.toList(tb.counted)}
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
      </div>

      {patterns && (
        <PageSection
          id="patterns"
          title={m.patterns.title(k)}
          sub={m.patterns.subCounted(counted)}
        >
          <PatternRows report={report} patterns={patterns} groups={groups} selected={selected} onSelect={setSelected} countHref={(i) => `${votesList}?muster=${i + 1}`} />
          <p className="b-note rd-pnote">
            {m.patterns.other(patterns.other.count, patterns.other.combinations)}
            {!below && patterns.items.some((it) => it.scale) && ` ${m.patterns.bandNote(patterns.items.some((it) => it.scale?.basis === 'previous_legislature'))}`}
          </p>
          {report.councilSeats.total > 0 && <Nugget id="mehrheit" figure={() => <MajorityFigure total={report.councilSeats.total} council={report.council} />} />}
        </PageSection>
      )}

      <PageSection id="businesses" title={m.cards.title} sub={m.cards.introOrder} tone="grey">
        <BusinessCards report={report} patterns={patterns} groups={groups} selected={selected} topic={topic} />
        <Nugget id="reise" figure={() => <ReiseFigure />} />
      </PageSection>

      {groups.length > 0 && (
        <PageSection id="groups" title={m.bilanz.groupsTitle} sub={m.bilanz.groupsSubSession} share={false}>
          <ul className="rd-gchips">
            {groups.map((g) => (
              <li key={g.code}>
                <Link className="btn btn-secondary" href={groupPath(lang, councilSlug, scope, g.code)}>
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
          {otherSession && (
            <Link className="btn btn-primary" href={reportPath(lang, other, scope)}>
              {m.bilanz.kicker(m.council[other === 'nr' ? 'NR' : 'SR'], title)} <span aria-hidden="true">→</span>
            </Link>
          )}
          {prev && (
            <Link className="btn btn-secondary" href={reportPath(lang, councilSlug, splitSessionId(prev.id).scope)}>
              {m.bilanz.kicker(council, sessionTitle(prev, lang, m))} <span aria-hidden="true">→</span>
            </Link>
          )}
          <Link className="btn btn-tertiary" href={sectionPath(lang, 'votes', councilSlug, scope)}>
            {m.bilanz.allVotes} <span aria-hidden="true">→</span>
          </Link>
          <Link className="btn btn-tertiary" href={workshop}>
            {m.bilanz.workshopShort} <span aria-hidden="true">→</span>
          </Link>
        </div>
        {report.excludedGroups?.length > 0 && (
          <p className="note">
            {m.excluded(report.excludedGroups.map((g) => `${g.abbr ? pick(g.abbr, lang) : g.code} (${g.members})`).join(', '))}
          </p>
        )}
      </PageSection>
    </main>
  )
}
