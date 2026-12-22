// Stand der gesendeten Entwürfe aus api/laeufe und was die Anzeige (Kept.tsx) dazu braucht, gemeinsam
// für KI-Texte und Seitentexte (docs/inhalte.md, «Gesendeter Entwurf»)
import { useEffect, useSyncExternalStore } from 'react'
import type { RunsResponse } from './api'
import { type LeftWhy, type SentDraft, type SentState, type SentStore, sentState, surplus } from './sentStore'

const DAY = /^(\d{4})-(\d{2})-(\d{2})$/
export const stamp = new Intl.DateTimeFormat('de-CH', { timeZone: 'Europe/Zurich', day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })
export const clock = new Intl.DateTimeFormat('de-CH', { timeZone: 'Europe/Zurich', hour: '2-digit', minute: '2-digit' })
export const MIN = 60_000

export function when(x: string | null | undefined): string {
  if (!x) return ''
  const d = DAY.exec(x)
  if (d) return `${Number(d[3])}.${Number(d[2])}.${d[1]}`
  const t = new Date(x)
  return Number.isNaN(t.getTime()) ? x : stamp.format(t)
}

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

// Fokus nach dem nächsten Zeichnen (der Knopf kann neu entstehen oder wegfallen)
export function focusLater(...ids: string[]) {
  requestAnimationFrame(() => {
    for (const id of ids) {
      const el = document.getElementById(id)
      if (el) {
        el.focus()
        return
      }
    }
  })
}

export interface KeptItem<D> {
  e: SentDraft<D>
  state: SentState
  url: string | null
}

// Läufe der gesendeten Entwürfe, nach denen der Zugang auch einzeln fragt (höchstens 20)
export const askedRuns = <D,>(store: SentStore<D>) =>
  store
    .list()
    .flatMap((e) => (e.run === null ? [] : [e.run]))
    .slice(0, 20)

// Stand der aufbewahrten Entwürfe: grün fällt weg, rot wird gemerkt. shown: rot oder unbekannt; next:
// fällt beim nächsten Senden weg; waiting: ein Lauf ist offen, höchstens eine Stunde nachsehen
export function useSent<D>(store: SentStore<D>, runs: RunsResponse | null, now: number) {
  const kept = useSyncExternalStore(store.subscribe, store.list)
  const seen = runs ? [...runs.runs, ...(runs.asked ?? [])] : null
  const items = kept.map((e): KeptItem<D> => ({ e, state: sentState(e, seen, now, runs?.absent), url: seen?.find((r) => e.run !== null && r.id === e.run)?.url ?? null }))
  useEffect(() => {
    for (const { e, state } of items) {
      if (state === 'übernommen') store.remove(e.key)
      else if (state === 'abgelehnt') store.markRed(e.key)
    }
  })
  return {
    seen,
    items,
    shown: items.filter((k) => k.state === 'abgelehnt' || k.state === 'unbekannt'),
    next: surplus(items, 1),
    waiting: items.some((k) => k.state === 'offen' && now - Date.parse(k.e.at) < 60 * MIN),
    // Noch in einem anderen gesendeten Entwurf, der nicht rot ist
    elsewhere: (id: string, key: string) => items.some((k) => k.e.key !== key && k.state !== 'abgelehnt' && id in k.e.draft),
  }
}

const LEFT_TEXT: Record<LeftWhy, string> = {
  geändert: 'Datei inzwischen geändert; Text unter «Ansehen»',
  'im Entwurf': 'schon im Entwurf',
  'KI-Lauf': 'KI-Lauf gestartet',
  gesendet: 'noch in einem anderen gesendeten Entwurf',
  'neuer Stand': 'die Website ist neuer; zuerst «Neuen Stand laden», dann zurückholen',
  online: 'steht schon so auf der Website',
}
export function leftText(left: { id: string; why: LeftWhy }[], name: (id: string) => string): string {
  return (Object.keys(LEFT_TEXT) as LeftWhy[])
    .map((why) => [left.filter((x) => x.why === why).map((x) => name(x.id)), LEFT_TEXT[why]] as const)
    .filter(([l]) => l.length)
    .map(([l, text]) => ` Nicht zurückgeholt: ${l.join(', ')} (${text}).`)
    .join('')
}
