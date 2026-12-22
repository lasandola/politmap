import { type CSSProperties, Fragment, type KeyboardEvent, type ReactNode, useMemo, useRef, useState } from 'react'
import type { NuggetId } from '../content'
import type { GroupCode, ScopeIndex } from '../data/types'
import { listJoin, useI18n } from '../i18n'
import type { IntroHall } from '../lib/intro'
import {
  diffSchema,
  finalSchema,
  hallsLayout,
  KOM_SIZE,
  kommissionSchema,
  LEG_T,
  legislatureAxis,
  majoritySchema,
  type MergedSession,
  motionSchema,
  onlyCouncil,
  type SchemaLine,
  sessionStrip,
  type TripLabel,
  tripSchema,
  uniSchema,
} from '../lib/nuggets'
import { sessionTitle } from '../lib/sessions'
import { useKept } from '../lib/keep'
import { useEmbed } from '../layout/embedSlot'

// Häppchen «Kurz erklärt» (Learning Nuggets, Welle 1, 9.12.2026). Eine Pille mit der Frage öffnet darunter im Fluss eine Karte: Kicker, Titel,
// Bild, Text, Fundstelle, «Nochmals abspielen» und «Schliessen». Frage und Antwort stehen immer im
// HTML (geschlossen mit hidden), damit Vorrendern und Suchmaschinen sie sehen; das Bild entsteht erst
// beim Öffnen. Nichts öffnet von selbst, nichts wird gemerkt. Die Bewegung läuft einmal mit CSS
// (styles.css, .nug-*), unter drei Sekunden; bei «Bewegung reduzieren» steht sofort das Endbild.
// Texte: content/seiten/nuggets.json (m.nuggets), Bedienung und Bildbeschriftungen: m.nugget.

type Vars = CSSProperties & Record<`--${string}`, string>
const s = (v: number) => `${v.toFixed(3)}s`

interface Props {
  id: NuggetId
  figure: () => ReactNode
}

export function Nugget({ id, figure }: Props) {
  const { m } = useI18n()
  const t = m.nuggets[id]
  const [open, setOpen] = useKept(`nug:${id}`, false) // pro Verlaufseintrag gemerkt (lib/keep.ts)
  const [run, setRun] = useState(0) // neuer Schlüssel = Bewegung von vorn
  const pill = useRef<HTMLButtonElement>(null)
  // Einbettungen (?embed=<Anker>) zeigen keine Häppchen
  const embedded = useEmbed() !== null
  if (!t || embedded) return null
  const cardId = `nug-${id}`
  const close = () => {
    setOpen(false)
    pill.current?.focus()
  }
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'Escape') return
    e.preventDefault()
    e.stopPropagation()
    close()
  }
  return (
    <div className="nug" onKeyDown={onKey}>
      <button
        ref={pill}
        type="button"
        id={`${cardId}-q`}
        className="nug-pill"
        aria-expanded={open}
        aria-controls={cardId}
        onClick={() => {
          setOpen((o) => !o)
          setRun((r) => r + 1)
        }}
      >
        <span className="nug-q" aria-hidden="true">
          ?
        </span>
        <span>{t.question}</span>
      </button>
      <div id={cardId} className="nug-card" role="region" aria-labelledby={`${cardId}-q`} hidden={!open}>
        <p className="nug-kicker">{m.nugget.kicker}</p>
        <p className="nug-title">{t.title}</p>
        <div className="nug-fig">{open && <Fragment key={run}>{figure()}</Fragment>}</div>
        <p className="nug-text">{t.text}</p>
        <p className="nug-source">{t.source}</p>
        <p className="nug-actions">
          <button type="button" className="nug-btn nug-replay" onClick={() => setRun((r) => r + 1)}>
            {m.nugget.replay}
          </button>
          <button type="button" className="nug-btn" onClick={close}>
            {m.nugget.close}
          </button>
        </p>
      </div>
    </div>
  )
}

// --- Was ist eine Fraktion? Beide Räte, ein Punkt pro Sitz, Fraktionen in fester Folge ---------

interface FraktionProps {
  halls: IntroHall[] // Nationalrat, dann Ständerat; Sitze der jüngsten Session (lib/intro.ts)
  order: readonly GroupCode[] // displayOrder aus dem Export
  seatsNote: string // «Sitze: Stand …»
}

export function FraktionFigure({ halls, order, seatsNote }: FraktionProps) {
  const { m } = useI18n()
  const layout = useMemo(() => hallsLayout(halls), [halls])
  if (!layout) return null
  const shown = halls.filter((h) => layout.halls.some((x) => x.council === h.council))
  const abbr = new Map(shown.flatMap((h) => h.groups.map((g) => [g.code, g.abbr] as const)))
  // Feste Folge aus dem Export; eine Fraktion ohne Platz in der Folge kommt hinten dazu (wie sortForDisplay)
  const legend = [...order.filter((c) => abbr.has(c)), ...[...abbr.keys()].filter((c) => !order.includes(c))]
  const rest = layout.halls.some((h) => h.rest > 0)
  const alt = m.nugget.fraktion.figure(
    shown
      .map((h) =>
        m.nugget.fraktion.hall(
          m.council[h.council],
          h.total,
          h.groups.map((g) => `${g.abbr} ${g.seats}`).join(', '),
          layout.halls.find((x) => x.council === h.council)?.rest ?? 0,
        ),
      )
      .join(' '),
  )
  return (
    <>
      <div className="nug-art" role="img" aria-label={alt}>
        <svg className="nug-pic" viewBox={`0 0 ${layout.W} ${layout.H}`} aria-hidden="true">
          {layout.seats.map((p, i) => (
            <circle
              key={p.key}
              className="nug-seat"
              cx={p.x}
              cy={p.y}
              r={layout.halls.find((h) => h.council === p.council)?.r}
              style={
                {
                  fill: p.code ? `var(--g-${p.code}, var(--g-other))` : 'var(--g-other)',
                  '--dx': `${p.dx.toFixed(1)}px`,
                  '--dy': `${p.dy.toFixed(1)}px`,
                  '--d': s(((i * 37) % 101) / 250),
                  '--t': s(1.05 + p.order * 0.55),
                } as Vars
              }
            />
          ))}
        </svg>
        <Captions cols={layout.cols}>
          {layout.halls.map((h) => (
            <span key={h.council}>{m.council[h.council]}</span>
          ))}
        </Captions>
      </div>
      <ul className="nug-key">
        {legend.map((c) => (
          <li key={c}>
            <span className="nug-sw" style={{ background: `var(--g-${c}, var(--g-other))` }} aria-hidden="true" />
            {abbr.get(c)}
          </li>
        ))}
        {rest && (
          <li>
            <span className="nug-sw" style={{ background: 'var(--g-other)' }} aria-hidden="true" />
            {m.nugget.other}
          </li>
        )}
      </ul>
      <p className="nug-note">{seatsNote}</p>
    </>
  )
}

// Beschriftungen unter den Halbrunden: Raster mit denselben Breiten wie das Bild (Rat, Abstand, Rat)
function Captions({ cols, children }: { cols: number[]; children: ReactNode[] }) {
  return (
    <div className="nug-captions" style={{ gridTemplateColumns: cols.map((c) => `minmax(0, ${c.toFixed(1)}fr)`).join(' ') }} aria-hidden="true">
      {children.map((c, i) => (
        <div key={i} style={{ gridColumn: i * 2 + 1 }}>
          {c}
        </div>
      ))}
    </div>
  )
}

// --- Mehr Ja als Nein: genügt das? Schema zweier Abstimmungen im Rat der Seite --------------------

export function MajorityFigure({ total, council }: { total: number; council: 'NR' | 'SR' }) {
  const { m } = useI18n()
  const schema = useMemo(() => majoritySchema(total), [total])
  if (!schema) return null
  const t = m.nugget.mehrheit
  const step = 0.7 / schema.cols
  const r = schema.r
  const halfAt = `${(((schema.half + 3) / (schema.W + 6)) * 100).toFixed(2)}%`
  return (
    <>
      <div className="nug-art nug-majority" role="img" aria-label={t.figure(total, t.inCouncil[council])}>
        {schema.rowsOf.map((row, n) => {
          const t0 = n ? 1.2 : 0.1
          return (
            <div key={n} className="nug-mrow">
              <p className="nug-mhead">
                <span>{n ? t.some : t.all}</span>
                <span className="nug-verdict" style={{ '--d': s(t0 + 0.95) } as Vars}>
                  <Check />
                  {t.passed}
                </span>
              </p>
              <svg className="nug-pic" viewBox={`-3 -5 ${schema.W + 6} ${schema.H + 10}`} aria-hidden="true">
                {row.dots.map((d) => (
                  <circle key={d.k} className="nug-vbase" cx={d.x} cy={d.y} r={r * 0.45} />
                ))}
                {row.dots.map((d) =>
                  d.kind === 'out' ? null : (
                    <circle
                      key={`v${d.k}`}
                      className={`nug-v nug-v-${d.kind}`}
                      cx={d.x}
                      cy={d.y}
                      r={d.kind === 'no' ? r - 0.6 : r}
                      style={{ '--d': s(t0 + (d.kind === 'yes' ? d.c : schema.cols - 1 - d.c) * step) } as Vars}
                    />
                  ),
                )}
                <line className="nug-halfline" x1={schema.half} x2={schema.half} y1={-5} y2={schema.H + 5} />
              </svg>
              <p className="nug-halflabel" style={{ paddingLeft: halfAt }}>
                {t.half}
              </p>
            </div>
          )
        })}
      </div>
      <ul className="nug-key">
        <li>
          <Dot kind="yes" />
          {t.yes}
        </li>
        <li>
          <Dot kind="no" />
          {t.no}
        </li>
        <li>
          <Dot kind="out" />
          {t.out}
        </li>
        <li className="nug-key-note">{t.schema}</li>
      </ul>
    </>
  )
}

function Dot({ kind }: { kind: 'yes' | 'no' | 'out' }) {
  return (
    <svg className="nug-dot" viewBox="0 0 10 10" width="10" height="10" aria-hidden="true">
      <circle className={kind === 'out' ? 'nug-vbase' : `nug-v-${kind}`} cx="5" cy="5" r={kind === 'out' ? 2 : kind === 'no' ? 3.9 : 4.5} />
    </svg>
  )
}

function Check() {
  return (
    <svg className="nug-check" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <circle cx="8" cy="8" r="8" />
      <path d="M4.6 8.2l2.3 2.3 4.5-5" />
    </svg>
  )
}

// --- Warum gibt es zwei Räte? Beide Halbrunde neutral, Vorlage hin und her, dann Gesetz ---------

interface RaeteProps {
  nr: number // councilSeats.total
  sr: number
  seatsNote: string
}

export function RaeteFigure({ nr, sr, seatsNote }: RaeteProps) {
  const { m } = useI18n()
  const layout = useMemo(
    () =>
      hallsLayout(
        [
          { council: 'NR', total: nr, groups: [] },
          { council: 'SR', total: sr, groups: [] },
        ],
        34,
        0,
        true,
      ),
    [nr, sr],
  )
  if (!layout || layout.halls.length < 2) return null
  const [a, b] = layout.halls
  const t = m.nugget.raete
  const ang = (35 * Math.PI) / 180
  const out = (h: typeof a, sign: number, k = 1) => ({
    x: h.cx + sign * (h.R + h.r + 4) * Math.cos(ang) * k,
    y: h.cy - (h.R + h.r + 4) * Math.sin(ang) * k,
  })
  // Hin: vom Nationalrat oben herum zum Ständerat; zurück: unten herum
  const p1 = out(a, 1)
  const p2 = out(b, -1)
  const lift = Math.min(p1.y, p2.y) - 38
  const there = { d: `M${p1.x} ${p1.y} C${p1.x + 30} ${lift} ${p2.x - 30} ${lift} ${p2.x} ${p2.y}`, end: p2, from: { x: p2.x - 30, y: lift } }
  const q1 = { x: b.cx - b.R - b.r - 4, y: b.cy - 6 }
  const q2 = { x: a.cx + a.R + a.r + 4, y: a.cy - 6 }
  const sag = a.cy + 16
  const back = { d: `M${q1.x} ${q1.y} C${q1.x - 18} ${sag} ${q2.x + 18} ${sag} ${q2.x} ${q2.y}`, end: q2, from: { x: q2.x + 18, y: sag } }
  const H = layout.H + 18
  const mid = (a.cx + b.cx) / 2
  return (
    <>
      <div className="nug-art nug-raete" role="img" aria-label={t.figure(nr, sr)}>
        <svg className="nug-pic" viewBox={`0 0 ${layout.W} ${H}`} aria-hidden="true">
          {layout.seats.map((p) => (
            <circle key={p.key} className="nug-neutral" cx={p.x} cy={p.y} r={p.council === 'NR' ? a.r : b.r} />
          ))}
          {[there, back].map((arc, n) => (
            <g key={n}>
              <path className="nug-arc nug-draw" d={arc.d} pathLength={1} style={{ '--d': s(n ? 0.95 : 0.15) } as Vars} />
              <path className="nug-arc nug-fade" d={arrow(arc.from, arc.end)} style={{ '--d': s(n ? 1.6 : 0.8) } as Vars} />
            </g>
          ))}
          {layout.halls.map((h) => (
            <g key={h.council} className="nug-ok nug-pop" style={{ '--d': s(1.75) } as Vars}>
              <circle cx={h.cx} cy={h.cy - h.R - 22} r={12} />
              <path d={`M${h.cx - 5.5} ${h.cy - h.R - 22}l3.6 3.6 7-7.6`} />
            </g>
          ))}
        </svg>
        <Captions cols={layout.cols}>
          {[
            <Fragment key="nr">
              <span className="nug-cap">{m.intro.caption(m.council.NR, nr)}</span>
              <span className="nug-sub">{t.byPopulation}</span>
            </Fragment>,
            <Fragment key="sr">
              <span className="nug-cap">{m.intro.caption(m.council.SR, sr)}</span>
              <span className="nug-sub">{t.perCanton}</span>
            </Fragment>,
          ]}
        </Captions>
        <div className="nug-law">
          <svg className="nug-pic" viewBox={`0 0 ${layout.W} 30`} aria-hidden="true">
            <path
              className="nug-arc nug-draw"
              d={`M${a.cx} 0C${a.cx} 22 ${mid - 60} 22 ${mid - 30} 30M${b.cx} 0C${b.cx} 22 ${mid + 60} 22 ${mid + 30} 30`}
              pathLength={1}
              style={{ '--d': s(2.0) } as Vars}
            />
          </svg>
          <span className="nug-law-pill nug-fade" style={{ left: `${((mid / layout.W) * 100).toFixed(2)}%`, '--d': s(2.3) } as Vars}>
            {t.law}
          </span>
        </div>
      </div>
      <p className="nug-note">{seatsNote}</p>
    </>
  )
}

// Pfeilspitze am Ende eines Bogens, ausgerichtet nach der letzten Tangente
function arrow(from: { x: number; y: number }, to: { x: number; y: number }): string {
  const a = Math.atan2(to.y - from.y, to.x - from.x)
  const l = 7
  const p = (d: number) => `${(to.x - l * Math.cos(a + d)).toFixed(1)} ${(to.y - l * Math.sin(a + d)).toFixed(1)}`
  return `M${p(0.5)}L${to.x.toFixed(1)} ${to.y.toFixed(1)}L${p(-0.5)}`
}

// --- Warum so viele Abstimmungen? Reise einer Vorlage durch beide Räte (Schema, Entwurf N5) ------
// Liniennetz: zwei gleich starke graue Spuren, Lila nur für die gefahrene Route, die Haken und
// «Gesetz». Kästchen = Abstimmung, gestrichelt = nicht in den Abstimmungsdaten. Kein viewBox: Die
// Bühne skaliert nur in der Breite (x in Prozent), die Beschriftungen bleiben bei 12 bis 13 px.

const TRIP = tripSchema()
const pc = (x: number) => `${x}%`

// Zeichen an einer Stelle der Bühne: x in Prozent, der Inhalt in px um diese Stelle
const tripAt = (x: number, children: ReactNode, key: string) => (
  <svg key={key} x={pc(x)} y={0} overflow="visible">
    {children}
  </svg>
)

// Gefahrene Wege; grau, wenn sie nicht zum Beschluss führen
function TripLines({ lines }: { lines: readonly SchemaLine[] }) {
  return lines.map((l, i) => (
    <line
      key={i}
      className={`nug-trip-route${l.muted ? ' is-muted' : ''} nug-trip-draw`}
      x1={pc(l.x1)}
      y1={l.y1}
      x2={pc(l.x2)}
      y2={l.y2}
      pathLength={1}
      style={{ '--d': s(l.d), '--dur': s(l.dur) } as Vars}
    />
  ))
}

// Ja als lila Haken, Nein als umrandetes Kreuz (Form, nicht nur Farbe)
function TripMark({ y, d, no = false }: { y: number; d: number; no?: boolean }) {
  return (
    <g className={`${no ? 'nug-trip-no' : 'nug-trip-ok'} nug-trip-pop`} style={{ '--d': s(d) } as Vars}>
      {no ? <rect x={-12} y={y - 12} width={24} height={24} rx={7} /> : <rect x={-13} y={y - 13} width={26} height={26} rx={7} />}
      <path d={no ? `M-5 ${y - 5}l10 10M5 ${y - 5}l-10 10` : `M-6 ${y + 0.5}l4 4 8-8.5`} />
    </g>
  )
}

// Beschriftung auf der Bühne, auf Kartengrund, damit eine Linie dahinter die Schrift nicht stört
function TripText({ x, y, d, sub, half, children }: { x: number; y: number; d: number; sub?: string; half?: boolean; children: ReactNode }) {
  return (
    <span className={`nug-trip-l nug-trip-cut${half ? ' is-half' : ''} nug-trip-fade`} style={{ left: pc(x), top: `${y}px`, '--d': s(d) } as Vars}>
      <span>{children}</span>
      {sub && <span className="nug-trip-sub">{sub}</span>}
    </span>
  )
}

export function ReiseFigure() {
  const { m } = useI18n()
  const t = m.nugget.reise
  const label = (l: TripLabel, i: number) => {
    const sub = l.sub ? (l.key === 'commission' ? t.commissionSub : l.key === 'articles' ? t.articlesSub : l.key === 'final' ? t.finalSub : null) : null
    const pos = l.side === 0 ? 'nug-trip-left' : l.side === 100 ? 'nug-trip-right' : 'nug-trip-mid'
    return (
      <span key={i} className={`nug-trip-l ${pos} nug-trip-fade`} style={{ top: `${l.y}px`, '--d': s(l.d) } as Vars}>
        <span className={l.key === 'final' ? 'nug-trip-main nug-trip-strong' : 'nug-trip-main'}>{t[l.key]}</span>
        {sub && <span className="nug-trip-sub">{sub}</span>}
      </span>
    )
  }
  const Y = TRIP.y
  return (
    <>
      <div className="nug-art nug-trip" role="img" aria-label={t.figure}>
        <CouncilHead />
        <div className="nug-trip-stage" style={{ height: `${TRIP.H}px` }} aria-hidden="true">
          <svg className="nug-trip-svg" width="100%" height={TRIP.H} aria-hidden="true">
            {([0, 100] as const).map((x) => (
              <line key={`r${x}`} className="nug-trip-rail" x1={pc(x)} y1={0} x2={pc(x)} y2={Y.final} />
            ))}
            <TripLines lines={TRIP.lines} />
            <line className="nug-trip-dash nug-trip-fade" x1="50%" y1={Y.law + 16} x2="50%" y2={Y.ref - 15} style={{ '--d': s(TRIP.ref) } as Vars} />
            {TRIP.commissions.map((c) =>
              tripAt(c.side, <rect className="nug-trip-out nug-trip-pop" x={-8} y={c.y - 8} width={16} height={16} rx={4} style={{ '--d': s(c.d) } as Vars} />, `k${c.side}`),
            )}
            {TRIP.boxes.map((b, i) =>
              tripAt(
                b.side,
                <rect
                  className={b.whole ? 'nug-trip-vote nug-trip-whole nug-trip-pop' : 'nug-trip-vote nug-trip-pop'}
                  x={b.x - b.size / 2}
                  y={b.y - b.size / 2}
                  width={b.size}
                  height={b.size}
                  rx={Math.max(1.5, b.size / 6).toFixed(1)}
                  style={{ '--d': s(b.d) } as Vars}
                />,
                `b${i}`,
              ),
            )}
            {([0, 100] as const).map((x) =>
              tripAt(x, <TripMark y={Y.final} d={TRIP.final} />, `ok${x}`),
            )}
          </svg>
          {TRIP.labels.map(label)}
          <span className="nug-trip-pill nug-trip-law nug-trip-pop" style={{ top: `${Y.law}px`, '--d': s(TRIP.law) } as Vars}>
            {m.nugget.raete.law}
          </span>
          <span className="nug-trip-pill nug-trip-ref nug-trip-fade" style={{ top: `${Y.ref}px`, '--d': s(TRIP.ref) } as Vars}>
            {t.referendum}
          </span>
          <span className="nug-trip-marker" />
        </div>
      </div>
      <ul className="nug-key">
        <li>
          <svg className="nug-dot" viewBox="0 0 10 10" width="10" height="10" aria-hidden="true">
            <rect className="nug-trip-vote" x="0.5" y="0.5" width="9" height="9" rx="2" />
          </svg>
          {t.keyVote}
        </li>
        <li>
          <svg className="nug-dot" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">
            <rect className="nug-trip-out" x="1" y="1" width="10" height="10" rx="3" />
          </svg>
          {t.keyOutside}
        </li>
      </ul>
      <p className="nug-note">{t.note}</p>
    </>
  )
}

// --- Was heisst Differenzen? Hin und her, dann die Einigungskonferenz (Schema) -------------------

const DIFF = diffSchema()

function CouncilHead() {
  const { m } = useI18n()
  return (
    <div className="nug-trip-head" aria-hidden="true">
      <span>{m.council.NR}</span>
      <span>{m.council.SR}</span>
    </div>
  )
}

export function DifferenzenFigure() {
  const { m } = useI18n()
  const t = m.nugget.differenzen
  return (
    <>
      <div className="nug-art nug-trip" role="img" aria-label={t.figure}>
        <CouncilHead />
        <div className="nug-trip-stage" style={{ height: `${DIFF.H}px` }} aria-hidden="true">
          <svg className="nug-trip-svg" width="100%" height={DIFF.H} aria-hidden="true">
            {([0, 100] as const).map((x) => (
              <line key={x} className="nug-trip-rail" x1={pc(x)} y1={0} x2={pc(x)} y2={DIFF.final} />
            ))}
            <TripLines lines={DIFF.lines} />
            {DIFF.boxes.map((b, i) =>
              tripAt(b.x, <rect className="nug-trip-vote nug-trip-pop" x={-7} y={b.y - 7} width={14} height={14} rx={2.5} style={{ '--d': s(b.d) } as Vars} />, `b${i}`),
            )}
            {([0, 100] as const).map((x) => tripAt(x, <TripMark y={DIFF.final} d={DIFF.ok} />, `ok${x}`))}
          </svg>
          {DIFF.labels.map((l) => (
            <TripText key={l.y} x={50} y={l.y} d={l.d} sub={l.round === 2 ? t.openOnly : undefined}>
              {l.round ? t.round(l.round) : t.both}
            </TripText>
          ))}
          <span className="nug-trip-pill nug-trip-law nug-trip-pop" style={{ top: `${DIFF.pill.y}px`, '--d': s(DIFF.pill.d) } as Vars}>
            {t.conference}
          </span>
        </div>
      </div>
      <p className="nug-note">{t.note}</p>
    </>
  )
}

// --- Was ist eine Schlussabstimmung? Zweimal Ja oder ein Nein (Schema) ----------------------------

const FINAL = finalSchema()

export function SchlussFigure() {
  const { m } = useI18n()
  const t = m.nugget.schluss
  return (
    <>
      {FINAL.cases.map((c) => {
        const failed = c.key === 'failed'
        return (
          <div key={c.key} className="nug-art nug-trip" role="img" aria-label={failed ? t.figureFailed : t.figurePassed}>
            <CouncilHead />
            <div className="nug-trip-stage" style={{ height: `${FINAL.H}px` }} aria-hidden="true">
              <svg className="nug-trip-svg" width="100%" height={FINAL.H} aria-hidden="true">
                <TripLines lines={c.lines} />
                {c.marks.map((k) => tripAt(k.x, <TripMark y={k.y} d={k.d} no={!k.yes} />, k.council))}
              </svg>
              <TripText x={c.label.x} y={c.label.y} d={c.label.d}>
                {failed ? t.once : t.twice}
              </TripText>
              <span className={`nug-trip-pill ${failed ? 'nug-trip-ref nug-trip-fade' : 'nug-trip-law nug-trip-pop'}`} style={{ top: `${c.pill.y}px`, '--d': s(c.pill.d) } as Vars}>
                {t[c.key]}
              </span>
            </div>
          </div>
        )
      })}
      <p className="nug-note">{t.note}</p>
    </>
  )
}

// --- Motion oder Postulat? Zwei Haken oder einer, Auftrag oder Prüfauftrag (Schema) ---------------

const MOTION = motionSchema()

export function VorstossFigure() {
  const { m } = useI18n()
  const t = m.nugget.vorstoss
  const under = { NR: m.council.NR, SR: m.council.SR, one: t.one }
  return (
    <>
      <div className="nug-art nug-trip" role="img" aria-label={t.figure}>
        <div className="nug-trip-head is-halves" aria-hidden="true">
          <span>{t.motion}</span>
          <span>{t.postulat}</span>
        </div>
        <div className="nug-trip-stage" style={{ height: `${MOTION.H}px` }} aria-hidden="true">
          <svg className="nug-trip-svg" width="100%" height={MOTION.H} aria-hidden="true">
            <TripLines lines={MOTION.lines} />
            {MOTION.marks.map((k) => tripAt(k.x, <TripMark y={k.y} d={k.d} />, k.key))}
          </svg>
          {MOTION.marks.map((k) => (
            <span key={k.key} className={`nug-trip-under${k.key === 'one' ? ' is-one' : ''} nug-trip-fade`} style={{ left: pc(k.x), top: `${MOTION.subY}px`, '--d': s(k.d) } as Vars}>
              {under[k.key]}
            </span>
          ))}
          {MOTION.pills.map((p) => (
            <span key={p.key} className="nug-trip-pill nug-trip-law is-small nug-trip-pop" style={{ left: pc(p.x), top: `${p.y}px`, '--d': s(p.d) } as Vars}>
              {p.key === 'motion' ? t.mandate : t.study}
            </span>
          ))}
          {MOTION.results.map((r) => (
            <TripText key={r.key} half x={r.x} y={r.y} d={r.d} sub={r.key === 'motion' ? t.acts : t.reports}>
              {t.government}
            </TripText>
          ))}
        </div>
      </div>
      <p className="nug-note">{t.note}</p>
    </>
  )
}

// --- Was macht eine Kommission? Beide Räte, je eine eigene Kommission (Schema, Entwurf N8) --------
// Zwei getrennte, gleich gestaltete Spalten: Aus jedem Halbrund setzen sich Mitglieder an einen Tisch,
// die Runde teilt sich in Mehrheit (●) und Minderheit (○), daraus zwei Anträge, die lila nur in den
// eigenen Rat zurückführen. Bühne wie bei der Reise ohne viewBox (x in Prozent, y in px); nur die
// Halbrunde skalieren. Sitze im Rat aus den Daten, Kommissionsgrössen fest (lib/nuggets.ts, KOM_SIZE).

interface KommissionProps {
  nr: number // councilSeats.total
  sr: number
  seatsNote: string // «Sitze: Stand …»
}

export function KommissionFigure({ nr, sr, seatsNote }: KommissionProps) {
  const { m } = useI18n()
  const schema = useMemo(() => kommissionSchema(nr, sr), [nr, sr])
  if (!schema) return null
  const t = m.nugget.kommission
  const { y: Y, chip: C } = schema
  const at = (x: number, children: ReactNode, key: string) => (
    <svg key={key} x={pc(x)} y={0} overflow="visible">
      {children}
    </svg>
  )
  const keyIcon = (minority: boolean) => (
    <svg width="22" height="15" viewBox="0 0 22 15" aria-hidden="true">
      <rect className="nug-kom-chip" x="0.75" y="0.75" width="20.5" height="13.5" rx="6.75" />
      <circle className={minority ? 'nug-kom-seat nug-kom-min' : 'nug-kom-seat'} cx="11" cy="7.5" r="3" />
    </svg>
  )
  return (
    <>
      <div className="nug-art nug-kom" role="img" aria-label={t.figure(nr, sr, KOM_SIZE.NR, KOM_SIZE.SR)}>
        <div className="nug-kom-head" aria-hidden="true">
          <span>{m.council.NR}</span>
          <span>{m.council.SR}</span>
        </div>
        <div className="nug-kom-stage" style={{ height: `${schema.H}px` }} aria-hidden="true">
          <svg className="nug-kom-svg" aria-hidden="true">
            {schema.columns.map((c) => (
              <svg
                key={`h${c.council}`}
                className="nug-kom-hall"
                x={pc(c.hall.x)}
                y={0}
                width="50%"
                height={Y.hall}
                viewBox={c.hall.viewBox}
                preserveAspectRatio="xMidYMax meet"
              >
                {c.hall.seats.map((p) => (
                  <circle key={p.key} cx={p.x.toFixed(1)} cy={p.y.toFixed(1)} r={c.hall.r.toFixed(2)} />
                ))}
              </svg>
            ))}
            {schema.columns.map((c) => (
              <Fragment key={`c${c.council}`}>
                {at(
                  c.x,
                  c.inner.map((l, i) => (
                    <line key={i} className="nug-kom-arc nug-kom-draw" x1={l.x1} y1={l.y1} x2={l.x2} y2={l.y2} pathLength={1} style={{ '--d': s(l.d), '--dur': s(l.dur) } as Vars} />
                  )),
                  'inner',
                )}
                {c.outer.map((l, i) => (
                  <line
                    key={`o${i}`}
                    className="nug-kom-arc nug-kom-draw"
                    x1={pc(l.x1)}
                    y1={l.y1}
                    x2={pc(l.x2)}
                    y2={l.y2}
                    pathLength={1}
                    style={{ '--d': s(l.d), '--dur': s(l.dur) } as Vars}
                  />
                ))}
                {at(
                  c.edge,
                  <>
                    <path className="nug-kom-arc nug-kom-draw" d={c.hook.d} pathLength={1} style={{ '--d': s(c.hook.dl), '--dur': s(c.hook.dur) } as Vars} />
                    <path className="nug-kom-arc nug-kom-fade" d={c.head.d} style={{ '--d': s(c.head.dl) } as Vars} />
                  </>,
                  'edge',
                )}
                {/* Anträge nach den Linien, damit sie über den Linienenden liegen */}
                {at(
                  c.x,
                  c.chips.map((p) => (
                    <g key={p.dx} className="nug-kom-pop" style={{ '--d': s(p.d) } as Vars}>
                      <rect className="nug-kom-chip" x={p.dx - C.w / 2} y={Y.chip} width={C.w} height={C.h} rx={C.h / 2} />
                      <circle className={p.minority ? 'nug-kom-seat nug-kom-min' : 'nug-kom-seat'} cx={p.dx} cy={Y.chip + C.h / 2} r={C.dot} />
                    </g>
                  )),
                  'chips',
                )}
              </Fragment>
            ))}
            {schema.columns.map((c) =>
              at(
                c.x,
                <>
                  <ellipse className="nug-kom-table nug-kom-fade" cx={0} cy={Y.table} rx={c.table.rx} ry={c.table.ry} style={{ '--d': s(schema.t.table) } as Vars} />
                  <g className="nug-kom-lock nug-kom-pop" style={{ '--d': s(schema.t.lock) } as Vars}>
                    <path className="nug-kom-shackle" d={`M-3.6 ${Y.table - 1.5}v-2.6a3.6 3.6 0 0 1 7.2 0v2.6`} />
                    <rect x={-5.5} y={Y.table - 1.8} width={11} height={8.4} rx={1.8} />
                  </g>
                  {c.table.seats.map((p, i) => (
                    <circle
                      key={i}
                      className={p.minority ? 'nug-kom-seat nug-kom-min nug-kom-fly nug-kom-split' : 'nug-kom-seat nug-kom-fly'}
                      cx={p.x.toFixed(1)}
                      cy={p.y.toFixed(1)}
                      r={schema.dotR}
                      style={{ '--dx': `${p.dx.toFixed(1)}px`, '--dy': `${p.dy.toFixed(1)}px`, '--d': s(p.d), ...(p.minority ? { '--t': s(p.t) } : {}) } as Vars}
                    />
                  ))}
                </>,
                `t${c.council}`,
              ),
            )}
          </svg>
          {schema.columns.map((c) => (
            <span key={c.council} className="nug-kom-l nug-kom-fade" style={{ left: pc(c.x), top: `${Y.label}px`, '--d': s(schema.t.label) } as Vars}>
              <span>{t.commission}</span>
              <span className="nug-kom-sub">{t.confidential}</span>
            </span>
          ))}
        </div>
        <div className="nug-kom-key" aria-hidden="true">
          <span className="nug-kom-k">
            {keyIcon(false)}
            <span>{t.majority}</span>
          </span>
          <span className="nug-kom-k">
            {keyIcon(true)}
            <span>{t.minority}</span>
          </span>
        </div>
      </div>
      <p className="nug-note">
        {t.note} {seatsNote}
      </p>
    </>
  )
}

// --- Was ist eine Session? Zeitstreifen über zwölf Monate aus dem Rats-Index (Entwurf N4) ---------
// Bühne mit fester Höhe, x in Prozent, alles HTML. Jede Session als Balken in echter Dauer (mindestens
// 5 px), Sondersession niedriger, die gezeigte lila mit Stift und Namen, die längste Pause einmal mit
// Klammer. Monatsinitialen und Zeitraum mit Intl in UTC. Keine Fraktionsfarben.

type IndexSession = ScopeIndex['legislatures'][number]['sessions'][number]
// Sessionen eines Rats oder beider Räte vereint (mergeSessions); councils nur im zweiten Fall
type StripSession = IndexSession | MergedSession<IndexSession>
export type NuggetScope = 'NR' | 'SR' | 'both'
const share = (v: number) => `${(v * 100).toFixed(3)}%`

interface SessionProps {
  sessions: readonly StripSession[] // alle Sessionen, über alle Legislaturen
  shownId: string // gezeigte Session
  council: NuggetScope
}

export function SessionFigure({ sessions, shownId, council }: SessionProps) {
  const { lang, m } = useI18n()
  const strip = useMemo(() => sessionStrip(shownId, sessions), [shownId, sessions])
  if (!strip) return null
  const t = m.nugget.session
  const narrow = new Intl.DateTimeFormat(m.locale, { month: 'narrow', timeZone: 'UTC' })
  const lastMonth = strip.months.at(-1)?.t ?? strip.w0
  const range = new Intl.DateTimeFormat(m.locale, { month: 'long', year: 'numeric', timeZone: 'UTC' }).formatRange(strip.w0, lastMonth)
  const title = (s: IndexSession) => sessionTitle(s, lang, m)
  const shown = strip.shown
  const box = (b: { x0: number; x1: number }) => ({ '--x': share(b.x0), '--w': share(b.x1 - b.x0) })
  const anySpecial = strip.bars.some((b) => b.special)
  const only = council === 'both' ? onlyCouncil(strip.bars.map((b) => b.session)) : null
  return (
    <>
      <div className="nug-art nug-ses" role="img" aria-label={t.figure(listJoin(strip.bars.map((b) => title(b.session)), m), title(shown.session), anySpecial, council === 'both', only && m.council[only])}>
        <div className="nug-ses-stage" aria-hidden="true">
          <span className="nug-ses-band" />
          {strip.months.slice(1).map((mo) => (
            <span key={`t${mo.t}`} className="nug-ses-tick" style={{ '--x': share(mo.x) } as Vars} />
          ))}
          {strip.months.map((mo) => (
            <span key={`m${mo.t}`} className="nug-ses-m" style={{ '--x': share(mo.x), '--w': share(mo.w) } as Vars}>
              {narrow.format(mo.t)}
            </span>
          ))}
          {strip.bars.map((b) => (
            <span
              key={b.session.id}
              className={`nug-ses-bar${b.special ? ' is-special' : ''}${b.shown ? ' is-shown' : ''}`}
              style={{ ...box(b), '--d': s(b.d), '--dur': s(b.dur) } as Vars}
            />
          ))}
          <span className="nug-ses-pin" style={{ ...box(shown), '--d': s(strip.tName) } as Vars} />
          <span className="nug-ses-name" style={{ '--p': share((shown.x0 + shown.x1) / 2), '--d': s(strip.tName) } as Vars}>
            {title(shown.session)}
          </span>
          {strip.gap && (
            <>
              <span className="nug-ses-gap" style={{ ...box(strip.gap), '--d': s(strip.tGap) } as Vars} />
              <span className="nug-ses-gapl" style={{ '--p': share((strip.gap.x0 + strip.gap.x1) / 2), '--d': s(strip.tGap) } as Vars}>
                {t.prepare}
              </span>
            </>
          )}
        </div>
      </div>
      <SessionKey ordinary={t.ordinary} special={anySpecial ? (only ? t.specialOnly[only] : t.special) : null} />
      <p className="nug-note">{t.note[council](range)}</p>
    </>
  )
}

// Schlüssel: hoher Balken = ordentliche Session, niedriger = Sondersession, gestrichelt = noch offen (N7).
// Nur Einträge für Formen, die im Bild stehen.
function SessionKey({ ordinary, special, open }: { ordinary: string | null; special: string | null; open?: string | null }) {
  return (
    <ul className="nug-key nug-ses-key">
      {ordinary && (
        <li>
          <span className="nug-ses-k" aria-hidden="true" />
          {ordinary}
        </li>
      )}
      {special && (
        <li>
          <span className="nug-ses-k is-special" aria-hidden="true" />
          {special}
        </li>
      )}
      {open && (
        <li>
          <span className="nug-ses-k is-open" aria-hidden="true" />
          {open}
        </li>
      )}
    </ul>
  )
}

// --- Stimmt eine Fraktion immer gleich? Schema einer erfundenen Fraktion (Entwurf N6) -------------
// Dieselben zwölf Punkte in drei Abstimmungen, Ja gefüllt, Nein hohl wie «Mehr Ja als Nein». Keine
// Fraktionsfarbe, keine echte Fraktion; Wörter wie die Geschlossenheit darüber (m.cohesion).

const UNI = uniSchema()

export function GeschlossenFigure() {
  const { m } = useI18n()
  const t = m.nugget.geschlossen
  const [, dev, split] = UNI.fields
  const dot = (no: boolean) => (
    <svg className="nug-dot" viewBox="0 0 10 10" width="10" height="10" aria-hidden="true">
      <circle className={no ? 'nug-uni-no' : 'nug-uni-yes'} cx="5" cy="5" r={no ? 3.9 : 4.5} />
    </svg>
  )
  return (
    <>
      <div className="nug-art nug-uni" role="img" aria-label={t.figure(UNI.members, dev.no, split.no)}>
        <p className="nug-uni-head" aria-hidden="true">
          {t.head}
        </p>
        <div className="nug-uni-fields" aria-hidden="true">
          {UNI.fields.map((f) => (
            <div key={f.key} className="nug-uni-field">
              <svg className="nug-uni-dots" width={UNI.W} height={UNI.H} viewBox={`0 0 ${UNI.W} ${UNI.H}`}>
                {f.dots.map((d) => (
                  <circle key={`b${d.x}-${d.y}`} className="nug-uni-base" cx={d.x} cy={d.y} r={2} />
                ))}
                {f.dots.map((d) => (
                  <circle
                    key={`v${d.x}-${d.y}`}
                    className={`nug-uni-v ${d.no ? 'nug-uni-no' : 'nug-uni-yes'}`}
                    cx={d.x}
                    cy={d.y}
                    r={d.no ? 3.9 : 4.5}
                    style={{ '--d': s(d.d) } as Vars}
                  />
                ))}
              </svg>
              <span className="nug-uni-cap">{m.cohesion[f.key]}</span>
            </div>
          ))}
        </div>
      </div>
      <ul className="nug-key nug-uni-key">
        <li>
          {dot(false)}
          {m.nugget.mehrheit.yes}
        </li>
        <li>
          {dot(true)}
          {m.nugget.mehrheit.no}
        </li>
      </ul>
      <p className="nug-note">{t.note}</p>
    </>
  )
}

// --- Was ist eine Legislatur? Zeitachse von Wahl zu Wahl aus dem Rats-Index (Entwurf N7) ----------
// Achse vom Beginn der Legislatur bis TERM_YEARS Jahre danach (lib/nuggets.ts), jede ausgewertete
// Session als Kästchen, die zuletzt ausgewertete lila mit Marke (vorläufig benannt), danach gestrichelt
// bis zur nächsten Wahl, ohne künftige Sessionen. Ohne ausgewertete Session ganze Achse gestrichelt,
// keine Marke. Abgeschlossene Legislatur: Achse durchgezogen bis zur nächsten Wahl, keine Marke.

interface LegislaturProps {
  number: number
  from: string // Beginn der Legislatur (Index)
  sessions: readonly StripSession[] // ausgewertete Sessionen dieser Legislatur
  council: NuggetScope
  final: boolean // Legislatur abgeschlossen (status des Index)
}

// Lage eines Kästchens; --gap begrenzt die Mindestbreite bis zum nächsten Kästchen (LEG_BOX, styles.css)
const boxVars = (b: { x0: number; x1: number; gap: number | null }) => ({
  '--x': share(b.x0),
  '--w': share(b.x1 - b.x0),
  ...(b.gap != null && { '--gap': share(b.gap) }),
})

function Urn({ next, d }: { next?: boolean; d?: number }) {
  return (
    <svg
      className={`nug-leg-urn ${next ? 'is-next' : 'is-start'}`}
      width="16"
      height="14"
      viewBox="0 0 16 14"
      style={d != null ? ({ '--d': s(d) } as Vars) : undefined}
    >
      <rect className="nug-leg-paper" x="5.5" y="0.75" width="5" height="6.5" rx="0.8" />
      <rect className="nug-leg-box-i" x="1" y="5.25" width="14" height="8" rx="1.6" />
      <path className="nug-leg-slot" d="M4.5 5.25h7" />
    </svg>
  )
}

export function LegislaturFigure({ number, from, sessions, council, final }: LegislaturProps) {
  const { lang, m } = useI18n()
  const ax = useMemo(() => legislatureAxis(from, sessions, final), [from, sessions, final])
  if (!ax) return null
  const t = m.nugget.legislatur
  const both = council === 'both'
  const only = both ? onlyCouncil(ax.boxes.map((b) => b.session)) : null
  const latest = ax.latest
  const latestName = latest ? m.group.sessionLabel(sessionTitle(latest.session, lang, m), latest.session.status === 'provisional') : ''
  const nSpecial = ax.boxes.filter((b) => b.special).length
  const alt = ax.final
    ? t.figureFinal(number, ax.electionYear, ax.nextElectionYear, ax.boxes.length, nSpecial, both)
    : latest
      ? t.figure(number, ax.electionYear, ax.nextElectionYear, ax.boxes.length, nSpecial, latestName, both)
      : t.figureEmpty(number, ax.electionYear, ax.nextElectionYear, both)
  return (
    <>
      <div className="nug-art nug-leg" role="img" aria-label={alt}>
        <div className={`nug-leg-stage${ax.final ? ' is-final' : ''}`} aria-hidden="true">
          <span className="nug-leg-end is-start">{t.election}</span>
          <span className="nug-leg-end is-next">{t.nextElection}</span>
          <span className="nug-leg-pole is-start" />
          <span className="nug-leg-pole is-next" style={{ '--d': s(ax.tUrn) } as Vars} />
          <Urn />
          <Urn next d={ax.tUrn} />
          {ax.years.map((y) => (
            <Fragment key={y.year}>
              {y.tick != null && <span className="nug-leg-tick" style={{ '--x': share(y.tick) } as Vars} />}
              {y.label && (
                <span className="nug-leg-year" style={{ '--x': share(y.mid) } as Vars}>
                  {y.year}
                </span>
              )}
            </Fragment>
          ))}
          {ax.xAxis > 0 && <span className="nug-leg-axis" style={{ '--w': share(ax.xAxis), '--d': s(LEG_T.axis), '--dur': s(LEG_T.axisDur) } as Vars} />}
          {!ax.final && <span className="nug-leg-open" style={{ '--x': share(ax.xEnd), '--d': s(ax.tOpen), '--dur': s(LEG_T.openDur) } as Vars} />}
          {ax.boxes.map((b) => (
            <span
              key={b.session.id}
              className={`nug-leg-box${b.special ? ' is-special' : ''}${b === latest ? ' is-latest' : ''}`}
              style={{ ...boxVars(b), '--d': s(b.d) } as Vars}
            />
          ))}
          {latest && (
            <>
              <span className={`nug-leg-pin${latest.special ? ' is-special' : ''}`} style={{ ...boxVars(latest), '--d': s(ax.tLabel) } as Vars} />
              <span className="nug-leg-latest" style={{ '--p': share((latest.x0 + latest.x1) / 2), '--d': s(ax.tLabel) } as Vars}>
                <span className="nug-leg-latest-l">{t.latest}</span>
                <span className="nug-leg-latest-t">{latestName}</span>
              </span>
            </>
          )}
        </div>
      </div>
      <SessionKey
        ordinary={ax.boxes.length ? m.nugget.session.ordinary : null}
        special={nSpecial ? (only ? m.nugget.session.specialOnly[only] : m.nugget.session.special) : null}
        open={ax.final ? null : t.open}
      />
      <p className="nug-note">{t.note(both ? t.both : m.council[council], ax.final)}</p>
    </>
  )
}
