import { inDisplayOrder } from '../lib/compat'
import type { AggregateHead, ScopeIndex, SessionHead, SessionIndex, SessionReport } from './types'

const base = `${import.meta.env.BASE_URL}data/sessions`

// Offene Datenanfragen (mit dem Lesen der Antwort). main.tsx wartet, bis keine mehr offen ist, bevor
// es vorgerenderten Inhalt gegen die App tauscht (Vorrendern, Audit Performance 7.12.2026).
let pending = 0
export const pendingLoads = () => pending

async function request(url: string): Promise<Response> {
  pending++
  try {
    const res = await fetch(url)
    // Antwort vollständig lesen, solange sie als offen zählt; danach liest json() aus dem Puffer
    const body = await res.arrayBuffer()
    return new Response(body, { status: res.status, statusText: res.statusText, headers: res.headers })
  } finally {
    pending--
  }
}

export async function loadIndex(): Promise<SessionIndex> {
  const res = await request(`${base}/index.json`)
  if (!res.ok) throw new Error(`Index nicht ladbar: ${res.status}`)
  return res.json()
}

export async function loadSession(id: string): Promise<SessionReport> {
  const res = await request(`${base}/${id}.json`)
  if (!res.ok) throw new Error(`Session ${id} nicht ladbar: ${res.status}`)
  return inDisplayOrder(await res.json())
}

// Kopfdatei <id>.head.json (Bericht ohne votes und businesses), ein Bruchteil der vollen Datei. Ältere
// Releases haben keine: dann die volle Datei. Der Server antwortet für fehlende Daten mit 404, der
// Entwicklungsserver mit index.html, darum zählt nur eine JSON-Antwort.
async function fetchHead(id: string): Promise<unknown> {
  const head = await request(`${base}/${id}.head.json`)
  if (head.ok && head.headers.get('content-type')?.includes('json')) return head.json()
  const res = await request(`${base}/${id}.json`)
  if (!res.ok) throw new Error(`${id} nicht ladbar: ${res.status}`)
  return res.json()
}

// Kopf einer Session: Startseite (Sitze, Sätze, Kennzahlen) und Fuss der Begleitseiten, einmal pro ID
const sessionHeads = new Map<string, Promise<SessionHead>>()

export function loadSessionHead(id: string): Promise<SessionHead> {
  let p = sessionHeads.get(id)
  if (!p) {
    p = fetchHead(id).then((data) => inDisplayOrder(data as SessionHead))
    p.catch(() => sessionHeads.delete(id))
    sessionHeads.set(id, p)
  }
  return p
}

// Auswertung einer ganzen Legislatur (z. B. nr-leg52) für die Seiten der Legislatur und der Fraktionen:
// nur der Kopf, die Abstimmungen braucht dort keine Ansicht. Einmal pro ID.
const aggregates = new Map<string, Promise<AggregateHead>>()

export function loadAggregate(id: string): Promise<AggregateHead> {
  let p = aggregates.get(id)
  if (!p) {
    p = fetchHead(id).then((data) => inDisplayOrder(data as AggregateHead))
    p.catch(() => aggregates.delete(id))
    aggregates.set(id, p)
  }
  return p
}

// Index pro Rat für den Auswahlbereich und die Startseite. Fehlt er (Rat noch nicht ausgewertet),
// gibt es null. Einmal pro Rat geladen, auch wenn mehrere Teile der Seite ihn brauchen.
const councilIndexes = new Map<'nr' | 'sr', Promise<ScopeIndex | null>>()

export function loadCouncilIndex(council: 'nr' | 'sr'): Promise<ScopeIndex | null> {
  let p = councilIndexes.get(council)
  if (!p) {
    p = fetchCouncilIndex(council)
    // Bei Fehlern nicht zwischenspeichern, damit ein neuer Versuch möglich bleibt
    p.catch(() => councilIndexes.delete(council))
    councilIndexes.set(council, p)
  }
  return p
}

async function fetchCouncilIndex(council: 'nr' | 'sr'): Promise<ScopeIndex | null> {
  const res = await request(`${base}/index-${council}.json`)
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`Index ${council} nicht ladbar: ${res.status}`)
  // Ohne Datei liefert der Entwicklungsserver index.html statt 404
  if (!res.headers.get('content-type')?.includes('json')) return null
  return res.json()
}
