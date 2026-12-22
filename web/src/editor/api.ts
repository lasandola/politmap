// Verbindung des Editors zum Server. Auf dem Hosting (/redaktion/) beantwortet der PHP-Teil diese
// Adressen nur nach der Anmeldung mit App-Code; lokal (npm run editor) schreibt Vite die Seitentexte
// direkt in src/content/seiten/ und nimmt KI-Entwürfe und Läufe nur als Trockenlauf an.
import type { BusinessesDraft, PagesDraft } from './draft'
import type { RunInfo, RunRequest } from './kiModel'

export interface Session {
  mode: 'local' | 'server'
  user?: string
  csrf?: string
}

const base = `${import.meta.env.BASE_URL}api`

async function call<T>(path: string, session: Session | null, body?: unknown): Promise<T> {
  const res = await fetch(`${base}/${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...(body !== undefined && session?.csrf ? { 'X-CSRF-Token': session.csrf } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const json = (await res.json().catch(() => ({}))) as T & { error?: string }
  if (!res.ok) throw new Error(json.error ?? `Fehler ${res.status}`)
  return json
}

export async function loadSession(): Promise<Session> {
  const res = await fetch(`${base}/session`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`Sitzung: ${res.status}`)
  return (await res.json()) as Session
}

// Seitentexte: Entwurf aus pagesDraft (draft.ts), unverändert als Rumpf
export async function publish(session: Session | null, body: PagesDraft): Promise<{ message: string }> {
  const res = await call<{ message?: string }>('publish', session, body)
  return { message: res.message ?? 'Gespeichert.' }
}

// Dashboard KI-Texte: Daten (Bauplan Abschnitt 5), nur angemeldet: die Übersicht aller Geschäfte
export async function loadKiTexte(): Promise<unknown> {
  return call<unknown>('ki-texte', null)
}

// Sätze, Belege und Befunde einer Session (`monitor texts dashboard --details`), einmal geladen und
// im Speicher; ein Fehler bleibt nicht. forgetKiDetails: alle vor einem neuen Stand der Übersicht, eine
// Session, wenn ihre Datei nicht zur Übersicht passt (mergeDetails).
const details = new Map<number, Promise<unknown>>()
export function loadKiDetails(session: number): Promise<unknown> {
  const known = details.get(session)
  if (known) return known
  const p = call<unknown>(`ki-texte/${session}`, null)
  p.catch(() => {
    if (details.get(session) === p) details.delete(session)
  })
  details.set(session, p)
  return p
}
export function forgetKiDetails(session?: number): void {
  if (session === undefined) details.clear()
  else details.delete(session)
}

// Amtlicher Text einer Session (`monitor texts dashboard --sources`, Spec Handtext 1): pro Geschäft
// die Felder in de, nur angemeldet. Ein Geschäft steht in der Datei seiner neusten Session. Einmal
// pro Session und Seitenaufruf geladen, danach aus dem Speicher; fehlt die Datei, sagt es missing.
export interface SourceFile {
  generatedAt: string | null
  businesses: Record<string, Record<string, string>>
}
export type SourceResult = { ok: true; file: SourceFile } | { ok: false; missing: boolean; error: string }
const sources = new Map<number, Promise<SourceResult>>()
export function loadSource(session: number): Promise<SourceResult> {
  const known = sources.get(session)
  if (known) return known
  const p = (async (): Promise<SourceResult> => {
    try {
      const res = await fetch(`${base}/quelle/${session}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      const json = (await res.json().catch(() => null)) as { error?: string; generatedAt?: unknown; businesses?: unknown } | null
      if (res.status === 404) return { ok: false, missing: true, error: json?.error ?? 'fehlt' }
      if (!res.ok || !json || typeof json.businesses !== 'object' || !json.businesses) return { ok: false, missing: false, error: json?.error ?? `Fehler ${res.status}` }
      return { ok: true, file: { generatedAt: typeof json.generatedAt === 'string' ? json.generatedAt : null, businesses: json.businesses as SourceFile['businesses'] } }
    } catch (e) {
      return { ok: false, missing: false, error: e instanceof Error ? e.message : String(e) }
    }
  })()
  // Ein Fehler ausser «fehlt» bleibt nicht im Speicher: nächstes Öffnen versucht es neu
  p.then((r) => {
    if (!r.ok && !r.missing) sources.delete(session)
  })
  sources.set(session, p)
  return p
}

// Freigaben, Ablehnungen und Bearbeitungen: Entwurf aus businessesDraft (draft.ts), Basis = fileHash.
// run: ID des gestarteten Laufs «Inhalte»; null, wenn GitHub oder der Zugang sie nicht nennt
export async function publishBusinesses(session: Session | null, body: BusinessesDraft): Promise<{ message: string; run: number | null }> {
  const res = await call<{ message?: string; run?: unknown }>('publish', session, body)
  return { message: res.message ?? 'Übermittelt.', run: typeof res.run === 'number' ? res.run : null }
}

// Laufknöpfe: KI-Texte schreiben oder neu schreiben, Datenlauf starten
export async function startRun(session: Session | null, req: RunRequest): Promise<{ message: string }> {
  const res = await call<{ message?: string }>('lauf', session, req)
  return { message: res.message ?? 'Gestartet.' }
}

export interface RunsResponse {
  runs: RunInfo[]
  errors?: string[]
  local?: boolean
  // Läufe «Inhalte» der gesendeten Entwürfe, die nicht unter den letzten sind; absent: gibt es nicht
  asked?: RunInfo[]
  absent?: number[]
}

// ids: Läufe «Inhalte», nach denen der Zugang einzeln fragt, wenn sie nicht unter den letzten sind
export async function loadRuns(ids: number[] = []): Promise<RunsResponse> {
  const res = await call<RunsResponse>(`laeufe${ids.length ? `?inhalte=${ids.join(',')}` : ''}`, null)
  return { runs: Array.isArray(res.runs) ? res.runs : [], errors: res.errors ?? [], local: res.local, asked: res.asked ?? [], absent: res.absent ?? [] }
}

// Seite Status (M18): alles in einer Antwort, höchstens eine Minute alt (deploy/redaktion/index.php)
export async function loadStatus(): Promise<unknown> {
  return call<unknown>('status', null)
}

// Aktionen der Seite Status: Eingaben fest, Rerun und Rollback mit der Run-ID aus api/status
export async function startAction(session: Session | null, body: { type: 'veroeffentlichen' | 'upload' } | { type: 'rerun' | 'rollback'; run: number }): Promise<{ message: string }> {
  const res = await call<{ message?: string }>('aktion', session, body)
  return { message: res.message ?? 'Gestartet.' }
}
