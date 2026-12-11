import { useI18n } from '..'
import type { Lang } from '../../data/types'
import de, { type PageMessages } from './de'
import fr from './fr'
import it from './it'

export type { PageMessages }

// Texte der Seiten Methode, Daten und Über uns, getrennt vom Katalog der Bilanz.
// Sprachen wie die Daten der Parlamentsdienste: Deutsch, Französisch, Italienisch
// (Rätoromanisch entfernt, 7.12.2026). Deutsch gilt, fr und it sind Entwürfe.
export const pageCatalogs: Record<Lang, PageMessages> = { de, fr, it }

export function usePages(): PageMessages {
  return pageCatalogs[useI18n().lang]
}
