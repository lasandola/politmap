import type { ReportHead, SessionReport } from '../data/types'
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

// Session-Stories (stories-<id>.json, Regeln 0.14.0): Prüfung und Darstellungsfolge in lib/stories.ts.
// Ohne Datei (ältere Exporte) liefert das Laden null; Startseite und Session-Seite zeigen dann keine Stories.
export { storiesOf } from './stories.ts'

// Suchindex pro Sprache (search-<lang>.json): Prüfung der Spalten in lib/search.ts. Ohne Datei oder
// mit anderen Spalten liefert das Laden null; die Suche meldet dann, dass sie nicht bereit ist.
export { searchIndexOf } from './search.ts'

// Seite der Mehrheit im Rats-Index (legislatures[].majoritySide, Regeln 0.13.0): Prüfung in lib/hub.ts
// (ohne Laufzeit-Abhängigkeiten, für die Node-Tests). Fehlt das Feld (ältere Exporte), null; die
// Startseite zeigt dann nur den Rat mit Feld, ohne beide den Abschnitt nicht.
export { majoritySideOf } from './hub.ts'

// KI-Texte von der unabhängigen Prüfung zurückgehalten (config/texts.yaml 0.20.0, docs/texte.md):
// businesses[].texts.checks.withheldByChecks und businesses[].textsWithheldByChecks sind optional.
// Eine Textart darunter ist gesperrt wie jede unter checks.withheld (lib/aiTexts.ts, withheldKinds);
// mit textsWithheldByChecks fehlt texts, die Seite zeigt dann keinen KI-Text, wie ohne Text. Kein
// eigener Hinweis, keine Codes auf der Seite. Ältere Exporte ohne die Felder laufen wie bisher.
export { withheldKinds } from './aiTexts.ts'

// Kurzbeschriebe zu Vorlagen (businesses[<id>].vorlagen, config/texts.yaml 0.23.0, Schema 1.14.0):
// Prüfung in lib/vorlagen.ts. Ältere Exporte ohne Feld oder mit anderer Form ergeben null; die
// Geschäftsseite zeigt dann die Abstimmungen pro Station wie bisher, die Abstimmung keine Einordnung.
export { vorlagenOf } from './vorlagen.ts'

// Stand heute je Vorlage (stand in businesses/<k>.json, stand-<id>.json, Regeln 0.18.0): Prüfung in lib/stand.ts.
// Fehlen Feld oder Datei, sind es keine Einträge bzw. null; die Seiten bleiben dann wie ohne Stand. Unbekannte
// Zustände und Gründe fallen weg.
export { standEntries, standFileOf } from './stand.ts'
