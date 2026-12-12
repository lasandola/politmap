import type { CouncilKey, SearchIndex, SearchRow } from '../data/types'

// Suche im Browser (12.12.2026): ohne Server, ohne Sprachmodell, ohne Abhängigkeit. Grundlage ist der
// Suchindex der Sprache (search-<lang>.json): Nummer und amtlicher Titel jedes Geschäfts mit
// Abstimmung. Reine Funktionen ohne React, damit die Node-Tests sie prüfen (scripts/search.test.mjs).
//
// Regeln:
// - Vergleich ohne Akzente und ohne Gross/klein (NFD, Zeichen der Kategorie Mn entfernt).
// - Mehrere Wörter müssen alle vorkommen (UND).
// - Eine Geschäftsnummer (Ziffern, Punkt, Ziffern) trifft nur genau diese Nummer: «26.051», nicht «26.51».
// - Rang pro Wort: Nummer, ganzes Wort, Wortanfang, Teilwort. Ein Tippfehler (Levenshtein 1) zählt nur
//   bei Wörtern ab fünf Zeichen und nur, wenn die Eingabe sonst kein Geschäft trifft.
// - Bei Gleichstand das neuere Geschäft zuerst (last, dann id).

// Spalten einer Zeile in businesses (columns im Kopf des Index)
export const SEARCH_COLUMNS = ['id', 'number', 'title', 'type', 'topicFields', 'votes', 'last'] as const

const MN = /\p{Mn}/u
const WORD = /[\p{L}\p{N}]+/gu
const NUMBER = /^\d+\.\d+$/
// Ab dieser Länge eines Suchworts (nach dem Falten) gilt ein Tippfehler
export const TYPO_MIN = 5

// Text ohne Akzente und klein; map[i] = Stelle im Original, an der das Zeichen i des Ergebnisses beginnt
export function foldWithMap(text: string): { text: string; map: number[] } {
  let out = ''
  const map: number[] = []
  let at = 0
  for (const cp of text) {
    for (const ch of cp.toLowerCase().normalize('NFD')) {
      if (MN.test(ch)) continue
      out += ch
      for (let k = 0; k < ch.length; k++) map.push(at)
    }
    at += cp.length
  }
  map.push(text.length)
  return { text: out, map }
}

export function fold(text: string): string {
  return foldWithMap(text).text
}

export interface Word {
  w: string
  start: number // im gefalteten Text
  end: number
}

export function wordsOf(folded: string): Word[] {
  return [...folded.matchAll(WORD)].map((x) => ({ w: x[0], start: x.index, end: x.index + x[0].length }))
}

export interface QueryToken {
  text: string
  number: boolean
}

// Eingabe in Suchwörter: «26.051» bleibt eine Nummer, sonst zählen nur Buchstaben und Ziffern
export function parseQuery(q: string): QueryToken[] {
  const out: QueryToken[] = []
  const seen = new Set<string>()
  for (const chunk of fold(q).split(/\s+/)) {
    if (!chunk) continue
    const parts: QueryToken[] = NUMBER.test(chunk) ? [{ text: chunk, number: true }] : [...chunk.matchAll(WORD)].map((x) => ({ text: x[0], number: false }))
    for (const p of parts) {
      const key = `${p.number ? 'n' : 'w'}${p.text}`
      if (seen.has(key)) continue
      seen.add(key)
      out.push(p)
    }
  }
  return out
}

// Höchstens ein Tippfehler: ein Zeichen eingefügt, gelöscht oder ersetzt
export function lev1(a: string, b: string): boolean {
  if (Math.abs(a.length - b.length) > 1) return false
  if (a.length === b.length) {
    let diff = 0
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i] && ++diff > 1) return false
    return true
  }
  const [s, l] = a.length < b.length ? [a, b] : [b, a]
  let i = 0
  while (i < s.length && s[i] === l[i]) i++
  return s.slice(i) === l.slice(i + 1)
}

// Ein Tippfehler gegenüber einem Teil des Worts (z. B. «rüstng» in «rüstungsausgaben»)
export function lev1Within(token: string, word: string): boolean {
  for (const n of [token.length - 1, token.length, token.length + 1]) {
    if (n < 1 || n > word.length) continue
    for (let i = 0; i + n <= word.length; i++) if (lev1(token, word.slice(i, i + n))) return true
  }
  return false
}

// Stufen pro Suchwort
export const LEVEL = { number: 4, word: 3, prefix: 2, part: 1, typo: 0.5 } as const

// Beste Stufe eines Worts in einem Text (0 = kein Treffer)
export function wordLevel(token: string, words: Word[], typo: boolean): number {
  let best = 0
  for (const { w } of words) {
    if (w === token) return LEVEL.word
    if (w.startsWith(token)) best = Math.max(best, LEVEL.prefix)
    else if (best < LEVEL.part && w.includes(token)) best = LEVEL.part
  }
  if (best === 0 && typo && token.length >= TYPO_MIN && words.some((x) => lev1Within(token, x.w))) return LEVEL.typo
  return best
}

export interface Prepared {
  rows: SearchRow[]
  numbers: string[]
  words: Word[][]
}

const prepared = new WeakMap<SearchIndex, Prepared>()

// Gefaltete Titel einmal pro Index
export function prepare(index: SearchIndex): Prepared {
  let p = prepared.get(index)
  if (!p) {
    const rows = index.businesses
    p = { rows, numbers: rows.map((r) => fold(r[1] ?? '')), words: rows.map((r) => wordsOf(fold(r[2] ?? ''))) }
    prepared.set(index, p)
  }
  return p
}

export interface Hit {
  row: SearchRow
  score: number
  typo: boolean // nur dank Tippfehler gefunden
}

function scoreRow(p: Prepared, i: number, tokens: QueryToken[], typo: boolean): number {
  let score = 0
  for (const t of tokens) {
    const level = t.number ? (p.numbers[i] === t.text ? LEVEL.number : 0) : wordLevel(t.text, p.words[i], typo)
    if (!level) return 0
    score += level
  }
  return score
}

// Geschäfte zur Eingabe, nach Rang; leer ohne Suchwort
export function searchBusinesses(index: SearchIndex, q: string): Hit[] {
  const tokens = parseQuery(q)
  if (!tokens.length) return []
  const p = prepare(index)
  const run = (typo: boolean): Hit[] => {
    const hits: Hit[] = []
    for (let i = 0; i < p.rows.length; i++) {
      const score = scoreRow(p, i, tokens, typo)
      if (score) hits.push({ row: p.rows[i], score, typo })
    }
    return hits
  }
  let hits = run(false)
  // Tippfehler nur, wenn sonst nichts passt, und nur bei Wörtern ab TYPO_MIN Zeichen
  if (!hits.length && tokens.some((t) => !t.number && t.text.length >= TYPO_MIN)) hits = run(true)
  return hits.sort((a, b) => b.score - a.score || b.row[6] - a.row[6] || b.row[0] - a.row[0])
}

// Stellen im Original, die eine Trefferliste markiert: pro Suchwort die erste Stelle der besten Stufe;
// bei einem Tippfehler das ganze Wort. Sortiert und zusammengeführt.
export function markRanges(text: string, q: string, typo = false): [number, number][] {
  const { text: f, map } = foldWithMap(text)
  const words = wordsOf(f)
  const out: [number, number][] = []
  const orig = (a: number, b: number): [number, number] => {
    let end = map[b] ?? text.length
    // Akzente, die im Original als eigenes Zeichen folgen, gehören zum markierten Teil
    while (end < text.length && MN.test(text[end])) end++
    return [map[a], end]
  }
  for (const t of parseQuery(q)) {
    if (t.number) {
      const i = f.indexOf(t.text)
      if (i >= 0) out.push(orig(i, i + t.text.length))
      continue
    }
    const exact = words.find((x) => x.w === t.text)
    const prefix = exact ?? words.find((x) => x.w.startsWith(t.text))
    if (prefix) {
      out.push(orig(prefix.start, prefix.start + t.text.length))
      continue
    }
    const part = words.find((x) => x.w.includes(t.text))
    if (part) {
      const at = part.start + part.w.indexOf(t.text)
      out.push(orig(at, at + t.text.length))
      continue
    }
    if (typo && t.text.length >= TYPO_MIN) {
      const near = words.find((x) => lev1Within(t.text, x.w))
      if (near) out.push(orig(near.start, near.end))
    }
  }
  out.sort((a, b) => a[0] - b[0])
  const merged: [number, number][] = []
  for (const r of out) {
    const last = merged.at(-1)
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1])
    else merged.push([r[0], r[1]])
  }
  return merged
}

// Text in Stücke: [Teil, markiert?]
export function markParts(text: string, ranges: [number, number][]): [string, boolean][] {
  const parts: [string, boolean][] = []
  let at = 0
  for (const [a, b] of ranges) {
    if (a > at) parts.push([text.slice(at, a), false])
    parts.push([text.slice(a, b), true])
    at = b
  }
  if (at < text.length) parts.push([text.slice(at), false])
  return parts
}

// Rang einer Seite (Session, Fraktion, Themenfeld, Begleitseite) nach ihrem Namen; Nummern treffen
// nie eine Seite. 0 = kein Treffer.
export function labelScore(label: string, q: string): number {
  const tokens = parseQuery(q)
  if (!tokens.length || tokens.some((t) => t.number)) return 0
  const words = wordsOf(fold(label))
  let score = 0
  for (const t of tokens) {
    const level = wordLevel(t.text, words, false)
    if (!level) return 0
    score += level
  }
  return score
}

// Einfacher Filter einer Liste (Sessionsliste, ?q=): jedes Wort der Eingabe kommt im Text vor,
// ohne Akzente und Gross/klein
export function textMatches(hay: string, q: string): boolean {
  const f = fold(hay)
  return fold(q)
    .split(/\s+/)
    .filter(Boolean)
    .every((x) => f.includes(x))
}

// Zeile des Index als Objekt
export function rowOf(r: SearchRow) {
  return { id: r[0], number: r[1], title: r[2], type: r[3], topicFields: r[4], votes: r[5], last: r[6] }
}

// Abstimmungen der Treffer pro Bericht-ID (<rat>-<sessionId>) und pro Rat; reports begrenzt auf
// bestimmte Berichte (z. B. die Sessionen einer Legislatur)
export function votesByReport(hits: Hit[], reports?: ReadonlySet<string>): Map<string, { votes: number; businesses: number }> {
  const out = new Map<string, { votes: number; businesses: number }>()
  for (const h of hits) {
    for (const [rep, n] of Object.entries(h.row[5])) {
      if (reports && !reports.has(rep)) continue
      const x = out.get(rep) ?? { votes: 0, businesses: 0 }
      x.votes += n
      x.businesses += 1
      out.set(rep, x)
    }
  }
  return out
}

export function councilOfReport(rep: string): CouncilKey {
  return rep.startsWith('sr-') ? 'sr' : 'nr'
}

// Index prüfen: null, wenn es kein Suchindex ist (anderes kind, falsche Spalten). Fehlende Listen
// werden leer, damit die Suche ohne Absturz «keine Treffer» zeigt.
export function searchIndexOf(raw: unknown): SearchIndex | null {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return null
  const x = raw as Partial<SearchIndex>
  if (x.kind !== 'search') return null
  const columns = Array.isArray(x.columns) ? x.columns : []
  if (SEARCH_COLUMNS.some((c, i) => columns[i] !== c)) {
    console.warn(`Suchindex ${x.id ?? ''} hat andere Spalten als erwartet: ${columns.join(', ')}`)
    return null
  }
  return {
    id: String(x.id ?? ''),
    kind: 'search',
    lang: x.lang ?? 'de',
    source: x.source ?? {},
    sessions: x.sessions ?? {},
    topicFieldsVersion: x.topicFieldsVersion ?? null,
    topicFields: Array.isArray(x.topicFields) ? x.topicFields : [],
    columns,
    businesses: Array.isArray(x.businesses) ? x.businesses : [],
  }
}
