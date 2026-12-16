import type { CouncilKey, LegislatureBothSession } from '../data/types'

// Schlussabstimmungen eines Rats nach Muster, Session für Session (Legislatur beider Räte, Tafel
// DSLegislatur, 16.12.2026). Quelle: sessions[].finalVotes aus legislature-<n>.json, je Paar die letzte
// Schlussabstimmung des Rats (die massgebliche). slot = Stelle des Musters unter den gezeigten Mustern
// der Karte (Farbe pat-<slot+1>), null = grau (übrige Zusammensetzung, gefiltert oder kein gezeigtes
// Muster). Reihenfolge wie im Export. Reine Auswahl ohne React, geprüft in scripts/legFinals.test.mjs.

export interface FinalsRow {
  sessionId: number
  slots: (number | null)[]
}

type Session = Pick<LegislatureBothSession, 'sessionId' | 'councils' | 'opposed' | 'finalVotes'>

// null, wenn finalVotes fehlt (ältere Exporte): dann kein Block
export function finalsByPattern(sessions: Session[], council: CouncilKey, shown: { index: number }[]): FinalsRow[] | null {
  const own = sessions.filter((s) => s.councils.includes(council))
  if (!own.length || own.some((s) => !s.finalVotes || s.finalVotes.length !== s.opposed.length)) return null
  return own.map((s) => ({
    sessionId: s.sessionId,
    slots: (s.finalVotes ?? []).flatMap((pair) => {
      const last = pair[council]?.at(-1)
      if (!last) return []
      if (last.filtered || last.pattern == null) return [null]
      const j = shown.findIndex((it) => it.index === last.pattern)
      return [j >= 0 ? j : null]
    }),
  }))
}
