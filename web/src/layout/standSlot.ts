import { createContext } from 'react'

// Ziel der Kapsel Datenstand: die Statusleiste im klebenden Kopf (layout/Header.tsx, .stand-bar;
// layout/StandCapsule.tsx), Wert aus App.tsx
export const StandSlotContext = createContext<HTMLElement | null>(null)
