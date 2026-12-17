// Entwurf, den der Editor an POST api/publish schickt: Seitentexte (`files` und `base`) oder
// KI-Texte (`businesses`). Der Zugang (deploy/redaktion/lib.php, validate_draft) legt ihn ab, der
// Workflow inhalte.yml holt und prüft ihn. Ohne Browser- und Vite-Teile, damit der Vertragstest
// (tests/test_inhalte_vertrag.py über tests/inhalte_editor.mjs) genau diesen Code ausführt.
import { type BizDraft, type Draft, payload } from './kiModel.ts'
import type { Doc } from './model.ts'

export interface PagesDraft {
  files: Record<string, Doc>
  // Hash der Datei, auf der die Änderung beruht (pro Seite): Hat sich die Datei auf main
  // inzwischen geändert (z. B. neuer Name), lehnt der Workflow ab, statt das Neuere zu überschreiben.
  base: Record<string, string>
}

export interface BusinessesDraft {
  businesses: Record<string, BizDraft>
}

// SHA-256 der Datei, wie sie in src/content/seiten/ liegt (2 Leerzeichen, Zeilenende)
export async function fileHash(doc: Doc): Promise<string> {
  const bytes = new TextEncoder().encode(`${JSON.stringify(doc, null, 2)}\n`)
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export function changedPages(docs: Record<string, Doc>, originals: Record<string, Doc>, pageIds: readonly string[]): string[] {
  return pageIds.filter((p) => JSON.stringify(docs[p]) !== JSON.stringify(originals[p]))
}

export async function pagesDraft(docs: Record<string, Doc>, originals: Record<string, Doc>, pageIds: readonly string[]): Promise<PagesDraft> {
  const pages = changedPages(docs, originals, pageIds)
  const files = Object.fromEntries(pages.map((p) => [p, docs[p]]))
  const base = Object.fromEntries(await Promise.all(pages.map(async (p) => [p, await fileHash(originals[p])] as const)))
  return { files, base }
}

export function businessesDraft(draft: Draft): BusinessesDraft {
  return { businesses: payload(draft) }
}
