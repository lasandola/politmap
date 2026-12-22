import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { useMemo } from 'react'
import type { CouncilKey, GroupCode, SessionBoth, SessionReport } from '../data/types'
import { formatDay, formatDayRange, formatDayShort, listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { StandCapsule } from '../layout/StandCapsule'
import { StatusIcon } from '../layout/StatusIcon'
import { BoldCount, TopicChips } from '../layout/RdParts'
import { type ListCouncil, type ListItem, businessList, sortList } from '../lib/businessList'
import { abbrs } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { businessPath, sectionPath, sessionPagePath, useSearchParam } from '../lib/route'
import { textMatches } from '../lib/search'
import { type IndexedSession, sessionTitle } from '../lib/sessions'
import { finalSide } from '../lib/sessionView'
import { useTopicParam } from '../lib/topics'
import { type Load, useReport } from '../lib/useReport'
import { PeriodPicker } from '../layout/PeriodPicker'
import { Segments } from '../layout/Pop'
import { Nugget, SchlussFigure } from '../viz/Nugget'
import { TopicPick } from '../viz/Topics'
import { ErrorState, EmptyState } from '../layout/States'
import { useKept } from '../lib/keep'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const PAGE = 8 // Karten zu Beginn (Tafel DSGeschaefte), «Weitere n zeigen» zeigt alle übrigen; nur Anzeige

// Geschäfte der Session beider Räte (/de/5216/businesses/):
// zuerst die abgeschlossenen (Schlussabstimmung in beiden Räten), dann die übrigen, Standard «Meiste
// Abstimmungen» (beide Räte zusammen), umstellbar auf «Neuste zuerst». Grundlage sind die Berichte
// beider Räte; gezählt wird nur, wie viele Abstimmungen pro Geschäft und Rat im Bericht stehen.
export function BusinessesPage({ session, sessions }: { session: SessionBoth; sessions: IndexedSession[] }) {
  const { m } = useI18n()
  const nr = useReport(session.reports.nr ?? null)
  const sr = useReport(session.reports.sr ?? null)
  const loads = [nr, sr].filter((x): x is Load<SessionReport> => x !== null)
  if (loads.some((x) => x.state === 'error')) return <ErrorState wrap />
  if (loads.some((x) => x.state === 'loading'))
    return (
      <p className="state wrap" aria-busy="true">
        {m.rd.list.loading}
      </p>
    )
  const reports = loads.flatMap((x) => (x.state === 'ready' ? [x.data] : []))
  return <BusinessesBody session={session} reports={reports} sessions={sessions} />
}

function BusinessesBody({ session, reports, sessions }: { session: SessionBoth; reports: SessionReport[]; sessions: IndexedSession[] }) {
  const { lang, m } = useI18n()
  const scope = String(session.sessionId)
  const title = sessionTitle(session, lang, m)
  const [query, setQuery] = useSearchParam('q')
  const [orderParam, setOrder] = useSearchParam('order')
  const [councilParam, setCouncil] = useSearchParam('rat')
  const [topicParam, setTopic] = useTopicParam()
  const [shownCount, setShownCount] = useKept('bizlist:shown', PAGE)
  const order = orderParam === 'new' ? 'new' : 'most'
  const topic = session.topicFields.find((t) => t.id === topicParam) ?? null
  const byCouncil = (c: CouncilKey) => reports.find((r) => r.council === COUNCIL[c])
  const councilKeys = (['nr', 'sr'] as const).filter((c) => byCouncil(c))
  // Nur Räte mit Bericht in dieser Session, sonst wäre ?rat= eine Sackgasse (Review R1)
  const councilSel: CouncilKey | null = councilKeys.find((c) => c === councilParam) ?? null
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
  const topicNames = new Map(session.topicFields.map((t) => [t.id, pick(t.label, lang)]))
  // Der Rat ist kein Filter (Schalter am Titel): «Filter zurücksetzen» und der Zähler gelten für die
  // Geschäfte des gewählten Rats (Sar, 20.12.2026: Rats-Umschalter überall gleich)
  const filtering = q !== '' || topic !== null
  const inCouncil = councilSel ? list.filter((x) => x.councils.some((c) => c.council === councilSel)) : list

  usePageHead({
    lang,
    path: `${scope}/businesses/`,
    title: [m.rd.list.title(title), m.brand].join(' · '),
    description: m.rd.list.lead(session.businesses.total, !provisional),
    noindex: filtering || councilSel !== null || order !== 'most',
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
      <PageHero
        id="list-h1"
        crumbs={[{ label: title, href: sessionPagePath(lang, scope) }, { label: m.rd.biz.crumb }]}
        tags={
          <>
            <span className="tag tag-outline">{`${m.rd.list.both} · ${formatDayRange(session.start, session.end, m)}`}</span>
            <StandCapsule heads={reports} />
          </>
        }
        title={m.rd.list.title(title)}
        titleAside={councilKeys.length > 1 ? <CouncilSwitch value={councilSel} councils={councilKeys} onChange={(c) => setCouncil(c ?? '')} /> : undefined}
      >
        <p className="rd-lead-sub rd-lead-l"><BoldCount text={m.rd.list.lead(session.businesses.total, !provisional)} /></p>
        <PeriodPicker kind="businesses" sessions={sessions} scope={scope} name={title} />
      </PageHero>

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
          <TopicPick
            fields={session.topicFields.map((t) => ({ id: t.id, label: pick(t.label, lang), count: t.businesses }))}
            total={session.businesses.total}
            topic={topic?.id ?? null}
            onChange={setTopic}
            hint={m.scope.topicCountHint}
          />
          <Segments
            label={m.rd.list.order}
            value={order}
            items={[
              { value: 'most', label: m.rd.list.orderMost },
              { value: 'new', label: m.rd.list.orderNew },
            ]}
            onChange={(v) => setOrder(v === 'new' ? 'new' : '')}
          />
        </div>
        <p className="rd-status-line" aria-live="polite">
          {m.rd.list.shown(filtered.length, inCouncil.length)}
          {filtering && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setQuery('')
                setTopic(null)
              }}
            >
              {m.votes.reset}
            </button>
          )}
        </p>
      </div>

      <PageSection id="abgeschlossen" title={m.rd.list.doneTitle} sub={m.rd.list.doneSub} share={false}>
        {done.length ? (
          <ul className="rd-cards">{done.map(card)}</ul>
        ) : (
          <p className="rd-empty status-open rd-empty-ico">
            <span className="rd-empty-i" aria-hidden="true">
              <StatusIcon provisional />
            </span>
            {m.rd.list.doneNone}
            {provisional && ` ${m.rd.list.lastDay(formatDay(session.end, m, true))}`}
          </p>
        )}
        {/* Jeder Eintrag hier hat die Schlussabstimmung in beiden Räten (finalBoth) */}
        {done.length > 0 && <Nugget id="schluss" figure={() => <SchlussFigure />} />}
      </PageSection>

      <PageSection id="in-beratung" title={`${m.rd.list.openTitle} · ${open.length}`} sub={m.rd.list.openSub(order === 'most')}>
        {open.length === 0 && <EmptyState>{m.rd.list.none}</EmptyState>}
        <ul className="rd-cards">{open.slice(0, shownCount).map(card)}</ul>
        {open.length > shownCount && (
          <p className="rd-more">
            <button type="button" className="btn btn-primary" onClick={() => setShownCount(open.length)}>
              {m.rd.list.more(open.length - shownCount)}
              <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </p>
        )}
      </PageSection>
    </main>
  )
}

export function BusinessCard({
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
