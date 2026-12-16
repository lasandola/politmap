import { scaleLinear } from 'd3'
import { type CSSProperties, useRef } from 'react'
import type { Scale } from '../data/types'
import { pct, useI18n } from '../i18n'
import { type CompareWord, compareWord } from '../lib/deck'
import { useGlide, useGlidePrevious } from '../lib/glide'
import { beforeValue } from '../lib/glideMemory'

interface Props {
  value: number | null // Wert dieser Session (Punkt); null unter minVotes: kein Punkt
  scale: Scale | null | undefined
  bars: number[] | null // Einzelwerte aus dem Rats-Index, null: Bereichsbalken von min bis max
  provisional: boolean
  belowMinimum: boolean
  minSessions: number | null // source.rules.scale.min_sessions
  size: 'slide' | 'card'
  // Gedächtnis beim Wechsel der Session: dieselbe Sache im selben Rat, z. B. «nr|cross»; ohne
  // keine Bewegung und keine Vorher-Marke
  glide?: string | null
}

// Vergleich mit früheren Sessionen (Spec Bilanz-Kopf, Abschnitt 2): ein Balken pro frühere
// Session, rechts der Punkt dieser Session mit gestrichelter Hilfslinie, daneben das Wort und zwei
// Zeilen. Das Wort kommt nur aus scale.position. Ohne Band ein gestrichelter leerer Rahmen und der
// Punkt auf der Skala 0 bis 100 %. Die Grafik ist dekorativ, der Text daneben sagt dasselbe.
// D3 nur für die Skala, Masse aus CSS (--bw, --h …), damit das Vorrendern jede Breite trifft.
export function CompareBars({ value, scale, bars, provisional, belowMinimum, minSessions, size, glide }: Props) {
  const { m } = useI18n()
  const word: CompareWord = compareWord(scale, belowMinimum)
  const band = scale ?? null
  const dot = belowMinimum ? null : value
  // Wechsel der Session: der Punkt gleitet vom Wert der vorigen Session, der bleibt als Vorher-Marke stehen. Vergleichbar
  // nur mit Band derselben Grundlage oder beide ohne Band (Skala 0 bis 100 %). Die Skala reicht auch
  // für die Vorher-Marke.
  const slot = glide && dot != null ? `cmp|${glide}|${band ? band.basis : 'fixed'}` : null
  const prev = useGlidePrevious(slot)
  const before = beforeValue(prev, 'dot', dot)
  const top = band ? Math.max(band.max, ...(bars ?? []), dot ?? 0, before ?? 0) * 1.12 : 1
  const y = scaleLinear()
    .domain([0, top || 1])
    .range([0, 100])
    .clamp(true)
  const h = (v: number) => `max(2px, ${y(v).toFixed(2)}%)`
  const n = band ? (bars?.length ?? band.sessions.length) : 0

  const plot = useRef<HTMLSpanElement>(null)
  const lift = (v: number, el: Element) => {
    const hh = el.parentElement?.offsetHeight ?? 0
    const d = (el as HTMLElement).offsetHeight
    return el.classList.contains('bk-curline') ? (y(v) / 100) * hh : Math.max(0, (y(v) / 100) * hh - d / 2)
  }
  useGlide(plot, {
    slot,
    prev,
    values: dot != null ? { dot: [dot], line: [dot] } : {},
    offset: (el, from, to) => `translateY(${(lift(to[0], el) - lift(from[0], el)).toFixed(2)}px)`,
    geometry: top,
  })

  const line1 = band ? m.deck.range(pct(band.min), pct(band.max)) : minSessions ? m.deck.noneDetail(minSessions) : ''
  const line2 = dot != null ? m.deck.current(pct(dot)) : ''

  return (
    <div className={`bk-cmp bk-cmp-${size}`}>
      <span className="bk-plot" ref={plot} aria-hidden="true" style={{ '--n': n } as CSSProperties}>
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
            {band && <span className="bk-curline" data-glide="line" style={{ bottom: `${y(dot).toFixed(2)}%` }} />}
            <span className="bk-dotcol">
              {before != null && <span className="bk-dot bk-was" style={{ '--y': `${y(before).toFixed(2)}%` } as CSSProperties} />}
              <span className="bk-dot" data-glide="dot" style={{ '--y': `${y(dot).toFixed(2)}%` } as CSSProperties} />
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
