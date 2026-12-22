import { type CSSProperties, useState } from 'react'
import type { GroupCode, Scale, SessionReport, VoteType } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { hasModelText } from '../lib/aiTexts'
import { standSummary } from '../lib/dataStatus'
import { usePages } from '../i18n/pages'
import { abbrOf, abbrs, displayOrderOf, orderedGroups } from '../lib/groups'
import { ruleValues, shareKey } from '../lib/rulesView'
import { isProvisional, sessionTitle } from '../lib/sessions'
import { useReveal } from '../lib/useReveal'
import { VOTE_TYPES } from '../lib/votes'
import { AxisChart } from '../viz/AxisChart'
import { PatternGlyph } from '../viz/PatternGlyph'
import type { IndexedSession } from '../lib/sessions'
import { AgreementFormula } from '../viz/method/AgreementFormula'
import { CampScheme } from '../viz/method/CampScheme'
import { PositionBars } from '../viz/method/PositionBars'
import { type SpanGroup, SpanChart } from '../viz/method/SpanChart'
import { DocPage, DocSection, FootSection, RichList, RichP } from './doc/DocLayout'
import { jumpTo } from './doc/scroll'
import { Rich } from './doc/Rich'
import { valsOf } from './doc/vals'
import { type CouncilKey, useExamples } from './doc/useExamples'
import { PageWait } from '../layout/PageWait'
import { ErrorState } from '../layout/States'

// Anker der Abschnitte. Sie sind Teil der Adresse und werden von Bilanz und Werkstatt verlinkt
// (#cross-camp, #patterns, #scale, #cohesion, #ai-texts); ein Anker in der Adresse öffnet «Genauer».
const SECTIONS = [
  'scope',
  'outcome',
  'filter',
  'position',
  'axis',
  'cross-camp',
  'patterns',
  'scale',
  'vote-types',
  'topics',
  'sensitivity',
  'cohesion',
  'combinations',
  'revisions',
  'ai-texts',
  'limits',
  'references',
] as const

// Beispiele für die Position einer Fraktion (Ja, Nein), nur zur Veranschaulichung der Regeln
const POS_EXAMPLES: [number, number][] = [
  [25, 2],
  [7, 5],
  [6, 6],
]

const ALT_KEYS = ['center_counts_right', 'center_counts_left', 'center_both_sides'] as const

function crossShare(r: SessionReport) {
  const c = r.coalitionTypes.find((x) => x.type === 'cross_camp')
  return { count: c?.count ?? 0, share: c?.share ?? null }
}

// Erstes Modell, das in diesem Bericht KI-Texte geschrieben hat (Label und Kennung). Geschäfte, deren Texte
// in de von Menschen geschrieben sind, zählen nicht: generated nennt dort einen früheren Lauf.
function aiWriter(r: SessionReport | null): { label: string; model: string } | null {
  if (!r) return null
  for (const b of Object.values(r.businesses ?? {})) {
    const g = b.texts?.generated
    if (g && hasModelText(b.texts!)) return { label: g.label || g.model, model: g.model }
  }
  return null
}

export function MethodPage({ sessions, failed }: { sessions: IndexedSession[] | null; failed: boolean }) {
  const { lang, m } = useI18n()
  const p = usePages()
  const t = p.method
  const mb = p.methodBoard
  const ex = useExamples(sessions, failed)
  const { open, toggle } = useReveal(SECTIONS)
  const [chosen, setChosen] = useState<CouncilKey>('NR')

  if (ex.state === 'loading') return <PageWait text={m.state.loading} stand={false} />
  const base = ex.NR ?? ex.SR
  if (!base) return <ErrorState wrap />

  const council: CouncilKey = ex[chosen] ? chosen : ex.NR ? 'NR' : 'SR'
  const r = ex[council] ?? base
  const v = valsOf(base, lang)
  const rules = ruleValues(base.source)
  const cName = m.council[council]
  const session = sessionTitle(r, lang, m)
  const ab = (codes: GroupCode[]) => abbrs(r.groups, codes, lang)
  const join = (xs: string[]) => listJoin(xs, m)
  const reports = (['NR', 'SR'] as CouncilKey[]).flatMap((k) => (ex[k] ? [{ k, r: ex[k] as SessionReport }] : []))
  const toc = SECTIONS.map((id) => ({ id, title: titleOf(id) }))

  function titleOf(id: (typeof SECTIONS)[number]): string {
    const map: Record<(typeof SECTIONS)[number], string> = {
      scope: t.scope.title,
      outcome: t.outcome.title,
      filter: t.filter.title,
      position: t.position.title,
      axis: t.axis.title,
      'cross-camp': t.crossCamp.title,
      patterns: t.patterns.title,
      scale: t.scale.title,
      'vote-types': t.voteTypes.title,
      topics: t.topics.title,
      sensitivity: t.sensitivity.title,
      cohesion: t.cohesion.title,
      combinations: t.combinations.title,
      revisions: t.revisions.title,
      'ai-texts': t.aiTexts.title,
      limits: t.limits.title,
      references: t.references.title,
    }
    return map[id]
  }

  const sec = (id: (typeof SECTIONS)[number]) => ({ id, title: titleOf(id), open: open.has(id), onToggle: () => toggle(id) })
  // Sprung in die Einzelheiten: Abschnitt öffnen und hinscrollen
  const jump = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault()
    if ((SECTIONS as readonly string[]).includes(id) && !open.has(id)) toggle(id as (typeof SECTIONS)[number])
    jumpTo(id)
  }

  // Fraktionen unter der Mindestgrösse, pro Rat
  const excluded = reports.flatMap(({ k, r: x }) =>
    x.excludedGroups.length
      ? [
          t.scope.more.excluded(
            join(x.excludedGroups.map((g) => t.scope.more.excludedItem(g.abbr ? pick(g.abbr, lang) : g.code, g.members))),
            m.council[k],
            sessionTitle(x, lang, m),
          ),
        ]
      : [],
  )

  // Filter-Beispiel mit der geltenden Schwelle
  const shareA = 6 / 186
  const shareB = 15 / 185
  const minMinority = rules.minMinority ?? 0

  // Achse: Abweichungen der gerechneten Reihenfolge von der festen Anzeigefolge
  const allGroups = reports.flatMap(({ r: x }) => x.groups)
  const orderLabel = join(
    displayOrderOf(base)
      .filter((c) => allGroups.some((g) => g.code === c))
      .map((c) => abbrOf(allGroups, c, lang)),
  )
  const axisOrderOf = (x: SessionReport) => [...x.groups].sort((a, b) => a.axisOrder - b.axisOrder).map((g) => pick(g.abbr, lang))
  const differs = (x: SessionReport) => {
    const shown = x.groups.map((g) => g.code)
    const axis = [...x.groups].sort((a, b) => a.axisOrder - b.axisOrder).map((g) => g.code)
    return shown.some((c, i) => c !== axis[i])
  }
  const swaps = Object.entries(r.orderStability ?? {})
    .filter(([, s]) => s < 1)
    .map(([pair, s]) => {
      const [a, b] = pair.split('<') as GroupCode[]
      return t.axis.more.swap(abbrOf(r.groups, a, lang), abbrOf(r.groups, b, lang), pct(1 - s))
    })
  const centerCode = r.axis.centerGroup
  const centerShare = r.axis.centerBootstrap?.[centerCode]

  // Häufigste Mehrheiten als Beispiele
  const top = [...r.coalitions].sort((a, b) => b.count - a.count).slice(0, 4)

  // Muster und Massstab der Beispielsession (fehlen in Exporten vor Regeln 0.11.0)
  const pats = r.patterns
  const patBasis = pats && pats.basis !== r.id ? r.legislature : null
  const scaleRows = [
    { key: 'cross', label: t.scale.rows.cross, s: r.crossCampScale ?? null },
    { key: 'coverage', label: t.scale.rows.coverage, s: pats?.coverage.scale ?? null },
  ].flatMap((x) => (x.s ? [{ ...x, s: x.s }] : []))
  const scaleBasis = scaleRows[0]?.s
  const positionOf = (s: Scale) => {
    if (!s.position) return '–'
    const word = t.scale.position[s.position]
    return isProvisional(r) ? t.scale.provisional(word) : word
  }

  // Kernzahl unter anderen Definitionen und Schwellen
  const main = crossShare(r)
  const counted = r.totals.counted
  const alt = r.alternativeDefinitions ?? {}
  const broadKeys = Object.keys(alt)
    .filter((k) => k.startsWith('broad_'))
    .sort()
  const defs = [
    { key: 'main', label: t.crossCamp.more.defs.main, ...main, current: true },
    ...ALT_KEYS.filter((k) => alt[k]).map((k) => ({ key: k, label: t.crossCamp.more.defs[k], ...alt[k], current: false })),
    ...broadKeys.map((k) => {
      const s = k.slice('broad_'.length)
      const blocks = r.broadCenterBlocks?.[s] ?? []
      return { key: k, label: t.crossCamp.more.defs.broad(pct(Number(s)), join(ab(blocks))), ...alt[k], current: false }
    }),
  ]
  const valueOf = (share: number | null, count: number, of: number) => (share != null ? pct(share) : p.common.of(count, of))

  const spanGroups: SpanGroup[] = [
    {
      key: 'filter',
      label: t.sensitivity.groups.filter,
      rows: Object.entries(r.sensitivity ?? {})
        .filter(([, x]) => x.main)
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([k, x]) => ({
          key: k,
          label: pct(Number(k)),
          share: x.main?.share ?? null,
          count: x.main?.count ?? 0,
          votes: x.votes,
          current: rules.minMinority != null && k === shareKey(rules.minMinority),
        })),
    },
    {
      key: 'side',
      label: t.sensitivity.groups.side,
      rows: Object.entries(r.sideShareSensitivity ?? {})
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([k, x]) => ({
          key: k,
          label: pct(Number(k)),
          share: x.main.share,
          count: x.main.count,
          votes: x.votes,
          current: rules.sideShare != null && k === shareKey(rules.sideShare),
        })),
    },
    {
      key: 'center',
      label: t.sensitivity.groups.center,
      rows: defs.map((d) => ({ key: d.key, label: d.label, share: d.share, count: d.count, votes: counted, current: d.current })),
    },
  ].filter((g) => g.rows.length > 0)

  // Typen der Abstimmungen
  const typeRows = VOTE_TYPES.flatMap((k: VoteType) => {
    const x = r.byVoteType?.[k]
    return x && x.votes > 0 ? [{ k, ...x }] : []
  })
  const ruleTypes = rules.voteTypes.filter((k): k is VoteType => (VOTE_TYPES as string[]).includes(k)).map((k) => m.voteType[k])
  // Typ nach Geschäftstyp (ab Regeln 0.17.0): Name des amtlichen Typs, sonst die Abkürzung aus den Regeln
  const byBusinessType = rules.voteTypesByBusinessType
    .filter((x): x is { type: VoteType; codes: string[] } => (VOTE_TYPES as string[]).includes(x.type))
    .map((x) => t.voteTypes.more.byBusinessTypeItem(m.voteType[x.type], join(x.codes.map((c) => t.voteTypes.businessTypes[c] ?? c))))
  const pb = r.perBusinessEqual

  // Beispielabstimmung: Typen aus den Regeln
  const exTypes = rules.exampleVoteTypes.filter((k): k is VoteType => (VOTE_TYPES as string[]).includes(k)).map((k) => m.voteType[k])
  const exTypesText = exTypes.length > 1 ? `${exTypes.slice(0, -1).join(', ')} ${t.combinations.more.or} ${exTypes.at(-1)}` : (exTypes[0] ?? '')

  // Agreement-Index: Rechenbeispiel 20 Ja, 4 Nein, 1 Enthaltung
  const ai = { top: 20, total: 25, rest: 5 }
  const aiResult = ((ai.top - ai.rest / 2) / ai.total).toFixed(2).replace('.', ',')

  const writer = aiWriter(ex.NR) ?? aiWriter(ex.SR)

  const examplesBar = (
    <div className="doc-examples">
      <span className="control-label">{p.common.examples}</span>
      {reports.length > 1 && (
        <div className="segmented small" role="radiogroup" aria-label={p.common.examples}>
          {reports.map(({ k }) => (
            <button key={k} type="button" role="radio" aria-checked={k === council} onClick={() => setChosen(k)}>
              {m.council[k]}
            </button>
          ))}
        </div>
      )}
      <span className="note">{p.common.exampleState(`${reports.length > 1 ? '' : `${cName}, `}${session}`, isProvisional(r), standSummary([r], m).line)}</span>
    </div>
  )

  return (
    <DocPage
      crumb={m.nav.method}
      kicker={t.kicker}
      title={t.title}
      intro={t.intro}
      meta={
        <p className="doc-meta">
          <Rich text={t.meta(v)} />
        </p>
      }
      toc={toc}
      detailsTitle={mb.detailsTitle}
      hero={
        <ol className="glass-steps" aria-label={mb.stepsLabel} style={{ '--steps': t.steps.length } as CSSProperties}>
          {t.steps.map((st, i) => (
            <li key={st.id}>
              <a href={`#${st.id}`} onClick={jump(st.id)}>
                <span className="gs-n" aria-hidden="true">
                  {i + 1}
                </span>
                <strong>{st.title.replace(/\.$/, '')}</strong>
                <span>{st.text}</span>
              </a>
            </li>
          ))}
        </ol>
      }
      top={
        <>
          <FootSection id="counts" title={t.filter.title}>
            <div className="foot-grid two">
              {rules.minMinority != null && (
                <div className="card foot-card">
                  <span className="eyebrow">{mb.threshold}</span>
                  <span className="big-num">
                    <b>{pct(rules.minMinority, m)}</b> {mb.thresholdUnit}
                  </span>
                  <span className="note">{mb.thresholdText(v.minVotes)}</span>
                </div>
              )}
              <div className="card foot-card">
                <span className="eyebrow">{mb.sessionCouncil(session, cName)}</span>
                <span className="big-num">
                  <b>{counted}</b> {mb.countedOf(r.totals.votes)}
                </span>
                <span className="cnt-bar" role="img" aria-label={`${cName}${m.punct.colon}${p.common.of(counted, r.totals.votes)}`}>
                  <i style={{ width: `${r.totals.votes ? (counted / r.totals.votes) * 100 : 0}%` }} />
                  <i className="rest" />
                </span>
              </div>
            </div>
          </FootSection>
          {rules.sideShare != null && (
            <FootSection id="position-ex" title={t.position.title} tone="grey">
              <ul className="foot-grid three plain">
                {POS_EXAMPLES.map(([y, n]) => {
                  const share = y / (y + n)
                  const label =
                    y === n ? mb.position.split : rules.narrowBelow != null && share < rules.narrowBelow ? mb.position.narrow(pct(share, m)) : mb.position.yes
                  return (
                    <li key={`${y}-${n}`} className="card foot-card">
                      <span className="cnt-bar pos-bar" role="img" aria-label={mb.position.barLabel(y, n, label)}>
                        <i style={{ width: `${share * 100}%` }} />
                        <i className="rest solid" />
                      </span>
                      <strong>{label}</strong>
                      <span className="note">{mb.position.votes(y, n)}</span>
                    </li>
                  )
                })}
              </ul>
              <p className="note foot-note">
                {mb.position.note(v.sideShareHalf ? mb.position.half : pct(rules.sideShare, m), rules.narrowBelow != null ? pct(rules.narrowBelow, m) : null)}
              </p>
            </FootSection>
          )}
          <FootSection id="axis-ex" title={t.axis.title}>
            <ul className="card axis-strip" aria-label={`${cName}, ${m.scope.legislatureN(r.legislature)}`}>
              {[...r.groups]
                .sort((a, c) => a.axisOrder - c.axisOrder)
                .map((g) => (
                  <li key={g.code} style={{ flexGrow: g.seats }} aria-label={mb.axis.seats(pick(g.abbr, lang), g.seats, g.code === centerCode)}>
                    <i className={g.code === centerCode ? 'is-center' : undefined} style={{ background: `var(--g-${g.code}, var(--g-other))` }} />
                    <strong aria-hidden="true">{pick(g.abbr, lang)}</strong>
                    <span className="note" aria-hidden="true">
                      {g.seats}
                    </span>
                  </li>
                ))}
            </ul>
            <p className="note foot-note">{mb.axis.note(cName, m.scope.legislatureN(r.legislature))}</p>
          </FootSection>
          <FootSection id="more-method" title={mb.more} tone="grey">
            <ul className="foot-grid four plain">
              {SECTIONS.map((id) => (
                <li key={id}>
                  <a className="card more-card" href={`#${id}`} onClick={jump(id)}>
                    {titleOf(id)}
                    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
                      <path d="M6 3.5L10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </a>
                </li>
              ))}
            </ul>
          </FootSection>
        </>
      }
    >
      {examplesBar}

      <DocSection
        {...sec('scope')}
        lead={t.scope.lead(v)}
        more={
          <RichList
            items={[
              t.scope.more.source,
              [t.scope.more.small, ...excluded].join(' '),
              t.scope.more.independents,
              t.scope.more.names,
              t.scope.more.absent,
            ]}
          />
        }
      />

      <DocSection {...sec('outcome')} lead={t.outcome.lead(v)} more={<RichList items={t.outcome.more} />} />

      <DocSection
        {...sec('filter')}
        lead={t.filter.lead(v)}
        more={
          <RichList
            items={[
              t.filter.more.share,
              t.filter.more.example(pct(shareA), shareA >= minMinority, pct(shareB), shareB >= minMinority),
              t.filter.more.minimum(v),
            ]}
          />
        }
      >
        <p className="doc-live">{t.filter.live(cName, session, counted, r.totals.votes)}</p>
      </DocSection>

      <DocSection
        {...sec('position')}
        lead={t.position.lead(v)}
        more={<RichList items={[t.position.more.present(v.sideShareHalf), t.position.more.tie, t.position.more.noSide, t.position.more.narrow]} />}
      >
        {rules.sideShare != null && <PositionBars sideShare={rules.sideShare} narrowBelow={rules.narrowBelow} />}
      </DocSection>

      <DocSection
        {...sec('axis')}
        lead={t.axis.lead}
        more={
          <RichList
            items={[
              t.axis.more.pairs,
              `${t.axis.more.mds} ${t.axis.more.explained(cName, pct(r.axis.explainedVariance))}`,
              t.axis.more.direction(v),
              [
                t.axis.more.bootstrap(v),
                centerShare != null ? t.axis.more.centerShare(cName, abbrOf(r.groups, centerCode, lang), pct(centerShare)) : null,
                ...swaps,
              ]
                .filter(Boolean)
                .join(' '),
              t.axis.more.seats,
              [
                t.axis.more.display(orderLabel),
                ...reports.filter(({ r: x }) => differs(x)).map(({ k, r: x }) => t.axis.more.differs(m.council[k], join(axisOrderOf(x)))),
              ].join(' '),
            ]}
          />
        }
      >
        <figure className="doc-figure" aria-label={t.axis.vizLabel(cName)}>
          <AxisChart report={r} />
          <figcaption className="note">
            {`${cName}${m.punct.colon}${axisOrderOf(r).join(' · ')}. ${t.axis.center}${m.punct.colon}${abbrOf(r.groups, centerCode, lang)}. `}
            {t.axis.basis(join((r.axisSessions ?? [r.id]).map((id) => sessionNameOf(id, sessions, lang, m) ?? id)))}
          </figcaption>
        </figure>
      </DocSection>

      <DocSection
        {...sec('cross-camp')}
        lead={t.crossCamp.lead}
        more={
          <>
            <RichP text={t.crossCamp.more.altIntro(cName, session)} />
            <table className="doc-table">
              <thead>
                <tr>
                  <th scope="col">{t.crossCamp.more.columns.definition}</th>
                  <th scope="col" className="num">
                    {t.crossCamp.more.columns.cross}
                  </th>
                </tr>
              </thead>
              <tbody>
                {defs.map((d) => (
                  <tr key={d.key} className={d.current ? 'current' : undefined}>
                    <td>
                      {d.label}
                      {d.current && <span className="span-current"> ({t.sensitivity.current})</span>}
                    </td>
                    <td className="num">{valueOf(d.share, d.count, counted)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.belowMinimum && <p className="note">{p.common.belowMinimum(v.minVotes)}</p>}
            <RichList items={[t.crossCamp.more.why, t.crossCamp.more.broad, t.crossCamp.more.noSide]} />
          </>
        }
      >
        <CampScheme report={r} council={cName} />
        <h3 className="doc-h3">{t.crossCamp.examplesTitle(cName, session)}</h3>
        <div className="doc-table-wrap">
          <table className="doc-table">
            <thead>
              <tr>
                <th scope="col">{t.crossCamp.columns.majority}</th>
                <th scope="col">{t.crossCamp.columns.against}</th>
                <th scope="col">{t.crossCamp.columns.cross}</th>
                <th scope="col" className="num">
                  {t.crossCamp.columns.votes}
                </th>
              </tr>
            </thead>
            <tbody>
              {top.map((c, i) => (
                <tr key={i}>
                  <td>{ab(c.majority).join(', ')}</td>
                  <td>{c.minority.length ? ab(c.minority).join(', ') : t.crossCamp.none}</td>
                  <td>{c.type === 'cross_camp' ? p.common.yes : c.type === 'one_camp' ? p.common.no : m.coalitionType.undetermined}</td>
                  <td className="num">{c.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">{t.crossCamp.outside}</p>
      </DocSection>

      <DocSection
        {...sec('patterns')}
        lead={t.patterns.lead(v)}
        more={
          <RichList
            items={[
              t.patterns.more.glyph,
              t.patterns.more.rank,
              t.patterns.more.type,
              t.patterns.more.others(v),
              t.patterns.more.headline(v),
              t.patterns.more.business,
            ]}
          />
        }
      >
        {pats && pats.items.length > 0 && (
          <>
            <h3 className="doc-h3">{t.patterns.examplesTitle(cName, session)}</h3>
            <div className="doc-table-wrap">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th scope="col">{t.patterns.columns.majority}</th>
                    <th scope="col">{t.patterns.columns.others}</th>
                    <th scope="col">{t.patterns.columns.cross}</th>
                    <th scope="col" className="num">
                      {t.patterns.columns.count}
                    </th>
                    {!r.belowMinimum && (
                      <th scope="col" className="num">
                        {t.patterns.columns.share}
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {pats.items.map((x) => (
                    <tr key={x.index}>
                      <td>
                        <span className="doc-pattern">
                          <PatternGlyph groups={orderedGroups(r)} majority={x.majority} />
                          <span>{ab(x.majority).join(', ')}</span>
                        </span>
                      </td>
                      <td>{x.others.length ? ab(x.others).join(', ') : t.patterns.none}</td>
                      <td>{x.type === 'cross_camp' ? p.common.yes : x.type === 'one_camp' ? p.common.no : m.coalitionType.undetermined}</td>
                      <td className="num">{x.count}</td>
                      {!r.belowMinimum && <td className="num">{x.share != null ? pct(x.share) : '–'}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="note">
              {t.patterns.note(patBasis, pats.other.count, pats.other.combinations, pats.coverage.count, counted)}
              {r.belowMinimum ? ` ${p.common.belowMinimum(v.minVotes)}` : ''}
            </p>
          </>
        )}
      </DocSection>

      <DocSection
        {...sec('scale')}
        lead={t.scale.lead}
        more={
          <RichList
            items={[
              t.scale.more.basis(v),
              t.scale.more.minimum(v),
              t.scale.more.rounding(v),
              t.scale.more.provisional,
              t.scale.more.below(v),
              t.scale.more.legislature,
              t.scale.more.meaning,
            ]}
          />
        }
      >
        {pats &&
          (scaleBasis ? (
            <>
              <h3 className="doc-h3">{t.scale.examplesTitle(cName, session)}</h3>
              <div className="doc-table-wrap">
                <table className="doc-table">
                  <thead>
                    <tr>
                      <th scope="col">{t.scale.columns.metric}</th>
                      <th scope="col" className="num">
                        {t.scale.columns.value}
                      </th>
                      <th scope="col" className="num">
                        {t.scale.columns.band}
                      </th>
                      <th scope="col">{t.scale.columns.position}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {scaleRows.map((x) => (
                      <tr key={x.key}>
                        <td>{x.label}</td>
                        <td className="num">{pct(x.s.value)}</td>
                        <td className="num">{t.scale.range(pct(x.s.min), pct(x.s.max))}</td>
                        <td>{positionOf(x.s)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="note">
                {t.scale.basis(scaleBasis.sessions.length, scaleBasis.basis === 'previous_legislature')}
                {isProvisional(r) ? ` ${t.scale.running}` : ''}
              </p>
            </>
          ) : (
            <p className="note">
              {`${cName}, ${session}${m.punct.colon}${t.scale.none}`}
              {r.belowMinimum ? ` ${p.common.belowMinimum(v.minVotes)}` : ''}
            </p>
          ))}
      </DocSection>

      <DocSection
        {...sec('vote-types')}
        lead={t.voteTypes.lead}
        more={
          <RichList
            items={[
              t.voteTypes.more.types(join(ruleTypes), m.voteType.detail, byBusinessType.length ? byBusinessType.join(m.punct.semicolon) : null),
              t.voteTypes.more.minimum(v),
              t.voteTypes.more.perBusiness(v),
              pb ? t.voteTypes.more.perBusinessLive(cName, pb.businesses, pb.share != null ? pct(pb.share) : null) : null,
            ]}
          />
        }
      >
        <div className="doc-table-wrap">
          <table className="doc-table">
            <thead>
              <tr>
                <th scope="col">{t.voteTypes.columns.type}</th>
                <th scope="col" className="num">
                  {t.voteTypes.columns.votes}
                </th>
                <th scope="col" className="num">
                  {t.voteTypes.columns.cross}
                </th>
                <th scope="col" className="num">
                  {t.voteTypes.columns.share}
                </th>
              </tr>
            </thead>
            <tbody>
              {typeRows.map((x) => (
                <tr key={x.k}>
                  <td>{m.voteType[x.k]}</td>
                  <td className="num">{x.votes}</td>
                  <td className="num">{x.cross}</td>
                  <td className="num">{x.share != null ? pct(x.share) : t.voteTypes.tooFew}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">{`${cName}, ${session}.`}</p>
      </DocSection>

      <DocSection
        {...sec('topics')}
        lead={t.topics.lead(base.topicFields?.fields.length ?? null)}
        more={<RichList items={[t.topics.more.table(base.topicFields?.version ?? null), t.topics.more.counts, t.topics.more.filter]} />}
      />

      <DocSection
        {...sec('sensitivity')}
        lead={t.sensitivity.lead}
        more={<RichList items={[t.sensitivity.more.same, t.sensitivity.more.minimum(v)]} />}
      >
        <SpanChart groups={spanGroups} main={main.share} />
        <p className="note">
          {`${cName}, ${session}.`} {r.belowMinimum ? p.common.belowMinimum(v.minVotes) : ''}
        </p>
      </DocSection>

      <DocSection
        {...sec('cohesion')}
        lead={t.cohesion.lead}
        more={
          <>
            <RichP text={t.cohesion.more.classes} />
            <RichP text={t.cohesion.more.index} />
            <AgreementFormula />
            <RichP text={t.cohesion.more.example(ai.top, ai.total, ai.rest, (ai.rest / 2).toString().replace('.', ','), aiResult)} />
          </>
        }
      />

      <DocSection
        {...sec('combinations')}
        lead={t.combinations.lead}
        more={
          <RichList
            items={[
              exTypesText ? t.combinations.more.example(exTypesText, rules.exampleCountBy === 'constellation') : null,
              rules.exampleTieBreak ? t.combinations.more.tie : null,
              rules.exampleFallback ? t.combinations.more.fallback : null,
              t.combinations.more.together,
              t.combinations.more.seats,
              t.combinations.more.counts(v),
            ]}
          />
        }
      />

      <DocSection {...sec('revisions')} lead={t.revisions.lead} more={<RichList items={t.revisions.more} />} />

      <DocSection
        {...sec('ai-texts')}
        lead={t.aiTexts.lead}
        more={
          <RichList
            items={[
              writer ? t.aiTexts.more.writer(writer.label, writer.model) : t.aiTexts.more.writerUnknown,
              t.aiTexts.more.sources,
              t.aiTexts.more.quotes(m.ai.showEvidence),
              t.aiTexts.more.review(m.ai.chipUnreviewed),
              t.aiTexts.more.style,
              t.aiTexts.more.languages,
              t.aiTexts.more.hand(m.ai.chipWritten, m.rd.aiTranslatedUnreviewed, m.rd.aiTranslatedReviewed),
            ]}
          />
        }
      />

      <DocSection {...sec('limits')}>
        <RichList items={t.limits.items} />
      </DocSection>

      <DocSection {...sec('references')}>
        <RichList items={t.references.items(v)} />
      </DocSection>
    </DocPage>
  )
}

function sessionNameOf(
  id: string,
  sessions: IndexedSession[] | null,
  lang: Parameters<typeof sessionTitle>[1],
  m: Parameters<typeof sessionTitle>[2],
): string | null {
  const s = sessions?.find((x) => x.id === id)
  return s ? sessionTitle(s, lang, m) : null
}
