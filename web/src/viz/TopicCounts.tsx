import { useRef } from 'react'
import type { AggregateHead } from '../data/types'
import { pick, useI18n } from '../i18n'
import { useGlide } from '../lib/glide'
import { topicFieldsOf, topicStat } from '../lib/topics'
import { TopicIcon } from './Topics'

// Themenfelder der Legislatur nur als Anzahl gezählter Abstimmungen (7.12.2026: Anteile pro
// Themenfeld erst nach dem Beirat). Reihenfolge wie in topics.yaml, nie nach Grösse.
export function TopicCounts({ report }: { report: AggregateHead }) {
  const { lang, m } = useI18n()
  const rows = topicFieldsOf(report).map((f) => ({ f, n: topicStat(report, f.id)?.counted ?? 0 }))
  const max = Math.max(1, ...rows.map((r) => r.n))
  // Bewegung beim Ratswechsel (B1): derselbe Themenbalken wächst oder schrumpft von links zur Länge
  // des anderen Rats (gemessen, FLIP)
  const ref = useRef<HTMLUListElement>(null)
  useGlide(ref, {
    slot: 'topics',
    measure: (el) => [(el as HTMLElement).offsetWidth / ((el.parentElement?.offsetWidth ?? 0) || 1)],
    offset: (_el, from, to) => (to[0] > 0 ? `scaleX(${(from[0] / to[0]).toFixed(4)})` : null),
    enter: true,
  })
  return (
    <ul className="tcount" ref={ref}>
      {rows.map(({ f, n }) => (
        <li key={f.id} aria-label={m.legislature.topicRow(pick(f.label, lang), n)}>
          <span className="tcount-label" aria-hidden="true">
            <TopicIcon id={f.id} />
            {pick(f.label, lang)}
          </span>
          <span className="tcount-track" aria-hidden="true">
            <span className="tcount-bar" data-glide={f.id} style={{ width: `${(n / max) * 100}%` }} />
          </span>
          <span className="tcount-n num" aria-hidden="true">
            {n}
          </span>
        </li>
      ))}
    </ul>
  )
}
