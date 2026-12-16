// Sessionwechsel aus der Zeitleiste (B10, viz/Timeline.tsx): Die neue Seite baut ihre Zeitleiste neu
// auf. Damit der Rahmen von der alten Session zur neuen gleitet, merkt sich der Klick Ziel, Feld und
// Fokus; die Auswahl in der Kopfzeile (layout/ScopePills.tsx) öffnet die Zeitleiste dann wieder.
// Nur im Speicher der Seite, gilt kurz und nur für die Zieladresse.

const HANDOFF_MS = 5000

export interface Handoff {
  path: string // Zieladresse
  legs: string // Legislaturen der Zeitleiste, damit die Felder dieselben sind
  slot: number | null // Feld der bisher gewählten Session
  focus: boolean // Fokus lag sichtbar auf dem Feld (Tastatur): auf der neuen Seite zurückgeben
}

let handoff: (Handoff & { at: number }) | null = null

export function giveHandoff(h: Handoff) {
  handoff = { ...h, at: performance.now() }
}

// Kommt die Seite gerade aus einem Klick in der Zeitleiste?
export function timelineReturning(): boolean {
  return !!handoff && handoff.path === location.pathname && performance.now() - handoff.at < HANDOFF_MS
}

// Einmal abholen, nur mit denselben Legislaturen
export function takeHandoff(legs: string): Handoff | null {
  const h = timelineReturning() && handoff?.legs === legs ? handoff : null
  handoff = null
  return h
}
