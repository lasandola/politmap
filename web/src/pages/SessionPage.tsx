import { type ReactNode, useMemo } from 'react'
import type { CouncilKey, GroupCode, SessionBoth, SessionBothCouncil, SessionBothFinal } from '../data/types'
import { formatDay, listJoin, listParts, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { PageHero } from '../components/PageHero'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { EmbedFoot, EmbedFrame, EmbedTop } from '../layout/Embed'
import { type ShareContext, useEmbed } from '../layout/embedSlot'
import { ShareMenu } from '../layout/ShareMenu'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { NewMark } from '../layout/NewMark'
import { NumLink, NumLinks } from '../layout/NumLink'
import { PeriodPicker } from '../layout/PeriodPicker'
import { filterSearch } from '../lib/voteFilter'
import { councilsOf, latestDownload, latestSource } from '../lib/combined'
import { abbrs } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, businessPath, reportPath, reportVotesPath, sessionBusinessesPath } from '../lib/route'
import { councilMajority, decisiveVote, finalOutcomes, finalSide, finalsForDisplay, sessionWeek, topTopics } from '../lib/sessionView'
import { SESSION_TYPE_SPECIAL } from '../lib/nuggets'
import { zurichDay } from '../lib/schedule'
import { useNewVotes } from '../lib/seenVotes'
import { sessionTitle } from '../lib/sessions'
import { useReportHead, useStories } from '../lib/useReport'
import { Nugget, SchlussFigure } from '../viz/Nugget'
import { RaeteNugget, SessionNugget } from '../viz/NuggetPlaces'
import { TopicIcon } from '../viz/Topics'
import type { IndexedSession } from '../lib/sessions'
import { StoriesEntry } from '../viz/stories/StoriesEntry'
import { useKept } from '../lib/keep'
import { finalsSentence, statsSentence } from '../lib/shareSentence'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Beschlüsse: so viele Karten zuerst (Tafel DSSession), am Handy weniger (per CSS)
const FIRST = 6
const FIRST_NARROW = 4
// Häufigste Themen: so viele Aufklapper, im offenen so viele Schlussabstimmungen (Tafel DSSession)
const TOPICS = 5
const TOPIC_FINALS = 3
// Titel im Satz «Am meisten abgestimmt» kürzen, voll im Tooltip
const CLIP = 80

const cap = (s: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s)

function clip(s: string, n: number): string {
  if (s.length <= n) return s
  const cut = s.slice(0, n)
  const space = cut.lastIndexOf(' ')
  return `${(space > n * 0.6 ? cut.slice(0, space) : cut).replace(/[\s,.;:–-]+$/, '')}…`
}

function Check() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function Arrow() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function Chev({ up }: { up: boolean }) {
  return (
    <svg className="tg-chev" width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path d={up ? 'M6 15l6-6 6 6' : 'M6 9l6 6 6-6'} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// Ergebnis als Status-Chip: angenommen entschieden (Cornflower 10), sonst neutral, immer mit Wort
function OutcomeChip({ f }: { f: SessionBothFinal }) {
  const { m } = useI18n()
  const outcomes = finalOutcomes(f)
  if (!outcomes.length) return null
  const same = outcomes.every((o) => o.outcome === outcomes[0].outcome)
  const text = same ? m.sessionPage.status[outcomes[0].outcome] : cap(outcomes.map((o) => m.sessionPage.outcomeIn[o.outcome][COUNCIL[o.council]]).join(', '))
  const done = same && outcomes[0].outcome === 'accepted'
  return (
    <span className={`tag tg-status ${done ? 'status-done' : 'tag-neutral'}`}>
      {done && <Check />}
      {text}
    </span>
  )
}

// Session beider Räte (/de/5215/, Tafel DSSession, 15.12.2026): Ziel von «Bilanz» im Kopf und von
// a.home-cta. Roter Kopf mit Pillen Session/Legislatur, drei Aussagen mit Häppchen «Session»,
// Beschlüsse aus den Schlussabstimmungen mit Häppchen «Schlussabstimmung», häufigste Themen, die Räte mit Häppchen «Zwei Räte»,
// zuletzt die Stories. Alle Zahlen aus session-<id>.json; sortiert wird nur für die Anzeige
// (lib/sessionView.ts).
export function SessionPage({ session, sessions = [] }: { session: SessionBoth; sessions?: IndexedSession[] }) {
  const { lang, m } = useI18n()
  const title = sessionTitle(session, lang, m)
  const councils = councilsOf(session)
  const fetched = latestDownload(session)
  const total = m.sessionPage.businesses(session.businesses.total)
  const nr = session.councils.nr
  const sr = session.councils.sr
  const lead = nr && sr ? m.sessionPage.lead(total, nr.businesses, sr.businesses, session.businesses.both) : m.sessionPage.leadOne(m.council[COUNCIL[councils[0]]], total)
  const [leadA, ...leadB] = lead.split(total)
  const provisional = session.status === 'provisional'
  const sameYear = session.start.slice(0, 4) === session.end.slice(0, 4)

  // Stand je Rat aus der Kopfdatei des Berichts (Sitzungstage), wie die Ratsseite. Gleicher Stand in
  // beiden Räten: nur einmal genannt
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
    if (head?.state === 'ready') return [{ council: COUNCIL[c], status: head.data.status, source: head.data.source, sittingDays: head.data.sittingDays, lastSittingDay: head.data.lastSittingDay, lastVoteAt: head.data.lastVoteAt, end: head.data.end, id: head.data.id }]
    return x && fetched ? [{ council: COUNCIL[c], status: x.status, source: { downloadedAt: fetched }, end: x.end }] : []
  })
  // Marke «neu»: Schlussabstimmungen je Rat seit dem letzten Besuch dieses Rats und dieser
  // Session; gesehen gilt der Datenstand des Rats (lastVoteAt der Kopfdatei), sonst die gezeigten
  const finalVotes = useMemo(
    () => ({ nr: session.finals.flatMap((f) => f.votes.nr ?? []), sr: session.finals.flatMap((f) => f.votes.sr ?? []) }),
    [session],
  )
  const lastVote = (c: CouncilKey) => {
    const head = c === 'nr' ? nrHead : srHead
    return head?.state === 'ready' ? (head.data.lastVoteAt ?? null) : null
  }
  const freshNr = useNewVotes(session.reports.nr ?? null, finalVotes.nr, lastVote('nr'))
  const freshSr = useNewVotes(session.reports.sr ?? null, finalVotes.sr, lastVote('sr'))
  const fresh = { nr: freshNr, sr: freshSr }
  // Session-Stories dieser Session; ohne Datei kein Einstieg
  const stories = useStories(String(session.sessionId))

  // Kopf zur Laufzeit (nur die neuste Session ist vorgerendert; deren Kopf bleibt, lib/pageHead.ts).
  usePageHead({
    lang,
    path: `${session.sessionId}/`,
    title: [title, m.brand].join(' · '),
    description: withStand(lead, standHeads, m),
    // Strukturierte Daten (auch im Vorrendern): nur Fakten aus dem Export, Zeitraum, Quelle und Datei
    jsonLd: (url, site) => [
      {
        '@type': 'Dataset',
        '@id': `${url}#dataset`,
        name: [title, m.brand].join(' · '),
        description: lead,
        url,
        inLanguage: m.locale,
        temporalCoverage: `${session.start}/${session.end}`,
        spatialCoverage: m.ld.place,
        creator: { '@type': 'Organization', '@id': `${site}/#org`, name: m.brand, url: `${site}/` },
        license: 'https://creativecommons.org/licenses/by/4.0/',
        ...(fetched ? { dateModified: fetched } : {}),
        isBasedOn: { '@type': 'Dataset', name: m.ld.source, description: m.ld.source, url: m.ld.sourceUrl },
        distribution: [{ '@type': 'DataDownload', encodingFormat: 'application/json', contentUrl: `${site}/data/sessions/session-${session.sessionId}.json` }],
      },
    ],
  })

  // Teilen-Menü und Einbettung (M2.2): Zeitraum, Räte und Datenstand wie im Kopf
  const embed = useEmbed()
  const share: ShareContext = {
    page: 'session',
    period: title,
    councils: councils.length > 1 ? m.shareMenu.both : councils.length ? m.council[COUNCIL[councils[0]]] : '',
    heads: standHeads,
    source: latestSource(session),
    note: 'session',
  }
  const statsText = statsSentence(
    session,
    councils,
    { fetchedDay: fetched ? zurichDay(new Date(fetched)) : null, sittingDays, title: (t) => pick(t?.title, lang).trim() || t?.number || String(t?.businessId ?? ''), lang },
    m,
  )

  const statsSection = (
    <section className="tg-sec tg-stats-sec" id="stats" aria-labelledby="sx-stats-h">
      <div className="wrap tg-sec-in">
        <div className="tg-sec-head">
          <div className="tg-sec-text">
            <EmbedTop />
            <h2 id="sx-stats-h">{m.sessionPage.statsTitle}</h2>
          </div>
          <ShareMenu anchor="stats" title={m.sessionPage.statsTitle} ctx={share} sentence={statsText} />
        </div>
        <div className="tg-stats">
          {provisional && session.finalsSummary.entries === 0 && fetched ? (
            <StateStat session={session} councils={councils} fetched={fetched} sittingDays={sittingDays} />
          ) : (
            <FinalsStat session={session} councils={councils} />
          )}
          <MostStat session={session} councils={councils} />
          <MajorityStat session={session} councils={councils} />
        </div>
        <SessionNugget sessionId={session.sessionId} />
        <EmbedFoot />
      </div>
    </section>
  )
  const finalsSection = <Finals session={session} councils={councils} fresh={fresh} share={share} />

  // Einbettung: nur der Abschnitt (App.tsx lässt nur die Anker dieser Seite durch)
  if (embed)
    return (
      <EmbedFrame ctx={share} anchor={embed}>
        {embed === 'stats' ? statsSection : finalsSection}
      </EmbedFrame>
    )

  return (
    <main className="page bilanz session-page tg-session" id="main">
      <PageHero
        id="s-h"
        className="sx-hero tg-hero"
        crumbs={[{ label: title }]}
        tags={
          <>
            <span className="tag tag-outline sx-kicker">{m.sessionPage.kicker(formatDay(session.start, m, !sameYear), formatDay(session.end, m, true))}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={title}
        titleAside={<CouncilSwitch council={null} scope={String(session.sessionId)} />}
      >
        {/* Klasse kpis: Überwachung und Vorrendern verlangen hier mindestens eine Ziffer (a.home-cta führt her) */}
        <div className="kpis sx-kpis" role="group" aria-label={title}>
          <p className="sx-lead">
            {leadB.length ? (
              <>
                {leadA}
                <strong>
                  <Link href={sessionBusinessesPath(lang, session.sessionId)}>{total}</Link>
                </strong>
                {leadB.join(total)}
              </>
            ) : (
              lead
            )}
          </p>
        </div>
        <PeriodPicker kind="session" sessions={sessions} scope={String(session.sessionId)} name={title} />
      </PageHero>

      {statsSection}

      {finalsSection}

      <Topics session={session} sub={m.sessionPage.topicsSub(session.businesses.total, councils.length > 1)} />

      <section className="tg-sec tg-councils-sec" aria-labelledby="sx-councils-h">
        <div className="wrap tg-sec-in">
          <div className="tg-sec-head">
            <div className="tg-sec-text">
              <h2 id="sx-councils-h">{m.sessionPage.councilsTitle}</h2>
              <p className="tg-sub">{m.sessionPage.councilsSub}</p>
            </div>
          </div>
          <CouncilCards session={session} councils={councils} title={title} />
          <RaeteNugget nr={session.reports.nr} sr={session.reports.sr} />
        </div>
      </section>

      {stories?.state === 'loading' ? (
        <div className="wrap tg-stories">
          <div className="st-entry-wait" aria-busy="true" />
        </div>
      ) : (
        stories?.state === 'ready' &&
        stories.data && (
          <div className="wrap tg-stories">
            <StoriesEntry stories={stories.data} />
          </div>
        )
      )}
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
            <Link href={reportPath(lang, c, sessionId)}>{m.council[c === 'nr' ? 'NR' : 'SR']} →</Link>
          </p>
        ))}
        <p className="biz-missing">
          <Link href={`${import.meta.env.BASE_URL}${lang}/`}>{m.businessPage.toHome} →</Link>
        </p>
      </section>
    </main>
  )
}

// Neue Schlussabstimmungen je Rat
type Fresh = Record<CouncilKey, ReadonlySet<string>>

interface Part {
  session: SessionBoth
  councils: CouncilKey[]
}

// Karten «Zu den Räten» (Tafel DSSession): dunkelblau, Rat als Kapsel, häufigste Mehrheit in Worten,
// Anzahl als Link zur Liste dieser Abstimmungen, weisser Knopf zur Seite des Rats
function CouncilCards({ session, councils, title }: Part & { title: string }) {
  const { lang, m } = useI18n()
  return (
    <div className="tg-councils">
      {councils.map((c) => {
        const x = session.councils[c]!
        const maj = councilMajority(x)
        const t = maj ? m.sessionPage.majTogether(maj.count, maj.counted) : null
        const listHref = maj && !maj.tied ? reportVotesPath(lang, session.reports?.[c], filterSearch({ majority: maj.majority })) : null
        return (
          <article key={c} className="tg-council">
            <h3 className="tg-council-h">{m.council[COUNCIL[c]]}</h3>
            <p className="tg-council-label">{m.sessionPage.majLabel}</p>
            <p className="tg-council-names">{maj ? <MajNames council={x} /> : m.sessionPage.majNone}</p>
            {t && maj && (
              <p className="tg-council-note">
                {t.before}
                <strong>{listHref ? <NumLink text={t.strong} n={maj.count} href={listHref} /> : t.strong}</strong>
                {t.after}
              </p>
            )}
            <p className="tg-council-cta">
              <Link className="btn tg-btn-white" href={reportPath(lang, c, String(session.sessionId))}>
                {m.sessionPage.toCouncilCta[COUNCIL[c]](title)}
                <Arrow />
              </Link>
            </p>
          </article>
        )
      })}
    </div>
  )
}

// Namen der häufigsten Mehrheit eines Rats, mit Zusätzen bei Gleichstand
function MajNames({ council }: { council: SessionBothCouncil }) {
  const { lang, m } = useI18n()
  const maj = councilMajority(council)
  if (!maj) return null
  return (
    <>
      {majorityName(council.groups, maj.majority, lang, m)}
      {maj.tied > 0 && `, ${m.sessionPage.majTied(maj.tied)}`}
      {maj.among && <span className="tg-among">{` (${m.sessionPage.majAmong})`}</span>}
    </>
  )
}

// Aussage als Karte (Tafel DSSession): Status-Chip, grosse Zahl, Satz
function Stat({ chip, chipClass, value, children }: { chip: ReactNode; chipClass: string; value: ReactNode; children: ReactNode }) {
  return (
    <article className="tg-stat">
      <p className="tg-stat-chip">
        <span className={`tag ${chipClass}`}>{chip}</span>
      </p>
      <p className="tg-stat-value">{value}</p>
      <div className="tg-stat-text">{children}</div>
    </article>
  )
}

// «Häufigste Mehrheit»: je Rat die Fraktionen in Worten, die Anzahl als Link zur Liste
function MajorityStat({ session, councils }: Part) {
  const { lang, m } = useI18n()
  return (
    <Stat chip={m.sessionPage.majLabel} chipClass="tag-neutral" value={m.sessionPage.majValue}>
      <p>
        {councils.map((c, i) => {
          const x = session.councils[c]!
          const maj = councilMajority(x)
          const href = maj && !maj.tied ? reportVotesPath(lang, session.reports?.[c], filterSearch({ majority: maj.majority })) : null
          const of = maj ? m.sessionPage.majTogether(maj.count, maj.counted).strong : ''
          return (
            <span key={c}>
              {i > 0 && ' '}
              {m.council[COUNCIL[c]]}
              {m.punct.colon}
              {maj ? (
                <>
                  <MajNames council={x} /> (<NumLink text={of} n={maj.count} href={href} />)
                </>
              ) : (
                m.sessionPage.majNone
              )}
              {maj && '.'}
            </span>
          )
        })}
      </p>
    </Stat>
  )
}

// «Beschlossen»: Anzahl Erlasse in der Schlussabstimmung, je Rat, und wie viele umstritten waren
function FinalsStat({ session, councils }: Part) {
  const { m } = useI18n()
  // In der Einbettung öffnet der Sprung die volle Seite in einem neuen Fenster (layout/Embed.tsx)
  const embedded = useEmbed() !== null
  const { entries, opposed } = session.finalsSummary
  const per = councils.flatMap((c) => {
    const n = session.finalsSummary[c]
    return n != null ? [m.sessionPage.finalsIn[COUNCIL[c]](n)] : []
  })
  return (
    <Stat
      chip={
        entries > 0 ? (
          <>
            <Check />
            {m.sessionPage.finalsChip}
          </>
        ) : (
          m.sessionPage.finalsLabel
        )
      }
      chipClass={entries > 0 ? 'status-done' : 'tag-neutral'}
      value={entries > 0 ? <a href="#finals">
            {m.sessionPage.erlasse(entries)}
            {embedded && <span className="visually-hidden"> {m.shareMenu.newWindow}</span>}
          </a> : m.sessionPage.erlasse(entries)}
    >
      <p>{entries > 0 ? `${m.sessionPage.finalsNote(listJoin(per, m))} ${m.sessionPage.opposedText(opposed)}` : m.sessionPage.finalsNone}</p>
    </Stat>
  )
}

// «Stand der Session»: statt «Beschlossen», solange die Session läuft und noch kein Erlass in der
// Schlussabstimmung war. Woche des Abrufs von allen Kalenderwochen der Session (lib/sessionView.ts).
// Abstimmungen aus totals.votes, Sitzungstage aus der Kopfdatei des Berichts (sonst ohne Tage).
function StateStat({ session, councils, fetched, sittingDays }: Part & { fetched: string; sittingDays: Partial<Record<CouncilKey, number>> }) {
  const { lang, m } = useI18n()
  const { week, weeks } = sessionWeek(session.start, session.end, zurichDay(new Date(fetched)))
  const shown = councils.filter((c) => session.councils[c]?.totals)
  const parts = shown.map((c, i) => (i === 0 ? m.sessionPage.stateFirst : m.sessionPage.stateNext)[COUNCIL[c]](session.councils[c]!.totals.votes, sittingDays[c] ?? null))
  // Anzahl je Rat führt zur Liste dieser Session (totals.votes = Länge der Liste), gesucht im Satzteil des Rats
  const votesText = parts.length > 0 ? `${m.sessionPage.stateVotes(parts.join(', '))} ` : ''
  const starts = parts.reduce<number[]>((acc, p) => [...acc, votesText.indexOf(p, acc.length ? acc[acc.length - 1] + 1 : 0)], [])
  const links = shown.map((c, i) => ({ n: session.councils[c]!.totals.votes, href: reportVotesPath(lang, session.reports?.[c], ''), from: Math.max(0, starts[i]) }))
  // Sondersessionen haben in der Regel keine Schlussabstimmungen: dann ohne diesen Zusatz
  const finalsAtEnd = session.sessionType !== SESSION_TYPE_SPECIAL
  return (
    <Stat chip={m.sessionPage.stateLabel} chipClass="status-open" value={m.sessionPage.stateWeek(week, weeks)}>
      <p>
        {votesText && <NumLinks text={votesText} links={links} />}
        {m.sessionPage.stateEnd(formatDay(session.end, m, true), finalsAtEnd)}
      </p>
    </Stat>
  )
}

// «Am meisten abgestimmt»: topBusiness jedes Rats (gezählte Abstimmungen), Titel gekürzt mit Link
function MostStat({ session, councils }: Part) {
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
  const parts = listParts(
    tops.map((x) => String(x.t.counted)),
    m,
  )
  return (
    <Stat
      chip={m.sessionPage.mostLabel}
      chipClass="tag-neutral"
      value={
        tops.length
          ? parts.map((p, i) => {
              if (p.type !== 'element') return <span key={i}>{p.value}</span>
              const x = tops[parts.slice(0, i).filter((q) => q.type === 'element').length]
              const href = x && !x.t.tiedWith.length ? reportVotesPath(lang, session.reports?.[x.c], filterSearch({ business: x.t.businessId, counted: true })) : null
              return href ? (
                <Link key={i} className="num-link" href={href} title={m.rd.filter.toList(x!.t.counted)}>
                  {p.value}
                </Link>
              ) : (
                <span key={i}>{p.value}</span>
              )
            })
          : '0'
      }
    >
      {tops.length ? (
        <p>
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
        <p>{m.sessionPage.mostNone}</p>
      )}
    </Stat>
  )
}

// «Was das Parlament beschlossen hat»: eine Karte pro Erlass, knappste zuerst, auf Grau
function Finals({ session, councils, fresh, share }: Part & { fresh: Fresh; share: ShareContext }) {
  const { lang, m } = useI18n()
  const [all, setAll] = useKept('session:finals-all', false)
  const finals = finalsForDisplay(session.finals)
  const shown = all ? finals : finals.slice(0, FIRST)
  return (
    <section className="tg-sec tg-grey tg-finals-sec" id="finals" aria-labelledby="sx-finals-h">
      <div className="wrap tg-sec-in">
        <div className="tg-sec-head">
          <div className="tg-sec-text">
            <EmbedTop />
            <h2 id="sx-finals-h">{m.sessionPage.finalsTitle}</h2>
            {finals.length > 0 && <p className="tg-sub">{m.sessionPage.finalsSub}</p>}
          </div>
          {finals.length > 0 && <ShareMenu anchor="finals" title={m.sessionPage.finalsTitle} ctx={share} sentence={finalsSentence(finals, m)} />}
        </div>
        {finals.length ? (
          <div className={`tg-finals${all ? ' all' : ''}`}>
            <div className="tg-finals-grid" id="sx-finals-grid">
              {shown.map((f, i) => (
                <FinalCard key={`${f.businessId}-${f.draft?.number ?? ''}`} f={f} session={session} councils={councils} extra={i >= FIRST_NARROW} fresh={fresh} />
              ))}
            </div>
            <div className="tg-actions tg-center">
              {finals.length > FIRST_NARROW && (
                <button
                  type="button"
                  className={`btn btn-primary${finals.length <= FIRST ? ' tg-more-narrow' : ''}`}
                  aria-expanded={all}
                  aria-controls="sx-finals-grid"
                  onClick={() => setAll((a) => !a)}
                >
                  {all ? m.sessionPage.showFewer : m.sessionPage.showAll(finals.length)}
                  <Chev up={all} />
                </button>
              )}
              <Link className="btn btn-secondary" href={sessionBusinessesPath(lang, session.sessionId)}>
                {m.sessionPage.allBusinesses(session.businesses.total)}
                <Arrow />
              </Link>
            </div>
          </div>
        ) : (
          <p className="tg-empty">{m.sessionPage.finalsEmpty}</p>
        )}
        <EmbedFoot />
        {finals.length > 0 && <Nugget id="schluss" figure={() => <SchlussFigure />} />}
      </div>
    </section>
  )
}

function FinalCard({ f, session, councils, extra, fresh }: Part & { f: SessionBothFinal; extra: boolean; fresh: Fresh }) {
  const { lang, m } = useI18n()
  const title = pick(f.draft?.title, lang).trim() || pick(f.title, lang).trim()
  const fields = f.topicFields.flatMap((id) => {
    const x = session.topicFields.find((t) => t.id === id)
    return x ? [{ id, label: pick(x.label, lang) }] : []
  })
  const hId = `sx-final-${f.businessId}-${f.draft?.number ?? '0'}`
  return (
    <article className={`tg-final${extra ? ' tg-extra' : ''}`} aria-labelledby={hId}>
      {/* Ergebnis und Themen je auf einer eigenen Zeile, auf allen Breiten gleich: Themen behalten die volle
          Kartenbreite und werden nicht neben einem langen Ergebnis gestaucht. */}
      <div className="tg-final-top">
        <OutcomeChip f={f} />
        {fields.length > 0 && (
          <ul className="tg-topics" aria-label={m.topics.fieldsLabel}>
            {fields.map((x) => (
              <li key={x.id} className="tag tag-topic">
                <TopicIcon id={x.id} />
                {x.label}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="tg-final-titles">
        <p className="tg-meta">
          {f.number && <span className="num">{f.number}</span>}
          {f.number && ' · '}
          {m.voteType.final}
        </p>
        <h3 className="tg-final-h" id={hId}>
          {title}
        </h3>
      </div>
      <div className="tg-rows">
        {councils.map((c) => (
          <FinalRow key={c} f={f} c={c} council={session.councils[c]!} fresh={fresh[c]} />
        ))}
      </div>
      <p className="tg-final-foot">
        <Link className="btn tg-btn-grey tg-btn-s" href={businessPath(lang, f.businessId)}>
          {m.sessionPage.toBusiness}
          <span className="visually-hidden"> {f.number ?? title}</span>
          <Arrow />
        </Link>
      </p>
    </article>
  )
}

// Zeile je Rat: Rat als Kapsel, Ja : Nein gross, Balken mit dem Anteil Ja, darunter die Fraktionen
function FinalRow({ f, c, council, fresh }: { f: SessionBothFinal; c: CouncilKey; council: SessionBothCouncil; fresh: ReadonlySet<string> }) {
  const { lang, m } = useI18n()
  const name = m.council[COUNCIL[c]]
  const v = decisiveVote(f, c)
  if (!v)
    return (
      <div className="tg-row">
        <span className="tag tag-outline tg-row-c">{name}</span>
        <span className="tg-row-none">{m.sessionPage.noFinal}</span>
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
  const share = side.yes + side.no > 0 ? (100 * side.yes) / (side.yes + side.no) : 0
  return (
    <div className="tg-row">
      <span className="tag tag-outline tg-row-c">{name}</span>
      <span className="tg-row-score num">
        <span aria-hidden="true">{t.result(side.yes, side.no)}</span>
        <span className="visually-hidden">{t.resultSpoken(side.yes, side.no)}</span>
      </span>
      <span className="tg-row-res">
        {fresh.has(v.id) && <NewMark />}
        <span className="tg-track" aria-hidden="true">
          <i style={{ width: `${share}%` }} />
        </span>
        <span className="tg-row-groups">
          {side.majority.length > 0 && <span className="visually-hidden">{`${t.majorityGroups(names(side.majority))}. `}</span>}
          {parts.join('. ')}
        </span>
      </span>
    </div>
  )
}

// «Die häufigsten Themen»: Felder nach Anzahl Geschäfte, beide Räte zusammen, als Aufklapper (Tafel
// DSSession): Anzahl klein, Zeichen und Titel gross, offen die knappsten Schlussabstimmungen des
// Themas als graue Einträge mit Status, der Knopf zur Geschäftsliste mit diesem Thema (genau diese
// Anzahl), darunter der Knopf zu allen Themen.
function Topics({ session, sub }: { session: SessionBoth; sub: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useKept<Record<string, boolean>>('session:topics', {})
  const top = topTopics(session.topicFields, (f) => pick(f.label, lang), m.locale, TOPICS)
  if (!top.length) return null
  const finals = finalsForDisplay(session.finals)
  const list = sessionBusinessesPath(lang, session.sessionId)
  const fieldsWith = session.topicFields.filter((f) => f.businesses > 0).length
  return (
    <section className="tg-sec tg-topics-sec" aria-labelledby="sx-topics-h">
      <div className="wrap tg-sec-in">
        <div className="tg-sec-head">
          <div className="tg-sec-text">
            <h2 id="sx-topics-h">{m.sessionPage.topicsTitle}</h2>
            <p className="tg-sub">{sub}</p>
          </div>
        </div>
        <div className="tg-accs">
          {top.map((f, i) => {
            const own = finals.filter((x) => x.topicFields.includes(f.id)).slice(0, TOPIC_FINALS)
            const isOpen = open[f.id] ?? i === 0
            const id = `sx-topic-${f.id}`
            return (
              <div key={f.id} className={`tg-acc${isOpen ? ' is-open' : ''}`}>
                <h3 className="tg-acc-h">
                  <button type="button" className="tg-acc-btn" aria-expanded={isOpen} aria-controls={`${id}-body`} onClick={() => setOpen((x) => ({ ...x, [f.id]: !isOpen }))}>
                    <span className="tg-acc-label">
                      <span className="tg-acc-n">{m.sessionPage.businesses(f.businesses)}</span>
                      <span className="tg-acc-t">
                        <span className="tg-acc-icon" aria-hidden="true">
                          <TopicIcon id={f.id} />
                        </span>
                        {pick(f.label, lang)}
                      </span>
                    </span>
                    <Chev up={isOpen} />
                  </button>
                </h3>
                <div className="tg-acc-body" id={`${id}-body`} hidden={!isOpen}>
                  {own.length > 0 ? (
                    <ul className="tg-items" aria-label={m.rd.topicAcc.finalsLabel}>
                      {own.map((x) => (
                        <TopicFinal key={`${x.businessId}-${x.draft?.number ?? ''}`} f={x} />
                      ))}
                    </ul>
                  ) : (
                    <p className="tg-small">{m.rd.topicAcc.finalsNone}</p>
                  )}
                  <p className="tg-acc-more">
                    <Link className="btn btn-secondary" href={`${list}?thema=${encodeURIComponent(f.id)}`}>
                      {m.rd.topicAcc.all(f.businesses)}
                      <Arrow />
                    </Link>
                  </p>
                </div>
              </div>
            )
          })}
        </div>
        <p className="tg-actions">
          <Link className="btn tg-btn-grey" href={list}>
            {m.sessionPage.allTopics(fieldsWith)}
            <Arrow />
          </Link>
        </p>
      </div>
    </section>
  )
}

// Eintrag im Aufklapper: Typ als graue Kapsel, Nummer, Titel des Erlasses (Link), Status rechts
function TopicFinal({ f }: { f: SessionBothFinal }) {
  const { lang, m } = useI18n()
  const title = pick(f.draft?.title, lang).trim() || pick(f.title, lang).trim()
  return (
    <li className="tg-item">
      <span className="tg-item-main">
        <span>
          <span className="tag tag-neutral tg-item-type">{m.voteType.final}</span>
        </span>
        {f.number && <span className="tg-meta num">{f.number}</span>}
        <Link className="tg-item-t" href={businessPath(lang, f.businessId)}>
          {title}
        </Link>
      </span>
      <OutcomeChip f={f} />
    </li>
  )
}
