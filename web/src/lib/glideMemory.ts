import { pageKind, parseRoute } from './route.ts'

// Gedächtnis der Marken über einen Wechsel von Rat, Session oder Zeitraum hinweg (Bewegung, Etappe 2,
// B1 und B2). Beim Wechsel legt die App die Seite neu an (Key je Bericht, dazwischen «Lädt…»); die
// Grafik der neuen Seite holt hier die Werte der vorigen, gleitet von dort zum neuen Wert und zeichnet
// den alten als Vorher-Marke. Gültig ist ein Eintrag nur, wenn er von der unmittelbar vorigen Adresse
// stammt und diese denselben Seitentyp hat (Rat-Seite zu Rat-Seite); sonst gibt es keinen Rest.
// Rein und ohne DOM, damit die Regeln in den Node-Tests prüfbar sind (scripts/glide.test.mjs).

export type Values = Map<string, number[]>

// Welche Art Wechsel führte auf diese Seite? Rat (B1), Session oder Zeitraum (B2), sonst keiner
export type SwitchKind = 'council' | 'scope' | null

interface Entry {
  path: string
  values: Values
}

// Unterschied, ab dem ein Wert als geändert gilt (Anteile 0 bis 1, gemessene Bruchteile)
export const EPS = 0.0005

export function differs(a: readonly number[] | undefined, b: readonly number[] | undefined, eps = EPS): boolean {
  if (!a || !b) return !!a !== !!b
  if (a.length !== b.length) return true
  return a.some((v, i) => Math.abs(v - b[i]) > eps)
}

// Stand zwischen zwei Werten nach dem Anteil p (0 bis 1) des Wegs
export function between(from: readonly number[], to: readonly number[], p: number): number[] {
  const q = Math.min(1, Math.max(0, p))
  return to.map((t, i) => (from[i] ?? t) + (t - (from[i] ?? t)) * q)
}

// Vorher-Marke: der alte Wert, wenn es ihn gibt und er sich vom neuen unterscheidet; sonst null
export function beforeValue(prev: Values | null, key: string, now: number | null | undefined): number | null {
  const v = prev?.get(key)?.[0]
  if (v == null || now == null || !Number.isFinite(v)) return null
  return Math.abs(v - now) > EPS ? v : null
}

// Pfade mit und ohne Schrägstrich am Ende gelten gleich
function strip(path: string): string {
  return path.endsWith('/') ? path : `${path}/`
}

export class GlideMemory {
  private current: string | null
  private previous: string | null = null
  private entries = new Map<string, Entry>()

  constructor(path: string | null) {
    this.current = path ? strip(path) : null
  }

  // Neue Adresse (Navigation, Zurück): nur der Pfad zählt, nicht Suche oder Anker
  track(path: string) {
    const p = strip(path)
    if (p === this.current) return
    this.previous = this.current
    this.current = p
  }

  get path(): string | null {
    return this.current
  }

  // Art des letzten Wechsels: gleicher Seitentyp, anderer Rat oder anderer Zeitraum. Ein Wechsel der
  // Sprache allein ist keiner (dieselbe Seite).
  switchKind(): SwitchKind {
    if (!this.previous || !this.current) return null
    if (pageKind(this.previous) !== pageKind(this.current)) return null
    const a = parseRoute(this.previous)
    const b = parseRoute(this.current)
    const ca = 'council' in a ? a.council : undefined
    const cb = 'council' in b ? b.council : undefined
    if (ca !== cb) return 'council'
    const sa = 'scope' in a ? a.scope : 'sessionId' in a ? a.sessionId : 'legislature' in a ? a.legislature : undefined
    const sb = 'scope' in b ? b.scope : 'sessionId' in b ? b.sessionId : 'legislature' in b ? b.legislature : undefined
    return sa !== sb ? 'scope' : null
  }

  // Werte der vorigen Seite für diese Grafik, nur nach einem Wechsel auf demselben Seitentyp
  recall(slot: string | null): Values | null {
    if (!slot || !this.switchKind()) return null
    const e = this.entries.get(slot)
    return e && e.path === this.previous ? new Map(e.values) : null
  }

  // Stand einer Grafik nach dem Zeichnen, mit der Adresse, zu der sie gehört
  record(slot: string | null, values: Values) {
    if (!slot || !this.current) return
    this.entries.set(slot, { path: this.current, values: new Map(values) })
  }

  // Beim Abbauen: Werte (etwa der Stand mitten im Gleiten) ersetzen, die Adresse bleibt die alte
  update(slot: string | null, values: Values) {
    const e = slot ? this.entries.get(slot) : undefined
    if (e) e.values = new Map(values)
  }
}
