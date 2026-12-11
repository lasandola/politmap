import { type CSSProperties, type KeyboardEvent, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { GroupCode } from '../data/types'
import { useI18n } from '../i18n'
import { type IntroData, type IntroSlide, filledIn, introLayout, seatSum } from '../lib/intro'

// Intro für den ersten Besuch (8.12.2026). Vollflächig über der Startseite, vier Bilder:
//   1. Wer entscheidet im Parlament? Punkte fliegen in zwei Säle, Nationalrat und Ständerat.
//   2. Allein hat keine die Mehrheit. Säle färben sich, dann bleibt die grösste Fraktion gefüllt.
//   3. Also tun sie sich zusammen. Zwei verschiedene Mehrheiten nacheinander, Zähler über der Marke.
//   4. Wer mit wem? Das zeigt Politmap.
// Steuerung: Zurück, Weiter, Überspringen, Sprung über die Fortschrittssegmente; Pfeiltasten, Escape.
// Kein automatisches Weiterblättern: Bildwechsel nur durch die Lesenden (10.12.2026).
// Bei «Bewegung reduzieren» gibt es keine Flüge, nur Überblendungen.
// Als Portal in document.body: Das Vorrendern liest nur #root, das Intro kommt nie ins HTML.

const PHASE: Record<IntroSlide, number> = { chambers: 350, alone: 2200, together: 3400, end: 0 }

interface Props {
  data: IntroData
  seatsNote: string // «Sitze: Stand …» der jüngsten Session (Datenintegrität A43)
  onClose: () => void
}

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

function useWide(): boolean {
  const query = '(min-width: 760px)'
  const [wide, setWide] = useState(() => typeof matchMedia === 'function' && matchMedia(query).matches)
  useEffect(() => {
    const mq = matchMedia(query)
    const on = () => setWide(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return wide
}

export function IntroStory({ data, seatsNote, onClose }: Props) {
  const { lang, m } = useI18n()
  const wide = useWide()
  const [reduced] = useState(reducedMotion)
  const layout = useMemo(() => introLayout(data, wide), [data, wide])
  const slides = data.slides
  const [idx, setIdx] = useState(0)
  // Phase 0 beim Betreten eines Bilds, Phase 1 nach PHASE (zweiter Zustand im selben Bild)
  const [phase, setPhase] = useState(reduced ? 1 : 0)
  const [seq, setSeq] = useState(0) // zählt jeden Bildwechsel, auch auf dasselbe Bild
  const [shown, setShown] = useState<number[]>(data.halls.map(() => 0))
  const box = useRef<HTMLDivElement>(null)
  const shownRef = useRef(shown)
  useEffect(() => {
    shownRef.current = shown
  }, [shown])
  const slide = slides[idx]
  const last = idx === slides.length - 1

  const go = (i: number) => {
    setIdx(Math.max(0, Math.min(slides.length - 1, i)))
    setPhase(reduced ? 1 : 0)
    setSeq((s) => s + 1)
  }

  // Zweiter Zustand im selben Bild
  useEffect(() => {
    if (reduced) return
    const t1 = window.setTimeout(() => setPhase(1), PHASE[slide])
    return () => window.clearTimeout(t1)
  }, [slide, seq, reduced])

  // Ziel der Zähler: Sitze der gefüllten Fraktionen, nur in den Bildern 2 und 3
  const targets = data.halls.map((h) => {
    if (slide !== 'alone' && slide !== 'together') return null
    const on = filledIn(h, slide, phase)
    return on ? seatSum(h, on) : null
  })
  const key = targets.join(',')
  useEffect(() => {
    const from = shownRef.current
    const to = targets.map((t) => t ?? 0)
    // Ohne Bewegung oder ohne Zähler sofort auf den Zielwert
    const ms = reduced || targets.every((t) => t === null) ? 0 : 800
    let raf = 0
    const t0 = performance.now()
    const tick = (now: number) => {
      const p = ms ? Math.min(1, (now - t0) / ms) : 1
      const e = 1 - (1 - p) ** 3
      setShown(to.map((v, i) => Math.round(from[i] + (v - from[i]) * e)))
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, reduced])

  // Seite dahinter festhalten, Fokus ins Intro und beim Schliessen zurück
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    const html = document.documentElement
    const overflow = html.style.overflow
    html.style.overflow = 'hidden'
    box.current?.focus()
    return () => {
      html.style.overflow = overflow
      before?.focus?.({ preventScroll: true })
    }
  }, [])

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      onClose()
    } else if (e.key === 'ArrowRight') {
      if (!last) go(idx + 1)
    } else if (e.key === 'ArrowLeft') {
      if (idx > 0) go(idx - 1)
    } else if (e.key === 'Tab') {
      // Fokus bleibt im Intro
      const items = [...(box.current?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href]') ?? [])].filter(
        (el) => !el.closest('[inert]'),
      )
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

  const text = (s: IntroSlide) => {
    if (s === 'chambers') return { title: m.intro.chambers.title, text: m.intro.chambers.text(data.seats) }
    if (s === 'alone') return m.intro.alone
    if (s === 'together') return m.intro.together
    return { title: m.intro.end.title(m.brand), text: m.intro.end.text }
  }

  const scatter = slide === 'chambers' && phase === 0
  const plain = slide === 'chambers'
  const on = new Map(data.halls.map((h) => [h.council, filledIn(h, slide, phase)]))
  const pctX = (x: number) => `${(x / layout.W) * 100}%`
  const pctY = (y: number) => `${(y / layout.H) * 100}%`

  return createPortal(
    <div
      className={`intro${reduced ? ' intro-still' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-labelledby="intro-h"
      aria-describedby="intro-p"
      ref={box}
      tabIndex={-1}
      onKeyDown={onKey}
      lang={lang}
    >
      <div className="intro-top">
        {/* Überspringen steht im DOM vor den Segmenten (erster Tabstopp), sichtbar darunter (CSS order) */}
        <div className="intro-bar">
          <span className="intro-brand">{m.brand}</span>
          <button type="button" className="intro-skip" onClick={onClose}>
            {m.intro.skip}
          </button>
        </div>
        {/* Segmente als Knöpfe: Sprung mit derselben Logik wie Zurück und Weiter (go). Der Balken bleibt
            schmal, die Trefferfläche reicht per Padding und negativem Margin in den Rand darüber und den
            Abstand darunter, ohne das Layout zu verschieben. */}
        <div className="intro-progress" role="group" aria-label={m.intro.steps}>
          {slides.map((s, i) => (
            <button
              key={s}
              type="button"
              className="intro-seg"
              onClick={() => go(i)}
              aria-label={m.intro.goTo(i + 1, slides.length, text(s).title)}
              aria-current={i === idx ? 'step' : undefined}
            >
              <span className="intro-seg-bar">
                {i <= idx && <span className="intro-seg-fill" />}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="intro-text">
        {slides.map((s, i) => {
          const t = text(s)
          const here = i === idx
          return (
            <div key={s} className={`intro-slide${here ? ' on' : i < idx ? ' past' : ''}`} aria-hidden={!here} inert={!here}>
              <h2 id={here ? 'intro-h' : undefined}>{t.title}</h2>
              <p id={here ? 'intro-p' : undefined}>{t.text}</p>
              {s === 'end' && (
                <p className="intro-cta">
                  <button type="button" className="intro-go" onClick={onClose}>
                    {m.intro.go} →
                  </button>
                  <button type="button" className="intro-again" onClick={() => go(0)}>
                    {m.intro.again}
                  </button>
                </p>
              )}
            </div>
          )
        })}
      </div>

      <div className="intro-fig">
        <div className="intro-stage" style={{ '--ratio': layout.W / layout.H, '--dw': layout.W } as CSSProperties}>
          <svg viewBox={`0 0 ${layout.W} ${layout.H}`} role="img" aria-label={m.intro.figure}>
            {layout.seats.map((s, i) => {
              const filled = on.get(s.council)
              const isOn = !s.code || !filled || filled.includes(s.code as GroupCode)
              const color = scatter || (plain && s.code) ? 'var(--ink)' : s.code ? `var(--g-${s.code})` : 'var(--muted-line)'
              const style: CSSProperties = {
                transform: `translate(${scatter ? s.sx : s.x}px, ${scatter ? s.sy : s.y}px)`,
                fill: color,
                stroke: color,
                fillOpacity: isOn ? 1 : 0,
                strokeOpacity: isOn ? 0 : 0.7,
                opacity: scatter ? 0.16 : 1,
                transitionDelay: `${(slide === 'chambers' ? i * 2.4 : (i % 200) * 2).toFixed(0)}ms`,
              }
              return <circle key={s.key} className="intro-seat" r={s.r} cx={0} cy={0} style={style} />
            })}
            {layout.halls.map((h, n) => {
              const hall = data.halls[n]
              return (
                <g key={h.council}>
                  <text
                    className="intro-caption"
                    x={h.caption.x}
                    y={h.caption.y}
                    textAnchor={h.caption.anchor}
                    style={{ opacity: scatter ? 0 : 1 }}
                  >
                    {m.intro.caption(m.council[h.council], hall.total).toUpperCase()}
                  </text>
                  {h.labels.map((l) => (
                    <text key={l.code} className="intro-label" x={l.x} y={l.y} dy="0.35em" textAnchor={l.anchor} style={{ opacity: plain ? 0 : 1 }}>
                      {hall.groups.find((x) => x.code === l.code)?.abbr ?? l.code}
                    </text>
                  ))}
                </g>
              )
            })}
          </svg>
          {layout.halls.map((h, n) => {
            const hall = data.halls[n]
            const target = targets[n]
            const value = shown[n] ?? 0
            const ok = target != null && target >= hall.need && value >= hall.need
            const short = target != null && target < hall.need
            return (
              <div
                key={h.council}
                className="intro-count"
                style={{ left: pctX(h.counter.x), top: pctY(h.counter.y), width: pctX(h.counter.w), opacity: target == null ? 0 : 1 }}
                aria-hidden={target == null}
              >
                <div className="intro-count-row">
                  <span>
                    <span className="intro-num num">{value}</span> <span className="intro-of">{m.intro.of(hall.total)}</span>
                  </span>
                  {ok && <span className="intro-badge ok">{m.intro.overHalf}</span>}
                  {short && <span className="intro-short">{m.intro.missingShort(hall.need - target)}</span>}
                </div>
                <div className="intro-track">
                  <span className="intro-fill" style={{ width: `${(value / hall.total) * 100}%` }} />
                  <span className="intro-tick" style={{ left: `${(hall.need / hall.total) * 100}%` }} />
                </div>
                {/* Fehlt noch etwas, sagt die Zeile unter der Marke wie viel bis über die Hälfte der Sitze */}
                <span className={short ? 'intro-half key' : 'intro-half'} style={{ marginLeft: `${(hall.need / hall.total) * 100}%` }}>
                  {short ? m.intro.missing(hall.need - target, hall.need) : m.intro.half(hall.need)}
                </span>
              </div>
            )
          })}
        </div>
      </div>

      <div className="intro-controls">
        <button type="button" className="intro-btn intro-back" onClick={() => go(idx - 1)} disabled={idx === 0} aria-label={m.intro.back}>
          ←
        </button>
        <button type="button" className="intro-btn intro-next" onClick={() => go(idx + 1)} disabled={last}>
          {m.intro.next} →
        </button>
        <span className="intro-step" aria-live="polite">
          {m.intro.step(idx + 1, slides.length)}
        </span>
        <span className="intro-note">{seatsNote}</span>
      </div>
    </div>,
    document.body,
  )
}
