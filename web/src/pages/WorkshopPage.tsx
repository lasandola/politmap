import { useEffect } from 'react'
import type { WorkshopExplain, WorkshopExplainId } from '../content'
import type { AggregateHead, GroupCode, SessionReport } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { NewHere } from '../layout/NewHere'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { Link } from '../layout/Link'
import { PeriodPicker } from '../layout/PeriodPicker'
import { available } from '../lib/compat'
import { councilCrumbs } from '../lib/crumbs'
import { withStand } from '../lib/dataStatus'
import { abbrOf, abbrs } from '../lib/groups'
import { keptScroll } from '../lib/keep'
import { usePageHead } from '../lib/pageHead'
import { sectionPath, splitSessionId } from '../lib/route'
import { type IndexedSession, sessionTitle } from '../lib/sessions'
import { ruleValues, shareKey } from '../lib/rulesView'
import { seatsSourceOf } from '../lib/seatsSource'
import { AgreementLadder } from '../viz/AgreementLadder'
import { AgreementMatrix, AgreementScale, AxisChart } from '../viz/AxisChart'
import { MajorityCalculator } from '../viz/MajorityCalculator'
import { UnityBars } from '../viz/UnityBars'
import { ScaleBand } from '../viz/ScaleBand'
import { VoteTypeBars } from '../viz/VoteTypeBars'
import { GuidedIntro } from '../viz/GuidedIntro'
import { SessionFlow } from '../viz/SessionFlow'
import { CellLegend } from '../viz/VoteCell'
import { type SpanGroup, SpanChart } from '../viz/method/SpanChart'

const ALT_KEYS = ['center_counts_right', 'center_counts_left', 'center_both_sides'] as const

// Drei kurze Erklärungen unter dem Titel jeder Frage (content/seiten/workshop.json, Redaktion):
// worum es geht, was die Zahl zeigt, wozu sie dient. Danach die bisherige Einleitung zur Rechnung.
// «Wie eine Mehrheit entsteht» erklärt sich selbst und hat keinen Eintrag.
function Explain({ id }: { id: string }) {
  const w = usePages().workshop
  const e: WorkshopExplain | undefined = w.explain[id as WorkshopExplainId]
  if (!e) return null
  return (
    <dl className="ws-explain">
      {(['what', 'says', 'use'] as const).map((k) => (
        <div key={k}>
          <dt>{w.labels[k]}</dt>
          <dd>{e[k]}</dd>
        </div>
      ))}
    </dl>
  )
}

function Question({ id, n, title, intro, children, wide = false }: { id: string; n: number; title: string; intro?: string; children: React.ReactNode; wide?: boolean }) {
  const { m } = useI18n()
  return (
    <section id={id} className={`ws-card${wide ? ' wide' : ''}`} aria-labelledby={`${id}-h`}>
      <p className="ws-kicker">{m.workshop.question(n)}</p>
      <h2 id={`${id}-h`}>{title}</h2>
      <Explain id={id} />
      {intro && <p className="ws-intro">{intro}</p>}
      {children}
    </section>
  )
}

// Werkstatt (neue Vision): alle Zahlen hinter der Bilanz für Fachleute, je eine Frage pro Karte.
// Die Detailgrafiken der bisherigen Bilanz stehen hier; ihre Anker (#axis, #cohesion …) bleiben.
// Auch für eine Legislatur (Teaser der Legislaturseite): gleiche Fragen aus dem Legislaturexport,
// ohne Mehrheitsrechner (er braucht die Sitze und Abstimmungen einer Session).
// title: Titel der Seite aus App.tsx (wie document.title)
export function WorkshopPage({ report, title, sessions }: { report: SessionReport | AggregateHead; title: string; sessions: IndexedSession[] }) {
  const { lang, m } = useI18n()
  const t = usePages().method
  const rules = ruleValues(report.source)
  const { council: councilSlug, scope } = splitSessionId(report.id)
  const counted = report.totals.counted
  const below = report.belowMinimum
  const has = available(report)
  const session = report.kind === 'session' ? report : null
  // Ablauf und geführter Einstieg (bis zur Tafel DSRat auf der Ratsseite) brauchen die Abstimmungen der Session
  const exampleVote = session && has.guide ? session.votes.find((v) => v.id === session.exampleVote?.voteId) : undefined
  // Mehrheitsrechner und geführter Einstieg zeigen Sitze; bei einer früheren Session stammen sie aus der
  // neusten Session der Legislatur (docs/methode.md, M2.3)
  const seatsFrom = session ? seatsSourceOf(session) : null
  const seatsSession = seatsFrom ? sessions.find((x) => x.id === seatsFrom) : undefined
  const seatsNote = seatsSession ? <p className="note">{m.intro.seatsAsOf(sessionTitle(seatsSession, lang, m))}</p> : null
  const ab = (codes: GroupCode[]) => abbrs(report.groups, codes, lang)
  // Kopf zur Laufzeit (Werkstatt wird nicht vorgerendert): Beschreibung ist der Einleitungssatz, mit Stand
  const intro = m.workshop.intro(report.status === 'provisional' ? m.status.dataProvisional : m.status.dataFinal, counted)
  usePageHead({ lang, path: `${councilSlug}/${scope}/workshop/`, title, description: withStand(intro, [report], m) })

  const crossItem = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const main = { count: crossItem?.count ?? 0, share: crossItem?.share ?? null }
  const mainText = main.share != null ? pct(main.share) : m.kpi.of(main.count, counted)
  const centerName = abbrOf(report.groups, report.axis.centerGroup, lang)

  // Kernzahl unter anderen Definitionen und Schwellen (wie auf der Methodenseite)
  const alt = report.alternativeDefinitions ?? {}
  const broadKeys = Object.keys(alt)
    .filter((k) => k.startsWith('broad_'))
    .sort()
  const defs = [
    { key: 'main', label: t.crossCamp.more.defs.main, ...main, current: true },
    ...ALT_KEYS.filter((k) => alt[k]).map((k) => ({ key: k, label: t.crossCamp.more.defs[k], ...alt[k], current: false })),
    ...broadKeys.map((k) => {
      const s = k.slice('broad_'.length)
      return { key: k, label: t.crossCamp.more.defs.broad(pct(Number(s)), listJoin(ab(report.broadCenterBlocks?.[s] ?? []), m)), ...alt[k], current: false }
    }),
  ]
  const spanGroups: SpanGroup[] = [
    {
      key: 'center',
      label: t.sensitivity.groups.center,
      rows: defs.map((d) => ({ key: d.key, label: d.label, share: d.share, count: d.count, votes: counted, current: d.current })),
    },
    {
      key: 'side',
      label: t.sensitivity.groups.side,
      rows: Object.entries(report.sideShareSensitivity ?? {})
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([k, x]) => ({
          key: k,
          label: pct(Number(k)),
          share: x.main.share,
          count: x.main.count,
          votes: x.votes,
          current: rules.sideShare != null && k === shareKey(rules.sideShare),
        })),
    },
    {
      key: 'filter',
      label: t.sensitivity.groups.filter,
      rows: Object.entries(report.sensitivity ?? {})
        .filter(([, x]) => x.main)
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([k, x]) => ({
          key: k,
          label: pct(Number(k)),
          share: x.main?.share ?? null,
          count: x.main?.count ?? 0,
          votes: x.votes,
          current: rules.minMinority != null && k === shareKey(rules.minMinority),
        })),
    },
  ].filter((g) => g.rows.length > 0)

  const pb = report.perBusinessEqual

  // Vergleich mit früheren Sessionen (crossCampScale): Band und Einordnung wie auf der Methodenseite
  const scale = below ? null : (report.crossCampScale ?? null)
  const scaleText = scale
    ? session
      ? `${t.scale.basis(scale.sessions.length, scale.basis === 'previous_legislature')} ${m.workshop.scaleSession(t.scale.range(pct(scale.min), pct(scale.max)), pct(scale.median))}${
          scale.position ? ` ${m.workshop.scalePosition(scale.position, report.status === 'provisional')}` : ''
        }`
      : m.workshop.scaleLeg(scale.sessions.length, t.scale.range(pct(scale.min), pct(scale.max)), pct(scale.median))
    : null

  // Wie sicher Achse und Zentrum sind (Bootstrap im Export), Sätze der Methodenseite
  const cName = m.council[report.council]
  const centerShare = report.axis.centerBootstrap?.[report.axis.centerGroup]
  const swaps = Object.entries(report.orderStability ?? {})
    .filter(([, x]) => x < 1)
    .map(([pair, x]) => {
      const [a, b] = pair.split('<') as GroupCode[]
      return t.axis.more.swap(abbrOf(report.groups, a, lang), abbrOf(report.groups, b, lang), pct(1 - x))
    })
  const certainty = [
    report.axis.explainedVariance != null ? t.axis.more.explained(cName, pct(report.axis.explainedVariance)) : null,
    centerShare != null ? `${m.workshop.certainty} ${t.axis.more.centerShare(cName, centerName, pct(centerShare))}` : null,
    ...swaps,
  ]
    .filter(Boolean)
    .join(' ')
  const pairNs = report.agreementMatrix.map((p) => p.n)
  const file = `${report.id}.json`
  const exportHref = `${import.meta.env.BASE_URL}data/sessions/${file}`

  const questions = [
    { id: 'robust', nav: m.workshop.robustNav(mainText) },
    { id: 'by-type', nav: m.workshop.byTypeNav },
    ...(pb ? [{ id: 'per-business', nav: m.workshop.perBusinessNav }] : []),
    { id: 'axis', nav: m.workshop.pairsNav },
    { id: 'axis-experts', nav: m.workshop.axisNav },
    ...(has.unity ? [{ id: 'cohesion', nav: m.workshop.cohesionNav }] : []),
    ...(has.calculator && session ? [{ id: 'calculator', nav: m.workshop.calculatorNav }] : []),
    ...(session && session.votes.length > 0 ? [{ id: 'flow', nav: m.flow.title }] : []),
    ...(exampleVote ? [{ id: 'guide', nav: m.guide.label }] : []),
    { id: 'data', nav: m.workshop.dataNav },
  ]
  const n = (id: string) => questions.findIndex((q) => q.id === id) + 1

  // Anker in der Adresse (#flow, #guide, #cohesion …, auch nach der Umleitung von der Ratsseite):
  // pushState und replaceState scrollen nicht von selbst. Nach dem Zeichnen zum Abschnitt springen,
  // ohne Animation; ein zweiter Versuch nach den Schriften fängt spätere Höhenänderungen auf, aber
  // nur, solange niemand selbst gescrollt hat.
  const ids = questions.map((q) => q.id).join(' ')
  useEffect(() => {
    const id = decodeURIComponent(location.hash.slice(1))
    // Zurück oder Neuladen: die gemerkte Stelle gewinnt über den Anker (lib/keep.ts)
    if (!id || !ids.split(' ').includes(id) || keptScroll()) return
    let done = false
    let y: number | null = null
    const go = () => {
      const el = document.getElementById(id)
      if (done || !el || (y != null && Math.abs(window.scrollY - y) > 2)) return
      el.scrollIntoView({ behavior: 'auto', block: 'start' })
      y = window.scrollY
    }
    const raf = requestAnimationFrame(go)
    void document.fonts?.ready.then(() => requestAnimationFrame(go))
    const late = window.setTimeout(go, 400)
    return () => {
      done = true
      cancelAnimationFrame(raf)
      clearTimeout(late)
    }
  }, [ids])

  return (
    <main className="page workshop wrap" id="main">
      <header className="ws-head">
        <Breadcrumbs items={[...councilCrumbs(lang, m, report, councilSlug, scope), { label: m.workshop.title }]} />
        <div className="ia-title">
          <h1>{m.workshop.title}</h1>
          <CouncilSwitch council={councilSlug} scope={scope} page="workshop" />
        </div>
        {/* Zeitraum wie auf den übrigen Seiten (Entwurf ZeitraumWahl, 20.12.2026) */}
        <PeriodPicker kind="workshop" sessions={sessions} scope={scope} council={councilSlug} name={session ? sessionTitle(session, lang, m) : undefined} />
        <p className="ws-lead">{intro}</p>
      </header>
      <NewHere inline />

      <div className="ws-layout">
        <nav className="ws-toc" aria-label={m.workshop.toc}>
          <ol>
            {questions.map((q) => (
              <li key={q.id}>
                <a href={`#${q.id}`}>{q.nav}</a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="ws-cards">
          <Question id="robust" n={n('robust')} title={m.workshop.robustTitle(mainText)} intro={m.workshop.robustIntro(centerName, counted)} wide>
            <SpanChart groups={spanGroups} main={main.share} />
            <p className="note">{t.crossCamp.more.broad.replace(/`[^`]*`/g, '').replace(/\s+\)/g, ')').replace(/\(\)/g, '').trim()}</p>
            {scale && scaleText && (
              <div className="ws-scale">
                <h3>{session ? m.workshop.scaleTitle : m.workshop.scaleTitleLeg}</h3>
                <ScaleBand value={scale.value} scale={scale} />
                <p>{scaleText}</p>
              </div>
            )}
          </Question>

          <Question id="by-type" n={n('by-type')} title={m.workshop.byTypeTitle} intro={m.workshop.byTypeIntro(report.minVotes)} wide>
            <VoteTypeBars report={report} />
          </Question>

          {pb && (
            <Question id="per-business" n={n('per-business')} title={m.workshop.perBusinessTitle} intro={m.workshop.perBusinessIntro(report.minBusinesses)} wide>
              <p className="ws-value">
                {m.workshop.perBusinessValue(pb.businesses, pb.share != null ? pct(pb.share) : null)}
                {m.workshop.perBusinessWithout(pb.votesWithoutBusiness)}
              </p>
              <p className="note">
                <Link href={`${sectionPath(lang, 'method')}#vote-types`}>{m.nav.method}</Link>
              </p>
            </Question>
          )}

          <Question id="axis" n={n('axis')} title={m.workshop.pairsTitle} intro={below ? undefined : m.axis.ladderIntro(Math.min(...pairNs), Math.max(...pairNs))} wide>
            {below ? (
              <p className="note">{m.minimum(counted, report.minVotes)}</p>
            ) : (
              <>
                <AgreementLadder report={report} />
                <h3>{m.axis.matrixTitle}</h3>
                <div className="matrix-wrap">
                  <AgreementMatrix report={report} />
                  <div className="how-to">
                    <p className="how-to-title">{m.axis.howTo}</p>
                    <p>{m.axis.howTo1}</p>
                    <p>{m.axis.howTo2}</p>
                    <AgreementScale />
                  </div>
                </div>
              </>
            )}
          </Question>

          <Question id="axis-experts" n={n('axis-experts')} title={m.workshop.axisTitle} intro={m.axis.intro(counted)} wide>
            <AxisChart report={report} />
            <p className="note">{m.axis.note}</p>
            {certainty && <p className="note">{certainty}</p>}
          </Question>

          {has.unity && (
            <Question id="cohesion" n={n('cohesion')} title={m.workshop.cohesionTitle} intro={m.cohesion.intro(counted)} wide>
              <UnityBars report={report} />
              <p className="note">
                {m.cohesion.note} <Link href={`${sectionPath(lang, 'method')}#cohesion`}>{m.nav.method}</Link>
              </p>
            </Question>
          )}

          {has.calculator && session && (
            <Question id="calculator" n={n('calculator')} title={m.workshop.calculatorTitle} intro={m.calculator.intro} wide>
              <MajorityCalculator report={session} />
              {seatsNote}
            </Question>
          )}

          {session && session.votes.length > 0 && (
            <Question id="flow" n={n('flow')} title={m.flow.title} intro={m.flow.intro} wide>
              <CellLegend
                labels={{
                  label: m.flow.legendLabel,
                  cross: m.flow.legendCross,
                  one: m.flow.legendOne,
                  undetermined: session.votes.some((v) => !v.filtered && v.coalitionType === 'undetermined') ? m.flow.legendUndetermined : undefined,
                  filtered: m.flow.legendFiltered,
                  final: session.votes.some((v) => v.voteType === 'final') ? m.flow.legendFinal : undefined,
                }}
              />
              <SessionFlow report={session} selected={null} topic={null} />
            </Question>
          )}

          {session && exampleVote && (
            <Question id="guide" n={n('guide')} title={m.guide.label} intro={m.guide.finding} wide>
              <GuidedIntro report={session} vote={exampleVote} />
              {seatsNote}
            </Question>
          )}

          <section id="data" className="ws-data wide" aria-labelledby="data-h">
            <p className="ws-kicker">{m.workshop.dataKicker}</p>
            <h2 id="data-h">{m.workshop.dataTitle}</h2>
            <div className="ws-data-grid">
              <div>
                <p className="ws-data-label">{m.workshop.dataExport}</p>
                <p>{session ? m.workshop.dataExportText(file) : m.workshop.dataExportTextLeg(file)}</p>
                <a href={exportHref} download={file}>
                  {m.workshop.download}
                </a>
              </div>
              <div>
                <p className="ws-data-label">{m.workshop.rules(report.source.rulesVersion)}</p>
                <p>{m.workshop.rulesText}</p>
                <Link href={sectionPath(lang, 'method')}>{m.workshop.toMethod}</Link>
              </div>
              <div>
                <p className="ws-data-label">{m.workshop.snapshot(report.source.snapshot)}</p>
                <p>{m.workshop.snapshotText}</p>
                <Link href={sectionPath(lang, 'data')}>{m.workshop.toData}</Link>
              </div>
            </div>
          </section>

          {report.excludedGroups?.length > 0 && (
            <p className="note wide">{m.workshop.excluded(report.excludedGroups.map((g) => `${g.abbr ? pick(g.abbr, lang) : g.code} (${g.members})`).join(', '))}</p>
          )}
        </div>
      </div>
    </main>
  )
}
