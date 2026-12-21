import type { BusinessStation, BusinessVorlagen, CouncilKey, DraftText, Lang, VorlageArticle, VorlageDraft, VorlageSentence } from '../data/types'

// Kurzbeschriebe zu Vorlagen (docs/texte.md «Kurzbeschriebe zu Vorlagen», Tafeln DSVorlagenGeschaeft,
// DSVorlagenGeschaeftMobil, DSVorlagenAbstimmung). Reine Helfer ohne React, geprüft in
// scripts/vorlagen.test.mjs. Gezählt wird nichts: Abstimmungen kommen unverändert aus den Stationen
// der Schale, Sätze und Artikel aus businesses[<id>].vorlagen. Geordnet wird nur für die Anzeige:
// ganze Vorlage zuerst, dann Artikel in Gesetzesfolge, andere Erlasse zuletzt, darin nach Zeit.

type StationVote = BusinessStation['votes'][number]

export interface PlacedVote {
  vote: StationVote
  council: CouncilKey
  sessionId: number
}

// whole: Eintreten, Gesamt- und Schlussabstimmung ohne Artikel; plain: Artikel ohne Nummer im
// Schlüssel («Ersatz von Ausdrücken»); article: Artikel dieses Erlasses; law: Artikel eines anderen
// Erlasses (Schlüssel mit Erlass davor); rest: übrige Abstimmungen ohne Satz zu einem Artikel
export type VlGroupKind = 'whole' | 'plain' | 'article' | 'law' | 'rest'

export interface VlGroup {
  kind: VlGroupKind
  key: string // Schlüssel des Artikels, sonst die Art
  article: VorlageArticle | null
  votes: PlacedVote[] // nach Zeit
}

export interface VlDraft {
  number: number | null // null: Abstimmungen ohne Angabe der Vorlage
  title: DraftText | null
  draft: VorlageDraft | null // Kurzbeschrieb der Vorlage, wenn exportiert
  groups: VlGroup[]
  votes: PlacedVote[] // alle Abstimmungen der Vorlage, nach Zeit
  latest: string // Beginn der jüngsten Abstimmung ('' ohne)
}

const WHOLE = new Set(['entry', 'overall', 'final'])
const byTime = (a: PlacedVote, b: PlacedVote) => a.vote.start.localeCompare(b.vote.start) || a.vote.id.localeCompare(b.vote.id)
const collator = new Intl.Collator('de', { numeric: true, sensitivity: 'base' })
const refKey = (council: string, id: string) => `${council}|${id}`

// Schlüssel zerlegen wie die Pipeline (article_of): Erlass vor «Art. n», Nummer mit Buchstaben
export function articleKey(key: string): { law: string; number: string | null } {
  const m = /^(.*?)\bArt\.\s*(\d+[a-z]*)/.exec(key.replace(/\s+/g, ' '))
  if (!m) return { law: '', number: null }
  return { law: m[1].replace(/[\s,\-\u2013\u2014]+$/, '').trim(), number: m[2] }
}

// Artikel in Gesetzesfolge: ohne Nummer zuerst (Folge der Datei), dann Artikel dieses Erlasses nach
// Nummer (2 < 2a < 3 < 10), dann andere Erlasse nach Name und Nummer
export function articleOrder(articles: VorlageArticle[]): { article: VorlageArticle; kind: 'plain' | 'article' | 'law' }[] {
  const rank = { plain: 0, article: 1, law: 2 } as const
  return articles
    .map((article, i) => {
      const k = articleKey(article.key)
      const kind: 'plain' | 'article' | 'law' = k.number == null ? 'plain' : k.law ? 'law' : 'article'
      return { article, kind, k, i }
    })
    .sort(
      (a, b) =>
        rank[a.kind] - rank[b.kind] ||
        (a.kind === 'plain' ? a.i - b.i : 0) ||
        collator.compare(a.k.law, b.k.law) ||
        collator.compare(a.k.number ?? '', b.k.number ?? '') ||
        collator.compare(a.article.key, b.article.key) ||
        a.i - b.i,
    )
    .map(({ article, kind }) => ({ article, kind }))
}

// Abstimmungen des Geschäfts nach Vorlage und Artikel. Jede Abstimmung steht genau einmal: bei ihrem
// Artikel (über council und voteId), sonst bei ihrer Vorlage (ganze Vorlage oder übrige), ohne
// Vorlage in einer letzten Gruppe. Vorlagen nach Nummer; Titel aus den Kurzbeschrieben, sonst aus
// den Entwürfen des Geschäfts, sonst aus der Abstimmung.
export function vorlagenView(
  stations: Pick<BusinessStation, 'council' | 'sessionId' | 'votes'>[],
  vorlagen: BusinessVorlagen,
  drafts?: { number: number | null; title: DraftText | null }[],
): VlDraft[] {
  const all: PlacedVote[] = stations.flatMap((s) => s.votes.map((vote) => ({ vote, council: s.council, sessionId: s.sessionId })))
  const toArticle = new Map<string, { draft: number; key: string }>()
  for (const d of vorlagen.drafts)
    for (const a of d.articles)
      for (const r of a.votes) if (r.voteId != null && !toArticle.has(refKey(r.council, r.voteId))) toArticle.set(refKey(r.council, r.voteId), { draft: d.number, key: a.key })

  const numbers = new Set<number>(vorlagen.drafts.map((d) => d.number))
  const draftOf = (p: PlacedVote): number | null => {
    const hit = toArticle.get(refKey(p.council, p.vote.id))
    if (hit) return hit.draft
    const n = Number(p.vote.draft?.number)
    return p.vote.draft?.number != null && Number.isFinite(n) ? n : null
  }
  for (const p of all) {
    const n = draftOf(p)
    if (n != null) numbers.add(n)
  }

  const out: VlDraft[] = []
  const fromText = (t: { de: string | null; fr: string | null; it: string | null } | null | undefined): DraftText | null => (t && (t.de || t.fr || t.it) ? { de: t.de ?? null, fr: t.fr ?? null, it: t.it ?? null } : null)
  for (const n of [...numbers].sort((a, b) => a - b)) {
    const draft = vorlagen.drafts.find((d) => d.number === n) ?? null
    const mine = all.filter((p) => draftOf(p) === n).sort(byTime)
    const groups: VlGroup[] = []
    const used = new Set<PlacedVote>()
    const articles = draft ? articleOrder(draft.articles) : []
    const perArticle = new Map<string, PlacedVote[]>()
    for (const p of mine) {
      const hit = toArticle.get(refKey(p.council, p.vote.id))
      if (hit && hit.draft === n) {
        perArticle.set(hit.key, [...(perArticle.get(hit.key) ?? []), p])
        used.add(p)
      }
    }
    const whole = mine.filter((p) => !used.has(p) && WHOLE.has(p.vote.voteType))
    if (whole.length) groups.push({ kind: 'whole', key: 'whole', article: null, votes: whole })
    whole.forEach((p) => used.add(p))
    for (const { article, kind } of articles) groups.push({ kind, key: article.key, article, votes: perArticle.get(article.key) ?? [] })
    const rest = mine.filter((p) => !used.has(p))
    if (rest.length) groups.push({ kind: 'rest', key: 'rest', article: null, votes: rest })
    const title = fromText(draft?.title) ?? fromText(drafts?.find((d) => d.number === n)?.title) ?? fromText(mine.find((p) => p.vote.draft?.title)?.vote.draft?.title)
    out.push({ number: n, title, draft, groups, votes: mine, latest: mine.at(-1)?.vote.start ?? '' })
  }
  const loose = all.filter((p) => draftOf(p) == null).sort(byTime)
  if (loose.length) out.push({ number: null, title: null, draft: null, groups: [{ kind: 'rest', key: 'rest', article: null, votes: loose }], votes: loose, latest: loose.at(-1)!.vote.start })
  return out
}

// Beim Öffnen aufgeklappt: die Vorlage mit Differenzen (mehrere: die mit der jüngsten Abstimmung),
// sonst die mit der jüngsten Abstimmung. null ohne Vorlage mit Nummer.
export function openByDefault(list: VlDraft[], differences: Set<number>): number | null {
  const numbered = list.filter((d) => d.number != null)
  const pool = numbered.filter((d) => differences.has(d.number!))
  const from = pool.length ? pool : numbered
  let best: VlDraft | null = null
  for (const d of from) if (!best || d.latest > best.latest) best = d
  return best?.number ?? null
}

// Satz in der Sprache der Seite; leer (nie im Export) fällt auf Deutsch zurück
export function sentenceIn(s: VorlageSentence, lang: Lang): { text: string; lang: Lang } {
  const own = (s[lang] ?? '').trim()
  return own ? { text: own, lang } : { text: s.de.trim(), lang: 'de' }
}

// Von Menschen geprüft, in dieser Sprache (Kennzeichnung am Satz)
export const isReviewed = (v: BusinessVorlagen, lang: Lang) => v.review.status === 'reviewed' && v.review.languages.includes(lang)

// Einordnung einer Abstimmung (Abstimmungsseite): Vorlage und, wenn vorhanden, Artikel
export function placeOfVote(vorlagen: BusinessVorlagen, council: CouncilKey, voteId: string, draftNumber: string | number | null | undefined): { draft: VorlageDraft; article: VorlageArticle | null } | null {
  for (const d of vorlagen.drafts)
    for (const a of d.articles) if (a.votes.some((r) => r.council === council && r.voteId === voteId)) return { draft: d, article: a }
  const n = Number(draftNumber)
  if (draftNumber == null || !Number.isFinite(n)) return null
  const d = vorlagen.drafts.find((x) => x.number === n)
  return d ? { draft: d, article: null } : null
}

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x)
const isStr = (x: unknown): x is string => typeof x === 'string'
const isSentence = (x: unknown): x is VorlageSentence => isObj(x) && isStr(x.de) && isStr(x.fr) && isStr(x.it) && Array.isArray(x.quotes)

// Prüfung beim Anzeigen (lib/compat.ts): ältere Exporte ohne Feld oder mit anderer Form ergeben null,
// die Seite zeigt dann die bisherige Darstellung. Unvollständige Vorlagen und Artikel fallen weg.
export function vorlagenOf(raw: unknown): BusinessVorlagen | null {
  if (!isObj(raw) || raw.ai !== true || !Array.isArray(raw.drafts) || !isObj(raw.source) || !isObj(raw.generated) || !isObj(raw.review)) return null
  const drafts = (raw.drafts as unknown[])
    .filter((d): d is VorlageDraft => isObj(d) && typeof d.number === 'number' && isObj(d.title) && Array.isArray(d.articles) && (d.sentence === null || isSentence(d.sentence)))
    .map((d) => ({
      ...d,
      articles: d.articles.filter((a) => isObj(a) && isStr(a.key) && Array.isArray(a.votes) && isSentence(a.sentence)).map((a) => ({ ...a, bulletin: Array.isArray(a.bulletin) ? a.bulletin : [] })),
    }))
    .filter((d) => d.sentence || d.articles.length)
  if (!drafts.length) return null
  const src = raw.source as Record<string, unknown>
  return {
    ...(raw as unknown as BusinessVorlagen),
    drafts,
    source: {
      downloadedAt: isStr(src.downloadedAt) ? src.downloadedAt : null,
      business: isObj(src.business) ? (src.business as unknown as BusinessVorlagen['source']['business']) : { url: null, downloadedAt: null },
      bulletin: Array.isArray(src.bulletin) ? (src.bulletin as BusinessVorlagen['source']['bulletin']) : [],
      fedlex: Array.isArray(src.fedlex) ? (src.fedlex as BusinessVorlagen['source']['fedlex']) : [],
    },
  }
}
