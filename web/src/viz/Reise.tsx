import type { CouncilKey, DraftText, Lang } from '../data/types'
import { formatDayRangeShort, listJoin, useI18n } from '../i18n'
import type { DecisionClass, ReiseStep } from '../lib/reise'

// Reise einer Vorlage durch beide Räte: eine kurze Folge von Schritten (lib/reise.ts, stepsOf) mit Zeichen,
// Rat, Zeitraum und Ergebnis in Worten. Waagrecht mit Verbindungslinie, in schmalen Karten senkrecht
// (Container Query). Die Abstimmungen stehen darunter, nicht in der Reise.

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

const draftText = (t: DraftText | null | undefined, lang: Lang) => (t ? (t[lang] ?? t.de ?? '').trim() : '')

// Zeichen eines Beschlusses; das Wort steht immer daneben. next: offener Schritt
function Sign({ cls }: { cls: DecisionClass | 'next' }) {
  return (
    <svg className={`vl-sign is-${cls}`} width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r={cls === 'other' ? 6 : cls === 'adopted' || cls === 'next' ? 9 : 11} />
      {cls === 'agreed' && <path d="M8 10h8M8 14h8" />}
      {cls === 'difference' && <path d="M8 10h8M8 14h8M14 7.5l-4 9" />}
      {cls === 'rejected' && <path d="M8 8l8 8M16 8l-8 8" />}
    </svg>
  )
}

// Ergebnis in Worten: amtlicher Beschluss, bei Einigung und Differenz das Wort der Klasse
function resultText(s: ReiseStep, lang: Lang, m: ReturnType<typeof useI18n>['m']): string {
  const t = m.rd.biz
  if (s.open === 'final') return t.stepFinalOpen
  if (s.open === 'again') return t.stepAgain
  if (s.open === 'undecided') return t.noDecision
  if (s.rounds) return t.stepDifferences(s.rounds)
  const [a, b] = s.councils
  const oa = s.outcomes[a]
  const ob = b && s.outcomes[b]
  if (oa && ob && oa !== ob) return `${t.finalStep}${m.punct.colon}${listJoin([m.sessionPage.outcomeIn[oa][COUNCIL[a]], m.sessionPage.outcomeIn[ob][COUNCIL[b]]], m)}`
  if (!s.decisions.length) return s.final ? t.finalStep : ''
  const [first] = s.decisions
  if (s.decisions.length < 2) return first.cls === 'agreed' || first.cls === 'difference' ? t.cls[first.cls] : draftText(first.name, lang)
  // Beide Räte: amtliche Beschlüsse, einmal, wenn sie gleich lauten
  const words = s.decisions.map((d) => draftText(d.name, lang))
  if (words[0] === words[1]) return words[0]
  return s.decisions.map((d, i) => `${m.council[COUNCIL[d.council]]}${m.punct.colon}${words[i]}`).join('. ')
}

// current: Stelle des Schritts mit «Diese Abstimmung» (stepOfVote), -1 ohne
export function DraftSteps({ steps, current = -1 }: { steps: ReiseStep[]; current?: number }) {
  const { lang, m } = useI18n()
  if (!steps.length) return null
  return (
    <div className="vl-way">
      <ol className="vl-steps" aria-label={m.rd.biz.steps}>
        {steps.map((s, i) => {
          const result = resultText(s, lang, m)
          const here = i === current
          return (
            <li key={i} aria-current={here ? 'step' : undefined} className={`vl-step${s.open ? ' is-open' : ''}`}>
              <Sign cls={s.open ? 'next' : (s.cls ?? 'other')} />
              <strong className="vl-step-c">{s.councils.length > 1 ? m.rd.biz.bothCouncils : m.council[COUNCIL[s.councils[0]]]}</strong>
              {s.from && s.to && <span className="vl-step-d">{formatDayRangeShort(s.from, s.to, m)}</span>}
              {result && <span className="vl-step-r">{result}</span>}
              {here && <span className="vl-step-here">{m.standNow.thisVote}</span>}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
