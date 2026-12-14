import { useMemo } from 'react'
import type { LocalizedText, ScopeIndex, SessionReport } from '../data/types'
import { dec2, formatDayLong, listJoin, pct, pick, useI18n, voteSubline } from '../i18n'
import { DataStatus } from '../layout/DataStatus'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { Link } from '../layout/Link'
import { councilCrumbs } from '../lib/crumbs'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { type CouncilSlug, businessPath, sectionPath, votePath } from '../lib/route'
import { coalitionSentence } from '../lib/sentences'
import { sessionTitle } from '../lib/sessions'
import { chronological, committeeNames, localizedUrl, sidesOf, subjectText, voteKind, voteLabel } from '../lib/votes'
import { excludedSeats } from '../lib/seats'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { aiSentences, aiTextsOf } from '../lib/aiTexts'
import { businessTopics } from '../lib/topics'
import { useReportHead } from '../lib/useReport'
import { Hemicycle } from '../viz/Hemicycle'
import { PatternGlyph } from '../viz/PatternGlyph'
import { SameBusiness } from '../viz/SameBusiness'
import { VoteUsual } from '../viz/VoteUsual'
import { AiSummary } from '../viz/AiText'
import { KommissionFigure, MajorityFigure, Nugget } from '../viz/Nugget'
import { TopicPills } from '../viz/Topics'

// Schwelle aus den mitgelieferten Regeln lesen, nie fest im Code
function ruleNumber(rules: Record<string, unknown>, section: string, key: string): number | null {
  const s = rules[section]
  if (!s || typeof s !== 'object') return null
  const v = (s as Record<string, unknown>)[key]
  return typeof v === 'number' ? v : null
}

// Session des anderen Rats zur selben Zeit (gleiche Session-ID der Parlamentsdienste), sonst die
// jüngste davor: Sitzzahl für das Häppchen «Kommission». Ohne Index oder Session null (dann kein Bild).
function sessionAtSameTime(index: ScopeIndex | null | undefined, report: SessionReport): string | null {
  if (!index) return null
  const all = index.legislatures.flatMap((l) => l.sessions)
  const scope = report.id.slice(report.id.indexOf('-') + 1)
  const same = all.find((s) => s.id.slice(s.id.indexOf('-') + 1) === scope)
  if (same) return same.id
  return all.filter((s) => s.start <= report.start).sort((a, b) => a.start.localeCompare(b.start)).at(-1)?.id ?? null
}

interface Props {
  report: SessionReport
  council: CouncilSlug
  scope: string
  voteId: string
}

// Ja/Nein-Bedeutung: Die Parlamentsdienste erfassen sie meist nur in einer Sprache (gleicher
// Wortlaut in de, fr und it, Bau 7.12.2026). Dann als Originalwortlaut kennzeichnen.
function singleLanguage(t: LocalizedText | null | undefined): boolean {
  return !!t && !!t.de && t.de === t.fr && t.fr === t.it
}

// Abstimmung im Detail (A57, Tafeln StandAbstimmung und StandAbstimmungMobil): schlanker Kopf mit
// Ergebnissatz und Sitzbild, darunter «Das Geschäft» (Themen, KI-Karte, Häppchen «Kommission») und
// «Wer mit wem, und ist das gewöhnlich?» (Begründung, Vergleich mit den Mustern, Häppchen
// «Mehrheit»), dann die Tabelle mit dem Datenstand, Abstimmungen zum selben Geschäft und die
// amtlichen Angaben mit dem Link zur Geschäftsseite. Nie zwei Häppchen direkt untereinander.
export function VotePage({ report, council, scope, voteId }: Props) {
  const { lang, m } = useI18n()
  const index = useCouncilIndex(council)
  const groups = useMemo(() => orderedGroups(report), [report])
  const list = useMemo(() => chronological(report.votes), [report])
  const i = list.findIndex((v) => v.id === voteId)
  const vote = list[i]
  const listHref = sectionPath(lang, 'votes', council, scope)
  // Häppchen «Was macht eine Kommission?» nur bei Geschäften mit federführender Kommission. Das Bild
  // braucht die Sitze beider Räte: diesen aus dem Bericht, den anderen aus dessen Session zur selben Zeit.
  const voteBusiness = vote?.businessId != null ? report.businesses?.[String(vote.businessId)] : undefined
  const hasCommittee = committeeNames(voteBusiness, lang).length > 0
  const otherIndex = useCouncilIndex(council === 'nr' ? 'sr' : 'nr')
  const otherHead = useReportHead(hasCommittee ? sessionAtSameTime(otherIndex, report) : null)

  if (!vote) {
    return (
      <main className="page wrap" id="main">
        <p className="state">
          {m.detail.notFound} <Link href={listHref}>{m.detail.back}</Link>
        </p>
      </main>
    )
  }

  const prev = list[i - 1]
  const next = list[i + 1]
  const business = vote.businessId != null ? report.businesses?.[String(vote.businessId)] : undefined
  const sides = sidesOf(vote)
  const sentence = coalitionSentence(report.groups, { majority: sides.majority, minority: sides.minority, other: sides.other }, lang, m)
  const o = vote.result.outcome
  const headline =
    o === 'undetermined'
      ? m.detail.headlineTie(vote.result.yes, vote.result.no)
      : sentence
        ? m.detail.headline(m.detail.outcome[o], vote.result.yes, vote.result.no, sentence)
        : m.detail.headlineBare(m.detail.outcome[o], vote.result.yes, vote.result.no)
  const day = report.sittingDays[vote.sittingDay - 1] ?? vote.start.slice(0, 10)
  const subject = voteSubline(vote.draft, subjectText(pick(vote.subject, lang), vote.voteType, report.source.rules, m.voteType[vote.voteType]), lang, m)
  const kind = voteKind(vote)
  const list2 = (codes: typeof sides.majority) => listJoin(abbrs(report.groups, codes, lang), m)

  let why: string
  if (vote.filtered && vote.filterReason === 'tie') why = m.detail.why.tie
  else if (vote.filtered) {
    const share = ruleNumber(report.source.rules, 'filter', 'min_minority_share')
    why = share != null ? m.detail.why.nearUnanimous(pct(share)) : m.vote.filtered
  } else if (vote.coalitionType === 'cross_camp' && vote.crossCampBecause)
    why = m.detail.why.cross(list2(vote.crossCampBecause.left), list2(vote.crossCampBecause.right))
  else if (vote.coalitionType === 'one_camp') why = m.detail.why.one
  else why = m.detail.why.undetermined

  // Knappe Positionen (Entscheid): stärkste Option unter der Schwelle aus rules.yaml,
  // nur gekennzeichnet, ändert keine Zahl
  const narrow = vote.groups
    .filter((g) => g.narrow)
    .map((g) => m.detail.narrowItem(list2([g.group]), Math.max(g.yes, g.no, g.abstain), g.yes + g.no + g.abstain))
  const narrowText = narrow.length ? m.detail.narrow(listJoin(narrow, m)) : ''

  const url = localizedUrl(business?.urls.curiaVista ?? vote.business.url, lang)
  const topicNames = (business?.officialTopics ?? []).map((k) => pick(report.topics?.[k], lang)).filter(Boolean)
  const responsible = pick(business?.authority, lang)
  const committees = committeeNames(business, lang)
  const meaningYes = pick(vote.meaningYes, lang)
  const meaningNo = pick(vote.meaningNo, lang)
  const meaningOriginal = (!meaningYes || singleLanguage(vote.meaningYes)) && (!meaningNo || singleLanguage(vote.meaningNo))
  const leg = index?.legislatures.find((l) => l.sessions.some((x) => x.id === report.id))
  const hasTopics = businessTopics(report, vote.businessId).length > 0
  const aiTexts = aiTextsOf(business)
  const hasAi = !!aiTexts && (['teaser', 'summary', 'summaryEasy'] as const).some((f) => aiSentences(aiTexts, f, lang))
  const hasFacts = topicNames.length > 0 || !!responsible || committees.length > 0 || !!url || vote.businessId != null
  // Häppchen «Mehrheit»: Sitze des Rats aus dem Bericht; ältere Exporte ohne Sitze zeigen es nicht
  const seatsTotal = (report as Partial<SessionReport>).councilSeats?.total ?? null

  const otherReport = otherHead?.state === 'ready' ? otherHead.data : null
  const kom = otherReport
    ? {
        nr: (report.council === 'NR' ? report : otherReport).councilSeats.total,
        sr: (report.council === 'SR' ? report : otherReport).councilSeats.total,
        seatsNote: m.intro.seatsAsOf(
          sessionTitle(report, lang, m) === sessionTitle(otherReport, lang, m)
            ? sessionTitle(report, lang, m)
            : [report, otherReport].map((r) => `${m.council[r.council]} ${sessionTitle(r, lang, m)}`).join(', '),
        ),
      }
    : null

  // Übrige nur als Anzahl Sitze, ohne Stimmen (keine Auswertung einzelner Ratsmitglieder)
  const restSeats = excludedSeats(vote)

  return (
    <main className="page wrap vote-page" id="main">
      <Breadcrumbs
        items={[
          ...councilCrumbs(lang, m, report, council, scope),
          { label: m.nav.votes, href: listHref },
          { label: voteLabel(vote, m.voteType[vote.voteType]) },
        ]}
      />

      {/* Kopf entschlackt (A57, Tafeln StandAbstimmung): Datum, Ergebnis, Geschäft, Bedeutung von Ja
          und Nein, daneben das Sitzbild. Kein Häppchen im Kopf. */}
      <section className="vote-top">
        <div className="vote-lead-text">
          <p className="kicker">
            {[
              vote.business.number,
              business ? pick(business.type.label, lang) : pick(vote.business.type, lang),
              m.detail.when(formatDayLong(day, m), vote.start.slice(11, 16)),
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <div className="vote-headline">
            {o !== 'undetermined' && sides.majority.length > 0 && <PatternGlyph groups={groups} majority={sides.majority} labels />}
            <h1>{headline}</h1>
          </div>
          <p className="vote-business">
            <strong>{pick(vote.business.title, lang)}</strong>
            {(subject || m.voteType[vote.voteType]) && <span>{[subject, m.voteType[vote.voteType]].filter(Boolean).join(' · ')}</span>}
          </p>
          {(meaningYes || meaningNo) && (
            <div className="vote-meaning-box">
              <dl className="vote-meaning">
                {meaningYes && (
                  <div>
                    <dt>{m.detail.meaningYes}</dt>
                    <dd>{meaningYes}</dd>
                  </div>
                )}
                {meaningNo && (
                  <div>
                    <dt>{m.detail.meaningNo}</dt>
                    <dd>{meaningNo}</dd>
                  </div>
                )}
              </dl>
              {meaningOriginal && <p className="hint">{m.detail.meaningOriginal}</p>}
            </div>
          )}
          {vote.result.qualifiedMajority && vote.result.required != null && <p className="note">{m.detail.qualified(vote.result.required)}</p>}
        </div>
        <section className="vote-seats" aria-labelledby="seats-h">
          <h2 id="seats-h">{m.detail.seatsTitle}</h2>
          <Hemicycle key={vote.id} vote={vote} groups={report.groups} />
        </section>
      </section>

      {/* Das Geschäft: Themen, KI-Karte zum Aufklappen, Häppchen «Kommission». Fehlt alles, entfällt der Abschnitt. */}
      {(hasTopics || hasAi || committees.length > 0) && (
        <section className="vote-sec" aria-labelledby="biz-h">
          <h2 id="biz-h">{m.detail.businessTitle}</h2>
          {hasTopics && <TopicPills report={report} businessId={vote.businessId} max={12} />}
          <AiSummary key={vote.businessId ?? vote.id} business={business} collapsible />
          {committees.length > 0 && <Nugget id="kommission" figure={() => (kom ? <KommissionFigure nr={kom.nr} sr={kom.sr} seatsNote={kom.seatsNote} /> : null)} />}
        </section>
      )}

      {/* Wer mit wem: Begründung der Einordnung, Gewöhnlichkeit, Häppchen «Mehrheit» (von der Startseite, A57) */}
      <section className="vote-sec" aria-labelledby="usual-h">
        <h2 id="usual-h">{m.detail.usualSection}</h2>
        <div className="why">
          <span className={`badge ${kind}`}>{vote.filtered ? m.vote.filtered : m.coalitionType[vote.coalitionType]}</span>
          <p>
            {why} {narrowText && `${narrowText} `}
            <Link href={`${sectionPath(lang, 'method')}#cross-camp`}>{m.carpet.methodLink}</Link>
          </p>
        </div>
        <VoteUsual report={report} vote={vote} leg={leg} />
        {seatsTotal != null && <Nugget id="mehrheit" figure={() => <MajorityFigure total={seatsTotal} council={report.council} />} />}
      </section>

      <details className="vote-table-box">
        <summary>
          <h2 id="table-h">{m.detail.tableTitle}</h2>
          <span className="vote-table-toggle" aria-hidden="true">
            <span className="when-closed">{m.detail.tableOpen}</span>
            <span className="when-open">{m.deeper.hide}</span>
          </span>
        </summary>
        <div className="table-scroll">
          {/* Rollen ausdrücklich, weil die Tabelle am Handy als Karten erscheint (display ändert sonst die Semantik).
              data-label beschriftet die Zahlen in der Kartenansicht. */}
          <table className="vote-table" role="table" aria-labelledby="table-h">
            <thead role="rowgroup">
              <tr role="row">
                <th scope="col" role="columnheader">{m.detail.table.group}</th>
                <th scope="col" role="columnheader" className="num">
                  {m.detail.yes}
                </th>
                <th scope="col" role="columnheader" className="num">
                  {m.detail.no}
                </th>
                <th scope="col" role="columnheader" className="num">
                  {m.detail.abstain}
                </th>
                <th scope="col" role="columnheader" className="num">
                  {m.detail.absent}
                </th>
                <th scope="col" role="columnheader">{m.detail.table.position}</th>
                <th scope="col" role="columnheader" className="num">
                  {m.detail.table.index}
                </th>
                <th scope="col" role="columnheader">{m.detail.table.side}</th>
              </tr>
            </thead>
            <tbody role="rowgroup">
              {groups.map((g) => {
                const vg = vote.groups.find((x) => x.group === g.code)
                if (!vg) return null
                return (
                  <tr key={g.code} role="row">
                    <th scope="row" role="rowheader">
                      <span className="swatch" style={{ background: groupColor(g.code) }} aria-hidden="true" />
                      {pick(g.abbr, lang)}
                    </th>
                    <td role="cell" className="num" data-label={m.detail.yes}>{vg.yes}</td>
                    <td role="cell" className="num" data-label={m.detail.no}>{vg.no}</td>
                    <td role="cell" className="num" data-label={m.detail.abstain}>{vg.abstain}</td>
                    <td role="cell" className="num" data-label={m.detail.absent}>{vg.absent}</td>
                    <td role="cell" className="vt-pos" data-label={m.detail.table.position}>
                      {vg.narrow ? m.detail.positionNarrow(m.detail.position[vg.position]) : m.detail.position[vg.position]}
                    </td>
                    <td role="cell" className="num vt-index" data-label={m.detail.table.index}>
                      {vg.agreementIndex != null ? dec2(vg.agreementIndex) : '–'}
                    </td>
                    <td role="cell" className="vt-side">
                      {vg.inMajority === true ? m.vote.majority : vg.inMajority === false ? m.vote.minority : '–'}
                    </td>
                  </tr>
                )
              })}
              {restSeats > 0 && (
                <tr role="row" className="vt-rest">
                  <th scope="row" role="rowheader">
                    <span className="swatch" style={{ background: 'var(--g-other)' }} aria-hidden="true" />
                    {m.detail.table.othersSeats(restSeats)}
                  </th>
                  <td role="cell" colSpan={7} className="muted">
                    {m.detail.notEvaluated}
                  </td>
                </tr>
              )}
            </tbody>
            <tfoot role="rowgroup">
              <tr role="row">
                <th scope="row" role="rowheader">{m.detail.table.total}</th>
                <td role="cell" className="num" data-label={m.detail.yes}>{vote.result.yes}</td>
                <td role="cell" className="num" data-label={m.detail.no}>{vote.result.no}</td>
                <td role="cell" className="num" data-label={m.detail.abstain}>{vote.result.abstain}</td>
                <td role="cell" className="num" data-label={m.detail.absent}>{vote.result.absent}</td>
                <td role="cell" colSpan={3} className="vt-outcome">
                  {m.vote[o]}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="note">
          {m.detail.indexNote} {m.detail.absentNote}
          {vote.result.president > 0 && ` ${m.detail.presidentNote(vote.result.president)}`}
        </p>
      </details>
      <DataStatus report={report} compact />

      {hasFacts && (
        <div className="vote-context-grid">
          <SameBusiness report={report} vote={vote} council={council} scope={scope} />
          <section className="vote-context" id="context" aria-labelledby="context-h">
            <div className="module-head">
              <h2 id="context-h">{m.detail.context}</h2>
            </div>
            {(topicNames.length > 0 || responsible || committees.length > 0) && (
              <dl className="facts">
                {topicNames.length > 0 && (
                  <>
                    <dt>{m.topics.official}</dt>
                    <dd>
                      {topicNames.join(', ')}
                      {(business?.topicFields?.length ?? 0) > 0 && <span className="facts-hint">{m.topics.officialHint}</span>}
                    </dd>
                  </>
                )}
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
              </dl>
            )}
            <div className="vote-context-links">
              {/* Geschäftsseite beider Räte (/{lang}/business/{id}/), Wortlaut wie auf der Session-Seite */}
              {vote.businessId != null && (
                <p className="same-all">
                  <Link href={businessPath(lang, vote.businessId)}>{m.sessionPage.toBusiness} →</Link>
                </p>
              )}
              {url && (
                <p>
                  <a href={url} target="_blank" rel="noreferrer">
                    {m.vote.businessLink}
                  </a>
                </p>
              )}
            </div>
          </section>
        </div>
      )}

      <nav className="pager" aria-label={m.votes.open}>
        {prev ? (
          <Link href={votePath(lang, council, scope, prev.id)} rel="prev">
            ← {m.detail.prev}
            <span>
              {prev.business.number ?? m.voteType[prev.voteType]} · {prev.start.slice(11, 16)}
            </span>
          </Link>
        ) : (
          <span />
        )}
        {next && (
          <Link href={votePath(lang, council, scope, next.id)} rel="next" className="next">
            {m.detail.next} →
            <span>
              {next.business.number ?? m.voteType[next.voteType]} · {next.start.slice(11, 16)}
            </span>
          </Link>
        )}
      </nav>
    </main>
  )
}
