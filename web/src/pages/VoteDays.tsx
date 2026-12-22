import { type Dispatch, type ReactNode, type SetStateAction } from 'react'
import type { Group, Lang, SessionReport, StandFile, VoteSummary } from '../data/types'
import { pick, useI18n } from '../i18n'
import type { Messages } from '../i18n/de'
import { Link } from '../layout/Link'
import { Chevron, RdAccordion } from '../layout/RdParts'
import { voteMajorityName } from '../lib/majorityName'
import { isBusinessKey } from '../lib/keyVote'
import { type CouncilSlug, votePath } from '../lib/route'
import { markParts, markRanges } from '../lib/search'
import { businessRef, patternOfVote } from '../lib/votes'
import { standEntries } from '../lib/compat'
import { sidesOfDraft, standClasses, standOf } from '../lib/stand'
import { StandToday } from '../viz/StandNow'
import { MajorityPattern } from '../viz/MajorityPattern'
import { usePatternText } from '../lib/usePatternText'
import { localSubject } from '../i18n/subjects'
import { shownSubject, yesMeaning, yesMeansOf } from '../lib/voteText'
import { useKept } from '../lib/keep'

// Nur Anzeige, keine Kennzahl: wie viel eine Liste zeigt, bevor ein Knopf den Rest öffnet
const ROWS = 4 // Abstimmungen eines grossen Geschäfts vor «Alle n weiteren Abstimmungen zu …»
const BLOCK_ROWS = 8 // Zeilen eines Blocks (Schlussabstimmungen, Vorstösse, Weitere) vor «n weitere zeigen»
const MAIN_SHARE = 0.5 // ein Geschäft mit mehr als diesem Anteil (aber nicht allen) Abstimmungen heisst im Tageskopf «Vor allem …»
const MIX_TOP = 2 // Mehrheiten, die der Tageskopf einzeln nennt; der Rest als «n andere»

interface Props {
  report: SessionReport
  council: CouncilSlug
  scope: string // Session der Abstimmungen (Ziel der Zeilen)
  stand: StandFile | null // Stand heute der Geschäfte dieser Session; null in älteren Exporten
  votes: VoteSummary[] // gefiltert, in Zeitfolge
  newestFirst?: boolean // Tage und Abstimmungen absteigend
  // Frühere Darstellung (Gruppen nach Geschäft zum Aufklappen): von der Legislaturliste noch übergeben, hier ohne Wirkung
  groups?: Group[]
  positions?: Map<string, { i: number; n: number }>
  openRuns?: Record<string, boolean>
  setOpenRuns?: Dispatch<SetStateAction<Record<string, boolean>>>
  runsOpen?: boolean // alle Tage offen und alles ausgeklappt (Suche)
  mark?: string // Eingabe, deren Treffer im Titel markiert werden (Legislaturliste)
  level?: 2 | 3 // Überschrift der Tage
}

type Block =
  | { kind: 'biz'; key: string; items: VoteSummary[] }
  | { kind: 'final' | 'proposal' | 'other'; key: string; items: VoteSummary[] }

// Ein Tag in Blöcke (Tafel AbstimmungslisteNeu): Geschäfte mit mehreren Abstimmungen (ohne Schluss-
// abstimmungen) als eigener Block mit Titel; alle übrigen nach Art zusammen: Schlussabstimmungen,
// Vorstösse, Weitere. Blöcke in der Folge ihrer ersten Abstimmung, darin die Folge der Liste.
function dayBlocks(votes: VoteSummary[]): Block[] {
  const count = new Map<number, number>()
  for (const v of votes) if (v.voteType !== 'final' && v.businessId != null) count.set(v.businessId, (count.get(v.businessId) ?? 0) + 1)
  const blocks = new Map<string, Block>()
  for (const v of votes) {
    const own = v.voteType !== 'final' && v.businessId != null && (count.get(v.businessId) ?? 0) > 1
    const kind = own ? 'biz' : v.voteType === 'final' ? 'final' : v.voteType === 'proposal' ? 'proposal' : 'other'
    const key = own ? `b${v.businessId}` : kind
    const b = blocks.get(key)
    if (b) b.items.push(v)
    else blocks.set(key, { kind, key, items: [v] } as Block)
  }
  return [...blocks.values()]
}

// Abstimmungen nach Sitzungstag: ein Aufklapper pro Tag, der erste offen. Im Kopf Datum, Anzahl und die
// häufigsten Mehrheiten des Tages; darin die Blöcke. Gemeinsam für die Liste einer Session und die
// Abschnitte der Legislaturliste.
export function VoteDays({ report, council, scope, stand, votes, runsOpen = false, mark, level = 2, newestFirst = false }: Props) {
  const { lang, m } = useI18n()
  // Pro Verlaufseintrag gemerkt (lib/keep.ts), je Bericht (die Legislaturliste zeigt mehrere)
  const [open, setOpen] = useKept<Record<string, boolean>>(`days:${report.id}:open`, {})
  const [full, setFull] = useKept<Record<string, boolean>>(`days:${report.id}:full`, {})
  const byDay = report.sittingDays.map((day, i) => ({ day, n: i + 1, votes: votes.filter((v) => v.sittingDay === i + 1) })).filter((d) => d.votes.length > 0)
  const days = newestFirst ? byDay.map((d) => ({ ...d, votes: [...d.votes].reverse() })).reverse() : byDay
  const title = (text: string) =>
    mark
      ? markParts(text, markRanges(text, mark)).map(([s, hit], i) =>
          hit ? (
            <span key={i} className="hit">
              {s}
            </span>
          ) : (
            s
          ),
        )
      : text
  const H = level === 2 ? 'h3' : 'h4'
  const all = runsOpen || !!mark
  const fmt = new Intl.DateTimeFormat(m.locale, { weekday: 'long', day: 'numeric', month: 'long' })
  return (
    <div className="rd-days">
      {days.map(({ day, n, votes }, di) => {
        const key = `${report.id}-${day}`
        const isOpen = open[key] ?? (runsOpen || di === 0)
        const quiet = votes.filter((v) => v.filtered).length
        // «Vor allem …»: ein Geschäft trägt mehr als die Hälfte der Abstimmungen des Tages
        const per = new Map<number, VoteSummary[]>()
        for (const v of votes) if (v.businessId != null) per.set(v.businessId, [...(per.get(v.businessId) ?? []), v])
        const top = [...per.values()].sort((a, b) => b.length - a.length)[0]
        const main = top && votes.length > ROWS && top.length < votes.length && top.length > votes.length * MAIN_SHARE ? m.rd.votes.dayMain(businessRef(top[0].business, lang), top.length) : ''
        const date = fmt.format(new Date(`${day}T12:00:00`))
        return (
          <RdAccordion
            key={key}
            id={`day-${key}`}
            level={level}
            title={date.charAt(0).toUpperCase() + date.slice(1)}
            meta={
              <>
                <span>{m.rd.votes.dayMeta(n, votes.length, quiet)}</span>
                {main && <span className="vl-main">{main}</span>}
              </>
            }
            aside={<DayMix report={report} votes={votes} />}
            asideLabel={mixLabel(report, votes, lang, m)}
            open={isOpen}
            onToggle={() => setOpen((o) => ({ ...o, [key]: !isOpen }))}
          >
            {isOpen &&
              dayBlocks(votes).map((b) => {
                const bKey = `${key}-${b.key}`
                const whole = all || !!full[bKey]
                const more = () => setFull((o) => ({ ...o, [bKey]: true }))
                if (b.kind === 'biz') {
                  const first = b.items[0]
                  const many = new Set(b.items.map((v) => v.draft?.number ?? '')).size > 1
                  // Grosses Geschäft: zuerst die entscheidenden (Eintreten, Gesamt- und Schlussabstimmung), sonst die ersten
                  const cut = !whole && b.items.length > ROWS + 1
                  const keyItems = b.items.filter(isBusinessKey)
                  const shown = cut ? (keyItems.length ? keyItems : b.items).slice(0, ROWS) : b.items
                  const type = pick(first.business.type ?? undefined, lang)
                  return (
                    <section key={b.key} className="vl-block">
                      <H className="vl-block-h">
                        {first.business.number && <span className="vl-num">{first.business.number}</span>} {title(pick(first.business.title, lang).trim())}
                      </H>
                      <p className="vl-block-sub">{m.rd.votes.bizMeta(type, b.items.length)}</p>
                      {cut && keyItems.length > 0 && <p className="vl-key-h">{m.rd.votes.keyHead}</p>}
                      <ul className="vl-rows">
                        {shown.map((v) => (
                          <VoteRow key={v.id} v={v} stand={stand} report={report} council={council} scope={scope} head={subjectOf(v, report, lang, m)} sub={many ? draftOf(v, lang, m) : ''} />
                        ))}
                      </ul>
                      {cut && (
                        <p className="vl-more">
                          <button type="button" className="btn btn-secondary" onClick={more}>
                            {m.rd.votes.bizMore(b.items.length - shown.length, first.business.number ?? businessRef(first.business, lang))}
                            <DownIcon />
                          </button>
                        </p>
                      )}
                    </section>
                  )
                }
                const names = { final: m.rd.votes.blockFinal, proposal: m.rd.votes.blockProposal, other: m.rd.votes.blockOther }
                const helps = { final: m.rd.votes.blockFinalHelp, proposal: m.rd.votes.blockProposalHelp, other: m.rd.votes.blockOtherHelp }
                // Fast Einstimmiges und Gleichstände eingeklappt in einer Zeile, ausser bei Suche oder offen
                const loud = whole ? b.items : b.items.filter((v) => !v.filtered)
                const hushed = whole ? [] : b.items.filter((v) => v.filtered)
                const shown = whole ? loud : loud.slice(0, BLOCK_ROWS)
                const rest = loud.length - shown.length
                // Mehrere Schlussabstimmungen zum selben Geschäft: die Vorlage nennen
                const per = new Map<number | null, number>()
                for (const v of b.items) per.set(v.businessId, (per.get(v.businessId) ?? 0) + 1)
                return (
                  <section key={b.key} className="vl-block">
                    <H className="vl-block-h">
                      {names[b.kind]} <span className="vl-count">{b.items.length}</span>
                    </H>
                    <p className="vl-block-sub">{helps[b.kind]}</p>
                    <ul className="vl-rows">
                      {shown.map((v) => {
                        const ref = v.business.number ?? ''
                        const draft = (per.get(v.businessId) ?? 0) > 1 ? draftOf(v, lang, m) : ''
                        const what = b.kind === 'other' ? subjectOf(v, report, lang, m) : pick(v.business.type ?? undefined, lang)
                        const sub = [ref, draft || what].filter(Boolean).join(' · ')
                        return <VoteRow key={v.id} v={v} stand={stand} report={report} council={council} scope={scope} head={title(pick(v.business.title, lang).trim())} sub={sub} />
                      })}
                    </ul>
                    {hushed.length > 0 && (
                      <button type="button" className="vl-quiet" onClick={more}>
                        <span className="vl-quiet-i" aria-hidden="true">
                          ≈
                        </span>
                        <span className="vl-quiet-t">
                          <strong>{m.rd.votes.quiet(hushed.length)}</strong>
                          <span>{hushed.map((v) => [v.business.number, pick(v.business.title, lang).trim()].filter(Boolean).join(' ')).join(m.punct.semicolon)}</span>
                        </span>
                        <span className="vl-quiet-go">
                          {m.rd.votes.quietShow}
                          <DownIcon />
                        </span>
                      </button>
                    )}
                    {rest > 0 && (
                      <p className="vl-more">
                        <button type="button" className="btn btn-secondary" onClick={more}>
                          {m.rd.votes.blockMore(rest + hushed.length)}
                          <DownIcon />
                        </button>
                      </p>
                    )}
                  </section>
                )
              })}
          </RdAccordion>
        )
      })}
    </div>
  )
}


// Mehrheit einer Abstimmung kurz (Tafel MehrheitLesen, 20.12.2026, lib/majorityName.ts): «Alle ausser …»
// nur, wenn alle übrigen Fraktionen dagegen stimmten; gespaltene, sich enthaltende oder abwesende
// Fraktionen führen zu den Fraktionen der Mehrheit. Ohne Mehrheit leer, alle dabei «Alle Fraktionen».
function voteName(groups: Group[], v: VoteSummary, lang: Lang, m: Messages): string {
  const entries = patternOfVote(groups, v)
  const inMaj = entries.filter((e) => e.side === 'in').map((e) => e.code)
  if (!inMaj.length) return ''
  if (inMaj.length === entries.length) return m.rd.votes.allGroups
  const against = entries.filter((e) => e.side === 'out').map((e) => e.code)
  return voteMajorityName(groups, inMaj, against, lang, m)
}

function DownIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// Gegenstand der Abstimmung im Wortlaut der Quelle, sonst die Art (Gesamtabstimmung, Eintreten …)
function subjectOf(v: VoteSummary, report: SessionReport, lang: Lang, m: Messages): string {
  const s = localSubject(shownSubject(pick(v.subject ?? undefined, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang)
  // Nur ein Klammerzusatz der Quelle («(gilt auch für …)») sagt nicht, worüber abgestimmt wurde
  return s && !s.startsWith('(') ? s : m.voteType[v.voteType]
}

// Vorlage mit amtlichem Titel, wenn das Geschäft an diesem Tag mehrere hat
function draftOf(v: VoteSummary, lang: Lang, m: Messages): string {
  if (!v.draft?.number) return ''
  return m.rd.votes.draftLine(v.draft.number, pick(v.draft.title ?? undefined, lang).trim())
}

// Häufigste Mehrheiten des Tages (gezählte Abstimmungen): die MIX_TOP häufigsten und der Rest
function mixParts(report: SessionReport, votes: VoteSummary[], lang: Lang, m: Messages) {
  const counts = new Map<string, number>()
  for (const v of votes) {
    if (v.filtered) continue
    const name = voteName(report.groups, v, lang, m)
    if (name) counts.set(name, (counts.get(name) ?? 0) + 1)
  }
  const total = [...counts.values()].reduce((a, b) => a + b, 0)
  const top = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, MIX_TOP)
  const rest = total - top.reduce((a, [, c]) => a + c, 0)
  return total ? [...top.map(([name, c], i) => ({ name, c, i })), ...(rest ? [{ name: m.rd.votes.mixRest(rest), c: rest, i: MIX_TOP }] : [])] : []
}

function mixLabel(report: SessionReport, votes: VoteSummary[], lang: Lang, m: Messages): string {
  const parts = mixParts(report, votes, lang, m)
  if (!parts.length) return ''
  return `${m.rd.votes.mixTitle}${m.punct.colon}${parts.map((p) => (p.i < MIX_TOP ? m.rd.votes.mixItem(p.c, p.name) : p.name)).join(', ')}`
}

// Als Balken mit Namen, auch zugeklappt sichtbar; vorgelesen über mixLabel (Beschreibung des Knopfs)
function DayMix({ report, votes }: { report: SessionReport; votes: VoteSummary[] }) {
  const { lang, m } = useI18n()
  const parts = mixParts(report, votes, lang, m)
  if (!parts.length) return null
  return (
    <span className="vl-mix">
      <span className="vl-mix-h">{m.rd.votes.mixTitle}</span>
      <span className="vl-mix-b">
        {parts.map((p) => (
          <span key={p.i} className={`vl-mix-${p.i}`} style={{ flexGrow: p.c }} />
        ))}
      </span>
      <span className="vl-mix-l">
        {parts.map((p) => (
          <span key={p.i}>
            <i className={`vl-mix-${p.i}`} />
            {p.i < MIX_TOP ? (
              <>
                <b>{p.c}</b> {p.name}
              </>
            ) : (
              p.name
            )}
          </span>
        ))}
      </span>
    </span>
  )
}

// Ergebnis als Wort: «Angenommen», «Abgelehnt», «Folge gegeben», «Keine Folge» nur, wenn Ja laut Regeln
// (stories.yes_means_*) eine feste Bedeutung hat. Sonst nur, welche Seite gewann, und darunter, wofür
// Ja stand (Petitionen: Ja heisst oft «keine Folge geben», «angenommen» wäre dort falsch verstanden).
function outcomeOf(v: VoteSummary, report: SessionReport, lang: Lang, m: Messages): { word: string; tone: 'good' | 'bad' | 'side'; yesMeant: string } {
  const r = m.rd.votes
  if (v.result.outcome === 'undetermined') return { word: r.outTie, tone: 'side', yesMeant: '' }
  const yes = v.result.outcome === 'accepted'
  // Qualifiziertes Mehr (Ausgabenbremse): mehr Ja als Nein, aber zu wenig Ja; dann nicht «Nein setzt sich durch»
  const side = () => (yes ? r.outYes : v.result.qualifiedMajority && v.result.yes > v.result.no ? r.outQualified : r.outNo)
  // Wie die Stories (Klammertext), sonst wie die Seite der Abstimmung (ganzer Wortlaut gleich einer Formel)
  const whole = yesMeaning(v.meaningYes, report.source.rules)
  const ym = yesMeansOf(v, report.source.rules) ?? (whole ? { meaning: whole, word: (v.meaningYes?.de ?? '').toLowerCase() } : null)
  if (ym) {
    const good = ym.meaning === 'adopt' ? yes : !yes
    // «Folge geben» (Petitionen, Initiativen): «Folge gegeben» und «Keine Folge» statt angenommen und abgelehnt
    const follow = /folge|suite/.test(ym.word)
    return { word: good ? (follow ? r.outFollowed : r.outAdopted) : follow ? r.outNotFollowed : r.outRejected, tone: good ? 'good' : 'bad', yesMeant: '' }
  }
  // Wortlaut der Quelle; in fr und it nur, wenn er dort nicht bloss deutsch steht (keine Siegersprache)
  const text = pick(v.meaningYes, lang).trim()
  const own = lang === 'de' || (!!text && text !== (v.meaningYes?.de ?? '').trim())
  if (!own) return { word: side(), tone: 'side', yesMeant: '' }
  return { word: side(), tone: 'side', yesMeant: text ? r.yesMeant(text) : '' }
}

function VoteRow({ v, stand, report, council, scope, head, sub }: { v: VoteSummary; stand: StandFile | null; report: SessionReport; council: CouncilSlug; scope: string; head: ReactNode; sub: string }) {
  const { lang, m } = useI18n()
  const patternText = usePatternText()
  const entries = patternOfVote(report.groups, v)
  const out = outcomeOf(v, report, lang, m)
  const note = v.filtered ? (v.filterReason === 'tie' ? m.rd.votes.noteTie : m.rd.votes.noteNear) : voteName(report.groups, v, lang, m)
  const total = v.result.yes + v.result.no
  // Stand heute nur bei Gesamt- und Schlussabstimmungen und Vorstössen
  const today = isBusinessKey(v) && v.businessId != null ? standOf(standEntries(stand?.businesses[String(v.businessId)]?.stand), v.draft?.number) : null
  // Beschlüsse nach dem Abruf dieses Berichts fehlen hier: Dann steht «geht an» statt «geht zurück an»
  const draft = today && report.businesses[String(v.businessId)]?.drafts?.find((d) => d.number === today.number)
  const share = total ? (v.result.yes / total) * 100 : 0
  return (
    <li>
      {/* Das Muster wächst beim Wechsel zur Karte im Kopf der Abstimmung */}
      <Link className="vl-row" href={votePath(lang, council, scope, v.id)} share={(a) => a.querySelector('.pattern')}>
        <span className={`vl-out is-${out.tone}`}>
          {out.tone === 'good' && <OkIcon />}
          {out.tone === 'bad' && <NoIcon />}
          {out.word}
        </span>
        <span className="vl-what">
          <strong>{head}</strong>
          {(sub || out.yesMeant) && <span className="vl-sub">{[sub, out.yesMeant].filter(Boolean).join(' · ')}</span>}
          <span className="vl-maj">
            {/* Sichtbar die Mehrheit kurz; vorgelesen das ganze Muster samt Minderheit und gespaltenen Fraktionen */}
            {note && <span aria-hidden={!v.filtered && entries.length > 0 ? true : undefined}>{note}</span>}
            {!v.filtered && entries.length > 0 && <span className="visually-hidden">{patternText(entries, report.groups)}</span>}
            <span className="vl-time"> · {v.start.slice(11, 16)}</span>
          </span>
          {today && <StandToday entry={today} sides={sidesOfDraft(today, draft, standClasses(report.source.rules))} />}
        </span>
        <span className="vl-pat">{entries.length > 0 && <MajorityPattern entries={entries} groups={report.groups} size="row" decorative />}</span>
        <span className="vl-yn">
          <span className="vl-yn-t" aria-hidden="true">
            <b>{v.result.yes}</b> {m.rd.votes.yesWord} · <b>{v.result.no}</b> {m.rd.votes.noWord}
          </span>
          <span className="visually-hidden">{m.sessionPage.resultSpoken(v.result.yes, v.result.no)}</span>
          <span className="vl-yn-b" aria-hidden="true">
            <span style={{ width: `${share}%` }} />
          </span>
        </span>
        <Chevron />
      </Link>
    </li>
  )
}

function OkIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function NoIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  )
}
