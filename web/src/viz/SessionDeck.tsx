import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { scaleLinear } from 'd3'
import type { Group, GroupCode, Patterns, PatternSessionPoint, Scale, SessionHead } from '../data/types'
import { listJoin, listParts, pct, useI18n } from '../i18n'
import type { Messages } from '../i18n'
import { type DeckSlide, axisFromLegislature, barValues, boxBlocks, boxColumns, campSides } from '../lib/deck'
import { deckPlan, patternTemplate, slideNames, slideText } from '../lib/deckText'
import { abbrs } from '../lib/groups'
import { majorityNaming } from '../lib/majorityName'
import { useSwipe } from '../lib/useSwipe'
import { CompareBars } from './CompareBars'
import { SeatHall } from './SeatHall'
import { Link } from '../layout/Link'
import { prefersReducedMotion } from '../lib/motion'
import { memory, useSwitchAnnounce } from '../lib/glide'

// Kopf der Sessionsbilanz als Folienfolge (PLAN M3.10, Spec «Bilanz-Kopf als Folien»,
// 11.12.2026). Eine Folie = ein Satz (h2) und ein Bild, das dasselbe zeigt: Musterzeichen, Zähler,
// Kästchen, Vergleich mit früheren Sessionen. Kein automatisches Weiterblättern (A46). Alle Folien
// stehen im HTML (Vorrendern), inaktive unsichtbar, inert und in derselben Rasterzelle, damit der
// Block so hoch ist wie die längste Folie. Pfeiltasten nur mit Fokus im Block.
// Wischen wie im Intro (A61, lib/useSwipe.ts) als Zusatz zu Segmenten, Zurück und Weiter: auf der
// Bühne, touch-action pan-y nur dort; mit der Maus nur, wenn das Ziehen auf dem Bild beginnt
// (Musterzeichen, Zahl, Kästchen, Balken), nie auf Text, damit Sätze markierbar bleiben.
// Legislatur (Tafel IALegislatur, A59): dieselben Folien, statt Kästchen und Vergleich ein
// Anteilbalken und ein Balken pro Session der Legislatur (perSession des Exports), ohne Punkt und
// ohne Einordnungswort; die Spanne der abgeschlossenen Sessionen aus scale.

const TOKEN = ['\u0000', '\u0001', '\u0002'] // Platzhalter für Namen und die verlinkte Anzahl im Satz, ersetzt durch Knoten

// Felder, die Session und Legislatur gleich führen
type DeckReport = Pick<SessionHead, 'totals' | 'belowMinimum' | 'status' | 'source' | 'coalitionTypes' | 'headline' | 'minVotes' | 'axisBasis' | 'crossCampScale' | 'councilSeats'>

interface Props {
  report: DeckReport
  patterns: Patterns | null
  groups: Group[]
  // Session: Rats-Index der Legislatur (null ohne Index). Legislatur: perSession des Exports selbst.
  perSession: PatternSessionPoint[] | null
  indexItems: { majority: GroupCode[] }[] | null // Muster derselben Legislatur im Index (nur Session)
  mode?: 'session' | 'legislature'
  // Ziel der Anzahl im Satz einer Muster-Folie: die Liste genau dieser Abstimmungen (lib/voteFilter.ts)
  countHref?: (majority: GroupCode[]) => string | null
  // Bewegung beim Wechsel: Rat der Seite, damit der Punkt nur innerhalb eines Rats gleitet, und Rat
  // mit Zeitraum für die Ansage des neuen Satzes
  council?: string
  announce?: { council: string; period: string }
  // «Sitze: Stand ‹Session›» unter dem Halbrund, wenn die Sitze aus einer anderen Session stammen (M2.3)
  seatsNote?: string | null
}

interface Slide {
  key: string
  short: string
  sentence: ReactNode
  text: string // derselbe Satz als Text (Ansage)
  count: number
  share: number | null
  scale: Scale | null
  bars: number[] | null
  // Legislatur: ein Wert pro Session, null unter der Mindestzahl (kein Anteil)
  legBars: (number | null)[] | null
  majority: GroupCode[] | null
  note: ReactNode
}

// Dieselbe Aussage über Sessionen und Räte hinweg: lagerübergreifend oder das Muster (seine Fraktionen)
function slideIdentity(s: Slide): string {
  return s.majority ? s.majority.join('.') : 'cross'
}

// Setzt Knoten an die Stellen der Platzhalter
function fill(text: string, nodes: ReactNode[]): ReactNode {
  const out: ReactNode[] = []
  let rest = text
  let k = 0
  for (;;) {
    let at = -1
    let which = -1
    TOKEN.forEach((t, i) => {
      const p = rest.indexOf(t)
      if (p >= 0 && (at < 0 || p < at)) {
        at = p
        which = i
      }
    })
    if (at < 0) break
    out.push(rest.slice(0, at), <span key={k++}>{nodes[which]}</span>)
    rest = rest.slice(at + 1)
  }
  out.push(rest)
  return out
}

// Fraktionsnamen ohne Umbruch im Bindestrich («Mitte-EVP»), je Name ein nowrap
function nameList(names: string[], m: Messages): ReactNode {
  return listParts(names, m).map((p, i) =>
    p.type === 'element' ? (
      <span key={i} className="nowrap">
        {p.value}
      </span>
    ) : (
      p.value
    ),
  )
}

// Name mit den Kürzeln ohne Umbruch im Bindestrich («alle ausser Mitte-EVP und FDP»)
function nowrapIn(text: string, names: string[]): ReactNode {
  const out: ReactNode[] = []
  let rest = text
  names.forEach((n, i) => {
    const at = rest.indexOf(n)
    if (at < 0) return
    out.push(
      rest.slice(0, at),
      <span key={i} className="nowrap">
        {n}
      </span>,
    )
    rest = rest.slice(at + n.length)
  })
  out.push(rest)
  return out
}

// Satz einer Muster-Folie: Namen an der Stelle des ersten Platzhalters, die erste Anzahl als Link zur
// Liste dieser Abstimmungen (ohne Ziel bleibt sie Text)
function linkedSentence(text: string, count: number, names: ReactNode, href: string | null, title: string): ReactNode {
  if (!href) return fill(text, [names])
  const re = new RegExp(`(^|[^\\d])${count}(?!\\d)`)
  const at = text.search(re)
  if (at < 0) return fill(text, [names])
  const start = text.slice(at).startsWith(String(count)) ? at : at + 1
  // Aussage fett bis vor die Anzahl, Anzahl und Rest normal (Tafel DSRat)
  return [
    <b key="pre" className="bk-pre">
      {fill(text.slice(0, start), [names])}
    </b>,
    <Link key="n" className="bk-count-link" href={href} title={title}>
      {count}
    </Link>,
    <span key="post">{fill(text.slice(start + String(count).length), [names])}</span>,
  ]
}

// Maus-Ziehen beginnt nur auf dem Bild einer Folie, nie auf Text
const PICTURE = '.rd-hall, .bk-num, .bk-boxes, .bk-plot, .lg-share'
function onPicture(target: Element): boolean {
  return !!target.closest(PICTURE)
}

export function SessionDeck({ report, patterns, groups, perSession, indexItems, mode = 'session', countHref, council, announce, seatsNote = null }: Props) {
  const { lang, m } = useI18n()
  const counted = report.totals.counted
  const below = report.belowMinimum
  const provisional = report.status === 'provisional'
  const rules = (report.source.rules ?? {}) as { scale?: { min_sessions?: unknown; digits?: unknown } }
  const minSessions = typeof rules.scale?.min_sessions === 'number' ? rules.scale.min_sessions : null
  const digits = typeof rules.scale?.digits === 'number' ? rules.scale.digits : null
  const k = patterns?.items.length ?? 0

  const crossItem = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const plan: DeckSlide<Patterns['items'][number]>[] = deckPlan(report, patterns)
  // Sätze als Text (Ansage) wie in der Beschreibung der Seite (lib/deckText.ts)
  const textReport = { totals: report.totals, headline: report.headline, coalitionTypes: report.coalitionTypes, groups }

  const codesText = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const codesNode = (codes: GroupCode[]) => nameList(abbrs(groups, codes, lang), m)
  // Name des Musters im Satz wie in lib/deckText.ts (slideNames), Kürzel ohne Umbruch
  const slideNode = (s: Extract<DeckSlide<Patterns['items'][number]>, { kind: 'pattern' }>): ReactNode => {
    const naming = s.role === 'among' ? null : majorityNaming(groups, s.item.majority)
    return naming?.kind === 'except' ? nowrapIn(slideNames(s, groups, lang, m), abbrs(groups, naming.missing, lang)) : codesNode(s.item.majority)
  }
  const sides = campSides(groups)
  const legislature = axisFromLegislature(report.axisBasis)
  // Kurzname in den Schritt-Knöpfen: gleichauf liegende Muster ohne Rangwort
  const ord = [m.deck.shortFirst, m.deck.shortSecond, m.deck.shortThird]
  const leg = mode === 'legislature'
  const legBars = (value: (p: PatternSessionPoint) => number | null | undefined) =>
    leg && perSession?.length ? perSession.map((p) => (p.belowMinimum ? null : (value(p) ?? null))) : null

  const slides: Slide[] = plan.map((s, i) => {
    if (s.kind === 'cross') {
      const text = slideText(s, textReport, k, lang, m)
      const scale = report.crossCampScale ?? null
      return {
        key: 'cross',
        short: m.deck.shortCross,
        sentence: text,
        text,
        count: crossItem?.count ?? 0,
        share: below ? null : (crossItem?.share ?? null),
        scale,
        bars: leg ? null : barValues(scale, perSession, (p) => p.crossCamp.share, digits),
        legBars: legBars((p) => p.crossCamp.share),
        majority: null,
        note: sides ? fill(m.deck.camps(TOKEN[0], TOKEN[1], legislature), [codesNode(sides[0]), codesNode(sides[1])]) : null,
      }
    }
    const it = s.item
    const role = s.role
    const tpl = patternTemplate(s, k, m)
    const scale = it.scale ?? null
    return {
      key: `p${it.index}`,
      short: role === 'tie' ? m.deck.shortTie : (ord[i] ?? ord[ord.length - 1]),
      sentence: linkedSentence(tpl(TOKEN[0], it.count, counted), it.count, slideNode(s), countHref?.(it.majority) ?? null, m.rd.filter.toList(it.count)),
      text: slideText(s, textReport, k, lang, m),
      count: it.count,
      share: below ? null : it.share,
      scale,
      // Index und Export müssen dasselbe Muster an derselben Stelle führen, sonst Bereichsbalken
      bars:
        !leg && indexItems?.[it.index]?.majority.join() === it.majority.join()
          ? barValues(scale, perSession, (p) => p.patterns[it.index]?.share, digits)
          : null,
      // Legislatur: perSession stammt aus demselben Export, patterns[i] gehört zu items[i]
      legBars: legBars((p) => p.patterns[it.index]?.share),
      majority: it.majority,
      note: null,
    }
  })

  const n = slides.length
  // Nach einem Wechsel von Rat oder Session dieselbe Aussage wie vorher, wenn es sie hier gibt
  // (dieselbe Sache: lagerübergreifend oder dasselbe Muster); sonst die erste
  const deckSlot = `deck|${mode}`
  const [idx, setIdx] = useState(() => {
    const was = memory.recall(deckSlot)?.keys().next().value
    const i = was ? slides.findIndex((s) => slideIdentity(s) === was) : -1
    return i >= 0 ? i : 0
  })
  useEffect(() => {
    const s = slides[idx]
    if (s) memory.record(deckSlot, new Map([[slideIdentity(s), [idx]]]))
  })
  useSwitchAnnounce(announce && slides[idx] ? m.motion.switched(announce.council, announce.period, slides[idx].text) : null)
  const [said, setSaid] = useState('')
  const [reduced] = useState(prefersReducedMotion)
  const backRef = useRef<HTMLButtonElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)
  const refocus = useRef<'back' | 'next' | null>(null)

  useEffect(() => {
    const to = refocus.current
    if (!to) return
    refocus.current = null
    ;(to === 'next' ? nextRef : backRef).current?.focus()
  }, [idx])

  const go = (i: number) => {
    const to = Math.max(0, Math.min(n - 1, i))
    if (to === idx) return
    const active = document.activeElement
    // Wird der fokussierte Pfeil deaktiviert (Zurück auf der ersten, Weiter auf der letzten Folie),
    // geht der Fokus auf den anderen Pfeil
    if (active === backRef.current && to === 0) refocus.current = 'next'
    if (active === nextRef.current && to === n - 1) refocus.current = 'back'
    setIdx(to)
    setSaid(m.deck.goTo(to + 1, n, slides[to].text))
  }

  const swipe = useSwipe({ onSwipe: (d) => go(idx + d), canNext: idx < n - 1, canPrev: idx > 0, mouseStart: onPicture })

  if (!n) return null

  const onKey = (e: KeyboardEvent<HTMLElement>) => {
    if (n < 2) return
    const map: Record<string, number> = { ArrowRight: idx + 1, ArrowLeft: idx - 1, Home: 0, End: n - 1 }
    if (!(e.key in map) || e.altKey || e.ctrlKey || e.metaKey) return
    e.preventDefault()
    go(map[e.key])
  }

  const deck = n > 1
  const last = idx === n - 1
  const sectionCls = ['bk-deck', deck ? '' : 'bk-single', reduced ? 'bk-still' : ''].filter(Boolean).join(' ')

  return (
    <div className="bk bk-card">
      <section
        className={sectionCls}
        aria-label={leg ? m.deck.stepsLeg : m.deck.steps}
        aria-roledescription={deck ? m.deck.roledesc : undefined}
        onKeyDown={deck ? onKey : undefined}
      >
        {deck && (
          <div className="bk-top">
            <p className="bk-stepof" aria-hidden="true">
              {m.deck.stepOf(idx + 1, n)}
            </p>
            <div className="bk-arrows">
              <button ref={backRef} type="button" className="bk-arrow" onClick={() => go(idx - 1)} disabled={idx === 0} aria-label={m.deck.back}>
                <span aria-hidden="true">‹</span>
              </button>
              <button ref={nextRef} type="button" className="bk-arrow" onClick={() => go(idx + 1)} disabled={last} aria-label={m.deck.next}>
                <span aria-hidden="true">›</span>
              </button>
            </div>
          </div>
        )}
        <div
          className={`bk-stage${deck ? ' bk-swipe' : ''}${swipe.dragging ? ' drag' : ''}`}
          style={swipe.offset ? { transform: `translateX(${swipe.offset}px)` } : undefined}
          {...(deck ? swipe.handlers : {})}
        >
          {slides.map((s, i) => {
            const on = !deck || i === idx
            return (
              <div
                key={s.key}
                className={`bk-slide${on ? ' on' : ''}${s.majority ? '' : ' solo'}`}
                aria-hidden={on ? undefined : true}
                inert={!on}
              >
                <SlideBody
                  slide={s}
                  first={i === 0}
                  counted={counted}
                  groups={groups}
                  seats={report.councilSeats.total}
                  hallLabel={s.majority ? m.bilanz.hallAria(codesText(s.majority)) : ''}
                  provisional={provisional}
                  below={below}
                  minVotes={report.minVotes}
                  minSessions={minSessions}
                  closedOnly={leg && !!perSession && perSession.some((p) => p.status !== 'final')}
                  glide={council && !leg ? `${council}|${slideIdentity(s)}` : null}
                  seatsNote={seatsNote}
                  m={m}
                />
              </div>
            )
          })}
        </div>
        {deck && (
          <span className="visually-hidden" aria-live="polite">
            {said}
          </span>
        )}
      </section>
    </div>
  )
}

interface BodyProps {
  slide: Slide
  first: boolean
  counted: number
  groups: Group[]
  seats: number
  hallLabel: string
  provisional: boolean
  below: boolean
  minVotes: number
  minSessions: number | null
  closedOnly: boolean // Legislatur: die Spanne gilt nur für die abgeschlossenen Sessionen
  glide: string | null
  seatsNote: string | null
  m: Messages
}

// Eine Folie als Raster mit benannten Bereichen (styles.css, .bk-slide): am Handy eine Spalte mit
// Zeichen und Zähler nebeneinander, ab 1000 px zwei Spalten (links Satz, Zeichen, Lager-Satz;
// rechts Zähler, Kästchen, Legende, Vergleich). Jeder Teil steht nur einmal im HTML.
function SlideBody({ slide: s, first, counted, groups, seats, hallLabel, provisional, below, minVotes, minSessions, closedOnly, glide, seatsNote, m }: BodyProps) {
  const cross = s.majority == null
  return (
    <>
      <h2 className={first ? 'bk-h bk-lead' : 'bk-h'}>{s.sentence}</h2>
      {s.note && <p className="bk-note">{s.note}</p>}
      <div className="bk-fig">
        {s.majority ? (
          <div className="bk-hall">
            <SeatHall groups={groups} total={seats} filled={s.majority} label={hallLabel} />
            {seatsNote && <p className="bk-hall-note">{seatsNote}</p>}
          </div>
        ) : (
          <p className="bk-count">
            <span className="bk-l1">
              <span className="bk-num num">{s.count}</span>
              <span className="bk-of">{m.deck.ofA(counted)}</span>
            </span>
            <span className="bk-l2">
              {m.deck.ofB}
              {s.share != null && <span className="bk-pct"> · {pct(s.share)}</span>}
            </span>
          </p>
        )}
        {s.legBars ? (
          <LegFigure slide={s} closedOnly={closedOnly} below={below} minVotes={minVotes} m={m} />
        ) : (
          <SessionFigure slide={s} counted={counted} cross={cross} provisional={provisional} below={below} minVotes={minVotes} minSessions={minSessions} glide={glide} m={m} />
        )}
      </div>
    </>
  )
}

// Session: Kästchen, Legende, Vergleich mit früheren Sessionen
function SessionFigure({
  slide: s,
  counted,
  cross,
  provisional,
  below,
  minVotes,
  minSessions,
  glide,
  m,
}: {
  slide: Slide
  counted: number
  cross: boolean
  provisional: boolean
  below: boolean
  minVotes: number
  minSessions: number | null
  glide: string | null
  m: Messages
}) {
  const blocks = boxBlocks(counted, s.count)
  const value = s.scale?.value ?? s.share
  const boxVars = { '--cols-w': boxColumns(counted, true), '--cols-n': boxColumns(counted, false) } as CSSProperties
  return (
    <>
      {cross && (
        <>
        <div className="bk-boxes" aria-hidden="true">
          <span className="bk-grid" style={boxVars}>
            {blocks.map((b, i) => (
              <span key={i} className="bk-ten">
                {b.map((on, j) => (
                  <span key={j} className={on ? 'bk-box on' : cross ? 'bk-box ring' : 'bk-box off'} />
                ))}
              </span>
            ))}
          </span>
        </div>
        <p className="bk-legend">
          <span>
            <i className="on" />
            {m.deck.legCross}
          </span>
          <span>
            <i className="ring" />
            {m.deck.legOne}
          </span>
        </p>
        </>
      )}
        <CompareBars value={value} scale={s.scale} bars={s.bars} provisional={provisional} belowMinimum={below} minSessions={minSessions} size="slide" glide={glide} />
        {(s.scale || below) && (
          <p className="bk-cap">
            {s.scale && m.deck.caption(s.scale.basis === 'previous_legislature')}
            {s.scale && below && ' '}
            {below && m.bilanz.belowNote(minVotes)}
          </p>
        )}
    </>
  )
}

// Legislatur: Anteilbalken (Anteil aus dem Export), darunter ein Balken pro Session, älteste links,
// mit der Spanne der abgeschlossenen Sessionen aus scale. Unter der Mindestzahl einer Session ein
// gestrichelter Platzhalter statt eines Balkens. D3 nur für die Skala; die Grafik ist dekorativ, die
// Zahlen stehen im Text daneben und im Abschnitt der Muster.
function LegFigure({ slide: s, closedOnly, below, minVotes, m }: { slide: Slide; closedOnly: boolean; below: boolean; minVotes: number; m: Messages }) {
  const vals = s.legBars ?? []
  const top = Math.max(0, ...vals.map((v) => v ?? 0))
  const y = scaleLinear()
    .domain([0, top || 1])
    .range([0, 100])
    .clamp(true)
  return (
    <>
      {s.share != null && (
        <div className="lg-share" aria-hidden="true">
          <span style={{ width: `${(Math.min(1, Math.max(0, s.share)) * 100).toFixed(2)}%` }} />
        </div>
      )}
      <div className="bk-cmp bk-cmp-slide lg-cmp">
        <span className="bk-plot" aria-hidden="true" style={{ '--n': vals.length } as CSSProperties}>
          <span className="bk-bars">
            {vals.map((v, i) => (v == null ? <span key={i} className="bk-bar gap" /> : <span key={i} className="bk-bar" style={{ height: `max(2px, ${y(v).toFixed(2)}%)` }} />))}
            <span className="bk-base" />
          </span>
        </span>
        <p className="bk-ctext">
          <span className="bk-word">{m.deck.legWord}</span>
          {s.scale && <span className="bk-detail b">{m.deck.legRange(m.scale.range(pct(s.scale.min), pct(s.scale.max)))}</span>}
        </p>
      </div>
      <p className="bk-cap">
        {m.deck.legCaption(vals.length, closedOnly && !!s.scale)}
        {below && ` ${m.bilanz.belowNote(minVotes)}`}
      </p>
    </>
  )
}
