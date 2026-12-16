import { useState } from 'react'
import type { CouncilKey, GroupCode, SessionBoth, SessionBothCouncil, SessionBothFinal } from '../data/types'
import { formatDay, listJoin, listParts, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { PageHero } from '../components/PageHero'
import { ShareButton } from '../layout/ShareButton'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { RdAccordion } from '../layout/RdParts'
import { NumLink, NumLinks } from '../layout/NumLink'
import { filterSearch } from '../lib/voteFilter'
import { councilsOf, latestDownload } from '../lib/combined'
import { abbrs } from '../lib/groups'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, businessPath, reportPath, reportVotesPath, sessionBusinessesPath } from '../lib/route'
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

  return (
    <main className="page bilanz session-page" id="main">
      {/* Kopf auf Rot wie alle Unterseiten: Brotkrume, Zeitraum und Datenstand als Kapseln, Titel und
          Satz. Die Abrufzeit steht im Fuss (Quellenzeile). */}
      <PageHero
        id="s-h"
        className="sx-hero"
        crumbs={[{ label: title }]}
        tags={
          <>
            <span className="tag tag-outline sx-kicker">{m.sessionPage.kicker(formatDay(session.start, m, true), formatDay(session.end, m, true))}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={title}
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
      </PageHero>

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
          cta={(c) => ({ href: reportPath(lang, c, String(session.sessionId)), label: m.sessionPage.toCouncilCta[COUNCIL[c]](title) })}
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

interface Part {
  session: SessionBoth
  councils: CouncilKey[]
}

// Was Session- und Legislaturseite beider Räte gemeinsam haben (pages/LegislatureBothPage.tsx)
interface Shared {
  session: Pick<SessionBoth, 'councils'> & { reports?: Partial<Record<CouncilKey, string>> }
  councils: CouncilKey[]
}

// Karten «Zu den Räten»: Anzahlen und häufigste Mehrheit je Rat, Knopf zur Seite des Rats
// bare: Rat nur als Kapsel, ohne Anzahlen daneben
export function CouncilCards({ session, councils, cta, bare = false }: Shared & { cta: (c: CouncilKey) => { href: string; label: string }; bare?: boolean }) {
  const { lang, m } = useI18n()
  return (
    <div className="sx-councils">
      {councils.map((c) => {
        const x = session.councils[c]!
        const maj = councilMajority(x)
        const t = maj ? m.sessionPage.majTogether(maj.count, maj.counted) : null
        const link = cta(c)
        const listHref = maj && !maj.tied ? reportVotesPath(lang, session.reports?.[c], filterSearch({ majority: maj.majority })) : null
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
                <strong>{maj && listHref ? <NumLink text={t.strong} n={maj.count} href={listHref} /> : t.strong}</strong>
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

// Anzahl je Rat als Link zur Liste dieser Abstimmungen; bei Gleichstand mehrerer Muster ohne Link
function MajorityNote({ session, councils }: Shared) {
  const { lang, m } = useI18n()
  const parts = councils.flatMap((c) => {
    const maj = councilMajority(session.councils[c]!)
    return maj ? [{ c, maj, text: m.sessionPage.majIn[COUNCIL[c]](maj.count, maj.counted) }] : []
  })
  if (!parts.length) return null
  // Satz mit Markern statt der Teile, dann die Teile mit Link an ihre Stelle
  const MARK = '\u0000'
  const [head, ...tail] = cap(m.sessionPage.majNote(parts.map(() => MARK).join(', '))).split(MARK)
  return (
    <p className="sx-note">
      {head}
      {parts.map((x, i) => {
        const href = x.maj.tied ? null : reportVotesPath(lang, session.reports?.[x.c], filterSearch({ majority: x.maj.majority }))
        const text = i === 0 && !head ? cap(x.text) : x.text
        return (
          <span key={x.c}>
            <NumLink text={text} n={x.maj.count} href={href} />
            {tail[i]}
          </span>
        )
      })}
    </p>
  )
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
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.stateLabel}</p>
      <p className="kpi-value sx-kpi">{m.sessionPage.stateWeek(week, weeks)}</p>
      <div className="sx-sq" role="img" aria-label={m.sessionPage.stateAria(week, weeks)}>
        {Array.from({ length: weeks }, (_, i) => (
          <span key={i} className={`vc vc-small ${i < week ? 'cross' : 'one'}`} />
        ))}
      </div>
      <p className="sx-note">
        {votesText && <NumLinks text={votesText} links={links} />}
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
  const parts = listParts(
    tops.map((x) => String(x.t.counted)),
    m,
  )
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.mostLabel}</p>
      <p className="kpi-value sx-kpi">
        {tops.length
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
          : '0'}
      </p>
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

// «Die häufigsten Themen»: Felder nach Anzahl Geschäfte, beide Räte zusammen (Mehrfachzählung im
// Untertitel), als Aufklapper: weisse Karte mit Haarlinie, darin die Erlasse dieses
// Themas aus den Schlussabstimmungen (graue Einträge) und der Link zur Geschäftsliste mit diesem Thema,
// die genau diese Anzahl zeigt.
export function Topics({ session, sub }: { session: SessionBoth; sub: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const top = topTopics(session.topicFields, (f) => pick(f.label, lang), m.locale, TOPICS)
  if (!top.length) return null
  const finals = finalsForDisplay(session.finals)
  const list = sessionBusinessesPath(lang, session.sessionId)
  return (
    <section className="b-block" aria-labelledby="sx-topics-h">
      <div className="b-block-head">
        <div>
          <h2 id="sx-topics-h">{m.sessionPage.topicsTitle}</h2>
          <p className="b-sub">{sub}</p>
        </div>
      </div>
      <div className="sx-topic-acc">
        {top.map((f, i) => {
          const own = finals.filter((x) => x.topicFields.includes(f.id))
          const isOpen = open[f.id] ?? i === 0
          return (
            <RdAccordion
              key={f.id}
              id={`sx-topic-${f.id}`}
              count={m.sessionPage.businesses(f.businesses)}
              title={pick(f.label, lang)}
              icon={<TopicIcon id={f.id} />}
              open={isOpen}
              onToggle={() => setOpen((x) => ({ ...x, [f.id]: !isOpen }))}
            >
              {own.length > 0 ? (
                <ul className="sx-topic-items" aria-label={m.rd.topicAcc.finalsLabel}>
                  {own.map((x) => (
                    <TopicFinal key={`${x.businessId}-${x.draft?.number ?? ''}`} f={x} />
                  ))}
                </ul>
              ) : (
                <p className="rd-small">{m.rd.topicAcc.finalsNone}</p>
              )}
              <p className="sx-topic-more">
                <Link className="btn btn-secondary" href={`${list}?thema=${encodeURIComponent(f.id)}`}>
                  {m.rd.topicAcc.all(f.businesses)} <span aria-hidden="true">→</span>
                </Link>
              </p>
            </RdAccordion>
          )
        })}
      </div>
      <p className="sx-topic-all">
        <Link href={list}>
          {m.rd.list.title(sessionTitle(session, lang, m))} <span aria-hidden="true">→</span>
        </Link>
      </p>
    </section>
  )
}

// Eintrag im Aufklapper: Schlussabstimmung, Nummer, Titel des Erlasses, Ergebnis je Rat in Worten
function TopicFinal({ f }: { f: SessionBothFinal }) {
  const { lang, m } = useI18n()
  const title = pick(f.draft?.title, lang).trim() || pick(f.title, lang).trim()
  const outcomes = finalOutcomes(f)
  const same = outcomes.length === 2 && outcomes[0].outcome === outcomes[1].outcome
  const foot = same ? m.sessionPage.outcomeIn[outcomes[0].outcome].both : outcomes.map((o) => m.sessionPage.outcomeIn[o.outcome][COUNCIL[o.council]]).join(', ')
  return (
    <li className="sx-topic-item">
      <span className="tag tag-outline sx-topic-type">{m.voteType.final}</span>
      {f.number && <span className="rd-small num">{f.number}</span>}
      <Link className="sx-topic-t" href={businessPath(lang, f.businessId)}>
        {title}
      </Link>
      {foot && <span className="sx-topic-res">{cap(foot)}</span>}
    </li>
  )
}
