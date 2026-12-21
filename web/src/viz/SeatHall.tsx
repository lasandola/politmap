import { useMemo } from 'react'
import type { Group, GroupCode } from '../data/types'
import { groupColor } from '../lib/groups'
import { hallFit, hallSeats } from '../lib/hall'

interface Props {
  groups: readonly Pick<Group, 'code' | 'seats'>[] // in Darstellungsfolge
  total: number // Ratsgrösse (councilSeats.total)
  filled: readonly GroupCode[] // gefüllt: Mehrheit oder gewählte Fraktion
  label: string // Bildbeschreibung (role img)
  faint?: boolean // übrige blass umrandet (Fraktionsseite), sonst kräftig umrandet
}

const W = 400
const H = 214

// Halbrund ohne Bewegung: ein Punkt pro Sitz, gefüllt die Fraktionen in
// filled, umrandet die übrigen in ihrer Farbe, grau die Sitze ohne ausgewertete Fraktion. Lage aus
// lib/hall.ts (gleich wie Intro und Häppchen), Sitze aus dem Export. Nur auf weisser Fläche.
export function SeatHall({ groups, total, filled, label, faint = false }: Props) {
  const hall = useMemo(() => {
    const { R, cx, cy } = hallFit(total, W, H)
    return hallSeats(total, groups, R, cx, cy)
  }, [total, groups])
  if (!hall) return null
  const on = new Set(filled)
  const r = hall.r
  return (
    <svg className={`rd-hall${faint ? ' faint' : ''}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {hall.seats.map((s) =>
        s.code == null ? (
          <circle key={s.i} cx={s.x} cy={s.y} r={r * 0.7} className="rd-seat-rest" />
        ) : on.has(s.code) ? (
          <circle key={s.i} cx={s.x} cy={s.y} r={r} fill={groupColor(s.code)} />
        ) : (
          <circle key={s.i} cx={s.x} cy={s.y} r={r - 0.8} fill="none" stroke={groupColor(s.code)} strokeWidth={1.6} className="rd-seat-off" />
        ),
      )}
    </svg>
  )
}
