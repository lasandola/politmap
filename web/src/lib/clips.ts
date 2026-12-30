import type { StoryScope, StoryStack } from '../data/types'
import { type ListItem, type ViewCard, alsoGroups, finalsGroups, finalsOf, listRows, majoritySide, viewCards } from './stories.ts'

// Zeiten der Clips einer Folge (Clip-Feed, 30.12.2026). Reine Rechnung ohne React und ohne Zeitgeber:
// Sie liefert je Clip die Dauer und den Beginn jeder Phase als CSS-Variablen; die Bewegung selbst sind
// CSS-Animationen unter .is-playing (styles.css), deren Verzögerung aus diesen Variablen kommt. Ein
// späterer Bau kann darum jeden Clip Bild für Bild aufnehmen (Animationen anhalten, currentTime setzen).
// Probe: scripts/stories.test.mjs.
//
// Alle Zahlen hier sind Grössen der Oberfläche (Millisekunden), keine Regeln der Auswertung: darum
// Konstanten hier und nicht in config/rules.yaml; sie ändern keine Kennzahl und stehen nicht im Export.

// Obergrenze der Spielzeit einer ganzen Folge
export const CLIP_BUDGET_MS: Record<StoryScope, number> = { day: 45_000, week: 75_000, sofar: 90_000 }
// Standzeit am Ende jedes Clips (ausser Schluss): darin beginnt nichts Neues, sie lässt sich kürzen
export const CLIP_HOLD_MS = 1000
export const CLIP_HOLD_MIN_MS = 400
// Stärkstes Raffen aller Beginnzeiten und Fenster
export const CLIP_K_MIN = 0.7
// Durchlauf der Listen: Ab dieser Zeile erscheinen alle weiteren zusammen
export const CLIP_ROWS_MAX = 67
// Fenster der Zeilen «Ebenfalls entschieden» (Schritt je Zeile zwischen STEP_MIN und STEP_MAX) und, erst
// wenn die Folge sonst zu lang ist, seine Untergrenze; dasselbe für «Endgültig beschlossen?»
const ALSO = { rows: 1400, window: 8000, low: 4000, stepMin: 120, stepMax: 450, tail: 1200 }
const FINALS = { rows: 2400, window: 3600, low: 2000, stepMin: 0, stepMax: 350, tail: 0, max: 7000 }
// Auf der Seite der Mehrheit: Chips füllen sich nacheinander, zusammen höchstens so lang
const CHIPS = { step: 200, window: 1200 }

type Times = Record<string, number>

// Ein Clip vor der Kürzung: Beginnzeiten (t), Fenster und Schritte (w) bei k = 1, Zeit bis zur Standzeit
// (body) und, bei einem Durchlauf, seine Zeilen (das Fenster der Zeilen zählt dann nicht zu body)
interface Draft {
  kind: ClipKind
  body: number
  hold: number
  t: Times
  w: Times
  list?: { rows: number; window: number; low: number; stepMin: number }
  tail?: number // Zeit nach der letzten Zeile bis zur Standzeit (Durchlauf)
}

export type ClipKind =
  | 'overview-day'
  | 'overview-week'
  | 'overview-session'
  | 'overview-fallback'
  | 'decision'
  | 'decision-novote'
  | 'wholeDay'
  | 'finals'
  | 'list'
  | 'pattern'
  | 'outro'

export interface ClipTiming {
  kind: ClipKind
  ms: number // Dauer des Clips, auf 10 ms gerundet
  hold: number // Standzeit am Ende
  k: number // Raffung (1 = Grunddauer)
  vars: Record<string, string> // --clip-ms, --clip-k, --t-*, --w-* für style der Bühne
}

export interface ClipPlan {
  clips: ClipTiming[]
  ms: number // Summe der Clips
  budget: number
}

// Auftakt: Woche und Session brauchen die Felder ab Regeln 0.20.0, sonst die Rückfallstufe (Titel,
// Kalender, Bundeshaus), die jede Datei ab 0.15.0 trägt. Der Auftakt ist so nie leer.
export function overviewKind(card: Extract<ViewCard, { type: 'overview' }>): ClipKind {
  if (card.scope === 'day') return 'overview-day'
  const full = card.days != null && card.from != null && card.decided != null && Object.values(card.councils).every((c) => !c || c.votes != null)
  if (!full) return 'overview-fallback'
  return card.scope === 'week' ? 'overview-week' : 'overview-session'
}

function draftOf(card: ViewCard, stack: Pick<StoryStack, 'cards'>): Draft {
  const plain = (kind: ClipKind, total: number, t: Times, w: Times = {}): Draft => ({ kind, body: total - CLIP_HOLD_MS, hold: CLIP_HOLD_MS, t, w })
  switch (card.type) {
    case 'overview': {
      const kind = overviewKind(card)
      if (kind === 'overview-day') return plain(kind, 5000, { word: 0, 'hall-nr': 700, 'hall-sr': 1100, heads: 1900, star: 3700 }, { hall: 600, heads: 600 })
      if (kind === 'overview-week') return plain(kind, 5000, { word: 0, range: 700, strip: 1200, days: 2200, tile: 2400, num: 2640, nr: 2900, sr: 3200 }, { strip: 200 })
      if (kind === 'overview-session')
        return plain(kind, 6000, { word: 0, range: 600, cal: 1000, days: 2500, nr: 2700, 'nr-num': 2940, sr: 3100, 'sr-num': 3340, tile: 3700, num: 3940 }, { cal: 1500 })
      return plain(kind, 4500, { word: 0, range: 700, cal: 1000, nr: 2700, sr: 2900 }, { cal: 1500 })
    }
    case 'decision': {
      if (!card.vote) return plain('decision-novote', 5500, { word: 0, name: 500, sub: 1100, key: 1500, hall: 1500, score: 3000, next: 3300, 'arc-nr': 3500, 'arc-sr': 3700 }, { hall: 1500 })
      const side = majoritySide(card.vote)
      const on = side ? card.vote.groups.filter((g) => g.position === side).length : 0
      return plain(
        'decision',
        8000,
        { word: 0, name: 500, sub: 1100, key: 1500, hall: 1500, front: 4300, score: 4500, 'chips-in': 4700, chips: 5000, next: 6500, 'arc-nr': 6700, 'arc-sr': 6900 },
        { hall: 2800, chips: on ? Math.min(CHIPS.step, CHIPS.window / on) : CHIPS.step },
      )
    }
    case 'wholeDay':
      // Zweiter Rat: alle Beginnzeiten nach dem Titel um «second» später
      return plain('wholeDay', 6000, { word: 0, box: 800, num: 3300, bar: 4000, 'bar-num': 4600 }, { box: 2500, second: 300 })
    case 'finals': {
      const rows = listRows(finalsGroups(card))
      const step = Math.min(FINALS.stepMax, FINALS.window / rows)
      const window = Math.min(rows * step, FINALS.max - FINALS.rows - CLIP_HOLD_MS)
      return {
        kind: 'finals',
        body: FINALS.rows + FINALS.tail,
        hold: CLIP_HOLD_MS,
        t: { word: 0, tile: 800, rows: FINALS.rows },
        w: { tile: 400, 'tile-num': 240 },
        list: { rows, window, low: FINALS.low, stepMin: FINALS.stepMin },
        tail: FINALS.tail,
      }
    }
    case 'alsoDecided':
    case 'sessionDecisions': {
      const all = listRows(alsoGroups<ListItem>(card.items, finalsOf(stack)))
      const rows = Math.min(all, CLIP_ROWS_MAX)
      const step = Math.min(ALSO.stepMax, Math.max(ALSO.stepMin, ALSO.window / all))
      return {
        kind: 'list',
        body: ALSO.rows + ALSO.tail,
        hold: CLIP_HOLD_MS,
        t: { word: 0, count: 600, rows: ALSO.rows },
        w: {},
        list: { rows, window: rows * step, low: ALSO.low, stepMin: ALSO.stepMin },
        tail: ALSO.tail,
      }
    }
    case 'pattern':
      return plain('pattern', 4500, { word: 0, nr: 800, 'nr-on': 1000, 'nr-num': 1600, sr: 1900, 'sr-on': 2100, 'sr-num': 2700, compare: 3000 }, { on: 100 })
    case 'outro':
      // Ohne Bewegung: die Absprünge sind Bedienelemente und stehen sofort; nur die Uhr läuft (Aufnahme)
      return { kind: 'outro', body: 2000, hold: 0, t: {}, w: {} }
  }
}

// Dauer des Zurückgleitens einer Liste (wie --clip-big)
const BACK_MS = 600
const round10 = (ms: number) => Math.round(ms / 10) * 10
const msVar = (ms: number) => `${Math.round(ms * 100) / 100}ms`

// Zeiten der Clips (Karten in der Folge von viewCards) für eine Folge der Art kind. Liegt die Summe der
// Grunddauern über der Obergrenze, in dieser Folge, bis es passt:
// 1. Standzeit jedes Clips kürzen, gleichmässig, bis CLIP_HOLD_MIN_MS: nur das Ende rückt vor.
// 2. Alle Beginnzeiten und Fenster mit k raffen (bis CLIP_K_MIN); die Dauer der einzelnen Bewegung bleibt.
// 3. Fenster der Zeilen kürzen: zuerst «Ebenfalls entschieden», dann «Endgültig beschlossen?».
// 4. Reicht das nicht, läuft die Folge länger. Es fällt nie ein Clip weg (Vollständigkeit geht vor).
export function planCards(cards: readonly ViewCard[], stack: Pick<StoryStack, 'cards' | 'kind'>): ClipPlan {
  const budget = CLIP_BUDGET_MS[stack.kind]
  const drafts = cards.map((c) => draftOf(c, stack))
  const hold = drafts.map((d) => d.hold)
  const window = drafts.map((d) => d.list?.window ?? 0)
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)
  const bodies = () => sum(drafts.map((d, i) => d.body + window[i]))
  let k = 1
  // 1. Standzeit
  const held = drafts.filter((d) => d.hold > 0).length
  const over = bodies() + sum(hold) - budget
  if (over > 0 && held > 0) {
    const each = Math.max(CLIP_HOLD_MIN_MS, CLIP_HOLD_MS - over / held)
    drafts.forEach((d, i) => {
      if (d.hold > 0) hold[i] = Math.min(d.hold, each)
    })
  }
  // 2. Raffen
  if (bodies() + sum(hold) > budget) {
    k = Math.max(CLIP_K_MIN, (budget - sum(hold)) / bodies())
    drafts.forEach((d, i) => (window[i] = (d.list?.window ?? 0) * k))
  }
  const total = () => sum(drafts.map((d, i) => d.body * k + window[i])) + sum(hold)
  // 3. Durchlauf kürzen: Listen vor Schlussentscheiden
  for (const kind of ['list', 'finals'] as const) {
    drafts.forEach((d, i) => {
      const need = total() - budget
      if (need <= 0 || d.kind !== kind || !d.list) return
      const floor = Math.max(Math.min(window[i], d.list.low * k), d.list.rows * d.list.stepMin * k)
      window[i] = Math.max(floor, window[i] - need)
    })
  }
  const clips = drafts.map((d, i): ClipTiming => {
    const ms = round10(d.body * k + window[i] + hold[i])
    const vars: Record<string, string> = { '--clip-ms': `${ms}ms`, '--clip-k': String(Math.round(k * 1000) / 1000) }
    for (const [name, v] of Object.entries(d.t)) vars[`--t-${name}`] = msVar(v * k)
    for (const [name, v] of Object.entries(d.w)) vars[`--w-${name}`] = msVar(v * k)
    if (d.list) {
      const rows = d.t.rows * k
      vars['--w-rows'] = msVar(window[i] / d.list.rows)
      vars['--n-rows'] = String(d.list.rows)
      // Liste gleitet nach der letzten Zeile zurück an den Anfang (nur bei Überlauf, Stil .clip-run): nach der
      // halben Wartezeit des Typs, und so kurz, dass sie vor dem Ende des Clips oben ankommt
      const back = rows + window[i] + ((d.tail ?? 0) / 2) * k
      vars['--t-back'] = msVar(back)
      vars['--w-back'] = msVar(Math.max(0, Math.min(BACK_MS, ms - back)))
    }
    return { kind: d.kind, ms, hold: Math.round(hold[i]), k, vars }
  })
  return { clips, ms: sum(clips.map((c) => c.ms)), budget }
}

// Zeiten aller Clips einer Folge (Stapel der Datei)
export function clipPlan(stack: Pick<StoryStack, 'cards' | 'kind'>): ClipPlan {
  return planCards(viewCards(stack), stack)
}

// Gesamtzeit fürs Poster: in Sekunden, auf 5 gerundet (mindestens 5)
export function planSeconds(plan: Pick<ClipPlan, 'ms'>): number {
  return Math.max(5, Math.round(plan.ms / 5000) * 5)
}

// Zustand des Feeds (viz/stories/ClipFeed.tsx), rein und ohne Zeitgeber. Ein Clip spielt einmal, wenn er
// zum ersten Mal aktiv wird; danach steht sein Endbild. Es geht nie von selbst weiter. still: «Bewegung
// reduzieren» oder automatisierter Browser, dann spielt nie etwas.
export interface FeedState {
  idx: number // aktiver Clip
  still: boolean
  run: { i: number; paused: boolean } | null // der Clip, der gerade läuft oder angehalten ist
  played: number[] // Clips, die ihr Endbild zeigen (gespielt, verlassen oder ohne Bewegung besucht)
  gens: Record<number, number> // Zähler je Clip: «Nochmals abspielen» baut die Bühne neu auf
  moved: boolean // seit dem Öffnen der Folge wurde gewechselt (Hinweis zum Wischen entfällt)
  // Ziel eines Sprungs (Pos1, Ende, «Alle Clips», Pfeile): Bis der Feed dort ankommt, gleitet er über die
  // Clips dazwischen. Sie werden dabei nicht aktiv, spielen nicht und gelten nicht als gespielt.
  jump: number | null
}

export type FeedAction =
  | { t: 'at'; i: number } // Clip i ist aktiv (IntersectionObserver)
  | { t: 'go'; i: number } // der Feed springt zu Clip i (Taste, Pfeil, Liste der Clips)
  | { t: 'free' } // die Person scrollt selbst oder der Feed steht still: kein Sprung mehr unterwegs
  | { t: 'ended'; i: number } // Uhr des Clips i ist abgelaufen
  | { t: 'toggle' } // Antippen, Leertaste, Abspielknopf
  | { t: 'open'; i: number; still: boolean } // neue Folge

export function feedStart(i: number, still: boolean): FeedState {
  return { idx: i, still, run: still ? null : { i, paused: false }, played: still ? [i] : [], gens: {}, moved: false, jump: null }
}

export function feedReducer(s: FeedState, a: FeedAction): FeedState {
  switch (a.t) {
    case 'at': {
      // Unterwegs zu einem Ziel: Clips dazwischen zählen nicht
      if (s.jump != null && a.i !== s.jump) return s
      if (a.i === s.idx) return s.jump == null ? s : { ...s, jump: null }
      // Ein verlassener Clip endet sofort auf dem Endbild
      const left = s.run && !s.played.includes(s.run.i) ? [...s.played, s.run.i] : s.played
      const fresh = !left.includes(a.i)
      return { ...s, idx: a.i, jump: null, moved: true, played: s.still && fresh ? [...left, a.i] : left, run: !s.still && fresh ? { i: a.i, paused: false } : null }
    }
    case 'go':
      // Ziel ist der aktive Clip: nichts unterwegs
      if (a.i === s.idx) return s.jump == null ? s : { ...s, jump: null }
      return a.i === s.jump ? s : { ...s, jump: a.i }
    case 'free':
      return s.jump == null ? s : { ...s, jump: null }
    case 'ended':
      if (s.run?.i !== a.i) return s
      return { ...s, run: null, played: s.played.includes(a.i) ? s.played : [...s.played, a.i] }
    case 'toggle':
      if (s.still) return s
      if (s.run) return { ...s, run: { ...s.run, paused: !s.run.paused } }
      return { ...s, run: { i: s.idx, paused: false }, gens: { ...s.gens, [s.idx]: (s.gens[s.idx] ?? 0) + 1 } }
    case 'open':
      return feedStart(a.i, a.still)
  }
}

export type ClipRunState = 'playing' | 'paused' | 'ended' | null

// Zustand der Bühne des Clips i; held: ein Menü oder Blatt ist offen, der Lauf ruht solange
export function clipState(s: FeedState, i: number, held = false): ClipRunState {
  if (s.run?.i === i) return s.run.paused || held ? 'paused' : 'playing'
  return s.played.includes(i) ? 'ended' : null
}
