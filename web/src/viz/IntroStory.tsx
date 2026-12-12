import { type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { GroupCode } from '../data/types'
import { formatDay, listJoin, listParts, useI18n } from '../i18n'
import type { Messages } from '../i18n'
import { Link } from '../layout/Link'
import { groupColor } from '../lib/groups'
import { navigate } from '../lib/route'
import { EXPLODE_PAD, type HallGeom, type IntroCouncil, type IntroData, type IntroSlide, type TripForm, UNIT, hallGeoms, tripLayout } from '../lib/intro'
import { useSwipe } from '../lib/useSwipe'
import { PatternGlyph } from './PatternGlyph'

// Intro für den ersten Besuch in sieben Tafeln (A61; Spec «Intro in sieben Plakat-Tafeln», Tafeln
// ITDesktop, ITMobil, ITDunkel, ITFranz, ITQuer). Vollflächiger Dialog über der Startseite, als Portal
// in document.body: Das Vorrendern liest nur #root, das Intro kommt nie ins HTML.
//
// Aufbau: Kopf (Marke, Überspringen), Segmente als eigene Zeile, darunter Satz und Bild als ein Block,
// senkrecht zentriert, der Satz direkt über dem Bild; Fusszeile mit Stand und Quelle der Zahlen,
// Zurück, Weiter, «3 / 7». Am Handy quer zwei Spalten (Satz, Fuss und Steuerung links, Bild rechts).
// Die Halbrunde der Tafeln 1, 3 und 4 sind eine Ebene, die sich verwandelt (schwarz, Farben, Blöcke).
//
// Bedienung (A46): nie automatisch weiter. Weiter, Zurück, Segmente, Pfeiltasten, Pos1/Ende und
// Wischen auf der Bühne (lib/useSwipe.ts), alle gleichwertig. Escape und «Intro überspringen»
// schliessen. Nach dem Betreten der letzten Tafel liegt der Fokus auf «Los geht’s», der zur Session
// beider Räte der neusten Session führt. Bei «Bewegung reduzieren» sofort das Endbild, kein Mitziehen.

interface Props {
  data: IntroData
  goHref: string // Session-Seite der neusten Session (wie «Bilanz» und a.home-cta)
  calcLinks: { council: 'NR' | 'SR'; href: string }[] // Mehrheitsrechner in der Werkstatt je Rat
  onClose: () => void
}

type Mode = 'm1' | 'm3' | 'm4'

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

// Bildschirmform wie in styles.css: quer am Handy, ab 760 px breit, sonst hochkant
const LAND = '(orientation: landscape) and (max-height: 500px)'
const WIDE = '(min-width: 760px)'

function useForm(): TripForm {
  const read = (): TripForm => {
    if (typeof matchMedia !== 'function') return 'wide'
    if (matchMedia(LAND).matches) return 'land'
    return matchMedia(WIDE).matches ? 'wide' : 'narrow'
  }
  const [form, setForm] = useState(read)
  useEffect(() => {
    const qs = [matchMedia(LAND), matchMedia(WIDE)]
    const on = () => setForm(read())
    qs.forEach((q) => q.addEventListener('change', on))
    return () => qs.forEach((q) => q.removeEventListener('change', on))
  }, [])
  return form
}

// Fraktionsnamen ohne Umbruch im Bindestrich («Mitte-EVP»)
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

function namesOf(c: IntroCouncil, codes: GroupCode[]): string[] {
  return c.hall.groups.filter((g) => codes.includes(g.code)).map((g) => g.abbr)
}

export function IntroStory({ data, goHref, calcLinks, onClose }: Props) {
  const { lang, m } = useI18n()
  const slides = data.slides
  const n = slides.length
  const [idx, setIdx] = useState(0)
  const [said, setSaid] = useState('')
  const [reduced] = useState(reducedMotion)
  const box = useRef<HTMLDivElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)
  const goRef = useRef<HTMLAnchorElement>(null)
  const changed = useRef(false)
  const slide = slides[idx]
  const last = idx === n - 1
  const [nr, sr] = data.councils

  const sentence = (s: IntroSlide): string => (s === 'rows' ? m.intro.sentence.rows(m.brand) : m.intro.sentence[s])

  const go = (i: number) => {
    const to = Math.max(0, Math.min(n - 1, i))
    if (to === idx) return
    changed.current = true
    setIdx(to)
    setSaid(m.intro.goTo(to + 1, n, sentence(slides[to])))
  }

  const swipe = useSwipe({ onSwipe: (d) => go(idx + d), canNext: !last, canPrev: idx > 0 })

  // Fokus nach einem Wechsel: auf der letzten Tafel auf «Los geht’s»; ging er verloren (Zurück auf
  // Tafel 1 deaktiviert, Knopf einer verlassenen Tafel jetzt inert), auf Weiter
  useLayoutEffect(() => {
    if (!changed.current) return
    changed.current = false
    if (last) {
      goRef.current?.focus()
      return
    }
    const a = document.activeElement as HTMLElement | null
    if (!a || a === document.body || a.closest('[inert]') || (a as HTMLButtonElement).disabled) nextRef.current?.focus()
  }, [idx, last])

  // Seite dahinter festhalten, Fokus ins Intro und beim Schliessen zurück
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    const html = document.documentElement
    const overflow = html.style.overflow
    html.style.overflow = 'hidden'
    box.current?.focus()
    return () => {
      html.style.overflow = overflow
      if (before?.isConnected) before.focus({ preventScroll: true })
    }
  }, [])

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const jump: Record<string, number> = { ArrowRight: idx + 1, ArrowLeft: idx - 1, Home: 0, End: n - 1 }
    if (e.key === 'Escape') {
      e.preventDefault()
      onClose()
    } else if (e.key in jump) {
      e.preventDefault()
      go(jump[e.key])
    } else if (e.key === 'Tab') {
      // Fokus bleibt im Intro
      const items = [...(box.current?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href]') ?? [])].filter((el) => !el.closest('[inert]'))
      if (!items.length) return
      const first = items[0]
      const end = items[items.length - 1]
      if (e.shiftKey && (document.activeElement === first || document.activeElement === box.current)) {
        e.preventDefault()
        end.focus()
      } else if (!e.shiftKey && document.activeElement === end) {
        e.preventDefault()
        first.focus()
      }
    }
  }

  // Fusszeile: Stand und Quelle der Zahlen der Tafel
  const notes = useMemo(() => {
    const source = m.intro.source(nr.source)
    const seats = m.intro.seatsNote(
      nr.title === sr.title ? m.intro.inText(nr.title) : `${m.council.NR} ${m.intro.inText(nr.title)}, ${m.council.SR} ${m.intro.inText(sr.title)}`,
    )
    const day = (d: string | null) => (d ? formatDay(d, m, true) : null)
    const until =
      nr.lastDay === sr.lastDay
        ? day(nr.lastDay)
        : nr.lastDay && sr.lastDay
          ? `${m.intro.dayOf(formatDay(nr.lastDay, m, true), m.council.NR)}, ${m.intro.dayOf(formatDay(sr.lastDay, m, true), m.council.SR)}`
          : null
    const votes = nr.leg ? m.intro.votesNote(nr.leg.number, until, !!(nr.leg.provisional || sr.leg?.provisional)) : ''
    return (s: IntroSlide) => (s === 'trip' ? m.intro.schema : s === 'mix' || s === 'rows' ? `${votes} ${source}` : `${seats} ${source}`)
  }, [nr, sr, m])

  const mode: Mode = slide === 'alone' ? 'm3' : slide === 'chambers' || slide === 'trip' ? 'm1' : 'm4'
  const layerOn = (...ks: IntroSlide[]) => ks.includes(slide)
  const stageStyle = swipe.offset ? ({ transform: `translateX(${swipe.offset}px)` } as CSSProperties) : undefined

  return createPortal(
    <div
      className={`intro${reduced ? ' it-still' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={m.intro.label}
      aria-describedby={`intro-h-${idx}`}
      ref={box}
      tabIndex={-1}
      onKeyDown={onKey}
      lang={lang}
    >
      <div className="it-top">
        <div className="it-bar">
          <span className="it-brand">{m.brand}</span>
          <button type="button" className="it-skip" onClick={onClose}>
            {m.intro.skip}
          </button>
        </div>
        <div className="it-segs" role="group" aria-label={m.intro.steps}>
          {slides.map((s, i) => (
            <button key={s} type="button" className="it-seg" onClick={() => go(i)} aria-label={m.intro.goTo(i + 1, n, sentence(s))} aria-current={i === idx ? 'step' : undefined}>
              <span className="it-seg-bar">{i <= idx && <span className="it-seg-fill" />}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="it-main">
        <div className="it-mid">
          <div className="it-text">
            {slides.map((s, i) => (
              <h2 key={s} id={`intro-h-${i}`} className={`it-h${i === idx ? ' on' : i < idx ? ' past' : ''}`} aria-hidden={i !== idx} inert={i !== idx}>
                {sentence(s)}
              </h2>
            ))}
          </div>
          <div className={`it-stage${swipe.dragging ? ' drag' : ''}`} style={stageStyle} {...swipe.handlers}>
            <HallsLayer councils={data.councils} mode={mode} on={layerOn('chambers', 'alone', 'blocks')} />
            {slides.includes('trip') && <TripLayer on={slide === 'trip'} />}
            {slides.includes('mix') && <MixLayer councils={data.councils} on={slide === 'mix'} />}
            {slides.includes('rows') && <RowsLayer councils={data.councils} on={slide === 'rows'} />}
            <GoLayer councils={data.councils} on={slide === 'go'} goHref={goHref} goRef={goRef} calcLinks={calcLinks} onClose={onClose} onAgain={() => go(0)} />
          </div>
        </div>
        <p className="it-note">{notes(slide)}</p>
        <div className="it-ctrl">
          <button type="button" className="it-btn it-back" onClick={() => go(idx - 1)} disabled={idx === 0} aria-label={m.intro.back}>
            ←
          </button>
          {!last && (
            <button ref={nextRef} type="button" className="it-btn it-next" onClick={() => go(idx + 1)}>
              {m.intro.next} →
            </button>
          )}
          <span className="it-step" aria-hidden="true">
            {m.intro.step(idx + 1, n)}
          </span>
          <span className="visually-hidden" aria-live="polite">
            {said}
          </span>
        </div>
      </div>
    </div>,
    document.body,
  )
}

// Eine Ebene der Bühne: inaktiv unsichtbar, aria-hidden und inert
function Layer({ on, className, label, children }: { on: boolean; className: string; label?: string; children: ReactNode }) {
  return (
    <div className={`it-layer ${className}${on ? ' on' : ''}`} role={label ? 'img' : undefined} aria-label={label} aria-hidden={!on} inert={!on}>
      {children}
    </div>
  )
}

// Halbrund als SVG in Einheiten der Grafik; die Grösse setzt styles.css über --R (Radius in px)
function Hall({ geom, seatClass, explode = false }: { geom: HallGeom; seatClass: (code: GroupCode | null) => string; explode?: boolean }) {
  const groups = new Map<GroupCode | null, HallGeom['seats']>()
  for (const s of geom.seats) groups.set(s.code, [...(groups.get(s.code) ?? []), s])
  const style = { '--bw': geom.W / UNIT, '--bh': geom.H / UNIT } as CSSProperties
  return (
    <svg className="it-hall" viewBox={`0 0 ${geom.W.toFixed(1)} ${geom.H.toFixed(1)}`} style={style} aria-hidden="true">
      {[...groups].map(([code, seats]) => {
        const sh = code && explode ? geom.shift[code] : undefined
        const gs = sh ? ({ '--dx': `${sh.dx.toFixed(1)}px`, '--dy': `${sh.dy.toFixed(1)}px` } as CSSProperties) : undefined
        return (
          <g key={code ?? 'none'} className="grp" style={gs}>
            {seats.map((s) => (
              <circle
                key={s.i}
                className={seatClass(code)}
                cx={s.x.toFixed(1)}
                cy={s.y.toFixed(1)}
                r={geom.r.toFixed(2)}
                style={{ '--d': `${(0.05 + 0.08 * s.row).toFixed(2)}s`, '--c': code ? groupColor(code) : undefined } as CSSProperties}
              />
            ))}
          </g>
        )
      })}
    </svg>
  )
}

// Tafeln 1, 3 und 4: dieselben Halbrunde, schwarz (m1), nach Fraktion (m3), als Blöcke (m4)
function HallsLayer({ councils, mode, on }: { councils: IntroCouncil[]; mode: Mode; on: boolean }) {
  const { m } = useI18n()
  const geoms = useMemo(() => hallGeoms(councils.map((c) => c.hall), EXPLODE_PAD), [councils])
  const halls = councils.map((c) => c.hall)
  const label =
    mode === 'm1'
      ? m.intro.aria.halls(halls[0].total, halls[1].total)
      : mode === 'm3'
        ? m.intro.aria.bars(halls.map((h) => m.intro.aria.barsC(m.council[h.council], h.total, h.need, h.groups.map((g) => `${g.abbr} ${g.seats}`).join(', '))).join(' '))
        : m.intro.aria.blocks(halls.map((h) => m.intro.aria.blocksC(m.council[h.council], listJoin(h.groups.map((g) => g.abbr), m))).join(' '))
  return (
    <Layer on={on} className={`it-halls ${mode}`} label={label}>
      <div className="h-wrap">
        {councils.map(({ hall }, i) => (
          <div key={hall.council} className="h-block">
            <p className="c-head">{m.council[hall.council]}</p>
            <div className="h-row">
              <Hall geom={geoms[i]} seatClass={(code) => `seat ${code ? 'g' : 'n'}`} explode />
              <div className="h-info">
                <div className="h-big">
                  <p className="h-line">
                    <span className="h-num">{hall.total}</span>
                    <span className="h-unit">{m.intro.seatsUnit(hall.total)}</span>
                  </p>
                  <p className="h-key">
                    <i className="dot" />
                    {m.intro.dotKey}
                  </p>
                </div>
                <div className="k-wrap">
                  <p className="k-leg">
                    <i className="tk" />
                    {m.intro.half(hall.need)}
                  </p>
                  <div className="k-rows">
                    {hall.groups.map((g) => (
                      <KeyRow key={g.code} code={g.code} abbr={g.abbr} seats={g.seats} total={hall.total} need={hall.need} />
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </Layer>
  )
}

// Sitzleiste: Farbfeld, Kürzel, Balken von 0 bis zur Ratsgrösse mit Hälfte-Marke, Sitze
function KeyRow({ code, abbr, seats, total, need }: { code: GroupCode; abbr: string; seats: number; total: number; need: number }) {
  return (
    <>
      <span className="k-ab">
        <i className="sw" style={{ background: groupColor(code) }} />
        {abbr}
      </span>
      <span className="k-tr">
        <span className="k-fill" style={{ width: `${((seats / total) * 100).toFixed(2)}%`, background: groupColor(code) }} />
        <span className="k-tick" style={{ left: `${((need / total) * 100).toFixed(2)}%` }} />
      </span>
      <span className="k-n num">{seats}</span>
    </>
  )
}

// Grösse eines Elements (Reise: Lage in px der Bühne, damit die Beschriftungen gleich gross bleiben)
function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver((entries) => {
      const r = entries[0].contentRect
      setSize((s) => (Math.round(r.width) === s.w && Math.round(r.height) === s.h ? s : { w: Math.round(r.width), h: Math.round(r.height) }))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, size] as const
}

// Tafel 2: Reise durch beide Räte, Schema
function TripLayer({ on }: { on: boolean }) {
  const { m } = useI18n()
  const form = useForm()
  const [ref, { w, h }] = useSize<HTMLDivElement>()
  const g = w && h ? tripLayout(w, h, form, { nr: m.council.NR.length, sr: m.council.SR.length, start: m.intro.trip.start.length }) : null
  const text = { nr: m.council.NR, sr: m.council.SR, start: m.intro.trip.start, law: m.intro.trip.law, diff: m.intro.trip.diff, both: m.intro.trip.both }
  const cls = { nr: 't-head', sr: 't-head', start: 't-pill t-start', law: 't-pill t-law', diff: 't-mid t-diff', both: 't-both' }
  const shift = { c: 'translate(-50%, -50%)', l: 'translate(0, -50%)', r: 'translate(-100%, -50%)' }
  return (
    <Layer on={on} className={`it-trip t-${form}${g?.compact ? ' t-compact' : ''}`} label={m.intro.aria.trip}>
      <div className="t-box" ref={ref}>
        {g && (
          <>
            <svg className="t-svg" width={w} height={h} aria-hidden="true">
              {g.rails.map(([x1, y1, x2, y2], i) => (
                <line key={i} className="rail" x1={x1} y1={y1} x2={x2} y2={y2} />
              ))}
              <path className="route r1" pathLength={1} d={g.route} />
              {g.forks.map((d, i) => (
                <path key={`f${i}`} className="route r2" pathLength={1} d={d} />
              ))}
              {g.merges.map((d, i) => (
                <path key={`m${i}`} className="route r3" pathLength={1} d={d} />
              ))}
              {g.votes.map((v, i) => (
                <rect key={i} className={`vote v${i}`} x={v.x - g.box / 2} y={v.y - g.box / 2} width={g.box} height={g.box} rx={3} />
              ))}
              {g.oks.map((o, i) => (
                <g key={i} className="ok">
                  <rect x={o.x - g.ok / 2} y={o.y - g.ok / 2} width={g.ok} height={g.ok} rx={g.ok / 4} />
                  <path d={`M${o.x - g.ok * 0.22} ${o.y + 0.5} l${g.ok * 0.15} ${g.ok * 0.15} l${g.ok * 0.3} ${-g.ok * 0.32}`} />
                </g>
              ))}
            </svg>
            {g.labels.map((l) => (
              <span key={l.key} className={`t-l ${cls[l.key]}`} style={{ left: `${l.x.toFixed(1)}px`, top: `${l.y.toFixed(1)}px`, transform: shift[l.anchor] }}>
                {text[l.key]}
              </span>
            ))}
          </>
        )}
      </div>
    </Layer>
  )
}

// Tafel 5: je Rat die drei häufigsten Mehrheiten als kleine Halbrunde, gefüllt in der Mehrheit,
// blass gefüllt die übrigen, grau ohne ausgewertete Fraktion
function MixLayer({ councils, on }: { councils: IntroCouncil[]; on: boolean }) {
  const { m } = useI18n()
  const geoms = useMemo(() => hallGeoms(councils.map((c) => c.hall)), [councils])
  const legs = councils.map((c) => c.leg!)
  const k = legs[0].patterns.length === legs[1].patterns.length ? legs[0].patterns.length : null
  const cap = m.intro.mixCap(k, legs[0].number)
  const label = m.intro.aria.mix(
    cap,
    councils.map((c) => m.intro.aria.mixC(m.council[c.hall.council], c.leg!.patterns.map((p, i) => `${i + 1}. ${listJoin(namesOf(c, p.majority), m)};`).join(' '))).join(' '),
  )
  return (
    <Layer on={on} className="it-mix" label={label}>
      <div className="m-wrap">
        {councils.map((c, i) => (
          <div key={c.hall.council} className="m-block">
            <p className="c-head">{m.council[c.hall.council]}</p>
            <div className="m-slots">
              {c.leg!.patterns.map((p, j) => (
                <div key={j} className={`m-slot s${j}`}>
                  <Hall geom={geoms[i]} seatClass={(code) => (code ? (p.majority.includes(code) ? 'seat f' : 'seat o') : 'seat n')} />
                  <p className="m-cap">{nameList(namesOf(c, p.majority), m)}</p>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      <p className="m-key">
        <span className="m-capline">{cap}</span>
        <span>
          <i className="kf" />
          {m.intro.legOn}
        </span>
        <span>
          <i className="ko" />
          {m.intro.legOff}
        </span>
      </p>
    </Layer>
  )
}

// Tafel 6: dieselben Mehrheiten als Musterzeichen mit Kürzeln und Anzahl, Rat als Titel
function RowsLayer({ councils, on }: { councils: IntroCouncil[]; on: boolean }) {
  const { m } = useI18n()
  const L = councils[0].leg!.number
  const label = m.intro.aria.rows(
    L,
    councils
      .map((c) =>
        m.intro.aria.rowsC(
          m.council[c.hall.council],
          m.intro.rowsHead(c.leg!.counted),
          c.leg!.patterns.map((p) => m.intro.aria.rowsI(listJoin(namesOf(c, p.majority), m), p.count)).join('; '),
        ),
      )
      .join(' '),
  )
  return (
    <Layer on={on} className="it-rows" label={label}>
      <div className="r-wrap">
        {councils.map((c) => (
          <div key={c.hall.council} className="r-block">
            <p className="r-head">
              <span className="r-council">{m.council[c.hall.council]}</span>
              <span className="r-sub">{m.intro.rowsHead(c.leg!.counted)}</span>
            </p>
            {c.leg!.patterns.map((p, j) => (
              <div key={j} className={`r-row s${j}`}>
                <PatternGlyph groups={c.glyphGroups} majority={p.majority} size="intro" labels />
                <p className="r-cnt">
                  <span className="r-num num">{p.count}</span>
                  <span className="r-unit">{m.intro.times}</span>
                </p>
              </div>
            ))}
          </div>
        ))}
      </div>
      <p className="r-key">{m.intro.glyphCap}</p>
    </Layer>
  )
}

interface GoProps {
  councils: IntroCouncil[]
  on: boolean
  goHref: string
  goRef: React.RefObject<HTMLAnchorElement | null>
  calcLinks: Props['calcLinks']
  onClose: () => void
  onAgain: () => void
}

// Tafel 7: die Halbrunde aus Tafel 1, klein und schwarz (Wiederholung, darum aria-hidden), ein Knopf
// zur Session beider Räte der neusten Session, «Nochmals ansehen» und dezent der Mehrheitsrechner
function GoLayer({ councils, on, goHref, goRef, calcLinks, onClose, onAgain }: GoProps) {
  const { m } = useI18n()
  const geoms = useMemo(() => hallGeoms(councils.map((c) => c.hall)), [councils])
  // Wie ein interner Link (layout/Link.tsx): Intro schliessen, dann ohne Neuladen zur Session
  const follow = (e: MouseEvent<HTMLAnchorElement>, href: string) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    onClose()
    navigate(href)
  }
  return (
    <Layer on={on} className="it-go">
      <div className="g-halls" aria-hidden="true">
        {councils.map((c, i) => (
          <span key={c.hall.council} className="g-hall">
            <Hall geom={geoms[i]} seatClass={() => 'seat ink'} />
            <span className="g-name">{m.council[c.hall.council]}</span>
          </span>
        ))}
      </div>
      <a ref={goRef} className="it-gobtn" href={goHref} onClick={(e) => follow(e, goHref)} aria-describedby="intro-to">
        {m.intro.go} <span aria-hidden="true">→</span>
      </a>
      <p className="g-to" id="intro-to">
        {m.intro.toSession}
      </p>
      <button type="button" className="it-again" onClick={onAgain}>
        {m.intro.again}
      </button>
      {calcLinks.length > 0 && (
        <p className="g-calc">
          <span className="g-calc-l">{m.intro.calc}</span>
          {calcLinks.map((l, i) => (
            <span key={l.council}>
              {i > 0 && ' · '}
              <Link href={l.href} onClick={onClose}>
                {m.council[l.council]}
              </Link>
            </span>
          ))}
        </p>
      )}
    </Layer>
  )
}

