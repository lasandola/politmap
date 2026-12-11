import type { AggregateHead } from '../data/types'
import { pick, useI18n } from '../i18n'
import { topicFieldsOf, topicStat } from '../lib/topics'
import { TopicIcon } from './Topics'

// Themenfelder der Legislatur nur als Anzahl gezählter Abstimmungen (7.12.2026: Anteile pro
// Themenfeld erst nach dem Beirat). Reihenfolge wie in topics.yaml, nie nach Grösse.
export function TopicCounts({ report }: { report: AggregateHead }) {
  const { lang, m } = useI18n()
  const rows = topicFieldsOf(report).map((f) => ({ f, n: topicStat(report, f.id)?.counted ?? 0 }))
  const max = Math.max(1, ...rows.map((r) => r.n))
  return (
    <ul className="tcount">
      {rows.map(({ f, n }) => (
        <li key={f.id} aria-label={m.legislature.topicRow(pick(f.label, lang), n)}>
          <span className="tcount-label" aria-hidden="true">
            <TopicIcon id={f.id} />
            {pick(f.label, lang)}
          </span>
          <span className="tcount-track" aria-hidden="true">
            <span className="tcount-bar" style={{ width: `${(n / max) * 100}%` }} />
          </span>
          <span className="tcount-n num" aria-hidden="true">
            {n}
          </span>
        </li>
      ))}
    </ul>
  )
}
