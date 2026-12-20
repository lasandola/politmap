import { useRef } from 'react'
import type { Group, PatternItem, Patterns, SessionReport } from '../data/types'
import { listJoin, pct, useI18n } from '../i18n'
import { abbrs } from '../lib/groups'
import { majorityName, majorityNaming } from '../lib/majorityName'
import { useSwitchFade } from '../lib/glide'
import { useScaleText } from '../lib/useScaleText'
import { PatternGlyph } from './PatternGlyph'
import { ScaleBand } from './ScaleBand'
import { Link } from '../layout/Link'

interface Props {
  report: SessionReport
  patterns: Patterns
  groups: Group[]
  selected: number | null
  onSelect: (index: number | null) => void
  countHref?: (index: number) => string // Liste genau der Abstimmungen dieses Musters
}

// Rechtes Ende der Bänder: gemeinsam für alle Zeilen, damit sie vergleichbar sind, auf 10 % gerundet
function scaleMax(items: PatternItem[]): number {
  const top = Math.max(0.1, ...items.flatMap((it) => [it.scale?.value ?? it.share ?? 0, it.scale?.max ?? 0]))
  return Math.min(1, Math.ceil(top * 10 + 0.5) / 10)
}

// Die vier Muster: eine Zeile pro Muster mit Zeichen, Fraktionen, Anzahl, Anteil und Band.
// Antippen hebt die Abstimmungen dieses Musters in den Geschäften und im Ablauf hervor. Die Anzahl ist
// ein eigener Link zur Liste dieser Abstimmungen: Darum ist die Zeile kein Knopf, sondern trägt einen
// Knopf über die ganze Fläche (.pr-pick), über dem nur der Link liegt.
export function PatternRows({ report, patterns, groups, selected, onSelect, countHref }: Props) {
  const { lang, m } = useI18n()
  const scaleText = useScaleText(report)
  const counted = report.totals.counted
  const below = report.belowMinimum
  const max = scaleMax(patterns.items)
  const names = (codes: string[]) => listJoin(abbrs(groups, codes as Group['code'][], lang), m)
  const withBand = !below && patterns.items.some((it) => it.scale)
  // Bewegung: beim Ratswechsel blenden die Zeilen über, beim Sessionswechsel gleitet der
  // Punkt eines Musters, das es vorher auch gab (dieselben Fraktionen, derselbe Rat)
  const root = useRef<HTMLDivElement>(null)
  useSwitchFade(root)
  return (
    <div className="pattern-rows" ref={root}>
      <div className="pr-head" aria-hidden="true">
        <span>{m.patterns.colPattern}</span>
        <span />
        <span>{m.patterns.colCount}</span>
        {!below && <span>{withBand ? m.patterns.colShare : m.patterns.colShareOnly}</span>}
      </div>
      <div className="pr-list" role="group" aria-label={m.patterns.group}>
        {patterns.items.map((it) => {
          const on = selected === it.index
          // Vorgelesen die ganze Zusammensetzung, sichtbar der Name, der mit dem Unterschied beginnt
          const label = names(it.majority)
          const shown = majorityName(groups, it.majority, lang, m)
          const except = majorityNaming(groups, it.majority).kind === 'except'
          const kind = it.type ? m.coalitionType[it.type] : ''
          const band = it.share != null && it.scale ? scaleText(it.scale) : ''
          return (
            <div key={it.index} className={`pr-row${on ? ' on' : ''}${selected != null && !on ? ' off' : ''}`}>
              <button
                type="button"
                className="pr-pick"
                aria-pressed={on}
                aria-label={`${m.patterns.rowAria(label, it.count, counted, kind)} ${band}`.trim()}
                onClick={() => onSelect(on ? null : it.index)}
              />
              <PatternGlyph groups={groups} majority={it.majority} />
              <span className="pr-label" aria-hidden="true">
                <span className="pr-groups">{shown}</span>
                <span className="pr-sub">
                  {except ? m.patterns.members(label) : it.others.length ? m.patterns.others(names(it.others)) : m.patterns.othersNone}
                  {kind && ` · ${kind}`}
                </span>
              </span>
              <span className="pr-count">
                {countHref && it.count > 0 ? (
                  <Link className="pr-n num num-link" href={countHref(it.index)} aria-label={m.rd.filter.toList(it.count)} title={m.rd.filter.toList(it.count)}>
                    {it.count}
                  </Link>
                ) : (
                  <span className="pr-n num" aria-hidden="true">
                    {it.count}
                  </span>
                )}{' '}
                <span className="pr-of" aria-hidden="true">
                  {m.patterns.of(counted)}
                </span>
              </span>
              {!below && it.share != null && (
                <span className="pr-share" aria-hidden="true">
                  <ScaleBand value={it.scale?.value ?? it.share} scale={it.scale} max={max} glide={`${report.council}|${it.majority.join('.')}`} />
                  <span className="pr-share-text">
                    <strong>{pct(it.scale?.value ?? it.share)}</strong>
                    {it.scale &&
                      ` · ${m.scale.rangeNote(m.scale.range(pct(it.scale.min), pct(it.scale.max)), it.scale.basis === 'previous_legislature', report.status === 'provisional')}`}
                  </span>
                </span>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
