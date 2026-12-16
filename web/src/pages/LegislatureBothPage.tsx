import { useMemo } from 'react'
import type { CouncilKey, LegislatureBoth, LegislatureBothSession, ScopeIndex, SessionHead } from '../data/types'
import { formatDay, formatMonthYear, listJoin, pct, pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { StandCapsule } from '../layout/StandCapsule'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { ScopePills } from '../layout/ScopePills'
import { NumLink } from '../layout/NumLink'
import { councilsOf } from '../lib/combined'
import { abbrs, orderedGroups } from '../lib/groups'
import { SESSION_TYPE_SPECIAL } from '../lib/nuggets'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { useStandHeads } from '../lib/standHeads'
import { type CouncilSlug, legBusinessesPath, reportPath, sectionPath, sessionPagePath, splitSessionId } from '../lib/route'
import { filterSearch } from '../lib/voteFilter'
import { finalsByPattern } from '../lib/legFinals'
import { legSessionLine } from '../lib/sessionView'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { CouncilPatternCard } from '../viz/CouncilPatternCard'
import { LegislaturNugget } from '../viz/NuggetPlaces'
import { PatternGlyph } from '../viz/PatternGlyph'
import type { IndexedSession } from '../viz/Timeline'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Legislatur beider Räte (/de/leg52/): roter Kopf mit der
// häufigsten Mehrheit je Rat als weisse Karten, die Muster je Rat mit Säulen Session für Session und
// Häppchen «Legislatur», die Schlussabstimmungen Session für Session, Weiter. Muster und Mehrheiten
// bleiben pro Rat (Rats-Index); übrige Zahlen aus legislature-<n>.json.
export function LegislatureBothPage({ data, sessions }: { data: LegislatureBoth; sessions: IndexedSession[] }) {
  const { lang, m } = useI18n()
  const title = pick(data.title, lang).trim() || m.scope.legislatureN(data.legislature)
  const councils = councilsOf(data)
  const total = m.sessionPage.businesses(data.businesses.total)
  const nr = data.councils.nr
  const sr = data.councils.sr
  const lead = nr && sr ? m.legBoth.lead(total, nr.businesses, sr.businesses, data.businesses.both) : councils.length ? m.legBoth.leadOne(m.council[COUNCIL[councils[0]]], total) : ''
  const [leadA, ...leadB] = lead.split(total)
  const provisional = data.status === 'provisional'
  const hubs = useHubs(data.legislature, data.reports)
  const k = Math.max(0, ...hubs.map((h) => Math.min(4, h.patterns.items.length)))
  const newest = data.sessions.at(-1)
  // Schlussabstimmungen je Rat nach den gezeigten Mustern seiner Karte (ohne finalVotes kein Block)
  const finalsOf = (h: Hub) => {
    const c: CouncilKey = h.council === 'NR' ? 'nr' : 'sr'
    const rows = finalsByPattern(data.sessions, c, h.patterns.items.slice(0, 4))
    const byId = new Map(data.sessions.map((s) => [s.sessionId, s]))
    return rows?.map((r) => {
      const s = byId.get(r.sessionId)
      return { key: String(r.sessionId), title: s ? sessionTitle(s, lang, m) : String(r.sessionId), slots: r.slots, provisional: s?.status === 'provisional' }
    })
  }
  // Datenstand im Kopf wie auf allen Seiten: je Rat Sitzungstage aus seiner jüngsten Session
  const standHeads = useStandHeads(
    Object.fromEntries(
      councils.flatMap((c) => {
        const x = data.councils[c]
        const src = data.source[c]
        const last = data.sessions.filter((s) => s.councils.includes(c)).at(-1)
        return x && src ? [[c, { status: x.status, downloadedAt: src.downloadedAt, end: x.end, session: last ? `${c}-${last.sessionId}` : null }]] : []
      }),
    ),
  )

  usePageHead({
    lang,
    path: `leg${data.legislature}/`,
    title: [title, m.brand].join(' · '),
    description: withStand(lead, standHeads, m),
  })

  return (
    <main className="page rd-page leg-both-page" id="main">
      <PageHero
        id="s-h"
        crumbs={[{ label: title }]}
        tags={
          <>
            <span className="tag tag-outline">{provisional ? m.legBoth.bilanzKickerSince(formatMonthYear(data.start, m)) : m.legBoth.bilanzKicker(formatMonthYear(data.start, m), formatMonthYear(data.end, m))}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={title}
        lead={
          // Klasse kpis wie auf der Session-Seite: mindestens eine Ziffer (Vorrendern, Überwachung)
          <div className="kpis sx-kpis" role="group" aria-label={title}>
            <p className="sx-lead rd-lead">
              {leadB.length ? (
                <>
                  {leadA}
                  <strong>
                    <Link href={legBusinessesPath(lang, data.legislature)}>{total}</Link>
                  </strong>
                  {leadB.join(total)}
                </>
              ) : (
                lead
              )}
            </p>
          </div>
        }
        aside={hubs.length > 0 ? <HeroCards hubs={hubs} /> : undefined}
      >
        <ScopePills sessions={sessions} scope={`leg${data.legislature}`} legislature={data.legislature} />
      </PageHero>

      {hubs.length > 0 && (
        <PageSection id="patterns" title={m.legBoth.patternsTitle(k)} sub={m.legBoth.patternsSub}>
          <div className={`rd-council-grid${hubs.length > 1 ? ' two' : ''}`}>
            {hubs.map((h) => (
              <CouncilPatternCard
                key={h.council}
                council={m.council[h.council]}
                showCouncil
                groups={orderedGroups(h.report)}
                items={h.patterns.items}
                counted={h.counted}
                perSession={h.perSession}
                sessions={h.leg.sessions}
                hrefOf={(id) => {
                  const { council, scope } = splitSessionId(id)
                  return reportPath(lang, council, scope)
                }}
                minVotes={h.minVotes}
                countHref={(majority) => `${sectionPath(lang, 'votes', h.council === 'NR' ? 'nr' : 'sr', `leg${data.legislature}`)}${filterSearch({ majority })}`}
                finals={finalsOf(h)}
                sessionCountHref={(id, majority) => {
                  const { council, scope } = splitSessionId(id)
                  return `${sectionPath(lang, 'votes', council, scope)}${filterSearch({ majority })}`
                }}
              />
            ))}
          </div>
          {councils.length > 0 && <LegislaturNugget council={COUNCIL[councils[0]]} legislature={data.legislature} />}
        </PageSection>
      )}

      <Sessions data={data} />

      <PageSection id="next" title={m.bilanz.nextTitle} share={false} className="rd-next">
        <div className="rd-btns">
          {newest && (
            <Link className="btn btn-primary" href={sessionPagePath(lang, newest.sessionId)}>
              {sessionTitle(newest, lang, m)} <span aria-hidden="true">→</span>
            </Link>
          )}
          <Link className="btn btn-secondary" href={legBusinessesPath(lang, data.legislature)}>
            {m.rd.legList.toLeg} <span aria-hidden="true">→</span>
          </Link>
          {councils.map((c) => (
            <Link key={c} className="btn btn-tertiary" href={reportPath(lang, c, `leg${data.legislature}`)}>
              {m.legBoth.toCouncilCta[COUNCIL[c]]} <span aria-hidden="true">→</span>
            </Link>
          ))}
        </div>
      </PageSection>
    </main>
  )
}

// Muster einer Legislatur eines Rats: aus dem Rats-Index (index-<rat>.json), Fraktionen und Sitze aus
// dem Kopf des Legislaturberichts dieses Rats. Die Seite zählt nichts nach; ohne Muster kein Rat.
type IndexLeg = ScopeIndex['legislatures'][number]
interface Hub {
  council: 'NR' | 'SR'
  leg: IndexLeg
  counted: number
  patterns: NonNullable<IndexLeg['patterns']>
  perSession: NonNullable<IndexLeg['perSession']>
  report: SessionHead
  minVotes: number
}

function hubOf(council: 'NR' | 'SR', index: ScopeIndex | null | undefined, legislature: number, report: SessionHead | null): Hub | null {
  const leg = index?.legislatures.find((l) => l.number === legislature)
  const patterns = leg?.patterns
  if (!index || !leg || !report || !patterns?.items.length || !leg.counted || !leg.perSession?.length) return null
  return { council, leg, counted: leg.counted, patterns, perSession: leg.perSession, report, minVotes: index.minVotes ?? report.minVotes }
}

function useHubs(legislature: number, reports: Partial<Record<CouncilKey, string>>): Hub[] {
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrLoad = useReportHead(reports.nr ?? null)
  const srLoad = useReportHead(reports.sr ?? null)
  const nrHead = nrLoad?.state === 'ready' ? nrLoad.data : null
  const srHead = srLoad?.state === 'ready' ? srLoad.data : null
  return useMemo(
    () => [hubOf('NR', nrIndex, legislature, nrHead), hubOf('SR', srIndex, legislature, srHead)].filter((x) => x !== null),
    [nrIndex, srIndex, legislature, nrHead, srHead],
  )
}

// Kopf: je Rat die häufigste Mehrheit der Legislatur als weisse Karte (Anteil und Anzahl aus dem Index)
function HeroCards({ hubs }: { hubs: Hub[] }) {
  const { lang, m } = useI18n()
  return (
    <div className={`rd-hero-cards${hubs.length > 1 ? ' two' : ''}`}>
      {hubs.map((h) => {
        const it = h.patterns.items[0]
        const groups = orderedGroups(h.report)
        return (
          <article key={h.council} className="card card-l rd-hero-card">
            <span className="tag tag-outline">{m.council[h.council]}</span>
            <PatternGlyph groups={groups} majority={it.majority} />
            {it.share != null && <p className="rd-hero-pct num">{pct(it.share, m)}</p>}
            <p className="rd-hero-names">{listJoin(abbrs(groups, it.majority, lang), m)}</p>
            <p className="rd-small">
              <NumLink text={m.legBoth.heroOf(it.count, h.counted)} n={it.count} href={`${sectionPath(lang, 'votes', h.council === 'NR' ? 'nr' : 'sr', `leg${h.leg.number}`)}${filterSearch({ majority: it.majority })}`} />
            </p>
          </article>
        )
      })}
    </div>
  )
}

// Legislatur ohne Datei beider Räte (/de/leg99/ oder älterer Datenstand): eigene Seite mit noindex und
// den Wegen zu den Räten, die der Index für diese Legislatur nennt (wie SessionMissing)
export function LegislatureBothMissing({ legislature, councils }: { legislature: string; councils: CouncilSlug[] }) {
  const { lang, m } = useI18n()
  const title = m.legBoth.missingTitle
  usePageHead({ lang, path: `leg${legislature}/`, title: [title, m.brand].join(' · '), description: m.legBoth.missing, noindex: true })
  return (
    <main className="page bilanz session-page wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="s-h">
        <Breadcrumbs items={[{ label: title }]} />
        <h1 id="s-h" className="bk-h1">
          {title}
        </h1>
        <p className="biz-missing">{m.legBoth.missing}</p>
        {councils.map((c) => (
          <p key={c} className="biz-missing">
            <Link href={reportPath(lang, c, `leg${legislature}`)}>{m.legBoth.toCouncilCta[c === 'nr' ? 'NR' : 'SR']} →</Link>
          </p>
        ))}
        <p className="biz-missing">
          <Link href={`${import.meta.env.BASE_URL}${lang}/`}>{m.businessPage.toHome} →</Link>
        </p>
      </section>
    </main>
  )
}

// Kästchen einer Session: ein Kästchen pro Erlass in der Folge der Session-Datei, gefüllt mit Gegenstimmen
function Boxes({ opposed }: { opposed: boolean[] }) {
  return opposed.map((o, i) => <span key={i} className={`vc vc-small ${o ? 'cross' : 'one'}`} />)
}

// «Was das Parlament beschlossen hat»: eine Zeile pro Session, jede führt zur Session-Seite
function Sessions({ data }: { data: LegislatureBoth }) {
  const { m } = useI18n()
  return (
    <PageSection id="finals" title={m.sessionPage.finalsTitle} sub={data.sessions.length > 0 ? m.legBoth.finalsSub : undefined} tone="grey">
      {data.sessions.length ? (
        <ol className="lx-rows card card-l rd-finals">
          {data.sessions.map((s) => (
            <SessionRow key={s.sessionId} s={s} />
          ))}
        </ol>
      ) : (
        <p className="sx-empty">{m.legBoth.finalsEmpty}</p>
      )}
    </PageSection>
  )
}

function SessionRow({ s }: { s: LegislatureBothSession }) {
  const { lang, m } = useI18n()
  const line = legSessionLine(s, SESSION_TYPE_SPECIAL)
  const text =
    line.kind === 'finals'
      ? m.legBoth.rowFinals(m.sessionPage.erlasse(line.entries), line.opposed)
      : line.kind === 'running'
        ? m.legBoth.rowRunning(formatDay(line.end, m, true), line.finalsAtEnd)
        : m.legBoth.rowNone
  // Die Kästchen sagen dasselbe wie der Text daneben: für Screenreader nur der Text
  return (
    <li>
      <Link className="lx-row" href={sessionPagePath(lang, s.sessionId)}>
        <span className="lx-sn">{sessionTitle(s, lang, m)}</span>
        <span className="lx-sq" aria-hidden="true">
          <Boxes opposed={s.opposed} />
        </span>
        <span className="lx-st">
          <span className="visually-hidden">{m.punct.colon}</span>
          {text}
        </span>
        <span className="lx-go" aria-hidden="true">
          {m.legBoth.toSession} →
        </span>
      </Link>
    </li>
  )
}
