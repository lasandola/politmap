import { createContext } from 'react'

// Ziele für Seitenlinks im Text: [Daten](@data). App setzt sie (Sprache, neuste Bilanz).
export type PageLinks = Record<string, string>
export const PageLinksContext = createContext<PageLinks>({})
