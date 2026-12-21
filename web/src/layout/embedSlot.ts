import { createContext, useContext } from 'react'
import type { StandHead } from '../lib/dataStatus'
import type { EmbedPage } from '../lib/embed'

// Einbettung eines Abschnitts (?embed=<Anker>, layout/Embed.tsx): Anker aus der Adresse, gesetzt in App.tsx;
// null ausserhalb einer Einbettung
export const EmbedContext = createContext<string | null>(null)

export function useEmbed(): string | null {
  return useContext(EmbedContext)
}

// Gemeinsame Angaben eines Abschnitts für Teilen-Menü und Einbettung: Zeitraum und Rat bzw. beide Räte,
// Datenstand der Kapsel im Kopf (heads), Quelle und Abrufzeit wie in der Fusszeile (source: Name aus dem Export)
export interface ShareContext {
  page: EmbedPage
  period: string
  councils: string
  heads: StandHead[]
  source: { name: string; downloadedAt: string } | null
  note: 'session' | 'legislature' | 'vote' | 'latest'
}
