import { useLayoutEffect, useRef, useState } from 'react'
import type { Business, BusinessAcross, CouncilKey, GroupCode, LocalizedText } from '../data/types'
import { LANGS, catalogs, formatDay, formatFetched, formatDayRange, listJoin, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Sep, StatusBadge, fetchedParts } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { aiTeaserText } from '../lib/aiTexts'
import { type JourneyStation, type StationVote, horizontalFits, journeyOf, splitCurve } from '../lib/businessView'
import { COUNCILS } from '../lib/combined'
import { abbrOf, abbrs } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { reportPath, sessionPagePath, votePath } from '../lib/route'
import { finalSide } from '../lib/sessionView'
import { sessionTitle } from '../lib/sessions'
import { committeeNames, localizedUrl, subjectText } from '../lib/votes'
import { AiSummary } from '../viz/AiText'
import { TopicIcon } from '../viz/Topics'

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// Weg durch die Räte, waagrecht (Tafel IAGeschaeft): Spalte für die Namen der Räte, Mindestbreite
// einer Station, Höhe des Bands mit den Spuren und Lage der Spuren darin (px)
const LABEL_COL = 120
const MIN_COL = 150
const BAND = 112
const LANE_Y: Record<CouncilKey, number> = { nr: 24, sr: 88 }
// Senkrecht (Tafel IAGeschaeftMobil): Spuren in einer schmalen Rinne links, Marke auf Höhe des
// Titels, Spurwechsel in den letzten CURVE Pixeln einer Station
const LANE_X: Record<CouncilKey, number> = { nr: 18, sr: 50 } // wie .jr-v .jr-list in styles.css
const MARK_Y = 24
const CURVE = 40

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
  // Vorläufig, solange eine Station aus einer laufenden Session stammt
  const provisional = item.stations.some((s) => s.status === 'provisional')
  const crumbs = [...(last ? [{ label: sessionTitle(last, lang, m), href: sessionPagePath(lang, last.sessionId) }] : []), { label: m.crumbs.business(number) }]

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
        description: aiTeaserText(asBusiness, lang) || title,
        inLanguage: m.locale,
        isPartOf: { '@type': 'WebSite', '@id': `${site}/#website`, name: m.brand, url: `${site}/` },
        ...(source ? { dateModified: source.downloadedAt } : {}),
        ...(b.urls?.curiaVista ? { isBasedOn: localizedUrl(b.urls.curiaVista, lang) } : {}),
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
    <main className="page business-page wrap" id="main">
      <section className="b-head biz-head" aria-labelledby="biz-h1">
        <Breadcrumbs items={crumbs} />
        <p className="kicker">{[b.number, b.type ? pick(b.type.label, lang) : ''].filter(Boolean).join(' · ')}</p>
        <h1 id="biz-h1">{title}</h1>
        {item.topicFields.length > 0 && (
          <span className="topic-pills biz-topics" role="list" aria-label={m.topics.fieldsLabel}>
            {item.topicFields.map((t) => (
              <span key={t.id} role="listitem">
                <span className="topic-pill">
                  <TopicIcon id={t.id} />
                  <span className="topic-pill-text">{pick(t.label, lang)}</span>
                </span>
              </span>
            ))}
          </span>
        )}
        {(source || status) && (
          <p className="data-status">
            {source && (
              <>
                <StatusBadge provisional={provisional} />{' '}
              </>
            )}
            <span>
              {status && `${m.businessPage.status}${m.punct.colon}${status}`}
              {status && source && <Sep />}
              {source && fetchedParts(status ? m.status.fetched : m.status.fetchedStart, <time dateTime={source.downloadedAt}>{formatFetched(source.downloadedAt)}</time>)}
            </span>
          </p>
        )}
      </section>

      <AiSummary key={item.businessId} business={asBusiness} page />

      {item.stations.length > 0 && <Journey item={item} />}

      <Facts item={item} />

      <NextLinks item={item} />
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

// Breite des Behälters schon vor dem ersten Zeichnen (kein Sprung von senkrecht zu waagrecht)
function useBoxWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    setWidth(Math.floor(el.getBoundingClientRect().width))
    const ro = new ResizeObserver((entries) => {
      const w = Math.floor(entries[0].contentRect.width)
      if (w > 0) setWidth(w)
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, width] as const
}

// «Reise durch beide Räte»: eine Station pro Rat und Session, in zeitlicher Folge. Die Liste mit
// Text ist das Eigentliche, Spuren und Linie sind Schmuck (aria-hidden). Lila nur als Linie.
function Journey({ item }: { item: BusinessAcross }) {
  const { m } = useI18n()
  const stations = journeyOf(item)
  const [ref, width] = useBoxWidth<HTMLDivElement>()
  const horizontal = horizontalFits(width, stations.length, LABEL_COL, MIN_COL)
  const anyFiltered = stations.some((s) => s.votes.some((v) => v.filtered))
  return (
    <section className="biz-sec" aria-labelledby="biz-journey-h">
      <h2 id="biz-journey-h">{m.businessPage.journeyTitle}</h2>
      <p className="biz-sub">{m.businessPage.journeySub}</p>
      <div ref={ref} className={`jr ${horizontal ? 'jr-h' : 'jr-v'}`} style={horizontal ? { gridTemplateColumns: `${LABEL_COL}px repeat(${stations.length}, minmax(0, 1fr))`, gridTemplateRows: `auto ${BAND}px auto` } : undefined}>
        {horizontal ? (
          <>
            <div className="jr-lanes" aria-hidden="true">
              {COUNCILS.map((c) => (
                <span key={c} style={{ top: `${LANE_Y[c]}px` }}>
                  {m.council[COUNCIL[c]]}
                </span>
              ))}
            </div>
            {/* Spuren in einem Stück über alle Stationen (keine Nähte an den Spaltengrenzen) */}
            <svg className="jr-rails" width="100%" height={BAND} aria-hidden="true">
              {COUNCILS.map((c) => (
                <line key={c} className="jr-rail" x1="0" x2="100%" y1={LANE_Y[c]} y2={LANE_Y[c]} />
              ))}
            </svg>
          </>
        ) : (
          <div className="jr-vhead" aria-hidden="true">
            {COUNCILS.map((c) => (
              <span key={c} style={{ left: `${LANE_X[c]}px` }}>
                {m.businessPage.lane[COUNCIL[c]]}
              </span>
            ))}
          </div>
        )}
        <ol className="jr-list" aria-label={m.businessPage.journeyLabel}>
          {stations.map((s) => (
            <li key={s.station.report} className={`jr-st jr-${s.lane}`}>
              <StationBody s={s} item={item} />
              {horizontal ? <BandH s={s} /> : <GutterV s={s} />}
            </li>
          ))}
        </ol>
      </div>
      <ul className="jr-key" role="list">
        <li>
          <span className="jr-dot-shape" aria-hidden="true" />
          {m.businessPage.keyCounted}
        </li>
        {anyFiltered && (
          <li>
            <span className="jr-dot-shape is-filtered" aria-hidden="true" />
            {m.businessPage.keyFiltered}
          </li>
        )}
      </ul>
    </section>
  )
}

// Waagrecht: Linie von der Station davor (linke Hälfte) und zur
// nächsten (rechte Hälfte), Spurwechsel als geteilte S-Kurve (lib/businessView.ts)
function BandH({ s }: { s: JourneyStation }) {
  const y = LANE_Y[s.lane]
  const half = (x: string, d: string, key: string) => (
    <svg key={key} x={x} y={0} width="50%" height={BAND} viewBox={`0 0 100 ${BAND}`} preserveAspectRatio="none" overflow="visible">
      <path className="jr-route" d={d} />
    </svg>
  )
  return (
    <div className="jr-band" aria-hidden="true">
      <svg width="100%" height={BAND}>
        {s.prev &&
          (s.prev === s.lane ? <line className="jr-route" x1="0" x2="50%" y1={y} y2={y} /> : half('0', splitCurve(LANE_Y[s.prev], y).in, 'in'))}
        {s.next &&
          (s.next === s.lane ? <line className="jr-route" x1="50%" x2="100%" y1={y} y2={y} /> : half('50%', splitCurve(y, LANE_Y[s.next]).out, 'out'))}
        <circle className="jr-mark" cx="50%" cy={y} r={8} />
      </svg>
    </div>
  )
}

// Senkrecht: Rinne links mit beiden Spuren (Hintergrund der Liste, styles.css); die Linie läuft auf der Spur der Station nach unten und
// wechselt in den letzten CURVE Pixeln zur Spur der nächsten Station
function GutterV({ s }: { s: JourneyStation }) {
  const x = LANE_X[s.lane]
  const nx = s.next ? LANE_X[s.next] : x
  return (
    <div className="jr-gut" aria-hidden="true">
      <svg className="jr-gut-main" width="100%" height="100%">
        {s.prev && <line className="jr-route" x1={x} x2={x} y1={0} y2={MARK_Y} />}
        {s.next && <line className="jr-route" x1={x} x2={x} y1={MARK_Y} y2="100%" />}
        <circle className="jr-mark" cx={x} cy={MARK_Y} r={8} />
      </svg>
      <svg className="jr-gut-end" width="100%" height={CURVE}>
        {s.next && <path className="jr-route" d={`M${x} 0C${x} ${CURVE / 2} ${nx} ${CURVE / 2} ${nx} ${CURVE}`} />}
      </svg>
    </div>
  )
}

function StationBody({ s, item }: { s: JourneyStation; item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const st = s.station
  const scope = String(st.sessionId)
  const groups = item.groups[s.lane] ?? []
  const label = (v: StationVote) => {
    const type = m.voteType[v.voteType]
    // Ohne Regeln im Export der Schale: Gegenstand weglassen, wenn er nur den Typ nennt (in einer der Sprachen)
    const raw = pick(v.subject, lang)
    const subject = LANGS.some((l) => !subjectText(raw, v.voteType, undefined, catalogs[l].voteType[v.voteType])) ? '' : raw.trim()
    const draft = v.draft?.number ? m.vote.draft(v.draft.number) : ''
    const what = [type, draft, subject].filter(Boolean).join(', ')
    return m.businessPage.dot(formatDay(v.start.slice(0, 10), m, true), what, m.vote[v.result.outcome], m.vote.result(v.result.yes, v.result.no), v.filtered)
  }
  return (
    <div className="jr-body">
      <h3 className="jr-title">
        <span className="jr-council">
          {m.council[COUNCIL[s.lane]]}
          <span className="visually-hidden">, </span>
        </span>
        <span className="jr-session">{sessionTitle(st, lang, m)}</span>
      </h3>
      <p className="jr-meta">
        {s.firstDay && s.lastDay && (
          <span className="jr-when">
            {formatDayRange(s.firstDay, s.lastDay, m)}
            <span className="visually-hidden">, </span>
          </span>
        )}
        <span>{m.businessPage.votes(st.votes.length)}</span>
      </p>
      {s.votes.length > 0 && (
        <ul className="jr-dots" role="list" aria-label={m.businessPage.votes(st.votes.length)}>
          {s.votes.map((v) => {
            const text = label(v)
            return (
              <li key={v.id}>
                <Link className={`jr-dot${v.filtered ? ' is-filtered' : ''}`} href={votePath(lang, s.lane, scope, v.id)} aria-label={text} title={text}>
                  <span className="jr-dot-shape" aria-hidden="true" />
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      {s.finals.length > 0 && (
        <ul className="jr-finals" role="list" aria-label={m.businessPage.finalsLabel}>
          {s.finals.map((v) => (
            <FinalLine key={v.id} v={v} lane={s.lane} scope={scope} groups={groups} />
          ))}
        </ul>
      )}
    </div>
  )
}

// Schlussabstimmung hervorgehoben: Ja : Nein und die Fraktionen auf der Gegenseite (wie die
// Beschlüsse der Session-Seite). Ohne Positionen im Export (ältere Dateien) nur das Ergebnis.
function FinalLine({ v, lane, scope, groups }: { v: StationVote; lane: CouncilKey; scope: string; groups: { code: GroupCode; abbr: LocalizedText }[] }) {
  const { lang, m } = useI18n()
  const t = m.sessionPage
  const side = finalSide({ result: v.result, groups: v.groups ?? [] }, groups)
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const parts: string[] = []
  if (v.groups) {
    if (side.outcome === 'undetermined') parts.push(t.tie)
    else if (side.outcome === 'accepted') parts.push(side.opposite.length ? t.against(names(side.opposite)) : t.noneAgainst)
    else parts.push(side.opposite.length ? t.for(names(side.opposite)) : t.noneFor)
    if (side.split.length) parts.push(t.split(names(side.split)))
    if (side.abstain.length) parts.push(t.abstain(names(side.abstain)))
  }
  const draft = v.draft?.number ? m.vote.draft(v.draft.number) : ''
  return (
    <li className="jr-final">
      <Link className="jr-final-a" href={votePath(lang, lane, scope, v.id)}>
        {[m.voteType.final, draft].filter(Boolean).join(', ')}
      </Link>
      <span className="jr-final-when">{formatDay(v.start.slice(0, 10), m, true)}</span>
      <span className="jr-res">
        <span aria-hidden="true">{t.result(v.result.yes, v.result.no)}</span>
        <span className="visually-hidden">{`${t.resultSpoken(v.result.yes, v.result.no)}, ${m.vote[v.result.outcome]}`}</span>
      </span>
      {parts.length > 0 && <span className="jr-ag">{parts.join('. ')}</span>}
    </li>
  )
}

// «Angaben zum Geschäft» wie auf der Abstimmung: zuständiges Departement, federführende Kommission,
// Urheber (Ratsmitglied nie mit Namen), Links zu Curia Vista und zur Botschaft
function Facts({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const b = item.business
  const responsible = pick(b.authority, lang)
  const committees = committeeNames(b as unknown as Business, lang)
  const author = authorText(item, lang, m)
  const curia = localizedUrl(b.urls?.curiaVista ?? null, lang)
  // Bundesblatt-Link wie exportiert (deutsche Adresse); Sprachfassungen sind nicht geprüft
  const message = b.urls?.message ?? null
  if (!responsible && !committees.length && !author && !curia && !message) return null
  return (
    <section className="vote-context biz-facts" aria-labelledby="biz-facts-h">
      <h2 id="biz-facts-h">{m.detail.context}</h2>
      {(responsible || committees.length > 0 || author) && (
        <dl className="facts">
          {responsible && (
            <>
              <dt>{m.vote.responsible}</dt>
              <dd>{responsible}</dd>
            </>
          )}
          {committees.length > 0 && (
            <>
              <dt>{m.vote.committees(committees.length)}</dt>
              <dd>
                {committees.length === 1 ? (
                  committees[0]
                ) : (
                  <ul className="facts-list">
                    {committees.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ul>
                )}
              </dd>
            </>
          )}
          {author && (
            <>
              <dt>{m.businessPage.author}</dt>
              <dd>{author}</dd>
            </>
          )}
        </dl>
      )}
      {(curia || message) && (
        <div className="vote-context-links">
          {curia && (
            <p>
              <a href={curia} target="_blank" rel="noreferrer">
                {m.vote.businessLink}
              </a>
            </p>
          )}
          {message && (
            <p>
              <a href={message} target="_blank" rel="noreferrer">
                {b.author?.kind === 'federal_council' ? m.businessPage.message : m.businessPage.report}
              </a>
            </p>
          )}
        </div>
      )}
    </section>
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

// Weiter: Session beider Räte der jüngsten Station und die Bilanz der jüngsten Station pro Rat (NR vor SR)
function NextLinks({ item }: { item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const last = item.stations.at(-1)
  if (!last) return null
  const perCouncil = COUNCILS.flatMap((c) => {
    const s = item.stations.filter((x) => x.council === c).at(-1)
    return s ? [{ c, s }] : []
  })
  return (
    <nav className="biz-next" aria-label={m.businessPage.next}>
      <Link href={sessionPagePath(lang, last.sessionId)}>{m.businessPage.toSession} →</Link>
      {perCouncil.map(({ c, s }) => (
        <Link key={c} href={reportPath(lang, c, String(s.sessionId))}>
          {m.businessPage.toCouncil[COUNCIL[c]](sessionTitle(s, lang, m))} →
        </Link>
      ))}
    </nav>
  )
}
