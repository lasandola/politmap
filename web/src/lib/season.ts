// Jahreszeit einer Session, ohne weitere Abhängigkeiten (Probe in scripts/season.test.mjs).

export type Season = 'spring' | 'summer' | 'autumn' | 'winter'

// sessionType der Schnittstelle: 1861003 Sondersession, 1861001 ordentliche Session
export const SESSION_TYPE_SPECIAL = '1861003'
export const SESSION_TYPE_ORDINARY = '1861001'

// Die Sessionsart entscheidet, ob eine Session eine Jahreszeit hat; der Monat nur, welche.
// Die Sommersession beginnt teils schon Ende Mai (2024: 27. Mai), die Sondersession liegt im
// April oder Mai. Ohne Sessionsart gilt der Mai darum nicht als Sommer.
export function seasonOf(s: { start: string; sessionType?: string | null }): Season | null {
  if (s.sessionType === SESSION_TYPE_SPECIAL) return null
  const ordinary = s.sessionType === SESSION_TYPE_ORDINARY
  const month = Number(s.start.slice(5, 7))
  if (month === 2 || month === 3) return 'spring'
  if (month === 6 || (ordinary && month === 5)) return 'summer'
  if (month === 9 || (ordinary && month === 8)) return 'autumn'
  if (month === 11 || month === 12) return 'winter'
  return null // Sondersession oder ausserordentliche Session
}
