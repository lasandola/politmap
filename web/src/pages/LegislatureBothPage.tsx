import { useMemo } from 'react'
import type { CouncilKey, LegislatureBoth, ScopeIndex, SessionHead } from '../data/types'
import { formatMonthYear, pct, pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { StandCapsule } from '../layout/StandCapsule'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { PeriodPicker } from '../layout/PeriodPicker'
import { NumLink } from '../layout/NumLink'
import { councilsOf, latestSource } from '../lib/combined'
import { EmbedFrame, EmbedMissing } from '../layout/Embed'
import { type ShareContext, useEmbed } from '../layout/embedSlot'
import { legPatternSentence } from '../lib/shareSentence'
import { orderedGroups } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { legStandSources, useStandHeads } from '../lib/standHeads'
import { type CouncilSlug, legBusinessesPath, reportPath, sectionPath, sessionPagePath, splitSessionId } from '../lib/route'
import { filterSearch } from '../lib/voteFilter'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { CouncilPatternCard } from '../viz/CouncilPatternCard'
import { LegislaturNugget } from '../viz/NuggetPlaces'
import { PatternGlyph } from '../viz/PatternGlyph'
import type { IndexedSession } from '../lib/sessions'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Legislatur beider Räte (/de/leg52/): roter Kopf mit der
// häufigsten Mehrheit je Rat als weisse Karten, die Muster je Rat mit Säulen Session für Session und
// Häppchen «Legislatur», Weiter. Schlussabstimmungen zeigt die Seite nicht (Sar, 20.12.2026). Muster
// und Mehrheiten bleiben pro Rat (Rats-Index); übrige Zahlen aus legislature-<n>.json.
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
  const { hubs, loading: hubsLoading } = useHubs(data.legislature, data.reports)
  const k = Math.max(0, ...hubs.map((h) => Math.min(4, h.patterns.items.length)))
  const newest = data.sessions.at(-1)
  // Datenstand im Kopf wie auf allen Seiten: je Rat Sitzungstage aus seiner jüngsten Session
  const standHeads = useStandHeads(legStandSources(data, councils))

  usePageHead({
    lang,
    path: `leg${data.legislature}/`,
    title: [title, m.brand].join(' · '),
    description: withStand(lead, standHeads, m),
  })

  // Teilen-Menü und Einbettung der Muster je Rat (M2.2)
  const embed = useEmbed()
  const share: ShareContext = {
    page: 'legislatureBoth',
    period: title,
    councils: councils.length > 1 ? m.shareMenu.both : councils.length ? m.council[COUNCIL[councils[0]]] : '',
    heads: standHeads,
    source: latestSource(data),
    note: 'legislature',
  }
  const patternsSection = hubs.length > 0 && (
    <PageSection
      id="patterns"
      title={m.legBoth.patternsTitle(k)}
      sub={m.legBoth.patternsSub}
      menu={{ ctx: share, sentence: legPatternSentence(hubs.map((h) => ({ council: h.council, groups: orderedGroups(h.report), items: h.patterns.items, counted: h.counted })), lang, m) }}
    >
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
            shares={h.report.majorityShare}
            below={h.report.belowMinimum}
            countHref={(majority) => `${sectionPath(lang, 'votes', h.council === 'NR' ? 'nr' : 'sr', `leg${data.legislature}`)}${filterSearch({ majority })}`}
            sessionCountHref={(id, majority) => {
              const { council, scope } = splitSessionId(id)
              return `${sectionPath(lang, 'votes', council, scope)}${filterSearch({ majority })}`
            }}
          />
        ))}
      </div>
      {councils.length > 0 && <LegislaturNugget council={COUNCIL[councils[0]]} legislature={data.legislature} />}
    </PageSection>
  )
  if (embed)
    return patternsSection ? (
      <EmbedFrame ctx={share} anchor={embed}>
        {patternsSection}
      </EmbedFrame>
    ) : hubsLoading ? (
      <p className="state wrap" aria-busy="true">
        {m.legBoth.loading}
      </p>
    ) : (
      <EmbedMissing />
    )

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
        titleAside={<CouncilSwitch council={null} scope={`leg${data.legislature}`} />}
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
        <PeriodPicker kind="session" sessions={sessions} scope={`leg${data.legislature}`} />
      </PageHero>

      {patternsSection}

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

// loading: Index oder Kopf eines Rats mit Bericht noch unterwegs (Einbettung: Platzhalter statt Hinweis)
function useHubs(legislature: number, reports: Partial<Record<CouncilKey, string>>): { hubs: Hub[]; loading: boolean } {
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrLoad = useReportHead(reports.nr ?? null)
  const srLoad = useReportHead(reports.sr ?? null)
  const nrHead = nrLoad?.state === 'ready' ? nrLoad.data : null
  const srHead = srLoad?.state === 'ready' ? srLoad.data : null
  const hubs = useMemo(
    () => [hubOf('NR', nrIndex, legislature, nrHead), hubOf('SR', srIndex, legislature, srHead)].filter((x) => x !== null),
    [nrIndex, srIndex, legislature, nrHead, srHead],
  )
  const pending = (id: string | undefined, index: ScopeIndex | null | undefined, load: ReturnType<typeof useReportHead>) => !!id && (index === undefined || !load || load.state === 'loading')
  return { hubs, loading: pending(reports.nr, nrIndex, nrLoad) || pending(reports.sr, srIndex, srLoad) }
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
            <p className="rd-hero-names">{majorityName(groups, it.majority, lang, m)}</p>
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
