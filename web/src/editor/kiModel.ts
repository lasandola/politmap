// Datenmodell der Ansicht «KI-Texte» im Editor (Dashboard, docs/inhalte.md): Daten aus
// GET api/ki-texte lesen, zählen und filtern, Freigaben, Ablehnungen und Bearbeitungen als
// Entwurf sammeln (POST api/publish, Teil `businesses`) und Läufe beschreiben (POST api/lauf).
// Ohne React und ohne DOM, damit scripts/ki-model.test.mjs es prüfen kann. Die Regeln selbst
// (welche Textart erscheint) rechnet die Pipeline; hier steht nur, was die Oberfläche anbietet.

export const KINDS = ['teaser', 'summary', 'summaryEasy'] as const
export type Kind = (typeof KINDS)[number]
export const LANGS = ['de', 'fr', 'it'] as const
export type Lang = (typeof LANGS)[number]

export const KIND_LABEL: Record<Kind, string> = { teaser: 'Kurztext', summary: 'Zusammenfassung', summaryEasy: 'Einfache Sprache' }

// Zustand eines Geschäfts (Kacheln, Balken) und einer Textart (Statusfelder)
export type BizState = 'ganz' | 'teil' | 'nichts' | 'quelle' | 'abgelehnt' | 'ohne' | 'offen'
export type KindState = 'freigegeben' | 'hand' | 'gesperrt' | 'fehlt' | 'abgelehnt' | 'ohne' | 'offen'

// Reihenfolge der Kacheln und des Balkens; «always»: Kachel auch bei null
export const GROUPS: { key: BizState; label: string; always?: boolean }[] = [
  { key: 'ganz', label: 'Ganz freigegeben', always: true },
  { key: 'teil', label: 'Teilweise freigegeben', always: true },
  { key: 'nichts', label: 'Nichts freigegeben', always: true },
  { key: 'quelle', label: 'Quelle geändert' },
  { key: 'abgelehnt', label: 'Abgelehnt' },
  { key: 'ohne', label: 'Zu wenig amtlicher Text', always: true },
  { key: 'offen', label: 'Noch ohne Text' },
]

// Wortlaut nach den Entscheiden vom 16.12.2026: «freigegeben», nie «frei»
export const STATE_LABEL: Record<KindState, string> = {
  freigegeben: 'freigegeben',
  hand: 'von Hand freigegeben',
  gesperrt: 'gesperrt',
  fehlt: 'fehlt',
  abgelehnt: 'abgelehnt',
  ohne: 'zu wenig amtlicher Text',
  offen: 'noch ohne Text',
}

export interface Sentence {
  text: string
  facts?: string[]
}
export interface Fact {
  quote?: string
  statement?: string
  field?: string | null
  lang?: string | null
}
export interface Finding {
  check: string
  label?: string
  level: string
  hard?: boolean
  // Harter Befund, überall wo er gilt von Hand übersteuert (`hard` bleibt). Die Anzeige rechnet
  // pro Textart und Sprache (overriddenIn), nicht aus diesem Wert
  overridden?: boolean
  source?: string
  lang?: Lang | null
  kind?: Kind | null
  sentence?: number | null
  detail?: string | null
}
// Übersteuerte harte Regeln pro Sprache (Freigabe von Hand mit override, seit config/texts.yaml 0.19.0)
export type Overrides = Partial<Record<Lang, string[]>>
export interface KindInfo {
  state: KindState
  online?: boolean
  why: string[]
  langs: Record<Lang, KindState>
  // gültig übersteuert: nur Sprachen mit gültiger Freigabe von Hand (Hash passt)
  overridden: Overrides
}
export interface ReviewKind {
  status: 'approved' | 'rejected'
  date?: string | null
  languages?: Lang[]
  overrides?: Overrides
  edited?: Lang[]
}
export interface Review {
  status?: string
  kinds?: Partial<Record<Kind, ReviewKind>>
}
export interface HistoryEntry {
  what: string
  date?: string | null
  detail?: string | null
}
export interface Business {
  id: number
  number: string | null
  title: string | null
  sessions: number[]
  url: string | null
  fileHash: string | null
  state: BizState
  error: string | null
  kinds: Record<Kind, KindInfo>
  texts: Partial<Record<Lang, Partial<Record<Kind, Sentence[]>>>>
  facts: Record<string, Fact>
  findings: Finding[]
  review: Review | null
  history: HistoryEntry[]
  previous: Partial<Record<Kind, { text: string }[]>> | null
}
export interface KiData {
  generatedAt: string | null
  commit: string | null
  configVersion: string | null
  sessions: Record<string, string>
  labels: Record<string, string>
  hard: string[]
  businesses: Business[]
}

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x)
const strs = (x: unknown): string[] => (Array.isArray(x) ? x.filter((s): s is string => typeof s === 'string') : [])
function overridesOf(x: unknown): Overrides {
  const out: Overrides = {}
  if (!isObj(x)) return out
  for (const l of LANGS) {
    const checks = strs(x[l])
    if (checks.length) out[l] = checks
  }
  return out
}

// Fehlende Teile ergänzen: Geschäfte ohne Datei haben nur Nummer, Titel und Sessionen
export function normalize(raw: unknown): KiData {
  if (!isObj(raw) || !Array.isArray(raw.businesses)) throw new Error('Unerwartetes Format: businesses fehlt')
  const businesses: Business[] = []
  for (const b of raw.businesses as unknown[]) {
    if (!isObj(b) || typeof b.id !== 'number') continue
    const state = (typeof b.state === 'string' ? b.state : 'offen') as BizState
    const kinds = {} as Record<Kind, KindInfo>
    for (const k of KINDS) {
      const ki = isObj(b.kinds) && isObj(b.kinds[k]) ? (b.kinds[k] as Record<string, unknown>) : {}
      const ks = (typeof ki.state === 'string' ? ki.state : state === 'ohne' ? 'ohne' : 'offen') as KindState
      const langs = {} as Record<Lang, KindState>
      for (const l of LANGS) langs[l] = (isObj(ki.langs) && typeof ki.langs[l] === 'string' ? ki.langs[l] : ks) as KindState
      kinds[k] = { state: ks, online: typeof ki.online === 'boolean' ? ki.online : undefined, why: strs(ki.why), langs, overridden: overridesOf(ki.overridden) }
    }
    businesses.push({
      id: b.id,
      number: typeof b.number === 'string' ? b.number : null,
      title: typeof b.title === 'string' ? b.title : null,
      sessions: Array.isArray(b.sessions) ? b.sessions.filter((s): s is number => typeof s === 'number') : [],
      url: typeof b.url === 'string' && /^https:\/\//.test(b.url) ? b.url : null,
      fileHash: typeof b.fileHash === 'string' && /^[a-f0-9]{64}$/.test(b.fileHash) ? b.fileHash : null,
      state,
      error: typeof b.error === 'string' && b.error ? b.error : null,
      kinds,
      texts: isObj(b.texts) ? (b.texts as Business['texts']) : {},
      facts: isObj(b.facts) ? (b.facts as Business['facts']) : {},
      findings: Array.isArray(b.findings) ? (b.findings as Finding[]).filter((f) => isObj(f) && typeof f.check === 'string') : [],
      review: isObj(b.review) ? (b.review as Review) : null,
      history: Array.isArray(b.history) ? (b.history as HistoryEntry[]).filter(isObj) : [],
      previous: isObj(b.previous) ? (b.previous as Business['previous']) : null,
    })
  }
  return {
    generatedAt: typeof raw.generatedAt === 'string' ? raw.generatedAt : null,
    commit: typeof raw.commit === 'string' ? raw.commit : null,
    configVersion: typeof raw.configVersion === 'string' ? raw.configVersion : null,
    sessions: isObj(raw.sessions) ? (Object.fromEntries(Object.entries(raw.sessions).filter(([, v]) => typeof v === 'string')) as Record<string, string>) : {},
    labels: isObj(raw.labels) ? (raw.labels as Record<string, string>) : {},
    hard: strs(raw.hard),
    businesses: sortBusinesses(businesses),
  }
}

// Was zu tun ist zuerst: nichts freigegeben, dann geänderte Quelle, …; darin neuste Session zuerst
const ORDER: Record<BizState, number> = { nichts: 0, quelle: 1, teil: 2, abgelehnt: 3, ohne: 4, ganz: 5, offen: 6 }
export function sortBusinesses(list: Business[]): Business[] {
  const newest = (b: Business) => (b.sessions.length ? Math.max(...b.sessions) : 0)
  return [...list].sort(
    (a, b) => (ORDER[a.state] ?? 9) - (ORDER[b.state] ?? 9) || newest(b) - newest(a) || (a.number ?? '').localeCompare(b.number ?? '') || a.id - b.id,
  )
}

// Sessionen neuste zuerst
export function sessionIds(data: KiData): string[] {
  return Object.keys(data.sessions).sort((a, b) => Number(b) - Number(a))
}

// Session-Wahl im Kopf: «Alle» (alle Geschäfte im Dashboard, über alle Legislaturen) zuerst und
// vorgewählt, dann «Aktuelle Session» (die neuste Session in den Daten)
export interface ScopeOption {
  value: string // «alle» oder Session-ID
  label: string
  name?: string // Name der Session
}
export function scopeOptions(data: KiData): ScopeOption[] {
  const newest = sessionIds(data)[0]
  const out: ScopeOption[] = [{ value: 'alle', label: 'Alle' }]
  if (newest) out.push({ value: newest, label: 'Aktuelle Session', name: data.sessions[newest] })
  return out
}

// Gewählte Session-Wahl; unbekannte Werte gelten als «Alle»
export function scopeOf(data: KiData, session: string): string {
  return scopeOptions(data).some((o) => o.value === session) ? session : 'alle'
}

// Legislaturen eines Geschäfts aus seinen Sessionen (Session-ID // 100), älteste zuerst
export function legislatures(b: Business): number[] {
  return [...new Set(b.sessions.map((s) => Math.floor(s / 100)))].sort((x, y) => x - y)
}

// «der 52. Legislatur», «der 52. und 53. Legislatur»; ohne Session leer
export function legislatureText(b: Business): string {
  const legs = legislatures(b).map((l) => `${l}.`)
  if (!legs.length) return ''
  const list = legs.length === 1 ? legs[0] : `${legs.slice(0, -1).join(', ')} und ${legs.at(-1)}`
  return `der ${list} Legislatur`
}

export interface Filter {
  session: string // Session-ID oder «alle»
  sub: string // in «alle»: eine Session oder leer
  group: BizState | ''
  why: string
  q: string
}

export function inSession(b: Business, f: Pick<Filter, 'session' | 'sub'>): boolean {
  if (f.session === 'alle') return !f.sub || b.sessions.includes(Number(f.sub))
  return b.sessions.includes(Number(f.session))
}

// Gründe für den Filter «Grund»: Gründe der Textarten und der Fehler des Geschäfts
export function reasons(b: Business): string[] {
  const out = new Set<string>()
  for (const k of KINDS) for (const w of b.kinds[k].why) out.add(w)
  if (b.error) out.add('zu wenig amtlicher Text')
  return [...out]
}

// Kurzer Grund für die Tabelle
export function reasonLine(b: Business): string {
  if (b.error) return b.error
  return [...new Set(KINDS.flatMap((k) => b.kinds[k].why))].join(' · ')
}

export function counts(list: Business[]): Record<BizState, number> {
  const c = Object.fromEntries(GROUPS.map((g) => [g.key, 0])) as Record<BizState, number>
  for (const b of list) c[b.state] = (c[b.state] ?? 0) + 1
  return c
}

export function percent(n: number, total: number): number {
  return total ? Math.round((n / total) * 100) : 0
}

export function filterList(list: Business[], f: Filter): Business[] {
  const q = f.q.trim().toLowerCase()
  return list.filter(
    (b) =>
      inSession(b, f) &&
      (!f.group || b.state === f.group) &&
      (!f.why || reasons(b).includes(f.why)) &&
      (!q || (b.number ?? '').toLowerCase().includes(q) || String(b.id).includes(q) || (b.title ?? '').toLowerCase().includes(q)),
  )
}

// Gründe mit Anzahl, häufigste zuerst
export function reasonOptions(list: Business[]): [string, number][] {
  const c = new Map<string, number>()
  for (const b of list) for (const w of reasons(b)) c.set(w, (c.get(w) ?? 0) + 1)
  return [...c.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}

export function sentencesOf(b: Business, kind: Kind, lang: Lang): Sentence[] {
  return b.texts[lang]?.[kind] ?? []
}

// --- Befunde ------------------------------------------------------------------------------

const isFail = (f: Finding) => f.level === 'fail'

// Harte Befunde, die für die Textart in dieser Sprache gelten: an (Textart, Sprache), an der
// Textart ohne Sprache, oder am ganzen Geschäft (ohne Textart); auch schon übersteuerte, denn
// eine neue Freigabe der Sprache ersetzt ihr Übersteuern
export function hardFindings(b: Business, kind: Kind, lang: Lang): Finding[] {
  return b.findings.filter((f) => isFail(f) && f.hard && (f.kind == null || (f.kind === kind && (f.lang == null || f.lang === lang))))
}

// Harter Befund, in dieser Textart und Sprache von Hand übersteuert (docs/texte.md, «Übersteuert
// erkennen»): an der Textart K, wenn sein check in kinds[K].overridden seiner Sprache steht (ohne
// Sprache: der gewählten); ohne Textart, wenn er dort in jeder Sprache steht. Pro Textart gerechnet,
// nicht aus findings[].overridden (das gilt nur, wenn er überall übersteuert ist). Regeln aus
// NO_OVERRIDE sind nie übersteuert.
export function overriddenIn(b: Business, f: Finding, kind: Kind, lang: Lang): boolean {
  if (!isFail(f) || !f.hard || NO_OVERRIDE.includes(f.check)) return false
  const over = b.kinds[kind].overridden
  if (f.kind == null) return LANGS.every((l) => over[l]?.includes(f.check))
  return f.kind === kind && !!over[f.lang ?? lang]?.includes(f.check)
}

export function sentenceFindings(b: Business, kind: Kind, lang: Lang, n: number): Finding[] {
  return b.findings.filter((f) => f.kind === kind && f.lang === lang && f.sentence === n)
}

// Befunde ohne Satz: an der Textart in dieser Sprache oder ohne Sprache, und am ganzen Geschäft
export function wholeFindings(b: Business, kind: Kind, lang: Lang): Finding[] {
  return b.findings.filter((f) => f.sentence == null && (f.kind == null || (f.kind === kind && (f.lang == null || f.lang === lang))))
}

export function findingLabel(f: Finding, labels: Record<string, string>): string {
  return f.label || labels[f.check] || f.check
}

// --- Entwurf (Spec 6) -------------------------------------------------------------------------

export type Action = { kind: Kind; action: 'approve'; languages: Lang[]; override?: Overrides } | { kind: Kind; action: 'reject' } | { kind: Kind; action: 'reset' }
export type Edit = { kind: Kind; lang: Lang; sentence: number; text: string; facts: string[] } | { kind: Kind; lang: Lang; sentence: number; delete: true }
export interface BizDraft {
  base: string
  actions: Action[]
  edits: Edit[]
}
export type Draft = Record<string, BizDraft>

export const ACTION_LABEL: Record<Action['action'], string> = { approve: 'freigeben', reject: 'ablehnen', reset: 'Eingriff aufheben' }

// Eingriff aus der Datei: approved oder rejected in review.kinds
export function intervention(b: Business, kind: Kind): ReviewKind | null {
  return b.review?.kinds?.[kind] ?? null
}

// Freigeben, Ablehnen und Bearbeiten nur mit Datei und Text; bei geänderter Quelle oder
// abgelehntem Geschäft hilft nur «von Grund auf neu schreiben lassen»
export function canAct(b: Business): boolean {
  return !!b.fileHash && (b.state === 'ganz' || b.state === 'teil' || b.state === 'nichts')
}

// Einträge im Verlauf des Dashboards (docs/texte.md, Dashboard-Daten: history.what)
const HIST_AI = 'KI-Prüfung'
const HIST_UNTRANSLATED = 'nicht übersetzt'

// «Neu schreiben lassen» (force rewrite, docs/texte.md «Erzwungene Läufe»): gleiche Bedingungen
// wie rewrite_kinds in pipeline/texts/generate.py, soweit die Dashboard-Daten sie zeigen. Nur
// für eine Textart, die nicht freigegeben ist (gesperrt oder fehlt) und keinen Eingriff hat;
// review.status unreviewed, kein Fehler, KI-Prüfung vorhanden und für jede Textart ohne Eingriff
// aktuell, jeder Befund fail an einer Textart. Nicht übersetzt (deutsche Fassung gesperrt):
// ohne KI-Prüfung, mit Regelbefund fail in de, jeder an einer Textart. null: nichts zu sagen
// (freigegeben, abgelehnt oder ein anderer Weg gilt, z. B. bei geänderter Quelle).
export interface RewriteOption {
  allowed: boolean
  reason: string | null
}
export function rewriteOption(b: Business, kind: Kind, labels: Record<string, string> = {}): RewriteOption | null {
  const st = b.kinds[kind].state
  if (!canAct(b) || (st !== 'gesperrt' && st !== 'fehlt')) return null
  const no = (reason: string): RewriteOption => ({ allowed: false, reason })
  const label = KIND_LABEL[kind]
  if (intervention(b, kind)) return no(`«${label}» hat einen Eingriff von Hand (Freigabe); eine solche Textart ändert kein Lauf. Zuerst «Eingriff aufheben» speichern.`)
  if ((b.review?.status ?? 'unreviewed') !== 'unreviewed') return no('Das Geschäft ist als geprüft markiert; kein Modell ändert es.')
  const fails = b.findings.filter(isFail)
  const names = (list: Finding[]) => [...new Set(list.map((f) => `«${findingLabel(f, labels)}»`))].join(', ')
  const whole = (list: Finding[]) => {
    const loose = list.filter((f) => f.kind == null)
    return loose.length ? no(`${names(loose)} hängt am ganzen Geschäft, nicht an einer Textart; neu schreiben behebt das nicht.`) : null
  }
  const hasAi = b.history.some((h) => h.what === HIST_AI)
  if (b.history.some((h) => h.what === HIST_UNTRANSLATED)) {
    if (hasAi) return no('Die deutsche Fassung ist nicht übersetzt, aber schon KI-geprüft; so schreibt der Lauf nicht neu.')
    const de = fails.filter((f) => f.source !== 'ki' && f.lang === 'de')
    if (!de.length) return no('Ohne Regelbefund in der deutschen Fassung schreibt der Lauf nichts neu.')
    return whole(de) ?? { allowed: true, reason: null }
  }
  if (!hasAi) return no('Es gibt noch keine KI-Prüfung; ohne sie schreibt der Lauf nicht neu.')
  const outdated = fails.filter((f) => f.check === 'ai_check_outdated' && (f.kind == null || !intervention(b, f.kind)))
  if (outdated.length) {
    const where = outdated.some((f) => f.kind == null) ? 'für die Texte' : `für ${[...new Set(outdated.map((f) => `«${KIND_LABEL[f.kind as Kind]}»`))].join(', ')}`
    return no(`Die KI-Prüfung ist ${where} nicht mehr aktuell; ohne aktuelle Prüfung schreibt der Lauf nicht neu.`)
  }
  if (!fails.length) return no('Kein Befund sperrt; neu schreiben hätte nichts zu beheben.')
  return whole(fails) ?? { allowed: true, reason: null }
}

export function canRewrite(b: Business, kind: Kind): boolean {
  return rewriteOption(b, kind)?.allowed === true
}

// «Von Grund auf neu schreiben lassen» (force regenerate): geänderte Quelle oder abgelehntes
// Geschäft, und jede Textart, die von Hand abgelehnt ist (sonst schreibt sie kein Lauf neu).
// Neu geschrieben wird immer das ganze Geschäft; alle Eingriffe fallen weg, der Verlauf bleibt.
export function canRegenerate(b: Business): boolean {
  return !!b.fileHash && (b.state === 'quelle' || b.state === 'abgelehnt')
}
export function canRegenerateKind(b: Business, kind: Kind): boolean {
  return canAct(b) && intervention(b, kind)?.status === 'rejected'
}

// Sprachen, in denen die Textart gültig von Hand freigegeben ist (Hash passt): nur aus `langs`,
// nicht aus review.kinds.languages (dort stehen auch verfallene Freigaben)
export function handLangs(b: Business, kind: Kind): Lang[] {
  return LANGS.filter((l) => b.kinds[kind].langs[l] === 'hand')
}

function withBiz(draft: Draft, b: Business, fn: (d: BizDraft) => BizDraft): Draft {
  if (!b.fileHash) return draft
  const key = String(b.id)
  const cur = draft[key] ?? { base: b.fileHash, actions: [], edits: [] }
  const next = fn({ base: cur.base, actions: [...cur.actions], edits: [...cur.edits] })
  const out = { ...draft }
  if (next.actions.length || next.edits.length) out[key] = next
  else delete out[key]
  return out
}

// Eine Aktion pro Textart. Ablehnen und «Eingriff aufheben» schliessen Bearbeitungen derselben
// Textart aus (beides wäre widersprüchlich); Freigeben ohne Sprache entfernt die Aktion.
export function setAction(draft: Draft, b: Business, a: Action): Draft {
  return withBiz(draft, b, (d) => {
    const actions = d.actions.filter((x) => x.kind !== a.kind)
    let edits = d.edits
    if (a.action === 'approve') {
      const languages = LANGS.filter((l) => a.languages.includes(l))
      // Übersteuern nur für Sprachen dieser Freigabe, je Regel einmal, ohne leere Listen
      const override: Overrides = {}
      for (const l of languages) {
        const checks = [...new Set(a.override?.[l] ?? [])]
        if (checks.length) override[l] = checks
      }
      if (languages.length) actions.push({ kind: a.kind, action: 'approve', languages, ...(Object.keys(override).length ? { override } : {}) })
    } else {
      actions.push(a)
      edits = edits.filter((e) => e.kind !== a.kind)
    }
    return { ...d, actions, edits }
  })
}

export function clearAction(draft: Draft, b: Business, kind: Kind): Draft {
  return withBiz(draft, b, (d) => ({ ...d, actions: d.actions.filter((x) => x.kind !== kind) }))
}

const sameSlot = (a: Edit, b: { kind: Kind; lang: Lang; sentence: number }) => a.kind === b.kind && a.lang === b.lang && a.sentence === b.sentence
const sameList = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i])

// Eine Bearbeitung pro Satz (Nummer wie in den Befunden, ab 1, im Stand der Datei). Gleicht sie
// dem Satz in der Datei, fällt sie weg. Eine Bearbeitung hebt Ablehnen oder Aufheben derselben
// Textart auf (die Bearbeitung zählt als Freigabe in dieser Sprache).
export function setEdit(draft: Draft, b: Business, e: Edit): Draft {
  return withBiz(draft, b, (d) => {
    const edits = d.edits.filter((x) => !sameSlot(x, e))
    const orig = sentencesOf(b, e.kind, e.lang)[e.sentence - 1]
    if (!orig) return { ...d, edits }
    let edit: Edit = e
    if (!('delete' in e)) {
      const text = e.text.replace(/\s+/g, ' ').trim()
      const facts = [...new Set(e.facts)]
      if (text === orig.text && sameList(facts, orig.facts ?? [])) return { ...d, edits }
      edit = { kind: e.kind, lang: e.lang, sentence: e.sentence, text, facts }
    }
    edits.push(edit)
    const actions = d.actions.filter((x) => x.kind !== e.kind || x.action === 'approve')
    return { ...d, actions, edits }
  })
}

export function clearEdit(draft: Draft, b: Business, slot: { kind: Kind; lang: Lang; sentence: number }): Draft {
  return withBiz(draft, b, (d) => ({ ...d, edits: d.edits.filter((x) => !sameSlot(x, slot)) }))
}

export function draftAction(draft: Draft, b: Business, kind: Kind): Action | null {
  return draft[String(b.id)]?.actions.find((a) => a.kind === kind) ?? null
}

export function draftEdits(draft: Draft, b: Business, kind?: Kind, lang?: Lang): Edit[] {
  return (draft[String(b.id)]?.edits ?? []).filter((e) => (!kind || e.kind === kind) && (!lang || e.lang === lang))
}

export function draftSize(draft: Draft): { businesses: number; changes: number } {
  const all = Object.values(draft)
  return { businesses: all.length, changes: all.reduce((n, d) => n + d.actions.length + d.edits.length, 0) }
}

// Teil `businesses` für POST api/publish, in fester Reihenfolge
export function payload(draft: Draft): Record<string, BizDraft> {
  const kindIx = (k: Kind) => KINDS.indexOf(k)
  const langIx = (l: Lang) => LANGS.indexOf(l)
  const out: Record<string, BizDraft> = {}
  for (const id of Object.keys(draft).sort()) {
    const d = draft[id]
    out[id] = {
      base: d.base,
      actions: [...d.actions].sort((a, b) => kindIx(a.kind) - kindIx(b.kind)),
      edits: [...d.edits].sort((a, b) => kindIx(a.kind) - kindIx(b.kind) || langIx(a.lang) - langIx(b.lang) || a.sentence - b.sentence),
    }
  }
  return out
}

// Sätze mit den Bearbeitungen aus dem Entwurf, für die Anzeige
export interface ShownSentence {
  n: number
  text: string
  facts: string[]
  original: Sentence
  edited: boolean
  deleted: boolean
}
export function shownSentences(draft: Draft, b: Business, kind: Kind, lang: Lang): ShownSentence[] {
  const edits = draftEdits(draft, b, kind, lang)
  return sentencesOf(b, kind, lang).map((s, i) => {
    const e = edits.find((x) => x.sentence === i + 1)
    if (!e) return { n: i + 1, text: s.text, facts: s.facts ?? [], original: s, edited: false, deleted: false }
    if ('delete' in e) return { n: i + 1, text: s.text, facts: s.facts ?? [], original: s, edited: false, deleted: true }
    return { n: i + 1, text: e.text, facts: e.facts, original: s, edited: true, deleted: false }
  })
}

// Freigeben pro Sprache (docs/inhalte.md, Freigeben). Ohne Text nie. Mit hartem Befund nur, wenn
// das Häkchen «harte Regel übersteuern» dieser Sprache gesetzt ist; es nennt nur Regeln mit
// aktuellem hartem Befund in dieser Textart und Sprache (override), und es setzt und entfernt
// das Häkchen der Sprache mit (toggleLang, toggleOverride). Regeln aus NO_OVERRIDE lassen sich nie
// übersteuern: Eine Sprache mit einem solchen Befund lässt sich nicht freigeben. Eine Bearbeitung
// im Entwurf gibt die Sprache ohnehin frei; übersteuern lässt sie sich trotzdem, und dazu gibt es
// das eigene Häkchen «Namensregel übersteuern», weil der Workflow eine Bearbeitung mit neuem
// Befund person_name nur mit diesem Übersteuern übernimmt. approved: gültig von Hand freigegeben
// (langs = hand); eine neue Freigabe fügt Sprachen hinzu, die alten bleiben mit ihrem Übersteuern.
export const NAME_CHECK = 'person_name'
// Nie übersteuerbar, wie review.not_overridable in config/texts.yaml (Proben: scripts/ki-model.test.mjs
// gegen die Konfiguration, tests/redaktion_test.php gegen NOT_OVERRIDABLE im Zugang): Ohne Satz gibt
// es nichts freizugeben, und die Website zeigt das Zitat eines Belegs als amtlichen Wortlaut (die
// Nachrechnung sperrt es ohnehin)
export const NO_OVERRIDE: readonly string[] = ['missing_text', 'quote_not_found']
const QUOTE_CHECK = 'quote_not_found'
export interface ApproveOption {
  allowed: boolean // Häkchen der Sprache möglich (mit hartem Befund nur mit Übersteuern)
  reason: string | null // warum nicht
  hard: Finding[] // harte Befunde in dieser Sprache
  blocked: string[] // davon Regeln, die sich nie übersteuern lassen (NO_OVERRIDE)
  note: string | null // «harte Regel: …» und was es braucht
  checks: string[] // Regeln, die «harte Regel übersteuern» nennt (Folge wie `hard` der Daten)
  needsOverride: boolean // Freigabe nur mit «harte Regel übersteuern»
  nameOverride: boolean // bearbeitete Sprache: eigenes Häkchen «Namensregel übersteuern»
  viaEdit: boolean
  approved: boolean
}

// Regeln in der Folge der harten Regeln aus den Daten, übrige danach nach Code
export function hardOrder(checks: Iterable<string>, hard: readonly string[]): string[] {
  const ix = (c: string) => (hard.includes(c) ? hard.indexOf(c) : hard.length)
  return [...new Set(checks)].sort((a, b) => ix(a) - ix(b) || a.localeCompare(b))
}

export function approveOptions(draft: Draft, b: Business, kind: Kind, labels: Record<string, string>, hardList: readonly string[] = []): Record<Lang, ApproveOption> {
  const out = {} as Record<Lang, ApproveOption>
  // Ohne Liste in den Daten gilt jede Regel als hart (docs/texte.md), also auch die Namensregel
  const nameRule = !hardList.length || hardList.includes(NAME_CHECK)
  for (const l of LANGS) {
    const hard = hardFindings(b, kind, l)
    const viaEdit = draftEdits(draft, b, kind, l).length > 0
    const approved = b.kinds[kind].langs[l] === 'hand'
    const hasText = sentencesOf(b, kind, l).length > 0
    const label = new Map(hard.map((f) => [f.check, findingLabel(f, labels)]))
    const names = (checks: string[]) => checks.map((c) => label.get(c) ?? c).join(', ')
    const all = hardOrder(hard.map((f) => f.check), hardList)
    const blocked = all.filter((c) => NO_OVERRIDE.includes(c))
    // Offen für eine neue Freigabe: mit Text, und noch nicht gültig freigegeben oder bearbeitet
    const open = hasText && (viaEdit || !approved)
    // Bei einer bearbeiteten Sprache hat die Namensregel ihr eigenes Häkchen
    const checks = open && !blocked.length ? all.filter((c) => !NO_OVERRIDE.includes(c) && !(viaEdit && c === NAME_CHECK)) : []
    const needsOverride = open && !viaEdit && checks.length > 0
    const stuck = hasText && !viaEdit && !approved && blocked.length > 0
    const others = all.filter((c) => !NO_OVERRIDE.includes(c))
    // Nicht freizugeben: der Grund nennt die nie übersteuerbare Regel, der Hinweis die übrigen
    const parts = open
      ? [
          others.length ? `harte Regel: ${names(others)}` : '',
          blocked.length && !stuck ? `harte Regel, nie übersteuerbar: ${names(blocked)}` : '',
          needsOverride ? 'lässt sich erst mit «harte Regel übersteuern» freigeben' : '',
        ].filter(Boolean)
      : []
    out[l] = {
      allowed: hasText && !stuck,
      reason: !hasText ? 'kein Text in dieser Sprache' : stuck ? `nicht freizugeben, nie übersteuerbar: ${names(blocked)}` : null,
      hard,
      blocked,
      note: parts.length ? parts.join(' · ') : null,
      checks,
      needsOverride,
      nameOverride: hasText && viaEdit && nameRule,
      viaEdit,
      approved,
    }
  }
  return out
}

// Häkchen «harte Regel übersteuern» für diese Sprache anbieten
export function canOverride(o: ApproveOption): boolean {
  return o.allowed && o.checks.length > 0
}

// Freigeben-Häkchen der Sprache wählbar (bei hartem Befund erst mit Übersteuern)
export function selectable(o: ApproveOption, overridden: boolean): boolean {
  return o.allowed && !o.viaEdit && !o.approved && (!o.needsOverride || overridden)
}

// Häkchen im Feld «… freigeben»: gewählte Sprachen (langs), Sprachen mit «harte Regel
// übersteuern» (over) und bearbeitete Sprachen mit «Namensregel übersteuern» (names)
export interface ApproveSelection {
  langs: Lang[]
  over: Lang[]
  names: Lang[]
}
const only = (list: readonly Lang[], l: Lang, on: boolean): Lang[] => LANGS.filter((x) => (x === l ? on : list.includes(x)))

// Häkchen der Sprache: aus nimmt auch ihr Übersteuern weg; an nur, wenn sie wählbar ist
export function toggleLang(opts: Record<Lang, ApproveOption>, sel: ApproveSelection, l: Lang, on: boolean): ApproveSelection {
  if (on && !selectable(opts[l], sel.over.includes(l))) return sel
  return { ...sel, langs: only(sel.langs, l, on), over: on || opts[l].viaEdit ? sel.over : only(sel.over, l, false) }
}

// «harte Regel übersteuern»: an setzt auch die Sprache, aus nimmt sie weg (ohne Übersteuern lässt
// sie sich nicht freigeben). Eine bearbeitete Sprache bleibt ohnehin freigegeben.
export function toggleOverride(opts: Record<Lang, ApproveOption>, sel: ApproveSelection, l: Lang, on: boolean): ApproveSelection {
  if (!canOverride(opts[l])) return sel
  const over = only(sel.over, l, on)
  if (opts[l].viaEdit) return { ...sel, over }
  return { ...sel, over, langs: only(sel.langs, l, on && selectable(opts[l], true)) }
}

export function toggleName(opts: Record<Lang, ApproveOption>, sel: ApproveSelection, l: Lang, on: boolean): ApproveSelection {
  return opts[l].nameOverride ? { ...sel, names: only(sel.names, l, on) } : sel
}

// Aktion aus den Häkchen. Eine bearbeitete Sprache mit Übersteuern kommt in die Freigabe, weil
// override nur für Sprachen der Freigabe gilt. Das Übersteuern nennt nur Regeln mit aktuellem
// hartem Befund, die Namensregel bei einer bearbeiteten Sprache nur über ihr eigenes Häkchen.
export function approveChoice(opts: Record<Lang, ApproveOption>, sel: ApproveSelection, hardList: readonly string[] = []): { languages: Lang[]; override: Overrides } {
  const ticked = (l: Lang) => sel.over.includes(l) && canOverride(opts[l])
  const named = (l: Lang) => sel.names.includes(l) && opts[l].nameOverride
  const languages = LANGS.filter((l) => (sel.langs.includes(l) && selectable(opts[l], ticked(l))) || (opts[l].viaEdit && (ticked(l) || named(l))))
  const override: Overrides = {}
  for (const l of languages) {
    const checks = hardOrder([...(ticked(l) ? opts[l].checks : []), ...(named(l) ? [NAME_CHECK] : [])], hardList.length ? hardList : [NAME_CHECK])
    if (checks.length) override[l] = checks
  }
  return { languages, override }
}

// Vorgewählt sind nur Sprachen, die sich ohne Übersteuern freigeben lassen und noch keine gültige
// Freigabe haben; Übersteuern nie. Mit einer Freigabe im Entwurf deren Sprachen und Übersteuern.
export function approveDefault(opts: Record<Lang, ApproveOption>): Lang[] {
  return LANGS.filter((l) => selectable(opts[l], false))
}
export function approveSelection(opts: Record<Lang, ApproveOption>, pending: Action | null): ApproveSelection {
  if (pending?.action !== 'approve') return { langs: approveDefault(opts), over: [], names: [] }
  const rules = (l: Lang) => pending.override?.[l] ?? []
  return {
    langs: LANGS.filter((l) => pending.languages.includes(l)),
    over: LANGS.filter((l) => rules(l).some((c) => c !== NAME_CHECK || !opts[l].nameOverride)),
    names: LANGS.filter((l) => opts[l].nameOverride && rules(l).includes(NAME_CHECK)),
  }
}

// Was «Freigeben» in den Entwurf legt, in Worten (Statuszeile im Feld, damit keine Sprache still
// wegfällt), z. B. «Freigeben legt in den Entwurf: de, fr; übersteuert fr Satz ohne Beleg.»
export function choiceText(choice: { languages: Lang[]; override: Overrides }, labels: Record<string, string>, opts?: Record<Lang, ApproveOption>): string {
  const open = (o: ApproveOption) => selectable(o, true) || canOverride(o) || o.nameOverride
  if (!choice.languages.length) return opts && !LANGS.some((l) => open(opts[l])) ? 'Hier lässt sich keine Sprache neu freigeben.' : 'Noch keine Sprache gewählt.'
  const over = overrideText(choice.override, labels)
  return `Freigeben legt in den Entwurf: ${choice.languages.join(', ')}${over ? `; übersteuert ${over}` : ''}.`
}

// Was bei einem Befund hilft, der sich nie übersteuern lässt (nur «Zitat steht nicht im amtlichen
// Text»; ohne Text sagt das Feld «kein Text in dieser Sprache»). Der Befund hängt an einem Beleg
// der Belegliste (ohne Textart): Bearbeiten und «Neu schreiben lassen» ändern sie nicht, eine
// neue Belegliste schreibt nur «Von Grund auf neu schreiben lassen» (docs/texte.md).
export function blockedHint(opts: Record<Lang, ApproveOption>, labels: Record<string, string>): string | null {
  const quote = LANGS.flatMap((l) => opts[l].hard).filter((f) => f.check === QUOTE_CHECK)
  if (!quote.length) return null
  const name = `«${findingLabel(quote[0], labels)}»`
  const why = `${name} lässt sich nie übersteuern: Die Website zeigt das Zitat als amtlichen Wortlaut.`
  if (quote.every((f) => f.kind != null && f.sentence != null)) return `${why} Den Satz mit einem anderen Beleg bearbeiten oder neu schreiben lassen.`
  return `${why} Der Befund hängt an einem Beleg der Belegliste, nicht an einem Satz; Bearbeiten und «Neu schreiben lassen» ändern die Belegliste nicht. Hilft nur «Von Grund auf neu schreiben lassen» (neue Belegliste); der Knopf erscheint, wenn eine Textart abgelehnt ist (ablehnen, speichern, nach dem nächsten Website-Lauf).`
}

// Übersteuern in Worten, z. B. «fr Satz ohne Beleg; it Name eines Ratsmitglieds»
export function overrideText(over: Overrides | undefined, labels: Record<string, string>): string {
  return LANGS.filter((l) => over?.[l]?.length)
    .map((l) => `${l} ${(over?.[l] ?? []).map((c) => labels[c] || c).join(', ')}`)
    .join('; ')
}

// --- Läufe (Spec 7) ---------------------------------------------------------------------------

export type RunRequest =
  | { type: 'texte'; session: number; ids: string[]; kinds?: Kind[]; force?: 'rewrite' | 'regenerate' }
  | { type: 'veroeffentlichen' }
export type RunKind = 'write' | 'rewrite' | 'regenerate' | 'publish'

// Kosten nach dem Bauplan (Stand 16.12.2026): Schätzung pro Geschäft, gezeigt vor jedem Start
export const RUN_COST: Record<RunKind, string> = {
  write: 'etwa 2 Rappen (KI, Infomaniak)',
  rewrite: 'etwa 1 Rappen (KI, Infomaniak)',
  regenerate: 'etwa 2 Rappen (KI, Infomaniak)',
  publish: 'ohne KI-Kosten; Rechenzeit auf GitHub, etwa 10 bis 20 Minuten',
}

// Sperre nach dem Start (kein zweiter bezahlter Lauf): ein Schlüssel pro Geschäft bzw. Datenlauf,
// gelöst, wenn alle Läufe derselben Art seit dem Start (mit einer Minute Spielraum für die Uhr)
// fertig sind, oder mit dem Neuladen der Seite
export function runKey(req: RunRequest): string {
  return req.type === 'veroeffentlichen' ? 'datenlauf' : `texte:${req.ids.join(',')}`
}
export function runLabel(req: RunRequest): string {
  return req.type === 'veroeffentlichen' ? 'Datenlauf' : 'KI-Texte'
}
const DONE = new Set(['erfolgreich', 'fehlgeschlagen', 'abgebrochen', 'übersprungen'])
export function runFinished(runs: RunInfo[], label: string, since: string): boolean {
  const from = Date.parse(since) - 60_000
  const mine = runs.filter((r) => r.label === label && r.created != null && Date.parse(r.created) >= from)
  return mine.length > 0 && mine.every((r) => DONE.has(r.state))
}

export function runRequest(b: Business, kind: Exclude<RunKind, 'publish'>, kinds: Kind[] = []): RunRequest {
  const session = b.sessions.length ? Math.max(...b.sessions) : 0
  const ids = [b.number ?? String(b.id)]
  if (kind === 'rewrite') return { type: 'texte', session, ids, kinds: KINDS.filter((k) => kinds.includes(k)), force: 'rewrite' }
  if (kind === 'regenerate') return { type: 'texte', session, ids, force: 'regenerate' }
  return { type: 'texte', session, ids }
}

export interface RunInfo {
  workflow: string
  label: string
  state: string
  created: string | null
  url?: string | null
}
