import type { Group, GroupCode, Headline, PatternSessionPoint, Scale } from '../data/types'

// Kopf der Sessionsbilanz als Folienfolge (PLAN M3.10, Spec «Bilanz-Kopf als Folien»). Reine
// Helfer ohne React und ohne Texte: welche Folien es gibt und in welcher Rolle, das Kästchenraster,
// die Einordnung für das Wort neben der Kleingrafik, die Balken aus dem Rats-Index und die Lager.
// Gerechnet wird nichts: Anzahlen, Anteile, Band und Einordnung kommen aus dem Export.

interface ItemRef {
  index: number
  count: number
}

// Muster der Schlagzeile in der Reihenfolge des Satzes: das erste und bei Gleichstand alle, die
// gleichauf liegen (headline.tiedWith, nach Rang; ältere Exporte nur second mit tie).
export function headlineItems<T extends { index: number }>(h: Headline | null | undefined, items: T[]): T[] {
  const first = h ? items.find((it) => it.index === h.first) : undefined
  if (!h || !first) return []
  const tied = h.tiedWith ?? (h.tie && h.second != null ? [h.second] : [])
  return [first, ...tied.flatMap((i) => items.filter((it) => it.index === i))]
}

// Rolle einer Musterfolie, bestimmt den Satz:
//   first     «Am häufigsten bildeten …»
//   tiedFirst erstes von mehreren gleichauf liegenden, nennt die Zahl der übrigen «… gleichauf mit …»
//   among     eine übrige Zusammensetzung kam mindestens so oft vor (headlineAmong)
//   close     zweites Muster knapp dahinter (headline.close) «Fast gleich oft …»
//   second    zweites Muster sonst «Am zweithäufigsten …»
//   tie       gleichauf mit dem ersten (headline.tiedWith) «Ebenso oft …»
//   also      weiteres Muster ohne Rangwort «Ebenfalls …»: neben «among» oder wenn eine übrige
//             Zusammensetzung mindestens so oft vorkam wie das zweite Muster
export type PatternRole = 'first' | 'tiedFirst' | 'among' | 'close' | 'second' | 'tie' | 'also'

// tied: Zahl der übrigen gleichauf liegenden Muster (nur bei tiedFirst)
export type DeckSlide<T extends ItemRef = ItemRef> = { kind: 'pattern'; role: PatternRole; item: T; tied?: number } | { kind: 'cross' }

export interface DeckInput<T extends ItemRef> {
  counted: number
  headline: Headline | null | undefined
  items: T[] // leer bei älteren Exporten ohne Muster
  otherMaxCount: number | undefined
  hasCross: boolean // coalitionTypes enthält cross_camp
}

// Folien in ihrer Reihenfolge: das häufigste Muster, das zweite (oder alle gleichauf liegenden),
// zuletzt «über die Lager hinweg». Ohne gezählte Abstimmung keine Folie; ohne Muster (ältere
// Exporte) oder ohne Schlagzeile nur die Lager-Folie.
// Gleichstand auf Platz 1: je eine Folie pro Muster (jede zeigt genau ein Muster), die erste nennt
// die Zahl der übrigen, damit keine allein «am häufigsten» heisst. Gleichstand auf Platz 2: keine
// zweite Folie, denn Kästchen und Vergleichsband zeigen je genau ein Muster, und welches der
// gleichauf liegenden der Export als second führt, folgt nur dem Rang (Reviewer R1).
export function deckSlides<T extends ItemRef>(x: DeckInput<T>): DeckSlide<T>[] {
  if (!x.counted) return []
  const slides: DeckSlide<T>[] = []
  const h = x.headline
  const head = headlineItems(h, x.items)
  if (h && head.length) {
    const first = head[0]
    const others = x.otherMaxCount ?? 0
    const among = others >= first.count
    if (head.length > 1) {
      head.forEach((item, i) => {
        if (i > 0) slides.push({ kind: 'pattern', item, role: among ? 'also' : 'tie' })
        else if (among) slides.push({ kind: 'pattern', item, role: 'among' })
        else slides.push({ kind: 'pattern', item, role: 'tiedFirst', tied: head.length - 1 })
      })
    } else {
      slides.push({ kind: 'pattern', item: first, role: among ? 'among' : 'first' })
      const second = h.second != null ? x.items.find((it) => it.index === h.second) : undefined
      const level = second ? x.items.filter((it) => it.index !== first.index && it.count === second.count) : []
      if (second && second.index !== first.index && second.count > 0 && level.length === 1) {
        const role = among || (others >= second.count && !h.close) ? 'also' : h.close ? 'close' : 'second'
        slides.push({ kind: 'pattern', item: second, role })
      }
    }
  }
  if (x.hasCross) slides.push({ kind: 'cross' })
  return slides
}

// Kästchen: Spalten pro Zeile nach Breite und Anzahl, höchstens neun Zeilen. Breit (ab 1000 px)
// beginnt bei 20 Spalten, schmal (Handy, Tablet) bei 30, in Zehnerschritten (Blöcke zu zehn).
export const BOX_MAX_ROWS = 9

export function boxColumns(total: number, wide: boolean): number {
  let cols = wide ? 20 : 30
  while (Math.ceil(total / cols) > BOX_MAX_ROWS) cols += 10
  return cols
}

// Eines pro gezählte Abstimmung, gefüllte zuerst (zum Zählen), in Blöcken zu zehn
export function boxBlocks(total: number, filled: number): boolean[][] {
  const blocks: boolean[][] = []
  for (let i = 0; i < total; i += 10) {
    const block: boolean[] = []
    for (let j = i; j < Math.min(total, i + 10); j++) block.push(j < filled)
    blocks.push(block)
  }
  return blocks
}

// Wort neben der Kleingrafik: nur aus scale.position, nie aus den Balken (die Einordnung rechnet
// auf gerundeten Werten). Ohne Band, ohne Einordnung oder unter minVotes «Noch kein Vergleich».
export type CompareWord = 'within' | 'above' | 'below' | 'none'

export function compareWord(scale: Scale | null | undefined, belowMinimum: boolean): CompareWord {
  if (belowMinimum || !scale?.position) return 'none'
  return scale.position
}

// Balken früherer Sessionen aus dem Rats-Index (legislatures[].perSession), in der Folge von
// scale.sessions. null: Rückfall auf den Bereichsbalken, wenn der Index fehlt, eine Session
// darin fehlt oder die Werte gerundet nicht genau min und max des Bands ergeben.
export function barValues(
  scale: Scale | null | undefined,
  perSession: PatternSessionPoint[] | null | undefined,
  value: (p: PatternSessionPoint) => number | null | undefined,
  digits: number | null,
): number[] | null {
  if (!scale || !perSession?.length || !scale.sessions.length) return null
  const by = new Map(perSession.map((p) => [p.sessionId, p]))
  const vals: number[] = []
  for (const id of scale.sessions) {
    const p = by.get(id)
    const v = p ? value(p) : null
    if (v == null || !Number.isFinite(v)) return null
    vals.push(v)
  }
  const f = 10 ** (digits ?? 2)
  const round = (v: number) => Math.round(v * f) / f
  const same = (a: number, b: number) => Math.abs(a - b) < 1e-9
  if (!same(round(Math.min(...vals)), scale.min) || !same(round(Math.max(...vals)), scale.max)) return null
  return vals
}

// Lager-Satz (Folie 3): Fraktionen der beiden Seiten in der Folge von groups (beim Laden in
// Darstellungsfolge gebracht). Zuerst die Seite der ersten Fraktion in dieser Folge, ohne Etikett
// (A34). Das Zentrum der Achse steht nie im Satz. null: eine Seite fehlt oder ist leer.
export function campSides(groups: Pick<Group, 'code' | 'side'>[]): [GroupCode[], GroupCode[]] | null {
  const left = groups.filter((g) => g.side === 'left').map((g) => g.code)
  const right = groups.filter((g) => g.side === 'right').map((g) => g.code)
  if (!left.length || !right.length) return null
  const firstSide = groups.find((g) => g.side === 'left' || g.side === 'right')?.side
  return firstSide === 'right' ? [right, left] : [left, right]
}

// Achse und Lager stammen aus der Legislatur (axisBasis z. B. 'nr-leg52') oder aus der Session selbst
export function axisFromLegislature(axisBasis: string | undefined): boolean {
  return !!axisBasis && /-leg\d+$/.test(axisBasis)
}
