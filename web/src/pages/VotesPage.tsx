import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { useMemo } from 'react'
import type { GroupCode, SessionReport } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { StandCapsule } from '../layout/StandCapsule'
import { BoldCount } from '../layout/RdParts'
import { councilCrumbs } from '../lib/crumbs'
import { withStand } from '../lib/dataStatus'
import { abbrs, orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { patternOfVoteIndex, patternsOf } from '../lib/patterns'
import { type CouncilSlug, sectionPath, useSearchParam } from '../lib/route'
import { textMatches } from '../lib/search'
import { sessionTitle } from '../lib/sessions'
import { aiTeaserText } from '../lib/aiTexts'
import { activeTopic, businessCount, topicChoices, topicFieldsOf, topicLabel, useTopicParam, voteInTopic } from '../lib/topics'
import { chronological } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { Link } from '../layout/Link'
import { FilterNote, useFilterParts } from '../layout/FilterNote'
import { hasVoteFilter, knownGroups, matchesVoteFilter } from '../lib/voteFilter'
import { useVoteFilter } from '../lib/useVoteFilter'
import type { IndexedSession } from '../lib/sessions'
import { VoteDays } from './VoteDays'
import { PeriodPicker } from '../layout/PeriodPicker'
import { Option, Options, PopCard, PopPill, Segments } from '../layout/Pop'
import { usePop } from '../lib/usePop'
import { TopicPick } from '../viz/Topics'
import { MajorityPattern } from '../viz/MajorityPattern'
import type { ReactNode } from 'react'
import { EmptyState } from '../layout/States'

const COUNCIL = { nr: 'NR', sr: 'SR' } as const

// Liste aller Abstimmungen einer Session: roter Kopf mit Rat zum Umschalten und Zeitraum, Filter
// (Suche, Thema, Mehrheit, Reihenfolge; Pillen statt Auswahlfelder, Entwurf ZeitraumWahl, 20.12.2026) und die Tage als Aufklapper. Jede Zeile trägt ihr
// Mehrheitsmuster selbst, darum ohne Legende. Filter in der Adresse (?q=, ?thema=, ?muster=,
// ?order=), damit sie beim Sprachwechsel bleiben; gefilterte Ansichten ohne Index. Dazu die Filter, mit denen eine Zahl auf
// ihre Abstimmungen führt (?mehrheit=, ?geschaeft=, ?gezaehlt=, ?geschlossen=, lib/voteFilter.ts).
// title: Titel der Seite aus App.tsx (wie document.title)
export function VotesPage({ report, council, scope, sessions, title }: { report: SessionReport; council: CouncilSlug; scope: string; sessions: IndexedSession[]; title: string }) {
  const { lang, m } = useI18n()
  const [query, setQuery] = useSearchParam('q')
  const [order, setOrder] = useSearchParam('order')
  const [patternParam, setPattern] = useSearchParam('muster')
  const newestFirst = order !== 'old'
  const [topicParam, setTopic] = useTopicParam()
  const [rawVf, clearVf] = useVoteFilter()
  // Fraktionen aus der Adresse nur, wenn es sie in dieser Session gibt (sonst keine Abstimmung bzw. kein Filter)
  const vf = useMemo(() => knownGroups(rawVf, report.groups.map((g) => g.code)), [rawVf, report])
  const topic = activeTopic(report, topicParam)
  const all = useMemo(() => chronological(report.votes), [report])
  const patterns = patternsOf(report)?.items ?? []
  // Muster 1 bis k, «rest» (übrige oder nicht gezählt)
  // «alle»: eines der Muster (Zahl «folgen den vier Mustern» der Ratsseite)
  const patternSel =
    /^[1-9]$/.test(patternParam) && Number(patternParam) <= patterns.length ? Number(patternParam) - 1 : patternParam === 'rest' ? 'rest' : patternParam === 'alle' && patterns.length ? 'alle' : null

  const q = query.trim()
  const done = report.status === 'final'
  const days = new Set(all.map((v) => v.sittingDay)).size
  // Kopf zur Laufzeit (die Listen werden nicht vorgerendert): Beschreibung ist der Satz unter dem
  // Titel der ungefilterten Liste, mit Stand. Gefilterte oder anders sortierte Ansichten ohne Index,
  // Canonical auf die Liste ohne Query.
  usePageHead({
    lang,
    path: `${council}/${scope}/votes/`,
    title,
    description: withStand(m.rd.votes.lead(all.length, days, done, true), [report], m),
    noindex: !!q || !newestFirst || patternSel != null || hasVoteFilter(vf) || topic !== null,
  })
  const shown = all.filter((v) => {
    if (!matchesVoteFilter(v, vf)) return false
    if (topic && !voteInTopic(report, v, topic)) return false
    if (patternSel != null) {
      const p = patternOfVoteIndex(v)
      if (patternSel === 'rest' ? p != null : patternSel === 'alle' ? p == null : p !== patternSel) return false
    }
    if (!q) return true
    // Auch im KI-Teaser suchen, angezeigt wird er in der Liste nicht
    const teaser = aiTeaserText(v.businessId != null ? report.businesses?.[String(v.businessId)] : undefined, lang)
    // Gegenstand im Wortlaut der Quelle und, bei einer festen Formel, in der Sprache der Seite
    const raw = pick(v.subject, lang)
    const subject = raw && `${raw} ${localSubject(raw, lang)}`
    return textMatches([v.business.number, pick(v.business.title, lang), subject, teaser].join(' '), q)
  })

  const name = m.council[report.council]
  const groups = orderedGroups(report)
  const otherCouncil: CouncilSlug = council === 'nr' ? 'sr' : 'nr'
  const otherHas = sessions.some((s) => s.id === `${otherCouncil}-${scope}`)
  const groupNames = (codes: GroupCode[]) => listJoin(abbrs(report.groups, codes, lang), m)
  const filtering = q !== '' || topic !== null || patternSel != null || hasVoteFilter(vf)
  const filterParts = useFilterParts(vf, report.groups, vf.business != null ? (report.businesses?.[String(vf.business)]?.number ?? null) : null)
  const topics = topicFieldsOf(report)

  const councilSwitch = (
    <div className="rd-seg on-brand-seg" role="group" aria-label={m.rd.list.councils}>
      {(['nr', 'sr'] as const).map((c) =>
        c === council ? (
          <span key={c} className="rd-seg-item is-on" aria-current="page">
            {m.council[COUNCIL[c]]}
          </span>
        ) : otherHas ? (
          <Link key={c} className="rd-seg-item" href={sectionPath(lang, 'votes', c, scope)}>
            {m.council[COUNCIL[c]]}
          </Link>
        ) : null,
      )}
    </div>
  )

  return (
    <main className="page rd-page votes-page" id="main">
      <PageHero
        id="votes-h1"
        crumbs={[...councilCrumbs(lang, m, report, council, scope), { label: m.nav.votes }]}
        tags={<StandCapsule heads={[report]} />}
        title={m.rd.votes.title(name)}
        titleAside={councilSwitch}
      >
        <p className="rd-lead-sub rd-lead-l"><BoldCount text={m.rd.votes.lead(all.length, days, done, newestFirst)} /></p>
        <PeriodPicker kind="votes" sessions={sessions} scope={scope} council={council} name={sessionTitle(report, lang, m)} />
      </PageHero>

      {/* Filter über dem Abschnitt wie auf der Tafel DSAbstimmungen */}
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
          {topics.length > 0 && <TopicPick fields={topicChoices(report, lang)} total={businessCount(report)} topic={topic} onChange={setTopic} hint={`${m.topics.listTileHint} ${m.scope.topicCountHint}`} />}
          {patterns.length > 0 && (
            <MajorityPick
              value={patternSel == null ? '' : typeof patternSel === 'string' ? patternSel : String(patternSel + 1)}
              onChange={setPattern}
              options={[
                { value: '', label: m.rd.votes.allPatterns },
                { value: 'alle', label: m.rd.votes.anyPattern(patterns.length) },
                ...patterns.map((p, i) => ({
                  value: String(i + 1),
                  label: groupNames(p.majority),
                  glyph: <MajorityPattern entries={groups.map((g) => ({ code: g.code, side: p.majority.includes(g.code) ? ('in' as const) : ('out' as const) }))} groups={groups} size="word" decorative />,
                })),
                { value: 'rest', label: upperFirst(`${m.rd.votes.rest}, ${m.votes.notCounted}`) },
              ]}
            />
          )}
          <Segments
            label={m.votes.order}
            value={newestFirst ? 'new' : 'old'}
            items={[
              { value: 'new', label: m.votes.orderNew },
              { value: 'old', label: m.votes.orderOld },
            ]}
            onChange={(v) => setOrder(v === 'old' ? 'old' : '')}
          />
        </div>
        <p className="rd-status-line" aria-live="polite">
          {topic && `${topicLabel(report, topic, lang)} · `}
          {m.votes.shown(shown.length, all.length)}
          <FilterNote parts={filterParts} />
          {filtering && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setQuery('')
                setTopic(null)
                setPattern('')
                clearVf()
              }}
            >
              {m.votes.reset}
            </button>
          )}
        </p>
      </div>

      <PageSection id="nach-tag" title={m.rd.votes.byDay} share={false}>
        {shown.length === 0 && <EmptyState>{m.votes.none}</EmptyState>}
        <VoteDays report={report} council={council} scope={scope} votes={shown} runsOpen={q !== '' || vf.business != null} newestFirst={newestFirst} level={3} />
      </PageSection>
    </main>
  )
}

const upperFirst = (x: string) => x.charAt(0).toUpperCase() + x.slice(1)

interface MajorityOption {
  value: string // '' alle, 'alle' eines der Muster, '1' bis k, 'rest'
  label: string
  glyph?: ReactNode
}

// Mehrheit als Pille mit Karte (Entwurf ZeitraumWahl, 20.12.2026): jede Zeile mit runder Marke, dem
// kleinen Mehrheitsmuster und den Namen der Fraktionen bei der Mehrheit statt «Muster n»
function MajorityPick({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: MajorityOption[] }) {
  const { m } = useI18n()
  const pop = usePop()
  const current = options.find((o) => o.value === value) ?? options[0]
  const choose = (v: string) => {
    onChange(v)
    pop.close(true)
  }
  return (
    <div className="pop" ref={pop.rootRef}>
      <PopPill
        pop={pop}
        label={m.votes.kindFilter}
        value={current.value ? current.label : m.scope.majorityAll}
        colon={m.punct.colon}
        active={!!current.value}
        icon={current.glyph ? <span className="pop-glyph">{current.glyph}</span> : undefined}
        onClear={() => onChange('')}
        clearLabel={m.scope.clearMajority}
      />
      <PopCard pop={pop} title={m.votes.kindFilter} float focusSelected className="pop-card-rows">
        <Options label={m.votes.kindFilter} className="pop-rows">
          {options.map((o) => (
            <Option key={o.value || 'all'} selected={o.value === current.value} onSelect={() => choose(o.value)} className={`pop-row${o.value === current.value ? ' is-on' : ''}`}>
              <span className="pop-radio" aria-hidden="true" />
              <span className="pop-row-g">{o.glyph}</span>
              <span className="pop-row-l">{o.label}</span>
            </Option>
          ))}
        </Options>
        <p className="pop-card-f">{m.scope.majorityHint}</p>
      </PopCard>
    </div>
  )
}
