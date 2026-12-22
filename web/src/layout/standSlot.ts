import { createContext } from 'react'
import type { StandHead } from '../lib/dataStatus'

// Ziel der Kapsel Datenstand: die Statusleiste im klebenden Kopf (layout/Header.tsx, .stand-bar;
// layout/StandCapsule.tsx), Wert aus App.tsx
export const StandSlotContext = createContext<HTMLElement | null>(null)

// Zuletzt gezeigter Stand: Solange die nächste Seite lädt, bleibt die Kapsel damit stehen (layout/PageWait.tsx)
let shown: StandHead[] = []
export function rememberStand(heads: StandHead[]) {
  shown = heads
}
export function lastStand(): StandHead[] {
  return shown
}
