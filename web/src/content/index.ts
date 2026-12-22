import type { Lang } from '../data/types'

// Redaktionelle Texte der statischen Seiten (Startseite, Über uns, Angebot, Titel und Leads von
// Methode und Daten). Sie liegen als JSON in seiten/, je Feld mit allen drei Sprachen nebeneinander,
// damit Karten und Aufzählungen in jeder Sprache dieselbe Anzahl und Reihenfolge haben. Der Build
// importiert sie statisch, die Website lädt nichts nach (Performance, Vorrendern). Jeder Katalog
// importiert nur seine Datei: home.json gehört zum Hauptbundle, die übrigen zum Chunk der
// Begleitseiten. Aufbau und Grenzen jedes Felds stehen in schema.json, die Regeln in rules.ts;
// scripts/check-content.mjs prüft beides vor jedem Build.
// Zahlen aus Regeln oder Daten stehen nie fest in diesen Texten, sondern als Platzhalter ({minVotes}).

type Localized = { de: string; fr: string; it: string }

// Ein Feld mit de/fr/it wird zum Text der Sprache; Listen und Objekte behalten ihre Form.
// Ein Listeneintrag {id, de, fr, it} wird so zum Text, eine Karte {id, title, text} zu {id, title, text}.
export type Localize<T> = T extends Localized ? string : T extends readonly (infer U)[] ? Localize<U>[] : T extends object ? { [K in keyof T]: Localize<T[K]> } : T

function isLocalized(v: unknown): v is Localized {
  return typeof v === 'object' && v !== null && !Array.isArray(v) && 'de' in v
}

// Nur im Editor (vite --mode editor): Die Kataloge lesen die Inhalte live, damit Änderungen sofort
// erscheinen, und jeder Text trägt eine unsichtbare Marke mit seinem Feld, damit ein Klick auf den
// Text das richtige Feld öffnet. Auf der Website fällt dieser Zweig beim Build weg.
const EDITOR = import.meta.env.MODE === 'editor'

export function localize<T>(value: T, lang: Lang, page?: string): Localize<T> {
  if (EDITOR && page) return live(value as object, lang, page, '') as Localize<T>
  if (isLocalized(value)) return value[lang] as Localize<T>
  if (Array.isArray(value)) return value.map((v) => localize(v, lang)) as Localize<T>
  if (typeof value === 'object' && value !== null) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, localize(v, lang)])) as Localize<T>
  }
  return value as Localize<T>
}

// Häppchen: kurze Erklärungen, die neben Grafiken aufklappen (seiten/nuggets.json, Hauptbundle).
// Die Kataloge geben sie nach id heraus, etwa m.nuggets.fraktion.question. Welche ids es gibt, legt
// schema.json fest (ids, die Prüfung verlangt genau diese); ändert sich die Liste dort, NuggetId nachführen.
export type NuggetId =
  | 'fraktion'
  | 'mehrheit'
  | 'raete'
  | 'reise'
  | 'differenzen'
  | 'kommission'
  | 'session'
  | 'geschlossen'
  | 'legislatur'
  | 'schluss'
  | 'vorstoss'
export interface Nugget {
  id: string
  question: string
  title: string
  text: string
  source: string
}
export function nuggetsById(items: readonly Nugget[]): Record<NuggetId, Nugget> {
  return Object.fromEntries(items.map((n) => [n.id, n])) as Record<NuggetId, Nugget>
}

// Setzt Werte aus Regeln oder Daten in Platzhalter wie {minVotes} ein. Ein leerer Wert lässt die
// Zahl weg (z. B. ältere Exporte ohne patterns.count); doppelte Leerzeichen fallen dann weg.
export function fill(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (all, name: string) => values[name] ?? all).replace(/ {2,}/g, ' ')
}

// --- Marken für den Editor -------------------------------------------------------------------
// Eine Marke ist eine Folge unsichtbarer Zeichen: Anfang U+2063, die Nummer des Felds in vier
// Zeichen ohne Breite, Ende U+2064. Feldnamen wie in rules.ts: «principles.items[ethik]»,
// Karten «principles[rules].title».
const DIGITS = ['​', '‌', '‍', '⁠']
const START = '⁣'
const END = '⁤'
export const MARKER = new RegExp(`${START}([${DIGITS.join('')}]+)${END}`, 'g')
export const markerFields: { page: string; path: string }[] = []
const markerIds = new Map<string, number>()

function marker(page: string, path: string): string {
  const key = `${page}:${path}`
  let id = markerIds.get(key)
  if (id === undefined) {
    id = markerFields.push({ page, path }) - 1
    markerIds.set(key, id)
  }
  return START + [...id.toString(4)].map((d) => DIGITS[Number(d)]).join('') + END
}

export function markerId(code: string): number {
  return parseInt([...code].map((c) => DIGITS.indexOf(c)).join(''), 4)
}

export function stripMarkers(text: string): string {
  return text.replace(MARKER, '')
}

function live(target: object, lang: Lang, page: string, path: string): unknown {
  return new Proxy(target, {
    get(t, prop, receiver) {
      const v: unknown = Reflect.get(t, prop, receiver)
      if (typeof prop === 'symbol' || prop === 'id') return v
      let sub: string
      if (Array.isArray(t)) {
        if (!/^\d+$/.test(prop)) return v
        const id = (v as { id?: string } | undefined)?.id ?? prop
        sub = `${path}[${id}]`
      } else sub = path ? `${path}.${prop}` : prop
      if (isLocalized(v)) return marker(page, sub) + v[lang]
      if (typeof v === 'object' && v !== null) return live(v, lang, page, sub)
      return v
    },
  })
}

// Erklärungen der Werkstatt (seiten/workshop.json, Chunk der Begleitseiten): je Frage drei kurze
// Sätze (worum es geht, was es zeigt, wozu), nach der id der Frage in WorkshopPage. Die ids legt
// schema.json fest; ändert sich die Liste dort, WorkshopExplainId nachführen.
export type WorkshopExplainId = 'robust' | 'by-type' | 'per-business' | 'axis' | 'axis-experts' | 'cohesion' | 'calculator' | 'flow'
export interface WorkshopExplain {
  id: string
  what: string
  says: string
  use: string
}
export function explainById(items: readonly WorkshopExplain[]): Record<WorkshopExplainId, WorkshopExplain> {
  return Object.fromEntries(items.map((n) => [n.id, n])) as Record<WorkshopExplainId, WorkshopExplain>
}
