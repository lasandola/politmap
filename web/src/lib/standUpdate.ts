import type { StandHead } from './dataStatus'

// Neue Daten während des Besuchs (Entscheid 17.12.2026; docs/ui.md, Kopf und Statusleiste): Die Website ist
// statisch, nach jedem Abruf liegen neue JSON-Dateien auf dem Server, die offene Seite weiss davon
// nichts. Solange sie sichtbar ist und vorläufige Daten zeigt, holt sie darum in festem Takt die
// Kopfdateien der gezeigten Sessionen (<id>.head.json, ein Bruchteil der vollen Datei, meist nur 304) und vergleicht
// sie mit dem gezeigten Stand. Ist eine neuer, zeigt die Kapsel Datenstand den Hinweis «Neue Daten».
// Kein Abfragen bei abgeschlossenen Daten, verstecktem Tab, im Vorrendern und in Einbettungen
// (lib/motion.ts, automated). Fehler bleiben still: Dann bleibt alles, wie es ist. Abfrage im Browser:
// lib/useStandUpdate.ts; hier nur die Regeln (Probe scripts/standUpdate.test.mjs).

// Takt der Abfrage: Neue Abstimmungen kommen an Sessionstagen im Takt der Prüfung (config/schedule.yaml,
// checks) und mit Prüfung und Upload verzögert; öfter zu fragen bringt nichts
export const POLL_MS = 5 * 60_000

export type Stamp = Pick<StandHead, 'lastVoteAt' | 'source'>

function time(iso: string | null | undefined): number | null {
  if (!iso) return null
  const t = Date.parse(iso)
  return Number.isFinite(t) ? t : null
}

// Ist die Kopfdatei vom Server neuer als der gezeigte Stand? Massgeblich ist die letzte Abstimmung
// (lastVoteAt): Ein Abruf ohne neue Abstimmungen ändert nur die Abrufzeit im Fuss und ist kein Hinweis
// wert. Fehlt lastVoteAt auf beiden Seiten (ältere Exporte), zählt die Abrufzeit.
export function isNewer(shown: Stamp, fresh: Stamp): boolean {
  const a = time(shown.lastVoteAt)
  const b = time(fresh.lastVoteAt)
  if (b != null) return a == null || b > a
  if (a != null) return false
  const da = time(shown.source?.downloadedAt)
  const db = time(fresh.source?.downloadedAt)
  return da != null && db != null && db > da
}

// Kopfdateien, die abgefragt werden: nur vorläufige Stände mit bekannter Session (id)
export function pollTargets(heads: StandHead[]): StandHead[] {
  const seen = new Set<string>()
  return heads.filter((h) => {
    if (h.status !== 'provisional' || !h.id || seen.has(h.id)) return false
    seen.add(h.id)
    return true
  })
}

