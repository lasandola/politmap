import { scaleLinear } from 'd3'
import type { CSSProperties } from 'react'
import type { Scale } from '../data/types'
import { pct, useI18n } from '../i18n'
import { type CompareWord, compareWord } from '../lib/deck'

interface Props {
  value: number | null // Wert dieser Session (Punkt); null unter minVotes: kein Punkt
  scale: Scale | null | undefined
  bars: number[] | null // Einzelwerte aus dem Rats-Index, null: Bereichsbalken von min bis max
  provisional: boolean
  belowMinimum: boolean
  minSessions: number | null // source.rules.scale.min_sessions
  size: 'slide' | 'card'
}

// Vergleich mit früheren Sessionen (Spec Bilanz-Kopf, Abschnitt 2): ein Balken pro frühere
// Session, rechts der Punkt dieser Session mit gestrichelter Hilfslinie, daneben das Wort und zwei
// Zeilen. Das Wort kommt nur aus scale.position. Ohne Band ein gestrichelter leerer Rahmen und der
// Punkt auf der Skala 0 bis 100 %. Die Grafik ist dekorativ, der Text daneben sagt dasselbe.
// D3 nur für die Skala, Masse aus CSS (--bw, --h …), damit das Vorrendern jede Breite trifft.
export function CompareBars({ value, scale, bars, provisional, belowMinimum, minSessions, size }: Props) {
  const { m } = useI18n()
  const word: CompareWord = compareWord(scale, belowMinimum)
  const band = scale ?? null
  const dot = belowMinimum ? null : value
  const top = band ? Math.max(band.max, ...(bars ?? []), dot ?? 0) * 1.12 : 1
  const y = scaleLinear()
    .domain([0, top || 1])
    .range([0, 100])
    .clamp(true)
  const h = (v: number) => `max(2px, ${y(v).toFixed(2)}%)`
  const n = band ? (bars?.length ?? band.sessions.length) : 0

  const line1 = band ? m.deck.range(pct(band.min), pct(band.max)) : minSessions ? m.deck.noneDetail(minSessions) : ''
  const line2 = dot != null ? m.deck.current(pct(dot)) : ''

  return (
    <div className={`bk-cmp bk-cmp-${size}`}>
      <span className="bk-plot" aria-hidden="true" style={{ '--n': n } as CSSProperties}>
        {band ? (
          <span className="bk-bars">
            {bars
              ? bars.map((v, i) => <span key={i} className="bk-bar" style={{ height: h(v) }} />)
              : (
                  <span className="bk-range" style={{ bottom: `${y(band.min).toFixed(2)}%`, height: `max(2px, ${(y(band.max) - y(band.min)).toFixed(2)}%)` }} />
                )}
            <span className="bk-base" />
          </span>
        ) : (
          <span className="bk-empty" />
        )}
        {dot != null && (
          <>
            {band && <span className="bk-curline" style={{ bottom: `${y(dot).toFixed(2)}%` }} />}
            <span className="bk-dotcol">
              <span className="bk-dot" style={{ '--y': `${y(dot).toFixed(2)}%` } as CSSProperties} />
            </span>
          </>
        )}
      </span>
      <p className="bk-ctext">
        <span className="bk-word">{word === 'none' ? m.deck.none : m.deck[word](provisional)}</span>
        {line1 && <span className={band ? 'bk-detail b' : 'bk-detail'}>{line1}</span>}
        {line2 && <span className="bk-detail d">{line2}</span>}
      </p>
    </div>
  )
}
