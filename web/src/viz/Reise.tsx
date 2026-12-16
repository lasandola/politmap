import { type MouseEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { BusinessAcross, CouncilKey, DraftText, Lang } from '../data/types'
import { formatDay, pick, useI18n } from '../i18n'
import { patternOfVoteIndex } from '../lib/patterns'
import {
  type DecisionClass,
  type ReiseGeometry,
  type ReiseRow,
  SQ,
  SQ_GAP,
  type StationVote,
  patternClass,
  reiseGeometry,
  reiseOf,
  routePath,
  squareRows,
} from '../lib/reise'
import { navigate, votePath } from '../lib/route'

// «Reise durch beide Räte»: pro Vorlage
// zwei Bahnen, Ständerat oben, Nationalrat unten; die Linie pendelt pro Runde (Rat, Tag) zwischen
// ihnen. Knoten: amtliche Beschlüsse nach Klasse aus den Regeln; Kästchen: die Abstimmungen dazu,
// nach Muster gefärbt, Gesamt- und Schlussabstimmungen umrandet; offenes Ende gestrichelt. Die
// Grafik ist Schmuck für Sehende (aria-hidden): Beschlüsse stehen als Liste daneben, jede Abstimmung
// in «Alle Abstimmungen» darunter. D3 braucht es nicht, React zeichnet.

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const WIDE = 760 // ab dieser Breite Titel links neben der Grafik
const LABEL_COL = 220
const GAP = 24
const LANE_GAP = 64

const draftText = (t: DraftText | null | undefined, lang: Lang) => (t ? (t[lang] ?? t.de ?? '').trim() : '')

function useBoxWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    setWidth(Math.floor(el.getBoundingClientRect().width))
    const ro = new ResizeObserver((entries) => {
      const w = Math.floor(entries[0].contentRect.width)
      if (w > 0) setWidth(w)
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, width] as const
}

export function Node({ x, y, cls, title }: { x: number; y: number; cls: DecisionClass; title?: string }) {
  const t = title ? <title>{title}</title> : null
  if (cls === 'adopted')
    return (
      <g className="rd-node is-adopted">
        {t}
        <circle cx={x} cy={y} r={9} />
      </g>
    )
  if (cls === 'agreed' || cls === 'difference')
    return (
      <g className={`rd-node is-${cls}`}>
        {t}
        <circle cx={x} cy={y} r={11} />
        <text x={x} y={y + 5} textAnchor="middle">
          {cls === 'agreed' ? '=' : '≠'}
        </text>
      </g>
    )
  if (cls === 'rejected')
    return (
      <g className="rd-node is-rejected">
        {t}
        <circle cx={x} cy={y} r={11} />
        <path d={`M${x - 4} ${y - 4}l8 8M${x + 4} ${y - 4}l-8 8`} />
      </g>
    )
  return (
    <g className="rd-node is-other">
      {t}
      <circle cx={x} cy={y} r={6} />
    </g>
  )
}

interface Lanes {
  sr: number
  nr: number
  height: number
}

function lanesOf(row: StationVote[][], rounds: { council: CouncilKey }[], per: number): Lanes {
  const rowsOf = (c: CouncilKey) => Math.max(0, ...row.map((v, i) => (rounds[i].council === c ? squareRows(v.length, per) : 0)))
  const top = rowsOf('sr')
  const bottom = rowsOf('nr')
  const sr = 16 + (top ? 10 + top * (SQ + SQ_GAP) : 0)
  const nr = sr + LANE_GAP
  return { sr, nr, height: nr + 16 + (bottom ? 8 + bottom * (SQ + SQ_GAP) : 0) }
}

export function Reise({ item, classes, laneLabel }: { item: BusinessAcross; classes: Map<string, DecisionClass> | null; laneLabel: 'long' | 'short' | 'auto' }) {
  const { lang, m } = useI18n()
  const reise = useMemo(() => reiseOf(item, classes), [item, classes])
  const [ref, width] = useBoxWidth<HTMLDivElement>()
  const wide = width >= WIDE
  const long = laneLabel === 'long' || (laneLabel === 'auto' && wide)
  const labelW = long ? 92 : 28
  const available = wide ? width - LABEL_COL - GAP : width
  const g = reiseGeometry(reise.rounds.length, available, labelW, wide ? 56 : 40, 120)
  const scroll = width > 0 && g.width > available
  const rows: { key: string; row: ReiseRow | null; votes: StationVote[][] }[] = [
    ...reise.rows.map((r, i) => ({ key: `d${r.number ?? i}`, row: r, votes: r.votes })),
    ...(reise.loose ? [{ key: 'loose', row: null, votes: reise.loose }] : []),
  ]
  // «Schluss» nur, wenn bei einer Vorlage eine Schlussabstimmung sicher aussteht (lib/reise.ts)
  const anyFinal = reise.rows.some((r) => r.tail?.kind === 'agreed' && r.tail.finalPending)
  const inner = (
    <div className={`rd-reise-grid${wide ? '' : ' is-narrow'}`} style={{ ['--rd-label' as string]: wide ? `${LABEL_COL}px` : '0px', ['--rd-view' as string]: `${available}px` }}>
      <div className="rd-reise-head">
        {wide && <div />}
        <Header g={g} rounds={reise.rounds} item={item} lang={lang} endLabel={anyFinal ? m.rd.biz.end : ''} wide={wide} />
      </div>
      {rows.map(({ key, row, votes }) => (
        <div key={key} className="rd-reise-row">
          <RowLabel row={row} hasDrafts={reise.hasDrafts} title={pick(item.business.title, lang).trim()} />
          <RowGraphic g={g} rounds={reise.rounds} row={row} votes={votes} long={long} item={item} />
        </div>
      ))}
    </div>
  )
  return (
    <div ref={ref} className="rd-reise">
      {width > 0 &&
        (scroll ? (
          <div className="rd-reise-scroll" role="region" aria-label={m.rd.biz.scroll} tabIndex={0}>
            {inner}
          </div>
        ) : (
          inner
        ))}
    </div>
  )
}

function Header({ g, rounds, item, lang, endLabel, wide }: { g: ReiseGeometry; rounds: { date: string; council: CouncilKey }[]; item: BusinessAcross; lang: Lang; endLabel: string; wide: boolean }) {
  const { m } = useI18n()
  // Sessionsband: aufeinanderfolgende Runden in derselben Session (nach den Daten der Stationen)
  const sessionOf = (date: string) => item.stations.find((s) => s.start <= date && date <= s.end)
  const bands: { title: string; from: number; to: number }[] = []
  rounds.forEach((r, i) => {
    const s = sessionOf(r.date)
    const title = s ? pick(s.title, lang) : ''
    const last = bands.at(-1)
    if (last && last.title === title && last.to === i - 1) last.to = i
    else bands.push({ title, from: i, to: i })
  })
  const fmt = new Intl.DateTimeFormat(m.locale, wide ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'numeric' })
  const day = (iso: string) => fmt.format(new Date(`${iso}T12:00:00`))
  const placed = bands.map((b) => ({ ...b, x1: g.xs[b.from] - g.step / 2 + 1, w: g.xs[b.to] - g.xs[b.from] + g.step - 2 }))
  const fits = (b: { title: string; w: number }) => b.w >= b.title.length * 6.1 + 10
  // Passt ein Name nicht, stehen alle Bänder ohne Jahr (wie auf der Tafel: «Herbstsession», «Wintersession»);
  // die Daten darunter und die Liste der Abstimmungen nennen das Jahr
  const short = placed.some((b) => b.title && !fits(b))
  return (
    <svg className="rd-reise-dates" width={g.width} height={56} aria-hidden="true">
      {placed
        .map((b) => (short ? { ...b, title: b.title.replace(/\s+\d{4}$/, '') } : b))
        // Band nur, wenn der Name der Session hineinpasst (sonst bleiben die Daten allein)
        .filter((b) => b.title && fits(b))
        .map((b) => (
          <g key={`${b.from}`}>
            <rect className="rd-band" x={b.x1} y={4} width={b.w} height={20} rx={10} />
            <text className="rd-band-t" x={b.x1 + b.w / 2} y={18} textAnchor="middle">
              {b.title}
            </text>
          </g>
        ))}
      {rounds.map((r, i) => (
        <text key={i} className={wide ? 'rd-date' : 'rd-date is-small'} x={g.xs[i]} y={46} textAnchor="middle">
          {day(r.date)}
        </text>
      ))}
      {endLabel && (
        <text className={wide ? 'rd-date' : 'rd-date is-small'} x={g.xEnd} y={46} textAnchor="middle">
          {endLabel}
        </text>
      )}
    </svg>
  )
}

function RowLabel({ row, hasDrafts, title }: { row: ReiseRow | null; hasDrafts: boolean; title: string }) {
  const { lang, m } = useI18n()
  const council = (c: CouncilKey) => m.council[COUNCIL[c]]
  if (!row)
    return (
      <div className="rd-reise-label">
        <span className="rd-reise-t">{hasDrafts ? m.rd.biz.loose : title}</span>
        {!hasDrafts && <span className="rd-reise-tail">{m.rd.biz.noDrafts}</span>}
      </div>
    )
  const t = row.tail
  const tail =
    t?.kind === 'agreed'
      ? t.finalPending
        ? m.rd.biz.tailAgreed
        : m.rd.biz.tailAgreedOnly
      : t?.kind === 'difference'
        ? m.rd.biz.tailDifference(t.rounds, m.rd.biz.backTo[COUNCIL[t.to]])
        : t?.kind === 'pending'
          ? m.rd.biz.goesTo[COUNCIL[t.to]]
          : t?.kind === 'last'
            ? `${council(t.node.council)}${m.punct.colon}${draftText(t.node.name, lang)}.${t.otherOpen ? ` ${m.rd.biz.stillOpen[COUNCIL[t.node.council === 'nr' ? 'sr' : 'nr']]}` : ''}`
            : row.nodes.length === 0
              ? m.rd.biz.noDecision
              : ''
  const decisions = [
    ...row.nodes.map((n) => `${formatDay(n.date, m, true)}, ${council(n.council)}${m.punct.colon}${draftText(n.name, lang)}`),
    ...row.undated.map((u) => [u.date ? formatDay(u.date, m, true) : '', draftText(u.name, lang)].filter(Boolean).join(', ')),
  ]
  return (
    <div className="rd-reise-label">
      {row.number != null && row.number > 0 && <span className="rd-reise-n">{m.rd.biz.draft(String(row.number))}</span>}
      <span className="rd-reise-t">{draftText(row.title, lang) || title}</span>
      {tail && <span className="rd-reise-tail">{tail}</span>}
      {decisions.length > 0 && (
        <ol className="visually-hidden" aria-label={m.rd.biz.decisions}>
          {decisions.map((d, i) => (
            <li key={i}>{d}</li>
          ))}
        </ol>
      )}
    </div>
  )
}

function RowGraphic({ g, rounds, row, votes, long, item }: { g: ReiseGeometry; rounds: { date: string; council: CouncilKey }[]; row: ReiseRow | null; votes: StationVote[][]; long: boolean; item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const lanes = lanesOf(votes, rounds, g.per)
  const y = (c: CouncilKey) => lanes[c]
  const nodes = row?.nodes ?? []
  const pts = nodes.map((n) => ({ x: g.xs[n.round], y: y(n.council) }))
  const last = nodes.at(-1)
  const tail = row?.tail
  const midY = (lanes.sr + lanes.nr) / 2
  // Ziel einer Abstimmung: Bericht der Station am Tag der Runde
  const reportOf = (i: number) => item.stations.find((s) => s.council === rounds[i].council && s.start <= rounds[i].date && rounds[i].date <= s.end)
  const go = (href: string) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    // Das Kästchen wächst beim Wechsel zum Musterzeichen der Abstimmung (B7)
    navigate(href, { from: e.currentTarget.querySelector('rect') })
  }
  return (
    <svg className="rd-reise-svg" width={g.width} height={lanes.height} aria-hidden="true">
      {(['sr', 'nr'] as const).map((c) => (
        <g key={c}>
          <line className="rd-lane" x1={g.x0 - 18} x2={g.width - 6} y1={y(c)} y2={y(c)} />
          <text className="rd-lane-t" x={0} y={y(c) + 4}>
            {long ? m.council[COUNCIL[c]] : m.businessPage.lane[COUNCIL[c]]}
          </text>
        </g>
      ))}
      {pts.length > 1 && <path className="rd-route" d={routePath(pts)} />}
      {last && tail?.kind === 'agreed' && tail.finalPending && (
        <>
          <path className="rd-route is-open" d={routePath([pts.at(-1)!, { x: g.xEnd - 16, y: midY }])} />
          <rect className="rd-end" x={g.xEnd - 16} y={lanes.sr - 14} width={32} height={lanes.nr - lanes.sr + 28} rx={16} />
        </>
      )}
      {last && (tail?.kind === 'difference' || tail?.kind === 'pending') && (
        <>
          <path className="rd-route is-open" d={routePath([pts.at(-1)!, { x: g.xs[last.round] + g.step, y: y(tail.to) }])} />
          <circle className="rd-next" cx={g.xs[last.round] + g.step} cy={y(tail.to)} r={9} />
        </>
      )}
      {votes.map((list, i) => {
        if (!list.length) return null
        const c = rounds[i].council
        const st = reportOf(i)
        return list.map((v, k) => {
          const r = Math.floor(k / g.per)
          const col = k % g.per
          const inRow = Math.min(g.per, list.length - r * g.per)
          const sx = g.xs[i] - (inRow * (SQ + SQ_GAP) - SQ_GAP) / 2 + col * (SQ + SQ_GAP)
          const sy = c === 'sr' ? lanes.sr - 16 - (r + 1) * (SQ + SQ_GAP) + SQ_GAP : lanes.nr + 16 + r * (SQ + SQ_GAP)
          const key = v.voteType === 'overall' || v.voteType === 'final'
          const what = [m.voteType[v.voteType], m.vote.result(v.result.yes, v.result.no)].join(', ')
          const rect = <rect className={`rd-sq ${patternClass(patternOfVoteIndex(v))}${key ? ' is-key' : ''}`} x={sx} y={sy} width={SQ} height={SQ} rx={1.5} />
          if (!st) return <g key={v.id}>{rect}</g>
          const href = votePath(lang, c, String(st.sessionId), v.id)
          return (
            <a key={v.id} href={href} tabIndex={-1} onClick={go(href)}>
              <title>{what}</title>
              {rect}
            </a>
          )
        })
      })}
      {nodes.map((n, i) => (
        <Node key={i} x={g.xs[n.round]} y={y(n.council)} cls={n.cls} title={draftText(n.name, lang)} />
      ))}
    </svg>
  )
}

// Legende: Knoten der vorkommenden Klassen, offen, Kästchen und Muster je Rat
export function ReiseLegend({ item, classes, patterns }: { item: BusinessAcross; classes: Map<string, DecisionClass> | null; patterns: { council: CouncilKey; names: string[] }[] }) {
  const { m } = useI18n()
  const reise = useMemo(() => reiseOf(item, classes), [item, classes])
  const present = new Set(reise.rows.flatMap((r) => r.nodes.map((n) => n.cls)))
  const order: DecisionClass[] = ['adopted', 'difference', 'agreed', 'rejected', 'other']
  const open = reise.rows.some((r) => r.tail && r.tail.kind !== 'last' && !(r.tail.kind === 'agreed' && !r.tail.finalPending))
  return (
    <div className="rd-legend">
      {(present.size > 0 || open) && (
        <ul className="rd-legend-row rd-legend-dec" aria-label={m.rd.biz.decisions}>
          {order
            .filter((c) => present.has(c))
            .map((c) => (
              <li key={c}>
                <svg width="26" height="26" aria-hidden="true">
                  <Node x={13} y={13} cls={c} />
                </svg>
                {m.rd.biz.cls[c]}
              </li>
            ))}
          {open && (
            <li>
              <svg width="34" height="12" aria-hidden="true">
                <path className="rd-route is-open" d="M2 6h30" />
              </svg>
              {m.rd.biz.open}
            </li>
          )}
          <li>
            <span className="rd-swatch rd-pat-1 is-key" aria-hidden="true" />
            {m.rd.biz.squareKey}
          </li>
        </ul>
      )}
      {!(present.size > 0 || open) && (
        <ul className="rd-legend-row" aria-label={m.rd.biz.squares}>
          <li>
            <span className="rd-swatch rd-pat-1 is-key" aria-hidden="true" />
            {m.rd.biz.squareKey}
          </li>
        </ul>
      )}
      {patterns.map((p) => (
        <ul key={p.council} className="rd-legend-row" aria-label={m.rd.biz.patternsOf(m.council[COUNCIL[p.council]])}>
          <li className="rd-legend-k" aria-hidden="true">
            {m.rd.biz.patternsOf(m.council[COUNCIL[p.council]])}
          </li>
          {p.names.map((n, i) => (
            <li key={i}>
              <span className={`rd-swatch ${patternClass(i)}`} aria-hidden="true" />
              {n}
            </li>
          ))}
          <li>
            <span className="rd-swatch rd-pat-rest" aria-hidden="true" />
            {m.rd.biz.squareRest}
          </li>
        </ul>
      ))}
    </div>
  )
}
