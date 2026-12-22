import type { BusinessStation, BusinessVorlagen, CouncilKey, DraftText, Lang, VorlageArticle, VorlageDraft, VorlagenDebate, VorlageSentence } from '../data/types'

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
  vorlagen: Pick<BusinessVorlagen, 'drafts'>,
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
    out.push({ number: n, title, draft, groups, votes: mine })
  }
  const loose = all.filter((p) => draftOf(p) == null).sort(byTime)
  if (loose.length) out.push({ number: null, title: null, draft: null, groups: [{ kind: 'rest', key: 'rest', article: null, votes: loose }], votes: loose })
  return out
}

// ---------- Kapitel (Tafel GeschaeftNavigation, 21.12.2026) ----------
// Lange Vorlagen gliedern sich nach dem amtlichen Gegenstand: ganze Vorlage, Themen, Artikel der Vorlage,
// andere Gesetze, Anhänge, weitere. Seite und Verzeichnis zeigen dieselben Kapitel in derselben Folge. Nur
// Anzeige: Jede Abstimmung steht genau einmal, die amtliche Bezeichnung bleibt in der Zeile unverändert.

export type VlChapterKind = 'whole' | 'topic' | 'own' | 'law' | 'annex' | 'rest'

// Eintrag eines Kapitels: ein Artikel, ein Gegenstand ohne Artikelnummer oder (label null) die übrigen
export interface VlEntry {
  id: string // Anker, eindeutig auf der Seite
  label: string | null // «Art. 2», sonst amtlicher Wortlaut; null: ohne eigenen Titel
  pill: string | null // Kurzform im Verzeichnis («2», «Rückweisung»), null: nur auf der Seite
  heading: string | null // Sachüberschrift
  articles: VorlageArticle[] // je amtlicher Schlüssel ein Satz
  votes: PlacedVote[] // nach Zeit
}

export interface VlChapter {
  id: string
  kind: VlChapterKind
  label: string | null // amtlicher Name; null bei whole, own und rest (Wortlaut der Seite)
  entries: VlEntry[]
  votes: number
}

// Kurzformen, die ein Rat statt des vollen Gesetzesnamens schreibt, wenn der andere den vollen Namen
// schreibt. Nur eintragen, was in den Daten so vorkommt und eindeutig ist.
const LAW_ALIAS: Record<string, string> = {
  // 26.023: Nationalrat kurz, Ständerat ausgeschrieben
  BHÜG: 'Bundesgesetz über die Überwachung von staatlichen Beihilfen',
}

const REJECT = 'Rückweisung'
const CHAPTER_ORDER: Record<VlChapterKind, number> = { whole: 0, topic: 1, own: 2, law: 3, annex: 4, rest: 5 }
// Anträge und Verfahren tragen oft den Namen eines Ratsmitglieds («Einzelantrag X»): nie Kapitel oder Pille
const MOTION = /antr[aä]g|abstimmung|ausgabenbremse|minderheit|mehrheit|proposition|minorité|majorité|proposta|minoranza|maggioranza/i
// Ein Kapitel «Gesetz» gibt es nur, wenn der Name erkennbar ein Erlass ist, nicht für irgendeinen Text vor «Art.»
const LAW_NAME =
  /gesetz|verordnung|verfassung|reglement|abkommen|übereinkommen|protokoll|bundesbeschluss|\p{L}{4,}recht(?!\p{L})|(?:^|\s)(?:BG|loi|code|ordonnance|arrêté|constitution|legge|codice|ordinanza|decreto|costituzione)(?=\s|$)/iu
const ABBREVIATION = /^\p{Lu}\p{L}*\p{Lu}$/u

const annexOf = (text: string) => /^Anhang \d+/.exec(text)?.[0] ?? null

// «Art. 41 d» = Art. 41d, «Art. 15a bis» = Art. 15abis. Ein Buchstabe vor einer Zahl («Art. 1 e 2») ist ein Wort.
function joinNumber(text: string): string {
  return text
    .replace(/\s+/g, ' ')
    .replace(/(\bArt\. ?\d+) ([a-z])(?=[\s,]|$)(?! \d)/g, '$1$2')
    .replace(/(\bArt\. ?\d+[a-z]?) (bis|ter|quater|quinquies|sexies)(?=[\s,]|$)/g, '$1$2')
}

// Gesetzesname ohne Angabe der Stelle («Anhang 6 - Ziff. 2», «7. Abschnitt») und im Nominativ
function lawName(prefix: string): string {
  let s = prefix.replace(/\s*Gliederungstitel.*$/, '')
  for (let before = ''; before !== s; ) {
    before = s
    s = s
      .replace(/^Anhang(?:\s+\d+)?(?=[\s,\-\u2013]|$)[\s,\-\u2013]*/, '')
      .replace(/^(?:Ziff\.|Ziffer)\s*(?:römisch\s+)?(?:\d+|[IVX]+)(?:[a-z](?![a-z]))?[\s,\-\u2013]*/, '')
      .replace(/^\d+(?:[a-z]|bis|ter)?\.?\s+(?=\p{Lu})/u, '')
      .replace(/(?:^|\s+)\d+[a-z]?\.\s*(?:Abschnitt|Kapitel|Titel)$/, '')
      .replace(/^Titel$/, '')
      .trim()
  }
  s = s.replace(/^Änderung de[sr]\s+(.*?gesetz)es(?!\p{L})/u, '$1')
  return LAW_ALIAS[s] ?? s
}

type Place = { kind: 'own' | 'law' | 'annex'; label: string; number: string | null; reject: boolean }

// Kapitel und Artikel aus dem amtlichen Gegenstand; null: gehört zu keinem Artikel und keinem Gesetz
function placeOf(text: string): Place | null {
  const t = joinNumber(text).trim()
  const k = articleKey(t)
  const reject = k.number == null && new RegExp(`(?:^|\\s)${REJECT}`).test(t)
  const prefix = k.number != null ? t.slice(0, t.search(/\bArt\.\s*\d/)) : reject ? t.slice(0, t.indexOf(REJECT)) : t
  if (MOTION.test(prefix)) return null
  const annex = annexOf(t)
  if (k.number != null || reject) {
    const name = lawName(prefix.replace(/[\s,\-\u2013]+$/, '').trim())
    if (name && !/[(/:;]/.test(name) && (LAW_NAME.test(name) || ABBREVIATION.test(name))) return { kind: 'law', label: name, number: k.number, reject }
    // Unbekannter Text vor dem Artikel (kein Erlass, vielleicht ein Name): höchstens der Anhang, ohne Pille
    if (name) return annex ? { kind: 'annex', label: annex, number: null, reject: false } : null
    // «Titel, Art. 1, Art. 2 …» fasst mehreres zusammen und gehört zu keinem einzelnen Artikel
    if (k.number != null && !annex) return prefix.includes(',') ? null : { kind: 'own', label: '', number: k.number, reject: false }
  }
  return annex ? { kind: 'annex', label: annex, number: k.number, reject } : null
}

const sameName = (s: string) => s.toLowerCase().replace(/[\s\-\u2013]/g, '')
// Von zwei Schreibweisen desselben Namens: ohne freistehenden Strich, sonst die mit Bindestrich
const looseDash = (s: string) => (/\s[-\u2013]\s/.test(s) ? 1 : 0)
const betterName = (a: string, b: string) => (looseDash(b) - looseDash(a) || b.length - a.length > 0 ? 1 : 0)

export function slugOf(s: string): string {
  return s
    .toLowerCase()
    .replace(/ä/g, 'ae')
    .replace(/ö/g, 'oe')
    .replace(/ü/g, 'ue')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

export const draftAnchor = (n: number | null) => (n == null ? 'vorlage-ohne' : `vorlage-${n}`)

// Anker einer Abstimmung für den Link von ihrer Seite: die Geschäftsseite öffnet damit den Artikel, unter dem sie steht
export const voteAnchor = (draft: number, council: CouncilKey, voteId: string) => `${draftAnchor(draft)}-abstimmung-${council}-${voteId}`
export function parseVoteAnchor(id: string): { draft: string; council: CouncilKey; voteId: string } | null {
  const hit = /^(vorlage-\d+)-abstimmung-(nr|sr)-(.+)$/.exec(id)
  return hit ? { draft: hit[1], council: hit[2] as CouncilKey, voteId: hit[3] } : null
}

// Kapitel einer Vorlage in fester Folge (docs/ui.md, Navigation)
export function chaptersOf(d: VlDraft): VlChapter[] {
  type Draft = { kind: VlChapterKind; label: string | null; entries: Map<string, Omit<VlEntry, 'id'>> }
  const chapters = new Map<string, Draft>()
  const add = (kind: VlChapterKind, label: string | null, entry: { label: string | null; pill: string | null }, article: VorlageArticle | null, votes: PlacedVote[]) => {
    const ck = `${kind}|${label ? sameName(label) : ''}`
    let c = chapters.get(ck)
    if (!c) chapters.set(ck, (c = { kind, label, entries: new Map() }))
    if (label && c.label && betterName(c.label, label)) c.label = label
    const ek = entry.label ?? ''
    let e = c.entries.get(ek)
    if (!e) c.entries.set(ek, (e = { ...entry, heading: null, articles: [], votes: [] }))
    if (article) e.articles.push(article)
    e.heading ??= article?.heading ?? null
    e.votes.push(...votes)
  }
  const entryOf = (p: Place, text: string) => (p.number != null ? { label: `Art. ${p.number}`, pill: p.number } : p.reject ? { label: REJECT, pill: REJECT } : { label: text, pill: null })

  // Thema: gleiches erstes Wort bei mindestens zwei Titeln ohne Artikel («Arbeitsmarkt KMU», «Arbeitsmarkt Gewerbe»)
  const firstWord = (s: string) => s.trim().split(/\s+/)[0]
  const plain = d.groups.flatMap((g) => (g.article && !placeOf(g.key) && articleKey(joinNumber(g.key)).number == null && !MOTION.test(g.key) ? [g.key] : []))
  const topics = new Set(plain.map(firstWord).filter((w, i, all) => all.indexOf(w) !== i))
  const placePlain = (text: string, article: VorlageArticle | null, votes: PlacedVote[]) =>
    add(topics.has(firstWord(text)) ? 'topic' : 'own', topics.has(firstWord(text)) ? firstWord(text) : null, { label: text, pill: null }, article, votes)

  for (const g of d.groups) {
    if (g.kind === 'whole') add('whole', null, { label: null, pill: null }, null, g.votes)
    else if (g.article) {
      const p = placeOf(g.key)
      if (p) add(p.kind, p.label || null, entryOf(p, g.key), g.article, g.votes)
      else if (plain.includes(g.key)) placePlain(g.key, g.article, g.votes)
      else add('rest', null, { label: g.key, pill: null }, g.article, g.votes)
    } else {
      for (const v of g.votes) {
        const text = (v.vote.voteType === 'detail' ? (v.vote.subject?.de ?? '') : '').trim()
        const p = text ? placeOf(text) : null
        if (p) add(p.kind, p.label || null, entryOf(p, text), null, [v])
        else if (text && (plain.includes(text) || (topics.has(firstWord(text)) && !MOTION.test(text)))) placePlain(text, null, [v])
        else add('rest', null, { label: null, pill: null }, null, [v])
      }
    }
  }

  // Einträge: Artikel nach Nummer, dann Rückweisung, dann Wortlaut in der Folge der Daten, zuletzt ohne Titel
  const rank = (e: Omit<VlEntry, 'id'>) => (e.label == null ? 3 : e.pill === REJECT ? 1 : e.pill ? 0 : 2)
  const used = new Set<string>()
  const unique = (id: string) => {
    let out = id
    for (let n = 2; used.has(out); n++) out = `${id}-${n}`
    used.add(out)
    return out
  }
  const base = draftAnchor(d.number)
  const slug: Record<VlChapterKind, (label: string) => string> = {
    whole: () => 'ganze',
    topic: (l) => `thema-${slugOf(l)}`,
    own: () => 'artikel',
    law: (l) => slugOf(l),
    annex: (l) => slugOf(l),
    rest: () => 'weitere',
  }
  return [...chapters.values()]
    .sort((a, b) => CHAPTER_ORDER[a.kind] - CHAPTER_ORDER[b.kind] || collator.compare(a.label ?? '', b.label ?? ''))
    .map((c) => {
      const id = unique(`${base}-${slug[c.kind](c.label ?? '')}`)
      const entries = [...c.entries.values()]
        .sort((a, b) => rank(a) - rank(b) || (rank(a) === 0 ? collator.compare(a.pill!, b.pill!) : 0))
        .map((e) => ({ ...e, id: e.label == null ? `${id}-alle` : unique(`${id}-${slugOf(e.label)}`), votes: [...e.votes].sort(byTime) }))
      return { id, kind: c.kind, label: c.label, entries, votes: entries.reduce((n, e) => n + e.votes.length, 0) }
    })
}

// Kurztitel der Vorlagen im Verzeichnis: ab dem ersten Wort, das den Titel von allen anderen unterscheidet,
// mit «…» davor, Wortlaut unverändert. Ist die Art des Erlasses (erstes Wort) unter den gekürzten Titeln
// nicht die häufigste, bleibt sie vorne stehen («Bundesgesetz … der Abkommen»).
export function shortTitles(titles: string[]): string[] {
  const words = titles.map((t) => t.split(/[ \n]+/).filter(Boolean))
  const shared = words.map((w, i) =>
    Math.max(
      0,
      ...words.map((x, j) => {
        if (i === j) return 0
        let k = 0
        while (k < w.length && k < x.length && w[k] === x[k]) k++
        return k
      }),
    ),
  )
  const count = new Map<string, number>()
  words.forEach((w, i) => shared[i] > 0 && count.set(w[0], (count.get(w[0]) ?? 0) + 1))
  const most = Math.max(0, ...count.values())
  const common = [...count].filter(([, n]) => n === most)
  return words.map((w, i) => {
    const k = shared[i]
    // Gleiche Titel, oder es fiele höchstens ein Wort weg: ganz lassen
    if (k >= w.length || k < 2) return titles[i]
    const keepKind = common.length !== 1 || common[0][0] !== w[0]
    if (keepKind && k < 3) return titles[i]
    return `${keepKind ? `${w[0]} ` : ''}… ${w.slice(k).join(' ')}`
  })
}

// Ab wann sich ein Verzeichnis lohnt: Bei einer Vorlage mit zwei Kapiteln («Zur ganzen Vorlage», «Artikel
// der Vorlage») überblickt man die Seite auch so. Reine Darstellung, keine Regel aus config/.
const NAV_MIN_DRAFTS = 2
const NAV_MIN_CHAPTERS = 3
export function navUseful(list: { chapters: VlChapter[] }[]): boolean {
  return list.length >= NAV_MIN_DRAFTS || list.some((d) => d.chapters.length >= NAV_MIN_CHAPTERS)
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

// ---------- Debatten im Amtlichen Bulletin ----------
// Rat und Tag stehen, wenn der Export sie trägt, bei source.bulletin; die Artikel nennen nur Adressen.

export interface Debate {
  url: string
  n: number // Stelle in der Liste, für die Beschriftung ohne Rat und Tag
  council: CouncilKey | null // Rat und Tag nur zusammen
  date: string | null
  part: number | null // Teil, wenn der Rat das Geschäft am selben Tag mehrmals beriet
}

// Kennung einer Debatte, unabhängig von der Sprache der Adresse
export const debateId = (url: string) => /[?&]SubjectId=(\d+)/i.exec(url)?.[1] ?? url.replace(/\/(?:de|fr|it)\//, '/')

export function debatesOf(bulletin: VorlagenDebate[]): Map<string, Debate> {
  const out = new Map<string, Debate>()
  const days = new Map<string, Debate[]>()
  for (const b of bulletin) {
    if (!b.url || out.has(debateId(b.url))) continue
    const known = b.council && b.date
    const d: Debate = { url: b.url, n: out.size + 1, council: known ? b.council! : null, date: known ? b.date! : null, part: null }
    out.set(debateId(b.url), d)
    if (known) days.set(`${d.council}|${d.date}`, [...(days.get(`${d.council}|${d.date}`) ?? []), d])
  }
  for (const list of days.values()) if (list.length > 1) list.forEach((d, i) => (d.part = i + 1))
  return out
}

export interface DebateRow<S> {
  council: CouncilKey
  session: S | null // null: keine Station deckt den Tag, dann steht das Jahr
  year: string
  days: { date: string; debates: Debate[] }[]
}

// Debatten mit Rat und Tag in Zeilen je Rat und Session, darin je Tag; die Session kommt aus den Stationen
export function debateRows<S extends Pick<BusinessStation, 'council' | 'sessionId' | 'start' | 'end'>>(debates: Iterable<Debate>, stations: S[]): DebateRow<S>[] {
  const rows = new Map<string, DebateRow<S>>()
  const dated = [...debates].filter((d) => d.council && d.date).sort((a, b) => a.date!.localeCompare(b.date!) || a.n - b.n)
  for (const d of dated) {
    const date = d.date!
    const during = stations.filter((s) => s.start.slice(0, 10) <= date && date <= s.end.slice(0, 10))
    const session = during.find((s) => s.council === d.council) ?? during[0] ?? null
    const year = date.slice(0, 4)
    const key = `${d.council}|${session ? session.sessionId : year}`
    let row = rows.get(key)
    if (!row) rows.set(key, (row = { council: d.council!, session, year, days: [] }))
    const day = row.days.find((x) => x.date === date)
    if (day) day.debates.push(d)
    else row.days.push({ date, debates: [d] })
  }
  return [...rows.values()]
}

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x)
const isStr = (x: unknown): x is string => typeof x === 'string'
const isDay = (x: unknown): x is string => isStr(x) && /^\d{4}-\d{2}-\d{2}$/.test(x) && !Number.isNaN(Date.parse(x))
// Rat und Tag einer Debatte nur in gültiger Form, sonst wie ein Export ohne diese Felder
const debateOf = ({ council, date, ...rest }: Record<string, unknown>): VorlagenDebate => ({
  ...(rest as unknown as VorlagenDebate),
  ...((council === 'nr' || council === 'sr') && isDay(date) ? { council, date } : {}),
})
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
      bulletin: Array.isArray(src.bulletin) ? src.bulletin.filter(isObj).map(debateOf) : [],
      fedlex: Array.isArray(src.fedlex) ? (src.fedlex as BusinessVorlagen['source']['fedlex']) : [],
    },
  }
}
