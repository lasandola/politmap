// Zustand der Prüfung auf neue Abstimmungen für die Seite Daten (Tafel DSDaten, 16.12.2026).
// Rein: alle Eingaben als Werte, die Uhr als Date. Im Browser erst nach dem Laden gerechnet
// (pages/DataPage.tsx), damit vorgerenderte Seiten keine veraltete Uhrzeit tragen.
//
// Grundlage: Zeitplan aus dem Export (updates, config/schedule.yaml), Sessionsdaten und letzte
// Abstimmung (lastVoteAt) der gezeigten Berichte, dazu die Datei pruefung.json, die der Auslöser
// auf dem Hosting bei jedem Lauf schreibt (deploy/zeitplan-ausloeser.php, Version 1). Fehlt sie oder
// ist sie unlesbar, gilt nur der Zeitplan, ohne «verzögert» und ohne Zeit der letzten Prüfung.
//
// Regeln:
// - aktiv: Sessionstag (jeder Tag vom ersten bis zum letzten Tag der Session, wie der Auslöser und
//   die Pipeline) und Zürcher Zeit im Fenster checks.from bis checks.until (until ausgeschlossen)
// - Nachlauf: nach until (am Abend eines Sessionstags oder in der Nacht danach, vor from), solange
//   die letzte Abstimmung weniger als nightGraceMinutes zurückliegt
// - pausiert: sonst (kein Sessionstag oder nachts)
// - verzögert: eigentlich aktiv oder im Nachlauf, aber der letzte Lauf des Auslösers (runAt) liegt
//   mehr als zwei Takte zurück oder die letzte Prüfung wurde nicht angenommen (lastCheckOk false)
//   und liegt weniger als zwei Takte zurück (ältere Fehlversuche zählen nicht mehr)

export type CheckState = 'active' | 'grace' | 'paused' | 'delayed'

export interface CheckRules {
  intervalMinutes: number
  from: string // «HH:MM», Zürich
  until: string // «HH:MM», ausgeschlossen
  nightGraceMinutes: number
}

export interface ScheduleSession {
  start: string // Tag «YYYY-MM-DD»
  end: string
  lastVoteAt?: string | null // ISO mit Offset
}

export interface ScheduleInput {
  checks: CheckRules
  sessionTimes: string[] // volle Läufe an Sessionstagen
  weekly: { isoWeekday: number; time: string } | null
  sessions: ScheduleSession[]
}

// pruefung.json, Version 1
export interface CheckFile {
  version: number
  runAt: string
  lastCheckAt: string | null
  lastCheckOk: boolean | null
  lastFullAt: string | null
}

export interface CheckStatus {
  state: CheckState
  scheduled: Exclude<CheckState, 'delayed'> // Zustand nach Zeitplan allein
  today: string // Zürcher Tag
  minute: number // Minute des Zürcher Tags
  sessionDay: boolean // heute ist ein Sessionstag
  nextCheck: string | null // nächster Prüftermin «HH:MM» heute (aktiv oder Nachlauf)
  graceUntil: string | null // Ende des Nachlaufs «HH:MM» (letzte Abstimmung plus nightGraceMinutes)
  nextFull: { day: string; time: string } | null // nächster voller Lauf
  lastCheckAt: string | null
  lastCheckOk: boolean | null
  sinceCheck: number | null // Minuten seit der letzten Prüfung
  lastFullAt: string | null
  file: boolean // pruefung.json gelesen
}

const ZONE = 'Europe/Zurich'

// Zürcher Tag, Minute des Tags und ISO-Wochentag eines Zeitpunkts
export function zurichParts(d: Date): { day: string; minute: number; isoWeekday: number } {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', { timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', weekday: 'short' })
      .formatToParts(d)
      .map((p) => [p.type, p.value]),
  )
  const wd = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].indexOf(parts.weekday) + 1
  return { day: `${parts.year}-${parts.month}-${parts.day}`, minute: Number(parts.hour) * 60 + Number(parts.minute), isoWeekday: wd }
}

export const toMinute = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5))
export const toHhmm = (minute: number) => {
  const m = ((minute % 1440) + 1440) % 1440
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

// Tag plus n Tage, «YYYY-MM-DD» (Kalenderrechnung in UTC, ohne Zeitzone)
export function addDays(day: string, n: number): string {
  const d = new Date(`${day}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
export const weekdayOf = (day: string) => ((new Date(`${day}T12:00:00Z`).getUTCDay() + 6) % 7) + 1

// Sessionstag: jeder Tag in einer Session, vom ersten bis zum letzten Tag (auch das Wochenende
// dazwischen, wie deploy/zeitplan-ausloeser.php und monitor due)
export function isSessionDay(day: string, sessions: ScheduleSession[]): boolean {
  return sessions.some((s) => day >= s.start && day <= s.end)
}

// Prüftermine eines Sessionstags in Minuten: im Takt ab from bis vor until, ohne die Zeiten der vollen Läufe
export function checkMinutes(input: Pick<ScheduleInput, 'checks' | 'sessionTimes'>): number[] {
  const { checks, sessionTimes } = input
  const full = new Set(sessionTimes.map(toMinute))
  const out: number[] = []
  for (let t = toMinute(checks.from); t < toMinute(checks.until); t += checks.intervalMinutes) if (!full.has(t)) out.push(t)
  return out
}

// Jüngste letzte Abstimmung der Sessionen, die an diesem Tag laufen
function lastVoteOn(day: string, sessions: ScheduleSession[]): number | null {
  const ts = sessions
    .filter((s) => day >= s.start && day <= s.end && s.lastVoteAt)
    .map((s) => Date.parse(s.lastVoteAt as string))
    .filter((x) => Number.isFinite(x))
  return ts.length ? Math.max(...ts) : null
}

// Geplanter voller Lauf eines Tags; kind sagt, aus welchem Teil des Zeitplans er stammt
export interface PlannedRun {
  time: string // «HH:MM», Zürich
  kind: 'session' | 'closing' | 'weekly'
}

// Tag nach dem Ende einer Session, selbst kein Sessionstag
export function isClosingDay(day: string, sessions: ScheduleSession[]): boolean {
  return !isSessionDay(day, sessions) && sessions.some((s) => addDays(s.end, 1) === day)
}

type RunInput = Pick<ScheduleInput, 'sessionTimes' | 'weekly' | 'sessions'>

// Volle Läufe eines Tags nach Zeitplan: an Sessionstagen und am Tag nach dem Sessionsende zu den
// sessionTimes, sonst der wöchentliche Lauf an seinem Wochentag. Geplant heisst nicht erledigt.
export function runsOn(day: string, input: RunInput): PlannedRun[] {
  const kind = isSessionDay(day, input.sessions) ? 'session' : isClosingDay(day, input.sessions) ? 'closing' : null
  if (kind) return [...input.sessionTimes].sort().map((time) => ({ time, kind }))
  return input.weekly && weekdayOf(day) === input.weekly.isoWeekday ? [{ time: input.weekly.time, kind: 'weekly' }] : []
}

// Nächster voller Lauf ab jetzt, höchstens drei Wochen voraus
function nextFullRun(input: RunInput, today: string, minute: number): { day: string; time: string } | null {
  for (let i = 0; i < 21; i++) {
    const day = addDays(today, i)
    const next = runsOn(day, input).find((r) => i > 0 || toMinute(r.time) > minute)
    if (next) return { day, time: next.time }
  }
  return null
}

// Ansicht der Grafik auf der Seite Daten nach Zürcher Tag: Sessionstag, Tag nach dem Sessionsende
// oder Woche. Ohne wöchentlichen Lauf im Export bleibt der Ablauf eines Sessionstags als Beispiel.
export type CheckView = 'session' | 'closing' | 'week' | 'sample'
export function checkView(today: string, input: RunInput): CheckView {
  if (isSessionDay(today, input.sessions)) return 'session'
  if (isClosingDay(today, input.sessions)) return 'closing'
  return input.weekly ? 'week' : 'sample'
}

export interface WeekDay {
  day: string
  sessionDay: boolean
  runs: PlannedRun[]
}

// Acht Kalendertage vom letzten Wochentag des wöchentlichen Laufs (heute, falls heute) bis zum nächsten
export function weekPlan(today: string, input: RunInput): WeekDay[] {
  if (!input.weekly) return []
  const start = addDays(today, -((weekdayOf(today) - input.weekly.isoWeekday + 7) % 7))
  return Array.from({ length: 8 }, (_, i) => {
    const day = addDays(start, i)
    return { day, sessionDay: isSessionDay(day, input.sessions), runs: runsOn(day, input) }
  })
}

export function checkStatus(now: Date, input: ScheduleInput, file: CheckFile | null): CheckStatus {
  const { day: today, minute } = zurichParts(now)
  const { checks } = input
  const from = toMinute(checks.from)
  const until = toMinute(checks.until)
  const sessionDay = isSessionDay(today, input.sessions)
  const grace = checks.nightGraceMinutes * 60_000

  let scheduled: CheckStatus['scheduled'] = 'paused'
  let graceUntil: string | null = null
  if (sessionDay && minute >= from && minute < until) scheduled = 'active'
  else {
    // Abends nach dem Fenster zählt der heutige Tag, vor dem Fenster der gestrige
    const day = minute >= until ? today : minute < from ? addDays(today, -1) : null
    const last = day && isSessionDay(day, input.sessions) ? lastVoteOn(day, input.sessions) : null
    if (last != null) {
      const end = last + grace
      graceUntil = toHhmm(zurichParts(new Date(end)).minute)
      if (now.getTime() < end) scheduled = 'grace'
    }
  }

  const ok = file && file.version === 1 && typeof file.runAt === 'string' && Number.isFinite(Date.parse(file.runAt)) ? file : null
  const twoSteps = 2 * checks.intervalMinutes * 60_000
  const stale = ok ? now.getTime() - Date.parse(ok.runAt) > twoSteps : false
  // Nicht angenommene Prüfung zählt nur, solange sie weniger als zwei Takte zurückliegt
  const failedAt = ok?.lastCheckOk === false && ok.lastCheckAt ? Date.parse(ok.lastCheckAt) : NaN
  const failed = Number.isFinite(failedAt) && now.getTime() - failedAt < twoSteps
  const state: CheckState = scheduled !== 'paused' && (stale || failed) ? 'delayed' : scheduled

  // Nächster Prüftermin im Takt (Viertelstunden ab Mitternacht), nur solange geprüft wird
  const step = checks.intervalMinutes
  const nextSlot = Math.floor(minute / step) * step + step
  const fullSet = new Set(input.sessionTimes.map(toMinute))
  let nextCheck: string | null = null
  if (scheduled === 'active') {
    const next = checkMinutes(input).find((t) => t > minute)
    nextCheck = next != null ? toHhmm(next) : null
  } else if (scheduled === 'grace') {
    let t = nextSlot
    while (fullSet.has(t % 1440)) t += step
    nextCheck = toHhmm(t)
  }

  return {
    state,
    scheduled,
    today,
    minute,
    sessionDay,
    nextCheck,
    graceUntil,
    nextFull: nextFullRun(input, today, minute),
    lastCheckAt: ok?.lastCheckAt ?? null,
    lastCheckOk: ok?.lastCheckOk ?? null,
    sinceCheck: ok?.lastCheckAt ? Math.max(0, Math.round((now.getTime() - Date.parse(ok.lastCheckAt)) / 60_000)) : null,
    lastFullAt: ok?.lastFullAt ?? null,
    file: !!ok,
  }
}

// Inhalt von pruefung.json prüfen: nur Version 1 mit den erwarteten Feldern, sonst null
export function parseCheckFile(x: unknown): CheckFile | null {
  if (!x || typeof x !== 'object') return null
  const o = x as Record<string, unknown>
  const str = (v: unknown) => (typeof v === 'string' && Number.isFinite(Date.parse(v)) ? v : null)
  if (o.version !== 1 || !str(o.runAt)) return null
  return {
    version: 1,
    runAt: o.runAt as string,
    lastCheckAt: str(o.lastCheckAt),
    lastCheckOk: typeof o.lastCheckOk === 'boolean' ? o.lastCheckOk : null,
    lastFullAt: str(o.lastFullAt),
  }
}
