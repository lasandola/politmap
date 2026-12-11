import type { BusinessAcross } from '../data/types'
import { formatDateTime, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { sectionPath, sessionPagePath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'

// Geschäft über Räte und Sessionen (/de/business/<id>/, 11.12.2026). Erster Stand: amtlicher Titel,
// Datenstand und die Stationen (Rat und Session) mit Anzahl Abstimmungen. Der Inhalt nach Tafel
// IAGeschaeft folgt (PLAN M3.17, Schritt 6). Alles aus der Schale businesses/<k>.json.
export function BusinessPage({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const b = item.business
  const number = b.number ?? String(item.businessId)
  const last = item.stations.at(-1)
  const source = item.stations.filter((s) => s.report === item.source.report).at(-1) ?? last
  const crumbs = [
    ...(last ? [{ label: sessionTitle(last, lang, m), href: sessionPagePath(lang, last.sessionId) }] : []),
    { label: m.crumbs.business(number) },
  ]
  return (
    <main className="page bilanz business-page wrap" id="main">
      <section className="b-head" aria-labelledby="biz-h1">
        <Breadcrumbs items={crumbs} />
        <p className="kicker">{[b.number, b.type ? pick(b.type.label, lang) : ''].filter(Boolean).join(' · ')}</p>
        <h1 id="biz-h1">{pick(b.title, lang).trim()}</h1>
        {source && (
          <p className="data-status">
            {m.status.asOf} <time dateTime={source.downloadedAt}>{formatDateTime(source.downloadedAt, m)}</time>
          </p>
        )}
      </section>

      {item.stations.length > 0 && (
        <section className="b-block" aria-labelledby="biz-stations-h">
          <div className="b-block-head">
            <div>
              <h2 id="biz-stations-h">{m.businessPage.stations}</h2>
            </div>
          </div>
          <ul className="biz-stations">
            {item.stations.map((s) => (
              <li key={s.report}>
                <span className="biz-station-name">
                  {m.council[s.council === 'nr' ? 'NR' : 'SR']}
                  <span aria-hidden="true"> · </span>
                  {sessionTitle(s, lang, m)}
                </span>
                <span className="biz-station-count">{m.businessPage.votes(s.votes.length)}</span>
                <Link href={sectionPath(lang, 'votes', s.council, String(s.sessionId))}>{m.businessPage.toList} →</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  )
}
