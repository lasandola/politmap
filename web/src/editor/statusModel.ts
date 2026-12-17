// Datenmodell der Seite «Status» der Redaktion (M18, Tafel DSStatus vom 17.12.2026). Rein: alle
// Eingaben als Werte, die Uhr als Date; Probe in web/scripts/status-model.test.mjs.
//
// Grundlage ist die Antwort von GET api/status (deploy/redaktion/index.php, collect_status): Läufe
// heute und die letzten Läufe pro Workflow auf main, Jobs einzelner Läufe, offene Issues «Störung»
// (deploy/stoerung.py) mit gemergtem Pull Request, Bereiche aus config/stoerungen.yaml,
// Referenzfälle, Build online und frühere Stände, der letzte rote Lauf und die Dateien der Website
// (status.json, abruf.json, pruefung.json). Jeder Teil kann fehlen (null, Grund unter errors); die
// Seite zeigt dann nur diesen Teil als «nicht abrufbar».
//
// Regeln (ohne Schwellen, die Termine kommen aus abruf.json, die Wartezeit aus stoerungen.yaml):
// - Ein Rat ist «im Rückstand», wenn sein Issue «Zeitplan, <Rat>» oder «Zeitplan, Planung» offen
//   ist oder sein letzter Zeitplan-Job rot endete; «aktuell», wenn dieser Job grün war; sonst
//   «unbekannt».
// - Neu starten und Upload wiederholen bietet eine Störung nur in Klasse B an, und nur, wenn ihr
//   Bereich einen Nachversuch hat (retry in config/stoerungen.yaml): Ein Datenfehler (A) wird
//   durch einen Neustart nicht besser.
// - Status nie nur über Farbe: jeder Wert trägt ein Wort, Punkte der Zeitleiste dazu Grösse und Form.
// - Hosting (M17): Stand der Statusseite von Metanet aus dem Artefakt metanet-status (bereinigt von
//   deploy/metanet.py: Zustände, Zeiten, Titel ohne Servernamen). Fehlt es, bleibt der Platzhalter;
//   ist die Statusseite nicht lesbar, steht das so da (die Läufe laufen dann wie ohne sie). Älter
//   als STALE_HOURS gilt der Stand als veraltet (ohne Farbe). Hinweise (Klasse C, Wartung in einem
//   festen Termin) zählen nicht als Störung.
import { zurichParts } from '../lib/checkState.ts'

export type Council = 'nr' | 'sr'
export const COUNCILS: Council[] = ['nr', 'sr']
export const COUNCIL_NAME: Record<Council, string> = { nr: 'Nationalrat', sr: 'Ständerat' }

export interface StRun {
  id: number
  workflow: string | null
  name: string
  title: string
  event: string
  branch: string
  status: string
  conclusion: string | null
  created: string | null
  started: string | null
  updated: string | null
  attempt: number
  url: string | null
}

export interface StJob {
  name: string
  status: string
  conclusion: string | null
  completed: string | null
  steps?: { name: string; conclusion: string | null }[]
}

export interface StIssue {
  number: number
  title: string
  url: string | null
  created: string | null
  updated: string | null
  comments: number
  scope: string | null
  klass: 'A' | 'B' | 'C' | null
  since: string | null
  count: number | null
  lastRun: number | null
  what: string | null
  action: string | null
  fix?: { number: number; merged: string; url: string | null } | null
}

export interface StStoerungen {
  version: string
  retryMinutes: number
  scopes: Record<string, { title: string; retry: string | null }>
}

export interface StSite {
  status: { deployedAt: string | null; checkedAt: string | null; trigger: string | null; releases: string[] } | null
  abruf: {
    sessionTimes: string[]
    weekly: { isoWeekday: number; time: string } | null
    sessions: { council: Council; id: string; start: string; end: string }[]
  } | null
  pruefung: { runAt: string | null; lastCheckAt: string | null; lastCheckOk: boolean | null; lastFullAt: string | null } | null
}

export type MetanetState = 'ok' | 'eingeschraenkt' | 'ausfall' | 'wartung' | 'unbekannt'
export type MetanetRole = 'server' | 'network' | 'dns'

export interface StMetanetEntry {
  kind: 'wartung' | 'stoerung'
  title: string
  start: string | null
  end: string | null
  phase: 'laufend' | 'angekuendigt' | 'vorbei'
  affects: MetanetRole[]
}

// Artefakt metanet-status (deploy/metanet.py, zugeschnitten in lib.php metanet_status)
export interface StMetanet {
  fetchedAt: string
  readable: boolean
  problem: 'nicht_eingerichtet' | 'nicht_erreichbar' | 'nicht_lesbar' | 'komponente_fehlt' | null
  mode: 'verschieben' | 'anzeigen' | null
  server: MetanetState | null
  network: MetanetState | null
  dns: MetanetState | null
  maintenance: StMetanetEntry[]
  messages: StMetanetEntry[]
  pause: { kind: 'wartung' | 'stoerung'; until: string | null; affects: MetanetRole[] } | null
  artifactAt?: string
}

export type Part = 'runs' | 'recent' | 'jobs' | 'issues' | 'fixes' | 'stoerungen' | 'reference' | 'rollback' | 'metanet'

export interface StatusData {
  version: number
  fetchedAt: string
  repo: string
  site: StSite
  runs: StRun[] | null
  recent: Record<string, StRun[] | null> | null
  jobs: Record<string, StJob[]>
  issues: StIssue[] | null
  stoerungen: StStoerungen | null
  reference: { total: number; confirmed: number } | null
  online: number | null // Run-ID des Builds online (deployedAt aus status.json), null: unbekannt
  rollback: { id: number; created: string | null; url: string | null }[] | null
  rerun: StRun | null
  metanet: StMetanet | null // null: kein Artefakt (noch nicht eingerichtet) oder nicht abrufbar
  metanetPage: string | null // Link zur Statusseite (redaktion-daten, nicht im Repo)
  errors: Partial<Record<Part, string>>
}

// Antwort unbekannter Form auf das Nötige prüfen (ältere Zugänge, Fehlerseiten)
export function asStatus(raw: unknown): StatusData | null {
  if (!raw || typeof raw !== 'object') return null
  const d = raw as Partial<StatusData>
  if (typeof d.fetchedAt !== 'string' || !d.site || typeof d.site !== 'object') return null
  return {
    version: Number(d.version ?? 1),
    fetchedAt: d.fetchedAt,
    repo: typeof d.repo === 'string' ? d.repo : '',
    site: { status: d.site.status ?? null, abruf: d.site.abruf ?? null, pruefung: d.site.pruefung ?? null },
    runs: Array.isArray(d.runs) ? d.runs : null,
    recent: d.recent && typeof d.recent === 'object' && !Array.isArray(d.recent) ? d.recent : null,
    jobs: d.jobs && typeof d.jobs === 'object' && !Array.isArray(d.jobs) ? d.jobs : {},
    issues: Array.isArray(d.issues) ? d.issues : null,
    stoerungen: d.stoerungen && typeof d.stoerungen === 'object' && d.stoerungen.scopes && typeof d.stoerungen.scopes === 'object' ? d.stoerungen : null,
    reference: d.reference ?? null,
    online: typeof d.online === 'number' ? d.online : null,
    rollback: Array.isArray(d.rollback) ? d.rollback : null,
    rerun: d.rerun ?? null,
    metanet: d.metanet && typeof d.metanet === 'object' && typeof d.metanet.fetchedAt === 'string' && typeof d.metanet.readable === 'boolean'
      ? { ...d.metanet, maintenance: Array.isArray(d.metanet.maintenance) ? d.metanet.maintenance : [], messages: Array.isArray(d.metanet.messages) ? d.metanet.messages : [] }
      : null,
    metanetPage: typeof d.metanetPage === 'string' && /^https:\/\//.test(d.metanetPage) ? d.metanetPage : null,
    errors: d.errors && typeof d.errors === 'object' && !Array.isArray(d.errors) ? d.errors : {},
  }
}

// --- Zeit (Zürich) ---------------------------------------------------------------------------------

const WEEKDAYS = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']

function parse(iso: string | null | undefined): Date | null {
  if (!iso) return null
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

export function hhmm(iso: string | null | undefined): string {
  const d = parse(iso)
  if (!d) return ''
  const m = zurichParts(d).minute
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

export function zurichDay(d: Date): string {
  return zurichParts(d).day
}

export function addDays(day: string, n: number): string {
  const t = Date.UTC(Number(day.slice(0, 4)), Number(day.slice(5, 7)) - 1, Number(day.slice(8, 10))) + n * 86400000
  return new Date(t).toISOString().slice(0, 10)
}

function dayMonth(day: string, now: Date): string {
  const [y, m, d] = day.split('-')
  return `${Number(d)}.${Number(m)}.${y === zurichDay(now).slice(0, 4) ? '' : y}`
}

// «heute, 07:28», «gestern, 20:31», «16.12., 20:31» (anderes Jahr mit Jahr)
export function when(iso: string | null | undefined, now: Date): string {
  const d = parse(iso)
  if (!d) return 'unbekannt'
  const day = zurichDay(d)
  const today = zurichDay(now)
  const prefix = day === today ? 'heute' : day === addDays(today, -1) ? 'gestern' : dayMonth(day, now)
  return `${prefix}, ${hhmm(iso)}`
}

// Kurz: heute nur die Uhrzeit, sonst wie when
export function shortWhen(iso: string | null | undefined, now: Date): string {
  const d = parse(iso)
  if (!d) return 'unbekannt'
  return zurichDay(d) === zurichDay(now) ? hhmm(iso) : when(iso, now)
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

// --- Läufe -----------------------------------------------------------------------------------------

export type RunTone = 'ok' | 'fail' | 'cancelled' | 'running' | 'planned'
export const TONE_WORD: Record<RunTone, string> = {
  ok: 'grün',
  fail: 'rot',
  cancelled: 'abgelöst oder abgebrochen',
  running: 'läuft oder wartet',
  planned: 'geplant',
}

export function runTone(r: { status: string; conclusion: string | null }): RunTone {
  if (r.status !== 'completed') return 'running'
  if (r.conclusion === 'success') return 'ok'
  if (r.conclusion === 'failure' || r.conclusion === 'timed_out' || r.conclusion === 'startup_failure') return 'fail'
  return 'cancelled'
}

const byNewest = (a: StRun, b: StRun) => String(b.created ?? '').localeCompare(String(a.created ?? '')) || b.id - a.id

export function recentRuns(data: StatusData, workflow: string): StRun[] | null {
  const list = data.recent?.[workflow]
  return Array.isArray(list) ? [...list].sort(byNewest) : null
}

function newestDone(data: StatusData, workflow: string): StRun | null | undefined {
  const list = recentRuns(data, workflow)
  if (list === null) return undefined
  return list.find((r) => r.status === 'completed') ?? null
}

export function runLink(repo: string, id: number | null): string | null {
  return id && /^[\w.-]+\/[\w.-]+$/.test(repo) ? `https://github.com/${repo}/actions/runs/${id}` : null
}

// --- Störungen ---------------------------------------------------------------------------------------

export function openIssues(data: StatusData): StIssue[] | null {
  if (!data.issues) return null
  const rank = (i: StIssue) => (i.klass === 'A' ? 0 : i.klass === 'B' ? 1 : 2)
  return [...data.issues].sort((a, b) => rank(a) - rank(b) || String(b.since ?? b.created ?? '').localeCompare(String(a.since ?? a.created ?? '')))
}

export const issueTitle = (i: StIssue) => i.title.replace(/^(Störung|Hinweis):\s*/, '')

// Workflow des Nachversuchs eines Bereichs (retry in config/stoerungen.yaml, über api/status);
// null: Bereich ohne Nachversuch, unbekannt oder Konfiguration nicht abrufbar
export function scopeRetry(data: StatusData, scope: string | null): string | null {
  return (scope && data.stoerungen?.scopes[scope]?.retry) || null
}

export type ActionType = 'veroeffentlichen' | 'upload' | 'rerun' | 'rollback'

export interface IncidentLink {
  label: string
  href: string
}

export interface IncidentView {
  number: number
  klass: 'A' | 'B' | 'C' | null
  chip: string
  fixed: string | null // «Behoben, Bestätigung offen» (gemergter Pull Request nach dem letzten Fehlversuch)
  title: string
  since: string
  what: string | null
  action: string | null
  facts: { label: string; value: string }[]
  actions: ActionType[] // Knöpfe mit Lauf (Upload wiederholen, Rote Schritte neu starten)
  toKi: boolean // Link zum Dashboard KI-Texte
  links: IncidentLink[]
}

function findRun(data: StatusData, id: number | null): StRun | null {
  if (!id) return null
  for (const r of [...(data.runs ?? []), ...Object.values(data.recent ?? {}).flatMap((l) => l ?? [])]) if (r.id === id) return r
  return null
}

// Rat eines Bereichs (zeitplan-nr, texte-zurueckgehalten-sr …); «zeitplan-plan» betrifft beide
function scopeCouncils(scope: string | null): Council[] {
  if (scope === 'zeitplan-plan') return [...COUNCILS]
  const m = scope ? /^(?:zeitplan|texte-zurueckgehalten)-(nr|sr)$/.exec(scope) : null
  return m ? [m[1] as Council] : []
}

// Nächster Versuch einer Störung, soweit aus den Daten ableitbar: ein wartender Nachversuch
// (Start plus Wartezeit aus stoerungen.yaml) oder für Zeitplan und zurückgehaltene Texte der
// nächste feste Termin, an Sessionstagen «oder früher» (Prüfung auf neue Abstimmungen). Sonst null.
export function nextAttempt(data: StatusData, issue: StIssue, now: Date): string | null {
  const retry = scopeRetry(data, issue.scope)
  if (issue.klass === 'B' && retry && data.stoerungen) {
    const waiting = (data.runs ?? [])
      .filter((r) => r.workflow === 'nachversuch.yml' && r.status !== 'completed' && r.title === `Nachversuch ${retry}`)
      .sort(byNewest)[0]
    const start = parse(waiting?.created)
    if (start) return `${shortWhen(new Date(start.getTime() + data.stoerungen.retryMinutes * 60000).toISOString(), now)} (Nachversuch)`
  }
  const councils = scopeCouncils(issue.scope)
  if (councils.length === 0 || !data.site.abruf) return null
  const next = nextFixed(data, councils[0], now)
  if (next === 'unbekannt') return null
  return councils.some((c) => inWindow(data, c, zurichDay(now), false)) ? `${next} oder früher` : next
}

export function incidents(data: StatusData, now: Date): IncidentView[] | null {
  const list = openIssues(data)
  if (!list) return null
  return list.map((i) => {
    const klass = i.klass === 'A' || i.klass === 'B' || i.klass === 'C' ? i.klass : null
    const retry = klass === 'B' ? scopeRetry(data, i.scope) : null
    const actions: ActionType[] = []
    if (retry === 'deploy.yml' && i.scope === 'website-upload') actions.push('upload')
    if (retry && data.rerun && (data.rerun.workflow === retry || data.rerun.id === i.lastRun)) actions.push('rerun')
    const run = runLink(data.repo, i.lastRun)
    const links: IncidentLink[] = []
    if (run) links.push({ label: /Prüfbericht/.test(i.title) ? 'Prüfbericht ansehen' : 'Letzten Lauf ansehen', href: run })
    if (i.fix?.url) links.push({ label: `Pull Request ${i.fix.number}`, href: i.fix.url })
    if (i.url) links.push({ label: 'Störung auf GitHub', href: i.url })
    // «Was» ohne die Klasse (steht im Chip) und nicht, wenn es nur den Titel wiederholt
    const what = i.what?.replace(/\s*Klasse [ABC] \([^)]*\)\.?$/, '').trim() || null
    // Zuletzt: Zeit des letzten Fehlversuchs, wenn sein Lauf gelesen ist (das Issue ändert sich
    // auch mit Kommentaren)
    const lastFail = findRun(data, i.lastRun)?.created ?? i.updated
    const fixed = i.fix && lastFail && i.fix.merged > lastFail ? `Behoben mit Pull Request ${i.fix.number}; der nächste Lauf bestätigt es.` : null
    const next = nextAttempt(data, i, now)
    // Hinweis (Klasse C): kein Fehlversuch, nur seit wann
    const facts = klass === 'C' ? [] : [
      { label: 'Fehlversuche', value: i.count === null ? 'unbekannt' : String(i.count) },
      { label: 'Zuletzt', value: shortWhen(lastFail, now) },
    ]
    if (next) facts.push({ label: 'Nächster Versuch', value: next })
    if (i.comments > 0) facts.push({ label: 'Kommentare', value: String(i.comments) })
    return {
      number: i.number,
      klass,
      chip: klass === 'A' ? 'Klasse A · Daten' : klass === 'B' ? 'Klasse B · Betrieb' : klass === 'C' ? 'Hinweis' : 'Störung',
      fixed,
      title: issueTitle(i),
      since: `seit ${shortWhen(i.since ?? i.created, now)}`,
      what: what && !i.title.includes(what.replace(/\.$/, '')) ? what : null,
      action: i.action,
      facts,
      actions,
      toKi: i.scope !== null && (i.scope === 'ki-texte' || i.scope === 'inhalte' || i.scope.startsWith('texte-zurueckgehalten-')),
      links,
    }
  })
}

// --- Räte ------------------------------------------------------------------------------------------

export type Tone = 'ok' | 'fail' | 'warn' | 'none' | 'running'

export interface Line {
  text: string
  tone: Tone | null // null: ohne Punkt
  href?: string | null
}

export interface CouncilView {
  council: Council
  name: string
  state: 'ok' | 'behind' | 'unknown'
  chip: string
  online: Line
  lastRun: Line
  lastCheck: Line
  next: string
  bar: { value: string; sub: string; tone: Tone }
  job: { run: StRun; job: StJob } | null
}

// Stand online eines Rats: Abruf des neusten Release in status.json (Tag …-YYYYMMDDTHHMMSSZ)
export function onlineStamp(site: StSite, council: Council): string | null {
  const stamps = (site.status?.releases ?? [])
    .map((t) => new RegExp(`^daten-${council}-leg\\d+-(\\d{4})(\\d\\d)(\\d\\d)T(\\d\\d)(\\d\\d)(\\d\\d)Z$`).exec(t))
    .filter((m): m is RegExpExecArray => m !== null)
    .map((m) => `${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}Z`)
    .sort()
  return stamps.at(-1) ?? null
}

// Letzter fertiger Zeitplan-Job «<rat> Legislatur <n> / run» (mit dem Lauf)
export function councilJob(data: StatusData, council: Council): { run: StRun; job: StJob; release: StJob | null } | null {
  for (const run of recentRuns(data, 'zeitplan.yml') ?? []) {
    const jobs = data.jobs[String(run.id)] ?? []
    const job = jobs.find((j) => new RegExp(`^${council} Legislatur \\d+ / run$`).test(j.name) && j.conclusion !== null && j.conclusion !== 'skipped')
    if (job) {
      const release = jobs.find((j) => new RegExp(`^${council} Legislatur \\d+ / release$`).test(j.name)) ?? null
      return { run, job, release }
    }
  }
  return null
}

// Sessionstage eines Rats aus abruf.json: erster bis letzter Tag, mit Schlusslauf am Tag danach
function inWindow(data: StatusData, council: Council, day: string, closing: boolean): boolean {
  return (data.site.abruf?.sessions ?? []).some((s) => s.council === council && s.start <= day && day <= (closing ? addDays(s.end, 1) : s.end))
}

export function nextFixed(data: StatusData, council: Council, now: Date): string {
  const abruf = data.site.abruf
  if (!abruf) return 'unbekannt'
  const { day, minute, isoWeekday } = zurichParts(now)
  const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))
  const times = [...abruf.sessionTimes].sort()
  if (inWindow(data, council, day, true)) {
    const later = times.find((t) => toMin(t) > minute)
    if (later) return later
    if (inWindow(data, council, addDays(day, 1), true) && times[0]) return `morgen, ${times[0]}`
  }
  if (abruf.weekly) {
    const w = abruf.weekly
    let ahead = (w.isoWeekday - isoWeekday + 7) % 7
    if (ahead === 0 && toMin(w.time) <= minute) ahead = 7
    const label = ahead === 0 ? 'heute' : ahead === 1 ? 'morgen' : WEEKDAYS[w.isoWeekday - 1]
    return `${label}, ${w.time}${ahead > 1 ? ' (wöchentlich)' : ''}`
  }
  return 'unbekannt'
}

function checkLine(data: StatusData, council: Council, now: Date): Line {
  if (data.site.abruf && !inWindow(data, council, zurichDay(now), false)) return { text: 'nur an Sessionstagen', tone: null }
  const pruefen = recentRuns(data, 'pruefen.yml')?.[0]
  if (pruefen) {
    const time = shortWhen(pruefen.created, now)
    const tone = runTone(pruefen)
    if (tone === 'running') return { text: `${time} · läuft`, tone: 'running', href: pruefen.url }
    if (tone === 'fail') return { text: `${time} · rot`, tone: 'fail', href: pruefen.url }
    const start = parse(pruefen.created)?.getTime() ?? 0
    const end = (parse(pruefen.updated)?.getTime() ?? start) + 120000
    const started = [...(data.runs ?? []), ...(recentRuns(data, 'zeitplan.yml') ?? [])].some((r) => {
      const t = parse(r.created)?.getTime() ?? 0
      return r.workflow === 'zeitplan.yml' && r.title === 'Zeitplan (Prüfen)' && t >= start && t <= end
    })
    return { text: `${time} · ${started ? 'neue Abstimmungen, Abruf gestartet' : 'kein neuer Abruf'}`, tone: 'ok', href: pruefen.url }
  }
  const p = data.site.pruefung
  if (p?.lastCheckAt) return { text: `${shortWhen(p.lastCheckAt, now)} · ${p.lastCheckOk === false ? 'Start abgelehnt' : 'gestartet'}`, tone: p.lastCheckOk === false ? 'fail' : 'ok' }
  return { text: 'unbekannt', tone: 'none' }
}

export function councilView(data: StatusData, council: Council, now: Date): CouncilView {
  const name = COUNCIL_NAME[council]
  const stamp = onlineStamp(data.site, council)
  const found = councilJob(data, council)
  const issue = (data.issues ?? []).find((i) => i.scope === `zeitplan-${council}`) ?? (data.issues ?? []).find((i) => i.scope === 'zeitplan-plan') ?? null
  const failed = found !== null && (runTone(found.job) === 'fail' || (found.release !== null && runTone(found.release) === 'fail'))
  const state: CouncilView['state'] = issue || failed ? 'behind' : found && runTone(found.job) === 'ok' ? 'ok' : 'unknown'
  const next = nextFixed(data, council, now)
  const zeitplan = recentRuns(data, 'zeitplan.yml')
  const running = zeitplan?.find((r) => r.status !== 'completed') ?? null
  let lastRun: Line
  if (running) lastRun = { text: `${shortWhen(running.created, now)} · läuft`, tone: 'running', href: running.url }
  else if (found) {
    const red = failed ? (issue && /Prüfbericht/.test(issue.title) ? 'Prüfbericht rot' : 'rot') : null
    lastRun = { text: `${shortWhen(found.run.created, now)} · ${red ?? (runTone(found.job) === 'ok' ? 'Prüfbericht grün' : 'abgebrochen')}`, tone: red ? 'fail' : runTone(found.job) === 'ok' ? 'ok' : 'none', href: found.run.url }
  } else lastRun = { text: zeitplan === null ? 'nicht abrufbar' : 'kein Lauf gelesen', tone: 'none' }
  const onlineTone: Tone = state === 'behind' ? 'fail' : state === 'ok' ? 'ok' : 'none'
  const online: Line = { text: stamp ? `Stand ${when(stamp, now)}` : data.site.status ? 'kein Stand' : 'status.json nicht lesbar', tone: onlineTone }
  let sub: string
  if (state === 'behind') sub = `${issue?.count ? `${issue.count} ${issue.count === 1 ? 'Lauf' : 'Läufe'} rot` : 'letzter Lauf rot'} · nächster ${next}`
  else if (found) sub = `letzter Lauf ${shortWhen(found.run.created, now)} · ${runTone(found.job) === 'ok' ? 'grün' : 'abgebrochen'}`
  else sub = `nächster ${next}`
  return {
    council,
    name,
    state,
    chip: state === 'behind' ? 'Im Rückstand' : state === 'ok' ? 'Aktuell' : 'Unbekannt',
    online,
    lastRun,
    lastCheck: checkLine(data, council, now),
    next,
    bar: { value: stamp ? cap(when(stamp, now)) : 'unbekannt', sub, tone: onlineTone },
    job: found ? { run: found.run, job: found.job } : null,
  }
}

// --- Kopf -----------------------------------------------------------------------------------------

export interface HeadView {
  title: string
  lead: string
  total: { value: string; sub: string; tone: Tone }
  councils: CouncilView[]
  primary: ActionType | null // Hauptknopf im Kopf neben «Jetzt veröffentlichen»
}

export function headView(data: StatusData, now: Date): HeadView {
  const councils = COUNCILS.map((c) => councilView(data, c, now))
  const all = openIssues(data)
  const hints = (all ?? []).filter((i) => i.klass === 'C')
  const issues = all && all.filter((i) => i.klass !== 'C')
  const behind = councils.filter((c) => c.state === 'behind')
  const n = issues?.length ?? 0
  let title: string
  if (behind.length === 2) title = 'Beide Räte warten auf den nächsten Lauf'
  else if (behind.length === 1) title = `${behind[0].name} wartet auf den nächsten Lauf`
  else if (issues === null) title = 'Störungen nicht abrufbar'
  else if (n > 0) title = n === 1 ? 'Eine Störung ist offen' : `${n} Störungen sind offen`
  else if (councils.every((c) => c.state === 'ok')) title = 'Alles läuft wie geplant'
  else title = 'Keine Störung offen'
  const parts: string[] = []
  if (issues && n > 0) parts.push(`Offen: ${issues.map(issueTitle).join('; ')}.`)
  if (behind.length > 0 || n > 0) parts.push('Online bleibt der letzte gute Stand.')
  else if (councils.every((c) => c.state === 'ok')) parts.push(`Beide Räte sind auf dem Stand ihres letzten Laufs. Nächster fester Termin: ${councils[0].next}.`)
  if (hints.length > 0) parts.push(`Hinweis: ${hints.map(issueTitle).join('; ')}.`)
  if (Object.keys(data.errors).length > 0) parts.push('Ein Teil der Angaben ist gerade nicht abrufbar.')
  const counts = { A: 0, B: 0, other: 0 }
  for (const i of issues ?? []) counts[i.klass === 'A' ? 'A' : i.klass === 'B' ? 'B' : 'other'] += 1
  const red = (data.runs ?? []).filter((r) => runTone(r) === 'fail').length
  const total =
    issues === null
      ? { value: 'nicht abrufbar', sub: 'Issues auf GitHub', tone: 'none' as Tone }
      : n === 0
        ? { value: 'Keine Störung', sub: data.runs ? `heute ${red} ${red === 1 ? 'Lauf' : 'Läufe'} rot` : 'Läufe nicht abrufbar', tone: 'ok' as Tone }
        : {
            value: `${n} ${n === 1 ? 'Störung' : 'Störungen'} offen`,
            sub: [counts.A && `${counts.A} Daten`, counts.B && `${counts.B} Betrieb`, counts.other && `${counts.other} ohne Klasse`].filter(Boolean).join(', '),
            tone: 'fail' as Tone,
          }
  // Hauptknopf nur aus den Störungen (Klasse B mit Nachversuch), wie auf ihren Karten
  const offered = (incidents(data, now) ?? []).flatMap((i) => i.actions)
  const primary: ActionType | null = offered.includes('upload') ? 'upload' : offered.includes('rerun') ? 'rerun' : null
  return { title, lead: parts.join(' '), total, councils, primary }
}

// --- Zeitleiste «Läufe heute» -----------------------------------------------------------------------

// Reihenfolge der Zeilen; weitere Workflows danach nach Name
const ORDER = ['zeitplan.yml', 'pruefen.yml', 'deploy.yml', 'texte.yml', 'inhalte.yml', 'pipeline.yml', 'ueberwachung.yml', 'nachversuch.yml',
  'nachkontrolle.yml', 'checks.yml', 'ci.yml', 'ci-web.yml', 'audit.yml']
const DRAW: Record<RunTone, number> = { planned: 0, ok: 1, cancelled: 2, running: 3, fail: 4 }

export interface TimelinePoint {
  key: string
  minute: number
  tone: RunTone
  time: string
  url: string | null
  label: string // vorgelesen und als Titel: «Website, 08:16, rot»
}

export interface TimelineRow {
  key: string
  name: string
  points: TimelinePoint[] // in Zeichenfolge (rot zuletzt, oben)
  counts: Partial<Record<RunTone, number>>
}

export interface TimelineView {
  day: string
  nowMinute: number
  rows: TimelineRow[] | null
}

export function timeline(data: StatusData, now: Date): TimelineView {
  const { day, minute } = zurichParts(now)
  if (!data.runs) return { day, nowMinute: minute, rows: null }
  const groups = new Map<string, { name: string; runs: StRun[] }>()
  for (const r of data.runs) {
    const d = parse(r.created)
    if (!d || zurichDay(d) !== day) continue
    const key = r.workflow ?? r.name
    const g = groups.get(key) ?? { name: r.name || key, runs: [] }
    g.runs.push(r)
    groups.set(key, g)
  }
  if (!groups.has('zeitplan.yml')) groups.set('zeitplan.yml', { name: 'Zeitplan', runs: [] })
  const rank = (k: string) => (ORDER.includes(k) ? ORDER.indexOf(k) : ORDER.length)
  const keys = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || groups.get(a)!.name.localeCompare(groups.get(b)!.name, 'de'))
  const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))
  const rows = keys.map((key) => {
    const g = groups.get(key)!
    const points: TimelinePoint[] = g.runs.map((r) => {
      const tone = runTone(r)
      const time = hhmm(r.created)
      return { key: String(r.id), minute: zurichParts(parse(r.created)!).minute, tone, time, url: r.url, label: `${g.name}, ${time}, ${TONE_WORD[tone]}` }
    })
    if (key === 'zeitplan.yml') {
      for (const t of plannedTimes(data, now)) {
        if (toMin(t) > minute) points.push({ key: `plan-${t}`, minute: toMin(t), tone: 'planned', time: t, url: null, label: `${g.name}, ${t}, geplant` })
      }
    }
    points.sort((a, b) => DRAW[a.tone] - DRAW[b.tone] || a.minute - b.minute)
    const counts: Partial<Record<RunTone, number>> = {}
    for (const p of points) counts[p.tone] = (counts[p.tone] ?? 0) + 1
    return { key, name: g.name, points, counts }
  })
  return { day, nowMinute: minute, rows }
}

// Feste Termine des Zeitplans heute: an Sessionstagen (mit Schlusslauf) die Termine aus abruf.json,
// sonst der Wochenlauf
export function plannedTimes(data: StatusData, now: Date): string[] {
  const abruf = data.site.abruf
  if (!abruf) return []
  const { day, isoWeekday } = zurichParts(now)
  if (COUNCILS.some((c) => inWindow(data, c, day, true))) return [...abruf.sessionTimes].sort()
  return abruf.weekly && abruf.weekly.isoWeekday === isoWeekday ? [abruf.weekly.time] : []
}

// Kurzfassung einer Zeile für die Liste am Handy: «3 grün, 1 rot»
export function countText(counts: Partial<Record<RunTone, number>>): string {
  const order: RunTone[] = ['fail', 'running', 'ok', 'cancelled', 'planned']
  const word: Record<RunTone, string> = { fail: 'rot', running: 'läuft', ok: 'grün', cancelled: 'abgelöst', planned: 'geplant' }
  return order.filter((t) => counts[t]).map((t) => `${counts[t]} ${word[t]}`).join(', ') || 'kein Lauf'
}

// --- Kennzahlen: Korrekte Daten, Hosting, Sicherheit ---------------------------------------------------

export interface Metric {
  key: string
  label: string
  value: string
  tone: Tone
  sub: string
  href?: string | null
  linkLabel?: string
}

const toneOf = (r: { status: string; conclusion: string | null }): Tone => {
  const t = runTone(r)
  return t === 'ok' ? 'ok' : t === 'fail' ? 'fail' : t === 'running' ? 'running' : 'none'
}
const valueOf = (t: Tone) => ({ ok: 'Grün', fail: 'Rot', running: 'Läuft', warn: 'Hinweis', none: 'Abgebrochen' })[t]

export function dataMetrics(data: StatusData, now: Date): Metric[] {
  const out: Metric[] = []
  for (const c of COUNCILS) {
    const found = councilJob(data, c)
    const leg = found ? /Legislatur (\d+)/.exec(found.job.name)?.[1] : null
    const t = found ? toneOf(found.job) : 'none'
    out.push({
      key: `check-${c}`,
      label: `Zweite Nachrechnung ${COUNCIL_NAME[c]}`,
      value: found ? valueOf(t) : recentRuns(data, 'zeitplan.yml') === null ? 'Nicht abrufbar' : 'Kein Lauf',
      tone: t,
      sub: found ? `Lauf ${shortWhen(found.run.created, now)}${leg ? `, Legislatur ${leg}` : ''}` : 'im Zeitplan',
      href: found?.run.url ?? null,
      linkLabel: 'Lauf ansehen',
    })
  }
  out.push(smokeMetric(data, now))
  const ref = data.reference
  out.push({
    key: 'reference',
    label: 'Referenzfälle von Hand bestätigt',
    value: ref ? `${ref.confirmed} von ${ref.total}` : 'Nicht abrufbar',
    tone: ref ? (ref.confirmed === ref.total ? 'ok' : 'warn') : 'none',
    sub: 'gegen das amtliche Protokoll',
  })
  const recheck = recentRuns(data, 'nachkontrolle.yml')
  const last = recheck?.[0] ?? null
  const recheckIssue = (data.issues ?? []).some((i) => i.scope?.startsWith('nachkontrolle-'))
  out.push({
    key: 'recheck',
    label: 'Abgleich mit ws.parl.ch',
    value: recheck === null ? 'Nicht abrufbar' : last ? valueOf(toneOf(last)) : 'Noch nie',
    tone: last ? toneOf(last) : 'none',
    sub: last
      ? `Lauf ${when(last.created, now)}${runTone(last) === 'ok' ? ' · keine Unterschiede' : runTone(last) === 'fail' ? ` · ${recheckIssue ? 'Störung offen' : 'Unterschiede oder Abruffehler'}` : ''}`
      : 'abgeschlossene Sessionen, monatlich geplant',
    href: last?.url ?? null,
    linkLabel: 'Lauf ansehen',
  })
  const texts = newestDone(data, 'texte.yml')
  const withheld = (data.issues ?? []).filter((i) => i.scope?.startsWith('texte-zurueckgehalten-'))
  const where = withheld.map((i) => (i.scope?.endsWith('-nr') ? 'Nationalrat' : i.scope?.endsWith('-sr') ? 'Ständerat' : issueTitle(i))).join(', ')
  out.push({
    key: 'texts',
    label: 'KI-Texte vor dem Hauptstand geprüft',
    value: withheld.length ? 'Zurückgehalten' : texts === undefined ? 'Nicht abrufbar' : texts ? valueOf(toneOf(texts)) : 'Kein Lauf',
    tone: withheld.length ? 'warn' : texts ? toneOf(texts) : 'none',
    sub: withheld.length
      ? `Texte zurückgehalten: ${where} · Daten online`
      : `${texts ? `letzter Lauf ${shortWhen(texts.created, now)}` : 'Workflow «KI-Texte»'}${data.issues ? ' · keine zurückgehalten' : ''}`,
    href: texts?.url ?? null,
    linkLabel: 'Lauf ansehen',
  })
  return out
}

// Rauchtest nach dem letzten Upload: Schritte des Jobs «upload» im neusten Website-Lauf mit Upload
export function smokeMetric(data: StatusData, now: Date): Metric {
  const base = { key: 'smoke', label: 'Rauchtest nach Upload', linkLabel: 'Lauf ansehen' }
  const runs = recentRuns(data, 'deploy.yml')
  for (const run of runs ?? []) {
    const job = (data.jobs[String(run.id)] ?? []).find((j) => j.name === 'upload' && j.conclusion !== null && j.conclusion !== 'skipped')
    if (!job) continue
    const step = (n: string) => job.steps?.find((s) => s.name === n)?.conclusion ?? null
    const time = shortWhen(job.completed ?? run.created, now)
    const smoke = step('Rauchtest')
    const sorted = step('Rauchtest einordnen')
    if (job.conclusion === 'success' && step('Verschoben wegen Metanet') === 'success')
      return { ...base, value: 'Verschoben', tone: 'warn', sub: `${time} · Störung oder Wartung bei Metanet, Nachversuch nach dem Ende`, href: run.url }
    if (job.conclusion === 'success' && smoke === 'success' && (sorted === null || sorted === 'skipped'))
      return { ...base, value: 'Grün', tone: 'ok', sub: `${time} · alle Daten Byte für Byte`, href: run.url }
    if (job.conclusion === 'success' && (smoke === 'skipped' || (sorted !== null && sorted !== 'skipped')))
      return { ...base, value: 'Nachversuch', tone: 'warn', sub: `${time} · Hosting nicht erreichbar, zweiter Versuch folgt`, href: run.url }
    if (job.conclusion === 'success') return { ...base, value: 'Grün', tone: 'ok', sub: `${time} · Upload und Prüfung`, href: run.url }
    return { ...base, value: valueOf(toneOf(job)), tone: toneOf(job), sub: `${time} · Upload oder Rauchtest`, href: run.url }
  }
  return { ...base, value: runs === null ? 'Nicht abrufbar' : 'Kein Upload', tone: 'none', sub: 'in den letzten Website-Läufen' }
}

// --- Hosting: Statusseite von Metanet (M17) ---------------------------------------------------------

export const STALE_HOURS = 26 // Überwachung täglich: älter heisst, sie ist ausgefallen

const METANET_WORD: Record<MetanetState, string> = { ok: 'Funktionsbereit', eingeschraenkt: 'Eingeschränkt', ausfall: 'Ausfall', wartung: 'Wartung', unbekannt: 'Unbekannt' }
const METANET_TONE: Record<MetanetState, Tone> = { ok: 'ok', eingeschraenkt: 'warn', ausfall: 'fail', wartung: 'warn', unbekannt: 'none' }
const PROBLEM_WORD: Record<NonNullable<StMetanet['problem']>, string> = {
  nicht_eingerichtet: 'nicht eingerichtet',
  nicht_erreichbar: 'nicht erreichbar',
  nicht_lesbar: 'Antwort in unbekannter Form',
  komponente_fehlt: 'unser Server steht nicht darauf',
}

// «18.12., 20:00 bis 19.12., 06:00»; am selben Tag «heute, 20:00 bis 22:00»; ohne Ende «seit …»
export function rangeText(start: string | null, end: string | null, now: Date): string {
  // Wie die Statusseite: Datum statt «gestern», nur heute als Wort
  const at = (iso: string | null) => {
    const d = parse(iso)
    if (!d) return 'unbekannt'
    return `${zurichDay(d) === zurichDay(now) ? 'heute' : dayMonth(zurichDay(d), now)}, ${hhmm(iso)}`
  }
  if (!start && !end) return 'ohne Zeitangabe'
  if (!end) return `ab ${at(start)}`
  if (!start) return `bis ${at(end)}`
  const s = parse(start)
  const e = parse(end)
  const same = s && e && zurichDay(s) === zurichDay(e)
  return `${at(start)} bis ${same ? hhmm(end) : at(end)}`
}

export interface HostingView {
  connected: boolean // Artefakt metanet-status gelesen
  stale: boolean
  bar: { value: string; sub: string; tone: Tone }
  lead: string
  rows: { label: string; line: Line }[]
  messages: { key: string; chip: string; when: string; title: string }[] | null // null: kein lesbarer Stand
  empty: string // Text ohne Meldungen bzw. ohne Stand
  policy: string // «So handelt das System»
  page: string | null
}

// Letzte Überwachung (erreichbar, Zertifikat) aus den gelesenen Jobs
function monitorRow(data: StatusData, now: Date): { label: string; line: Line } {
  let best: { job: StJob; run: StRun } | null = null
  for (const wf of ['deploy.yml', 'zeitplan.yml']) {
    for (const run of recentRuns(data, wf) ?? []) {
      const job = (data.jobs[String(run.id)] ?? []).find((j) => (j.name === 'check / site' || j.name === 'ueberwachung / site') && j.conclusion !== null && j.conclusion !== 'skipped')
      if (job && (!best || String(job.completed ?? '') > String(best.job.completed ?? ''))) best = { job, run }
    }
  }
  return {
    label: 'Website erreichbar, Zertifikat',
    line: best
      ? { text: `${runTone(best.job) === 'ok' ? 'grün' : runTone(best.job) === 'fail' ? 'rot' : 'abgebrochen'}, Überwachung ${shortWhen(best.job.completed ?? best.run.created, now)}`, tone: toneOf(best.job), href: best.run.url }
      : { text: 'keine Überwachung gelesen', tone: 'none' },
  }
}

export function hostingView(data: StatusData, now: Date): HostingView {
  const m = data.metanet
  const monitor = monitorRow(data, now)
  const page = data.metanetPage
  if (!m) {
    const problem = data.errors.metanet
    return {
      connected: false,
      stale: false,
      bar: problem ? { value: 'Nicht abrufbar', sub: 'Stand von Metanet', tone: 'none' } : { value: 'Nicht verbunden', sub: 'Statusseite folgt', tone: 'none' },
      lead: problem
        ? 'Der Stand der Statusseite von Metanet ist gerade nicht abrufbar. Die Überwachung zeigt, ob die Website erreichbar ist.'
        : 'Die Statusseite von Metanet ist noch nicht verbunden. Bis dahin zeigt die Überwachung, ob die Website erreichbar ist.',
      rows: [{ label: 'Statusseite von Metanet', line: problem ? { text: `nicht abrufbar: ${problem}`, tone: 'none' } : { text: 'noch nicht verbunden', tone: 'none' } }, monitor],
      messages: null,
      empty: problem
        ? 'Meldungen und Wartungen von Metanet sind gerade nicht abrufbar (Grund oben).'
        : 'Statusseite von Metanet: noch nicht verbunden. Sobald sie verbunden ist, stehen hier Zustand des Servers, Netzwerk, DNS und angekündigte Wartungen.',
      policy: 'Ist das Hosting beim Upload nicht erreichbar, versucht es das System nach einer Wartezeit ein zweites Mal. Erst wenn auch das scheitert, öffnet sich eine Störung.',
      page,
    }
  }
  const fetched = parse(m.fetchedAt)
  const stale = !fetched || now.getTime() - fetched.getTime() > STALE_HOURS * 3600000
  const read = `gelesen ${shortWhen(m.fetchedAt, now)}`
  const lead = `Aus der Statusseite von Metanet, gelesen bei jeder Überwachung und an Sessionstagen alle 15 Minuten. ${stale ? `Der letzte Stand ist veraltet (${when(m.fetchedAt, now)}).` : `Zuletzt ${when(m.fetchedAt, now)}.`}`
  const policy =
    m.mode === 'anzeigen'
      ? 'Metanet wird nur angezeigt: Upload und Überwachung laufen auch während einer gemeldeten Wartung. Scheitert ein Lauf, während Metanet eine Störung meldet, versucht es das System nach einer Wartezeit ein zweites Mal.'
      : 'Meldet Metanet eine Störung oder Wartung an unserem Server oder am Netzwerk, versucht das System nichts und wartet bis zum gemeldeten Ende, bei langen Wartungen bis zum nächsten festen Termin. Fällt eine Wartung in einen Sessionstermin, kommt vorher ein Hinweis. Ist die Statusseite nicht lesbar, läuft alles wie ohne sie.'
  if (!m.readable) {
    const why = m.problem ? PROBLEM_WORD[m.problem] : 'nicht lesbar'
    return {
      connected: true,
      stale,
      bar: { value: 'Nicht lesbar', sub: `Statusseite ${why}`, tone: 'none' },
      lead,
      rows: [{ label: 'Statusseite von Metanet', line: { text: `${why}, ${read}; Läufe wie ohne sie`, tone: 'none' } }, monitor],
      messages: null,
      empty: `Statusseite von Metanet ${why}. Upload und Überwachung laufen wie ohne sie.`,
      policy,
      page,
    }
  }
  const state = (s: MetanetState | null): Line =>
    s ? { text: METANET_WORD[s], tone: stale ? 'none' : METANET_TONE[s] } : { text: 'nicht gefunden', tone: 'none' }
  const next = m.maintenance[0] ?? null
  const more = m.maintenance.length - 1
  const nextText = next
    ? `${next.phase === 'laufend' ? 'läuft, ' : ''}${rangeText(next.start, next.end, now)}${more > 0 ? ` (und ${more} weitere)` : ''}`
    : 'keine angekündigt'
  const pause = m.pause
  const pauseWord = pause ? (pause.kind === 'wartung' ? 'Wartung' : 'Störung') : ''
  const bar = stale
    ? { value: 'Veraltet', sub: `Stand ${when(m.fetchedAt, now)}`, tone: 'none' as Tone }
    : pause
      ? { value: pauseWord, sub: `${pause.until ? `bis ${shortWhen(pause.until, now)}` : 'ohne gemeldetes Ende'}${m.mode === 'verschieben' ? ', Läufe warten' : ''}`, tone: 'warn' as Tone }
      : {
          value: m.server ? METANET_WORD[m.server] : 'Nicht gefunden',
          sub: next ? (next.phase === 'laufend' ? `Wartung läuft, ${rangeText(null, next.end, now)}` : `Wartung ${rangeText(next.start, next.end, now)}`) : 'keine Wartung angekündigt',
          tone: m.server ? METANET_TONE[m.server] : ('none' as Tone),
        }
  const rows: { label: string; line: Line }[] = [
    { label: 'Unser Server', line: state(m.server) },
    { label: 'Netzwerk', line: state(m.network) },
    { label: 'DNS', line: state(m.dns) },
    { label: 'Nächste Wartung', line: { text: nextText, tone: null } },
  ]
  if (pause)
    rows.push({
      label: 'Läufe',
      line: { text: m.mode === 'verschieben' ? `warten bis ${pause.until ? when(pause.until, now) : 'zum nächsten Versuch'}` : 'laufen weiter (nur anzeigen)', tone: 'warn' },
    })
  rows.push(monitor)
  rows.push({ label: 'Statusseite', line: { text: read, tone: stale ? 'none' : 'ok' } })
  return {
    connected: true,
    stale,
    bar,
    lead,
    rows,
    messages: m.messages.map((x, k) => ({
      key: `${k}-${x.start ?? ''}`,
      chip: x.kind === 'wartung' ? 'Wartung' : 'Störung',
      when: `${x.phase === 'laufend' ? 'läuft · ' : ''}${rangeText(x.start, x.end, now)}`,
      title: x.title,
    })),
    empty: 'Keine Meldungen zu unserem Server, zum Netzwerk oder zum DNS.',
    policy,
    page,
  }
}

// Zeilen des Abschnitts Hosting (Karte «Zustand»)
export function hostingRows(data: StatusData, now: Date): { label: string; line: Line }[] {
  return hostingView(data, now).rows
}

export function securityMetrics(data: StatusData, now: Date): Metric[] {
  const repo = /^[\w.-]+\/[\w.-]+$/.test(data.repo) ? data.repo : ''
  const settings = repo ? `https://github.com/${repo}/settings/security_analysis` : null
  const manual = (key: string, label: string, sub: string, href: string | null): Metric => ({ key, label, value: 'Von Hand prüfen', tone: 'none', sub, href, linkLabel: 'In den Einstellungen prüfen' })
  const audit = newestDone(data, 'audit.yml')
  return [
    manual('secrets', 'Geheimnisse im Code suchen', 'Secret Scanning und Push Protection', settings),
    manual('deps', 'Warnungen zu Abhängigkeiten', 'Dependabot-Warnungen und Sicherheitsupdates', settings),
    manual('codeql', 'Code-Scan', 'CodeQL für Python, TypeScript, Workflows', settings),
    {
      key: 'audit',
      label: 'Sicherheits-Scan',
      value: audit === undefined ? 'Nicht abrufbar' : audit ? valueOf(toneOf(audit)) : 'Kein Lauf',
      tone: audit ? toneOf(audit) : 'none',
      sub: `pip-audit, npm audit, zizmor${audit ? ` · ${when(audit.created, now)}` : ''}`,
      href: audit?.url ?? null,
      linkLabel: 'Lauf ansehen',
    },
    // Anzahl und Ablauf sind von hier nicht lesbar: neutral, nach der Einrichtung
    { key: 'tokens', label: 'Zugänge ohne Ablauf', value: 'Laut Einrichtung', tone: 'none', sub: 'Tokens von Auslöser und Redaktion ohne Ablaufdatum (docs/betrieb.md)' },
    manual('main', 'Schutz des Hauptstands', 'Löschen, Force-Push, Pflichtprüfungen', repo ? `https://github.com/${repo}/settings/rules` : null),
  ]
}

// --- Aktionen ----------------------------------------------------------------------------------------

export interface ActionsView {
  rerun: { id: number; text: string; url: string | null; dataError: boolean } | null
  rollback: { id: number; text: string; url: string | null }[] | null
  online: string // welcher Build online ist, in Worten
}

export function actionsView(data: StatusData, now: Date): ActionsView {
  const r = data.rerun
  // Gehört der rote Lauf zu einer Störung der Klasse A, hilft ein Neustart meist nicht
  const dataError = !!r && (data.issues ?? []).some((i) => i.klass === 'A' && i.lastRun === r.id)
  const online = data.online ? findRun(data, data.online) : null
  return {
    rerun: r ? { id: r.id, text: `${r.name || r.workflow}, ${shortWhen(r.created, now)}`, url: r.url, dataError } : null,
    rollback: data.rollback ? data.rollback.map((x) => ({ id: x.id, text: `Stand von ${when(x.created, now)}`, url: x.url })) : null,
    online: data.online
      ? `Online ist der Stand aus Lauf ${data.online}${online ? ` (${when(online.created, now)})` : ''}.`
      : data.site.status
        ? 'Welcher Stand online ist, lässt sich gerade nicht bestimmen.'
        : 'status.json der Website nicht lesbar: Stand online unbekannt.',
  }
}

export function fetchedText(data: StatusData, now: Date): string {
  return `aktualisiert ${shortWhen(data.fetchedAt, now)}`
}
