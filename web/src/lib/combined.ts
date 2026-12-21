import type { BusinessAcross, BusinessShard, CouncilKey, GroupCode, LegislatureBoth, SessionBoth, SessionBothCouncil } from '../data/types'

// Dateien beider Räte (docs/methode.md, «Beide Räte zusammen»): Session-Datei und Schalen der
// Geschäfte. Reine Helfer ohne React und ohne Laufzeit-Abhängigkeiten, damit die Node-Tests
// (scripts/combined.test.mjs) sie prüfen können. lib/compat.ts reicht sie an die Seiten weiter.
// Gerechnet wird nichts: Fraktionen kommen nur in die Darstellungsfolge (displayOrder).

export const COUNCILS: readonly CouncilKey[] = ['nr', 'sr'] // Reihenfolge immer NR vor SR

// Anzahl Schalen für die erste Anfrage. Massgeblich ist das Feld shards der geladenen Schale:
// Weicht es ab, lädt loadBusinessAcross die richtige Schale nach und merkt sich den Wert.
export const SHARDS_GUESS = 64

export function shardOf(businessId: number, shards: number): number {
  return ((businessId % shards) + shards) % shards
}

// Einträge mit code in die Folge von order bringen; Codes ausserhalb dahinter in der Folge der Datei
export function inOrder<T extends { code: GroupCode }>(items: readonly T[], order: readonly GroupCode[]): T[] {
  const rank = (code: GroupCode) => {
    const i = order.indexOf(code)
    return i < 0 ? order.length : i
  }
  return items.map((x, i) => ({ x, i })).sort((a, b) => rank(a.x.code) - rank(b.x.code) || a.i - b.i).map(({ x }) => x)
}

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x)

// Session-Datei prüfen und für die Darstellung vorbereiten. null, wenn es keine Session-Datei ist
// (anderes kind, kein Objekt). Fehlende Listen (ältere oder unvollständige Dateien) werden leer,
// damit die Seite die betroffenen Teile ausblendet statt abzustürzen.
// Räte einer Datei beider Räte: Fraktionen in die Darstellungsfolge (displayOrder des Rats)
function councilsInOrder(raw: Partial<Record<CouncilKey, SessionBothCouncil>> | undefined): Partial<Record<CouncilKey, SessionBothCouncil>> {
  const councils: Partial<Record<CouncilKey, SessionBothCouncil>> = {}
  for (const c of COUNCILS) {
    const x = raw?.[c]
    if (!x) continue
    const order = x.displayOrder ?? []
    councils[c] = { ...x, groups: order.length ? inOrder(x.groups ?? [], order) : [...(x.groups ?? [])] }
  }
  return councils
}

export function sessionBothOf(raw: unknown): SessionBoth | null {
  if (!isObject(raw) || raw.kind !== 'sessionBoth' || typeof raw.sessionId !== 'number') return null
  const s = raw as unknown as SessionBoth
  const councils = councilsInOrder(s.councils)
  return {
    ...s,
    reports: s.reports ?? {},
    source: s.source ?? {},
    councils,
    topicFields: s.topicFields ?? [],
    finals: s.finals ?? [],
    finalsSummary: s.finalsSummary ?? { entries: 0, opposed: 0 },
  }
}

// Legislatur beider Räte (legislature-<n>.json) prüfen und vorbereiten, wie sessionBothOf. null, wenn
// es keine solche Datei ist. Fehlende Listen werden leer; Sessionen ohne opposed bekommen eine leere Liste.
export function legislatureBothOf(raw: unknown): LegislatureBoth | null {
  if (!isObject(raw) || raw.kind !== 'legislatureBoth' || typeof raw.legislature !== 'number') return null
  const s = raw as unknown as LegislatureBoth
  return {
    ...s,
    reports: s.reports ?? {},
    source: s.source ?? {},
    councils: councilsInOrder(s.councils),
    businesses: s.businesses ?? { total: 0, both: 0 },
    topicFields: s.topicFields ?? [],
    sessions: (s.sessions ?? []).map((x) => ({
      ...x,
      councils: x.councils ?? [],
      finals: x.finals ?? { entries: 0, opposed: 0 },
      opposed: Array.isArray(x.opposed) ? x.opposed : [],
    })),
    finalsSummary: s.finalsSummary ?? { entries: 0, opposed: 0 },
  }
}

// Räte mit Bericht in der Session-Datei, NR vor SR
export function councilsOf(s: Pick<SessionBoth, 'councils'>): CouncilKey[] {
  return COUNCILS.filter((c) => s.councils[c] != null)
}

// Jüngster Abruf über die Räte (Datenstand der Seite)
export function latestDownload(s: Pick<SessionBoth, 'source'>): string | null {
  const times = COUNCILS.flatMap((c) => (s.source[c]?.downloadedAt ? [s.source[c].downloadedAt] : []))
  return times.sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1) ?? null
}

// Quelle des jüngsten Abrufs (Name und Zeit) wie in der Fusszeile; null ohne Quelle
export function latestSource(s: Pick<SessionBoth, 'source'>): { name: string; downloadedAt: string } | null {
  const at = latestDownload(s)
  const src = COUNCILS.map((c) => s.source[c]).find((x) => x?.downloadedAt === at)
  return src ? { name: src.name, downloadedAt: src.downloadedAt } : null
}

// Schale prüfen: kind, shard und shards müssen stimmen, sonst null
export function businessShardOf(raw: unknown, k?: number): BusinessShard | null {
  if (!isObject(raw) || raw.kind !== 'businessShard') return null
  const { shard, shards } = raw
  if (typeof shards !== 'number' || !Number.isInteger(shards) || shards < 1) return null
  if (typeof shard !== 'number' || shard < 0 || shard >= shards || (k !== undefined && shard !== k)) return null
  if (!isObject(raw.businesses)) return null
  return raw as unknown as BusinessShard
}

// Liefert die Schale k als JSON oder null, wenn es sie nicht gibt (404, keine JSON-Antwort)
export type ShardFetch = (k: number) => Promise<unknown>

// Ein Geschäft aus seiner Schale. null: keine Schalen im Datenordner oder Geschäft nicht enthalten.
// Zuerst mit der gemerkten oder angenommenen Anzahl, dann mit dem Feld shards der Datei.
export async function loadBusinessAcross(
  businessId: number,
  fetchShard: ShardFetch,
  known: { shards: number | null } = { shards: null },
): Promise<BusinessAcross | null> {
  const first = known.shards ?? SHARDS_GUESS
  let k = shardOf(businessId, first)
  let shard = businessShardOf(await fetchShard(k))
  if (!shard) return null
  if (shard.shards !== first) {
    known.shards = shard.shards
    k = shardOf(businessId, shard.shards)
    shard = businessShardOf(await fetchShard(k), k)
    if (!shard || shard.shards !== known.shards) return null
  } else if (shard.shard !== k) {
    return null
  }
  known.shards = shard.shards
  const entry = shard.businesses[String(businessId)]
  if (!entry) return null
  return { ...entry, groups: entry.groups ?? {}, totals: entry.totals ?? {}, stations: entry.stations ?? [], topicFields: entry.topicFields ?? [] }
}
