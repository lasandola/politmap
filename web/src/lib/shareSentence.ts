import type { CouncilKey, Group, GroupCode, Lang, MajoritySide, Patterns, SessionBoth, SessionBothFinal } from '../data/types'
import { type Messages, formatFetched, pct } from '../i18n'
import { type DeckTextReport, deckPlan, slideNames, slideText } from './deckText'
import { majorityName } from './majorityName'
import { councilMajority, finalOutcomes, sessionWeek } from './sessionView'

// «Satz kopieren» im Teilen-Menü (M2.2): je Abschnitt ein Satz aus denselben Zahlen, die der Abschnitt
// zeigt, dazu Klammer mit Kontext und Datenstand und die Quellenzeile. Reine Funktionen (Probe
// scripts/shareSentence.test.mjs). Regeln: Anteile nur, wo der Export sie liefert (share null unter der
// Mindestzahl, M5), Fraktionen in der Folge des Exports, keine Siegersprache, amtliche Titel unverändert.
// Kein Sprachmodell: die Sätze setzen nur Vorlagen aus den Katalogen mit Zahlen zusammen.

// Lizenz der Auswertungen (Seite Über uns); als Parameter, damit die Kataloge keine Versionsnummer tragen
export const LICENSE = 'CC BY 4.0'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const share = (s: number | null | undefined, m: Messages): string | null => (typeof s === 'number' ? pct(s, m) : null)
// Amtlicher Titel in Anführungszeichen der Sprache; trägt er selbst schon welche, unverändert ohne weitere
const quote = (title: string, m: Messages): string => (/[«»]/.test(title) ? title : m.shareMenu.quoted(title))

// Zitat mit Klammer und Quellenzeile. stand: Satz der Kapsel ohne Zustand, immer mit Jahr («Stand
// 18. Dezember 2026, 09:38 Uhr»); source: Name der Quelle aus dem Export und jüngste Abrufzeit (ISO) wie
// in der Fusszeile, mit «keine amtliche Publikation» (Pflichtangaben, layout/Footer.tsx); url: Adresse mit Anker
export interface Citation {
  quote: string
  source: string
}

export function citation(
  sentence: string,
  ctx: { councils: string; period: string; provisional: boolean; stand: string | null; source: { name: string; downloadedAt: string } | null; url: string; host: string },
  m: Messages,
): Citation {
  const status = ctx.provisional ? m.status.dataProvisional : m.status.dataFinal
  return {
    quote: m.shareMenu.cite(sentence, ctx.councils, ctx.period, status, ctx.stand),
    source: m.shareMenu.citeSource(ctx.host, ctx.source?.name ?? null, ctx.source ? formatFetched(ctx.source.downloadedAt) : null, LICENSE, ctx.url),
  }
}

// Ganzer Text in der Zwischenablage
export function citationText(c: Citation): string {
  return `${c.quote} ${c.source}`
}

// Ausgang eines Erlasses über die Räte mit Schlussabstimmung
export type FinalClass = 'accepted' | 'rejectedNr' | 'rejectedSr' | 'rejectedBoth' | 'tie'
export function finalClass(f: Pick<SessionBothFinal, 'votes'>): FinalClass | null {
  const o = finalOutcomes(f)
  if (!o.length) return null
  if (o.some((x) => x.outcome === 'undetermined')) return 'tie'
  const rejected = o.filter((x) => x.outcome === 'rejected').map((x) => x.council)
  if (!rejected.length) return 'accepted'
  if (rejected.length > 1) return 'rejectedBoth'
  return rejected[0] === 'nr' ? 'rejectedNr' : 'rejectedSr'
}

// «Was das Parlament beschlossen hat»: Anzahl Erlasse und ihr Ausgang je Rat. Ohne Erlass kein Satz.
export function finalsSentence(finals: readonly Pick<SessionBothFinal, 'votes'>[], m: Messages): string | null {
  const c = { accepted: 0, rejectedNr: 0, rejectedSr: 0, rejectedBoth: 0, tie: 0 }
  let n = 0
  for (const f of finals) {
    const k = finalClass(f)
    if (!k) continue
    c[k]++
    n++
  }
  if (!n) return null
  return m.shareMenu.s.finals(n, c.accepted, c.rejectedNr, c.rejectedSr, c.rejectedBoth, c.tie)
}

// «Die Session in drei Aussagen»: Beschlossen (laufend und ohne Schlussabstimmung: Stand der Session),
// am meisten abgestimmt, häufigste Mehrheit, je wie die Karten
export function statsSentence(
  session: Pick<SessionBoth, 'status' | 'start' | 'end' | 'finalsSummary' | 'councils'>,
  councils: readonly CouncilKey[],
  opts: { fetchedDay: string | null; sittingDays: Partial<Record<CouncilKey, number>>; title: (t: NonNullable<SessionBoth['councils']['nr']>['topBusiness']) => string; lang: Lang },
  m: Messages,
): string {
  const s = m.shareMenu.s
  const out: string[] = []
  const { entries, opposed } = session.finalsSummary
  if (session.status === 'provisional' && entries === 0 && opts.fetchedDay) {
    const { week, weeks } = sessionWeek(session.start, session.end, opts.fetchedDay)
    const shown = councils.filter((c) => session.councils[c]?.totals)
    const parts = shown.map((c, i) => (i === 0 ? m.sessionPage.stateFirst : m.sessionPage.stateNext)[COUNCIL[c]](session.councils[c]!.totals.votes, opts.sittingDays[c] ?? null))
    out.push(parts.length ? s.statsState(week, weeks, parts.join(', ')) : m.sessionPage.stateWeek(week, weeks))
  } else out.push(entries > 0 ? s.statsFinals(entries, opposed) : s.statsNoFinals)
  const most = councils.flatMap((c) => {
    const t = session.councils[c]?.topBusiness
    return t && t.counted > 0 ? [s.statsMostIn[COUNCIL[c]](t.counted, quote(opts.title(t), m))] : []
  })
  if (most.length) out.push(s.statsMost(most.join(m.punct.semicolon)))
  const maj = councils.flatMap((c) => {
    const x = session.councils[c]
    const top = x ? councilMajority(x) : null
    if (!x || !top) return []
    const names = majorityName(x.groups, top.majority, opts.lang, m, true) + (top.tied > 0 ? `, ${m.sessionPage.majTied(top.tied)}` : '')
    return [s.statsMajIn[COUNCIL[c]](names, top.count, top.counted)]
  })
  if (maj.length) out.push(s.statsMaj(maj.join(m.punct.semicolon)))
  return out.join('. ')
}

// Muster der Ratsseite: Satz der ersten Folie (lib/deckText.ts) mit Anzahl und, ab der Mindestzahl, Anteil
export function patternSentence(report: DeckTextReport, patterns: Patterns | null, lang: Lang, m: Messages): string | null {
  if (report.totals.counted <= 0) return null
  const first = deckPlan(report, patterns)[0]
  if (!first) return null
  const k = patterns?.items.length ?? 0
  if (first.kind === 'pattern' && (first.role === 'first' || first.role === 'tiedFirst')) {
    const tied = first.role === 'tiedFirst' ? m.sessionPage.majTied(first.tied ?? 1) : null
    return m.shareMenu.s.pattern(slideNames(first, report.groups, lang, m), first.item.count, report.totals.counted, share(first.item.share, m), tied)
  }
  // Übrige Fälle (z. B. eine Zusammensetzung ausserhalb der Muster gleich oft): Satz der Folie, nur Anzahlen
  return slideText(first, report, k, lang, m).replace(/\.\s*$/, '')
}

// Muster je Rat der Legislatur beider Räte: je Rat die häufigste Mehrheit (erstes Muster, wie die Karte im Kopf)
export interface LegHub {
  council: 'NR' | 'SR'
  groups: readonly Pick<Group, 'code' | 'abbr'>[]
  items: readonly { majority: GroupCode[]; count: number; share: number | null }[]
  counted: number
}

export function legPatternSentence(hubs: readonly LegHub[], lang: Lang, m: Messages): string | null {
  const parts = hubs.flatMap((h) => {
    const it = h.items[0]
    if (!it || !h.counted) return []
    const tiedN = h.items.slice(1).filter((x) => x.count === it.count).length
    const tied = tiedN ? m.sessionPage.majTied(tiedN) : null
    return [m.shareMenu.s.legPatternIn[h.council](majorityName(h.groups, it.majority, lang, m, true), it.count, h.counted, share(it.share, m), tied)]
  })
  return parts.length ? m.shareMenu.s.legPattern(parts.join(m.punct.semicolon)) : null
}

// Startseite «Welche Seite war öfter bei der Mehrheit?»: je Rat die drei Anzahlen, Anteile nur ab der Mindestzahl
export function sidesSentence(
  cards: readonly { council: 'NR' | 'SR'; since: string; side: MajoritySide }[],
  names: (codes: GroupCode[]) => string,
  m: Messages,
): string | null {
  const s = m.shareMenu.s
  const parts = cards.map(({ council, since, side }) =>
    s.sidesIn[council](
      since,
      side.counted,
      names(side.left.groups),
      side.left.count,
      share(side.left.share, m),
      names(side.right.groups),
      side.right.count,
      share(side.right.share, m),
      side.even.count,
      share(side.even.share, m),
    ),
  )
  return parts.length ? parts.join('. ') : null
}

// Abstimmung «Wer mit wem?»: amtlicher Titel, Art, Ergebnissatz des Kopfs, Einordnung
export function voteSentence(title: string, label: string, headline: string, kind: string | null, m: Messages): string {
  return m.shareMenu.s.vote(quote(title, m), label, headline, kind)
}

