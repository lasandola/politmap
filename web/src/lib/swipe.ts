// Wischen als Zusatz zu Weiter, Zurück, Segmenten und Pfeiltasten (Intro, Bilanz-Kopf; Spec «Intro in
// sieben Tafeln», Abschnitt 7a). Ohne Laufzeit-Abhängigkeiten, damit die Node-Tests die Regeln prüfen
// können (scripts/swipe.test.mjs); der React-Hook dazu steht in lib/useSwipe.ts.
//
// Regeln: Auslösung erst beim Loslassen (WCAG 2.5.2), ab SWIPE px waagrecht und mehr waagrecht als
// senkrecht. Die Richtung steht nach LOCK px fest; senkrecht gehört die Bewegung der Seite. Ein zweiter
// Finger bricht ab (Zoomen bleibt möglich), pointercancel ebenso. Nie auf Knöpfen, Links und Eingaben.
// Die Werte sind Bedienkonstanten der Oberfläche, keine Rechenschwellen (nicht in config/rules.yaml).

export const SWIPE = 40 // px waagrecht bis zum Blättern
export const LOCK = 8 // px, ab denen die Richtung feststeht
export const FOLLOW = 0.4 // Mitziehen: Anteil der Bewegung
export const FOLLOW_MAX = 56 // px
export const EDGE = 0.15 // Widerstand am Anfang und am Ende

// Was ein Pointer-Ereignis hier braucht (React- und DOM-Ereignisse passen beide)
export interface SwipePointer {
  pointerId: number
  pointerType: string
  button: number
  clientX: number
  clientY: number
  target: unknown
}

export interface SwipeOptions {
  // Darf eine Maus-Geste hier beginnen? (Bilanz-Kopf: nur auf dem Bild, nie auf Text)
  mouseStart?: (target: Element) => boolean
}

const CONTROLS = 'button, a, input, select, textarea, label, summary, [role="button"], [contenteditable="true"]'

function asElement(t: unknown): Element | null {
  return t && typeof (t as Element).closest === 'function' ? (t as Element) : null
}

// Zustand einer Geste. down/move/up/cancel liefern, was die Oberfläche tun soll.
export class SwipeTracker {
  private drag: { id: number; x: number; y: number; axis: 'x' | 'y' | null } | null = null
  private pointers = new Set<number>()
  private opts: SwipeOptions

  constructor(opts: SwipeOptions = {}) {
    this.opts = opts
  }

  get active(): boolean {
    return this.drag !== null
  }

  // 'start': Geste läuft; 'abort': laufende Geste abgebrochen (zweiter Finger); 'ignore': nichts
  down(e: SwipePointer): 'start' | 'abort' | 'ignore' {
    this.pointers.add(e.pointerId)
    if (this.drag || this.pointers.size > 1) {
      const had = this.drag !== null
      this.drag = null
      return had ? 'abort' : 'ignore'
    }
    if (e.pointerType === 'mouse' && e.button !== 0) return 'ignore'
    const el = asElement(e.target)
    if (el?.closest(CONTROLS)) return 'ignore'
    if (e.pointerType === 'mouse' && this.opts.mouseStart && !(el && this.opts.mouseStart(el))) return 'ignore'
    this.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, axis: null }
    return 'start'
  }

  // Versatz zum Mitziehen in px (0 = nicht verschieben), null = nichts ändern.
  // atEdge(dir): ob es in diese Richtung nicht weitergeht (1 = weiter, -1 = zurück).
  move(e: SwipePointer, atEdge: (dir: 1 | -1) => boolean, reduced: boolean): number | null {
    const d = this.drag
    if (!d || d.id !== e.pointerId) return null
    const dx = e.clientX - d.x
    const dy = e.clientY - d.y
    if (!d.axis) {
      if (Math.abs(dx) < LOCK && Math.abs(dy) < LOCK) return null
      d.axis = Math.abs(dx) > Math.abs(dy) ? 'x' : 'y'
    }
    if (d.axis !== 'x' || reduced) return d.axis === 'y' ? 0 : null
    return followOffset(dx, atEdge(dx < 0 ? 1 : -1))
  }

  // Richtung beim Loslassen: 1 = weiter, -1 = zurück, 0 = nichts
  up(e: SwipePointer): 1 | -1 | 0 {
    this.pointers.delete(e.pointerId)
    const d = this.drag
    if (!d || d.id !== e.pointerId) return 0
    this.drag = null
    return d.axis === 'y' ? 0 : swipeDirection(e.clientX - d.x, e.clientY - d.y)
  }

  cancel(e?: Pick<SwipePointer, 'pointerId'>): void {
    if (e) this.pointers.delete(e.pointerId)
    else this.pointers.clear()
    this.drag = null
  }
}

// Ab SWIPE px waagrecht und mehr waagrecht als senkrecht; nach links = weiter
export function swipeDirection(dx: number, dy: number): 1 | -1 | 0 {
  if (Math.abs(dx) < SWIPE || Math.abs(dx) <= Math.abs(dy)) return 0
  return dx < 0 ? 1 : -1
}

// Mitziehen: 0,4 der Strecke, am Anfang und am Ende 0,15, höchstens FOLLOW_MAX px
export function followOffset(dx: number, edge: boolean): number {
  const x = dx * (edge ? EDGE : FOLLOW)
  return Math.round(Math.max(-FOLLOW_MAX, Math.min(FOLLOW_MAX, x)))
}
