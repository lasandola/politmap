// Gesendete Entwürfe der KI-Texte und der Seitentexte (pageTexts.ts), im Browser aufbewahrt, bis der Lauf «Inhalte» grün war
// (docs/inhalte.md, «Gesendeter Entwurf»). Endet er rot, holt die Redaktion den Entwurf zurück. Ein
// Eintrag pro Entwurf unter eigenem Schlüssel in localStorage: So überschreiben sich zwei Tabs nie.
// Gelöscht wird nur, was sicher übernommen ist (Lauf-ID vom Zugang und grün); im Zweifel bleibt es.
// Ohne React und ohne DOM, damit scripts/sent-store.test.mjs es prüfen kann.
import type { RunsResponse } from './api.ts'
import { type BizDraft, type Business, type Draft, type KiData, type RunInfo, KINDS, LANGS, adoptRun, runDone } from './kiModel.ts'

export const SENT_PREFIX = 'monitor.ki.gesendet.v1.'
export const PAGES_PREFIX = 'monitor.seiten.gesendet.v1.'
export const MAX_SENT = 10
export const MAX_SENT_DAYS = 30
// So lange darf ein Lauf fehlen (noch nicht in der Liste), bevor der Stand als unbekannt gilt
export const SENT_WAIT = 30 * 60_000

// D: Entwurf pro Geschäft (KI-Texte) oder pro Seite (Seitentexte, PageSent in pageTexts.ts)
export interface SentDraft<D = BizDraft> {
  key: string
  at: string // Zeit des Speicherns (ISO)
  run: number | null // Lauf «Inhalte» dieses Entwurfs, wie ihn GitHub beim Start nannte
  red?: boolean // Lauf endete rot (gemerkt, falls er später nicht mehr in der Liste steht)
  draft: Record<string, D>
}

// offen: Lauf wartet, läuft oder ist noch nicht zu sehen
export type SentState = 'offen' | 'übernommen' | 'abgelehnt' | 'unbekannt'

// absent: Lauf-IDs, zu denen GitHub sicher keinen Lauf «Inhalte» hat. Ohne diese Auskunft (Abruf
// gescheitert) bleibt ein Entwurf mit ID offen, er gilt nie wegen eines Fehlers als unbekannt.
export function sentState(e: SentDraft<unknown>, runs: RunInfo[] | null, now: number, absent: readonly number[] = []): SentState {
  const mine = e.run === null ? undefined : runs?.find((r) => r.label === 'Inhalte' && r.id === e.run)
  if (mine) return !runDone(mine) ? 'offen' : mine.state === 'erfolgreich' ? 'übernommen' : 'abgelehnt'
  if (e.red) return 'abgelehnt'
  if (runs === null) return 'offen'
  // Ohne Lauf-ID nur nach der Zeit: Das kann der Lauf eines anderen Entwurfs sein, also nie löschen
  if (e.run === null) {
    const guess = adoptRun(runs, e.at)
    if (guess && runDone(guess)) return 'unbekannt'
  } else if (!absent.includes(e.run)) return 'offen'
  return now - Date.parse(e.at) < SENT_WAIT ? 'offen' : 'unbekannt'
}

// Neue Antwort über die alte: Was sie wegen eines Fehlers nicht nennt, behält seinen Stand
export function mergeRuns(old: RunsResponse | null, res: RunsResponse): RunsResponse {
  const known = new Set([...res.runs, ...(res.asked ?? [])].map((r) => r.id))
  const absent = res.absent ?? []
  const keep = [...(old?.runs ?? []), ...(old?.asked ?? [])].filter((r) => r.label === 'Inhalte' && r.id != null && !known.has(r.id) && !absent.includes(r.id))
  return {
    ...res,
    asked: [...(res.asked ?? []), ...keep.filter((r, i) => keep.findIndex((x) => x.id === r.id) === i)],
    absent: [...new Set([...absent, ...(old?.absent ?? []).filter((id) => !known.has(id))])],
  }
}

// Was über der Grenze MAX_SENT liegt, wenn noch add dazukommen: älteste zuerst, Entwürfe mit rotem
// oder unbekanntem Lauf zuletzt (sie sind vielleicht nirgends sonst)
export function surplus<D>(items: readonly { e: SentDraft<D>; state: SentState }[], add = 0): SentDraft<D>[] {
  const last = (s: SentState) => (s === 'abgelehnt' || s === 'unbekannt' ? 1 : 0)
  return [...items]
    .sort((a, b) => last(a.state) - last(b.state) || Date.parse(a.e.at) - Date.parse(b.e.at))
    .slice(0, Math.max(0, items.length + add - MAX_SENT))
    .map((x) => x.e)
}

// Zurückholen: nur Geschäfte, deren Datei noch die ist, auf der der Entwurf beruht (dieselbe Regel
// wie bei «Neuen Stand laden»), und nie über etwas, das schon im Entwurf steht.
// Nur Seitentexte: «neuer Stand» (erst neu laden) und «online» (steht schon so auf der Website)
export type LeftWhy = 'geändert' | 'im Entwurf' | 'KI-Lauf' | 'gesendet' | 'neuer Stand' | 'online'
export interface Recall {
  draft: Draft
  taken: string[]
  left: { id: string; why: LeftWhy }[]
}
export function recall(e: SentDraft, data: KiData, draft: Draft, blocked: (b: Business) => LeftWhy | null = () => null, fresh: KiData = data): Recall {
  const out: Recall = { draft: { ...draft }, taken: [], left: [] }
  const find = (d: KiData, id: string) => d.businesses.find((b) => String(b.id) === id)
  for (const [id, d] of Object.entries(e.draft)) {
    const b = find(data, id)
    const why = b ? blocked(b) : null
    if (id in draft) out.left.push({ id, why: 'im Entwurf' })
    else if (!b || b.details !== undefined || b.fileHash !== d.base || find(fresh, id)?.fileHash !== d.base) out.left.push({ id, why: 'geändert' })
    else if (why) out.left.push({ id, why })
    else {
      out.draft[id] = d
      out.taken.push(id)
    }
  }
  return out
}

export const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x)
const has = (list: readonly string[], x: unknown) => typeof x === 'string' && list.includes(x)
export const isStrs = (x: unknown) => Array.isArray(x) && x.every((s) => typeof s === 'string')

function validDraft(x: unknown): x is Draft {
  if (!isObj(x) || !Object.keys(x).length) return false
  return Object.values(x).every((d) => {
    if (!isObj(d) || typeof d.base !== 'string' || !Array.isArray(d.actions) || !Array.isArray(d.edits)) return false
    if (d.facts !== undefined && !(Array.isArray(d.facts) && d.facts.every((f) => isObj(f) && typeof f.ref === 'string' && typeof f.quote === 'string'))) return false
    return (
      d.actions.every((a) => isObj(a) && has(KINDS, a.kind) && (a.action === 'approve' ? isStrs(a.languages) : a.action === 'reject' || a.action === 'reset')) &&
      d.edits.every((e) => isObj(e) && has(KINDS, e.kind) && has(LANGS, e.lang) && typeof e.sentence === 'number' && (e.delete === true || (typeof e.text === 'string' && isStrs(e.facts))))
    )
  })
}

type Valid<D> = (x: unknown) => x is Record<string, D>
export function parseSent(key: string, text: string | null): SentDraft | null
export function parseSent<D>(key: string, text: string | null, valid: Valid<D>): SentDraft<D> | null
export function parseSent(key: string, text: string | null, valid: Valid<unknown> = validDraft): SentDraft<unknown> | null {
  try {
    const x: unknown = JSON.parse(text ?? '')
    if (!isObj(x) || typeof x.at !== 'string' || Number.isNaN(Date.parse(x.at)) || !valid(x.draft)) return null
    return { key, at: x.at, run: typeof x.run === 'number' ? x.run : null, ...(x.red === true ? { red: true } : {}), draft: x.draft }
  } catch {
    return null
  }
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem' | 'key' | 'length'>

export class SentStore<D> {
  readonly prefix: string
  private readonly storage: () => Store | null
  private readonly valid: Valid<D>
  // Was der Browser nicht speichern wollte (voll oder gesperrt): nur bis zum Neuladen da
  private readonly memory = new Map<string, SentDraft<D>>()
  // In diesem Tab zurückgeholte Geschäfte pro Eintrag, solange sie im Entwurf stehen (keepTaken); weg
  // fallen sie erst mit dem neuen Speichern
  private readonly taken = new Map<string, Set<string>>()
  private readonly listeners = new Set<() => void>()
  private cached: SentDraft<D>[] | null = null

  constructor(storage: () => Store | null, prefix: string, valid: Valid<D>) {
    this.storage = storage
    this.prefix = prefix
    this.valid = valid
  }

  private open(): Store | null {
    try {
      return this.storage()
    } catch {
      return null
    }
  }

  // Neuste zuerst; räumt auf, was zu alt oder unlesbar ist (zu viel: surplus)
  list = (): SentDraft<D>[] => {
    if (this.cached) return this.cached
    const all = new Map(this.memory)
    const s = this.open()
    const bad: string[] = []
    if (s) {
      try {
        for (let i = 0; i < s.length; i++) {
          const key = s.key(i)
          if (!key?.startsWith(this.prefix) || all.has(key)) continue
          const e = parseSent(key, s.getItem(key), this.valid)
          if (e) all.set(key, e)
          else bad.push(key)
        }
      } catch {
        // nicht lesbar: es bleibt, was im Speicher der Seite steht
      }
    }
    const sorted = [...all.values()].sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
    const from = Date.now() - MAX_SENT_DAYS * 86_400_000
    const keep = sorted.filter((e) => Date.parse(e.at) >= from)
    for (const key of [...bad, ...sorted.filter((e) => !keep.includes(e)).map((e) => e.key)]) this.drop(key)
    this.cached = keep
    return keep
  }

  // Aufbewahren; false: nur im Speicher der Seite, ein Neuladen verlöre den Entwurf
  put(e: SentDraft<D>): boolean {
    const ok = this.write(e)
    if (!ok) this.memory.set(e.key, e)
    this.changed()
    return ok || this.has(e.key)
  }

  private write({ key, ...rest }: SentDraft<D>): boolean {
    try {
      const s = this.open()
      if (!s) return false
      s.setItem(key, JSON.stringify(rest))
      this.memory.delete(key)
      return true
    } catch {
      return false
    }
  }

  // Vielleicht ist jetzt Platz für das, was vorher nicht hineinging. Meldet nur einen Erfolg: Die beiden
  // Ansichten stossen sich gegenseitig an (EditorRoot.tsx)
  retry = (): void => {
    if ([...this.memory.values()].filter((e) => this.write(e)).length) this.changed()
  }

  // Nach dem Senden: aufbewahren und erst dann aus älteren Kopien nehmen, was jetzt hier liegt, und
  // löschen, was über der Grenze ist (next: aus surplus). gone: deswegen weggefallen
  send(e: SentDraft<D>, next: readonly SentDraft<D>[]): { stored: boolean; gone: SentDraft<D>[] } {
    const gone: SentDraft<D>[] = []
    const stored = this.put(e)
    if (!stored) return { stored, gone }
    this.resent(Object.keys(e.draft))
    for (const old of next) {
      if (this.list().length <= MAX_SENT) break
      this.remove(old.key)
      gone.push(old)
    }
    return { stored, gone }
  }

  remove(key: string): void {
    this.drop(key)
    this.retry()
    this.changed()
  }

  // Nur, was noch da ist: Hat ein anderer Tab den Entwurf gelöscht oder neu gesendet, bleibt er weg
  markRed(key: string): void {
    if (this.list().find((x) => x.key === key)?.red !== undefined) return
    this.cached = null
    const e = this.list().find((x) => x.key === key)
    if (e && !e.red) this.put({ ...e, red: true })
    else this.changed()
  }

  take(key: string, ids: readonly string[]): void {
    this.taken.set(key, new Set([...(this.taken.get(key) ?? []), ...ids]))
  }

  isTaken(key: string, id: string): boolean {
    return this.taken.get(key)?.has(id) ?? false
  }

  // Nach jeder Änderung am Entwurf: Was nicht mehr darin steht («Rückgängig», «Verwerfen», «Neuen
  // Stand laden»), gilt nicht mehr als zurückgeholt, auch wenn das Geschäft später neu dazukommt.
  keepTaken(draftIds: readonly string[]): void {
    for (const [key, taken] of this.taken) this.taken.set(key, new Set([...taken].filter((id) => draftIds.includes(id))))
  }

  // Neu gespeichert: Zurückgeholtes liegt jetzt im neuen Eintrag. Was nicht mitging, bleibt.
  resent(ids: readonly string[]): void {
    this.cached = null
    for (const [key, taken] of [...this.taken]) {
      if (![...taken].some((id) => ids.includes(id))) continue
      const e = this.list().find((x) => x.key === key)
      const draft = Object.fromEntries(Object.entries(e?.draft ?? {}).filter(([id]) => !taken.has(id) || !ids.includes(id)))
      if (e && Object.keys(draft).length) this.put({ ...e, draft })
      else this.remove(key)
    }
  }

  // Etwas liegt nur im Speicher der Seite (eine ältere Fassung im Browser zählt als aufbewahrt)
  unsaved = (): boolean => [...this.memory.keys()].some((key) => !this.has(key))

  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn)
    return () => this.listeners.delete(fn)
  }

  // Auch nach einem Ereignis «storage» aus einem anderen Tab
  changed = (): void => {
    this.cached = null
    for (const fn of this.listeners) fn()
  }

  private has(key: string): boolean {
    try {
      return (this.open()?.getItem(key) ?? null) !== null
    } catch {
      return false
    }
  }

  private drop(key: string): void {
    this.memory.delete(key)
    this.taken.delete(key)
    try {
      this.open()?.removeItem(key)
    } catch {
      // ohne Speicher gibt es nichts zu löschen
    }
  }
}

const local = () => (typeof localStorage === 'undefined' ? null : localStorage)
export const kiStore = (storage: () => Store | null) => new SentStore(storage, SENT_PREFIX, validDraft)
export const sentStore = kiStore(local)
