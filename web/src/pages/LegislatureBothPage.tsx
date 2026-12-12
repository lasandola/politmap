import type { CouncilKey, LegislatureBoth, LegislatureBothSession } from '../data/types'
import { formatDay, formatFetched, listJoin, pick, useI18n } from '../i18n'
import { Sep, StatusBadge, fetchedParts } from '../layout/DataStatus'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { councilsOf, latestDownload } from '../lib/combined'
import { SESSION_TYPE_SPECIAL } from '../lib/nuggets'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, reportPath, sessionPagePath } from '../lib/route'
import { legSessionLine, legSessionsState } from '../lib/sessionView'
import { sessionTitle } from '../lib/sessions'
import { LegislaturNugget, RaeteNugget } from '../viz/NuggetPlaces'
import { LegislaturePatterns } from '../viz/LegislaturePatterns'
import { CouncilCards, MajorityStat, MostStat, Topics } from './SessionPage'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Legislatur beider Räte (/de/leg52/, Tafeln StandLegislaturBeide und StandLegislaturBeideMobil,
// 12.12.2026): Kopf, drei Aussagen mit Häppchen «Legislatur», die häufigsten Mehrheiten je Rat mit
// Häppchen «Fraktion», Beschlüsse Session für Session, häufigste
// Themen, die Räte mit Häppchen «Zwei Räte». Gleiche Bausteine wie die Session-Seite. Alle Zahlen aus
// legislature-<n>.json; Muster und Mehrheiten bleiben pro Rat.
export function LegislatureBothPage({ data }: { data: LegislatureBoth }) {
  const { lang, m } = useI18n()
  const title = pick(data.title, lang).trim() || m.scope.legislatureN(data.legislature)
  const councils = councilsOf(data)
  const fetched = latestDownload(data)
  const total = m.sessionPage.businesses(data.businesses.total)
  const nr = data.councils.nr
  const sr = data.councils.sr
  const lead = nr && sr ? m.legBoth.lead(total, nr.businesses, sr.businesses, data.businesses.both) : councils.length ? m.legBoth.leadOne(m.council[COUNCIL[councils[0]]], total) : ''
  const [leadA, ...leadB] = lead.split(total)
  const provisional = data.status === 'provisional'
  const badge = provisional ? m.status.provisional : m.status.final
  const state = legSessionsState(data.sessions)

  usePageHead({
    lang,
    path: `leg${data.legislature}/`,
    title: [title, m.brand].join(' · '),
    description: provisional && fetched ? `${lead} (${badge}, ${m.status.fetched(formatFetched(fetched))})` : lead,
  })

  return (
    <main className="page bilanz session-page leg-both-page wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="s-h">
        <Breadcrumbs items={[{ label: title }]} />
        <p className="kicker sx-kicker">{provisional ? m.legBoth.kickerSince(formatDay(data.start, m, true)) : m.legBoth.kicker(formatDay(data.start, m, true), formatDay(data.end, m, true))}</p>
        <h1 id="s-h" className="bk-h1">
          {title}
        </h1>
        {/* Klasse kpis wie auf der Session-Seite: mindestens eine Ziffer (Vorrendern) */}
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
        <p className="data-status">
          <StatusBadge provisional={provisional} />{' '}
          <span>
            {state.count > 0 && (
              <>
                {m.legBoth.sessions(state.count, state.running)}
                {fetched && <Sep />}
              </>
            )}
            {fetched && fetchedParts(state.count > 0 ? m.status.fetched : m.status.fetchedStart, <time dateTime={fetched}>{formatFetched(fetched)}</time>)}
          </span>
        </p>
      </section>

      <section className="b-block" aria-labelledby="sx-stats-h">
        <div className="b-block-head">
          <div>
            <h2 id="sx-stats-h">{m.legBoth.statsTitle}</h2>
          </div>
        </div>
        <div className="sx-stats">
          <FinalsStat data={data} councils={councils} />
          <MostStat session={data} councils={councils} />
          <MajorityStat session={data} councils={councils} />
        </div>
        {councils.length > 0 && <LegislaturNugget council={COUNCIL[councils[0]]} legislature={data.legislature} />}
      </section>

      <LegislaturePatterns legislature={data.legislature} reports={data.reports} />

      <Sessions data={data} />

      <Topics session={data} sub={m.legBoth.topicsSub(data.businesses.total, councils.length > 1)} />

      {councils.length > 0 && (
        <section className="b-block" aria-labelledby="sx-councils-h">
          <div className="b-block-head">
            <div>
              <h2 id="sx-councils-h">{m.sessionPage.councilsTitle}</h2>
              <p className="b-sub">{m.legBoth.councilsSub}</p>
            </div>
          </div>
          <RaeteNugget nr={data.reports.nr} sr={data.reports.sr} />
          <CouncilCards
            session={data}
            councils={councils}
            cta={(c) => ({ href: reportPath(lang, c, `leg${data.legislature}`), label: m.legBoth.toCouncilCta[COUNCIL[c]] })}
          />
        </section>
      )}
    </main>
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

// «Schlussabstimmungen»: Anzahl Erlasse, eine Zeile pro Session (Leinwand 12.12.: horizontal), je Erlass ein Kästchen
function FinalsStat({ data, councils }: { data: LegislatureBoth; councils: CouncilKey[] }) {
  const { lang, m } = useI18n()
  const { entries, opposed } = data.finalsSummary
  const per = councils.flatMap((c) => {
    const n = data.finalsSummary[c]
    return n != null ? [m.sessionPage.finalsIn[COUNCIL[c]](n)] : []
  })
  // Zeile ohne Kästchen: Strich für eine abgeschlossene Session ohne Schlussabstimmung, gestrichelt
  // für die laufende Session (Schlussabstimmungen können noch folgen)
  const kinds = data.sessions.map((s) => (s.opposed.length ? 'boxes' : legSessionLine(s, SESSION_TYPE_SPECIAL).kind === 'running' ? 'running' : 'none'))
  return (
    <article className="biz-card sx-stat">
      <p className="field-label">{m.sessionPage.finalsLabel}</p>
      <p className="kpi-value sx-kpi">{m.sessionPage.erlasse(entries)}</p>
      {entries > 0 ? (
        <>
          <div className="lx-cols" role="img" aria-label={m.legBoth.colsAria(entries, opposed, data.sessions.length)}>
            {data.sessions.map((s, i) => (
              <span key={s.sessionId} className={`lx-col${s.opposed.length ? '' : ` ${kinds[i]}`}`} title={sessionTitle(s, lang, m)}>
                <Boxes opposed={s.opposed} />
              </span>
            ))}
          </div>
          <p className="sx-note">
            {m.sessionPage.finalsNote(listJoin(per, m))} {m.legBoth.colsNote}
            {kinds.includes('none') && ` ${m.legBoth.colsNone}`}
            {kinds.includes('running') && ` ${m.legBoth.colsRunning}`} {m.sessionPage.finalsOpposed(opposed)}
          </p>
        </>
      ) : (
        <p className="sx-note">{m.legBoth.finalsNone}</p>
      )}
    </article>
  )
}

// «Was das Parlament beschlossen hat»: eine Zeile pro Session, jede führt zur Session-Seite
function Sessions({ data }: { data: LegislatureBoth }) {
  const { m } = useI18n()
  return (
    <section className="b-block" aria-labelledby="sx-finals-h">
      <div className="b-block-head">
        <div>
          <h2 id="sx-finals-h">{m.sessionPage.finalsTitle}</h2>
          {data.sessions.length > 0 && <p className="b-sub">{m.legBoth.finalsSub}</p>}
        </div>
      </div>
      {data.sessions.length ? (
        <ol className="lx-rows">
          {data.sessions.map((s) => (
            <SessionRow key={s.sessionId} s={s} />
          ))}
        </ol>
      ) : (
        <p className="sx-empty">{m.legBoth.finalsEmpty}</p>
      )}
    </section>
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
