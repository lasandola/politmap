// Seitentexte im Editor: Stand beim Laden, was gesendet ist und worauf eine Änderung beruht, dazu
// «Zurückholen» eines gesendeten Entwurfs, dessen Lauf rot endete (docs/inhalte.md, «Gesendeter
// Entwurf der Seitentexte»). Ohne React und ohne DOM, damit scripts/page-texts.test.mjs es prüft.
import { type ContentLang, type ContentSchema, type PageSchema, LANGS } from '../content/rules.ts'
import { type PagesDraft, changedPages, fileHash, pagesDraft } from './draft.ts'
import type { RunInfo } from './kiModel.ts'
import { type Doc, getAt, setText, textFields } from './model.ts'
import { type LeftWhy, type SentDraft, PAGES_PREFIX, SentStore, isObj, isStrs, sentState } from './sentStore.ts'

export interface PageChange {
  path: string
  label: string
  lang?: ContentLang // fehlt bei Änderungen an der Liste selbst
  text: string
}

// Eine Seite in einem gesendeten Entwurf. from: Hash jedes Stands, aus dem der Text entstanden ist
// (geladen, dazwischen Gesendetes). Liegt einer davon auf der Website, überschreibt der ganze Text
// nichts Fremdes. hash: der gesendete Text selbst.
export interface PageSent {
  from: string[]
  hash: string
  doc: Doc
  changes: PageChange[]
}
export type SentPages = SentDraft<PageSent>

function validPages(x: unknown): x is Record<string, PageSent> {
  if (!isObj(x) || !Object.keys(x).length) return false
  return Object.values(x).every(
    (d) =>
      isObj(d) &&
      isStrs(d.from) &&
      typeof d.hash === 'string' &&
      isObj(d.doc) &&
      Array.isArray(d.changes) &&
      d.changes.every((c) => isObj(c) && typeof c.path === 'string' && typeof c.label === 'string' && typeof c.text === 'string' && (c.lang === undefined || (LANGS as readonly unknown[]).includes(c.lang))),
  )
}

export const pagesStore = (storage: ConstructorParameters<typeof SentStore>[0]) => new SentStore<PageSent>(storage, PAGES_PREFIX, validPages)
export const sentPages = pagesStore(() => (typeof localStorage === 'undefined' ? null : localStorage))

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
const uniq = (list: string[]) => [...new Set(list)]
const idOf = (path: string) => /\[([^\]]+)\]/.exec(path)?.[1]

// Was sich an einer Seite geändert hat: jedes Textfeld pro Sprache, dazu gelöschte und umgestellte Einträge
export function pageChanges(page: PageSchema, before: Doc, after: Doc): PageChange[] {
  const out: PageChange[] = []
  const label = (path: string, text: string) => (idOf(path) ? `${text} (${idOf(path)})` : text)
  const now = textFields(page, after)
  for (const { path, field } of now) {
    const a = getAt(before, path) as Record<ContentLang, string> | undefined
    const b = getAt(after, path) as Record<ContentLang, string>
    for (const lang of LANGS) if (a?.[lang] !== b[lang]) out.push({ path, label: label(path, field.label), lang, text: b[lang] })
  }
  for (const [path, field] of Object.entries(page.fields)) {
    if (field.kind !== 'list' && field.kind !== 'cards') continue
    const ids = (doc: Doc) => ((getAt(doc, path) as { id: string }[] | undefined) ?? []).map((x) => x.id)
    const [a, b] = [ids(before), ids(after)]
    for (const id of a) if (!b.includes(id)) out.push({ path: `${path}[${id}]`, label: `${field.label} (${id})`, text: 'gelöscht' })
    if (!same(a.filter((id) => b.includes(id)), b.filter((id) => a.includes(id)))) out.push({ path, label: field.label, text: 'Reihenfolge geändert' })
  }
  return out
}

interface Step extends PageSent {
  key: string
  at: string
  run: number | null
  adopted: boolean
}

// Offenes Feld in der Vorschau. text: getippt und noch nicht übernommen, sonst null
export interface OpenField {
  page: string
  path: string
  lang: ContentLang
  text: () => string | null
  onTake: () => void
}

// Was aus einem gesendeten Entwurf in diesem Tab geworden ist; kept: liegt noch im Browser
export interface Dropped {
  key: string
  kept: boolean
  reset: string[]
  inside: string[]
}

// So lange sperrt ein offener Lauf eine Seite; danach fragt auch niemand mehr nach (useSent)
const LOCK_MS = 60 * 60_000

export class PageTexts {
  // docs: dieselben Objekte, die die Kataloge lesen; sie werden nur in place geändert
  readonly docs: Record<string, Doc>
  readonly ids: string[]
  // Stand, mit dem docs verglichen wird: zuletzt Gesendetes, dessen Lauf nicht rot ist, sonst Geladenes
  readonly originals: Record<string, Doc>
  sending = false
  private readonly schema: ContentSchema
  private readonly loaded: Record<string, Doc>
  private readonly steps: Record<string, Step[]> = {} // in diesem Tab gesendet, älteste zuerst
  private readonly roots: Record<string, string[]> = {} // Herkunft eines zurückgeholten Texts
  // Vor dem Neuladen oder in einem anderen Tab gesendet: noch offen, und was davon übernommen ist
  private readonly foreign = new Map<string, SentPages>()
  private readonly ahead: Record<string, PageSent> = {}
  private readonly hashes: Record<string, string> = {} // Hash von loaded
  readonly ready: Promise<void>
  private field: OpenField | null = null

  constructor(schema: ContentSchema, docs: Record<string, Doc>) {
    this.schema = schema
    this.docs = docs
    this.ids = Object.keys(schema.pages)
    this.loaded = clone(docs)
    this.originals = clone(docs)
    this.ready = Promise.all(this.ids.map(async (p) => (this.hashes[p] = await fileHash(this.loaded[p])))).then(() => undefined)
  }

  // Offenes Feld anmelden; die Rückgabe schliesst es und übernimmt Getipptes, ausser nach dropField
  openField(f: OpenField): () => void {
    this.field = f
    return () => {
      if (this.field !== f) return
      this.takeField()
      this.field = null
    }
  }

  // «Abbrechen» und «Verwerfen»: Getipptes gilt nicht
  dropField() {
    this.field = null
  }

  // Dieselbe Stelle und Sprache wird in der Leiste bearbeitet: Getipptes übernehmen und schliessen, sonst
  // überschriebe es später das Neuere. true: Das Feld war offen
  closeField(page: string, path: string, lang: ContentLang): boolean {
    const f = this.field
    if (!f || f.page !== page || f.path !== path || f.lang !== lang) return false
    this.takeField()
    this.field = null
    return true
  }

  // Getipptes in den Entwurf nehmen (pages: nur, wenn das Feld auf einer dieser Seiten steht)
  private takeField(pages: readonly string[] = this.ids) {
    const f = this.field
    const text = f && pages.includes(f.page) ? f.text() : null
    if (!f || text === null || !getAt(this.docs[f.page], f.path)) return
    setText(this.docs[f.page], f.path, f.lang, text)
    f.onTake()
  }

  // Etwas ist nicht gesendet: geändert oder im offenen Feld getippt
  unsent(): boolean {
    return this.changed().length > 0 || (this.field?.text() ?? null) !== null
  }

  changed(): string[] {
    return changedPages(this.docs, this.originals, this.ids)
  }

  // Der Text einer Seite fällt auf doc zurück, im selben Objekt
  private fill(p: string, doc: Doc) {
    for (const k of Object.keys(this.docs[p])) delete this.docs[p][k]
    Object.assign(this.docs[p], clone(doc))
  }

  // Rumpf für POST api/publish und die Kopie dazu, vom Stand jetzt: Was während des Sendens dazukommt,
  // bleibt eine Änderung
  async prepare(): Promise<{ body: PagesDraft; draft: Record<string, PageSent> }> {
    const pages = this.changed()
    const docs = { ...this.docs, ...Object.fromEntries(pages.map((p) => [p, clone(this.docs[p])])) }
    const originals = { ...this.originals }
    const start = pages.map((p) => {
      const steps = this.steps[p] ?? []
      return { p, last: steps.at(-1), root: this.roots[p] ?? [], old: steps.findLast((s) => s.adopted)?.doc ?? this.loaded[p] }
    })
    const body = await pagesDraft(docs, originals, this.ids)
    const draft: Record<string, PageSent> = {}
    for (const { p, last, root, old } of start) {
      const from = uniq([...root, ...(last ? [...last.from, last.hash] : [await fileHash(this.loaded[p])])])
      draft[p] = { from, hash: await fileHash(docs[p]), doc: docs[p], changes: pageChanges(this.schema.pages[p], old, docs[p]) }
    }
    return { body, draft }
  }

  // adopted: lokal gespeichert, ohne Lauf
  sent({ key, at, run, draft }: SentPages, adopted = false) {
    for (const [p, d] of Object.entries(draft)) {
      this.steps[p] = [...(this.steps[p] ?? []), { ...d, key, at, run, adopted }]
      this.originals[p] = clone(d.doc)
      delete this.roots[p]
    }
  }

  private own(key: string): boolean {
    return Object.values(this.steps).some((l) => l.some((s) => s.key === key))
  }

  // Gesendetes, dessen Ausgang dieser Tab noch nicht kennt, auch wenn der Eintrag im Browser weg ist
  pending(): SentPages[] {
    const out = new Map(this.foreign)
    for (const [p, l] of Object.entries(this.steps))
      for (const { key, at, run, adopted, ...d } of l) if (!adopted) out.set(key, { key, at, run, draft: { ...out.get(key)?.draft, [p]: d } })
    return [...out.values()]
  }

  // Stand der Läufe auf diesen Tab anwenden. Grün: gilt als Stand. Rot: drop. Fehlt der Eintrag im Browser
  // (in einem anderen Tab gelöscht, neu gesendet oder grün), entscheidet der Lauf; bleibt der unbekannt, gilt
  // das Gesendete nicht mehr. entries: aufbewahrte Entwürfe
  reconcile(entries: readonly SentPages[], seen: RunInfo[] | null, now: number, absent: readonly number[] = []): { adopted: string[]; dropped: Dropped[] } {
    const out = { adopted: [] as string[], dropped: [] as Dropped[] }
    for (const e of entries) if (!this.own(e.key) && sentState(e, seen, now, absent) === 'offen') this.foreign.set(e.key, e)
    for (const e of this.pending()) {
      const entry = entries.find((x) => x.key === e.key)
      const state = sentState(entry ?? e, seen, now, absent)
      if (state === 'offen') continue
      const mine = this.own(e.key)
      this.foreign.delete(e.key)
      if (state === 'übernommen') {
        for (const s of Object.values(this.steps).flat()) if (s.key === e.key) s.adopted = true
        if (!mine) Object.assign(this.ahead, e.draft)
        out.adopted.push(...Object.keys(e.draft))
      } else if (mine && (state === 'abgelehnt' || !entry)) {
        const gone = this.drop(e.key)
        if (gone) out.dropped.push({ key: e.key, kept: !!entry, ...gone })
      }
    }
    return { adopted: uniq(out.adopted), dropped: out.dropped }
  }

  // Gesperrt: Die Seite ist ausserhalb dieses Tabs gesendet, hier steht noch der Text davor. Was jetzt
  // gesendet würde, lehnte der Workflow ab. «neu»: schon übernommen, erst neu laden. open: offene Entwürfe
  lock(p: string, open: readonly SentPages[], now: number): 'offen' | 'neu' | null {
    const base = this.steps[p]?.at(-1)?.hash ?? this.hashes[p]
    const older = (d?: PageSent) => !!d && d.hash !== base && (!base || d.from.includes(base))
    if ([...this.foreign.values(), ...open.filter((e) => !this.own(e.key))].some((e) => now - Date.parse(e.at) < LOCK_MS && older(e.draft[p]))) return 'offen'
    return older(this.ahead[p]) ? 'neu' : null
  }

  // Lauf rot: Das Gesendete gilt nicht mehr als Stand. Eine Seite ohne neue Bearbeitung zeigt wieder den
  // Text von vorher (reset); mit neuer Bearbeitung bleibt alles stehen, samt Gesendetem (inside).
  // null: nicht in diesem Tab gesendet oder schon erledigt
  drop(key: string): { reset: string[]; inside: string[] } | null {
    const out = { reset: [] as string[], inside: [] as string[] }
    this.takeField(this.ids.filter((p) => this.steps[p]?.some((s) => s.key === key)))
    let hit = false
    for (const p of this.ids) {
      const steps = this.steps[p] ?? []
      const step = steps.find((s) => s.key === key)
      if (!step) continue
      hit = true
      this.steps[p] = steps.filter((s) => s !== step)
      if (step !== steps.at(-1)) continue // Neueres ist unterwegs und enthält diesen Text
      const old = this.originals[p]
      this.originals[p] = clone(this.steps[p].at(-1)?.doc ?? this.loaded[p])
      if (same(this.docs[p], old)) {
        this.fill(p, this.originals[p])
        out.reset.push(p)
      } else if (!same(this.docs[p], this.originals[p])) {
        this.roots[p] = [...step.from, step.hash]
        out.inside.push(p)
      }
    }
    return hit ? out : null
  }

  // hash (Website) ist ein Stand von vor dem zuletzt Übernommenen: der geladene oder ein dazwischen gesendeter
  isOld(p: string, hash: string | undefined): boolean {
    const own = this.steps[p]?.findLast((s) => s.adopted)
    const other = this.ahead[p]
    const last = other && (!own || other.from.includes(own.hash)) ? other : own
    if (!hash || hash === last?.hash) return false
    return hash === this.hashes[p] || !!last?.from.includes(hash)
  }

  discard() {
    for (const p of this.ids) this.fill(p, this.originals[p])
    this.settle()
  }

  // Nach jeder Änderung: Eine Seite ohne Änderung hat keine Herkunft mehr
  settle() {
    const changed = this.changed()
    for (const p of Object.keys(this.roots)) if (!changed.includes(p)) delete this.roots[p]
  }

  // «Zurückholen»: nur Seiten ohne eigene Änderung, deren Stand der Text kennt. site: Hashes auf der
  // Website; elsewhere: noch in einem anderen gesendeten Entwurf
  async recall(e: SentPages, site: Record<string, string>, elsewhere: (p: string) => boolean): Promise<{ taken: string[]; left: { id: string; why: LeftWhy }[] }> {
    const mine = Object.keys(e.draft).filter((p) => this.ids.includes(p))
    await this.ready
    const loaded = this.hashes
    this.takeField(mine)
    const inside = this.drop(e.key)?.inside ?? []
    const changed = this.changed()
    const why = (p: string): LeftWhy | null => {
      const d = e.draft[p]
      if (!mine.includes(p) || !site[p]) return 'geändert'
      if (changed.includes(p)) return 'im Entwurf'
      if (elsewhere(p)) return 'gesendet'
      if (site[p] === d.hash) return 'online'
      const steps = this.steps[p] ?? []
      if (![loaded[p], ...steps.map((s) => s.hash)].includes(site[p])) return d.from.includes(site[p]) ? 'neuer Stand' : 'geändert'
      return d.from.includes(steps.at(-1)?.hash ?? loaded[p]) ? null : 'geändert'
    }
    const taken = [...inside]
    const left: { id: string; why: LeftWhy }[] = []
    for (const p of Object.keys(e.draft)) {
      if (inside.includes(p)) continue
      const no = why(p)
      if (no) left.push({ id: p, why: no })
      else {
        this.fill(p, e.draft[p].doc)
        this.roots[p] = [...e.draft[p].from, e.draft[p].hash]
        taken.push(p)
      }
    }
    return { taken, left }
  }
}
