// Datenstand der Kapsel im Kopf (layout/StandCapsule.tsx, Entscheid 16.12.2026): ein einziger Wert für
// alle beteiligten Räte, nie getrennt nach Nationalrat und Ständerat. Die genaue Angabe je Rat steht nur
// auf der Seite Daten. Reine Auswahl ohne React und ohne i18n, geprüft in scripts/standPoint.test.mjs.

export interface StandInput {
  status: 'provisional' | 'final'
  sittingDays?: string[]
  lastSittingDay?: string
  lastVoteAt?: string | null // Beginn der letzten Abstimmung, Zürcher Zeit mit Offset (ab Regeln 0.16.0)
  end?: string
}

// Tag (JJJJ-MM-TT, Zürcher Kalendertag) und Uhrzeit (hh:mm) oder null; Jahr nur bei abgeschlossenen
export interface StandPoint {
  day: string
  time: string | null
  withYear: boolean
}

// lastVoteAt trägt die Zürcher Ortszeit mit Offset: Tag und Uhrzeit stehen direkt im Text
const ISO_LOCAL = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/

// Vorläufig, sobald ein Rat vorläufig ist: das jüngste lastVoteAt der vorläufigen Räte (Tag und Zeit),
// ohne lastVoteAt (ältere Exporte) der letzte Sitzungstag ohne Zeit. Abgeschlossen: der späteste letzte
// Sitzungstag (ohne Sitzungstage das Ende), mit Jahr, ohne Zeit.
export function standPoint(heads: StandInput[]): { provisional: boolean; point: StandPoint | null } {
  const provisional = heads.some((h) => h.status === 'provisional')
  const points = heads.flatMap((h): { day: string; time: string | null }[] => {
    if (provisional) {
      if (h.status !== 'provisional') return []
      const at = h.lastVoteAt ? ISO_LOCAL.exec(h.lastVoteAt) : null
      if (at) return [{ day: at[1], time: at[2] }]
      const days = h.sittingDays ?? []
      const day = h.lastSittingDay ?? days.at(-1)
      return days.length && day ? [{ day, time: null }] : []
    }
    const day = h.lastSittingDay ?? h.sittingDays?.at(-1) ?? h.end
    return day ? [{ day, time: null }] : []
  })
  // Jüngster Wert: Tag, dann Zeit (ohne Zeit vor jeder Zeit am selben Tag)
  const key = (p: { day: string; time: string | null }) => `${p.day}T${p.time ?? ''}`
  const last = points.reduce<(typeof points)[number] | null>((a, p) => (!a || key(p) > key(a) ? p : a), null)
  return { provisional, point: last ? { ...last, withYear: !provisional } : null }
}

// «heute» oder «gestern» relativ zum Zürcher Kalendertag today (JJJJ-MM-TT), sonst null
export function relativeDay(day: string, today: string): 'today' | 'yesterday' | null {
  if (day === today) return 'today'
  const [y, mo, d] = today.split('-').map(Number)
  const prev = new Date(Date.UTC(y, mo - 1, d - 1)).toISOString().slice(0, 10)
  return day === prev ? 'yesterday' : null
}
