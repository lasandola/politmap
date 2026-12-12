import type { GroupCode, Headline, MajoritySide, PatternItem, SessionHead } from '../data/types'

// Startseite als Wegweiser (Entscheid 12.12.2026, Karte «Wegweiser, Seiten mit Namen»). Reine
// Funktionen ohne Laufzeit-Abhängigkeiten, geprüft in scripts/hub.test.mjs. Die Seite rechnet nichts
// nach: Muster, Anzahlen und Anteile kommen aus dem Export, hier wird nur ausgewählt und geprüft.

type Item = Omit<PatternItem, 'scale'>
type HeadOf = Pick<SessionHead, 'totals'> & {
  patterns?: { items: Item[] } | null
  headline?: (Pick<Headline, 'first'> & Partial<Pick<Headline, 'second' | 'tie' | 'tiedWith'>>) | null
}

export interface HeroPattern {
  item: Item // Muster aus dem Export
  share: number | null // Anteil aus dem Export, null unter minVotes
  count: number
  counted: number // gezählte Abstimmungen der Session (totals.counted)
  tied: number // Zahl der übrigen Muster gleichauf mit dem ersten (Satz wie im Bilanz-Kopf)
}

// Hero: das häufigste Muster der neusten Session eines Rats, also das Muster headline.first aus dem
// Kopf der Session. Ohne Schlagzeile (ältere Exporte, keine gezählte Abstimmung in einem Muster)
// keine Folie für diesen Rat; die Seite sucht dann kein eigenes «häufigstes» Muster. Gleichstand
// wie in lib/deck.ts (headlineItems): headline.tiedWith, ältere Exporte nur second mit tie.
export function heroPattern(head: HeadOf | null | undefined): HeroPattern | null {
  if (!head) return null
  const first = head.headline?.first
  const items = head.patterns?.items
  if (first == null || !items?.length) return null
  const item = items.find((x) => x.index === first)
  if (!item || !item.count) return null
  const h = head.headline
  const tiedWith = h?.tiedWith ?? (h?.tie && h.second != null ? [h.second] : [])
  const tied = tiedWith.filter((i) => i !== first && items.some((x) => x.index === i)).length
  return { item, share: typeof item.share === 'number' ? item.share : null, count: item.count, counted: head.totals.counted, tied }
}

// Seite der Mehrheit aus dem Rats-Index (legislatures[].majoritySide, Regeln 0.13.0). Exporte davor
// haben das Feld nicht, null steht für «keine Seiten» (methode.md): beides ergibt null, der Rat
// entfällt dann im Abschnitt. Ein unvollständiges Feld gilt wie ein fehlendes.
export function majoritySideOf(raw: unknown): MajoritySide | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Partial<MajoritySide>
  const num = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x) && x >= 0
  const share = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? x : null)
  const side = (x: unknown) => {
    const s = x as Partial<MajoritySide['left']> | null | undefined
    if (!s || !num(s.count) || !Array.isArray(s.groups) || !s.groups.length || !s.groups.every((g) => typeof g === 'string')) return null
    return { groups: [...s.groups], count: s.count, share: share(s.share) }
  }
  const left = side(r.left)
  const right = side(r.right)
  const even = r.even
  if (!num(r.counted) || r.counted === 0 || !left || !right || !even || !num(even.count)) return null
  return { counted: r.counted, left, right, even: { count: even.count, share: share(even.share) } }
}

// Breiten des Balkens in Prozent der Breite: Darstellung, keine Kennzahl. Summe 100, wenn die
// Anzahlen zusammen counted ergeben (so steht es im Export).
export function sideBar(s: MajoritySide): { left: number; even: number; right: number } {
  const w = (n: number) => (100 * n) / s.counted
  return { left: w(s.left.count), even: w(s.even.count), right: w(s.right.count) }
}

// Fraktionen einer Seite über beide Räte, für den Untertitel: in der Folge von displayOrder des
// Exports (nicht neu sortiert), Codes ausserhalb der Folge danach in der Folge ihres Auftretens.
export function sideGroups(sides: readonly (MajoritySide | null)[], key: 'left' | 'right', order: readonly GroupCode[]): GroupCode[] {
  const seen: GroupCode[] = []
  for (const s of sides) for (const g of s?.[key].groups ?? []) if (!seen.includes(g)) seen.push(g)
  return [...order.filter((g) => seen.includes(g)), ...seen.filter((g) => !order.includes(g))]
}

// Gleiche Seiten in allen gezeigten Räten (dieselben Fraktionen links und rechts, Folge egal): nur
// dann nennt der Untertitel die Fraktionen. Im Ständerat fehlt etwa eine nicht ausgewertete Fraktion.
export function sameSides(sides: readonly MajoritySide[]): boolean {
  const same = (a: readonly GroupCode[], b: readonly GroupCode[]) => a.length === b.length && a.every((g) => b.includes(g))
  return sides.length > 0 && sides.every((s) => same(s.left.groups, sides[0].left.groups) && same(s.right.groups, sides[0].right.groups))
}

// Anzahl Muster je Rat für Texte wie «die vier häufigsten Mehrheiten»: aus dem Index (Länge von
// patterns.items), nie aus den Regeln abgeschrieben. Haben die Räte verschieden viele, null (der
// Text nennt dann keine Zahl). neutral: Eine übrige Zusammensetzung kam mindestens so oft vor wie
// das letzte Muster (other.maxCount), dann nicht «häufigsten».
type LegPatterns = { items: { count: number }[]; other: { maxCount?: number } } | null | undefined
export function legPatternCount(patterns: readonly LegPatterns[]): { k: number | null; neutral: boolean } {
  const present = patterns.filter((p) => p && p.items.length > 0) as NonNullable<LegPatterns>[]
  const ks = [...new Set(present.map((p) => p.items.length))]
  const neutral = present.some((p) => (p.other.maxCount ?? 0) >= (p.items.at(-1)?.count ?? 0))
  return { k: ks.length === 1 ? ks[0] : null, neutral }
}
