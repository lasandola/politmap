import type { Group, VoteSummary } from '../data/types'
import { groupColor } from './groups'
import { winningChoice } from './votes'

// excluded: fraktionslos oder Fraktion unter der Mindestgrösse. Ohne Stimmzustand, damit sich
// das Stimmverhalten einzelner Ratsmitglieder nicht ablesen lässt (CLAUDE.md, Supervision V1).
export type SeatState = 'top' | 'bottom' | 'abstain' | 'absent' | 'excluded' | 'president'

export interface Seat {
  key: string
  group: string | null // null: Präsidium
  color: string
  state: SeatState
}

export interface Point {
  x: number
  y: number
}

export const ROW_ORDER: SeatState[] = ['top', 'bottom', 'abstain', 'absent', 'excluded', 'president']

// Sitze einer Abstimmung: Fraktionen in der festen Folge, dann Übrige (fraktionslos, kleine
// Fraktionen, nur als Anzahl), dann das Präsidium. Innerhalb der Fraktion: Mehrheit, Enthaltung, Minderheit, ohne Stimme.
export function seatsOf(vote: VoteSummary, groups: Group[]) {
  const win = winningChoice(vote)
  const topChoice = win ?? 'yes'
  const bottomChoice = topChoice === 'yes' ? 'no' : 'yes'
  const seats: Seat[] = []
  const push = (group: string, color: string, counts: { yes: number; no: number; abstain: number; absent: number }) => {
    const add = (n: number, state: SeatState) => {
      for (let i = 0; i < n; i++) seats.push({ key: `${group}-${state}-${i}`, group, color, state })
    }
    add(counts[topChoice], 'top')
    add(counts.abstain, 'abstain')
    add(counts[bottomChoice], 'bottom')
    add(counts.absent, 'absent')
  }
  const sum = { yes: 0, no: 0, abstain: 0, absent: 0 }
  for (const g of groups) {
    const vg = vote.groups.find((x) => x.group === g.code)
    if (!vg) continue
    push(g.code, groupColor(g.code), vg)
    sum.yes += vg.yes
    sum.no += vg.no
    sum.abstain += vg.abstain
    sum.absent += vg.absent
  }
  const rest = excludedSeats(vote)
  for (let i = 0; i < rest; i++) seats.push({ key: `other-${i}`, group: 'other', color: 'var(--g-other)', state: 'excluded' })
  for (let i = 0; i < vote.result.president; i++) seats.push({ key: `president-${i}`, group: null, color: 'var(--one)', state: 'president' })
  return { seats, win, rest }
}

// Anzahl Sitze ausserhalb der ausgewerteten Fraktionen (ohne Präsidium). Nur die Summe,
// nie aufgeteilt nach Ja, Nein, Enthaltung oder ohne Stimme.
export function excludedSeats(vote: VoteSummary): number {
  const r = vote.result
  const inGroups = vote.groups.reduce((a, g) => a + g.yes + g.no + g.abstain + g.absent, 0)
  return Math.max(0, r.yes + r.no + r.abstain + r.absent - inGroups)
}

// Halbrund-Geometrie liegt in arc.ts (ohne Laufzeit-Abhängigkeiten, auch in den Node-Tests nutzbar)
export { arcPoints } from './arc'
