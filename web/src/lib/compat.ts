import type { Headline, ReportHead, SessionReport } from '../data/types'
import { displayOrderOf, sortForDisplay } from './groups'

// Ältere Exporte (vor den Bau-PRs 20, 24 und 28) haben einzelne Felder noch nicht, etwa wenn
// lokal ein Release von früher geladen ist. Die Seite blendet die betroffenen Abschnitte aus,
// statt abzustürzen, und nennt die fehlenden Felder einmal in der Konsole. Sie rechnet nichts
// nach: Was fehlt, kommt erst mit einem neuen Export.
export interface Available {
  unity: boolean // «Wie geschlossen» (V4)
  guide: boolean // geführter Einstieg (V6)
  calculator: boolean // Mehrheitsrechner (V8)
}

const REQUIRED = ['unity', 'exampleVote', 'councilSeats', 'groupCombinations'] as const
const warned = new Set<string>()

export function available(report: ReportHead): Available {
  const r = report as Partial<SessionReport>
  const missing = REQUIRED.filter((k) => r[k] === undefined)
  if (missing.length && !warned.has(report.id)) {
    warned.add(report.id)
    console.warn(
      `Export ${report.id} ist älter als das Frontend, es fehlen: ${missing.join(', ')}. ` +
        'Die betroffenen Abschnitte sind ausgeblendet; ein neuer Export bringt sie zurück.',
    )
  }
  return {
    unity: Array.isArray(r.unity) && r.unity.length > 0,
    guide: r.exampleVote != null && r.councilSeats != null,
    calculator: r.councilSeats != null && Array.isArray(r.groupCombinations),
  }
}

// Fraktionen eines Berichts beim Laden in die Darstellungsfolge bringen (displayOrder aus dem
// Export, bei älteren Exporten DISPLAY_ORDER). Danach übernehmen Muster, Sätze und Legenden die
// Folge von groups; Achse und Seiten im Export bleiben unverändert.
export function inDisplayOrder<T extends Pick<SessionReport, 'groups' | 'displayOrder'>>(report: T): T {
  return { ...report, groups: sortForDisplay(report.groups, displayOrderOf(report)) }
}

// Dateien beider Räte (session-<id>.json, legislature-<n>.json, businesses/<k>.json): Prüfung und Darstellungsfolge in
// lib/combined.ts (dort ohne Laufzeit-Abhängigkeiten, für die Node-Tests). Fehlt eine Datei, weil
// der Datenstand älter ist als `monitor combine`, liefert das Laden null und die Seite zeigt einen
// eigenen Zustand statt abzustürzen.
export { businessShardOf, legislatureBothOf, sessionBothOf } from './combined.ts'

// Suchindex pro Sprache (search-<lang>.json): Prüfung der Spalten in lib/search.ts. Ohne Datei oder
// mit anderen Spalten liefert das Laden null; die Suche meldet dann, dass sie nicht bereit ist.
export { searchIndexOf } from './search.ts'

// Anteil der zwei Muster der Schlagzeile (headline.coverage, Regeln 0.12.0). Exporte davor haben
// das Feld nicht: dann null, und die Seite nennt nur die Anzahlen je Muster (lib/hub.ts).
export function headlineCoverage(headline: Headline | null | undefined): { count: number; share: number | null } | null {
  const c = headline?.coverage
  if (!c || typeof c.count !== 'number') return null
  return { count: c.count, share: typeof c.share === 'number' ? c.share : null }
}
