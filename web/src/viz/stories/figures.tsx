import type { CSSProperties } from 'react'
import type { GroupCode } from '../../data/types'
import { arcPoints } from '../../lib/arc'
import { groupColor } from '../../lib/groups'
import type { ArcState } from '../../lib/stories'
import type { DiscSign, HallSeat, SeatMark } from './helpers'

// Bilder der Clips (Clip-Feed, 30.12.2026). React zeichnet, keine Chart-Bibliothek; Halbrund aus
// lib/arc.ts wie viz/Hemicycle.tsx. Alle SVG skalieren über viewBox mit der Bühne; Farben aus den
// Variablen der Fläche (--c-*, Fraktionen --g-* der hellen Stufe). Jedes Bild trägt role="img" und ein
// aria-label in Worten (vom Aufrufer) oder ist Schmuck neben Text, der dasselbe sagt (aria-hidden).
// Bewegung: Elemente einer Staffel tragen data-a und ihren Platz als --i, die Anzahl steht als --n am
// Elternteil; den Beginn rechnet der Stil aus den Phasen der Bühne (styles.css, lib/clips.ts). Ohne
// .is-playing zeigt jedes Bild das Endbild.

const place = (i: number) => ({ '--i': i }) as CSSProperties
const count = (n: number) => ({ '--n': Math.max(1, n) }) as CSSProperties

// Relativer Radius der innersten Reihe, wenn im hohlen Innern Ja : Nein steht
const HOLLOW = 0.5

interface HallProps {
  seats: HallSeat[] // im Bogen in Darstellungsfolge
  label?: string // ohne Namen ist das Bild Schmuck (der Text daneben sagt dasselbe)
  rows?: number // feste Zahl Reihen (Ständerat), sonst nach Sitzzahl
  hollow?: boolean // Platz im Innern für die Zahl
  className?: string
}

// Halbrund: Sitze im Bogen (Winkel von links nach rechts). Die Grundlinie ist die Unterkante des Bilds;
// Sitze ohne ausgewertete Fraktion und Präsidium stehen als Zeile darunter (Aufrufer), nie im Bogen.
export function StoryHall({ seats, label, rows, hollow = false, className }: HallProps) {
  const width = 320
  const R = width / 2 - 6
  const cx = width / 2
  const cy = 6 + R
  const { pts, pitch } = arcPoints(Math.max(seats.length, 1), R, cx, cy, rows, hollow ? HOLLOW : undefined)
  const r = Math.min(pitch * 0.42, 10)
  return (
    <svg className={`st-svg st-hall${className ? ` ${className}` : ''}`} viewBox={`0 0 ${width} ${(cy + r + 2).toFixed(1)}`} preserveAspectRatio="xMidYMax meet" {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })} focusable="false">
      <g className="st-seats" style={count(seats.length)}>
        {seats.map((s, i) => (
          <Seat key={i} i={i} mark={s.mark} code={s.code} x={pts[i].x} y={pts[i].y} r={r} />
        ))}
      </g>
    </svg>
  )
}

function Seat({ i, mark, code, x, y, r }: { i: number; mark: SeatMark; code: GroupCode | null; x: number; y: number; r: number }) {
  const color = code ? groupColor(code) : 'var(--c-seat)'
  const at = { cx: x.toFixed(1), cy: y.toFixed(1), 'data-a': 'seat', style: place(i) }
  switch (mark) {
    case 'ring':
      return <circle {...at} r={r - 0.75} fill="var(--c-bg)" stroke={color} strokeWidth={1.5} />
    case 'dash':
      return <circle {...at} r={r - 0.75} fill="none" stroke="var(--c-dash)" strokeWidth={1.2} strokeDasharray="2 2" />
    case 'pale':
      return <circle {...at} r={r} fill={color} fillOpacity={0.28} />
    case 'away':
      return <circle {...at} r={Math.max(1.4, r * 0.38)} fill="var(--c-away)" />
    default:
      return <circle {...at} r={r} fill={color} />
  }
}

// Zeichenerklärung als kleine Marke (Form der Stimme, ohne Fraktionsfarbe)
export function KeyMark({ mark }: { mark: 'fill' | 'ring' | 'pale' | 'away' | 'other' }) {
  return (
    <svg className="st-key-mark" viewBox="0 0 12 12" aria-hidden="true" focusable="false">
      {mark === 'fill' && <circle cx={6} cy={6} r={5} fill="var(--c-ink)" />}
      {mark === 'ring' && <circle cx={6} cy={6} r={4.25} fill="none" stroke="var(--c-ink)" strokeWidth={1.5} />}
      {mark === 'pale' && <circle cx={6} cy={6} r={5} fill="var(--c-ink)" fillOpacity={0.28} />}
      {mark === 'away' && <circle cx={6} cy={6} r={2} fill="var(--c-away)" />}
      {mark === 'other' && <circle cx={6} cy={6} r={5} fill="var(--g-other)" />}
    </svg>
  )
}

// Kästchenfeld: ein Kästchen je Abstimmung
export function StoryBoxes({ cells, cols, rows, label }: { cells: number[]; cols: number; rows: number; label: string }) {
  const step = 17
  return (
    <svg className="st-svg st-boxes" viewBox={`0 0 ${cols * step - 3} ${rows * step - 3}`} preserveAspectRatio="xMidYMin meet" role="img" aria-label={label} style={{ ...count(cells.length), '--cols': cols } as CSSProperties}>
      {cells.map((c, i) => (
        <rect key={c} x={(c % cols) * step} y={Math.floor(c / cols) * step} width={14} height={14} rx={1.5} className="st-box" data-a="seat" style={place(i)} />
      ))}
    </svg>
  )
}

// Zeichen eines Entscheids im Kreis, nie nur Farbe und nie die Wörter «Ja» und «Nein»: Haken
// (angenommen), Kreuz (abgelehnt), «=» (Räte einig), «≠» (noch nicht einig), Uhr (noch offen). Das Wort
// steht immer daneben als Text.
export function SignDisc({ sign }: { sign: DiscSign }) {
  return (
    <span className="st-disc" data-sign={sign} aria-hidden="true">
      <svg viewBox="0 0 16 16" focusable="false">
        {sign === 'yes' && <path d="M4.2 8.4l2.6 2.6 5-5.6" />}
        {sign === 'no' && <path d="M5 5l6 6M11 5l-6 6" />}
        {sign === 'agreed' && <path d="M4.4 6.3h7.2M4.4 9.7h7.2" />}
        {sign === 'difference' && <path d="M4.4 6.3h7.2M4.4 9.7h7.2M10.2 3.8l-4.4 8.4" />}
        {sign === 'pending' && (
          <>
            <circle cx={8} cy={8} r={4.6} />
            <path d="M8 5.4V8l1.8 1.2" />
          </>
        )}
      </svg>
    </span>
  )
}

// Kleines Halbrund als Zeichen eines Rats (Block «Wie es weitergeht»): drei Bögen, keine einzelnen
// Sitze, keine Fraktionsfarben. Zustand immer als Form plus Wort daneben (Aufrufer): entschieden und
// angenommen = Bögen durchgezogen mit Haken, abgelehnt = durchgezogen mit Kreuz, am Zug = gestrichelt mit
// Pfeil, abgestimmt = gestrichelt auf getönter Fläche mit Uhr, ohne Angabe = blass ohne Zeichen.
export function CouncilArc({ state }: { state: ArcState }) {
  const arcs = [14, 10, 6].map((r) => `M${16 - r} 17a${r} ${r} 0 0 1 ${2 * r} 0`)
  return (
    <svg className={`st-arc st-arc-${state}`} viewBox="0 0 32 20" aria-hidden="true" focusable="false">
      {state === 'voted' && <path className="st-arc-fill" d="M2 17a14 14 0 0 1 28 0z" />}
      {arcs.map((d) => (
        <path key={d} className="st-arc-line" d={d} />
      ))}
      {(state === 'done' || state === 'earlier' || state === 'yes') && <path className="st-arc-sign" d="M13.4 15.2l1.9 1.9 3.5-3.9" />}
      {state === 'no' && <path className="st-arc-sign" d="M13.9 12.8l4.2 4.2M18.1 12.8l-4.2 4.2" />}
      {state === 'next' && <path className="st-arc-sign" d="M12.6 15.4h6.4M16.6 13l2.4 2.4-2.4 2.4" />}
      {state === 'voted' && (
        <>
          <circle className="st-arc-sign" cx={16} cy={14.6} r={2.9} />
          <path className="st-arc-sign" d="M16 13v1.7l1.1 0.8" />
        </>
      )}
    </svg>
  )
}

// Kalenderfelder (Wochenstreifen im Auftakt der Woche, Sessionskalender): je Tag ein Feld, Sitzungstage
// gefüllt, übrige nur als Linie. Schmuck neben der Zahl der Sitzungstage; die Tage selbst nennt der Aufrufer
// als Text für Vorleser bzw. als aria-label des Kalenders.
export interface DayCell {
  day: string
  on: boolean
  label?: string // Wochentag kurz (nur Wochenstreifen)
}

export function DayCells({ cells, first = 0 }: { cells: DayCell[]; first?: number }) {
  // Platz in der Staffel: nur Sitzungstage zählen, in Zeitfolge
  const at = (i: number) => first + cells.slice(0, i).filter((c) => c.on).length
  return (
    <>
      {cells.map((c, i) => (
        <span key={c.day} className={`st-day${c.on ? ' on' : ''}`} {...(c.on ? { 'data-a': 'seat', style: place(at(i)) } : {})}>
          {c.label}
        </span>
      ))}
    </>
  )
}

// Abspielzeichen auf den Postern (Schmuck)
export function PlayGlyph() {
  return (
    <span className="st-play-glyph" aria-hidden="true">
      <svg viewBox="0 0 16 16" focusable="false">
        <path d="M5.5 3.5 12.5 8l-7 4.5Z" />
      </svg>
    </span>
  )
}

export function Chevron({ dir }: { dir: 'up' | 'down' | 'left' | 'right' }) {
  const d = { up: 'M3 10l5-5 5 5', down: 'M3 6l5 5 5-5', left: 'M10 3L5 8l5 5', right: 'M6 3l5 5-5 5' }[dir]
  return (
    <svg className="st-chev" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
      <path d={d} />
    </svg>
  )
}

export function CloseGlyph() {
  return (
    <svg className="st-chev" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
      <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
    </svg>
  )
}

export function CheckGlyph() {
  return (
    <svg className="st-chev st-check" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path d="M3 8.5l3.2 3.2L13 4.5" />
    </svg>
  )
}
