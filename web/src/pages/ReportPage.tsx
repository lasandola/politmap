import { useEffect } from 'react'
import type { SessionReport } from '../data/types'
import { pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { EmbedFrame, EmbedMissing } from '../layout/Embed'
import { type ShareContext, useEmbed } from '../layout/embedSlot'
import { patternSentence } from '../lib/shareSentence'
import { PeriodPicker } from '../layout/PeriodPicker'
import { councilCrumbs } from '../lib/crumbs'
import { withStand } from '../lib/dataStatus'
import { deckLead } from '../lib/deckText'
import { useSwitchAnnounce } from '../lib/glide'
import { groupColor, orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { patternsOf, usePatternParam } from '../lib/patterns'
import { type CouncilSlug, groupPath, navigate, reportPath, sectionPath, splitSessionId, workshopPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { activeTopic, businessCount, topicChoices, useTopicParam } from '../lib/topics'
import { TopicPick } from '../viz/Topics'
import { filterSearch } from '../lib/voteFilter'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { BusinessCards } from '../viz/BusinessCards'
import { MajorityFigure, Nugget, ReiseFigure } from '../viz/Nugget'
import { MajorityShare } from '../viz/MajorityShare'
import { seatsSourceOf } from '../lib/seatsSource'
import { PatternRows } from '../viz/PatternRows'
import { SessionDeck } from '../viz/SessionDeck'
import type { IndexedSession } from '../lib/sessions'

// Anker der früheren Detailgrafiken: Sie stehen jetzt in der Werkstatt, geteilte Links führen dorthin
const MOVED = ['by-type', 'calculator', 'axis', 'axis-experts', 'cohesion', 'flow', 'guide']

// Ratsseite einer Session (Tafel DSRat): roter Kopf mit Titel und Rat-Schalter, rechts die Aussagen
// als weisse Karte (Folien mit Halbrund und Vergleich), darunter die Zeitraum-Pillen; dann die vier
// Muster (Klasse kpis: Überwachung und Rauchtest), Entscheide nach Geschäft mit dem Themenfeld, die
// Fraktionen, Weiter. Ablauf, geführter Einstieg und alle
// Detailgrafiken stehen in der Werkstatt. Häppchen nie im Kopf, höchstens eines je Abschnitt:
// «Mehrheit» bei den Mustern, «Reise» bei den Geschäften.
// title: Titel der Seite aus App.tsx (wie document.title)
export function ReportPage({ report, sessions, title: pageTitle }: { report: SessionReport; sessions: IndexedSession[]; title: string }) {
  const { lang, m } = useI18n()
  const patterns = patternsOf(report)
  const groups = orderedGroups(report)
  const [selectedParam, setSelected] = usePatternParam()
  const selected = patterns && selectedParam != null && patterns.items.some((it) => it.index === selectedParam) ? selectedParam : null
  const [topicParam, setTopic] = useTopicParam()
  const topic = activeTopic(report, topicParam)

  const { council: councilSlug, scope } = splitSessionId(report.id)
  const council = m.council[report.council]
  const title = sessionTitle(report, lang, m)
  const counted = report.totals.counted
  const below = report.belowMinimum
  const workshop = workshopPath(lang, councilSlug, scope)
  const votesList = sectionPath(lang, 'votes', councilSlug, scope)
  // Sitze einer früheren Session stammen aus der neusten Session der Legislatur (M2.3)
  const seatsFrom = seatsSourceOf(report)
  const seatsSession = seatsFrom ? sessions.find((x) => x.id === seatsFrom) : undefined
  const seatsNote = seatsSession ? m.intro.seatsAsOf(sessionTitle(seatsSession, lang, m)) : null

  // Geteilte Links auf frühere Detailgrafiken (#axis, #cohesion …) öffnen die Werkstatt
  useEffect(() => {
    const hash = decodeURIComponent(location.hash.slice(1))
    if (MOVED.includes(hash)) navigate(`${workshop}#${hash}`, true)
  }, [workshop])

  // Ohne Muster (keine gezählte Abstimmung, ältere Exporte): kurze Zeile mit Ziffern für .kpis
  const total = report.totals.votes
  const near = report.votes.filter((v) => v.filtered && v.filterReason !== 'tie').length
  const tie = report.votes.filter((v) => v.filtered && v.filterReason === 'tie').length
  const k = patterns?.items.length ?? 0
  // Balken der Kleingrafiken aus dem Rats-Index (11.12.2026); ohne Index Bereichsbalken
  const index = useCouncilIndex(councilSlug)
  const leg = index?.legislatures.find((l) => l.number === report.legislature)
  const perSession = leg?.perSession ?? null

  // Weiter: anderer Rat in derselben Session, vorherige Session dieses Rats (aus den Rats-Indexen)
  const other: CouncilSlug = councilSlug === 'nr' ? 'sr' : 'nr'
  const otherIndex = useCouncilIndex(other)
  const otherSession = otherIndex?.legislatures.flatMap((l) => l.sessions).find((s) => s.id === `${other}-${scope}`)
  const ownSessions = (index?.legislatures.flatMap((l) => l.sessions) ?? []).filter((s) => s.start < report.start)
  const prev = ownSessions.length ? ownSessions.reduce((a, b) => (b.start > a.start ? b : a)) : null
  // Kopf zur Laufzeit (nur die neuste Session pro Rat ist vorgerendert; deren Kopf bleibt, lib/pageHead.ts).
  // Beschreibung: Satz der ersten Folie wie beim Vorrendern, ohne Folien der Titel der Karte; mit Stand
  // bei vorläufigen Zahlen. ?muster= und ?thema= heben nur hervor: Canonical auf die Adresse ohne Query.
  usePageHead({
    lang,
    path: `${councilSlug}/${scope}/`,
    title: pageTitle,
    description: withStand(deckLead({ ...report, groups }, patterns, lang, m) ?? m.bilanz.kicker(council, title), [report], m),
  })
  // Ohne Folien sagt die Live-Region nach einem Wechsel den Satz der leeren Karte (sonst die Folien)
  useSwitchAnnounce(counted > 0 ? null : m.motion.switched(council, title, m.bilanz.headlineNone))

  // Teilen-Menü und Einbettung der Muster (M2.2)
  const embed = useEmbed()
  const share: ShareContext = { page: 'report', period: title, councils: council, heads: [report], source: report.source, note: 'session' }
  const patternsSection = patterns && (
    <PageSection id="patterns" title={m.patterns.title(k)} sub={m.patterns.subCounted(counted)} menu={{ ctx: share, sentence: patternSentence({ ...report, groups }, patterns, lang, m) }}>
      {/* Wer war wie oft in der Mehrheit? Über der Musterliste, aus majorityShare des Berichts; darunter
          der Zwischentitel der Musterliste wie in der Legislaturkarte (CouncilPatternCard) */}
      {report.majorityShare?.length > 0 && (
        <>
          <div className="card card-l rd-pad rd-ms-card">
            <MajorityShare groups={groups} shares={report.majorityShare} below={below} />
          </div>
          <h3 className="rd-h3 rd-prow-h">{m.majorityShare.listTitle}</h3>
        </>
      )}
      {/* Klasse kpis: Überwachung und Rauchtest verlangen hier mindestens eine Ziffer, vorgerendert
          und live gleich (Anzahl und Anteil je Muster aus dem Export) */}
      <div className="kpis rd-pkpis">
        <PatternRows report={report} patterns={patterns} groups={groups} selected={selected} onSelect={setSelected} countHref={(i) => `${votesList}?muster=${i + 1}`} />
      </div>
      <p className="b-note rd-pnote">
        {m.patterns.other(patterns.other.count, patterns.other.combinations)}
        {!below && patterns.items.some((it) => it.scale) && ` ${m.patterns.bandNote(patterns.items.some((it) => it.scale?.basis === 'previous_legislature'))}`}
      </p>
      {report.councilSeats.total > 0 && <Nugget id="mehrheit" figure={() => <MajorityFigure total={report.councilSeats.total} council={report.council} />} />}
    </PageSection>
  )
  if (embed) return patternsSection ? <EmbedFrame ctx={share} anchor={embed}>{patternsSection}</EmbedFrame> : <EmbedMissing />

  return (
    <main className="page rd-page rd-report" id="main">
      <PageHero
        id="b-h"
        crumbs={councilCrumbs(lang, m, report, councilSlug, scope)}
        tags={<StandCapsule heads={[report]} />}
        title={m.bilanz.kicker(council, title)}
        titleAside={<CouncilSwitch council={councilSlug} scope={scope} />}
        lead={<PeriodPicker kind="report" sessions={sessions} scope={scope} council={councilSlug} name={title} />}
        aside={
          counted > 0 ? (
            <SessionDeck
              report={report}
              patterns={patterns}
              groups={groups}
              perSession={perSession}
              indexItems={leg?.patterns?.items ?? null}
              countHref={(majority) => `${votesList}${filterSearch({ majority })}`}
              council={councilSlug}
              announce={{ council, period: title }}
              seatsNote={seatsNote}
            />
          ) : (
            <div className="card card-l rd-hero-empty">
              <h2 className="bk-h bk-lead">{m.bilanz.headlineNone}</h2>
            </div>
          )
        }
      />

      {!patterns && (
        <div className="wrap rd-facts">
          {/* Klasse kpis: Überwachung und Rauchtest verlangen eine Ziffer, auch ohne Muster */}
          <p className="kpis rd-kpis-note">
            {counted > 0 ? `${counted} ${m.bilanz.counted}. ` : ''}
            {m.bilanz.countedNote(total, near, tie)}
          </p>
        </div>
      )}

      {patternsSection}

      <PageSection id="businesses" title={m.cards.title} sub={m.cards.introOrder} tone="grey" head={<TopicSelect report={report} topic={topic} onChange={setTopic} />}>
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

// Themenfeld im Kopf von «Entscheide nach Geschäft»: hebt die Geschäfte dieses Felds nur hervor,
// die Zahlen gelten für alle Themen. Gleicher Parameter wie überall (?thema=…). Felder in der Folge
// von topics.yaml, nur solche mit Geschäften (und das gewählte). Pille mit Karte wie die Listen
// (Entwurf ZeitraumWahl, 20.12.2026).
function TopicSelect({ report, topic, onChange }: { report: SessionReport; topic: string | null; onChange: (id: string | null) => void }) {
  const { lang, m } = useI18n()
  return <TopicPick fields={topicChoices(report, lang)} total={businessCount(report)} topic={topic} onChange={onChange} hint={`${m.topics.tileHint} ${m.scope.topicCountHint}`} />
}
