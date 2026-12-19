import type { SessionReport } from '../data/types'
import { useI18n } from '../i18n'
import { type Coalition, byFrequency, coalitionKey, firstRows } from '../lib/coalitions'
import { coalitionSentence } from '../lib/sentences'
import { patternOfCoalition } from '../lib/votes'
import { MajorityPattern } from './MajorityPattern'
import { useKept } from '../lib/keep'

export interface MajoritySelection {
  key: string
  voteIds: ReadonlySet<string>
  sentence: string
}

interface Props {
  report: SessionReport
  selected: string | null
  onSelect: (s: MajoritySelection | null) => void
  onShow: () => void // zum Teppich scrollen
}

const kindOf = (c: Coalition) => (c.type === 'cross_camp' ? 'cross' : c.type === 'one_camp' ? 'one' : 'undetermined')

// Mehrheiten als Zeilen (V2): pro Zusammensetzung der Mehrheit eine Zeile mit Mehrheitsmuster,
// Satz und Anzahl. Nach Häufigkeit; Fraktionen im Muster und im Satz in der festen Folge.
// Antippen hebt die Abstimmungen dieser Mehrheit im Sessionsteppich hervor.
export function MajorityRows({ report, selected, onSelect, onShow }: Props) {
  const { lang, m } = useI18n()
  const [all, setAll] = useKept(`more:majorities:${report.id}`, false)
  const sorted = byFrequency(report.coalitions)
  const first = firstRows(sorted)
  const rest = sorted.slice(first)
  const restVotes = rest.reduce((s, c) => s + c.count, 0)
  const shown = all ? sorted : sorted.slice(0, first)
  // gemeinsame Skala ab null für alle Zeilen, auch die Sammelzeile
  const max = Math.max(sorted[0]?.count ?? 1, restVotes)
  const bars = !report.belowMinimum
  const counted = report.totals.counted
  const kinds = new Set(sorted.map(kindOf))

  const sentenceOf = (c: Coalition) =>
    coalitionSentence(report.groups, { majority: c.majority, minority: c.minority, other: c.split }, lang, m)

  const row = (c: Coalition) => {
    const key = coalitionKey(c)
    const sentence = sentenceOf(c)
    const on = selected === key
    const kind = kindOf(c)
    return (
      <li key={key}>
        <button
          type="button"
          className={`mrow${on ? ' on' : ''}`}
          aria-pressed={on}
          aria-label={m.majorities.rowAria(sentence, c.count, m.coalitionType[c.type])}
          onClick={() => onSelect(on ? null : { key, voteIds: new Set(c.voteIds), sentence })}
        >
          <span className="mrow-pattern">
            <MajorityPattern entries={patternOfCoalition(report.groups, c)} groups={report.groups} size="row" decorative />
          </span>
          <span className="mrow-text">{sentence}</span>
          <span className="mrow-count">
            {bars && (
              <span className="mrow-track" aria-hidden="true">
                <span className={`mrow-bar ${kind}`} style={{ width: `${(c.count / max) * 100}%` }} />
              </span>
            )}
            <span className="mrow-n num">{c.count}</span>
          </span>
        </button>
      </li>
    )
  }

  return (
    <div className="mrows-wrap">
      <div className="legend" aria-hidden="true">
        {(['cross', 'one', 'undetermined'] as const)
          .filter((k) => kinds.has(k))
          .map((k) => (
            <div key={k} className="legend-item">
              <span className={`swatch ${k}`} />
              {k === 'cross' ? m.carpet.legendCross : k === 'one' ? m.carpet.legendOne : m.carpet.legendUndetermined}
            </div>
          ))}
      </div>
      <div className="mrows-head" aria-hidden="true">
        <span>{m.majorities.colPattern}</span>
        <span />
        <span>{bars ? m.majorities.colCount : m.majorities.colCountOnly}</span>
      </div>
      <ul className="mrows" aria-label={m.majorities.aria(counted)}>
        {shown.map(row)}
        {!all && rest.length > 0 && (
          <li>
            <div className="mrow rest">
              <span className="mrow-pattern num">+{rest.length}</span>
              <span className="mrow-text">{m.majorities.rest(rest.length, rest[0].count, rest[rest.length - 1].count)}</span>
              <span className="mrow-count">
                {bars && (
                  <span className="mrow-track" aria-hidden="true">
                    <span className="mrow-bar rest" style={{ width: `${(restVotes / max) * 100}%` }} />
                  </span>
                )}
                <span className="mrow-n num">{restVotes}</span>
              </span>
            </div>
          </li>
        )}
      </ul>
      {rest.length > 0 && (
        <button type="button" className="btn-outline show-more" aria-expanded={all} onClick={() => setAll((a) => !a)}>
          {all ? m.keyVotes.showFewer : m.majorities.showAll(sorted.length)}
        </button>
      )}
      <div className="mrows-status" aria-live="polite">
        {selected ? (
          <>
            <p className="note">{m.majorities.selectedNote}</p>
            <button type="button" className="kpi-more" onClick={onShow}>
              {m.majorities.toCarpet} ↑
            </button>
            <button type="button" className="kpi-more" onClick={() => onSelect(null)}>
              {m.majorities.clear}
            </button>
          </>
        ) : (
          <p className="note">{m.majorities.hint}</p>
        )}
      </div>
    </div>
  )
}
