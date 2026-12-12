import type { BusinessAcross, BusinessStation, CouncilKey } from '../data/types'

// Geschäftsseite (Tafeln IAGeschaeft und IAGeschaeftMobil, 11.12.2026): reine Helfer für den Weg
// durch die Räte, ohne React, damit scripts/businessView.test.mjs sie prüfen kann. Gezählt wird
// nichts: Stationen, Abstimmungen und Ergebnisse kommen unverändert aus der Schale
// businesses/<k>.json. Sortiert wird nur für die Anzeige (Abstimmungen nach Zeit).

export type StationVote = BusinessStation['votes'][number]

export interface JourneyStation {
  station: BusinessStation
  lane: CouncilKey
  votes: StationVote[] // nach Zeit
  finals: StationVote[] // Schlussabstimmungen der Station, nach Zeit
  firstDay: string | null // Tag der ersten und letzten Abstimmung (JJJJ-MM-TT)
  lastDay: string | null
  prev: CouncilKey | null // Spur der vorherigen Station (Linie kommt von dort)
  next: CouncilKey | null // Spur der nächsten Station (Linie geht dorthin)
}

const byTime = (a: StationVote, b: StationVote) => a.start.localeCompare(b.start) || a.id.localeCompare(b.id)

// Stationen in der Folge des Exports (nach Beginn, NR vor SR), mit den Spuren davor und danach
export function journeyOf(item: Pick<BusinessAcross, 'stations'>): JourneyStation[] {
  const list = item.stations
  return list.map((station, i) => {
    const votes = [...station.votes].sort(byTime)
    const days = votes.map((v) => v.start.slice(0, 10))
    return {
      station,
      lane: station.council,
      votes,
      finals: votes.filter((v) => v.voteType === 'final'),
      firstDay: days[0] ?? null,
      lastDay: days.at(-1) ?? null,
      prev: list[i - 1]?.council ?? null,
      next: list[i + 1]?.council ?? null,
    }
  })
}

// Waagrecht nur, wenn jede Station eine Spalte von mindestens minColumn Pixeln bekommt (Desktop,
// Tafel IAGeschaeft); sonst senkrecht wie am Handy (Tafel IAGeschaeftMobil).
export function horizontalFits(width: number, stations: number, labelColumn: number, minColumn: number): boolean {
  if (stations < 1 || width <= 0) return false
  return (width - labelColumn) / stations >= minColumn
}

// Spurwechsel als S-Kurve zwischen zwei Stationsmitten, geteilt an der Spaltengrenze, damit jede
// Spalte ihre Hälfte selbst zeichnet. Koordinaten in einer Halbspalte von 0 bis 100 (x) und in Pixeln
// (y): out = rechte Hälfte der Station davor, in = linke Hälfte der Station danach. Beide Hälften
// sind die Teile derselben kubischen Kurve (de Casteljau bei t = 0.5), der Übergang ist glatt.
export function splitCurve(fromY: number, toY: number): { out: string; in: string } {
  const mid = (fromY + toY) / 2
  const q1 = (3 * fromY + toY) / 4
  const q2 = (fromY + 3 * toY) / 4
  const f = (n: number) => String(Math.round(n * 100) / 100)
  return {
    out: `M0 ${f(fromY)}C50 ${f(fromY)} 75 ${f(q1)} 100 ${f(mid)}`,
    in: `M0 ${f(mid)}C25 ${f(q2)} 50 ${f(toY)} 100 ${f(toY)}`,
  }
}
