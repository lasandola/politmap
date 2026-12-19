import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { useMemo } from 'react'
import type { Business, BusinessAcross, CouncilKey, GroupCode, LocalizedText } from '../data/types'
import { LANGS, catalogs, formatDayShort, listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { StatusIcon } from '../layout/StatusIcon'
import { Link } from '../layout/Link'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Arrow, Chevron, PatternSwatch, RdAccordion, TopicChips } from '../layout/RdParts'
import { aiTeaserText } from '../lib/aiTexts'
import { type StationVote, journeyOf } from '../lib/businessView'
import { COUNCILS } from '../lib/combined'
import { isBusinessKey } from '../lib/keyVote'
import { abbrOf, abbrs } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { patternOfVoteIndex, patternsOf } from '../lib/patterns'
import { type DecisionClass, decisionClasses, reiseOf } from '../lib/reise'
import { sessionBusinessesPath, sessionPagePath, storiesPath, useSearchParam, votePath } from '../lib/route'
import { finalSide } from '../lib/sessionView'
import { sessionTitle } from '../lib/sessions'
import { useReportHead } from '../lib/useReport'
import { localSubject } from '../i18n/subjects'
import { shownSubject } from '../lib/voteText'
import { committeeNames, localizedUrl } from '../lib/votes'
import { AiSummary } from '../viz/AiText'
import { Nugget, ReiseFigure } from '../viz/Nugget'
import { Reise, ReiseLegend } from '../viz/Reise'
import { useKept } from '../lib/keep'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
const formatDateNumeric = (iso: string, m: { locale: string }) =>
  new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'numeric', year: 'numeric' }).format(new Date(`${iso}T12:00:00`))

// Geschäft über Räte und Sessionen (/de/business/<id>/, Tafeln IAGeschaeft und IAGeschaeftMobil,
// 11.12.2026): Kopf mit amtlichem Titel, Status und Datenstand, «Worum es geht» (KI-Karte wie auf der
// Abstimmung), der Weg durch die Räte mit einem Punkt pro Abstimmung, die amtlichen Angaben und Links
// weiter. Alles aus der Schale businesses/<k>.json; die Tafel zeigt kein Häppchen.
export function BusinessPage({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const b = item.business
  const number = b.number ?? String(item.businessId)
  const title = pick(b.title, lang).trim()
  const last = item.stations.at(-1)
  const source = item.stations.filter((s) => s.report === item.source.report).at(-1) ?? last
  const asBusiness = b as unknown as Business
  const status = pick(b.status, lang)
  // Amtlicher Status «Erledigt» (deutscher Wortlaut der Parlamentsdienste, in allen Sprachen gleich gemeint)
  const done = b.status?.de?.trim() === 'Erledigt'
  const [detailOpen, setDetailOpen] = useKept('biz:detail', false)
  // Von einer Story-Karte gekommen (?story=5216.2026-12-10.3): Rückweg zu genau dieser Karte
  const [storyParam] = useSearchParam('story')
  const sm = /^(\d{4})\.(\d{4}-\d{2}-\d{2}|sofar)\.([1-9]\d?)$/.exec(storyParam)
  const storyBack = sm ? `${storiesPath(lang, sm[1], sm[2])}#karte-${sm[3]}` : null
  // Brotkrume: Session und Geschäftsliste der jüngsten Session, in der das Geschäft behandelt wurde
  // (Stationen nach Beginn), nicht der neusten Session überhaupt
  const crumbs = [
    ...(last
      ? [
          { label: sessionTitle(last, lang, m), href: sessionPagePath(lang, last.sessionId) },
          { label: m.rd.biz.crumb, href: sessionBusinessesPath(lang, last.sessionId) },
        ]
      : []),
    { label: m.crumbs.business(number) },
  ]
  // Regeln (Klassen der Beschlüsse) und Muster aus dem Kopf der jüngsten Station je Rat
  const nrHead = useReportHead(item.stations.filter((s) => s.council === 'nr').at(-1)?.report ?? null)
  const srHead = useReportHead(item.stations.filter((s) => s.council === 'sr').at(-1)?.report ?? null)
  const heads = COUNCILS.flatMap((c) => {
    const h = c === 'nr' ? nrHead : srHead
    return h?.state === 'ready' ? [{ council: c, head: h.data }] : []
  })
  const rules = heads.map((h) => h.head.source.rules)
  const classes = useMemo(() => rules.map((r) => decisionClasses(r)).find((c) => c) ?? null, [rules[0], rules[1]]) // eslint-disable-line react-hooks/exhaustive-deps
  const patterns = heads.flatMap(({ council, head }) => {
    const items = patternsOf(head)?.items ?? []
    const groups = item.groups[council] ?? []
    return items.length ? [{ council, names: items.map((p) => listJoin(abbrs(groups, p.majority, lang), m)) }] : []
  })
  const totalVotes = item.stations.reduce((n, s) => n + s.votes.length, 0)
  // Datenstand im Kopf wie auf allen Seiten: je Rat die jüngste Station, Sitzungstage aus ihrem Kopf
  const standHeads: StandHead[] = COUNCILS.flatMap((c) => {
    const st = item.stations.filter((s) => s.council === c).at(-1)
    if (!st) return []
    const h = c === 'nr' ? nrHead : srHead
    const head = h?.state === 'ready' ? h.data : null
    return [{ council: COUNCIL[c], status: st.status, source: { downloadedAt: st.downloadedAt }, end: st.end, sittingDays: head?.sittingDays, lastSittingDay: head?.lastSittingDay, lastVoteAt: head?.lastVoteAt, id: head?.id }]
  })

  usePageHead({
    lang,
    path: `business/${item.businessId}/`,
    title: [`${number} ${title}`, m.brand].join(' · '),
    description: aiTeaserText(asBusiness, lang) || title,
    jsonLd: (url, site) => [
      {
        '@type': 'WebPage',
        '@id': url,
        url,
        name: `${number} ${title}`,
        // Nur Fakten: amtlicher Titel (KI-Texte gehören nicht in strukturierte Daten)
        description: title,
        inLanguage: m.locale,
        isPartOf: { '@type': 'WebSite', '@id': `${site}/#website`, name: m.brand, url: `${site}/` },
        ...(source ? { dateModified: source.downloadedAt } : {}),
        ...(b.urls?.curiaVista ? { isBasedOn: localizedUrl(b.urls.curiaVista, lang) } : {}),
        ...(item.stations.length ? { temporalCoverage: `${item.stations[0].start.slice(0, 10)}/${item.stations.at(-1)!.end.slice(0, 10)}` } : {}),
        breadcrumb: {
          '@type': 'BreadcrumbList',
          itemListElement: [
            { label: m.crumbs.home, href: `${site}/${lang}/` },
            ...(last ? [{ label: sessionTitle(last, lang, m), href: `${site}/${lang}/${last.sessionId}/` }] : []),
            { label: m.crumbs.business(number), href: url },
          ].map((c, i) => ({ '@type': 'ListItem', position: i + 1, name: c.label, item: c.href })),
        },
      },
    ],
  })

  return (
    <main className="page rd-page business-page" id="main">
      <PageHero
        id="biz-h1"
        crumbs={crumbs}
        tags={
          <>
            <span className="tag tag-outline">{[b.number, b.type ? pick(b.type.label, lang) : ''].filter(Boolean).join(' · ')}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={title}
        aside={
          status ? (
            // Status mit Zeichen (Tafel DSGeschaeft): erledigt mit Haken, sonst unterwegs (halber Kreis, gestrichelt)
            <div className={`card rd-hero-card rd-biz-status${done ? ' is-done' : ''}`}>
              <span className="rd-biz-status-ico" aria-hidden="true">
                <StatusIcon provisional={!done} />
              </span>
              <span className="rd-biz-status-t">
                <strong>{status}</strong>
                <span>{m.businessPage.status}</span>
              </span>
            </div>
          ) : undefined
        }
      >
        {storyBack && (
          <p className="st-back">
            <Link href={storyBack}>
              <span aria-hidden="true">← </span>
              {m.stories.back}
            </Link>
          </p>
        )}
        <TopicChips topics={item.topicFields.map((t) => ({ id: t.id, label: pick(t.label, lang) }))} />
      </PageHero>

      <PageSection id="worum" title={m.ai.title} share={false}>
        <div className="rd-worum">
          <AiSummary key={item.businessId} business={asBusiness} page noted />
          <Facts item={item} />
        </div>
      </PageSection>

      {item.stations.length > 0 && (
        <PageSection
          id="reise"
          title={m.businessPage.journeyTitle}
          sub={
            <>
              <span className="rd-reise-sub-long">{b.drafts ? m.rd.biz.reiseSub : m.rd.biz.reiseSubNoDrafts}</span>
              <span className="rd-reise-sub-short">{m.rd.biz.reiseSubShort}</span>
            </>
          }
          tone="grey"
        >
          {/* Handy (Tafel DSGeschaeftMobil): Stationen als Schritte, der Weg je Vorlage auf Wunsch */}
          <ReiseSteps item={item} classes={classes} />
          <p className="rd-reise-more">
            <button type="button" className="btn btn-secondary" aria-expanded={detailOpen} aria-controls="reise-detail" onClick={() => setDetailOpen((o) => !o)}>
              {detailOpen ? m.rd.biz.detailHide : m.rd.biz.detailShow}
            </button>
          </p>
          <div id="reise-detail" className={`rd-reise-detail${detailOpen ? ' is-open' : ''}`}>
            <div className="card rd-reise-card">
              <Reise item={item} classes={classes} laneLabel="auto" />
            </div>
            <ReiseLegend item={item} classes={classes} patterns={patterns} />
          </div>
          <Nugget id="differenzen" figure={() => <ReiseFigure />} />
          <StationList item={item} />
        </PageSection>
      )}

      <NextLinks item={item} total={totalVotes} />
    </main>
  )
}

// Nicht gefunden: Adresse gültig, aber das Geschäft steht in keiner Schale. Ohne Index (noindex).
export function BusinessMissing({ businessId }: { businessId: string }) {
  const { lang, m } = useI18n()
  usePageHead({ lang, path: `business/${businessId}/`, title: [m.businessPage.missingTitle, m.brand].join(' · '), description: m.businessPage.missing, noindex: true })
  return (
    <main className="page business-page wrap" id="main">
      <section className="b-head biz-head" aria-labelledby="biz-h1">
        <Breadcrumbs items={[{ label: m.businessPage.missingTitle }]} />
        <h1 id="biz-h1">{m.businessPage.missingTitle}</h1>
        <p className="biz-missing">{m.businessPage.missing}</p>
        <p className="biz-missing">
          <Link href={`${import.meta.env.BASE_URL}${lang}/`}>{m.businessPage.toHome} →</Link>
        </p>
      </section>
    </main>
  )
}

// «Alle Abstimmungen» pro Station (Rat, Session), zugeklappt; die jüngste offen. Ersetzt für
// Tastatur und Screenreader die Kästchen der Grafik.
function StationList({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const stations = journeyOf(item)
  const [open, setOpen] = useKept<Record<string, boolean>>('biz:stations', {})
  const lastKey = stations.at(-1)?.station.report
  return (
    <div className="rd-stations" id="all-votes">
      <h3 className="rd-h3">{m.rd.biz.allVotes}</h3>
      {stations.map((s) => {
        const st = s.station
        const key = st.report
        const isOpen = open[key] ?? key === lastKey
        const groups = item.groups[s.lane] ?? []
        return (
          <RdAccordion
            key={key}
            id={`st-${key}`}
            level={4}
            count={m.businessPage.votes(st.votes.length)}
            title={m.rd.biz.stationTitle(m.council[COUNCIL[s.lane]], sessionTitle(st, lang, m))}
            open={isOpen}
            onToggle={() => setOpen((o) => ({ ...o, [key]: !isOpen }))}
          >
            <ul className="rd-rows">
              {s.votes.map((v) => (
                <StationRow key={v.id} v={v} lane={s.lane} scope={String(st.sessionId)} groups={groups} />
              ))}
            </ul>
          </RdAccordion>
        )
      })}
    </div>
  )
}

function StationRow({ v, lane, scope, groups }: { v: StationVote; lane: CouncilKey; scope: string; groups: { code: GroupCode; abbr: LocalizedText }[] }) {
  const { lang, m } = useI18n()
  // Ohne Regeln im Export der Schale: Gegenstand weglassen, wenn er nur den Typ nennt (in einer der Sprachen);
  // Ordnungsanträge nur mit dem Typ (ihr Wortlaut nennt Ratsmitglieder)
  const raw = pick(v.subject, lang)
  const subject = LANGS.some((l) => !shownSubject(raw, v.voteType, undefined, catalogs[l].voteType[v.voteType])) ? '' : localSubject(raw.trim(), lang)
  const draft = v.draft?.number ? m.rd.biz.draft(v.draft.number) : ''
  const what = [subject || m.voteType[v.voteType], draft].filter(Boolean).join(' · ')
  const key = isBusinessKey(v)
  return (
    <li>
      {/* Das Kästchen des Musters wächst beim Wechsel zum Musterzeichen der Abstimmung */}
      <Link className={`rd-row${key ? ' is-key' : ''}`} href={votePath(lang, lane, scope, v.id)} share={(a) => a.querySelector('.rd-swatch')}>
        <span className="rd-row-when">{`${formatDayShort(v.start.slice(0, 10), m).weekday} ${formatDateNumeric(v.start.slice(0, 10), m)}`}</span>
        <span className="rd-row-what">
          <strong>{what}</strong>
          {subject && <span className="rd-row-type">{m.voteType[v.voteType]}</span>}
          {key && v.groups && <FinalLine v={v} groups={groups} />}
        </span>
        <span className="rd-row-res">
          <span aria-hidden="true">{m.sessionPage.result(v.result.yes, v.result.no)}</span>
          <span className="visually-hidden">{`${m.sessionPage.resultSpoken(v.result.yes, v.result.no)}, ${m.vote[v.result.outcome]}`}</span>
        </span>
        <span className="rd-row-pat">
          <PatternSwatch index={patternOfVoteIndex(v)} />
          <span className="rd-row-pat-t">{v.filtered ? m.votes.notCounted : v.pattern != null ? m.rd.votes.pattern(v.pattern + 1) : m.rd.votes.rest}</span>
        </span>
        <Chevron />
      </Link>
    </li>
  )
}

// Entscheidende Abstimmung (Schluss, Gesamt, Vorstoss): Fraktionen auf der Gegenseite (wie die Beschlüsse der Session-Seite)
function FinalLine({ v, groups }: { v: StationVote; groups: { code: GroupCode; abbr: LocalizedText }[] }) {
  const { lang, m } = useI18n()
  const t = m.sessionPage
  const side = finalSide({ result: v.result, groups: v.groups ?? [] }, groups)
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const parts: string[] = []
  if (side.outcome === 'undetermined') parts.push(t.tie)
  else if (side.outcome === 'accepted') parts.push(side.opposite.length ? t.against(names(side.opposite)) : t.noneAgainst)
  else parts.push(side.opposite.length ? t.for(names(side.opposite)) : t.noneFor)
  if (side.split.length) parts.push(t.split(names(side.split)))
  if (side.abstain.length) parts.push(t.abstain(names(side.abstain)))
  return <span className="rd-row-ag">{parts.join('. ')}</span>
}

// «Angaben zum Geschäft» als Karte neben der Zusammenfassung: Typ, Departement, Kommission, Urheber
// (Ratsmitglied nie mit Namen), Themen, Links zu Curia Vista und zur Botschaft
function Facts({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const b = item.business
  const type = b.type ? pick(b.type.label, lang) : ''
  const responsible = pick(b.authority, lang)
  const committees = committeeNames(b as unknown as Business, lang)
  const author = authorText(item, lang, m)
  const topics = item.topicFields.map((t) => pick(t.label, lang))
  const curia = localizedUrl(b.urls?.curiaVista ?? null, lang)
  // Bundesblatt-Link wie exportiert (deutsche Adresse); Sprachfassungen sind nicht geprüft
  const message = b.urls?.message ?? null
  if (!type && !responsible && !committees.length && !author && !curia && !message) return null
  const row = (dt: string, dd: React.ReactNode) => (
    <>
      <dt>{dt}</dt>
      <dd>{dd}</dd>
    </>
  )
  return (
    <aside className="card rd-facts" aria-labelledby="biz-facts-h">
      <h3 id="biz-facts-h" className="rd-h3">
        {m.detail.context}
      </h3>
      <dl>
        {type && row(m.rd.biz.type, type)}
        {responsible && row(m.vote.responsible, responsible)}
        {committees.length > 0 && row(m.vote.committees(committees.length), committees.join(', '))}
        {author && row(m.businessPage.author, author)}
        {topics.length > 0 && row(m.rd.biz.topics, listJoin(topics, m))}
      </dl>
      {(curia || message) && (
        <p className="rd-btns">
          {curia && (
            <a className="btn btn-tertiary" href={curia} target="_blank" rel="noreferrer">
              {m.rd.biz.curia} <Arrow />
            </a>
          )}
          {message && (
            <a className="btn btn-tertiary" href={message} target="_blank" rel="noreferrer">
              {b.author?.kind === 'federal_council' ? m.businessPage.message : m.businessPage.report} <Arrow />
            </a>
          )}
        </p>
      )}
    </aside>
  )
}

function authorText(item: BusinessAcross, lang: ReturnType<typeof useI18n>['lang'], m: ReturnType<typeof useI18n>['m']): string {
  const a = item.business.author
  if (!a) return ''
  const k = m.businessPage.authorKind
  if (a.kind === 'federal_council') return k.federal_council
  if (a.kind === 'member') {
    const groups = a.council ? (item.groups[a.council] ?? []) : []
    const group = a.group ? abbrOf(groups, a.group, lang) || a.group : ''
    return [a.council ? m.businessPage.memberOf[COUNCIL[a.council]] : k.member, group ? m.businessPage.memberGroup(group) : ''].filter(Boolean).join(', ')
  }
  return pick(a.label, lang) || k[a.kind]
}

// Weiter: alle Abstimmungen (Liste oben), weitere Geschäfte zum ersten Thema in der jüngsten Session,
// Bilanz der jüngsten Session beider Räte
function NextLinks({ item, total }: { item: BusinessAcross; total: number }) {
  const { lang, m } = useI18n()
  const last = item.stations.at(-1)
  if (!last) return null
  const number = item.business.number ?? String(item.businessId)
  const topic = item.topicFields[0]
  return (
    <PageSection id="weiter" title={m.rd.next} share={false}>
      <nav className="rd-btns" aria-label={m.rd.next}>
        {total > 0 && (
          <a className="btn btn-primary rd-next-all" href="#all-votes">
            {m.rd.biz.toVotes(total, number)} <Arrow />
          </a>
        )}
        {topic && (
          <Link className="btn btn-secondary" href={`${sessionBusinessesPath(lang, last.sessionId)}?thema=${encodeURIComponent(topic.id)}`}>
            {m.rd.biz.moreTopic(pick(topic.label, lang))} <Arrow />
          </Link>
        )}
        <Link className="btn btn-tertiary rd-next-session" href={sessionPagePath(lang, last.sessionId)}>
          {m.rd.biz.toSession(sessionTitle(last, lang, m))} <Arrow />
        </Link>
      </nav>
    </PageSection>
  )
}

// Stationen als Schritte (Tafel DSGeschaeftMobil, nur am Handy sichtbar): je Station Rat, Session und
// Anzahl Abstimmungen mit einem Kästchen je Abstimmung; danach die Schlussabstimmung beider Räte, wenn
// eine aussteht (Räte einig) oder schon stattfand. Nur Anzeige, gezählt wird aus der Schale.
function ReiseSteps({ item, classes }: { item: BusinessAcross; classes: Map<string, DecisionClass> | null }) {
  const { lang, m } = useI18n()
  const stations = journeyOf(item)
  const reise = useMemo(() => reiseOf(item, classes), [item, classes])
  if (!stations.length) return null
  const finalCouncils = new Set(stations.filter((s) => s.finals.length > 0).map((s) => s.lane))
  const finalDone = finalCouncils.size === 2
  const finalPending = reise.rows.some((r) => r.tail?.kind === 'agreed' && r.tail.finalPending)
  const showFinal = finalDone || finalPending
  return (
    <ol className="rd-steps" aria-label={m.businessPage.journeyLabel} style={{ ['--rd-steps' as string]: String(stations.length + (showFinal ? 1 : 0)) }}>
      {stations.map((s) => (
        <li key={s.station.report} className="rd-step is-done">
          <span className="rd-step-track" aria-hidden="true" />
          <strong className="rd-step-c">{m.council[COUNCIL[s.lane]]}</strong>
          <span className="rd-step-s">{sessionTitle(s.station, lang, m)}</span>
          <span className="rd-step-n">{m.businessPage.votes(s.votes.length)}</span>
          <span className="rd-step-sq" aria-hidden="true">
            {s.votes.map((v) => (
              <i key={v.id} />
            ))}
          </span>
        </li>
      ))}
      {showFinal && (
        <li className={`rd-step${finalDone ? ' is-done' : ''}`}>
          <span className="rd-step-track" aria-hidden="true" />
          <strong className="rd-step-c">{m.rd.biz.finalStepBreak}</strong>
          <span className="rd-step-s">{finalDone ? m.rd.biz.finalBoth : m.rd.biz.finalOpen}</span>
        </li>
      )}
    </ol>
  )
}
