import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { useMemo } from 'react'
import type { BusinessAcross, Lang, SessionReport } from '../data/types'
import { type Messages, dec2, formatDayLong, listJoin, pct, pick, useI18n, voteSubline } from '../i18n'
import { StandCapsule } from '../layout/StandCapsule'
import { AiMarkIcon, AiMarkName, Arrow, TopicChips } from '../layout/RdParts'
import { Link } from '../layout/Link'
import { EmbedFrame, EmbedMissing } from '../layout/Embed'
import { type ShareContext, useEmbed } from '../layout/embedSlot'
import { voteSentence } from '../lib/shareSentence'
import { councilCrumbs } from '../lib/crumbs'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { usePageHead } from '../lib/pageHead'
import { type CouncilSlug, businessPath, reportPath, sectionPath, votePath } from '../lib/route'
import { coalitionSentence } from '../lib/sentences'
import { sessionTitle } from '../lib/sessions'
import { chronological, committeeNames, localizedUrl, sidesOf, voteKind, voteLabel } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { shownSubject, yesMeaning } from '../lib/voteText'
import { excludedSeats } from '../lib/seats'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { aiMark, aiSentences, aiTextsOf, joinSentences } from '../lib/aiTexts'
import { businessTopics, topicLabel } from '../lib/topics'
import { isWithBill } from '../lib/nuggets'
import { Hemicycle } from '../viz/Hemicycle'
import { PatternGlyph } from '../viz/PatternGlyph'
import { SHARED_TARGET } from '../lib/motion'
import { VoteUsual } from '../viz/VoteUsual'
import { MajorityFigure, Nugget, ReiseFigure } from '../viz/Nugget'
import { vorlagenOf } from '../lib/compat'
import { placeOfVote } from '../lib/vorlagen'
import { StandSection } from '../viz/StandNow'
import { VorlagePlace } from '../viz/Vorlagen'

// Schwelle aus den mitgelieferten Regeln lesen, nie fest im Code
function ruleNumber(rules: Record<string, unknown>, section: string, key: string): number | null {
  const s = rules[section]
  if (!s || typeof s !== 'object') return null
  const v = (s as Record<string, unknown>)[key]
  return typeof v === 'number' ? v : null
}

interface Props {
  report: SessionReport
  council: CouncilSlug
  scope: string
  voteId: string
  across: BusinessAcross | null // Geschäft aus seiner Schale, nur bei Gesamt- und Schlussabstimmungen und Vorstössen
  title: string // Titel der Seite aus App.tsx (wie document.title)
}

// Ergebnissatz im Kopf der Abstimmung: Ergebnis, Stimmen und, wenn bestimmbar, wer mit wem stimmte
function voteHeadline(vote: SessionReport['votes'][number], report: SessionReport, lang: Lang, m: Messages): string {
  const sides = sidesOf(vote)
  const sentence = coalitionSentence(report.groups, { majority: sides.majority, minority: sides.minority, other: sides.other }, lang, m)
  const o = vote.result.outcome
  return o === 'undetermined'
    ? m.detail.headlineTie(vote.result.yes, vote.result.no)
    : sentence
      ? m.detail.headline(m.detail.outcome[o], vote.result.yes, vote.result.no, sentence)
      : m.detail.headlineBare(m.detail.outcome[o], vote.result.yes, vote.result.no)
}

// Abstimmung im Detail (A57, Tafeln StandAbstimmung und StandAbstimmungMobil): schlanker Kopf mit
// Ergebnissatz und Sitzbild, darunter «Wer mit wem?» (Begründung, Vergleich mit den Mustern), die
// Tabelle mit Häppchen «Mehrheit», «Das Geschäft» (Themen, KI-Satz, Häppchen «Reise») mit dem Link
// zur Geschäftsseite und Weiter. Nie zwei Häppchen direkt untereinander.
export function VotePage({ report, council, scope, voteId, across, title: pageTitle }: Props) {
  const { lang, m } = useI18n()
  const index = useCouncilIndex(council)
  const groups = useMemo(() => orderedGroups(report), [report])
  const list = useMemo(() => chronological(report.votes), [report])
  const i = list.findIndex((v) => v.id === voteId)
  const vote = list[i]
  const listHref = sectionPath(lang, 'votes', council, scope)
  // Kopf zur Laufzeit (Abstimmungen werden nicht vorgerendert): Beschreibung ist der Ergebnissatz im
  // Kopf. Unbekannte Abstimmung ohne Index wie andere fehlende Seiten.
  const headline = vote ? voteHeadline(vote, report, lang, m) : null
  usePageHead({ lang, path: `${council}/${scope}/votes/${voteId}/`, title: pageTitle, description: headline ?? m.detail.notFound, noindex: !vote })
  const embed = useEmbed()

  if ((!vote || headline == null) && embed) return <EmbedMissing />
  if (!vote || headline == null) {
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
  const o = vote.result.outcome
  const day = report.sittingDays[vote.sittingDay - 1] ?? vote.start.slice(0, 10)
  const subject = voteSubline(vote.draft, localSubject(shownSubject(pick(vote.subject, lang), vote.voteType, report.source.rules, m.voteType[vote.voteType]), lang), lang, m)
  const kind = voteKind(vote)
  const glyph = o !== 'undetermined' && !vote.filtered && sides.majority.length > 0 ? <PatternGlyph groups={groups} majority={sides.majority} /> : null
  // Kopfsatz wie auf der Tafel: fett bis zum ersten Doppelpunkt («Angenommen mit 132 zu 63:»), danach normal
  const colonAt = headline.indexOf(':')
  const headSplit = colonAt > 0 ? { lead: headline.slice(0, colonAt + 1), rest: headline.slice(colonAt + 1) } : { lead: headline, rest: '' }
  // Ist der Titel der Entwurf selbst, nennt die Zeile nur noch den Gegenstand (z. B. «Art. 10»)
  const shown = localSubject(shownSubject(pick(vote.subject, lang), vote.voteType, report.source.rules, m.voteType[vote.voteType]), lang).trim()
  const heroSubject = pick(vote.draft?.title, lang).trim() ? shown : subject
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
  // Bedeutung von Ja und Nein nur als feste Formel aus den Regeln
  const meaning = yesMeaning(vote.meaningYes, report.source.rules)
  const leg = index?.legislatures.find((l) => l.sessions.some((x) => x.id === report.id))
  const hasTopics = businessTopics(report, vote.businessId).length > 0
  const aiTexts = aiTextsOf(business)
  const teaser = aiTexts ? aiSentences(aiTexts, 'teaser', lang) : null
  const hasAi = !!teaser
  // Kennzeichnung des Satzes: KI geprüft oder ungeprüft, von Menschen geschrieben oder daraus mit KI übersetzt
  const teaserMark = aiTexts && teaser ? aiMark(aiTexts, 'teaser', teaser.lang) : 'unreviewed'
  const hasFacts = topicNames.length > 0 || !!responsible || committees.length > 0 || !!url || vote.businessId != null
  // Häppchen «Mehrheit»: Sitze des Rats aus dem Bericht; ältere Exporte ohne Sitze zeigen es nicht
  const seatsTotal = (report as Partial<SessionReport>).councilSeats?.total ?? null

  // Häppchen «Reise»: nur, wenn dieses Geschäft im Bericht mehrere Abstimmungen hat und einen Erlass behandelt
  const manyVotes = vote.businessId != null && isWithBill(business?.type) && list.filter((v) => v.businessId === vote.businessId).length > 1

  // Übrige nur als Anzahl Sitze, ohne Stimmen (keine Auswertung einzelner Ratsmitglieder)
  const restSeats = excludedSeats(vote)

  const title = pick(vote.draft?.title, lang).trim() || pick(vote.business.title, lang).trim()
  const businessTitle = pick(vote.business.title, lang).trim()
  const topicChips = businessTopics(report, vote.businessId).map((id) => ({ id, label: topicLabel(report, id, lang) }))
  const sessionName = sessionTitle(report, lang, m)
  // Kurzbeschriebe zu Vorlagen (businesses[<id>].vorlagen): Vorlage und Artikel dieser Abstimmung
  // Teilen-Menü und Einbettung von «Wer mit wem?» (M2.2): Satz aus Titel, Art, Ergebnissatz und Einordnung
  const label = voteLabel(vote, m.voteType[vote.voteType])
  const share: ShareContext = { page: 'vote', period: sessionName, councils: m.council[report.council], heads: [report], source: report.source, note: 'vote' }
  const usualSection = (
    <PageSection
      id="wer-mit-wem"
      title={m.detail.usualSection}
      sub={m.rd.vote.usualSub}
      menu={{ ctx: share, sentence: voteSentence(title, label, headline, vote.filtered ? m.vote.filtered : m.coalitionType[vote.coalitionType], m) }}
    >
      {/* Tafel DSAbstimmung: links das Zeichen der Mehrheit, in der Mitte Einordnung und Vergleich,
          rechts das Band; die Begründung der Einordnung klein darunter */}
      <div className={`card rd-card rd-why${glyph ? ' has-glyph' : ''}`}>
        {glyph && <span className="rd-why-glyph">{glyph}</span>}
        <div className="rd-why-main">
          <span className={`badge ${kind}`}>{vote.filtered ? m.vote.filtered : m.coalitionType[vote.coalitionType]}</span>
          <VoteUsual report={report} vote={vote} leg={leg} />
          <p className="rd-why-note">
            {why} {narrowText && `${narrowText} `}
            <Link href={`${sectionPath(lang, 'method')}#cross-camp`}>{m.carpet.methodLink}</Link>
          </p>
        </div>
      </div>
    </PageSection>
  )
  if (embed)
    return (
      <EmbedFrame ctx={share} anchor={embed} what={[label, title].filter(Boolean).join(' · ')}>
        {usualSection}
      </EmbedFrame>
    )
  const vorlagen = vorlagenOf(business?.vorlagen)
  const hit = vorlagen ? placeOfVote(vorlagen, council, vote.id, vote.draft?.number) : null
  const place = vorlagen && hit ? { vorlagen, ...hit } : null

  return (
    <main className="page rd-page vote-page" id="main">
      <PageHero
        id="vote-h1"
        crumbs={[...councilCrumbs(lang, m, report, council, scope), { label: m.nav.votes, href: listHref }, { label: voteLabel(vote, m.voteType[vote.voteType]) }]}
        tags={
          <>
            <span className="tag tag-outline rd-tag-wrap">
              {[vote.business.number, m.voteType[vote.voteType], m.detail.when(formatDayLong(day, m), vote.start.slice(11, 16))].filter(Boolean).join(' · ')}
            </span>
            <StandCapsule heads={[report]} />
          </>
        }
        title={title}
        aside={
          // Gegenseite des geteilten Elements: das angetippte Kästchen wächst zu dieser Karte im Kopf
          <section className="card rd-hero-card rd-seats" aria-labelledby="seats-h" {...{ [SHARED_TARGET]: '' }}>
            <div className="rd-seats-head">
              <h2 id="seats-h">{m.detail.seatsTitle}</h2>
              <span className="rd-seats-res" aria-hidden="true">
                {m.sessionPage.result(vote.result.yes, vote.result.no)}
              </span>
            </div>
            <Hemicycle key={vote.id} vote={vote} groups={report.groups} />
          </section>
        }
      >
        <div className="rd-lead rd-lead-stack">
          <p className="rd-lead-main">
            <span>
              <strong>{headSplit.lead}</strong>
              {headSplit.rest}
            </span>
          </p>
          {/* Gegenstand nur, wenn er mehr sagt als der Titel (Tafel DSAbstimmung); das Geschäft steht unten */}
          {heroSubject && <p className="rd-lead-sub">{heroSubject}</p>}
          {meaning && <p className="rd-lead-sub">{meaning === 'adopt' ? m.rd.vote.yesAdopt : m.rd.vote.yesReject}</p>}
          {vote.result.qualifiedMajority && vote.result.required != null && <p className="rd-lead-sub">{m.detail.qualified(vote.result.required)}</p>}
        </div>
      </PageHero>

      {place && vote.businessId != null && (
        // Einordnung in Vorlage und Artikel mit dem KI-Kurzbeschrieb (Tafel DSVorlagenAbstimmung, 20.12.2026)
        <section className="rd-sec vl-place-sec" aria-label={m.vorlagen.placeLabel}>
          <div className="wrap rd-sec-in">
            <VorlagePlace vorlagen={place.vorlagen} draft={place.draft} article={place.article} businessId={vote.businessId} council={council} voteId={vote.id} />
          </div>
        </section>
      )}

      {/* Stand heute: was aus der Vorlage oder dem Vorstoss geworden ist */}
      {across && <StandSection item={across} council={council} vote={vote} rules={report.source.rules} />}

      {/* Wer mit wem: Begründung der Einordnung, Vergleich mit den Mustern */}
      {usualSection}

      <PageSection id="stimmen" title={m.detail.tableTitle} tone="grey" share={false}>
        <div className="card rd-card table-scroll">
          {/* Rollen ausdrücklich, weil die Tabelle am Handy als Karten erscheint (display ändert sonst die Semantik).
              data-label beschriftet die Zahlen in der Kartenansicht. */}
          <table className="vote-table" role="table" aria-labelledby="stimmen-h">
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
        <p className="rd-note">
          {m.detail.indexNote} {m.detail.absentNote}
          {vote.result.president > 0 && ` ${m.detail.presidentNote(vote.result.president)}`}
        </p>
        {seatsTotal != null && <Nugget id="mehrheit" figure={() => <MajorityFigure total={seatsTotal} council={report.council} />} />}
      </PageSection>

      {/* Das Geschäft: Themen, Titel, KI-Satz, Angaben, Link zur Geschäftsseite; Häppchen «Reise» */}
      {(hasTopics || hasAi || hasFacts) && vote.businessId != null && (
        <PageSection id="geschaeft" title={m.detail.businessTitle} share={false}>
          <div className="card rd-card rd-biz-card">
            <div className="rd-biz-card-main">
              <TopicChips topics={topicChips} />
              <p className="rd-biz-card-t">{businessTitle}</p>
              {teaser && (
                // Ein Satz zum Geschäft mit Kennzeichnung (Tafel DSAbstimmung); Zusammenfassung, Angaben und
                // Links stehen auf der Geschäftsseite
                <p className="rd-biz-ai">
                  <span className="rd-ai-icon" aria-hidden="true">
                    <AiMarkIcon mark={teaserMark} />
                  </span>
                  <span>
                    <strong>
                      <AiMarkName mark={teaserMark} />
                      {m.punct.colon}
                    </strong>
                    <span lang={teaser.lang !== lang ? teaser.lang : undefined}>{joinSentences(teaser.sentences)}</span>
                    {/* Kennzeichnung wie auf der Geschäftsseite: amtlicher Text massgebend, Link zur Methode */}
                    <span className="rd-biz-ai-meta">
                      {m.rd.aiOfficial} <Link href={`${sectionPath(lang, 'method')}#ai-texts`}>{m.ai.method}</Link>
                    </span>
                  </span>
                </p>
              )}
            </div>
            <p className="rd-btns rd-biz-card-go">
              <Link className="btn btn-primary" href={businessPath(lang, vote.businessId)}>
                {m.sessionPage.toBusiness} <Arrow />
              </Link>
            </p>
          </div>
          {manyVotes && <Nugget id="reise" figure={() => <ReiseFigure />} />}
        </PageSection>
      )}

      <PageSection id="weiter" title={m.rd.next} share={false}>
        <nav className="rd-btns" aria-label={m.rd.next}>
          {vote.business.number && (
            <Link className="btn btn-primary" href={`${listHref}?q=${encodeURIComponent(vote.business.number)}`}>
              {m.rd.vote.allOfBusiness(vote.business.number)} <Arrow />
            </Link>
          )}
          {next && (
            <Link className="btn btn-secondary" href={votePath(lang, council, scope, next.id)} rel="next">
              {m.rd.vote.next} <Arrow />
            </Link>
          )}
          {prev && (
            <Link className="btn btn-secondary" href={votePath(lang, council, scope, prev.id)} rel="prev">
              {m.rd.vote.prev}
            </Link>
          )}
          <Link className="btn btn-tertiary" href={reportPath(lang, council, scope)}>
            {m.rd.vote.councilSession(m.council[report.council], sessionName)} <Arrow />
          </Link>
        </nav>
      </PageSection>
    </main>
  )
}
