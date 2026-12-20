import { type CSSProperties, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Group, GroupCode, PatternItem, SessionHead } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { Link } from '../layout/Link'
import { groupPath, splitSessionId } from '../lib/route'
import { arcPoints } from '../lib/seats'
import { useWidth } from '../lib/useWidth'
import { PatternGlyph } from './PatternGlyph'
import { PlayPauseButton } from './PlayPauseButton'

// Halbrund der Startseite: zeigt Muster nacheinander, seit dem Wegweiser (12.12.2026) je Rat das häufigste
// Muster der neusten Session. Gefüllt die Fraktionen der
// Mehrheit, umrandet die übrigen. Nur Sitze der ausgewerteten Fraktionen, keine übrigen Sitze (7.12.2026).
//
// Übergang (7.12.2026): Beim Wechsel läuft eine Welle über den Bogen, in die Richtung, in die
// sich die Mehrheit verschiebt. Sitze, die die Seite wechseln, kippen wie eine Münze um die eigene
// Achse, heben dabei leicht nach aussen ab und landen im neuen Zustand; Sitze, die in der Mehrheit
// bleiben, wippen mit. Die Sitze bleiben an ihrem Platz, die Reihenfolge der Fraktionen ändert sich
// nie. Beim ersten Anzeigen erscheinen die Sitze von links nach rechts.
//
// Wechsel nach CYCLE_MS, gesteuert vom Fortschrittsbalken des aktiven Punkts (animationend), damit
// Anzeige und Wechsel nie auseinanderlaufen. Halt bei Zeigen und Fokus, Knopf zum Anhalten als Symbol
// wie im Intro (WCAG 2.2.2). Bei «Bewegung reduzieren» steht das erste Muster still, ohne Welle und
// ohne Einblenden; wer abspielen drückt, sieht die Wechsel ohne Bewegung. Angesagt wird nur beim Wählen
// (aria-live polite). Sitze, Muster und Anteile aus dem Kopf der neusten Session des Rats; die Seite
// zählt nichts nach.
//
// Beide Räte (A54, 11.12.2026; Wegweiser 12.12.2026): Die Folge der Bilder (slides) läuft über beide
// Räte, Nationalrat vor Ständerat, ein Bild je Rat. Die Punkte stehen pro Rat in einer Gruppe mit dem Namen des
// Rats. Wechselt der Rat, ändert sich die Zahl der Sitze: Die Sitze erscheinen dann neu von links nach
// rechts statt zu kippen. Die Höhe der Grafik richtet sich nach dem höchsten Halbrund, damit beim
// Wechsel nichts springt. Automatisierte Browser (Vorrendern, Überwachung) spielen nicht von selbst
// ab, damit Bild und Kennzahlen im vorgerenderten HTML und in der App gleich bleiben.

const CYCLE_MS = 4500 // Dauer eines Musters inklusive Übergang
const SWEEP_MS = 620 // so lange braucht die Welle von einem Bogenende zum anderen
const ROW_MS = 140 // Versatz zwischen innerster und äusserster Reihe
const FLIP_MS = 640
const BUMP_MS = 460
const ENTER_SWEEP_MS = 900

type Item = Omit<PatternItem, 'scale'>

export interface HemiSlide {
  council: 'NR' | 'SR'
  seatsFrom: SessionHead // neuste Session des Rats: Sitze der Fraktionen
  item: Item
  seatsNote: string
}

interface Props {
  slides: HemiSlide[]
  onSlide?: (index: number) => void // gezeigtes Bild, z. B. für den Satz neben dem Halbrund
  // Hero der Startseite: Anteil und Namen stehen links neben der Karte, darum hier ohne
  // Antwortzeile und ohne Kürzel am Bogen; dafür eine Legende der Fraktionen unter dem Halbrund
  compact?: boolean
}

interface View {
  index: number
  from: number | null // vorheriges Muster, null beim ersten Anzeigen
  seq: number
}

function prefersReducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

function automated(): boolean {
  return typeof navigator !== 'undefined' && navigator.webdriver === true
}

const ON = { fillOpacity: 1, strokeOpacity: 1 }
const OFF = { fillOpacity: 0, strokeOpacity: 0.6 }

// Verschieben, dann entlang der Tangente stauchen: so kippt der Sitz um die Achse zum Mittelpunkt
function tf(phi: number, tx: number, ty: number, sx: number, sy: number): string {
  return `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) rotate(${phi.toFixed(1)}deg) scale(${sx}, ${sy}) rotate(${(-phi).toFixed(1)}deg)`
}

// Sitze und Beschriftungen eines Halbrunds: nur Sitze der ausgewerteten Fraktionen; übrige Sitze
// (fraktionslos, kleine Fraktionen) zeigt der Hero bewusst nicht (7.12.2026)
function hallLayout(groups: Group[], W: number, compact = false) {
  const inGroups = groups.reduce((a, g) => a + g.seats, 0)
  const margin = compact ? 10 : 48
  const R = Math.min((W - 2 * margin) / 2, 270)
  const top = compact ? 10 : 22
  const cx = W / 2
  const cy = top + R
  const { pts, pitch } = arcPoints(inGroups, R, cx, cy)
  const r = pitch * 0.4
  const seats: { code: GroupCode; x: number; y: number; a: number; r: number }[] = []
  let i = 0
  for (const g of groups) for (let j = 0; j < g.seats; j++, i++) seats.push({ code: g.code, ...pts[i] })
  const labels = groups.map((g) => {
    const own = seats.filter((s) => s.code === g.code)
    const a = own.length ? (Math.max(...own.map((s) => s.a)) + Math.min(...own.map((s) => s.a))) / 2 : Math.PI / 2
    const rr = R + r + 9
    const c = Math.cos(a)
    return {
      code: g.code,
      a,
      x: cx + rr * c,
      y: cy - rr * Math.sin(a) + (Math.sin(a) < 0.35 ? 4 : 0),
      anchor: (c < -0.35 ? 'end' : c > 0.35 ? 'start' : 'middle') as 'start' | 'middle' | 'end',
    }
  })
  const H = cy + r + 8
  return { seats, labels, r, H }
}

export function PatternHemicycle({ slides, onSlide, compact = false }: Props) {
  const { lang, m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(600)
  const [reduced] = useState(prefersReducedMotion)
  const [view, setView] = useState<View>({ index: 0, from: null, seq: 0 })
  const [playing, setPlaying] = useState(() => !reduced && !automated())
  // Zeigen und Fokus getrennt: Maus weg hebt den Halt nicht auf, solange der Fokus drin ist (Supervision BX4)
  const [hover, setHover] = useState(false)
  const [focus, setFocus] = useState(false)
  const hold = hover || focus
  const [announce, setAnnounce] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const seatEls = useRef<(SVGCircleElement | null)[]>([])
  const running = useRef<Animation[]>([])
  const enteredFor = useRef<string | null>(null)
  const played = useRef(0)
  const k = slides.length
  const index = Math.min(view.index, k - 1)
  const slide = slides[index]
  const item = slide?.item
  const seatsFrom = slide?.seatsFrom
  const groups = useMemo(() => (seatsFrom ? orderedGroups(seatsFrom) : []), [seatsFrom])
  const shownSeats = groups.reduce((a, g) => a + g.seats, 0)

  const W = Math.max(280, Math.min(width || 600, 600))
  // Ein Halbrund pro Bericht (Rat); die Höhe der Grafik nach dem höchsten, damit beim Ratswechsel nichts springt
  const reports = useMemo(() => [...new Set(slides.map((x) => x.seatsFrom))], [slides])
  const layouts = useMemo(() => new Map(reports.map((r) => [r, hallLayout(orderedGroups(r), W, compact)])), [reports, W, compact])
  const layout = (seatsFrom && layouts.get(seatsFrom)) || hallLayout(groups, W, compact)
  const H = Math.max(layout.H, ...[...layouts.values()].map((l) => l.H))

  useEffect(() => {
    onSlide?.(index)
  }, [index, onSlide])

  // Welle des aktuellen Wechsels: läuft in die Richtung, in die sich der Schwerpunkt der Mehrheit verschiebt
  const wave = useMemo(() => {
    if (view.from == null || reduced || slides[view.from]?.seatsFrom !== slides[view.index]?.seatsFrom) return null
    const prev = new Set(slides[view.from]?.item.majority ?? [])
    const next = new Set(slides[view.index]?.item.majority ?? [])
    const mean = (set: Set<GroupCode>) => {
      const own = layout.seats.filter((s) => set.has(s.code))
      return own.length ? own.reduce((a, s) => a + s.a, 0) / own.length : Math.PI / 2
    }
    const toRight = mean(next) <= mean(prev) // kleinerer Winkel = weiter rechts
    const delay = (a: number, r = 1) => {
      const t = (Math.PI - a) / Math.PI
      return (toRight ? t : 1 - t) * SWEEP_MS + (r - 0.38) * ROW_MS
    }
    return { prev, next, delay }
  }, [view, slides, layout.seats, reduced])

  useLayoutEffect(() => {
    const cancelAll = () => {
      for (const a of running.current) a.cancel()
      running.current = []
    }
    if (reduced || typeof Element === 'undefined' || !('animate' in Element.prototype)) return
    const anims: Animation[] = []
    const hall = seatsFrom?.id ?? ''
    if (enteredFor.current !== hall) {
      // Erstes Anzeigen und Wechsel des Rats: Sitze erscheinen von links nach rechts, Reihe um Reihe leicht versetzt
      enteredFor.current = hall
      played.current = view.seq
      cancelAll()
      layout.seats.forEach((s, j) => {
        const el = seatEls.current[j]
        if (!el) return
        const phi = (Math.atan2(Math.cos(s.a), Math.sin(s.a)) * 180) / Math.PI
        const t = (Math.PI - s.a) / Math.PI
        anims.push(
          el.animate(
            [
              { transform: tf(phi, 0, 0, 0, 0), opacity: 0 },
              { offset: 0.6, transform: tf(phi, 0, 0, 1.22, 1.22), opacity: 1 },
              { transform: tf(phi, 0, 0, 1, 1), opacity: 1 },
            ],
            { duration: 520, delay: t * ENTER_SWEEP_MS + (s.r - 0.38) * ROW_MS * 1.4, easing: 'ease-out', fill: 'backwards' },
          ),
        )
      })
    } else if (wave && played.current !== view.seq) {
      played.current = view.seq
      cancelAll()
      layout.seats.forEach((s, j) => {
        const el = seatEls.current[j]
        if (!el) return
        const was = wave.prev.has(s.code)
        const is = wave.next.has(s.code)
        if (!was && !is) return
        const phi = (Math.atan2(Math.cos(s.a), Math.sin(s.a)) * 180) / Math.PI
        const delay = wave.delay(s.a, s.r)
        const ux = Math.cos(s.a)
        const uy = -Math.sin(s.a)
        if (was !== is) {
          // Seitenwechsel: kippen, beim Kippen leicht nach aussen abheben, mit kleinem Nachfedern landen
          const lift = layout.r * (is ? 1.3 : 0.7)
          const A = was ? ON : OFF
          const B = is ? ON : OFF
          anims.push(
            el.animate(
              [
                { offset: 0, transform: tf(phi, 0, 0, 1, 1), ...A, easing: 'cubic-bezier(0.55, 0, 0.75, 0.2)' },
                { offset: 0.44, transform: tf(phi, ux * lift, uy * lift, 0.06, 1.12), ...A },
                { offset: 0.5, transform: tf(phi, ux * lift, uy * lift, 0.06, 1.12), ...B, easing: 'cubic-bezier(0.2, 0.9, 0.3, 1)' },
                { offset: 0.8, transform: tf(phi, ux * lift * 0.12, uy * lift * 0.12, is ? 1.2 : 1.06, is ? 1.2 : 1.06), ...B, easing: 'ease-in-out' },
                { offset: 1, transform: tf(phi, 0, 0, 1, 1), ...B },
              ],
              { duration: FLIP_MS, delay, fill: 'backwards' },
            ),
          )
        } else {
          // Bleibt in der Mehrheit: wippt mit, wenn die Welle vorbeikommt
          const lift = layout.r * 0.45
          anims.push(
            el.animate(
              [
                { transform: tf(phi, 0, 0, 1, 1) },
                { offset: 0.45, transform: tf(phi, ux * lift, uy * lift, 1.1, 1.1) },
                { transform: tf(phi, 0, 0, 1, 1) },
              ],
              { duration: BUMP_MS, delay: delay + FLIP_MS * 0.2, easing: 'ease-in-out' },
            ),
          )
        }
      })
    }
    running.current.push(...anims)
  }, [view.seq, wave, layout, reduced, seatsFrom])

  // Beim Verlassen der Seite laufende Animationen beenden
  useEffect(
    () => () => {
      for (const a of running.current) a.cancel()
    },
    [],
  )

  if (!slide || !item) return null
  const share = item.share != null ? pct(item.share) : null
  const on = new Set(item.majority)
  const auto = playing && k > 1
  const councils = [...new Set(slides.map((x) => x.council))]

  const show = (i: number) => setView((v) => (v.index === i ? v : { index: i, from: v.index, seq: v.seq + 1 }))
  const advance = () => setView((v) => ({ index: (v.index + 1) % k, from: v.index, seq: v.seq + 1 }))
  const nameOf = (x: HemiSlide) => listJoin(abbrs(orderedGroups(x.seatsFrom), x.item.majority, lang), m)
  const choose = (i: number) => {
    show(i)
    setPlaying(false)
    const x = slides[i]
    setAnnounce(m.home.hemi.live(m.council[x.council], nameOf(x), x.item.share != null ? pct(x.item.share) : `${x.item.count}`))
  }
  // Namen und Anteil wechseln, wenn die Welle die Mitte erreicht
  const swapDelay = wave ? SWEEP_MS * 0.45 : 0

  return (
    <div
      className={compact ? 'phemi phemi-compact' : 'phemi'}
      ref={box}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      onFocus={() => setFocus(true)}
      onBlur={(e) => {
        if (!box.current?.contains(e.relatedTarget as Node | null)) setFocus(false)
      }}
    >
      <div className="phemi-plot" ref={ref}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={m.home.hemi.aria(m.council[slide.council], shownSeats)}>
          {layout.seats.map((s, j) => (
            <circle
              key={`${slide.council}-${j}`}
              ref={(el) => {
                seatEls.current[j] = el
              }}
              className="phemi-seat"
              cx={s.x}
              cy={s.y}
              r={layout.r - 0.75}
              style={{ fill: groupColor(s.code), stroke: groupColor(s.code), strokeWidth: 1.5, ...(on.has(s.code) ? ON : OFF) }}
            />
          ))}
          {!compact && <g aria-hidden="true">
            {layout.labels.map((l) => (
              <text
                key={`${slide.council}-${l.code}`}
                x={l.x}
                y={l.y}
                textAnchor={l.anchor}
                className={`hemi-label${on.has(l.code) ? '' : ' off'}`}
                style={wave ? { transitionDelay: `${Math.round(wave.delay(l.a) + FLIP_MS * 0.5)}ms` } : undefined}
              >
                {pick(groups.find((g) => g.code === l.code)?.abbr, lang)}
              </text>
            ))}
          </g>}
        </svg>
      </div>
      {compact && (
        <ul className="phemi-legend" aria-label={m.home.hemi.legend}>
          {/* Kürzel führen zur Fraktionsseite im Rat und in der Session der Sitze */}
          {groups.map((g) => {
            const { council: c, scope: sc } = splitSessionId(slide.seatsFrom.id)
            return (
              <li key={g.code}>
                <span className="phemi-legend-dot" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                <Link className="group-link" href={groupPath(lang, c, sc, g.code)}>
                  {pick(g.abbr, lang)}
                </Link>
              </li>
            )
          })}
        </ul>
      )}

      {/* Antwort aller Folien im selben Feld übereinander (unsichtbar bis auf die aktuelle): die Zeile ist so
          hoch wie die längste, auch wenn Namen am schmalen Handy umbrechen, und der Hero springt nicht */}
      {!compact && <div className="phemi-answer">
        <div className="phemi-stack phemi-who-stack">
          {slides.map((x, i) =>
            i === index ? (
              <div key={`w${view.seq}`} className="phemi-who phemi-swap" style={{ '--d': `${swapDelay}ms` } as CSSProperties}>
                <p className="phemi-kicker">{m.home.hemi.inMajority}</p>
                <div className="phemi-label">
                  <PatternGlyph groups={groups} majority={item.majority} size="row" />
                  <span>{majorityName(groups, item.majority, lang, m)}</span>
                </div>
              </div>
            ) : (
              <div key={`g${i}`} className="phemi-who phemi-ghost" aria-hidden="true">
                <p className="phemi-kicker">{m.home.hemi.inMajority}</p>
                <div className="phemi-label">
                  <PatternGlyph groups={orderedGroups(x.seatsFrom)} majority={x.item.majority} size="row" />
                  <span>{majorityName(orderedGroups(x.seatsFrom), x.item.majority, lang, m)}</span>
                </div>
              </div>
            ),
          )}
        </div>
        <div className="phemi-stack">
          {slides.map((x, i) =>
            i === index ? (
              <p key={`s${view.seq}`} className="phemi-share phemi-swap" style={{ '--d': `${swapDelay + 80}ms` } as CSSProperties}>
                <span className="phemi-pct num">{share ?? item.count}</span>
                <span>{share ? m.home.hemi.shareLabel : ''}</span>
              </p>
            ) : (
              <p key={`g${i}`} className="phemi-share phemi-ghost" aria-hidden="true">
                <span className="phemi-pct num">{x.item.share != null ? pct(x.item.share) : x.item.count}</span>
                <span>{x.item.share != null ? m.home.hemi.shareLabel : ''}</span>
              </p>
            ),
          )}
        </div>
      </div>}

      <div className="phemi-controls">
        <div className="phemi-dots" role="group" aria-label={m.home.hemi.pick}>
          {councils.map((c) => (
            <span key={c} className="phemi-dot-group">
              {!compact && (
                <span className="phemi-dot-council" aria-hidden="true">
                  {m.council[c]}
                </span>
              )}
              {slides.map((x, i) =>
                x.council !== c ? null : (
                  <button
                    key={`${c}-${x.item.index}`}
                    type="button"
                    className="phemi-dot"
                    aria-pressed={i === index}
                    aria-label={m.home.hemi.dot(m.council[c], nameOf(x))}
                    onClick={() => choose(i)}
                  >
                    <span>
                      {i === index && auto && (
                        // Fortschritt des aktiven Musters; sein Ende löst den nächsten Wechsel aus
                        <i
                          key={view.seq}
                          className="phemi-progress run"
                          style={{ animationDuration: `${CYCLE_MS}ms`, animationPlayState: hold ? 'paused' : 'running' }}
                          onAnimationEnd={advance}
                        />
                      )}
                    </span>
                  </button>
                ),
              )}
            </span>
          ))}
        </div>
        {k > 1 && (
          <PlayPauseButton playing={playing} onClick={() => setPlaying((p) => !p)} className="phemi-play" labels={m.home.hemi} />
        )}
        {/* Alle Vermerke im selben Feld übereinander, nur der aktuelle sichtbar: die Zeile umbricht für jeden
            Rat gleich, und der Hero behält beim Wechsel seine Höhe */}
        <span className="phemi-note">
          {slides.map((x, i) => (
            <span key={i} className={i === index ? undefined : 'phemi-ghost'} aria-hidden={i === index ? undefined : true}>
              {x.seatsNote}
            </span>
          ))}
        </span>
      </div>
      <p className="visually-hidden" aria-live="polite">
        {announce}
      </p>
    </div>
  )
}
