// Datenmodell der Ansicht «KI-Texte» im Editor (Dashboard, docs/inhalte.md): Daten aus
// GET api/ki-texte lesen, zählen und filtern, Freigaben, Ablehnungen und Bearbeitungen als
// Entwurf sammeln (POST api/publish, Teil `businesses`) und Läufe beschreiben (POST api/lauf).
// Ohne React und ohne DOM, damit scripts/ki-model.test.mjs es prüfen kann. Die Regeln selbst
// (welche Textart erscheint) rechnet die Pipeline; hier steht nur, was die Oberfläche anbietet.

// Textarten, Sprachen, nie übersteuerbare Regeln, Grenzen und Felder kommen aus der Vertragsdatei,
// erzeugt aus config/texts.yaml (`monitor texts vertrag`, docs/inhalte.md); dieselbe Datei liest der
// Zugang (deploy/redaktion/lib.php). Nur die Typen stehen hier (Probe scripts/ki-model.test.mjs).
import vertrag from '../../../deploy/redaktion/ki-vertrag.json' with { type: 'json' }

export type Kind = 'teaser' | 'summary' | 'summaryEasy'
export const KINDS = vertrag.kinds as readonly Kind[]
export type Lang = 'de' | 'fr' | 'it'
export const LANGS = vertrag.languages as readonly Lang[]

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
  // Sprachen aus fr, it, die ein Lauf mit force translate jetzt neu aus de übersetzen würde,
  // etwa nach einer gescheiterten Übersetzung (seit config/texts.yaml 0.19.4; fehlt in älteren
  // Exporten: leer, dann kein Knopf «fr und it neu übersetzen»)
  translateDue: Lang[]
  // Sprachen, in denen die Textart gültig von Hand freigegeben ist, wie die Pipeline rechnet
  // (hand_languages: Hash passt, auch bei hartem Befund); fehlt in älteren Exporten: undefined,
  // dann gilt `langs` = hand
  handLanguages?: Lang[]
}
export interface ReviewKind {
  status: 'approved' | 'rejected'
  date?: string | null
  languages?: Lang[]
  overrides?: Overrides
  edited?: Lang[]
}
// Eintrag in review.history der Datei: edited (Bearbeitung), translated (fr und it neu übersetzt
// nach einer Bearbeitung in de, seit config/texts.yaml 0.19.4) und weitere
export interface ReviewEntry {
  action?: string
  kind?: string
  languages?: string[]
}
export interface Review {
  status?: string
  kinds?: Partial<Record<Kind, ReviewKind>>
  history?: ReviewEntry[]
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
  // Nur Übersicht: Sätze, Belege, Befunde und Verlauf fehlen noch und liegen in der Datei dieser
  // Session (GET api/ki-texte/<session>); mergeDetails setzt den ganzen Eintrag ein. Solange es
  // gesetzt ist, zeigt die Oberfläche das Geschäft nicht und nimmt nichts davon in den Entwurf.
  details?: number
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

// Fehlende Teile ergänzen: Geschäfte ohne Datei haben nur Nummer, Titel und Sessionen. Mit
// overview: Einträge der Übersicht, deren Rest pro Session folgt (details)
function normalizeList(list: unknown[], overview: boolean): Business[] {
  const businesses: Business[] = []
  for (const b of list) {
    if (!isObj(b) || typeof b.id !== 'number') continue
    const review = isObj(b.review) ? (b.review as Review) : null
    let state = (typeof b.state === 'string' ? b.state : 'offen') as BizState
    // Alle Textarten von Hand abgelehnt: «abgelehnt», auch aus Daten vor dem 16.12.2026 («nichts»)
    if ((state === 'nichts' || state === 'teil') && allKindsRejected(review)) state = 'abgelehnt'
    const kinds = {} as Record<Kind, KindInfo>
    for (const k of KINDS) {
      const ki = isObj(b.kinds) && isObj(b.kinds[k]) ? (b.kinds[k] as Record<string, unknown>) : {}
      const ks = (typeof ki.state === 'string' ? ki.state : state === 'ohne' ? 'ohne' : 'offen') as KindState
      const langs = {} as Record<Lang, KindState>
      for (const l of LANGS) langs[l] = (isObj(ki.langs) && typeof ki.langs[l] === 'string' ? ki.langs[l] : ks) as KindState
      const translateDue = LANGS.filter((l) => l !== 'de' && strs(ki.translateDue).includes(l))
      const handLanguages = Array.isArray(ki.handLanguages) ? LANGS.filter((l) => strs(ki.handLanguages).includes(l)) : undefined
      kinds[k] = { state: ks, online: typeof ki.online === 'boolean' ? ki.online : undefined, why: strs(ki.why), langs, overridden: overridesOf(ki.overridden), translateDue }
      if (handLanguages) kinds[k].handLanguages = handLanguages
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
      review,
      history: Array.isArray(b.history) ? (b.history as HistoryEntry[]).filter(isObj) : [],
      previous: isObj(b.previous) ? (b.previous as Business['previous']) : null,
      ...(overview && typeof b.details === 'number' ? { details: b.details } : {}),
    })
  }
  return businesses
}

// Daten aus api/ki-texte: die Übersicht (overview, M9.15) oder alles in einer Datei (businesses:
// Build von vor der Teilung nach einem Rollback, Testdaten, lokale Datei)
export function normalize(raw: unknown): KiData {
  const overview = isObj(raw) && Array.isArray(raw.overview)
  const list = isObj(raw) ? (overview ? raw.overview : raw.businesses) : null
  if (!isObj(raw) || !Array.isArray(list)) throw new Error('Unerwartetes Format: businesses fehlt')
  return {
    generatedAt: typeof raw.generatedAt === 'string' ? raw.generatedAt : null,
    commit: typeof raw.commit === 'string' ? raw.commit : null,
    configVersion: typeof raw.configVersion === 'string' ? raw.configVersion : null,
    sessions: isObj(raw.sessions) ? (Object.fromEntries(Object.entries(raw.sessions).filter(([, v]) => typeof v === 'string')) as Record<string, string>) : {},
    labels: isObj(raw.labels) ? (raw.labels as Record<string, string>) : {},
    hard: strs(raw.hard),
    businesses: sortBusinesses(normalizeList(list, overview)),
  }
}

// Derselbe Bau (generatedAt und commit gleich) oder ein späterer; gleiche Zeit mit anderem Commit
// oder eine unlesbare Zeit zählt als älter
function sameOrNewer(raw: Record<string, unknown>, data: KiData): boolean {
  if ((raw.generatedAt ?? null) === data.generatedAt && (raw.commit ?? null) === data.commit) return true
  return Date.parse(String(raw.generatedAt)) > Date.parse(String(data.generatedAt))
}

// Datei einer Session einsetzen: jeder Eintrag, der noch auf sie wartet, ganz aus dieser Datei, also
// Sätze und fileHash aus demselben Stand, auch wenn sie neuer ist als die Übersicht. Eine ältere
// Datei lehnt es ab (der Upload läuft Datei für Datei): Ihre Sätze gälten sonst als neuer Stand. Schon
// geladene Einträge bleiben (der Entwurf beruht auf ihnen); fehlt ein Geschäft, wartet es weiter.
export const MISMATCH = 'Übersicht und Texte passen nicht zusammen; bitte in einigen Minuten noch einmal laden.'
export function mergeDetails(data: KiData, raw: unknown, session: number): KiData {
  if (!isObj(raw) || !Array.isArray(raw.businesses)) throw new Error('Unerwartetes Format: businesses fehlt')
  if (!sameOrNewer(raw, data)) throw new Error(MISMATCH)
  const full = new Map(normalizeList(raw.businesses, false).map((b) => [b.id, b]))
  return { ...data, businesses: sortBusinesses(data.businesses.map((b) => (b.details === session ? (full.get(b.id) ?? b) : b))) }
}

// Sessionen, deren Datei für diese Geschäfte noch fehlt, je einmal
export function missingDetails(data: KiData, ids: readonly (string | number)[]): number[] {
  const want = new Set(ids.map(String))
  return [...new Set(data.businesses.flatMap((b) => (b.details !== undefined && want.has(String(b.id)) ? [b.details] : [])))]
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
  group: BizState | 'entwurf' | '' // Stand des Geschäfts oder «Im Entwurf»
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

export function filterList(list: Business[], f: Filter, draft: Draft = {}): Business[] {
  const q = f.q.trim().toLowerCase()
  return list.filter(
    (b) =>
      inSession(b, f) &&
      (!f.group || (f.group === 'entwurf' ? String(b.id) in draft : b.state === f.group)) &&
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
// Satznummer ab 1 im Stand der Datei. Über der Anzahl Sätze der Datei: neuer Satz, hinten
// angehängt, lückenlos (n+1, n+2 …), immer mit Text (Satz hinzufügen, Spec Handtext 2)
export type Edit = { kind: Kind; lang: Lang; sentence: number; text: string; facts: string[] } | { kind: Kind; lang: Lang; sentence: number; delete: true }
// Neuer Beleg, von der Redaktion im amtlichen Text markiert (Spec Handtext 2): ref n1 bis n30,
// Feld aus source.fields oder title, Zitat wörtlich wie markiert (aussen getrimmt). Jeder wird von
// mindestens einer Bearbeitung im Entwurf genannt; die Pipeline prüft ihn gegen die Rohdaten und
// gibt ihm die echte ID (f…).
export interface NewFact {
  ref: string
  field: string
  quote: string
}
// fr und it nach einer Bearbeitung in de neu übersetzen (Entscheid der Redaktion vom 17.12.2026):
// Session wie runRequest (neuste des Geschäfts), Textarten mit Bearbeitung in de, je einmal
export interface Translate {
  session: number
  kinds: Kind[]
}
export interface BizDraft {
  base: string
  actions: Action[]
  edits: Edit[]
  // Im Teil `businesses`: neue Belege, nach Nummer; fällt die letzte Bearbeitung, die einen nennt,
  // fällt er mit (keepFacts)
  facts?: NewFact[]
  // Im Teil `businesses`; gerechnet aus den Bearbeitungen in de und noTranslate (withTranslate)
  translate?: Translate
  // Nur im Editor, nicht im Teil `businesses`: Teil einer bearbeiteten Sprache in der Freigabe,
  // bevor ihr Übersteuern direkt in den Entwurf kam (setEditOverride), pro «Textart:Sprache»;
  // null = die Sprache stand nicht in der Freigabe. Fällt die letzte Bearbeitung der Sprache
  // weg, gilt wieder dieser Stand (settle).
  held?: Record<string, string[] | null>
  // Nur im Editor: Textarten mit Bearbeitung in de, deren Häkchen «fr und it danach neu
  // übersetzen» abgewählt ist (vorgewählt ist es immer). Fällt die letzte Bearbeitung in de weg,
  // fällt auch die Wahl weg.
  noTranslate?: Kind[]
}
export type Draft = Record<string, BizDraft>

export const ACTION_LABEL: Record<Action['action'], string> = { approve: 'freigeben', reject: 'ablehnen', reset: 'Eingriff aufheben' }

// Eingriff aus der Datei: approved oder rejected in review.kinds
export function intervention(b: Business, kind: Kind): ReviewKind | null {
  return b.review?.kinds?.[kind] ?? null
}

// Alle drei Textarten von Hand abgelehnt (review.kinds, «Ganzes Geschäft ablehnen»), nicht das
// ganze Geschäft über review.status (ältere Ablehnung, dafür gibt es kein «Eingriff aufheben»)
function allKindsRejected(review: Review | null): boolean {
  return !!review && review.status !== 'rejected' && KINDS.every((k) => review.kinds?.[k]?.status === 'rejected')
}
export function kindsRejected(b: Business): boolean {
  return allKindsRejected(b.review)
}

// Freigeben, Ablehnen und Bearbeiten nur mit Datei und Text; bei geänderter Quelle oder
// abgelehntem Geschäft (review.status) hilft nur «von Grund auf neu schreiben lassen». Ein
// Geschäft mit drei abgelehnten Textarten zählt als «abgelehnt», bleibt aber bedienbar
// («Ablehnung aufheben» = drei Mal «Eingriff aufheben»)
export function canAct(b: Business): boolean {
  return !!b.fileHash && (b.state === 'ganz' || b.state === 'teil' || b.state === 'nichts' || (b.state === 'abgelehnt' && kindsRejected(b)))
}

// Sätze von Hand schreiben (Bearbeiten, «Satz hinzufügen»): wo canAct gilt, und in einem Geschäft
// ohne Text, weil zu wenig amtlicher Text da war (Zustand «ohne», Datei mit error; Spec Handtext
// 4). Dort gibt es nur Sätze in de, keine Freigabe und keine Ablehnung: Mit dem ersten Satz von
// Hand fällt error beim Übernehmen weg.
export function canWrite(b: Business): boolean {
  return canAct(b) || (!!b.fileHash && b.state === 'ohne')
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

// «Wartet auf den Kurztext»: Zusammenfassung oder Einfache Sprache wäre freigegeben, ist aber
// gesperrt, weil der Kurztext nicht freigegeben ist (release_state, Grund teaser_blocked in
// pipeline/texts/checks.py). Erkannt nur aus den Zuständen: Textart gesperrt, Kurztext nicht
// freigegeben und jede Sprache freigegeben oder von Hand freigegeben. Eine Sprache ohne Text
// schliesst aus, denn so wäre die Textart auch ohne die Kurztext-Regel nicht freigegeben
// (dann sperrt die fehlende Übersetzung).
export const WAITING_LABEL = 'wartet auf Kurztext'
const released = (s: KindState) => s === 'freigegeben' || s === 'hand'
export function waitsForTeaser(b: Business, kind: Kind): boolean {
  if (kind === 'teaser' || b.state === 'ohne') return false
  const k = b.kinds[kind]
  if (k.state !== 'gesperrt' || released(b.kinds.teaser.state)) return false
  return LANGS.every((l) => released(k.langs[l]))
}
// Gründe der Sperre ohne den Kurztext-Grund. Das Dashboard liefert in `why` nur Texte, keinen
// Code. Wartet die Textart, war sie vor der Kurztext-Regel freigegeben: keine Befunde, keine
// weiteren Gründe, und teaser_blocked steht als letzter Grund (danach käme nur
// translation_missing, das eine Sprache ohne Text voraussetzt). Darum fällt der letzte Eintrag weg.
export function whyBesidesTeaser(b: Business, kind: Kind): string[] {
  const why = b.kinds[kind].why
  return waitsForTeaser(b, kind) ? why.slice(0, -1) : why
}

function withBiz(draft: Draft, b: Business, fn: (d: BizDraft) => BizDraft): Draft {
  if (!b.fileHash) return draft
  const key = String(b.id)
  const cur = draft[key] ?? { base: b.fileHash, actions: [], edits: [] }
  const copy: BizDraft = {
    base: cur.base,
    actions: [...cur.actions],
    edits: [...cur.edits],
    ...(cur.facts ? { facts: [...cur.facts] } : {}),
    ...(cur.held ? { held: { ...cur.held } } : {}),
    ...(cur.noTranslate ? { noTranslate: [...cur.noTranslate] } : {}),
  }
  const next = withTranslate(keepFacts(keepText(fn(copy), b)), b)
  const out = { ...draft }
  if (next.actions.length || next.edits.length) out[key] = next
  else delete out[key]
  return out
}

// Neuste Session des Geschäfts (wie runRequest); 0 ohne Session
export function newestSession(b: Business): number {
  return b.sessions.length ? Math.max(...b.sessions) : 0
}
const isSession = (s: number) => Number.isInteger(s) && s >= 1000 && s <= 9999

// Höchstens so viele Geschäfte mit «fr und it danach neu übersetzen» pro Entwurf: so viele
// Läufe «KI-Texte» startet «Inhalte» nach der Übernahme (wie MAX_TRANSLATE im Zugang,
// deploy/redaktion/lib.php, und die Grenze in .github/workflows/inhalte.yml)
export const MAX_TRANSLATE = vertrag.maxTranslate

// Textarten, deren deutsche Fassung im Entwurf bearbeitet ist (Text oder Löschen), ohne die, in
// denen alle Sätze in de gelöscht sind (ohne deutschen Satz gibt es nichts zu übersetzen)
function deEdited(d: BizDraft, b: Business): Kind[] {
  return KINDS.filter((k) => editedIn(d, k, 'de') && !emptiedIn(d, b, k, 'de'))
}

// Übersetzungsauftrag aus den Bearbeitungen: jede Textart mit Bearbeitung in de, ausser ihr
// Häkchen ist abgewählt (noTranslate); ohne gültige Session keiner. Feste Folge der Felder, damit
// sameDraft gleiche Entwürfe erkennt.
function withTranslate(d: BizDraft, b: Business): BizDraft {
  const session = newestSession(b)
  const de = isSession(session) ? deEdited(d, b) : []
  const off = de.filter((k) => d.noTranslate?.includes(k))
  const kinds = de.filter((k) => !off.includes(k))
  return {
    base: d.base,
    actions: d.actions,
    edits: d.edits,
    ...(d.facts?.length ? { facts: d.facts } : {}),
    ...(kinds.length ? { translate: { session, kinds } } : {}),
    ...(d.held && Object.keys(d.held).length ? { held: d.held } : {}),
    ...(off.length ? { noTranslate: off } : {}),
  }
}

const heldKey = (kind: Kind, lang: Lang) => `${kind}:${lang}`
const editedIn = (d: BizDraft, kind: Kind, lang: Lang) => d.edits.some((e) => e.kind === kind && e.lang === lang)
// Alle Sätze der Textart in dieser Sprache im Entwurf gelöscht, und kein neuer Satz angehängt
const emptiedIn = (d: BizDraft | undefined, b: Business, kind: Kind, lang: Lang) => {
  const n = sentencesOf(b, kind, lang).length
  const mine = (d?.edits ?? []).filter((e) => e.kind === kind && e.lang === lang)
  return n > 0 && mine.filter((e) => 'delete' in e).length >= n && !mine.some((e) => e.sentence > n)
}

// --- Satz hinzufügen (Spec Handtext 2 und 4) ----------------------------------------------------

// Offenes Feld «Satz hinzufügen»: Satznummer 0 im Schlüssel (openKey); beim Übernehmen bekommt der
// Satz die nächste Nummer (nextSentence). So verwechselt kein Rückgängig das offene Feld mit einem
// angehängten Satz.
export const ADD_SENTENCE = 0

// Neue Sätze der Textart in dieser Sprache im Entwurf (Nummer über der Anzahl Sätze der Datei),
// aufsteigend
export function addedEdits(draft: Draft, b: Business, kind: Kind, lang: Lang): Edit[] {
  const n = sentencesOf(b, kind, lang).length
  return draftEdits(draft, b, kind, lang)
    .filter((e) => e.sentence > n)
    .sort((x, y) => x.sentence - y.sentence)
}

// Nummer des nächsten neuen Satzes: Sätze der Datei plus neue im Entwurf plus eins
export function nextSentence(draft: Draft, b: Business, kind: Kind, lang: Lang): number {
  return sentencesOf(b, kind, lang).length + addedEdits(draft, b, kind, lang).length + 1
}

// Neuer Satz im Entwurf: anhängen bzw. ersetzen; Löschen oder leerer Text nimmt ihn weg, die neuen
// Sätze dahinter rücken nach (lückenlos, sonst lehnten Zugang und Pipeline ab). Eine Nummer über der
// nächsten freien gilt als die nächste freie.
function putAdded(d: BizDraft, b: Business, e: Edit): BizDraft {
  const n = sentencesOf(b, e.kind, e.lang).length
  const mine = (x: Edit) => x.kind === e.kind && x.lang === e.lang
  const added = d.edits.filter((x) => mine(x) && x.sentence > n).sort((x, y) => x.sentence - y.sentence)
  const others = d.edits.filter((x) => !mine(x) || x.sentence <= n)
  const text = 'delete' in e ? '' : e.text.replace(/\s+/g, ' ').trim()
  const at = Math.min(e.sentence, n + added.length + 1) - n - 1
  const list: Edit[] = added.filter((x) => x.sentence !== n + at + 1 || !!text)
  if (text && !('delete' in e)) {
    const edit: Edit = { kind: e.kind, lang: e.lang, sentence: n + at + 1, text, facts: [...new Set(e.facts)] }
    list.splice(at, at < added.length ? 1 : 0, edit)
  }
  const renumbered = list.map((x, i) => (x.sentence === n + i + 1 ? x : { ...x, sentence: n + i + 1 }))
  return { ...d, edits: [...others, ...renumbered] }
}

// --- Neue Belege (Spec Handtext 2 und 4) --------------------------------------------------------

// facts.quote_min_chars, facts.quote_max_chars und review.max_new_facts: Ein kürzeres Zitat nur, wenn es das
// ganze Feld ist (etwa der Antrag des Bundesrats «Ablehnung»). Die Pipeline prüft es noch einmal.
export const QUOTE_MIN = vertrag.quoteMinChars
export const QUOTE_MAX = vertrag.quoteMaxChars
export const MAX_NEW_FACTS = vertrag.maxNewFacts

// Deutsche Bezeichnung der Felder des amtlichen Texts (source.field_labels in config/texts.yaml)
// (Folge wie source.fields, davor der Titel); so zeigt sie das Dashboard, der Entwurf trägt den Schlüssel
export const FIELD_LABELS: Record<string, string> = vertrag.sourceFields
// «Steht so nicht …»: Feld im Dativ
const FIELD_IN: Record<string, string> = {
  title: 'im amtlichen Titel',
  initialSituation: 'in der Ausgangslage',
  submittedText: 'im eingereichten Text',
  statementOfReasons: 'in der Begründung',
  responseProposal: 'im Antrag des Bundesrats',
  response: 'in der Stellungnahme des Bundesrats',
}
export const fieldLabel = (field: string | null | undefined) => (field ? (FIELD_LABELS[field] ?? field) : '')
export const fieldIn = (field: string) => FIELD_IN[field] ?? `im Feld «${field}»`

// Felder des amtlichen Texts in der Folge von FIELD_LABELS, unbekannte danach, leere weg
export function sourceFields(src: Record<string, unknown> | null | undefined): [string, string][] {
  if (!src) return []
  const known = Object.keys(FIELD_LABELS)
  const keys = [...known.filter((k) => k in src), ...Object.keys(src).filter((k) => !known.includes(k))]
  return keys.flatMap((k) => (typeof src[k] === 'string' && (src[k] as string).trim() ? [[k, src[k] as string] as [string, string]] : []))
}

// Vergleichsform eines Zitats, wie normalize in pipeline/texts/source.py (dieselbe Regel wie
// quote_not_found): NFC; schmale und harte Leerzeichen, Nullbreite und weiches Trennzeichen als
// Leerzeichen; Apostrophe, Anführungszeichen und Bindestriche vereinheitlicht; Leerraum (wie
// str.isspace in Python) zusammengefasst, aussen weg. Probe: scripts/ki-model.test.mjs
const PY_SPACE = '\\t\\n\\v\\f\\r \\x1c-\\x1f\\x85\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000'
const RX_SPACE = new RegExp(`[${PY_SPACE}]+`, 'g')
const RX_TRIM = new RegExp(`^[${PY_SPACE}]+|[${PY_SPACE}]+$`, 'g')
const IS_SPACE = new RegExp(`^[${PY_SPACE}]$`)
function normalizeChars(s: string): string {
  return s
    .replace(/[\u00a0\u2000-\u200b\u202f\u205f\u3000\u00ad]/g, ' ')
    .replace(/[’‘`´]/g, "'")
    .replace(/[«»“”„‹›]/g, '"')
    .replace(/[‐‑‒–—]/g, '-')
}
export function normalizeQuote(text: string): string {
  return normalizeChars(text.normalize('NFC')).replace(RX_SPACE, ' ').replace(RX_TRIM, '')
}

// Zitat aus einer Markierung: Zeilenumbrüche und andere Steuerzeichen (im Entwurf nicht erlaubt)
// samt Leerraum daneben als ein Leerzeichen, aussen getrimmt; sonst wörtlich
export function cleanQuote(text: string): string {
  return text
    .normalize('NFC')
    .replace(/\s*[\u0000-\u001f\u007f]+\s*/g, ' ') // eslint-disable-line no-control-regex
    .trim()
}

const chars = (s: string) => [...s].length

// Was einer Markierung als Beleg fehlt, sonst null, als ganzer Satz für den Hinweis: Text, Länge
// (mindestens QUOTE_MIN Zeichen, ausser es ist das ganze Feld; höchstens QUOTE_MAX), wörtlich im
// Feld (normalizeQuote)
export function quoteProblem(fieldText: string | undefined, field: string, quote: string): string | null {
  const q = cleanQuote(quote)
  // nur Leerraum (auch weiche Trennzeichen): in der Vergleichsform leer, stünde sonst in jedem Feld
  if (!q || !normalizeQuote(q)) return 'Zuerst eine Stelle markieren oder ein Zitat einfügen.'
  if (fieldText === undefined || !normalizeQuote(fieldText)) return `Das Feld ${fieldLabel(field) || field} gibt es hier nicht.`
  const nq = normalizeQuote(q)
  if (!normalizeQuote(fieldText).includes(nq)) return `Steht so nicht ${fieldIn(field)}. Prüfe Leerzeichen und Satzzeichen oder markiere die Stelle im Text oben.`
  if (chars(q) > QUOTE_MAX) return `Zu lang: höchstens ${QUOTE_MAX} Zeichen (jetzt ${chars(q)}).`
  if (chars(q) < QUOTE_MIN && nq !== normalizeQuote(fieldText)) return `Zu kurz: mindestens ${QUOTE_MIN} Zeichen (jetzt ${chars(q)}), ausser es ist das ganze Feld.`
  return null
}

// Stelle eines Zitats im Feld (Anfang, Ende in Zeichen von text), mit derselben Vergleichsform wie
// normalizeQuote; text sollte in NFC sein (das Dashboard zeigt den amtlichen Text so). null: nicht da
export function findQuote(text: string, quote: string): [number, number] | null {
  const q = normalizeQuote(quote)
  if (!q) return null
  // Vergleichsform von text mit der Stelle jedes Zeichens im Original
  const t = normalizeChars(text)
  let norm = ''
  const at: number[] = []
  let space = false
  for (let i = 0; i < t.length; i++) {
    if (IS_SPACE.test(t[i])) {
      space = true
      continue
    }
    if (space && norm) {
      norm += ' '
      at.push(i)
    }
    space = false
    norm += t[i]
    at.push(i)
  }
  const from = norm.indexOf(q)
  if (from < 0) return null
  return [at[from], at[from + q.length - 1] + 1]
}

// Neue Belege des Geschäfts im Entwurf, nach Nummer
export function draftFacts(draft: Draft, b: Business): NewFact[] {
  return draft[String(b.id)]?.facts ?? []
}
const refNo = (ref: string) => Number(ref.slice(1))
const sameQuote = (field: string, quote: string) => (x: { field?: string | null; quote?: string }) => x.field === field && !!x.quote && normalizeQuote(x.quote) === normalizeQuote(quote)

// Beleg des Geschäfts (f…, nur deutsche Zitate) oder neuer Beleg im Entwurf (n…) mit derselben
// Stelle (Feld, Vergleichsform): dieselbe Stelle zweimal markiert ergibt denselben Beleg
export function matchFact(draft: Draft, b: Business, field: string, quote: string): string | null {
  const same = sameQuote(field, quote)
  const old = Object.entries(b.facts).find(([, f]) => (f.lang == null || f.lang === 'de') && same(f))
  if (old) return old[0]
  return draftFacts(draft, b).find(same)?.ref ?? null
}

// Belegtext zu einer Id: aus der Belegliste der Datei oder neu im Entwurf
export function factOf(draft: Draft, b: Business, id: string): (Fact & { isNew?: boolean }) | null {
  if (id in b.facts) return b.facts[id]
  const n = draftFacts(draft, b).find((x) => x.ref === id)
  return n ? { quote: n.quote, field: n.field, lang: 'de', isNew: true } : null
}

// Markierung in einem offenen Bearbeitungsfeld, noch nicht im Entwurf: Schlüssel «mark:1» …, in
// den Belegen der Bearbeitung wie eine Id. Beim Übernehmen wird daraus ein neuer Beleg (n…).
export interface Mark {
  key: string
  field: string
  quote: string
}
export const isMarkKey = (id: string) => id.startsWith('mark:')

// Nummern, die die angehakten Markierungen beim Übernehmen bekämen: dieselbe Stelle wie ein neuer
// Beleg im Entwurf dessen Nummer, sonst die kleinste freie (n1 bis n30); null: kein Platz mehr
export function markRefs(draft: Draft, b: Business, marks: readonly Mark[], picked: readonly string[]): Record<string, string | null> {
  const taken = new Set(draftFacts(draft, b).map((x) => x.ref))
  const out: Record<string, string | null> = {}
  for (const m of marks) {
    if (!picked.includes(m.key)) continue
    const same = draftFacts(draft, b).find(sameQuote(m.field, m.quote))
    if (same) {
      out[m.key] = same.ref
      continue
    }
    let ref: string | null = null
    for (let i = 1; i <= MAX_NEW_FACTS && !ref; i++) if (!taken.has(`n${i}`)) ref = `n${i}`
    if (ref) taken.add(ref)
    out[m.key] = ref
  }
  return out
}

// Belege einer Bearbeitung mit Markierungen: jede angehakte Markierung wird ein neuer Beleg im
// Entwurf (oder der Beleg derselben Stelle), die Bearbeitung nennt ihn; ohne Platz fällt sie weg
function withMarks(d: BizDraft, b: Business, facts: readonly string[], marks: readonly Mark[]): { d: BizDraft; facts: string[] } {
  if (!marks.length || !facts.some(isMarkKey)) return { d, facts: facts.filter((x) => !isMarkKey(x)) }
  const probe: Draft = { [String(b.id)]: d }
  const refs = markRefs(probe, b, marks, facts)
  const added: NewFact[] = []
  const out: string[] = []
  for (const id of facts) {
    if (!isMarkKey(id)) {
      out.push(id)
      continue
    }
    const m = marks.find((x) => x.key === id)
    if (!m) continue
    const old = Object.entries(b.facts).find(([, f]) => (f.lang == null || f.lang === 'de') && sameQuote(m.field, m.quote)(f))
    const ref = old?.[0] ?? refs[id]
    if (!ref) continue
    if (!old && !(d.facts ?? []).some((x) => x.ref === ref) && !added.some((x) => x.ref === ref)) added.push({ ref, field: m.field, quote: cleanQuote(m.quote) })
    out.push(ref)
  }
  return { d: { ...d, facts: [...(d.facts ?? []), ...added] }, facts: out }
}

// Keine losen Belege: Nur neue Belege, die eine Bearbeitung mit Text nennt, bleiben, nach Nummer
function keepFacts(d: BizDraft): BizDraft {
  if (!d.facts) return d
  const named = new Set(d.edits.flatMap((e) => ('delete' in e ? [] : e.facts)))
  const facts = d.facts.filter((x) => named.has(x.ref)).sort((x, y) => refNo(x.ref) - refNo(y.ref))
  const rest: BizDraft = { ...d }
  delete rest.facts
  return facts.length ? { ...rest, facts } : rest
}
export function allDeleted(draft: Draft, b: Business, kind: Kind, lang: Lang): boolean {
  return emptiedIn(draft[String(b.id)], b, kind, lang)
}

// Ohne Satz nichts freizugeben: Sind alle Sätze einer Sprache gelöscht, fällt sie aus der Freigabe
// der Textart, samt Übersteuern (sonst lehnte die Pipeline den ganzen Entwurf ab, «keine Sätze zum
// Freigeben», pipeline/texts/review.py). Ihr Teil der Freigabe bleibt in held und gilt wieder,
// sobald keine Bearbeitung der Sprache mehr bleibt (settle).
function keepText(d: BizDraft, b: Business): BizDraft {
  let out = d
  for (const a of d.actions) {
    if (a.action !== 'approve') continue
    const gone = a.languages.filter((l) => emptiedIn(out, b, a.kind, l))
    if (!gone.length) continue
    const held = { ...out.held }
    const override: Overrides = { ...a.override }
    for (const l of gone) {
      const key = heldKey(a.kind, l)
      if (!(key in held)) held[key] = [...(a.override?.[l] ?? [])]
      delete override[l]
    }
    out = putApprove({ ...out, held }, a.kind, a.languages.filter((l) => !gone.includes(l)), override)
  }
  return out
}

// Freigabe einer Textart setzen: Sprachen in fester Folge, Übersteuern nur für Sprachen dieser
// Freigabe, je Regel einmal, ohne leere Listen; ohne Sprache fällt die Freigabe weg
function putApprove(d: BizDraft, kind: Kind, langs: readonly Lang[], over: Overrides | undefined): BizDraft {
  const actions = d.actions.filter((x) => x.kind !== kind)
  const languages = LANGS.filter((l) => langs.includes(l))
  const override: Overrides = {}
  for (const l of languages) {
    const checks = [...new Set(over?.[l] ?? [])]
    if (checks.length) override[l] = checks
  }
  if (languages.length) actions.push({ kind, action: 'approve', languages, ...(Object.keys(override).length ? { override } : {}) })
  return { ...d, actions }
}

// Ohne Bearbeitung in dieser Sprache gilt ihr Teil der Freigabe wieder wie vor dem ersten
// direkten Übersteuern (held): «Bearbeitung verwerfen» gibt keine Sprache still frei
function settle(d: BizDraft, kind: Kind, lang: Lang): BizDraft {
  const key = heldKey(kind, lang)
  if (!d.held || !(key in d.held) || editedIn(d, kind, lang)) return d
  const { [key]: before, ...held } = d.held
  const cur = d.actions.find((x) => x.kind === kind)
  if (cur && cur.action !== 'approve') return { ...d, held }
  const languages = (cur?.languages ?? []).filter((l) => l !== lang)
  const override: Overrides = { ...cur?.override }
  delete override[lang]
  if (before) {
    languages.push(lang)
    if (before.length) override[lang] = before
  }
  return putApprove({ ...d, held }, kind, languages, override)
}

function dropHeld(d: BizDraft, kind: Kind): BizDraft {
  if (!d.held) return d
  return { ...d, held: Object.fromEntries(Object.entries(d.held).filter(([k]) => !k.startsWith(`${kind}:`))) }
}

// Eine Aktion pro Textart. Ablehnen und «Eingriff aufheben» schliessen Bearbeitungen derselben
// Textart aus (beides wäre widersprüchlich); Freigeben ohne Sprache entfernt die Aktion.
export function setAction(draft: Draft, b: Business, a: Action): Draft {
  return withBiz(draft, b, (d) => {
    if (a.action === 'approve') return putApprove(d, a.kind, a.languages, a.override)
    const actions = [...d.actions.filter((x) => x.kind !== a.kind), a]
    return dropHeld({ ...d, actions, edits: d.edits.filter((e) => e.kind !== a.kind) }, a.kind)
  })
}

// Auch das direkte Übersteuern bearbeiteter Sprachen fällt weg (die Liste im Entwurf zeigt es)
export function clearAction(draft: Draft, b: Business, kind: Kind): Draft {
  return withBiz(draft, b, (d) => dropHeld({ ...d, actions: d.actions.filter((x) => x.kind !== kind) }, kind))
}

const sameSlot = (a: Edit, b: { kind: Kind; lang: Lang; sentence: number }) => a.kind === b.kind && a.lang === b.lang && a.sentence === b.sentence
const sameList = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i])

// Eine Bearbeitung pro Satz (Nummer wie in den Befunden, ab 1, im Stand der Datei). Gleicht sie
// dem Satz in der Datei, fällt sie weg. Eine Bearbeitung hebt Ablehnen oder Aufheben derselben
// Textart auf (die Bearbeitung zählt als Freigabe in dieser Sprache). Über der Anzahl Sätze der
// Datei: neuer Satz (putAdded). marks: Markierungen aus dem Bearbeitungsfeld, die e.facts nennt;
// sie kommen als neue Belege in den Entwurf (withMarks).
export function setEdit(draft: Draft, b: Business, e: Edit, marks: readonly Mark[] = []): Draft {
  return withBiz(draft, b, (d0) => {
    let d = d0
    let input = e
    if (!('delete' in e)) {
      const m = withMarks(d0, b, e.facts, marks)
      d = m.d
      input = { ...e, facts: m.facts }
    }
    const actions = d.actions.filter((x) => x.kind !== e.kind || x.action === 'approve')
    if (e.sentence > sentencesOf(b, e.kind, e.lang).length) {
      const out = putAdded(d, b, input)
      return out.edits.some((x) => x.kind === e.kind && x.lang === e.lang) ? { ...out, actions } : settle(out, e.kind, e.lang)
    }
    const edits = d.edits.filter((x) => !sameSlot(x, e))
    const orig = sentencesOf(b, e.kind, e.lang)[e.sentence - 1]
    if (!orig) return settle({ ...d, edits }, e.kind, e.lang)
    let edit: Edit = input
    if (!('delete' in input)) {
      const text = input.text.replace(/\s+/g, ' ').trim()
      const facts = [...new Set(input.facts)]
      if (text === orig.text && sameList(facts, orig.facts ?? [])) return settle({ ...d, edits }, e.kind, e.lang)
      edit = { kind: e.kind, lang: e.lang, sentence: e.sentence, text, facts }
    }
    edits.push(edit)
    return { ...d, actions, edits }
  })
}

// Bearbeitung zurücknehmen; bei einem neuen Satz rücken die neuen dahinter nach
export function clearEdit(draft: Draft, b: Business, slot: { kind: Kind; lang: Lang; sentence: number }): Draft {
  if (slot.sentence > sentencesOf(b, slot.kind, slot.lang).length) return setEdit(draft, b, { ...slot, delete: true })
  return withBiz(draft, b, (d) => settle({ ...d, edits: d.edits.filter((x) => !sameSlot(x, slot)) }, slot.kind, slot.lang))
}

// Übersteuern einer bearbeiteten Sprache («harte Regel übersteuern»): direkt in den Entwurf,
// ohne «Freigeben», denn die Bearbeitung gibt die Sprache ohnehin frei; sonst ginge ein gesetztes
// Häkchen beim Speichern still verloren. override gilt nur für Sprachen der Freigabe: Mit der
// ersten Regel kommt die Sprache in die Freigabe, mit der letzten geht sie wieder hinaus, ausser
// sie stand schon vorher darin (held). Ohne Bearbeitung nichts. Namen von Ratsmitgliedern sind
// seit config/texts.yaml 0.22.0 ein Hinweis (person_name, warn): kein Übersteuern, kein eigenes
// Häkchen mehr.
export function setEditOverride(draft: Draft, b: Business, kind: Kind, lang: Lang, checks: readonly string[], on: boolean, hardList: readonly string[] = []): Draft {
  if (!draftEdits(draft, b, kind, lang).length || allDeleted(draft, b, kind, lang)) return draft
  return withBiz(draft, b, (d) => {
    const cur = d.actions.find((x) => x.kind === kind)
    if (cur && cur.action !== 'approve') return d
    const key = heldKey(kind, lang)
    const held = { ...d.held }
    if (!(key in held)) held[key] = cur?.languages.includes(lang) ? [...(cur.override?.[lang] ?? [])] : null
    const rules = new Set(cur?.override?.[lang] ?? [])
    for (const c of checks) {
      if (on) rules.add(c)
      else rules.delete(c)
    }
    const languages = (cur?.languages ?? []).filter((l) => l !== lang)
    const override: Overrides = { ...cur?.override }
    delete override[lang]
    if (rules.size) {
      languages.push(lang)
      override[lang] = hardOrder(rules, hardList)
    } else if (held[key]) languages.push(lang)
    return putApprove({ ...d, held }, kind, languages, override)
  })
}

// Übersteuerte Regeln einer Sprache in der Freigabe im Entwurf
export function draftOverride(draft: Draft, b: Business, kind: Kind, lang: Lang): string[] {
  const a = draftAction(draft, b, kind)
  return a?.action === 'approve' ? (a.override?.[lang] ?? []) : []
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
    const tr = d.translate
    out[id] = {
      base: d.base,
      actions: [...d.actions].sort((a, b) => kindIx(a.kind) - kindIx(b.kind)),
      edits: [...d.edits].sort((a, b) => kindIx(a.kind) - kindIx(b.kind) || langIx(a.lang) - langIx(b.lang) || a.sentence - b.sentence),
      // Neue Belege nach Nummer, je mit ref, field, quote (Spec Handtext 2)
      ...(d.facts?.length ? { facts: [...d.facts].sort((a, b) => refNo(a.ref) - refNo(b.ref)).map((x) => ({ ref: x.ref, field: x.field, quote: x.quote })) } : {}),
      ...(tr?.kinds.length ? { translate: { session: tr.session, kinds: KINDS.filter((k) => tr.kinds.includes(k)) } } : {}),
    }
  }
  return out
}

// Sätze mit den Bearbeitungen aus dem Entwurf, für die Anzeige; neue Sätze (added) hinten, ohne
// Satz in der Datei (original null)
export interface ShownSentence {
  n: number
  text: string
  facts: string[]
  original: Sentence | null
  edited: boolean
  deleted: boolean
  added: boolean
}
export function shownSentences(draft: Draft, b: Business, kind: Kind, lang: Lang): ShownSentence[] {
  const edits = draftEdits(draft, b, kind, lang)
  const file = sentencesOf(b, kind, lang).map((s, i): ShownSentence => {
    const e = edits.find((x) => x.sentence === i + 1)
    const base = { n: i + 1, original: s, added: false }
    if (!e) return { ...base, text: s.text, facts: s.facts ?? [], edited: false, deleted: false }
    if ('delete' in e) return { ...base, text: s.text, facts: s.facts ?? [], edited: false, deleted: true }
    return { ...base, text: e.text, facts: e.facts, edited: true, deleted: false }
  })
  const added = addedEdits(draft, b, kind, lang).flatMap((e): ShownSentence[] =>
    'delete' in e ? [] : [{ n: e.sentence, text: e.text, facts: e.facts, original: null, edited: false, deleted: false, added: true }],
  )
  return [...file, ...added]
}

// Sätze, die nach dem Entwurf in dieser Sprache bleiben (ohne gelöschte, mit neuen)
export function keptSentences(draft: Draft, b: Business, kind: Kind, lang: Lang): number {
  return shownSentences(draft, b, kind, lang).filter((s) => !s.deleted).length
}

// Freigeben pro Sprache (docs/inhalte.md, Freigeben). Ohne Text nie. Mit hartem Befund nur mit
// Übersteuern; es nennt nur Regeln mit aktuellem hartem Befund in dieser Textart und Sprache
// (override, setLang). Regeln aus NO_OVERRIDE lassen sich nie übersteuern: Eine Sprache mit einem
// solchen Befund lässt sich nicht freigeben. Eine Bearbeitung im Entwurf gibt die Sprache ohnehin
// frei; übersteuern lässt sie sich trotzdem (setEditOverride). approved: gültig von Hand
// freigegeben (langs = hand); eine neue Freigabe fügt Sprachen hinzu, die alten bleiben mit ihrem
// Übersteuern. Namen von Ratsmitgliedern sperren seit config/texts.yaml 0.22.0 nicht mehr
// (Entscheid vom 19.12.2026): person_name ist ein Hinweis (warn), keine harte Regel.
// Nie übersteuerbar (review.not_overridable in config/texts.yaml): Ohne Satz gibt
// es nichts freizugeben, und die Website zeigt das Zitat eines Belegs als amtlichen Wortlaut (die
// Nachrechnung sperrt es ohnehin)
export const NO_OVERRIDE: readonly string[] = vertrag.notOverridable
const QUOTE_CHECK = 'quote_not_found'
const MISSING_CHECK = 'missing_text'
export interface ApproveOption {
  allowed: boolean // Häkchen der Sprache möglich (mit hartem Befund nur mit Übersteuern)
  reason: string | null // warum nicht
  hard: Finding[] // harte Befunde in dieser Sprache
  blocked: string[] // davon Regeln, die sich nie übersteuern lassen (NO_OVERRIDE)
  note: string | null // «harte Regel: …» und was es braucht, ohne Übersteuern (langNote)
  open: boolean // offen für eine neue Freigabe: mit Text, nicht gültig freigegeben oder bearbeitet
  rules: string[] // harte Regeln mit Befund, die sich übersteuern lassen (ohne NO_OVERRIDE)
  checks: string[] // Regeln, die «harte Regel übersteuern» nennt (Folge wie `hard` der Daten)
  needsOverride: boolean // Freigabe nur mit Übersteuern (Häkchen «harte Regel übersteuern»)
  viaEdit: boolean
  emptied: boolean // alle Sätze im Entwurf gelöscht: nichts freizugeben, nichts zu übersteuern
  approved: boolean
}

// Regeln in der Folge der harten Regeln aus den Daten, übrige danach nach Code
export function hardOrder(checks: Iterable<string>, hard: readonly string[]): string[] {
  const ix = (c: string) => (hard.includes(c) ? hard.indexOf(c) : hard.length)
  return [...new Set(checks)].sort((a, b) => ix(a) - ix(b) || a.localeCompare(b))
}

export function approveOptions(draft: Draft, b: Business, kind: Kind, labels: Record<string, string>, hardList: readonly string[] = []): Record<Lang, ApproveOption> {
  const out = {} as Record<Lang, ApproveOption>
  for (const l of LANGS) {
    // Ein neuer Satz in einer Sprache ohne Satz behebt «Text fehlt»: Der Befund gilt dort nicht mehr
    const added = addedEdits(draft, b, kind, l).length > 0
    const hard = hardFindings(b, kind, l).filter((f) => !(added && f.check === MISSING_CHECK))
    const viaEdit = draftEdits(draft, b, kind, l).length > 0
    const emptied = allDeleted(draft, b, kind, l)
    const approved = b.kinds[kind].langs[l] === 'hand'
    const hasText = sentencesOf(b, kind, l).length > 0 || added
    const all = hardOrder(hard.map((f) => f.check), hardList)
    const blocked = all.filter((c) => NO_OVERRIDE.includes(c))
    // Offen für eine neue Freigabe: mit Text, und noch nicht gültig freigegeben oder bearbeitet
    const open = hasText && (viaEdit || !approved)
    // Übersteuerbar: ohne NO_OVERRIDE
    const rules = all.filter((c) => !NO_OVERRIDE.includes(c))
    // Ohne Bearbeitung sperrt eine nie übersteuerbare Regel
    const stuck = hasText && !viaEdit && !approved && blocked.length > 0
    const checks = open && !stuck && !emptied && !blocked.length ? rules : []
    const needsOverride = open && !viaEdit && checks.length > 0
    const why = blocked.length ? `nicht freizugeben, nie übersteuerbar: ${ruleNames(hard, blocked, labels)}` : ''
    const o: ApproveOption = {
      allowed: hasText && !stuck,
      reason: !hasText ? 'kein Text in dieser Sprache' : stuck ? why : null,
      hard,
      blocked,
      note: null,
      open,
      rules,
      checks,
      needsOverride,
      viaEdit,
      emptied,
      approved,
    }
    out[l] = { ...o, note: langNote(o, [], labels) }
  }
  return out
}

const ruleNames = (hard: Finding[], checks: readonly string[], labels: Record<string, string>) =>
  checks
    .map((c) => {
      const f = hard.find((x) => x.check === c)
      return f ? findingLabel(f, labels) : labels[c] || c
    })
    .join(', ')

// Hinweis in der Spalte der Sprache, mit den Regeln, die dort im Entwurf übersteuert sind:
// «harte Regel: …» für die übrigen, «übersteuert: …» für diese; «lässt sich erst mit …» nur,
// solange nichts übersteuert ist.
// Nicht freizugeben: der Grund nennt die nie übersteuerbare Regel, der Hinweis die übrigen.
export function langNote(o: ApproveOption, over: readonly string[], labels: Record<string, string>): string | null {
  if (!o.open) return null
  const done = o.rules.filter((c) => over.includes(c))
  const left = o.rules.filter((c) => !over.includes(c))
  const parts = [
    left.length ? `harte Regel: ${ruleNames(o.hard, left, labels)}` : '',
    done.length ? `übersteuert: ${ruleNames(o.hard, done, labels)}` : '',
    o.blocked.length && o.allowed ? `harte Regel, nie übersteuerbar: ${ruleNames(o.hard, o.blocked, labels)}` : '',
    o.needsOverride && !done.length ? 'lässt sich erst mit «harte Regel übersteuern» freigeben' : '',
  ].filter(Boolean)
  return parts.length ? parts.join(' · ') : null
}

// Häkchen «harte Regel übersteuern» für diese Sprache anbieten (bearbeitet: setEditOverride,
// sonst setLang mit over)
export function canOverride(o: ApproveOption): boolean {
  return o.allowed && o.checks.length > 0
}

// Schalter der Sprache wählbar (bei hartem Befund erst mit Übersteuern)
export function selectable(o: ApproveOption, overridden: boolean): boolean {
  return o.allowed && !o.viaEdit && !o.approved && (!o.needsOverride || overridden)
}

// --- Schalter, Alle freigeben, ganzes Geschäft (Bedienung vom 17.12.2026) --------------------

// Schalter einer Sprache: wirkt sofort im Entwurf, ohne zweiten Knopf. An legt die Sprache in die
// Freigabe der Textart, aus nimmt sie mit ihrem Übersteuern heraus. Eine Sprache mit hartem Befund
// lässt sich nur mit over freigeben (Häkchen «harte Regel übersteuern» in der Spalte, Entscheid
// vom 21.12.2026: gibt die Sprache von Hand frei, abgewählt nimmt es Übersteuern und Freigabe
// zurück); dann übersteuert die Freigabe genau die Regeln mit aktuellem hartem Befund
// (approveOptions, checks).
// Nicht für bearbeitete Sprachen (die Bearbeitung gibt sie frei, ihr Übersteuern schreibt
// setEditOverride) und nicht bei Ablehnen oder Aufheben der Textart im Entwurf.
export function setLang(draft: Draft, b: Business, kind: Kind, lang: Lang, on: boolean, over = false, hardList: readonly string[] = []): Draft {
  const cur = draftAction(draft, b, kind)
  if (cur && cur.action !== 'approve') return draft
  const o = approveOptions(draft, b, kind, {}, hardList)[lang]
  if (o.viaEdit) return draft
  if (on && !selectable(o, over && canOverride(o))) return draft
  return withBiz(draft, b, (d) => {
    const a = d.actions.find((x) => x.kind === kind)
    const ap = a?.action === 'approve' ? a : null
    const languages = (ap?.languages ?? []).filter((l) => l !== lang)
    const override: Overrides = { ...ap?.override }
    delete override[lang]
    if (on) {
      languages.push(lang)
      if (o.needsOverride) override[lang] = hardOrder(o.checks, hardList)
    }
    return putApprove(d, kind, languages, override)
  })
}

// Häkchen «harte Regel übersteuern» einer nicht bearbeiteten Sprache: an, wenn die Sprache im
// Entwurf freigegeben ist und jede Regel mit aktuellem hartem Befund übersteuert. Kommt ein neuer
// harter Befund dazu, ist es wieder aus (die Sprache bleibt gesperrt, bis es neu gesetzt ist).
export function langOverridden(draft: Draft, b: Business, kind: Kind, lang: Lang, o: ApproveOption): boolean {
  if (!o.needsOverride || !langOn(draft, b, kind, lang)) return false
  const over = draftOverride(draft, b, kind, lang)
  return o.checks.every((c) => over.includes(c))
}

// Sprache im Entwurf freigegeben (Schalter an), ohne die bearbeiteten
export function langOn(draft: Draft, b: Business, kind: Kind, lang: Lang): boolean {
  const a = draftAction(draft, b, kind)
  return a?.action === 'approve' && a.languages.includes(lang)
}

// «Alle freigeben»: die Sprachen, die noch nicht freigegeben sind und sich ohne Übersteuern
// freigeben lassen. Automatisch freigegebene bleiben unberührt (Entscheid der Redaktion vom
// 16.12.2026; einzeln mit «von Hand freigeben»), Sprachen mit hartem Befund brauchen das Häkchen «harte Regel übersteuern».
export function approveAllLangs(draft: Draft, b: Business, kind: Kind, hardList: readonly string[] = []): Lang[] {
  const cur = draftAction(draft, b, kind)
  if (cur && cur.action !== 'approve') return []
  const opts = approveOptions(draft, b, kind, {}, hardList)
  return LANGS.filter((l) => selectable(opts[l], false) && b.kinds[kind].langs[l] !== 'freigegeben' && !langOn(draft, b, kind, l))
}
export function approveAll(draft: Draft, b: Business, kind: Kind, hardList: readonly string[] = []): Draft {
  return approveAllLangs(draft, b, kind, hardList).reduce((d, l) => setLang(d, b, kind, l, true, false, hardList), draft)
}

// Textart ganz aus dem Entwurf: Aktion, Bearbeitungen und ihr direktes Übersteuern
export function clearKind(draft: Draft, b: Business, kind: Kind): Draft {
  return withBiz(draft, b, (d) => dropHeld({ ...d, actions: d.actions.filter((x) => x.kind !== kind), edits: d.edits.filter((e) => e.kind !== kind) }, kind))
}

// Ganzes Geschäft ablehnen: ein reject pro Textart, keine neue Aktion im Zugang. Bearbeitungen und
// Freigaben im Entwurf fallen weg; eine Textart, die in der Datei schon abgelehnt ist, bleibt ohne
// Aktion (ein Aufheben oder Freigeben im Entwurf fällt weg).
export function rejectWhole(draft: Draft, b: Business): Draft {
  return KINDS.reduce((d, k) => (intervention(b, k)?.status === 'rejected' ? clearKind(d, b, k) : setAction(d, b, { kind: k, action: 'reject' })), draft)
}

// Im Entwurf ganz abgelehnt: jede Textart abgelehnt, mindestens eine im Entwurf
export function wholeInDraft(draft: Draft, b: Business): boolean {
  const rejected = (k: Kind) => {
    const a = draftAction(draft, b, k)
    return a ? a.action === 'reject' : intervention(b, k)?.status === 'rejected' && !draftEdits(draft, b, k).length
  }
  return KINDS.some((k) => draftAction(draft, b, k)?.action === 'reject') && KINDS.every(rejected)
}

// «Rückgängig» am Band: der Entwurf des Geschäfts wie vor dem Ablehnen (before, null = leer);
// ohne bekannten Stand nur die Ablehnungen weg
export function undoWhole(draft: Draft, b: Business, before?: BizDraft | null): Draft {
  if (before === undefined) return KINDS.reduce((d, k) => (draftAction(d, b, k)?.action === 'reject' ? clearAction(d, b, k) : d), draft)
  const out = { ...draft }
  if (before && (before.actions.length || before.edits.length)) out[String(b.id)] = before
  else delete out[String(b.id)]
  return out
}

// «Ablehnung aufheben» nach dem Speichern: «Eingriff aufheben» für jede Textart mit Eingriff
export function resetWhole(draft: Draft, b: Business): Draft {
  return KINDS.reduce((d, k) => (intervention(b, k) ? setAction(d, b, { kind: k, action: 'reset' }) : d), draft)
}
// Ablehnung im Entwurf ganz aufgehoben: jede Textart mit Eingriff mit «Eingriff aufheben»
export function resetWholeInDraft(draft: Draft, b: Business): boolean {
  return kindsRejected(b) && KINDS.every((k) => !intervention(b, k) || draftAction(draft, b, k)?.action === 'reset')
}
// «Rückgängig» am Band «Ablehnung aufgehoben»: die «Eingriff aufheben» weg, sonst nichts
export function undoResetWhole(draft: Draft, b: Business): Draft {
  return KINDS.reduce((d, k) => (draftAction(d, b, k)?.action === 'reset' ? clearAction(d, b, k) : d), draft)
}

// Zustand einer Sprache im Entwurf, für «vorher → Entwurf»: abgelehnt bzw. aufgehoben mit der
// Textart, fehlt (alle Sätze gelöscht), sonst von Hand freigegeben (Schalter, Übersteuern oder
// Bearbeitung); null: unverändert
export interface LangDraft {
  state: 'hand' | 'abgelehnt' | 'reset' | 'fehlt'
  over: string[]
  edited: boolean
}
export function langDraft(draft: Draft, b: Business, kind: Kind, lang: Lang): LangDraft | null {
  const a = draftAction(draft, b, kind)
  if (a?.action === 'reject') return { state: 'abgelehnt', over: [], edited: false }
  if (a?.action === 'reset') return { state: 'reset', over: [], edited: false }
  const edited = draftEdits(draft, b, kind, lang).length > 0
  if (allDeleted(draft, b, kind, lang)) return { state: 'fehlt', over: [], edited }
  if (!langOn(draft, b, kind, lang) && !edited) return null
  return { state: 'hand', over: draftOverride(draft, b, kind, lang), edited }
}

// Textart im Entwurf: freigeben (Sprachen oder Bearbeitungen), ablehnen, aufheben; null: nichts
export type KindMode = 'approve' | 'reject' | 'reset'
export function kindMode(draft: Draft, b: Business, kind: Kind): KindMode | null {
  const a = draftAction(draft, b, kind)
  if (a) return a.action
  return draftEdits(draft, b, kind).length ? 'approve' : null
}

// Was die Textart im Entwurf bekommt, in Worten, z. B. «freigegeben de, fr · übersteuert fr Satz
// ohne Beleg · 1 Satz bearbeitet»
export function kindDraftText(draft: Draft, b: Business, kind: Kind, labels: Record<string, string>): string | null {
  const mode = kindMode(draft, b, kind)
  if (mode === 'reject') return 'abgelehnt'
  if (mode === 'reset') return 'Eingriff aufgehoben'
  if (!mode) return null
  const langs = LANGS.filter((l) => langDraft(draft, b, kind, l)?.state === 'hand')
  const eds = draftEdits(draft, b, kind)
  const del = eds.filter((e) => 'delete' in e).length
  const added = LANGS.reduce((n, l) => n + addedEdits(draft, b, kind, l).length, 0)
  const a = draftAction(draft, b, kind)
  const over = a?.action === 'approve' ? overrideText(a.override, labels) : ''
  return [
    langs.length ? `freigegeben ${langs.join(', ')}` : '',
    over ? `übersteuert ${over}` : '',
    eds.length - del - added ? `${plural(eds.length - del - added, 'Satz', 'Sätze')} bearbeitet` : '',
    added ? `${plural(added, 'Satz', 'Sätze')} neu` : '',
    del ? `${plural(del, 'Satz', 'Sätze')} gelöscht` : '',
    translateOn(draft, b, kind) ? TRANSLATE_SHORT : '',
  ]
    .filter(Boolean)
    .join(' · ')
}
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

// Offenes Bearbeitungsfeld (im Satz), noch nicht mit «Übernehmen» im Entwurf
export interface OpenEdit {
  id: number
  kind: Kind
  lang: Lang
  n: number // Satznummer; ADD_SENTENCE: «Satz hinzufügen», Nummer erst beim Übernehmen
  text: string
  facts: string[]
  marks?: Mark[] // im amtlichen Text markiert, noch nicht im Entwurf
}
export const openKey = (e: { id: number; kind: Kind; lang: Lang; n: number }) => `${e.id}:${e.kind}:${e.lang}:${e.n}`

// Offene Felder mit anderem Text oder anderen Belegen als im Entwurf (bzw. in der Datei): «Speichern»
// warnt davor, statt sie still wegfallen zu lassen (wie früher die nicht übernommenen Häkchen)
export function looseEdits(data: KiData, draft: Draft, open: readonly OpenEdit[]): OpenEdit[] {
  const sorted = (x: readonly string[]) => [...new Set(x)].sort()
  return open.filter((e) => {
    const b = data.businesses.find((x) => x.id === e.id)
    const clean = e.text.replace(/\s+/g, ' ').trim()
    // «Satz hinzufügen»: offen mit Text oder Beleg
    if (b && e.n === ADD_SENTENCE) return !!clean || e.facts.length > 0
    const s = b ? shownSentences(draft, b, e.kind, e.lang)[e.n - 1] : null
    if (!s) return false
    return clean !== s.text || !sameList(sorted(e.facts), sorted(s.facts))
  })
}

// --- Rückgängig-Stapel ----------------------------------------------------------------------------

// Ein Schritt: der Entwurf davor mit seinem Wortlaut; whole: Stand für «Rückgängig» am Band
// «ganzes Geschäft abgelehnt» davor (Entwurf des Geschäfts vor dem Ablehnen, null = leer);
// closed: offene Bearbeitungsfelder, die der Schritt schloss (Rückgängig öffnet sie wieder)
export interface UndoStep {
  draft: Draft
  text: string
  whole?: Record<string, BizDraft | null>
  closed?: OpenEdit[]
}

// Gleicher Entwurf, unabhängig von der Folge der Geschäfte
export function sameDraft(a: Draft, b: Draft): boolean {
  const norm = (d: Draft) => JSON.stringify(Object.keys(d).sort().map((k) => [k, d[k]]))
  return norm(a) === norm(b)
}

function withoutKey<T>(x: Record<string, T>, key: string): Record<string, T> {
  const out = { ...x }
  delete out[key]
  return out
}

// Nach dem Start eines KI-Laufs für ein Geschäft: Es fällt aus jedem Schritt des Stapels, samt
// Stand am Band und geschlossenen Feldern; Schritte, die danach nichts mehr ändern, fallen weg.
// Sonst holte «Rückgängig» einen Entwurf auf dem alten Stand der Datei zurück, und ändert der Lauf
// die Datei, lehnte der Workflow den ganzen Entwurf ab.
export function dropFromUndo(steps: readonly UndoStep[], current: Draft, id: string): UndoStep[] {
  const strip = (s: UndoStep): UndoStep => ({
    ...s,
    draft: withoutKey(s.draft, id),
    ...(s.whole ? { whole: withoutKey(s.whole, id) } : {}),
    ...(s.closed ? { closed: s.closed.filter((e) => String(e.id) !== id) } : {}),
  })
  const out = steps.map(strip)
  const after = (i: number) => (i + 1 < out.length ? out[i + 1].draft : withoutKey(current, id))
  return out.filter((s, i) => !sameDraft(s.draft, after(i)))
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

// --- fr und it danach neu übersetzen (Entscheid der Redaktion vom 17.12.2026) -------------------

// Was die Redaktion in de schreibt, prüft keine KI mehr; fr und it übersetzt die KI danach aus der neuen
// deutschen Fassung (`translate` im Entwurf, inhalte.yml startet danach texte.yml mit force
// translate). Häkchen pro Textart, vorgewählt; abwählen geht (etwa bei einem Tippfehler).
export const TRANSLATE_LABEL = 'fr und it danach neu übersetzen'
export const TRANSLATE_HINT = 'Die KI übersetzt deine deutsche Fassung dieser Textart, sobald der Entwurf übernommen ist (ca. 0.2 Rp.). Von Hand bearbeitetes fr oder it bleibt.'
export const TRANSLATE_DRAFT = 'de bearbeitet, fr und it werden danach neu übersetzt'
export const TRANSLATE_SHORT = 'fr und it werden danach neu übersetzt'

// Häkchen anbieten: Textart mit Bearbeitung in de (nicht alle Sätze gelöscht), Geschäft mit
// gültiger Session
export function translateOffered(draft: Draft, b: Business, kind: Kind): boolean {
  const d = draft[String(b.id)]
  return !!d && isSession(newestSession(b)) && editedIn(d, kind, 'de') && !emptiedIn(d, b, kind, 'de')
}

// Häkchen gesetzt: Die Textart steht unter translate im Entwurf
export function translateOn(draft: Draft, b: Business, kind: Kind): boolean {
  return !!draft[String(b.id)]?.translate?.kinds.includes(kind)
}

// Häkchen setzen oder abwählen; ohne Bearbeitung in de nichts
export function setTranslate(draft: Draft, b: Business, kind: Kind, on: boolean): Draft {
  if (!translateOffered(draft, b, kind) || translateOn(draft, b, kind) === on) return draft
  return withBiz(draft, b, (d) => {
    const off = (d.noTranslate ?? []).filter((k) => k !== kind)
    return { ...d, noTranslate: on ? off : [...off, kind] }
  })
}

// Gültig von Hand freigegeben, wie die Pipeline beim Übersetzen rechnet: aus
// kinds[K].handLanguages (hand_languages, Hash passt, auch bei hartem Befund); ältere Exporte
// ohne das Feld: aus `langs` (dort fehlt eine Sprache mit hartem Befund)
export function handValid(b: Business, kind: Kind, lang: Lang): boolean {
  const hl = b.kinds[kind].handLanguages
  return hl ? hl.includes(lang) : b.kinds[kind].langs[lang] === 'hand'
}

// Bleibt fr bzw. it bei der neuen Übersetzung stehen? Nur eine von Hand bearbeitete Fassung:
// im selben Entwurf bearbeitet, oder in der Datei gültig von Hand freigegeben (handValid) und
// nach der letzten Übersetzung dieser Textart von Hand bearbeitet (review.history: edited nach
// translated, wie hand_edited_languages der Pipeline: nur Einträge, die die Sprache nennen; ein
// translated ohne Sprachen setzt nichts zurück). Eine nur freigegebene Fassung ersetzt die
// Übersetzung; ihre Freigabe verfällt.
export function translateKeeps(draft: Draft, b: Business, kind: Kind, lang: Lang): boolean {
  if (lang === 'de') return false
  if (draftEdits(draft, b, kind, lang).length) return true
  if (!handValid(b, kind, lang)) return false
  const hist = b.review?.history
  let edited = false
  for (const h of Array.isArray(hist) ? hist : []) {
    if (!isObj(h) || h.kind !== kind || !strs(h.languages).includes(lang)) continue
    if (h.action === 'edited') edited = true
    else if (h.action === 'translated') edited = false
  }
  return edited
}

// Knopf «fr und it neu übersetzen» (Lauf mit force translate): Sprachen aus kinds[K].translateDue,
// etwa wenn eine Übersetzung nach einer Bearbeitung in de gescheitert ist (Modellfehler, Deckel,
// Lauf verdrängt, Datei inzwischen geändert). Nicht bei einer von Hand abgelehnten Textart und
// nicht ohne gültige Session (der Zugang verlangt eine vierstellige)
export function retranslateLangs(b: Business, kind: Kind): Lang[] {
  if (intervention(b, kind)?.status === 'rejected' || !isSession(newestSession(b))) return []
  return b.kinds[kind].translateDue
}

// Name des Knopfs: «fr und it neu übersetzen», bzw. nur die Sprache, die der Lauf neu übersetzt
export function retranslateLabel(langs: readonly Lang[]): string {
  return `${langs.join(' und ')} neu übersetzen`
}

// Geschäfte des Entwurfs mit Übersetzungsauftrag
export function translateCount(draft: Draft): number {
  return Object.values(draft).filter((d) => d.translate?.kinds.length).length
}

// --- Läufe (Spec 7) ---------------------------------------------------------------------------

export type RunRequest =
  | { type: 'texte'; session: number; ids: string[]; kinds?: Kind[]; force?: 'rewrite' | 'regenerate' | 'translate' }
  | { type: 'veroeffentlichen' }
export type RunKind = 'write' | 'rewrite' | 'regenerate' | 'translate' | 'publish'

// Kosten nach dem Bauplan (Stand 16.12.2026): Schätzung pro Geschäft, gezeigt vor jedem Start
export const RUN_COST: Record<RunKind, string> = {
  write: 'etwa 2 Rappen (KI, Infomaniak)',
  rewrite: 'etwa 1 Rappen (KI, Infomaniak)',
  regenerate: 'etwa 2 Rappen (KI, Infomaniak)',
  // wie beim Häkchen «fr und it danach neu übersetzen» (TRANSLATE_HINT)
  translate: 'etwa 0.2 Rappen pro Textart (KI, Infomaniak)',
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
export const runDone = (r: RunInfo) => DONE.has(r.state)
export function runFinished(runs: RunInfo[], label: string, since: string): boolean {
  const from = Date.parse(since) - 60_000
  const mine = runs.filter((r) => r.label === label && r.created != null && Date.parse(r.created) >= from)
  return mine.length > 0 && mine.every(runDone)
}

export function runRequest(b: Business, kind: Exclude<RunKind, 'publish'>, kinds: Kind[] = []): RunRequest {
  const session = newestSession(b)
  const ids = [b.number ?? String(b.id)]
  if (kind === 'rewrite' || kind === 'translate') return { type: 'texte', session, ids, kinds: KINDS.filter((k) => kinds.includes(k)), force: kind }
  if (kind === 'regenerate') return { type: 'texte', session, ids, force: 'regenerate' }
  return { type: 'texte', session, ids }
}

export interface RunInfo {
  workflow: string
  label: string
  state: string
  created: string | null
  url?: string | null
  id?: number | null // ID des Laufs auf GitHub
}

// Nach «Speichern»: die Übernahme im Workflow «Inhalte» (GET api/laeufe): der Lauf mit der ID aus
// der Antwort des Zugangs, ohne ID der erste seit dem Speichern (eine Minute Spielraum für die Uhr;
// nur für die Anzeige, es kann der Lauf eines anderen Entwurfs sein); null: noch nicht in der Liste.
// Der Website-Lauf danach steht nicht in der Liste; den neuen Stand zeigt erst «Neuen Stand laden».
export function adoptRun(runs: RunInfo[], since: string, id: number | null = null): RunInfo | null {
  if (id !== null) return runs.find((r) => r.label === 'Inhalte' && r.id === id) ?? null
  const from = Date.parse(since) - 60_000
  const mine = runs.filter((r) => r.label === 'Inhalte' && r.created != null && Date.parse(r.created) >= from)
  return mine.sort((a, b) => Date.parse(a.created ?? '') - Date.parse(b.created ?? ''))[0] ?? null
}
