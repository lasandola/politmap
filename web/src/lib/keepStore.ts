// Verlauf merken, reine Logik (docs/ui.md, Navigation): pro Verlaufseintrag ein Schlüssel in
// history.state, dazu die Scrollhöhe und die Aufklapp-Zustände der Seite. Laufend im Speicher, gespiegelt
// in sessionStorage (bis zum Schliessen des Tabs), damit Zurück auch nach Neuladen oder von einer
// fremden Seite an derselben Stelle landet. Nur Schlüssel, Zahlen, Wahrheitswerte und Prüfwerte, keine
// Eingaben und keine Adressen.
// Browser-Teil: lib/keep.ts. Geprüft in scripts/keep.test.mjs.

export const KEEP_STORAGE = 'politmap.keep'
// So viele Verlaufseinträge bleiben gemerkt, die zuletzt benutzten
export const KEEP_MAX = 50
// Feld in history.state; übrige Felder (z. B. introFrom) bleiben erhalten
export const STATE_FIELD = 'keep'

export interface Kept {
  y?: number // Scrollhöhe in px
  v?: Record<string, unknown> // Aufklapp-Zustände nach id (useKept)
  f?: string // Prüfwert (filterId) der Adresse des Links, über den man abgesprungen ist
  k?: true // dieser Absprung kam von der Tastatur: Fokus danach sichtbar
}

// Kurzer Prüfwert (FNV-1a, 32 bit) für Filter in einer id und die Adresse des Absprungs: So steht ein
// getippter Suchbegriff nicht direkt lesbar im Tab-Speicher, ein anderer Filter bekommt trotzdem einen
// eigenen Stand. Kein Schutz gegen gezieltes Durchprobieren kurzer Begriffe.
export function filterId(text: string): string {
  if (text === '') return ''
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return (h >>> 0).toString(36)
}

// Reiner Zufallsschlüssel, ohne Zeitanteil: Im Tab-Speicher steht so keine Besuchszeit
export function newKey(): string {
  const c = typeof crypto === 'undefined' ? undefined : crypto
  try {
    if (typeof c?.randomUUID === 'function') return c.randomUUID()
    if (typeof c?.getRandomValues === 'function') {
      const b = c.getRandomValues(new Uint32Array(4))
      return Array.from(b, (n) => n.toString(36)).join('')
    }
  } catch {
    // kein sicherer Kontext oder gesperrt: Rückfall unten
  }
  return Array.from({ length: 4 }, () => Math.floor(Math.random() * 2 ** 32).toString(36)).join('')
}

// Schlüssel eines Eintrags aus history.state, sonst null
export function keyOf(state: unknown): string | null {
  if (!state || typeof state !== 'object') return null
  const k = (state as Record<string, unknown>)[STATE_FIELD]
  return typeof k === 'string' && k !== '' ? k : null
}

// history.state mit Schlüssel, bestehende Felder bleiben
export function withKey(state: unknown, key: string): Record<string, unknown> {
  const base = state && typeof state === 'object' && !Array.isArray(state) ? (state as Record<string, unknown>) : {}
  return { ...base, [STATE_FIELD]: key }
}

function cleanEntry(x: unknown): Kept | null {
  if (!x || typeof x !== 'object' || Array.isArray(x)) return null
  const o = x as Record<string, unknown>
  const e: Kept = {}
  if (typeof o.y === 'number' && Number.isFinite(o.y) && o.y >= 0) e.y = o.y
  if (o.v && typeof o.v === 'object' && !Array.isArray(o.v)) e.v = o.v as Record<string, unknown>
  if (typeof o.f === 'string' && /^[0-9a-z]{1,13}$/.test(o.f)) {
    e.f = o.f
    if (o.k === true) e.k = true
  }
  return e.y === undefined && !e.v && !e.f ? null : e
}

// Gespiegelten Speicher lesen: Liste von [Schlüssel, Eintrag], älteste zuerst; alles Unerwartete fällt weg
export function parseKept(raw: string | null | undefined, max = KEEP_MAX): Map<string, Kept> {
  const out = new Map<string, Kept>()
  if (!raw) return out
  try {
    const x: unknown = JSON.parse(raw)
    if (!Array.isArray(x)) return out
    for (const item of x) {
      if (!Array.isArray(item) || typeof item[0] !== 'string' || !item[0]) continue
      const e = cleanEntry(item[1])
      if (e) out.set(item[0], e)
    }
  } catch {
    return new Map()
  }
  while (out.size > max) out.delete(out.keys().next().value!)
  return out
}

type StorageLike = Pick<Storage, 'getItem' | 'setItem'>

// Merkliste aller Einträge. storage liefert sessionStorage oder null; jeder Zugriff darf werfen
// (Privatmodus, gesperrt, voll): dann bleibt es beim Speicher dieser Seite.
export class KeepStore {
  private map: Map<string, Kept> | null = null
  private readonly storage: () => StorageLike | null
  private readonly max: number

  constructor(storage: () => StorageLike | null, max = KEEP_MAX) {
    this.storage = storage
    this.max = max
  }

  private entries(): Map<string, Kept> {
    if (!this.map) {
      let raw: string | null = null
      try {
        raw = this.storage()?.getItem(KEEP_STORAGE) ?? null
      } catch {
        raw = null
      }
      this.map = parseKept(raw, this.max)
    }
    return this.map
  }

  // Zuletzt benutzt ans Ende, die ältesten fallen weg
  private touch(key: string, e: Kept) {
    const map = this.entries()
    map.delete(key)
    map.set(key, e)
    while (map.size > this.max) map.delete(map.keys().next().value!)
  }

  get(key: string): Kept | undefined {
    return this.entries().get(key)
  }

  scroll(key: string): number | undefined {
    return this.get(key)?.y
  }

  setScroll(key: string, y: number) {
    if (!key || !Number.isFinite(y)) return
    const prev = this.get(key)
    const next = Math.max(0, Math.round(y))
    if (prev?.y === next) return
    this.touch(key, { ...prev, y: next })
  }

  value(key: string, id: string): unknown {
    return this.get(key)?.v?.[id]
  }

  setValue(key: string, id: string, value: unknown) {
    if (!key) return
    const prev = this.get(key)
    this.touch(key, { ...prev, v: { ...prev?.v, [id]: value } })
  }

  // Gemerkte Werte eines Eintrags verwerfen, deren id drop erfüllt (anderer Filter, lib/keep.ts)
  dropValues(key: string, drop: (id: string) => boolean): boolean {
    const prev = this.get(key)
    if (!prev?.v) return false
    const ids = Object.keys(prev.v).filter(drop)
    if (ids.length === 0) return false
    const v = { ...prev.v }
    for (const id of ids) delete v[id]
    const next: Kept = { ...prev, v }
    if (Object.keys(v).length === 0) delete next.v
    this.touch(key, next)
    return true
  }

  // Link des Absprungs (Prüfwert der Adresse) merken oder mit null löschen
  setFocus(key: string, f: string | null, keyboard = false) {
    if (!key) return
    const prev = this.get(key)
    if (!f) {
      if (!prev?.f) return
      const { f: _f, k: _k, ...rest } = prev
      this.touch(key, rest)
      return
    }
    if (prev?.f === f && !!prev.k === keyboard) return
    const next: Kept = { ...prev, f }
    if (keyboard) next.k = true
    else delete next.k
    this.touch(key, next)
  }

  // Neuer Eintrag desselben Dokuments ohne eigenen Schlüssel (Sprung zu einem Anker): Aufklapp-Zustände
  // übernehmen, die Scrollhöhe nicht
  copyValues(from: string | null, to: string) {
    const v = from ? this.get(from)?.v : undefined
    if (!v || !to) return
    const prev = this.get(to)
    this.touch(to, { ...prev, v: { ...v, ...prev?.v } })
  }

  // In den Tab-Speicher spiegeln; Fehler zählen nicht
  flush() {
    if (!this.map) return
    try {
      this.storage()?.setItem(KEEP_STORAGE, JSON.stringify([...this.map]))
    } catch {
      // ohne Speicher gilt das Merken nur bis zum Neuladen
    }
  }
}
