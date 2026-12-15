import { useMemo, useState } from 'react'
import type { CouncilKey, GroupCode, SessionBoth, SessionReport } from '../data/types'
import { formatDay, formatDayRange, formatDayShort, formatFetched, listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Sep, StatusBadge, fetchedParts } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { RdHero, RdSection, TopicChips } from '../layout/RdParts'
import { type ListCouncil, type ListItem, businessList, sortList } from '../lib/businessList'
import { latestDownload } from '../lib/combined'
import { standDate, standLine } from '../lib/dataStatus'
import { abbrs } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { businessPath, sectionPath, sessionPagePath, useSearchParam } from '../lib/route'
import { textMatches } from '../lib/search'
import { sessionTitle } from '../lib/sessions'
import { finalSide } from '../lib/sessionView'
import { useTopicParam } from '../lib/topics'
import { type Load, useReport } from '../lib/useReport'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const PAGE = 20 // Karten pro Schritt («Weitere … zeigen»), nur Anzeige

// Geschäfte der Session beider Räte (/de/5216/businesses/, Redesign 15.12.2026, Tafel DSGeschaefte):
// zuerst die abgeschlossenen (Schlussabstimmung in beiden Räten), dann die übrigen, Standard «Meiste
// Abstimmungen» (beide Räte zusammen), umstellbar auf «Neueste zuerst». Grundlage sind die Berichte
// beider Räte; gezählt wird nur, wie viele Abstimmungen pro Geschäft und Rat im Bericht stehen.
export function BusinessesPage({ session }: { session: SessionBoth }) {
  const { m } = useI18n()
  const nr = useReport(session.reports.nr ?? null)
  const sr = useReport(session.reports.sr ?? null)
  const loads = [nr, sr].filter((x): x is Load<SessionReport> => x !== null)
  if (loads.some((x) => x.state === 'error')) return <p className="state wrap">{m.state.error}</p>
  if (loads.some((x) => x.state === 'loading'))
    return (
      <p className="state wrap" aria-busy="true">
        {m.rd.list.loading}
      </p>
    )
  const reports = loads.flatMap((x) => (x.state === 'ready' ? [x.data] : []))
  return <BusinessesBody session={session} reports={reports} />
}

function BusinessesBody({ session, reports }: { session: SessionBoth; reports: SessionReport[] }) {
  const { lang, m } = useI18n()
  const scope = String(session.sessionId)
  const title = sessionTitle(session, lang, m)
  const [query, setQuery] = useSearchParam('q')
  const [orderParam, setOrder] = useSearchParam('order')
  const [councilParam, setCouncil] = useSearchParam('rat')
  const [topicParam, setTopic] = useTopicParam()
  const [shownCount, setShownCount] = useState(PAGE)
  const order = orderParam === 'new' ? 'new' : 'most'
  const councilSel: CouncilKey | null = councilParam === 'nr' || councilParam === 'sr' ? councilParam : null
  const topic = session.topicFields.find((t) => t.id === topicParam) ?? null
  const byCouncil = (c: CouncilKey) => reports.find((r) => r.council === COUNCIL[c])
  const list = useMemo(
    () => businessList(reports.map((r) => ({ council: (r.council === 'NR' ? 'nr' : 'sr') as CouncilKey, report: r }))),
    [reports],
  )
  const q = query.trim()
  const filtered = sortList(list, order).filter((x) => {
    if (councilSel && !x.councils.some((c) => c.council === councilSel)) return false
    if (topic && !topic.items.includes(x.businessId)) return false
    return !q || textMatches([x.number ?? '', pick(x.title, lang)].join(' '), q)
  })
  const done = filtered.filter((x) => x.finalBoth)
  const open = filtered.filter((x) => !x.finalBoth)
  const provisional = session.status === 'provisional'
  const fetched = latestDownload(session)
  const stand = standLine(
    (['nr', 'sr'] as const).flatMap((c) => {
      const r = byCouncil(c)
      const d = r ? standDate(r, m) : null
      return d ? [{ council: m.council[COUNCIL[c]], date: d }] : []
    }),
    m,
  )
  const topicNames = new Map(session.topicFields.map((t) => [t.id, pick(t.label, lang)]))
  const filtering = q !== '' || topic !== null || councilSel !== null

  usePageHead({
    lang,
    path: `${scope}/businesses/`,
    title: [m.rd.list.title(title), m.brand].join(' · '),
    description: m.rd.list.lead(session.businesses.total, !provisional),
    noindex: filtering || order !== 'most',
  })

  const card = (x: ListItem) => (
    <BusinessCard
      key={x.businessId}
      item={x}
      scope={scope}
      councilSel={councilSel}
      topics={x.topicFields.flatMap((id) => (topicNames.has(id) ? [{ id, label: topicNames.get(id)! }] : []))}
      report={byCouncil}
    />
  )

  return (
    <main className="page rd-page businesses-page" id="main">
      <RdHero
        id="list-h1"
        crumbs={[{ label: title, href: sessionPagePath(lang, scope) }, { label: m.rd.biz.crumb }]}
        chips={
          <>
            <span className="tag tag-outline">{`${m.rd.list.both} · ${formatDayRange(session.start, session.end, m)}`}</span>
            {fetched && (
              <p className="data-status rd-status">
                <StatusBadge provisional={provisional} />
                <span>
                  {stand && (
                    <>
                      {stand}
                      <Sep />
                    </>
                  )}
                  {fetchedParts(stand ? m.status.fetched : m.status.fetchedStart, <time dateTime={fetched}>{formatFetched(fetched)}</time>)}
                </span>
              </p>
            )}
          </>
        }
        title={m.rd.list.title(title)}
      >
        <p className="rd-lead-sub rd-lead-l">{m.rd.list.lead(session.businesses.total, !provisional)}</p>
      </RdHero>

      <div className="wrap rd-filters-wrap">
        <div className="rd-filters" role="group" aria-label={m.votes.filters}>
          <label className="rd-field rd-search">
            <span className="visually-hidden">{m.rd.list.search}</span>
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="M16 16l4.5 4.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <input type="search" value={query} placeholder={`${m.rd.list.search}${m.punct.colon}${m.rd.list.searchPlaceholder}`} onChange={(e) => setQuery(e.target.value)} />
          </label>
          {session.topicFields.length > 0 && (
            <label className="rd-field">
              <span className="visually-hidden">{m.rd.list.topic}</span>
              <select value={topic?.id ?? ''} onChange={(e) => setTopic(e.target.value || null)}>
                <option value="">{m.topics.all}</option>
                {session.topicFields.map((t) => (
                  <option key={t.id} value={t.id}>{`${pick(t.label, lang)} (${t.businesses})`}</option>
                ))}
              </select>
            </label>
          )}
          <label className="rd-field">
            <span className="visually-hidden">{m.rd.list.order}</span>
            <select value={order} onChange={(e) => setOrder(e.target.value === 'new' ? 'new' : '')}>
              <option value="most">{m.rd.list.orderMost}</option>
              <option value="new">{m.rd.list.orderNew}</option>
            </select>
          </label>
          <div className="rd-seg" role="radiogroup" aria-label={m.rd.list.councils}>
            {([null, 'nr', 'sr'] as const).map((c) => (
              <button key={c ?? 'both'} type="button" role="radio" className={`rd-seg-item${councilSel === c ? ' is-on' : ''}`} aria-checked={councilSel === c} onClick={() => setCouncil(c ?? '')}>
                {c ? m.council[COUNCIL[c]] : m.rd.list.both}
              </button>
            ))}
          </div>
        </div>
        <p className="rd-status-line" aria-live="polite">
          {m.rd.list.shown(filtered.length, list.length)}
          {filtering && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setQuery('')
                setTopic(null)
                setCouncil('')
              }}
            >
              {m.votes.reset}
            </button>
          )}
        </p>
      </div>

      <RdSection id="abgeschlossen" title={m.rd.list.doneTitle} sub={m.rd.list.doneSub}>
        {done.length ? (
          <ul className="rd-cards">{done.map(card)}</ul>
        ) : (
          <p className="rd-empty status-open">
            {m.rd.list.doneNone}
            {provisional && ` ${m.rd.list.lastDay(formatDay(session.end, m, true))}`}
          </p>
        )}
      </RdSection>

      <RdSection id="in-beratung" title={`${m.rd.list.openTitle} · ${open.length}`} sub={m.rd.list.openSub(order === 'most')} share>
        {open.length === 0 && <p className="state">{m.rd.list.none}</p>}
        <ul className="rd-cards">{open.slice(0, shownCount).map(card)}</ul>
        {open.length > shownCount && (
          <p className="rd-more">
            <button type="button" className="btn btn-primary" onClick={() => setShownCount((n) => n + PAGE)}>
              {m.rd.list.more(Math.min(PAGE, open.length - shownCount))}
            </button>
          </p>
        )}
      </RdSection>
    </main>
  )
}

function BusinessCard({
  item,
  scope,
  councilSel,
  topics,
  report,
}: {
  item: ListItem
  scope: string
  councilSel: CouncilKey | null
  topics: { id: string; label: string }[]
  report: (c: CouncilKey) => SessionReport | undefined
}) {
  const { lang, m } = useI18n()
  const d = formatDayShort(item.last.slice(0, 10), m)
  const councils = item.councils.filter((c) => !councilSel || c.council === councilSel)
  const title = pick(item.title, lang).trim()
  return (
    <li className="card rd-bcard">
      <div className="rd-bcard-main">
        <TopicChips topics={topics} max={2} />
        <p className="rd-bcard-meta">{[item.number, m.rd.list.lastVoted(`${d.weekday} ${d.date}`, item.last.slice(11, 16))].filter(Boolean).join(' · ')}</p>
        <h3 className="rd-bcard-t">
          <Link className="rd-stretch" href={businessPath(lang, item.businessId)}>
            {title}
          </Link>
        </h3>
      </div>
      <ul className="rd-bcard-councils">
        {councils.map((c) => (
          <CouncilLine key={c.council} c={c} scope={scope} number={item.number} report={report(c.council)} />
        ))}
      </ul>
    </li>
  )
}

function CouncilLine({ c, scope, number, report }: { c: ListCouncil; scope: string; number: string | null; report: SessionReport | undefined }) {
  const { lang, m } = useI18n()
  const href = `${sectionPath(lang, 'votes', c.council, scope)}${number ? `?q=${encodeURIComponent(number)}` : ''}`
  let key = m.rd.list.noKey
  if (c.key) {
    const groups = report?.groups ?? []
    const side = finalSide(c.key, groups)
    const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
    const parts = [`${m.voteType[c.key.voteType]} ${m.sessionPage.result(c.key.result.yes, c.key.result.no)}, ${m.vote[c.key.result.outcome]}`]
    if (side.outcome === 'accepted' && side.opposite.length) parts.push(m.sessionPage.against(names(side.opposite)))
    if (side.outcome === 'rejected' && side.opposite.length) parts.push(m.sessionPage.for(names(side.opposite)))
    key = parts.join(' · ')
  }
  return (
    <li className="rd-cline">
      <span className="tag tag-outline rd-ctag">{m.council[COUNCIL[c.council]]}</span>
      <Link className="rd-clink" href={href}>
        {m.businessPage.votes(c.votes)}
      </Link>
      <span className="rd-ckey">{key}</span>
    </li>
  )
}

// Seite ohne Datei der Session beider Räte
export function BusinessesMissing({ sessionId }: { sessionId: string }) {
  const { lang, m } = useI18n()
  usePageHead({ lang, path: `${sessionId}/businesses/`, title: [m.rd.biz.crumb, m.brand].join(' · '), description: m.rd.list.missing, noindex: true })
  return (
    <main className="page wrap" id="main">
      <Breadcrumbs items={[{ label: m.rd.biz.crumb }]} />
      <p className="state">{m.rd.list.missing}</p>
    </main>
  )
}
