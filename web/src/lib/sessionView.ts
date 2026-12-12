import type { BothVoteResult, CouncilKey, GroupCode, Position, SessionBoth, SessionBothCouncil, SessionBothFinal } from '../data/types'
import { headlineItems } from './deck.ts'

// Session beider Räte (Tafel IASession, 11.12.2026): reine Helfer für die Darstellung, ohne React,
// damit scripts/sessionView.test.mjs sie prüfen kann. Gezählt wird nichts Neues: Anzahlen, Muster
// und Ergebnisse kommen aus session-<id>.json. Sortiert wird nur für die Anzeige (Beschlüsse
// knappste zuerst, Themen nach Anzahl), die Fraktionen bleiben in der Folge des Exports.

const COUNCILS: readonly CouncilKey[] = ['nr', 'sr'] // NR vor SR

type FinalVote = NonNullable<SessionBothFinal['votes'][CouncilKey]>[number]

// Seite einer Schlussabstimmung aus den Positionen der Fraktionen. Mehrheit: Position wie das
// Ergebnis (Ja bei angenommen, Nein bei abgelehnt); opposite: die Gegenposition (bei angenommen
// «dagegen»); split und abstain einzeln. Fraktionen ohne Eintrag erscheinen in keiner Liste.
// Bei Stimmengleichheit (undetermined) gibt es keine Mehrheit und keine Gegenseite.
export interface FinalSide {
  outcome: BothVoteResult['outcome']
  yes: number
  no: number
  majority: GroupCode[]
  opposite: GroupCode[]
  split: GroupCode[]
  abstain: GroupCode[]
}

export function finalSide(v: Pick<FinalVote, 'result' | 'groups'>, groups: readonly { code: GroupCode }[]): FinalSide {
  const { outcome, yes, no } = v.result
  const win: Position | null = outcome === 'accepted' ? 'yes' : outcome === 'rejected' ? 'no' : null
  const lose: Position | null = win === 'yes' ? 'no' : win === 'no' ? 'yes' : null
  // Folge der Fraktionen des Rats (beim Laden in Darstellungsfolge gebracht), unbekannte dahinter
  const known = new Set(groups.map((g) => g.code))
  const codes = [...groups.map((g) => g.code), ...v.groups.map((g) => g.group).filter((c) => !known.has(c))]
  const position = new Map(v.groups.map((g) => [g.group, g.position]))
  const pick = (p: Position | null) => (p == null ? [] : codes.filter((c) => position.get(c) === p))
  return { outcome, yes, no, majority: pick(win), opposite: pick(lose), split: pick('split'), abstain: pick('abstain') }
}

// Massgeblich ist pro Rat die letzte Schlussabstimmung des Paars (docs/methode.md)
export function decisiveVote(f: Pick<SessionBothFinal, 'votes'>, c: CouncilKey): FinalVote | null {
  return f.votes[c]?.at(-1) ?? null
}

// Ja-Anteil an Ja und Nein, nur für die Reihenfolge der Karten
function yesShare(v: FinalVote): number {
  const { yes, no } = v.result
  return yes + no > 0 ? yes / (yes + no) : 1
}

const natural = (a: string | null, b: string | null) => (a ?? '').localeCompare(b ?? '', 'de', { numeric: true })

// Beschlüsse für die Anzeige: knappste zuerst (kleinster Ja-Anteil über die Räte), dann nach
// Geschäftsnummer und Erlassnummer natürlich sortiert. Der Export bleibt unverändert.
export function finalsForDisplay(finals: readonly SessionBothFinal[]): SessionBothFinal[] {
  const key = (f: SessionBothFinal) => Math.min(...COUNCILS.flatMap((c) => (decisiveVote(f, c) ? [yesShare(decisiveVote(f, c)!)] : [1])))
  return finals
    .map((f) => ({ f, k: key(f) }))
    .sort((a, b) => a.k - b.k || natural(a.f.number, b.f.number) || a.f.businessId - b.f.businessId || natural(a.f.draft?.number ?? null, b.f.draft?.number ?? null))
    .map(({ f }) => f)
}

// Ergebnis pro Rat für den Fuss einer Karte, NR vor SR; Räte ohne Schlussabstimmung fehlen
export function finalOutcomes(f: Pick<SessionBothFinal, 'votes'>): { council: CouncilKey; outcome: BothVoteResult['outcome'] }[] {
  return COUNCILS.flatMap((c) => {
    const v = decisiveVote(f, c)
    return v ? [{ council: c, outcome: v.result.outcome }] : []
  })
}

// Häufigste Mehrheit eines Rats aus headline und patterns des Berichts. tied: Zahl der übrigen
// gleichauf liegenden Muster; among: eine Zusammensetzung ausserhalb der Muster kam mindestens so
// oft vor (dann nicht «am häufigsten» ohne Zusatz). null: keine gezählte Abstimmung in einem Muster.
export interface CouncilMajority {
  majority: GroupCode[]
  count: number
  counted: number
  tied: number
  among: boolean
}

export function councilMajority(c: Pick<SessionBothCouncil, 'headline' | 'patterns' | 'totals'>): CouncilMajority | null {
  const items = c.patterns?.items ?? []
  const head = headlineItems(c.headline, items)
  const first = head[0]
  if (!first || !c.totals.counted) return null
  return {
    majority: first.majority,
    count: first.count,
    counted: c.totals.counted,
    tied: head.length - 1,
    among: (c.patterns?.other.maxCount ?? 0) >= first.count,
  }
}

// Häufigste Themen: Felder mit mindestens einem Geschäft, nach Anzahl absteigend, bei
// Gleichstand nach Bezeichnung in der Sprache der Seite
export function topTopics<T extends { businesses: number }>(fields: readonly T[], label: (f: T) => string, locale: string, n: number): T[] {
  const coll = new Intl.Collator(locale)
  return fields
    .filter((f) => f.businesses > 0)
    .sort((a, b) => b.businesses - a.businesses || coll.compare(label(a), label(b)))
    .slice(0, n)
}

// Räte mit Bericht in der Session, NR vor SR
export function sessionCouncils(s: Pick<SessionBoth, 'councils'>): CouncilKey[] {
  return COUNCILS.filter((c) => s.councils[c] != null)
}

// «Stand der Session» (laufende Session ohne Schlussabstimmung): Kalenderwochen ab dem ersten
// Sessionstag. weeks = ceil((end − start + 1 Tag) / 7); week = Woche des Abruftags (Zürcher Tag,
// 'YYYY-MM-DD'), auf 1..weeks begrenzt. Reine Tagesrechnung in UTC, ohne Zeitzone.
export function sessionWeek(start: string, end: string, day: string): { week: number; weeks: number } {
  const ms = (d: string) => Date.parse(`${d}T00:00:00Z`)
  const DAY = 86_400_000
  const weeks = Math.max(1, Math.ceil((Math.round((ms(end) - ms(start)) / DAY) + 1) / 7))
  const raw = Math.floor(Math.round((ms(day) - ms(start)) / DAY) / 7) + 1
  return { week: Math.min(weeks, Math.max(1, raw)), weeks }
}

// Legislatur beider Räte (/de/leg52/, Tafel StandLegislaturBeide, 12.12.2026): Zeile einer Session in
// «Was das Parlament beschlossen hat». Mit Erlassen: Anzahl und davon mit Gegenstimmen. Ohne Erlass:
// läuft die Session noch (vorläufig), folgen die Schlussabstimmungen am letzten Tag (ausser bei
// Sondersessionen, finalsAtEnd = false); sonst gab es keine Schlussabstimmung.
export type LegSessionLine =
  | { kind: 'finals'; entries: number; opposed: number }
  | { kind: 'running'; end: string; finalsAtEnd: boolean }
  | { kind: 'none' }

export function legSessionLine(
  s: { status: string; end: string; sessionType: string | null; finals: { entries: number; opposed: number } },
  specialType: string,
): LegSessionLine {
  if (s.finals.entries > 0) return { kind: 'finals', entries: s.finals.entries, opposed: s.finals.opposed }
  if (s.status === 'provisional') return { kind: 'running', end: s.end, finalsAtEnd: s.sessionType !== specialType }
  return { kind: 'none' }
}

// Stand der Sessionen im Datenstatus: Anzahl, und ob die letzte noch läuft (vorläufig)
export function legSessionsState(sessions: readonly { status: string }[]): { count: number; running: boolean } {
  return { count: sessions.length, running: sessions.at(-1)?.status === 'provisional' }
}
