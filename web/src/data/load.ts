import { inDisplayOrder, legislatureBothOf, searchIndexOf, sessionBothOf, standFileOf, storiesOf } from '../lib/compat'
import { loadBusinessAcross } from '../lib/combined'
import type { AggregateHead, BusinessAcross, Lang, LegislatureBoth, ScopeIndex, SearchIndex, SessionBoth, SessionHead, SessionIndex, SessionReport, StandFile, Stories } from './types'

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

// Kopfdatei frisch vom Server für den Hinweis auf neue Daten (lib/useStandUpdate.ts): am Zwischenspeicher
// vorbei nachfragen (no-cache, meist 304), nicht als offene Anfrage zählen (läuft nach dem Laden) und
// ohne Rückfall auf die volle Datei. Ohne JSON-Antwort null.
export async function loadFreshHead(id: string, signal?: AbortSignal): Promise<Pick<SessionHead, 'lastVoteAt' | 'source' | 'status'> | null> {
  const res = await fetch(`${base}/${id}.head.json`, { cache: 'no-cache', signal })
  if (!res.ok || !res.headers.get('content-type')?.includes('json')) return null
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

// JSON einer abgeleiteten Datei (monitor combine) oder null, wenn es sie nicht gibt: Der Server
// antwortet mit 404, der Entwicklungsserver mit index.html. Andere Fehler werfen.
async function optionalJson(url: string): Promise<unknown> {
  const res = await request(url)
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`${url} nicht ladbar: ${res.status}`)
  if (!res.headers.get('content-type')?.includes('json')) return null
  return res.json()
}

// Session beider Räte (session-<sessionId>.json); null ohne Datei. Einmal pro Session.
const bothSessions = new Map<string, Promise<SessionBoth | null>>()

export function loadSessionBoth(sessionId: string): Promise<SessionBoth | null> {
  let p = bothSessions.get(sessionId)
  if (!p) {
    p = optionalJson(`${base}/session-${sessionId}.json`).then(sessionBothOf)
    p.catch(() => bothSessions.delete(sessionId))
    bothSessions.set(sessionId, p)
  }
  return p
}

// Session-Stories (stories-<sessionId>.json); null ohne Datei (Exporte vor Regeln 0.14.0). Einmal pro Session.
const storyFiles = new Map<string, Promise<Stories | null>>()

export function loadStories(sessionId: string): Promise<Stories | null> {
  let p = storyFiles.get(sessionId)
  if (!p) {
    p = optionalJson(`${base}/stories-${sessionId}.json`).then(storiesOf)
    p.catch(() => storyFiles.delete(sessionId))
    storyFiles.set(sessionId, p)
  }
  return p
}

// Stand heute der Geschäfte einer Session (stand-<sessionId>.json), nur für die Abstimmungslisten. Eine Zugabe: ohne
// Datei (Exporte vor Regeln 0.18.0) und bei Fehlern null, die Liste erscheint dann ohne die Zeile. Einmal pro Session.
const standFiles = new Map<string, Promise<StandFile | null>>()

export function loadStand(sessionId: string): Promise<StandFile | null> {
  let p = standFiles.get(sessionId)
  if (!p) {
    p = optionalJson(`${base}/stand-${sessionId}.json`)
      .then(standFileOf)
      .catch(() => {
        standFiles.delete(sessionId)
        return null
      })
    standFiles.set(sessionId, p)
  }
  return p
}

// Legislatur beider Räte (legislature-<n>.json); null ohne Datei. Einmal pro Legislatur.
const bothLegislatures = new Map<string, Promise<LegislatureBoth | null>>()

export function loadLegislatureBoth(legislature: string): Promise<LegislatureBoth | null> {
  let p = bothLegislatures.get(legislature)
  if (!p) {
    p = optionalJson(`${base}/legislature-${legislature}.json`).then(legislatureBothOf)
    p.catch(() => bothLegislatures.delete(legislature))
    bothLegislatures.set(legislature, p)
  }
  return p
}

// Geschäft über Räte und Sessionen aus seiner Schale (businesses/<k>.json); null ohne Schalen oder
// wenn das Geschäft fehlt. Jede Schale wird höchstens einmal geladen.
const shards = new Map<number, Promise<unknown>>()
const shardCount: { shards: number | null } = { shards: null }

function fetchShard(k: number): Promise<unknown> {
  let p = shards.get(k)
  if (!p) {
    p = optionalJson(`${base}/businesses/${k}.json`)
    p.catch(() => shards.delete(k))
    shards.set(k, p)
  }
  return p
}

export function loadBusiness(businessId: number): Promise<BusinessAcross | null> {
  return loadBusinessAcross(businessId, fetchShard, shardCount)
}

// Suchindex einer Sprache (search-<lang>.json, monitor combine); null ohne Datei. Erst beim ersten
// Fokus auf die Suche oder auf einer gefilterten Legislaturliste geladen, danach im Speicher.
const searchIndexes = new Map<Lang, Promise<SearchIndex | null>>()

export function loadSearchIndex(lang: Lang): Promise<SearchIndex | null> {
  let p = searchIndexes.get(lang)
  if (!p) {
    p = optionalJson(`${base}/search-${lang}.json`).then(searchIndexOf)
    p.catch(() => searchIndexes.delete(lang))
    searchIndexes.set(lang, p)
  }
  return p
}
