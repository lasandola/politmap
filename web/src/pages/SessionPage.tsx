import { useState } from 'react'
import type { CouncilKey, GroupCode, LocalizedText, SessionBoth, SessionBothCouncil, SessionBothFinal } from '../data/types'
import { formatDay, formatFetched, listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { ShareButton } from '../layout/ShareButton'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { councilsOf, latestDownload } from '../lib/combined'
import { abbrs } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, businessPath, reportPath } from '../lib/route'
import { councilMajority, decisiveVote, finalOutcomes, finalSide, finalsForDisplay, sessionWeek, topTopics } from '../lib/sessionView'
import { SESSION_TYPE_SPECIAL } from '../lib/nuggets'
import { zurichDay } from '../lib/schedule'
import { sessionTitle } from '../lib/sessions'
import { useReportHead, useStories } from '../lib/useReport'
import { RaeteNugget, SessionNugget } from '../viz/NuggetPlaces'
import { PatternGlyph } from '../viz/PatternGlyph'
import { TopicIcon } from '../viz/Topics'
import { StoriesEntry } from '../viz/stories/StoriesEntry'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Beschlüsse: so viele Karten zuerst (Tafel IASession), am Handy weniger (Tafel IASessionMobil, per CSS)
const FIRST = 6
const FIRST_NARROW = 4
// Häufigste Themen: so viele Zeilen (Tafel IASession)
const TOPICS = 5
// Titel im Satz «Am meisten abgestimmt» kürzen, voll im Tooltip
const CLIP = 80

const cap = (s: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s)

function clip(s: string, n: number): string {
  if (s.length <= n) return s
  const cut = s.slice(0, n)
  const space = cut.lastIndexOf(' ')
  return `${(space > n * 0.6 ? cut.slice(0, space) : cut).replace(/[\s,.;:–-]+$/, '')}…`
}

// Session beider Räte (/de/5215/, Tafeln IASession und IASessionMobil, 11.12.2026): Ziel von «Bilanz»
// im Kopf und von a.home-cta. Kopf, drei Aussagen mit Häppchen «Session», Beschlüsse aus den
// Schlussabstimmungen, häufigste Themen, die Räte mit Häppchen «Zwei Räte». Alle Zahlen aus
// session-<id>.json; sortiert wird nur für die Anzeige (lib/sessionView.ts).
export function SessionPage({ session }: { session: SessionBoth }) {
  const { lang, m } = useI18n()
  const title = sessionTitle(session, lang, m)
  const councils = councilsOf(session)
  const fetched = latestDownload(session)
  const total = m.sessionPage.businesses(session.businesses.total)
  const nr = session.councils.nr
  const sr = session.councils.sr
  const lead = nr && sr ? m.sessionPage.lead(total, nr.businesses, sr.businesses, session.businesses.both) : m.sessionPage.leadOne(m.council[COUNCIL[councils[0]]], total)
  const [leadA, ...leadB] = lead.split(total)
  const nuggetReport = councils.length ? { id: session.reports[councils[0]] ?? '', council: COUNCIL[councils[0]] } : null
  const provisional = session.status === 'provisional'
  const badge = provisional ? m.status.provisional : m.status.final

  // Stand je Rat aus der Kopfdatei des Berichts (Sitzungstage), wie die Ratsseite. Gleicher Stand in
  // beiden Räten: nur einmal genannt (12.12.2026)
  const nrHead = useReportHead(session.reports.nr ?? null)
  const srHead = useReportHead(session.reports.sr ?? null)
  const sittingDays: Partial<Record<CouncilKey, number>> = {}
  for (const c of councils) {
    const head = c === 'nr' ? nrHead : srHead
    if (head?.state === 'ready' && head.data.sittingDays) sittingDays[c] = head.data.sittingDays.length
  }
  const standHeads: StandHead[] = councils.flatMap((c) => {
    const head = c === 'nr' ? nrHead : srHead
    const x = session.councils[c]
    if (head?.state === 'ready') return [{ council: COUNCIL[c], status: head.data.status, source: head.data.source, sittingDays: head.data.sittingDays, lastSittingDay: head.data.lastSittingDay, end: head.data.end }]
    return x && fetched ? [{ council: COUNCIL[c], status: x.status, source: { downloadedAt: fetched }, end: x.end }] : []
  })
  // Session-Stories dieser Session (12.12.2026); ohne Datei kein Einstieg
  const stories = useStories(String(session.sessionId))

  // Kopf zur Laufzeit (nur die neuste Session ist vorgerendert; deren Kopf bleibt, lib/pageHead.ts).
  // Beschreibung wie beim Vorrendern: der Satz unter dem Titel, vorläufig mit Status und Abrufzeit.
  usePageHead({
    lang,
    path: `${session.sessionId}/`,
    title: [title, m.brand].join(' · '),
    description: provisional && fetched ? `${lead} (${badge}, ${m.status.fetched(formatFetched(fetched))})` : lead,
  })

  return (
    <main className="page bilanz session-page" id="main">
      {/* Kopf auf Rot (Redesign Etappe 2, Tafel DSSession): Brotkrume, Zeitraum und Datenstand als Kapseln,
          Titel und Satz. Die Abrufzeit steht im Fuss (Quellenzeile). */}
      <section className="sx-hero on-brand" aria-labelledby="s-h">
        <div className="wrap b-head bk-head">
          <Breadcrumbs items={[{ label: title }]} />
          <div className="sx-caps">
            <span className="tag tag-outline sx-kicker">{m.sessionPage.kicker(formatDay(session.start, m, true), formatDay(session.end, m, true))}</span>
            <StandCapsule heads={standHeads} />
          </div>
          <h1 id="s-h" className="bk-h1">
            {title}
          </h1>
          {/* Klasse kpis: Überwachung und Vorrendern verlangen hier mindestens eine Ziffer (a.home-cta führt her) */}
          <div className="kpis sx-kpis" role="group" aria-label={title}>
            <p className="sx-lead">
              {leadB.length ? (
                <>
                  {leadA}
                  <strong>{total}</strong>
                  {leadB.join(total)}
                </>
              ) : (
                lead
              )}
            </p>
          </div>
        </div>
      </section>

      <div className="wrap sx-body">
      {stories?.state === 'loading' ? (
        <div className="st-entry-wait" aria-busy="true" />
      ) : (
        stories?.state === 'ready' && stories.data && <StoriesEntry stories={stories.data} />
      )}

      <section className="b-block" aria-labelledby="sx-stats-h">
        <div className="b-block-head">
          <div>
            <h2 id="sx-stats-h">{m.sessionPage.statsTitle}</h2>
          </div>
          <ShareButton anchor="sx-stats-h" title={m.sessionPage.statsTitle} />
        </div>
        <div className="sx-stats">
          {provisional && session.finalsSummary.entries === 0 && fetched ? (
            <StateStat session={session} councils={councils} fetched={fetched} sittingDays={sittingDays} />
          ) : (
            <FinalsStat session={session} councils={councils} />
          )}
          <MostStat session={session} councils={councils} />
          <MajorityStat session={session} councils={councils} />
        </div>
        {nuggetReport?.id && <SessionNugget report={nuggetReport} />}
      </section>

      <Finals session={session} councils={councils} />

      <Topics session={session} sub={m.sessionPage.topicsSub(session.businesses.total, councils.length > 1)} />

      <section className="b-block" aria-labelledby="sx-councils-h">
        <div className="b-block-head">
          <div>
            <h2 id="sx-councils-h">{m.sessionPage.councilsTitle}</h2>
            <p className="b-sub">{m.sessionPage.councilsSub}</p>
          </div>
        </div>
        <RaeteNugget nr={session.reports.nr} sr={session.reports.sr} />
        <CouncilCards
          bare
          session={session}
          councils={councils}
          cta={(c) => ({ href: reportPath(lang, c, String(session.sessionId)), label: m.sessionPage.toCouncilCta[COUNCIL[c]] })}
        />
      </section>
      </div>
    </main>
  )
}

// Session ohne Übersicht beider Räte (/de/9999/ oder ohne session-<id>.json): eigene Seite mit Titel,
// Pfad und noindex statt eines leeren Satzes; Wege zu den Räten, die der Index für diese Session nennt.
export function SessionMissing({ sessionId, councils }: { sessionId: string; councils: CouncilSlug[] }) {
  const { lang, m } = useI18n()
  const title = m.sessionPage.missingTitle
  usePageHead({ lang, path: `${sessionId}/`, title: [title, m.brand].join(' · '), description: m.sessionPage.missing, noindex: true })
  return (
    <main className="page bilanz session-page wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="s-h">
        <Breadcrumbs items={[{ label: title }]} />
        <h1 id="s-h" className="bk-h1">
          {title}
        </h1>
        <p className="biz-missing">{m.sessionPage.missing}</p>
        {councils.map((c) => (
          <p key={c} className="biz-missing">
            <Link href={reportPath(lang, c, sessionId)}>{m.sessionPage.toCouncilCta[c === 'nr' ? 'NR' : 'SR']} →</Link>
          </p>
        ))}
        <p className="biz-missing">
          <Link href={`${import.meta.env.BASE_URL}${lang}/`}>{m.businessPage.toHome} →</Link>
        </p>
      </section>
    </main>
  )
}

interface Part {
  session: SessionBoth
  councils: CouncilKey[]
}

// Was Session- und Legislaturseite beider Räte gemeinsam haben (pages/LegislatureBothPage.tsx)
interface Shared {
  session: Pick<SessionBoth, 'councils'>
  councils: CouncilKey[]
}

// Karten «Zu den Räten»: Anzahlen und häufigste Mehrheit je Rat, Knopf zur Seite des Rats
// bare (Session-Seite im Redesign): Rat nur als Kapsel, ohne Anzahlen daneben
export function CouncilCards({ session, councils, cta, bare = false }: Shared & { cta: (c: CouncilKey) => { href: string; label: string }; bare?: boolean }) {
  const { m } = useI18n()
  return (
    <div className="sx-councils">
      {councils.map((c) => {
        const x = session.councils[c]!
        const maj = councilMajority(x)
        const t = maj ? m.sessionPage.majTogether(maj.count, maj.counted) : null
        const link = cta(c)
        return (
          <article key={c} className="biz-card sx-council">
            {bare ? (
              <h3 className="tag tag-outline sx-council-h">{m.council[COUNCIL[c]]}</h3>
            ) : (
              <>
                <h3>{m.council[COUNCIL[c]]}</h3>
                <p className="biz-meta">{m.sessionPage.councilMeta(x.totals.counted, x.businesses)}</p>
              </>
            )}
            <p className="field-label sx-council-label">{m.sessionPage.majLabel}</p>
            <CouncilMajority council={x} />
            {t && (
              <p className="sx-note">
                {t.before}
                <strong>{t.strong}</strong>
                {t.after}
              </p>
            )}
            <Link className="sx-cta" href={link.href}>
              {link.label} →
            </Link>
          </article>
        )
      })}
    </div>
  )
}

// «Häufigste Mehrheit»: je Rat Zeichen und Kürzel, darunter die Anzahlen
export function MajorityStat({ session, councils }: Shared) {
  const { m } = useI18n()
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.majLabel}</p>
      <p className="kpi-value sx-kpi">{m.sessionPage.majValue}</p>
      {councils.map((c) => (
        <CouncilMajority key={c} council={session.councils[c]!} label={m.council[COUNCIL[c]]} />
      ))}
      <MajorityNote session={session} councils={councils} />
    </article>
  )
}

// Häufigste Mehrheit eines Rats: Musterzeichen mit den Kürzeln daneben (das Zeichen ist dekorativ)
function CouncilMajority({ council, label }: { council: SessionBothCouncil; label?: string }) {
  const { lang, m } = useI18n()
  const maj = councilMajority(council)
  const names = (codes: GroupCode[]) => listJoin(abbrs(council.groups, codes, lang), m)
  return (
    <p className={label ? 'sx-maj' : 'sx-maj sx-maj-plain'}>
      {label && <span className="sx-cn">{label}</span>}
      {maj ? (
        <>
          <PatternGlyph groups={council.groups} majority={maj.majority} />
          <span className="sx-maj-names">
            {names(maj.majority)}
            {maj.tied > 0 && `, ${m.sessionPage.majTied(maj.tied)}`}
            {maj.among && <span className="sx-maj-among">{` (${m.sessionPage.majAmong})`}</span>}
          </span>
        </>
      ) : (
        <span className="sx-maj-names">{m.sessionPage.majNone}</span>
      )}
    </p>
  )
}

function MajorityNote({ session, councils }: Shared) {
  const { m } = useI18n()
  const parts = councils.flatMap((c) => {
    const maj = councilMajority(session.councils[c]!)
    return maj ? [m.sessionPage.majIn[COUNCIL[c]](maj.count, maj.counted)] : []
  })
  if (!parts.length) return null
  return <p className="sx-note">{cap(m.sessionPage.majNote(parts.join(', ')))}</p>
}

// «Schlussabstimmungen»: Anzahl Erlasse, ein Kästchen pro Erlass in der Folge der Karten, gefüllt
// mit Gegenstimmen einer Fraktion (opposed), sonst umrandet
function FinalsStat({ session, councils }: Part) {
  const { m } = useI18n()
  const { entries, opposed } = session.finalsSummary
  const per = councils.flatMap((c) => {
    const n = session.finalsSummary[c]
    return n != null ? [m.sessionPage.finalsIn[COUNCIL[c]](n)] : []
  })
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.finalsLabel}</p>
      <p className="kpi-value sx-kpi">{m.sessionPage.erlasse(entries)}</p>
      {entries > 0 ? (
        <>
          <div className="sx-sq" role="img" aria-label={m.sessionPage.finalsAria(entries, opposed)}>
            {finalsForDisplay(session.finals).map((f) => (
              <span key={`${f.businessId}-${f.draft?.number ?? ''}`} className={`vc vc-small ${f.opposed ? 'cross' : 'one'}`} />
            ))}
          </div>
          <p className="sx-note">
            {m.sessionPage.finalsNote(listJoin(per, m))} {m.sessionPage.finalsOpposed(opposed)}
          </p>
        </>
      ) : (
        <p className="sx-note">{m.sessionPage.finalsNone}</p>
      )}
    </article>
  )
}

// «Stand der Session»: statt «Schlussabstimmungen», solange die Session läuft und noch kein Erlass
// in der Schlussabstimmung war (die findet am letzten Tag statt). Woche des Abrufs von allen
// Kalenderwochen der Session (lib/sessionView.ts), ein Kästchen pro Woche, begonnene gefüllt.
// Abstimmungen aus totals.votes, Sitzungstage aus der Kopfdatei des Berichts (sonst ohne Tage).
function StateStat({ session, councils, fetched, sittingDays }: Part & { fetched: string; sittingDays: Partial<Record<CouncilKey, number>> }) {
  const { m } = useI18n()
  const { week, weeks } = sessionWeek(session.start, session.end, zurichDay(new Date(fetched)))
  const parts = councils
    .filter((c) => session.councils[c]?.totals)
    .map((c, i) => (i === 0 ? m.sessionPage.stateFirst : m.sessionPage.stateNext)[COUNCIL[c]](session.councils[c]!.totals.votes, sittingDays[c] ?? null))
  // Sondersessionen haben in der Regel keine Schlussabstimmungen: dann ohne diesen Zusatz
  const finalsAtEnd = session.sessionType !== SESSION_TYPE_SPECIAL
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.stateLabel}</p>
      <p className="kpi-value sx-kpi">{m.sessionPage.stateWeek(week, weeks)}</p>
      <div className="sx-sq" role="img" aria-label={m.sessionPage.stateAria(week, weeks)}>
        {Array.from({ length: weeks }, (_, i) => (
          <span key={i} className={`vc vc-small ${i < week ? 'cross' : 'one'}`} />
        ))}
      </div>
      <p className="sx-note">
        {parts.length > 0 && `${m.sessionPage.stateVotes(parts.join(', '))} `}
        {m.sessionPage.stateEnd(formatDay(session.end, m, true), finalsAtEnd)}
      </p>
    </article>
  )
}

// «Am meisten abgestimmt»: topBusiness jedes Rats (gezählte Abstimmungen), Titel gekürzt mit Link
export function MostStat({ session, councils }: Shared) {
  const { lang, m } = useI18n()
  const tops = councils.flatMap((c) => {
    const t = session.councils[c]?.topBusiness
    return t && t.counted > 0 ? [{ c, t }] : []
  })
  const link = (t: (typeof tops)[number]['t']) => {
    const full = pick(t.title, lang).trim() || t.number || String(t.businessId)
    return (
      <Link href={businessPath(lang, t.businessId)} title={full}>
        {clip(full, CLIP)}
      </Link>
    )
  }
  const tied = (t: (typeof tops)[number]['t']) => (t.tiedWith.length ? ` ${m.sessionPage.mostTied(t.tiedWith.length)}` : '')
  const same = tops.length === 2 && tops[0].t.businessId === tops[1].t.businessId
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.mostLabel}</p>
      <p className="kpi-value sx-kpi">{tops.length ? listJoin(tops.map((x) => String(x.t.counted)), m) : '0'}</p>
      {tops.length ? (
        <p className="sx-note">
          {m.sessionPage.mostCounted(tops.every((x) => x.t.counted === 1))}{' '}
          {same ? (
            <>
              {m.sessionPage.mostIn.both} {link(tops[0].t)}
              {tied(tops[0].t)}.
            </>
          ) : (
            tops.map((x, i) => (
              <span key={x.c}>
                {i > 0 && ', '}
                {i === 0 ? m.sessionPage.mostIn[COUNCIL[x.c]] : m.sessionPage.mostInNext[COUNCIL[x.c]]} {link(x.t)}
                {tied(x.t)}
                {i === tops.length - 1 && '.'}
              </span>
            ))
          )}
        </p>
      ) : (
        <p className="sx-note">{m.sessionPage.mostNone}</p>
      )}
    </article>
  )
}

// «Was das Parlament beschlossen hat»: eine Karte pro Erlass, knappste zuerst
function Finals({ session, councils }: Part) {
  const { m } = useI18n()
  const [all, setAll] = useState(false)
  const finals = finalsForDisplay(session.finals)
  const shown = all ? finals : finals.slice(0, FIRST)
  return (
    <section className="b-block" aria-labelledby="sx-finals-h">
      <div className="b-block-head">
        <div>
          <h2 id="sx-finals-h">{m.sessionPage.finalsTitle}</h2>
          {finals.length > 0 && <p className="b-sub">{m.sessionPage.finalsSub}</p>}
        </div>
        {finals.length > 0 && <ShareButton anchor="sx-finals-h" title={m.sessionPage.finalsTitle} />}
      </div>
      {finals.length ? (
        <div className={`biz sx-finals${all ? ' all' : ''}`}>
          <div className="biz-grid" id="sx-finals-grid">
            {shown.map((f, i) => (
              <FinalCard key={`${f.businessId}-${f.draft?.number ?? ''}`} f={f} session={session} councils={councils} extra={i >= FIRST_NARROW} />
            ))}
          </div>
          {finals.length > FIRST_NARROW && (
            <button
              type="button"
              className={`btn-outline show-more${finals.length <= FIRST ? ' sx-more-narrow' : ''}`}
              aria-expanded={all}
              aria-controls="sx-finals-grid"
              onClick={() => setAll((a) => !a)}
            >
              {all ? m.sessionPage.showFewer : m.sessionPage.showAll(finals.length)}
            </button>
          )}
        </div>
      ) : (
        <p className="sx-empty">{m.sessionPage.finalsEmpty}</p>
      )}
    </section>
  )
}

function FinalCard({ f, session, councils, extra }: Part & { f: SessionBothFinal; extra: boolean }) {
  const { lang, m } = useI18n()
  const draftTitle = pick(f.draft?.title, lang).trim()
  const businessTitle = pick(f.title, lang).trim()
  const title = draftTitle || businessTitle
  const sub = draftTitle && businessTitle && businessTitle !== draftTitle ? businessTitle : null
  const fields = f.topicFields.flatMap((id) => {
    const x = session.topicFields.find((t) => t.id === id)
    return x ? [{ id, label: pick(x.label, lang) }] : []
  })
  const outcomes = finalOutcomes(f)
  const sameAll = outcomes.length === 2 && outcomes[0].outcome === outcomes[1].outcome
  const foot = sameAll
    ? m.sessionPage.outcomeIn[outcomes[0].outcome].both
    : outcomes.map((o) => m.sessionPage.outcomeIn[o.outcome][COUNCIL[o.council]]).join(', ')
  return (
    <article className={`biz-card sx-final${extra ? ' sx-extra' : ''}`}>
      <p className="biz-meta">
        {f.number && <span className="num">{f.number}</span>}
        {f.number && <span aria-hidden="true">·</span>}
        <span>{m.voteType.final}</span>
        {fields.length > 0 && (
          <span className="topic-pills" role="list" aria-label={m.topics.fieldsLabel}>
            {fields.map((x) => (
              <span key={x.id} role="listitem">
                <span className="topic-pill">
                  <TopicIcon id={x.id} />
                  <span className="topic-pill-text">{x.label}</span>
                </span>
              </span>
            ))}
          </span>
        )}
      </p>
      <h3 className="sx-final-h">
        <Link className="biz-title" href={businessPath(lang, f.businessId)} title={title}>
          {title}
        </Link>
      </h3>
      {sub && <p className="sx-sub">{sub}</p>}
      <div className="biz-mix sx-mix">
        {councils.map((c) => (
          <FinalRow key={c} f={f} c={c} council={session.councils[c]!} />
        ))}
      </div>
      <p className="biz-foot">
        <span>{cap(foot)}</span>
        <span className="biz-cta" aria-hidden="true">
          {m.sessionPage.toBusiness} →
        </span>
      </p>
    </article>
  )
}

function FinalRow({ f, c, council }: { f: SessionBothFinal; c: CouncilKey; council: SessionBothCouncil }) {
  const { lang, m } = useI18n()
  const name = m.council[COUNCIL[c]]
  const v = decisiveVote(f, c)
  if (!v)
    return (
      <div className="sx-c">
        <span className="sx-cn">{name}</span>
        <span className="sx-none">{m.sessionPage.noFinal}</span>
      </div>
    )
  const side = finalSide(v, council.groups)
  const names = (codes: GroupCode[]) => listJoin(abbrs(council.groups, codes, lang), m)
  const t = m.sessionPage
  const parts =
    side.outcome === 'undetermined'
      ? [t.tie]
      : [
          side.outcome === 'accepted'
            ? side.opposite.length
              ? t.against(names(side.opposite))
              : t.noneAgainst
            : side.opposite.length
              ? t.for(names(side.opposite))
              : t.noneFor,
        ]
  if (side.split.length) parts.push(t.split(names(side.split)))
  if (side.abstain.length) parts.push(t.abstain(names(side.abstain)))
  return (
    <div className="sx-c">
      <span className="sx-cn">{name}</span>
      <PatternGlyph groups={council.groups} majority={side.majority} />
      <span className="sx-res">
        <span aria-hidden="true">{t.result(side.yes, side.no)}</span>
        <span className="visually-hidden">{t.resultSpoken(side.yes, side.no)}</span>
      </span>
      <span className="sx-ag">
        {side.majority.length > 0 && <span className="visually-hidden">{`${t.majorityGroups(names(side.majority))}. `}</span>}
        {parts.join('. ')}
      </span>
    </div>
  )
}

// «Die häufigsten Themen»: Felder nach Anzahl Geschäfte, beide Räte zusammen (Mehrfachzählung im Untertitel)
export function Topics({ session, sub }: { session: { topicFields: { id: string; label: LocalizedText; businesses: number }[] }; sub: string }) {
  const { lang, m } = useI18n()
  const top = topTopics(session.topicFields, (f) => pick(f.label, lang), m.locale, TOPICS)
  if (!top.length) return null
  const max = top[0].businesses
  return (
    <section className="b-block" aria-labelledby="sx-topics-h">
      <div className="b-block-head">
        <div>
          <h2 id="sx-topics-h">{m.sessionPage.topicsTitle}</h2>
          <p className="b-sub">{sub}</p>
        </div>
      </div>
      <ol className="sx-topics">
        {top.map((f) => (
          <li key={f.id}>
            <span className="sx-ti">
              <TopicIcon id={f.id} />
            </span>
            <span className="sx-tl">{pick(f.label, lang)}</span>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${(f.businesses / max) * 100}%` }} />
            </span>
            <span className="n num">
              <span aria-hidden="true">{f.businesses}</span>
              <span className="visually-hidden">{`${m.punct.colon}${m.sessionPage.businesses(f.businesses)}`}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  )
}
