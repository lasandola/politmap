import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { useMemo } from 'react'
import type { Business, BusinessAcross, BusinessVorlagen, CouncilKey, Lang } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { StatusIcon } from '../layout/StatusIcon'
import { Link } from '../layout/Link'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Arrow, TopicChips } from '../layout/RdParts'
import { aiTeaserText } from '../lib/aiTexts'
import { COUNCILS } from '../lib/combined'
import { abbrOf } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { patternsOf } from '../lib/patterns'
import { isMotionOrPostulate } from '../lib/nuggets'
import { decisionClasses, draftsOf, hasDifference } from '../lib/reise'
import { sessionBusinessesPath, sessionPagePath, storiesPath, useSearchParam } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { useReportHead } from '../lib/useReport'
import { committeeNames, localizedUrl } from '../lib/votes'
import { AiSummary } from '../viz/AiText'
import { DifferenzenFigure, Nugget, VorstossFigure } from '../viz/Nugget'
import { KommissionNugget } from '../viz/NuggetPlaces'
import { standEntries, vorlagenOf } from '../lib/compat'
import { standHeadline, standOnCards } from '../lib/stand'
import { StandHero } from '../viz/StandNow'
import { VorlagenFoot, VorlagenVotes } from '../viz/Vorlagen'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Geschäft über Räte und Sessionen (/de/business/<id>/, Tafeln IAGeschaeft und IAGeschaeftMobil,
// 11.12.2026): Kopf mit amtlichem Titel, Status und Datenstand, «Worum es geht» (KI-Karte wie auf der
// Abstimmung), der Weg durch die Räte mit einem Punkt pro Abstimmung, die amtlichen Angaben und Links
// weiter. Alles aus der Schale businesses/<k>.json. Häppchen: unter «Worum es geht» «Motion oder
// Postulat» (nur diese Typen) oder «Kommission», beim Weg «Differenzen», wenn es welche gab.
// Datenstand (standHeads) aus den neusten Sessionen beider Räte, nicht aus der letzten Station: Bis dahin
// ist das Geschäft ausgewertet, auch wenn seit Sessionen nicht mehr darüber abgestimmt wurde.
export function BusinessPage({ item, standHeads }: { item: BusinessAcross; standHeads: StandHead[] }) {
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
  // Von einem Clip der Stories gekommen (?story=5216.2026-12-10.3, …week-2.3, …sofar.3): Rückweg zu genau diesem Clip
  const [storyParam] = useSearchParam('story')
  const sm = /^(\d{4})\.(\d{4}-\d{2}-\d{2}|week-[1-9]\d?|sofar)\.([1-9]\d?)$/.exec(storyParam)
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
    return items.length ? [{ council, majority: items.map((p) => p.majority) }] : []
  })
  // Kurzbeschriebe zu Vorlagen (businesses[<id>].vorlagen), geprüft in lib/compat.ts
  const vorlagen = useMemo(() => vorlagenOf(b.vorlagen), [b.vorlagen])
  // Stand heute je Vorlage (lib/stand.ts); ohne Einträge bleibt der amtliche Status
  const stand = useMemo(() => standEntries(item.stand), [item.stand])
  const headline = useMemo(() => standHeadline(stand, b.drafts), [stand, b.drafts])
  const totalVotes = item.stations.reduce((n, s) => n + s.votes.length, 0)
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
          headline ? (
            <StandHero item={item} headline={headline} rules={rules.find((r) => r)} busy={nrHead?.state === 'loading' || srHead?.state === 'loading'} />
          ) : status ? (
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
        {isMotionOrPostulate(b.type) ? (
          <Nugget id="vorstoss" figure={() => <VorstossFigure />} />
        ) : (
          committeeNames(asBusiness, lang).length > 0 && <KommissionNugget stations={item.stations} />
        )}
      </PageSection>

      {item.stations.length > 0 && (
        <PageSection id="reise" title={m.businessPage.journeyTitle} sub={reiseLead(item, vorlagen, lang, m)} tone="grey">
          <VorlagenVotes item={item} vorlagen={vorlagen} classes={classes} patterns={patterns} stand={standOnCards(b.drafts) ? stand : []} rules={rules.find((r) => r)} />
          {hasDifference(b.drafts, classes) && <Nugget id="differenzen" figure={() => <DifferenzenFigure />} />}
          {vorlagen && <VorlagenFoot vorlagen={vorlagen} item={item} />}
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

// Einleitung des Abschnitts: Anzahlen und Sessionen, nur aus den Stationen. Das Paket (Nummer 0) ist keine Vorlage
function reiseLead(item: BusinessAcross, vorlagen: BusinessVorlagen | null, lang: Lang, m: ReturnType<typeof useI18n>['m']): string {
  const list = draftsOf(item, vorlagen, null)
  const votes = list.reduce((n, x) => n + x.d.votes.length, 0)
  const drafts = list.filter((x) => x.d.number).length
  const sessions: string[] = []
  for (const st of item.stations) {
    if (!st.votes.length) continue
    const t = sessionTitle(st, lang, m)
    if (!sessions.includes(t)) sessions.push(t)
  }
  return m.vorlagen.lead(votes, drafts, listJoin(sessions, m))
}
