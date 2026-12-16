import { createContext } from 'react'

// Ziel der Kapsel Datenstand: die Statusleiste unter dem Kopf (App.tsx, .stand-bar; layout/StandCapsule.tsx)
export const StandSlotContext = createContext<HTMLElement | null>(null)
