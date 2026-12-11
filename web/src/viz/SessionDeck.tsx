import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import type { Group, GroupCode, Patterns, PatternSessionPoint, Scale, SessionReport } from '../data/types'
import { listJoin, listParts, pct, useI18n } from '../i18n'
import type { Messages } from '../i18n'
import { type DeckSlide, axisFromLegislature, barValues, boxBlocks, boxColumns, campSides, deckSlides } from '../lib/deck'
import { abbrs } from '../lib/groups'
import { CompareBars } from './CompareBars'
import { PatternGlyph } from './PatternGlyph'

// Kopf der Sessionsbilanz als Folienfolge (PLAN M3.10, Spec «Bilanz-Kopf als Folien»,
// 11.12.2026). Eine Folie = ein Satz (h2) und ein Bild, das dasselbe zeigt: Musterzeichen, Zähler,
// Kästchen, Vergleich mit früheren Sessionen. Kein automatisches Weiterblättern (A46), kein
// Wischen. Alle Folien stehen im HTML (Vorrendern), inaktive unsichtbar, inert und in derselben
// Rasterzelle, damit der Block so hoch ist wie die längste Folie. Pfeiltasten nur mit Fokus im
// Block.

const TOKEN = ['\u0000', '\u0001'] // Platzhalter für Namen im Satz, ersetzt durch Knoten

interface Props {
  report: SessionReport
  patterns: Patterns | null
  groups: Group[]
  perSession: PatternSessionPoint[] | null // Rats-Index der Legislatur, null ohne Index
  indexItems: { majority: GroupCode[] }[] | null // Muster derselben Legislatur im Index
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
  majority: GroupCode[] | null
  note: ReactNode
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

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function SessionDeck({ report, patterns, groups, perSession, indexItems }: Props) {
  const { lang, m } = useI18n()
  const counted = report.totals.counted
  const below = report.belowMinimum
  const provisional = report.status === 'provisional'
  const rules = (report.source.rules ?? {}) as { scale?: { min_sessions?: unknown; digits?: unknown } }
  const minSessions = typeof rules.scale?.min_sessions === 'number' ? rules.scale.min_sessions : null
  const digits = typeof rules.scale?.digits === 'number' ? rules.scale.digits : null
  const k = patterns?.items.length ?? 0

  const crossItem = report.coalitionTypes.find((c) => c.type === 'cross_camp')
  const plan: DeckSlide<Patterns['items'][number]>[] = deckSlides({
    counted,
    headline: report.headline,
    items: patterns?.items ?? [],
    otherMaxCount: patterns?.other.maxCount,
    hasCross: !!crossItem,
  })

  const codesText = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const codesNode = (codes: GroupCode[]) => nameList(abbrs(groups, codes, lang), m)
  const sides = campSides(groups)
  const legislature = axisFromLegislature(report.axisBasis)
  // Kurzname in den Schritt-Knöpfen: gleichauf liegende Muster ohne Rangwort
  const ord = [m.deck.shortFirst, m.deck.shortSecond, m.deck.shortThird]

  const slides: Slide[] = plan.map((s, i) => {
    if (s.kind === 'cross') {
      const text = m.deck.cross(crossItem?.count ?? 0, counted)
      const scale = report.crossCampScale ?? null
      return {
        key: 'cross',
        short: m.deck.shortCross,
        sentence: text,
        text,
        count: crossItem?.count ?? 0,
        share: below ? null : (crossItem?.share ?? null),
        scale,
        bars: barValues(scale, perSession, (p) => p.crossCamp.share, digits),
        majority: null,
        note: sides ? fill(m.deck.camps(TOKEN[0], TOKEN[1], legislature), [codesNode(sides[0]), codesNode(sides[1])]) : null,
      }
    }
    const it = s.item
    const role = s.role
    const tpl =
      role === 'among'
        ? (g: string, n: number, c: number) => m.bilanz.headlineAmong(k, g, n, c)
        : role === 'tiedFirst'
          ? (g: string, n: number, c: number) => m.deck.tiedFirst(g, n, c, s.tied ?? 1)
          : m.deck[role]
    const scale = it.scale ?? null
    return {
      key: `p${it.index}`,
      short: role === 'tie' ? m.deck.shortTie : (ord[i] ?? ord[ord.length - 1]),
      sentence: fill(tpl(TOKEN[0], it.count, counted), [codesNode(it.majority)]),
      text: tpl(codesText(it.majority), it.count, counted),
      count: it.count,
      share: below ? null : it.share,
      scale,
      // Index und Export müssen dasselbe Muster an derselben Stelle führen, sonst Bereichsbalken
      bars:
        indexItems?.[it.index]?.majority.join() === it.majority.join()
          ? barValues(scale, perSession, (p) => p.patterns[it.index]?.share, digits)
          : null,
      majority: it.majority,
      note: null,
    }
  })

  const n = slides.length
  const [idx, setIdx] = useState(0)
  const [said, setSaid] = useState('')
  const [reduced] = useState(reducedMotion)
  const backRef = useRef<HTMLButtonElement>(null)
  const nextRef = useRef<HTMLElement | null>(null)
  const refocus = useRef(false)

  useEffect(() => {
    if (!refocus.current) return
    refocus.current = false
    nextRef.current?.focus()
  }, [idx])

  if (!n) return null

  const go = (i: number) => {
    const to = Math.max(0, Math.min(n - 1, i))
    if (to === idx) return
    const active = document.activeElement
    // Wird der fokussierte Knopf deaktiviert (Zurück auf Folie 1) oder ersetzt (Weiter wird auf der
    // letzten Folie zum Link und zurück), geht der Fokus auf Weiter
    if ((active === backRef.current && to === 0) || active === nextRef.current) refocus.current = true
    setIdx(to)
    setSaid(m.deck.goTo(to + 1, n, slides[to].text))
  }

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
    <div className="bk">
      <section
        className={sectionCls}
        aria-label={m.deck.steps}
        aria-roledescription={deck ? m.deck.roledesc : undefined}
        onKeyDown={deck ? onKey : undefined}
      >
        {deck && (
          <div className="bk-segs" role="group" aria-label={m.deck.steps}>
            {slides.map((s, i) => (
              <button
                key={s.key}
                type="button"
                className="bk-seg"
                onClick={() => go(i)}
                aria-label={m.deck.goTo(i + 1, n, s.short)}
                aria-current={i === idx ? 'step' : undefined}
              >
                <span className="bk-seg-bar">{i <= idx && <span className="bk-seg-fill" />}</span>
              </button>
            ))}
          </div>
        )}
        <div className="bk-stage">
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
                  provisional={provisional}
                  below={below}
                  minVotes={report.minVotes}
                  minSessions={minSessions}
                  m={m}
                />
              </div>
            )
          })}
        </div>
        {deck && (
          <div className="bk-ctrl">
            <button ref={backRef} type="button" className="bk-btn bk-back" onClick={() => go(idx - 1)} disabled={idx === 0} aria-label={m.deck.back}>
              ←
            </button>
            {last ? (
              <a ref={(el) => void (nextRef.current = el)} className="bk-btn bk-next" href="#patterns">
                {m.deck.toPatterns(k)} ↓
              </a>
            ) : (
              <button ref={(el) => void (nextRef.current = el)} type="button" className="bk-btn bk-next" onClick={() => go(idx + 1)}>
                {m.deck.next} →
              </button>
            )}
            <span className="bk-step" aria-hidden="true">
              {m.deck.step(idx + 1, n)}
            </span>
            <span className="visually-hidden" aria-live="polite">
              {said}
            </span>
          </div>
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
  provisional: boolean
  below: boolean
  minVotes: number
  minSessions: number | null
  m: Messages
}

// Eine Folie als Raster mit benannten Bereichen (styles.css, .bk-slide): am Handy eine Spalte mit
// Zeichen und Zähler nebeneinander, ab 1000 px zwei Spalten (links Satz, Zeichen, Lager-Satz;
// rechts Zähler, Kästchen, Legende, Vergleich). Jeder Teil steht nur einmal im HTML.
function SlideBody({ slide: s, first, counted, groups, provisional, below, minVotes, minSessions, m }: BodyProps) {
  const cross = s.majority == null
  const blocks = boxBlocks(counted, s.count)
  const value = s.scale?.value ?? s.share
  const boxVars = { '--cols-w': boxColumns(counted, true), '--cols-n': boxColumns(counted, false) } as CSSProperties
  return (
    <>
      <h2 className={first ? 'bk-h bk-lead' : 'bk-h'}>
        {s.sentence}
      </h2>
      {s.majority && (
        <div className="bk-glyph">
          <PatternGlyph groups={groups} majority={s.majority} size="head" labels />
          <p className="bk-gcap">{m.deck.glyphCap}</p>
        </div>
      )}
      {s.note && <p className="bk-note">{s.note}</p>}
      <div className="bk-fig">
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
            {cross ? m.deck.legCross : m.deck.legOn}
          </span>
          <span>
            <i className={cross ? 'ring' : 'off'} />
            {cross ? m.deck.legOne : m.deck.legOff}
          </span>
        </p>
        <CompareBars value={value} scale={s.scale} bars={s.bars} provisional={provisional} belowMinimum={below} minSessions={minSessions} size="slide" />
        {(s.scale || below) && (
          <p className="bk-cap">
            {s.scale && m.deck.caption(s.scale.basis === 'previous_legislature')}
            {s.scale && below && ' '}
            {below && m.bilanz.belowNote(minVotes)}
          </p>
        )}
      </div>
    </>
  )
}
