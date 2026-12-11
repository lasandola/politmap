import type { CouncilKey, SessionBoth } from '../data/types'
import { formatDateTime, formatDay, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { councilsOf, latestDownload } from '../lib/combined'
import { reportPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Session beider Räte (/de/5216/, 11.12.2026): Ziel von «Bilanz» im Kopf und von a.home-cta.
// Erster Stand: Kopf mit Datenstand und Faktenzeile, die Räte mit Link zu ihrer Bilanz. Der Inhalt
// nach Tafel IASession folgt (PLAN M3.17, Schritt 2). Alle Zahlen aus session-<id>.json.
export function SessionPage({ session }: { session: SessionBoth }) {
  const { lang, m } = useI18n()
  const title = sessionTitle(session, lang, m)
  const councils = councilsOf(session)
  const fetched = latestDownload(session)
  const total = m.sessionPage.businesses(session.businesses.total)
  const nr = session.councils.nr
  const sr = session.councils.sr
  const lead = nr && sr ? m.sessionPage.lead(total, nr.businesses, sr.businesses, session.businesses.both) : m.sessionPage.leadOne(m.council[COUNCIL[councils[0]]], total)

  return (
    <main className="page bilanz session-page wrap" id="main">
      <section className="b-head bk-head" aria-labelledby="s-h">
        <Breadcrumbs items={[{ label: title }]} />
        <p className="kicker sx-kicker">{m.sessionPage.kicker(formatDay(session.start, m, true), formatDay(session.end, m, true))}</p>
        <h1 id="s-h" className="bk-h1">
          {title}
        </h1>
        {/* Klasse kpis: Überwachung und Vorrendern verlangen hier mindestens eine Ziffer (a.home-cta führt her) */}
        <div className="kpis sx-kpis" role="group" aria-label={title}>
          <p className="sx-lead">{lead}</p>
        </div>
        <p className="data-status">
          <span className="badge status">{session.status === 'provisional' ? m.status.provisional : m.status.final}</span>
          {fetched && (
            <span>
              {m.status.asOf} <time dateTime={fetched}>{formatDateTime(fetched, m)}</time>
            </span>
          )}
        </p>
      </section>

      <section className="b-block" aria-labelledby="sx-councils-h">
        <div className="b-block-head">
          <div>
            <h2 id="sx-councils-h">{m.sessionPage.councils}</h2>
          </div>
        </div>
        <div className="sx-councils">
          {councils.map((c) => {
            const x = session.councils[c]!
            return (
              <article key={c} className="biz-card sx-council">
                <h3>{m.council[COUNCIL[c]]}</h3>
                <p className="sx-note">
                  {m.sessionPage.counted(x.totals.counted)}
                  <span aria-hidden="true"> · </span>
                  {m.sessionPage.businesses(x.businesses)}
                </p>
                <Link className="sx-link" href={reportPath(lang, c, String(session.sessionId))}>
                  {m.sessionPage.toCouncil[COUNCIL[c]]} →
                </Link>
              </article>
            )
          })}
        </div>
      </section>
    </main>
  )
}
