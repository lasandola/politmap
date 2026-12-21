import { useEffect, useRef, useState } from 'react'
import type { SessionReport, VoteSummary } from '../data/types'
import { formatDay, listJoin, pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { sectionPath, splitSessionId, votePath } from '../lib/route'
import { coalitionSentence } from '../lib/sentences'
import { chronological, patternOfVote } from '../lib/votes'
import { prefersReducedMotion } from '../lib/motion'
import { Hemicycle } from './Hemicycle'
import { MajorityPatternLarge } from './MajorityPattern'

const STEPS = 4

// Geführter Einstieg (V6): vier feste Schritte vom Halbrund zur Kernzahl, mit einem einzigen
// Halbrund, das sich verwandelt. Die Beispielabstimmung wählt die Pipeline nach Regel
// (exampleVote, rules.yaml example_vote), nie von Hand. Bewegung nur auf Antippen; bei
// «Bewegung reduzieren» wechselt das Bild direkt (styles.css). Kein Scrollen, das die Seite
// übernimmt. Jeder Schritt ist ein Satz, das Bild ergänzt ihn.
// seatsNote: «Sitze: Stand ‹Session›» bei den Sitzbalken (Schritt 2), wenn die Sitze aus einer anderen Session stammen (M2.3);
// die Halbrunde in Schritt 1 und 3 zeigen die Beispielabstimmung selbst
export function GuidedIntro({ report, vote, seatsNote = null }: { report: SessionReport; vote: VoteSummary; seatsNote?: string | null }) {
  const { lang, m } = useI18n()
  const [step, setStep] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  // Nach einem Schrittwechsel den Satz wieder sichtbar machen, wenn er über dem Bildschirm liegt
  const go = (next: number) => {
    setStep(next)
    const el = box.current
    if (el && el.getBoundingClientRect().top < 0) {
      el.scrollIntoView({ block: 'start', behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
    }
  }
  const example = report.exampleVote
  const groups = orderedGroups(report)
  const council = m.council[report.council]
  const { total, absoluteMajority } = report.councilSeats
  const counted = report.totals.counted
  const cross = report.coalitionTypes.find((c) => c.type === 'cross_camp')?.count ?? 0
  const { council: councilSlug, scope } = splitSessionId(report.id)
  const majority = listJoin(
    abbrs(
      report.groups,
      vote.groups.filter((g) => g.inMajority === true).map((g) => g.group),
      lang,
    ),
    m,
  )
  const alone = groups.find((g) => g.seats >= absoluteMajority)
  // Gleich häufige Mehrheiten mit ihrer Minderheit (Supervision, Neutralität): die Regel wählt eine, die anderen nennen
  // wir als ganze Konstellation («X gegen Y»), gleich formuliert wie die Liste der Mehrheiten
  // Ältere Exporte: tiedWith fehlt oder hat noch die Form vor PR 28 (nur Mehrheiten), dann kein Satz
  const tied = (example?.tiedWith ?? [])
    .filter((c) => !Array.isArray(c) && Array.isArray(c?.majority) && Array.isArray(c?.minority))
    .map((c) => coalitionSentence(report.groups, { majority: c.majority, minority: c.minority, other: c.split ?? [] }, lang, m))

  const texts: [string, string?][] = [
    [
      report.excludedGroups.length
        ? m.guide.s1Excluded(council, total, groups.length)
        : m.guide.s1(council, total, groups.length),
    ],
    [alone ? m.guide.s2Alone(pick(alone.abbr, lang), absoluteMajority) : m.guide.s2(absoluteMajority), m.guide.s2Sub],
    [
      vote.business.number
        ? m.guide.s3(formatDay(vote.start, m), m.guide.inType[vote.voteType], vote.business.number, vote.result.yes, vote.result.no)
        : m.guide.s3NoBusiness(formatDay(vote.start, m), m.guide.inType[vote.voteType], vote.result.yes, vote.result.no),
      majority ? m.guide.s3Sub(majority) : undefined,
    ],
    [
      (report.status === 'provisional' ? m.guide.s4Provisional : m.guide.s4)(counted, cross),
      // minority fehlt in Exporten vor PR 28: dort zählt count nur die Mehrheit, darum kein Satz
      example?.minority
        ? m.guide.s4Sub(
            example.count,
            coalitionSentence(report.groups, { majority: example.majority, minority: example.minority, other: example.split ?? [] }, lang, m),
          )
        : undefined,
    ],
  ]
  const [main, sub] = texts[step]

  return (
    <div className="guide" ref={box}>
      <ol className="guide-steps" aria-label={m.guide.finding}>
        {texts.map((_, i) => (
          <li key={i}>
            <button
              type="button"
              className="guide-dot"
              aria-current={i === step ? 'step' : undefined}
              aria-label={m.guide.stepButton(i + 1)}
              onClick={() => go(i)}
            >
              {i + 1}
            </button>
          </li>
        ))}
      </ol>

      <div className="guide-text" aria-live="polite">
        <p className="guide-count">{m.guide.step(step + 1, STEPS)}</p>
        <p className="guide-main">{main}</p>
        {sub && <p className="guide-sub">{sub}</p>}
        {step === 3 && (
          <p className="guide-sub">
            <Link href={`${sectionPath(lang, 'method')}#cross-camp`}>{m.carpet.methodLink}</Link>
          </p>
        )}
      </div>

      <div className="guide-stage">
        {step === 0 && (
          <div className="guide-figure">
            <Hemicycle vote={vote} groups={report.groups} mode="group" bare neutral />
          </div>
        )}
        {step === 2 && <SortingHemicycle vote={vote} report={report} />}
        {step === 1 && <SeatBars report={report} />}
        {step === 1 && seatsNote && <p className="note">{seatsNote}</p>}
        {step === 2 && (
          <div className="guide-pattern">
            <MajorityPatternLarge entries={patternOfVote(report.groups, vote)} groups={report.groups} />
            <p className="note">
              {example?.fallback ? m.guide.exampleRuleFallback : m.guide.exampleRule}
              {tied.length > 0 && ` ${m.guide.tied(listJoin(tied.map(m.guide.quote), m), example?.count ?? 0)}`}
            </p>
            <Link href={votePath(lang, councilSlug, scope, vote.id)}>{m.guide.toVote} →</Link>
          </div>
        )}
        {step === 3 && <MiniCarpet report={report} exampleId={vote.id} />}
      </div>

      <div className="guide-nav">
        <button type="button" className="btn-outline" disabled={step === 0} onClick={() => go(Math.max(0, step - 1))}>
          ← {m.guide.prev}
        </button>
        {step < STEPS - 1 ? (
          <button type="button" className="btn-outline" onClick={() => go(Math.min(STEPS - 1, step + 1))}>
            {m.guide.next} →
          </button>
        ) : (
          <button type="button" className="btn-outline" onClick={() => go(0)}>
            {m.guide.restart}
          </button>
        )}
      </div>
    </div>
  )
}

// Schritt 3: Das Halbrund erscheint nach Fraktion und sortiert sich dann in Mehrheit und
// Minderheit. Ausgelöst durch das Antippen von «Weiter»; bei «Bewegung reduzieren» direkt.
function SortingHemicycle({ vote, report }: { vote: VoteSummary; report: SessionReport }) {
  const [sorted, setSorted] = useState(prefersReducedMotion)
  useEffect(() => {
    if (sorted) return
    const t = window.setTimeout(() => setSorted(true), 450)
    return () => window.clearTimeout(t)
  }, [sorted])
  return (
    <div className="guide-figure">
      <Hemicycle vote={vote} groups={report.groups} mode={sorted ? 'vote' : 'group'} bare neutral={!sorted} />
    </div>
  )
}

// Schritt 2: Sitze jeder Fraktion auf derselben Skala wie der ganze Rat, mit der Marke
// «mehr als die Hälfte». Fraktionen in der festen Folge, keine Rangfolge.
function SeatBars({ report }: { report: SessionReport }) {
  const { lang, m } = useI18n()
  const { total, absoluteMajority } = report.councilSeats
  const pos = (n: number) => `${(n / total) * 100}%`
  return (
    <div className="seat-bars">
      <ul className="seat-bars-list">
        {orderedGroups(report).map((g) => (
          <li key={g.code} className="seat-bar-row">
            <span className="seat-bar-label">
              {pick(g.abbr, lang)} <span className="num">{g.seats}</span>
            </span>
            <span className="seat-bar-track" aria-hidden="true">
              <span className="seat-bar-fill" style={{ width: pos(g.seats), background: groupColor(g.code) }} />
              <span className="calc-mark" style={{ left: pos(absoluteMajority) }} />
            </span>
          </li>
        ))}
      </ul>
      <div className="seat-bars-scale" aria-hidden="true">
        <span />
        <span className="calc-mark-label" style={{ paddingLeft: pos(absoluteMajority) }}>
          <span>{m.calculator.threshold(absoluteMajority)}</span>
        </span>
      </div>
    </div>
  )
}

// Schritt 4: jede gezählte Abstimmung als Feld, in zeitlicher Folge, das Beispiel umrandet
function MiniCarpet({ report, exampleId }: { report: SessionReport; exampleId: string }) {
  const { m } = useI18n()
  const votes = chronological(report.votes.filter((v) => !v.filtered))
  const hasUndetermined = votes.some((v) => v.coalitionType === 'undetermined')
  return (
    <div className="mini-carpet-wrap">
      <ul className="legend plain" aria-hidden="true">
        <li className="legend-item">
          <span className="swatch cross" />
          {m.carpet.legendCross}
        </li>
        <li className="legend-item">
          <span className="swatch one" />
          {m.carpet.legendOne}
        </li>
        {hasUndetermined && (
          <li className="legend-item">
            <span className="swatch undetermined" />
            {m.carpet.legendUndetermined}
          </li>
        )}
        <li className="legend-item">
          <span className="swatch example" />
          {m.guide.legendExample}
        </li>
      </ul>
      <div className="mini-carpet" aria-hidden="true">
        {votes.map((v) => (
          <span
            key={v.id}
            className={`mcell ${v.coalitionType === 'cross_camp' ? 'cross' : v.coalitionType === 'one_camp' ? 'one' : 'hatched'}${v.id === exampleId ? ' example' : ''}`}
          />
        ))}
      </div>
    </div>
  )
}
