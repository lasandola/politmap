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

// Dashboard KI-Texte: Daten (Bauplan Abschnitt 5), nur angemeldet
export async function loadKiTexte(): Promise<unknown> {
  return call<unknown>('ki-texte', null)
}

// Freigaben, Ablehnungen und Bearbeitungen: Entwurf aus businessesDraft (draft.ts), Basis = fileHash
export async function publishBusinesses(session: Session | null, body: BusinessesDraft): Promise<{ message: string }> {
  const res = await call<{ message?: string }>('publish', session, body)
  return { message: res.message ?? 'Übermittelt.' }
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
}

export async function loadRuns(): Promise<RunsResponse> {
  const res = await call<RunsResponse>('laeufe', null)
  return { runs: Array.isArray(res.runs) ? res.runs : [], errors: res.errors ?? [], local: res.local }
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
