import { useEffect, useMemo } from 'react'
import { automated } from './motion.ts'

// Marke «neu» (B9): Abstimmungen, die seit dem letzten Besuch dieses Rats und dieser Session
// dazukamen. Gespeichert wird im Browser (ein Eintrag, kein Cookie) je Rat und Session nur der Beginn
// der jüngsten Abstimmung des Datenstands, den man gesehen hat (start aus dem Export). Beim ersten
// Besuch keine Marken; beim nächsten Laden der Website gelten die gezeigten als gesehen. Nie in
// Einbettungen und nie für automatisierte Browser (lib/motion.ts automated). Ohne Speicher
// (Privatmodus, gesperrt): keine Marken. Reine Logik geprüft in scripts/seenVotes.test.mjs.

export const SEEN_KEY = 'politmap.seen'
// So viele Einträge (Rat und Session) bleiben gespeichert, die zuletzt besuchten; der Eintrag bleibt klein
export const SEEN_MAX = 24

// Schlüssel wie die Bericht-ID: Rat und Session, z. B. nr-5216
export type SeenStore = Record<string, string>

type Timed = { id: string; start: string }

// Gespeicherten Eintrag lesen; alles Unerwartete zählt als leer
export function parseSeen(raw: string | null | undefined): SeenStore {
  if (!raw) return {}
  try {
    const x: unknown = JSON.parse(raw)
    if (!x || typeof x !== 'object' || Array.isArray(x)) return {}
    return Object.fromEntries(Object.entries(x).filter((e): e is [string, string] => typeof e[1] === 'string' && e[1] !== ''))
  } catch {
    return {}
  }
}

// Beginn der jüngsten Abstimmung (ISO-Zeit, vergleichbar als Zeichenkette wie lib/votes chronological)
export function latestStart(starts: Iterable<string | null | undefined>): string | null {
  let best: string | null = null
  for (const s of starts) if (s && (best === null || s > best)) best = s
  return best
}

// Abstimmungen nach dem zuletzt gesehenen Beginn; ohne Angabe (erster Besuch) keine
export function newSince(prev: string | null | undefined, votes: readonly Timed[]): Set<string> {
  if (!prev) return new Set()
  return new Set(votes.filter((v) => v.start > prev).map((v) => v.id))
}

// Neuer Eintrag: nie rückwärts; der zuletzt besuchte Schlüssel kommt ans Ende, die ältesten fallen weg
export function withSeen(store: SeenStore, key: string, latest: string | null, max = SEEN_MAX): SeenStore {
  if (!latest) return store
  const prev = store[key]
  const rest = Object.entries(store).filter(([k]) => k !== key)
  const next = [...rest, [key, prev && prev > latest ? prev : latest] as const]
  return Object.fromEntries(next.slice(Math.max(0, next.length - max)))
}

// Stand beim ersten Lesen dieses Besuchs (bis zum nächsten Laden der Website): Rats- und Session-Seite
// zeigen dieselben Marken, auch wenn man zwischen ihnen wechselt
const atVisit = new Map<string, string | null>()

function readStore(): SeenStore | null {
  try {
    return parseSeen(localStorage.getItem(SEEN_KEY))
  } catch {
    return null
  }
}

// Zuletzt gesehen vor diesem Besuch; null beim ersten Besuch und ohne Speicher
function seenAtVisit(key: string): string | null {
  if (!atVisit.has(key)) atVisit.set(key, readStore()?.[key] ?? null)
  return atVisit.get(key) ?? null
}

function markSeen(key: string, latest: string | null) {
  seenAtVisit(key)
  try {
    const store = readStore()
    if (store) localStorage.setItem(SEEN_KEY, JSON.stringify(withSeen(store, key, latest)))
  } catch {
    // ohne Speicher keine Marken, auch nicht beim nächsten Besuch
  }
}

// Neue Abstimmungen eines Rats in einer Session. latest: jüngster Beginn des Datenstands, wenn die
// Seite nicht alle Abstimmungen kennt (Session-Seite: Kopfdatei lastVoteAt); sonst aus votes.
// Nur im Browser und nie automatisiert, darum ohne Marken im vorgerenderten HTML.
export function useNewVotes(key: string | null, votes: readonly Timed[], latest?: string | null): ReadonlySet<string> {
  const on = !!key && !automated()
  const prev = on && key ? seenAtVisit(key) : null
  const ids = useMemo(() => newSince(prev, votes), [prev, votes])
  useEffect(() => {
    if (on && key) markSeen(key, latestStart([latest, ...votes.map((v) => v.start)]))
  }, [on, key, votes, latest])
  return ids
}
