// Verbindung des Editors zum Server. Auf dem Hosting (/redaktion/) beantwortet der PHP-Teil diese
// Adressen nur nach der Anmeldung mit App-Code; lokal (npm run editor) schreibt Vite die Dateien
// direkt in src/content/seiten/.
export interface Session {
  mode: 'local' | 'server'
  user?: string
  csrf?: string
}

const base = `${import.meta.env.BASE_URL}api`

export async function loadSession(): Promise<Session> {
  const res = await fetch(`${base}/session`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`Sitzung: ${res.status}`)
  return (await res.json()) as Session
}

export async function publish(session: Session | null, files: Record<string, unknown>, fileHashes: Record<string, string>): Promise<{ message: string }> {
  const res = await fetch(`${base}/publish`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(session?.csrf ? { 'X-CSRF-Token': session.csrf } : {}) },
    // base: Hash der Datei, auf der die Änderung beruht (pro Seite)
    body: JSON.stringify({ files, base: fileHashes }),
  })
  const body = (await res.json().catch(() => ({}))) as { message?: string; error?: string }
  if (!res.ok) throw new Error(body.error ?? `Fehler ${res.status}`)
  return { message: body.message ?? 'Gespeichert.' }
}
