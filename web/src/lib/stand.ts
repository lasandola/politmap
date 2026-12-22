import type { BusinessDraft, Lang, StandEntry, StandFile } from '../data/types'
import type { Messages } from '../i18n/de'

// Stand heute je Vorlage und Vorstoss (docs/methode.md «Stand heute je Vorlage und Vorstoss», ab Regeln
// 0.18.0): die eine Quelle für Wort, Zeichen und Satz auf der Geschäftsseite, der Abstimmung und in der
// Abstimmungsliste. Zustand, Grund und nächster Schritt kommen unverändert aus dem Export, hier wird nichts
// hergeleitet. Wer dafür und wer dagegen war, steht in rejectedBy/acceptedBy oder in den amtlichen Beschlüssen
// (Klassen aus source.rules.stand). Reine Helfer ohne React, geprüft in scripts/stand.test.mjs. Nicht zu
// verwechseln mit dem Datenstand in der Kapsel (lib/standPoint.ts, lib/standUpdate.ts).

type Council = 'NR' | 'SR'
export type StandSign = 'ok' | 'open' | 'no' | 'end'

// Erlaubte Gründe je Zustand. Unbekanntes (neuere Exporte) zeigt die Seite nicht, statt es falsch zu benennen
export const STAND_REASONS = {
  decided: ['finalAccepted', 'oneCouncil', 'agreed'],
  agreed: ['agreed'],
  open: ['acceptedOnce', 'amended', 'rejectedOnce', 'difference', 'conciliation', 'awaitingFinalVote', 'finalVoteOnce', 'followUp', 'followUpDisputed', 'noFollowUpOnce'],
  mandate: ['accepted'],
  closed: ['writtenOff', 'settled'],
  failed: ['finalRejected', 'rejected', 'conciliationRejected', 'writtenOff', 'noFollowUp'],
  recommendation: ['finalAccepted'],
} as const satisfies Record<StandEntry['state'], readonly StandEntry['reason'][]>
export const STAND_NEXT = ['NR', 'SR', 'finalVote', 'conciliation', 'committee'] as const

const SIGN: Record<StandEntry['state'], StandSign> = { decided: 'ok', agreed: 'ok', mandate: 'ok', recommendation: 'ok', open: 'open', failed: 'no', closed: 'end' }
export const standSign = (e: Pick<StandEntry, 'state'>): StandSign => SIGN[e.state]

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x)

function isEntry(x: unknown): x is StandEntry {
  if (!isObject(x) || typeof x.state !== 'string' || !Object.hasOwn(STAND_REASONS, x.state)) return false
  if (!(STAND_REASONS[x.state as StandEntry['state']] as readonly unknown[]).includes(x.reason)) return false
  return x.state === 'open' ? (STAND_NEXT as readonly unknown[]).includes(x.next) : x.next == null
}

// Einträge eines Geschäfts; leer ohne Feld (Exporte vor Regeln 0.18.0)
export const standEntries = (raw: unknown): StandEntry[] => (Array.isArray(raw) ? raw.filter(isEntry) : [])

// stand-<sessionId>.json; null, wenn es keine solche Datei ist
export function standFileOf(raw: unknown): StandFile | null {
  return isObject(raw) && raw.kind === 'stand' && isObject(raw.businesses) ? (raw as unknown as StandFile) : null
}

// Eintrag zu einer Vorlage oder Abstimmung: über die Nummer; ohne Nummer nur, wenn es genau einen Eintrag gibt
export function standOf(entries: readonly StandEntry[], number: string | number | null | undefined): StandEntry | null {
  if (number == null || number === '') return entries.length === 1 ? entries[0] : null
  return entries.find((e) => e.number != null && String(e.number) === String(number)) ?? null
}

// ---------- Wer war dafür, wer dagegen ----------

export interface Sides {
  against: Council[] // NR vor SR
  inFavour: Council[]
  partial?: true // Motion nur in Teilen angenommen
}
// Amtlicher Name (de) des Beschlusses zu einer Teilannahme: source.rules.stand führt ihn ohne eigene Klasse unter accept
const PARTIAL = 'Annahme (teilweise)'
const NO = new Set(['reject', 'no_follow_up', 'conciliation_no', 'final_no'])
const YES = new Set(['accept', 'definitive', 'follow_up', 'difference', 'insist', 'conciliation', 'final_yes', 'agree'])
const NONE: Sides = { against: [], inFavour: [] }

// Klasse je Schlüssel der amtlichen Beschlüsse aus source.rules.stand; null ohne Regeln
export function standClasses(rules: unknown): Map<string, string> | null {
  const dc = isObject(rules) && isObject(rules.stand) ? rules.stand.decision_classes : null
  if (!isObject(dc)) return null
  const map = new Map<string, string>()
  for (const [cls, keys] of Object.entries(dc)) if (Array.isArray(keys)) for (const k of keys) map.set(String(k), cls)
  return map.size ? map : null
}

// Letzter eingeordneter Beschluss je Rat. Zustimmung zur Ablehnung des anderen Rats ist eine Ablehnung. Freitextbeschlüsse
// zählen nicht: Entschied ein Rat nur so, fehlt er
export function sidesOfDraft(e: StandEntry, draft: Pick<BusinessDraft, 'decisions'> | null | undefined, classes: Map<string, string> | null): Sides {
  const sides = lastDecisions(e, draft, classes)
  return draft?.decisions.some((x) => x.name?.de?.trim() === PARTIAL) ? { ...sides, partial: true } : sides
}

function lastDecisions(e: StandEntry, draft: Pick<BusinessDraft, 'decisions'> | null | undefined, classes: Map<string, string> | null): Sides {
  if (e.rejectedBy || e.acceptedBy) return { against: e.rejectedBy ?? [], inFavour: e.acceptedBy ?? [] }
  if (!draft || !classes) return NONE
  const last: Partial<Record<Council, string>> = {}
  for (const x of draft.decisions) {
    const cls = x.key ? classes.get(x.key) : undefined
    if (!cls || (x.council !== 'NR' && x.council !== 'SR') || !(NO.has(cls) || YES.has(cls))) continue
    const before = last[x.council === 'NR' ? 'SR' : 'NR']
    last[x.council] = cls === 'agree' && before && NO.has(before) ? before : cls
  }
  const councils = (['NR', 'SR'] as const).filter((c) => last[c])
  // Hier geht es nur um den Antrag der Einigungskonferenz, nicht um frühere Beschlüsse
  if (e.reason === 'conciliationRejected') return { against: councils.filter((c) => last[c] === 'conciliation_no'), inFavour: councils.filter((c) => last[c] === 'conciliation') }
  return { against: councils.filter((c) => NO.has(last[c]!)), inFavour: councils.filter((c) => YES.has(last[c]!)) }
}

// ---------- Wort und Satz ----------

// long: «Vom Parlament beschlossen», wo das Wort allein steht. Der Beschluss eines einzigen Rats ist keiner des Parlaments
export const standWord = (e: Pick<StandEntry, 'state' | 'reason'>, m: Messages, long = false): string =>
  long && e.state === 'decided' && e.reason !== 'oneCouncil' ? m.standNow.decidedLong : m.standNow.word[e.state]

// Wer ist am Zug
function nextSentence(e: StandEntry, m: Messages, sides: Sides): string {
  const t = m.standNow
  if (e.next === 'finalVote') return t.nextFinalVote
  if (e.next === 'conciliation') return t.nextConciliation
  if (e.next === 'committee') return t.nextCommittee
  if (e.next !== 'NR' && e.next !== 'SR') return ''
  return goesBack(e, sides) ? t.nextBack(m.council[e.next]) : t.nextVotes(m.council[e.next])
}
// Der Rat am Zug hat schon einmal beschlossen: bei diesen Gründen immer, sonst laut den amtlichen Beschlüssen
const goesBack = (e: StandEntry, s: Sides) => e.reason === 'difference' || e.reason === 'amended' || e.reason === 'followUpDisputed' || [...s.against, ...s.inFavour].some((c) => c === e.next)

// Ablehnung in Worten: beide Räte, einer gegen den anderen, einer allein, oder ohne Angabe
function noSentence(s: Sides, m: Messages, t: { both: string; one: (against: string, inFavour: string) => string; unknown: string }): string {
  if (s.against.length > 1) return t.both
  if (!s.against.length) return t.unknown
  return t.one(m.council[s.against[0]], s.inFavour.length ? m.council[s.inFavour[0]] : '')
}

// type: type.code des Geschäfts (Motion und Postulat geben verschiedene Aufträge)
export function standSentence(e: StandEntry, m: Messages, sides: Sides = NONE, type?: string | null): string {
  const t = m.standNow
  switch (e.state) {
    case 'decided':
      return e.reason === 'finalAccepted' ? t.finalAccepted : e.reason === 'oneCouncil' ? t.oneCouncil : t.agreed
    case 'agreed':
      return t.agreed
    case 'mandate':
      return type === 'MOTION' ? (sides.partial ? t.mandate.motionPartly : t.mandate.motion) : type === 'POSTULAT' ? t.mandate.postulate : t.mandate.other
    case 'closed':
      return e.reason === 'writtenOff' ? t.mandateWrittenOff : t.mandateSettled
    case 'recommendation':
      return t.recommendation
    case 'failed':
      if (e.reason === 'finalRejected') return noSentence(sides, m, t.finalRejected)
      if (e.reason === 'noFollowUp') return noSentence(sides, m, t.noFollowUp)
      if (e.reason === 'conciliationRejected') return noSentence(sides, m, t.conciliationRejected)
      return e.reason === 'writtenOff' ? t.writtenOff : noSentence(sides, m, t.rejected)
    case 'open': {
      // Bei einem Nein sagt der Satz auch, wer es sprach: beim ersten der andere Rat als der am Zug. Beschloss der Rat am
      // Zug schon früher, steht auch, wer dafür war
      const next = e.next === 'NR' || e.next === 'SR' ? e.next : null
      const other: Council = next === 'NR' ? 'SR' : 'NR'
      let first = ''
      if (next && e.reason === 'rejectedOnce') first = t.rejected.one(m.council[other], sides.inFavour.includes(next) ? m.council[next] : '')
      else if (next && e.reason === 'acceptedOnce' && sides.against.includes(next)) first = t.rejected.one(m.council[next], m.council[other])
      else if (next && e.reason === 'noFollowUpOnce') first = t.noFollowUp.one(m.council[other], '')
      else if (e.reason === 'followUpDisputed') first = t.followUpDisputed
      return [first, nextSentence(e, m, sides)].filter(Boolean).join(' ')
    }
  }
}

// Worum es im Abschnitt der Abstimmung geht: Vorlage, Vorstoss oder (Petition, Standesinitiative und Übriges) Geschäft
const PROPOSALS = ['MOTION', 'POSTULAT', 'PARLAMENTARISCHEINIT']
export const standSubject = (e: Pick<StandEntry, 'number'>, type?: string | null): 'draft' | 'proposal' | 'business' =>
  e.number ? 'draft' : type && PROPOSALS.includes(type) ? 'proposal' : 'business'

// Amtlicher Status neben dem Auftrag an den Bundesrat, wenn er mehr sagt als dieser; sonst leer
export const mandateStatus = (e: Pick<StandEntry, 'state'>, status: Partial<Record<Lang, string | null>> | null | undefined, lang: Lang): string =>
  e.state === 'mandate' && status?.de?.trim() !== 'Überwiesen an den Bundesrat' ? (status?.[lang] ?? '').trim() : ''

// Zeile der Abstimmungsliste nach «Heute:», klein geschrieben und ohne Punkt
export function standLine(e: StandEntry, m: Messages, sides: Sides = NONE): string {
  const t = m.standNow.line
  if (e.state === 'open') {
    if (e.next === 'finalVote') return t.finalVote
    if (e.next === 'conciliation') return t.conciliation
    if (e.next === 'committee') return t.committee
    const c = m.council[e.next as Council]
    return goesBack(e, sides) ? t.back(c) : t.to(c)
  }
  if (e.reason === 'finalRejected') {
    const [no, yes] = [e.rejectedBy ?? [], e.acceptedBy ?? []]
    if (no.length > 1) return t.failedBoth
    if (no.length && yes.length) return t.failedSplit(m.council[no[0]], m.council[yes[0]])
  }
  if (e.state === 'failed' && e.reason === 'noFollowUp') return t.noFollowUp
  return e.state === 'decided' && e.reason === 'oneCouncil' ? t.oneCouncil : t.word[e.state]
}

// ---------- Kopfkarte des Geschäfts ----------

export type DraftStand = StandEntry['state'] | 'none' | 'unclear' // none: kein Beschluss der Räte; unclear: ohne Eintrag

export type StandHeadline =
  | { kind: 'one'; entry: StandEntry }
  | { kind: 'many'; drafts: DraftStand[] } // jede Vorlage, nach Nummer

const numbered = (drafts: readonly BusinessDraft[] | undefined) => (drafts ?? []).filter((d) => d.number)
// Mehrere Vorlagen: Jede Karte trägt Zeichen und Satz, was immer die Kopfkarte nennt
export const standOnCards = (drafts: readonly BusinessDraft[] | undefined): boolean => numbered(drafts).length > 1

// Mehrere Vorlagen (Nummer ab 1; das Paket mit Nummer 0 ist keine): alle zählen, auch ohne Eintrag. Sonst ein Eintrag
export function standHeadline(entries: readonly StandEntry[], drafts: readonly BusinessDraft[] | undefined): StandHeadline | null {
  if (!entries.length) return null
  // Volksinitiative: Die Empfehlung zählt, nicht die verworfenen Gegenentwürfe daneben (25.081). Ein beschlossener
  // Gegenentwurf gehört dagegen in die Zählung
  const advice = entries.find((e) => e.state === 'recommendation')
  if (advice && !entries.some((e) => e.state === 'decided' || e.state === 'agreed' || e.state === 'open')) return { kind: 'one', entry: advice }
  const list = numbered(drafts).sort((a, b) => a.number! - b.number!)
  if (list.length > 1 && list.some((d) => standOf(entries, d.number)))
    return { kind: 'many', drafts: list.map((d) => standOf(entries, d.number)?.state ?? (d.decisions.length ? 'unclear' : 'none')) }
  const entry = (list.length === 1 ? standOf(entries, list[0].number) : null) ?? standOf(entries, null)
  return entry && { kind: 'one', entry }
}

const REST = ['agreed', 'open', 'recommendation', 'mandate', 'closed', 'failed', 'none', 'unclear'] as const

// «1 von 4 Vorlagen beschlossen» und ein Satz mit den übrigen Anzahlen (leer, wenn alle beschlossen sind)
export function standCounts(drafts: readonly DraftStand[], m: Messages): { title: string; rest: string } {
  const t = m.standNow
  const count = (s: DraftStand) => drafts.filter((d) => d === s).length
  // «Noch keine» nur, wenn sicher noch etwas aussteht
  const pending = drafts.some((d) => d === 'open' || d === 'agreed')
  const parts = REST.flatMap((s) => (count(s) ? [t.rest[s](count(s))] : []))
  const text = new Intl.ListFormat(m.locale, { type: 'conjunction' }).format(parts)
  return { title: t.count(count('decided'), drafts.length, pending), rest: text && `${text.charAt(0).toUpperCase()}${text.slice(1)}.` }
}
