import { type MouseEvent, type RefObject, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { BusinessAcross, BusinessVorlagen, CouncilKey, DraftText, Group, GroupCode, Lang } from '../data/types'
import { formatDay, formatDayShort, pick, useI18n } from '../i18n'
import { stationMajorityName, stationVoteText } from '../lib/stationVote'
import type { PatternEntry } from '../lib/votes'
import { MajorityPattern } from './MajorityPattern'
import { VlChip } from './Vorlagen'
import { isBusinessKey } from '../lib/keyVote'
import { patternOfVoteIndex } from '../lib/patterns'
import {
  type DecisionClass,
  type ReiseGeometry,
  type ReiseRow,
  SQ,
  SQ_GAP,
  type StationVote,
  reiseGeometry,
  reiseOf,
  routePath,
  squareRows,
} from '../lib/reise'
import { automated, motionAllowed, motionEase, motionMs, prefersReducedMotion } from '../lib/motion'
import { at, routeStops, shouldBuild } from '../lib/reiseBuild'
import { navigate, votePath } from '../lib/route'
import { isReviewed, placeOfVote, sentenceIn } from '../lib/vorlagen'

// «Reise durch beide Räte»: pro Vorlage
// zwei Bahnen, Ständerat oben, Nationalrat unten; die Linie pendelt pro Runde (Rat, Tag) zwischen
// ihnen. Knoten: amtliche Beschlüsse nach Klasse aus den Regeln; Kästchen: die Abstimmungen dazu,
// einfarbig, Gesamt- und Schlussabstimmungen umrandet; offenes Ende gestrichelt. Das Muster einer
// Abstimmung zeigt die Vorschau: mit Maus beim Darüberfahren (Kästchen führt zur Abstimmung), auf
// Touch nach Antippen eines Tages in einer Karte unter der Grafik (Tafel ReiseEinfach, 19.12.2026). Die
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

// Muster je Rat aus dem Kopf der jüngsten Station: Namen und Mehrheit (Fraktionen) in der Folge von patterns.items
export interface ReisePatterns {
  council: CouncilKey
  majority: GroupCode[][]
}

interface Hover {
  v: StationVote
  c: CouncilKey
  rect: DOMRect
}

interface Picked {
  key: string
  round: number
}

// Maus oder Touch: Vorschau beim Darüberfahren nur mit feinem Zeiger, sonst Antippen eines Tages.
// Vorgerendert gilt die Maus (Kästchen sind Links wie bisher).
function useFinePointer() {
  const [fine, setFine] = useState(true)
  useEffect(() => {
    if (typeof matchMedia !== 'function') return
    const q = matchMedia('(hover: hover) and (pointer: fine)')
    const update = () => setFine(q.matches)
    update()
    q.addEventListener('change', update)
    return () => q.removeEventListener('change', update)
  }, [])
  return fine
}

export function Reise({ item, classes, laneLabel, patterns = [], vorlagen = null }: { item: BusinessAcross; classes: Map<string, DecisionClass> | null; laneLabel: 'long' | 'short' | 'auto'; patterns?: ReisePatterns[]; vorlagen?: BusinessVorlagen | null }) {
  const { lang, m } = useI18n()
  const fine = useFinePointer()
  const [hover, setHover] = useState<Hover | null>(null)
  const [picked, setPicked] = useState<Picked | null>(null)
  // Vorschau schliesst beim Scrollen (sie steht fest im Fenster) und mit Esc (WCAG 1.4.13). Beim Verlassen
  // des Kästchens bleibt sie kurz offen, damit der Zeiger auf sie wechseln kann.
  const leave = useRef<number | undefined>(undefined)
  const keep = () => clearTimeout(leave.current)
  const drop = () => {
    clearTimeout(leave.current)
    leave.current = window.setTimeout(() => setHover(null), 150)
  }
  useEffect(() => {
    if (!hover) return
    const close = () => setHover(null)
    const key = (e: KeyboardEvent) => e.key === 'Escape' && close()
    addEventListener('scroll', close, { passive: true, capture: true })
    addEventListener('keydown', key)
    return () => {
      removeEventListener('scroll', close, { capture: true })
      removeEventListener('keydown', key)
    }
  }, [hover])
  useEffect(() => () => clearTimeout(leave.current), [])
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
  // Ende der Zeitachse des Aufbaus: letzte Runde oder das weiteste offene Ende
  const lastU = Math.max(
    reise.rounds.length - 1,
    ...reise.rows.map((r) => {
      const t = r.tail
      const end = r.nodes.at(-1)
      if (t?.kind === 'agreed' && t.finalPending) return reise.rounds.length
      if (end && (t?.kind === 'difference' || t?.kind === 'pending')) return end.round + 1
      return 0
    }),
  )
  const phase = useBuild(ref, width)
  const inner = (
    <div className={`rd-reise-grid${wide ? '' : ' is-narrow'}`} style={{ ['--rd-label' as string]: wide ? `${LABEL_COL}px` : '0px', ['--rd-view' as string]: `${available}px` }}>
      <div className="rd-reise-head">
        {wide && <div />}
        <Header g={g} rounds={reise.rounds} item={item} lang={lang} endLabel={anyFinal ? m.rd.biz.end : ''} wide={wide} />
      </div>
      {rows.map(({ key, row, votes }) => (
        <div key={key} className="rd-reise-row">
          <RowLabel row={row} hasDrafts={reise.hasDrafts} title={pick(item.business.title, lang).trim()} />
          <RowGraphic
            g={g}
            rounds={reise.rounds}
            row={row}
            votes={votes}
            long={long}
            item={item}
            lastU={lastU}
            fine={fine}
            onHover={(v, c, el) => {
              keep()
              setHover({ v, c, rect: el.getBoundingClientRect() })
            }}
            onLeave={drop}
            picked={picked?.key === key ? picked.round : null}
            onPick={(round) => setPicked((p) => (p?.key === key && p.round === round ? null : { key, round }))}
          />
          {!fine && picked?.key === key && (
            <DayCard
              item={item}
              rounds={reise.rounds}
              label={row?.number ? m.rd.biz.draft(String(row.number)) : ''}
              votes={votes}
              round={picked.round}
              patterns={patterns}
              onPick={(round) => setPicked({ key, round })}
              onClose={() => {
                setPicked(null)
                ref.current?.focus({ preventScroll: true })
              }}
            />
          )}
        </div>
      ))}
    </div>
  )
  return (
    <div ref={ref} tabIndex={-1} className={`rd-reise${phase === 'pre' ? ' is-pre is-build' : phase === 'run' ? ' is-build' : ''}`}>
      {width > 0 &&
        (scroll ? (
          <div className="rd-reise-scroll" role="region" aria-label={m.rd.biz.scroll} tabIndex={0}>
            {inner}
          </div>
        ) : (
          inner
        ))}
      {fine && hover && <ReiseTip hover={hover} item={item} patterns={patterns} vorlagen={vorlagen} onEnter={keep} onLeave={drop} />}
      {!fine && width > 0 && !picked && <p className="rd-pick-hint">{m.rd.biz.pickHint}</p>}
    </div>
  )
}

// Muster einer Abstimmung für die Vorschau: Spalten der Fraktionen (oben in der Mehrheit) und Name
function patternView(v: StationVote, c: CouncilKey, item: BusinessAcross, patterns: ReisePatterns[], lang: Lang, m: ReturnType<typeof useI18n>['m']): { entries: PatternEntry[] | null; text: string } {
  if (v.filtered) return { entries: null, text: m.rd.biz.tipFiltered }
  const i = patternOfVoteIndex(v)
  const p = patterns.find((x) => x.council === c)
  if (i == null || !p || !p.majority[i]) return { entries: null, text: m.rd.biz.tipRest }
  const maj = new Set(p.majority[i])
  const entries = (item.groups[c] ?? []).map((g) => ({ code: g.code, side: maj.has(g.code) ? ('in' as const) : ('out' as const) }))
  return { entries, text: m.rd.biz.rowMajority(stationMajorityName(v, item.groups[c] ?? [], p.majority[i], lang, m)) }
}

const dayLabel = (iso: string, m: ReturnType<typeof useI18n>['m']) => {
  const d = formatDayShort(iso, m)
  return `${d.weekday} ${new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'numeric', year: 'numeric' }).format(new Date(`${iso}T12:00:00`))}`
}

function PatternLine({ v, c, item, patterns, size }: { v: StationVote; c: CouncilKey; item: BusinessAcross; patterns: ReisePatterns[]; size: 'word' | 'tip' }) {
  const { lang, m } = useI18n()
  const p = patternView(v, c, item, patterns, lang, m)
  return (
    <span className="rd-pat-line">
      {p.entries && <MajorityPattern entries={p.entries} groups={(item.groups[c] ?? []) as unknown as Group[]} size={size} decorative />}
      <span>{p.text}</span>
    </span>
  )
}

// Vorschau mit Maus: Tag, Abstimmung, Kurzbeschrieb des Artikels (KI, wenn vorhanden), Ergebnis, Muster; steht fest im Fenster unter (oder über) dem Kästchen
function ReiseTip({ hover, item, patterns, vorlagen, onEnter, onLeave }: { hover: Hover; item: BusinessAcross; patterns: ReisePatterns[]; vorlagen: BusinessVorlagen | null; onEnter: () => void; onLeave: () => void }) {
  const { lang, m } = useI18n()
  const { v, c, rect } = hover
  // Der Satz gilt dem Artikel, nicht der einzelnen Abstimmung: in der Vorschau nur, wenn der Artikel genau
  // diese eine Abstimmung hat
  const article = vorlagen ? placeOfVote(vorlagen, c, v.id, null)?.article : null
  const sentence = article?.votes.length === 1 ? sentenceIn(article.sentence, lang) : null
  const w = 340
  // Höhe nach dem Rendern gemessen (der Satz ist verschieden lang), dann ganz ins Fenster geschoben
  const box = useRef<HTMLDivElement>(null)
  const [h, setH] = useState(0)
  useLayoutEffect(() => {
    if (box.current) setH(box.current.offsetHeight)
  }, [v.id, lang])
  const need = h + 22
  // Kästchen des Ständerats liegen über der Bahn, die des Nationalrats darunter: die Vorschau geht von der
  // Bahn weg, damit sie die Linie nicht verdeckt; reicht der Platz nicht, auf die andere Seite;
  // reicht er nirgends, auf die grössere
  const spaceBelow = innerHeight - rect.bottom
  const roomBelow = spaceBelow > need
  const roomAbove = rect.top > need
  const below = roomBelow && roomAbove ? c === 'nr' : roomBelow || (!roomAbove && spaceBelow > rect.top)
  const left = Math.max(12, Math.min(rect.left + rect.width / 2 - w / 2, innerWidth - w - 12))
  const top = below ? rect.bottom + 10 : rect.top - 10 - h
  const style = { position: 'fixed' as const, left, top: Math.max(12, Math.min(top, innerHeight - h - 12)), width: w }
  return (
    <div ref={box} className="tip rd-tip" role="tooltip" style={style} onPointerEnter={onEnter} onPointerLeave={onLeave}>
      <p className="tip-meta">{`${m.council[COUNCIL[c]]} · ${dayLabel(v.start.slice(0, 10), m)}`}</p>
      <p className="tip-title">{stationVoteText(v, lang, m).what}</p>
      {sentence && vorlagen && (
        <p className="rd-tip-ai">
          <VlChip reviewed={isReviewed(vorlagen, lang)} />
          <span lang={sentence.lang !== lang ? sentence.lang : undefined}>{sentence.text}</span>
        </p>
      )}
      <p className="rd-tip-res">
        <strong>{m.sessionPage.result(v.result.yes, v.result.no)}</strong> {m.vote[v.result.outcome]}
      </p>
      <PatternLine v={v} c={c} item={item} patterns={patterns} size="tip" />
      <p className="rd-tip-hint">{m.rd.biz.tipOpen}</p>
    </div>
  )
}

// Touch: Karte zum angetippten Tag direkt unter der Grafik der Vorlage (bleibt beim Verschieben stehen), mit allen Abstimmungen des Tages zur Vorlage.
// Pfeile wechseln zum vorherigen und nächsten Tag mit Abstimmungen; jede Zeile führt zur Abstimmung.
function DayCard({ item, rounds, label, votes, round, patterns, onPick, onClose }: { item: BusinessAcross; rounds: { date: string; council: CouncilKey }[]; label: string; votes: StationVote[][]; round: number; patterns: ReisePatterns[]; onPick: (round: number) => void; onClose: () => void }) {
  const { lang, m } = useI18n()
  const r = rounds[round]
  const list = votes[round] ?? []
  const withVotes = votes.map((l, i) => (l.length ? i : -1)).filter((i) => i >= 0)
  const at = withVotes.indexOf(round)
  const prev = at > 0 ? withVotes[at - 1] : null
  const next = at >= 0 && at < withVotes.length - 1 ? withVotes[at + 1] : null
  const st = item.stations.find((s) => s.council === r.council && s.start <= r.date && r.date <= s.end)
  // Karte ins Bild holen (unten liegt auf dem Handy die Tableiste, siehe scroll-margin im CSS)
  const box = useRef<HTMLElement>(null)
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: 'nearest', behavior: motionAllowed() ? 'smooth' : 'auto' })
  }, [round])
  return (
    <section ref={box} className="rd-day" aria-label={m.rd.biz.dayCard}>
      <div className="rd-day-head">
        <button type="button" className="rd-day-nav" aria-label={m.rd.biz.dayPrev} disabled={prev == null} onClick={() => prev != null && onPick(prev)}>
          ‹
        </button>
        <div className="rd-day-t" aria-live="polite">
          <strong>{dayLabel(r.date, m)}</strong>
          <span className="rd-day-meta">{[m.council[COUNCIL[r.council]], label, m.businessPage.votes(list.length)].filter(Boolean).join(' · ')}</span>
        </div>
        <button type="button" className="rd-day-nav" aria-label={m.rd.biz.dayNext} disabled={next == null} onClick={() => next != null && onPick(next)}>
          ›
        </button>
        <button type="button" className="rd-day-x" aria-label={m.vote.close} onClick={onClose}>
          ×
        </button>
      </div>
      {list.length === 0 ? (
        <p className="rd-day-empty">{m.rd.biz.dayNone}</p>
      ) : (
        <ul className="rd-day-list">
          {list.map((v) => {
            // Die Vorlage steht schon im Kopf der Karte
            const what = stationVoteText(v, lang, m).subject || m.voteType[v.voteType]
            const body = (
              <>
                <span className="rd-day-what">
                  <strong>{what}</strong>
                  <PatternLine v={v} c={r.council} item={item} patterns={patterns} size="word" />
                </span>
                <span className="rd-day-res">{m.sessionPage.result(v.result.yes, v.result.no)}</span>
                <span className="rd-day-go" aria-hidden="true">
                  ›
                </span>
              </>
            )
            return (
              <li key={v.id}>
                {st ? (
                  <a className={`rd-day-row${isBusinessKey(v) ? ' is-key' : ''}`} href={votePath(lang, r.council, String(st.sessionId), v.id)}>
                    {body}
                  </a>
                ) : (
                  <span className={`rd-day-row${isBusinessKey(v) ? ' is-key' : ''}`}>{body}</span>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

type BuildPhase = 'end' | 'pre' | 'run'

// Aufbau der Reise (docs/ui.md «Bewegung»): nur wenn die Grafik beim Laden nicht im Bild lag und
// Bewegung erlaubt ist. Bis zum ersten Sichtbarwerden hält die Klasse is-pre den Startzustand (das
// vorgerenderte HTML zeigt immer das Endbild); dann zeichnet die Web Animations API die Linie
// (stroke-dashoffset, linear) und blendet Knoten und Kästchen an ihrem Halt ein, gesamt
// --motion-build. Antippen der Grafik oder eine Taste springt ans Ende. Einmal je Besuch der Seite.
function useBuild(ref: RefObject<HTMLDivElement | null>, width: number): BuildPhase {
  const [phase, setPhase] = useState<BuildPhase>('end')
  const [seen, setSeen] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const r = el.getBoundingClientRect()
    if (shouldBuild({ reduced: prefersReducedMotion(), automated: automated(), box: r, viewHeight: innerHeight })) setPhase('pre')
  }, [ref])
  useEffect(() => {
    const el = ref.current
    if (phase !== 'pre' || seen || !el || typeof IntersectionObserver !== 'function') return
    const io = new IntersectionObserver(
      (entries) => {
        const e = entries[0]
        const view = e.rootBounds?.height ?? innerHeight
        if (e.isIntersecting && (e.intersectionRatio >= 0.25 || e.intersectionRect.height >= view * 0.4)) {
          io.disconnect()
          setSeen(true)
        }
      },
      { threshold: [0, 0.1, 0.25, 0.5] },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [ref, phase, seen])
  const anims = useRef<Animation[]>([])
  useLayoutEffect(() => {
    const el = ref.current
    if (phase !== 'pre' || !seen || !el || width <= 0) return
    if (!motionAllowed() || typeof el.animate !== 'function') {
      setPhase('end')
      return
    }
    const total = motionMs('--motion-build')
    const fade = Math.min(total, motionMs('--motion-feedback'))
    const span = total - fade
    const easeOut = motionEase('--ease-out')
    const list: Animation[] = []
    for (const p of el.querySelectorAll<SVGPathElement>('[data-bk]')) {
      const stops = (p.dataset.bk ?? '').split(',').map((x) => x.split(':').map(Number))
      const f0 = stops[0][0]
      const f1 = stops.at(-1)![0]
      if (!(f1 > f0)) continue
      const keys = stops.map(([fi, offset]) => ({ strokeDashoffset: offset, offset: (fi - f0) / (f1 - f0) }))
      list.push(p.animate(keys, { delay: f0 * span, duration: (f1 - f0) * span, easing: 'linear', fill: 'backwards' }))
    }
    for (const m of el.querySelectorAll<SVGElement>('[data-bt]')) {
      const bd = Number(m.dataset.bd ?? 0) * span
      list.push(m.animate([{ opacity: 0 }, { opacity: 1 }], { delay: Number(m.dataset.bt) * span, duration: Math.max(fade, bd), easing: bd ? 'linear' : easeOut, fill: 'backwards' }))
    }
    anims.current = list
    setPhase('run')
  }, [ref, phase, seen, width])
  // Während des Aufbaus: Antippen der Grafik oder eine Taste springt ans Ende
  useEffect(() => {
    const el = ref.current
    if (phase !== 'run' || !el) return
    const list = anims.current
    const skip = () => list.forEach((a) => a.finish())
    el.addEventListener('pointerdown', skip)
    document.addEventListener('keydown', skip)
    let live = true
    Promise.all(list.map((a) => a.finished))
      .catch(() => {})
      .finally(() => live && setPhase('end'))
    return () => {
      live = false
      el.removeEventListener('pointerdown', skip)
      document.removeEventListener('keydown', skip)
    }
  }, [ref, phase])
  return phase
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

function RowGraphic({ g, rounds, row, votes, long, item, lastU, fine, onHover, onLeave, picked, onPick }: { g: ReiseGeometry; rounds: { date: string; council: CouncilKey }[]; row: ReiseRow | null; votes: StationVote[][]; long: boolean; item: BusinessAcross; lastU: number; fine: boolean; onHover: (v: StationVote, c: CouncilKey, el: Element) => void; onLeave: () => void; picked: number | null; onPick: (round: number) => void }) {
  const { lang, m } = useI18n()
  // Gewählter Tag bleibt in der waagrecht verschiebbaren Grafik sichtbar (Pfeile der Tageskarte)
  const selRef = useRef<SVGRectElement>(null)
  useEffect(() => {
    if (picked != null) selRef.current?.scrollIntoView?.({ inline: 'nearest', block: 'nearest' })
  }, [picked])
  const lanes = lanesOf(votes, rounds, g.per)
  const y = (c: CouncilKey) => lanes[c]
  const nodes = row?.nodes ?? []
  const pts = nodes.map((n) => ({ x: g.xs[n.round], y: y(n.council) }))
  const last = nodes.at(-1)
  const tail = row?.tail
  const midY = (lanes.sr + lanes.nr) / 2
  // Aufbau: Zeitpunkt jeder Marke als Anteil der Dauer, die Linie mit Haltepunkten je Knoten
  const f = (u: number) => at(u, lastU).toFixed(4)
  const stops = routeStops(pts, nodes.map((n) => n.round), lastU)
  const tailTo = last && tail?.kind === 'agreed' && tail.finalPending ? rounds.length : last ? last.round + 1 : 0
  const tailAttrs = last ? { 'data-bt': f(last.round), 'data-bd': (at(tailTo, lastU) - at(last.round, lastU)).toFixed(4) } : {}
  // Ziel einer Abstimmung: Bericht der Station am Tag der Runde
  const reportOf = (i: number) => item.stations.find((s) => s.council === rounds[i].council && s.start <= rounds[i].date && rounds[i].date <= s.end)
  const go = (href: string) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    // Das Kästchen wächst beim Wechsel zum Musterzeichen der Abstimmung
    navigate(href, { from: e.currentTarget.querySelector('rect') })
  }
  return (
    <svg className="rd-reise-svg" width={g.width} height={lanes.height} aria-hidden="true">
      {picked != null && <rect ref={selRef} className="rd-col-sel" x={g.xs[picked] - g.step / 2 + 3} y={2} width={g.step - 6} height={lanes.height - 4} rx={10} />}
      {(['sr', 'nr'] as const).map((c) => (
        <g key={c}>
          <line className="rd-lane" x1={g.x0 - 18} x2={g.width - 6} y1={y(c)} y2={y(c)} />
          <text className="rd-lane-t" x={0} y={y(c) + 4}>
            {long ? m.council[COUNCIL[c]] : m.businessPage.lane[COUNCIL[c]]}
          </text>
        </g>
      ))}
      {pts.length > 1 && <path className="rd-route" d={routePath(pts)} pathLength={1} data-bk={stops.map((x) => `${x.f.toFixed(4)}:${x.offset}`).join(',') || undefined} />}
      {last && tail?.kind === 'agreed' && tail.finalPending && (
        <>
          <path className="rd-route is-open" d={routePath([pts.at(-1)!, { x: g.xEnd - 16, y: midY }])} {...tailAttrs} />
          <rect className="rd-end" data-bt={f(tailTo)} x={g.xEnd - 16} y={lanes.sr - 14} width={32} height={lanes.nr - lanes.sr + 28} rx={16} />
        </>
      )}
      {last && (tail?.kind === 'difference' || tail?.kind === 'pending') && (
        <>
          <path className="rd-route is-open" d={routePath([pts.at(-1)!, { x: g.xs[last.round] + g.step, y: y(tail.to) }])} {...tailAttrs} />
          <circle className="rd-next" data-bt={f(tailTo)} cx={g.xs[last.round] + g.step} cy={y(tail.to)} r={9} />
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
          const key = isBusinessKey(v)
          // Entscheidende Abstimmung hohl mit Rand (Rand innen, gleiche Grösse wie die übrigen)
          const rect = key ? <rect className="rd-sq is-key" data-bt={f(i)} x={sx + 1} y={sy + 1} width={SQ - 2} height={SQ - 2} rx={1} /> : <rect className="rd-sq" data-bt={f(i)} x={sx} y={sy} width={SQ} height={SQ} rx={1.5} />
          if (!st) return <g key={v.id}>{rect}</g>
          if (!fine) return <g key={v.id}>{rect}</g>
          const href = votePath(lang, c, String(st.sessionId), v.id)
          return (
            <a key={v.id} href={href} tabIndex={-1} onClick={go(href)} onPointerEnter={(e) => onHover(v, c, e.currentTarget)} onPointerLeave={onLeave}>
              {rect}
            </a>
          )
        })
      })}
      {nodes.map((n, i) => (
        <g key={i} className="rd-node-at" data-bt={f(n.round)}>
          <Node x={g.xs[n.round]} y={y(n.council)} cls={n.cls} title={draftText(n.name, lang)} />
        </g>
      ))}
      {/* Touch: ein Tag (Runde) ist eine Fläche, so breit wie sein Schritt, mindestens 44 px hoch */}
      {!fine &&
        votes.map((list, i) =>
          list.length ? <rect key={`hit${i}`} className="rd-col-hit" x={g.xs[i] - g.step / 2} y={0} width={g.step} height={lanes.height} onClick={() => onPick(i)} /> : null,
        )}
    </svg>
  )
}

// Legende: Knoten der vorkommenden Klassen, offen und umrandete Kästchen; Muster nur in der Vorschau
export function ReiseLegend({ item, classes }: { item: BusinessAcross; classes: Map<string, DecisionClass> | null }) {
  const { m } = useI18n()
  const reise = useMemo(() => reiseOf(item, classes), [item, classes])
  const present = new Set(reise.rows.flatMap((r) => r.nodes.map((n) => n.cls)))
  const order: DecisionClass[] = ['adopted', 'difference', 'agreed', 'rejected', 'other']
  const open = reise.rows.some((r) => r.tail && r.tail.kind !== 'last' && !(r.tail.kind === 'agreed' && !r.tail.finalPending))
  // Umrandet sind die entscheidenden Abstimmungen des Geschäfts; die Legende nennt nur vorkommende Typen
  const keyTypes = new Set(item.stations.flatMap((s) => s.votes.filter(isBusinessKey).map((v) => v.voteType)))
  const keyText = keyTypes.size ? m.rd.biz.squareKey(keyTypes.has('final') || keyTypes.has('overall'), keyTypes.has('proposal')) : null
  const keyItem = keyText && (
    <li>
      <span className="rd-swatch rd-sq-swatch is-key" aria-hidden="true" />
      {keyText}
    </li>
  )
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
          {keyItem}
        </ul>
      )}
      {!(present.size > 0 || open) && keyItem && (
        <ul className="rd-legend-row" aria-label={m.rd.biz.squares}>
          {keyItem}
        </ul>
      )}
    </div>
  )
}
