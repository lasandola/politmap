import type { AggregateHead, GroupCode, ReportHead, SessionReport } from '../data/types'
import { pct, pick, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { PageSection } from '../components/PageSection'
import { CouncilSwitch } from '../layout/CouncilSwitch'
import { PeriodPicker } from '../layout/PeriodPicker'
import { StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { councilCrumbs } from '../lib/crumbs'
import { withStand } from '../lib/dataStatus'
import { groupColor, orderedGroups } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { usePageHead } from '../lib/pageHead'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, groupPath, reportPath, sectionPath } from '../lib/route'
import { filterSearch } from '../lib/voteFilter'
import { NumLink } from '../layout/NumLink'
import { sessionTitle } from '../lib/sessions'
import { useStandHeads } from '../lib/standHeads'
import { FraktionFigure, GeschlossenFigure, Nugget } from '../viz/Nugget'
import { introHall } from '../lib/intro'
import { PatternGlyph } from '../viz/PatternGlyph'
import { SeatHall } from '../viz/SeatHall'
import type { IndexedSession } from '../lib/sessions'

interface Props {
  report: AggregateHead // Legislatur
  session: SessionReport | null // gewählte Session, sonst nur die Legislatur
  council: CouncilSlug
  scope: string
  code: string // Fraktionscode klein, z. B. m-e
  sessions: IndexedSession[] // für den Titel der jüngsten Session (Stand der Sitze)
  title: string // Titel der Seite aus App.tsx (wie document.title)
}

// Fraktionsansicht (Vision PR 4, Regel 12): roter Kopf mit
// Halbrund der Sitze auf weisser Karte, dann Übereinstimmung, Geschlossenheit, Muster, Weiter mit
// den anderen Fraktionen. Immer alle Fraktionen in fester Folge, keine
// Sortierung, keine Erfolgsquote, nie einzelne Ratsmitglieder. Übereinstimmung mit jeder anderen
// Fraktion (Balken Legislatur, Punkt Session), Geschlossenheit und die Muster der Legislatur mit
// der Stelle der Fraktion. Alle Werte aus agreementMatrix, unity und patterns der Exporte.
export function GroupPage({ report, session, council, scope, code, sessions, title }: Props) {
  const { lang, m } = useI18n()
  const groups = orderedGroups(report)
  const g = groups.find((x) => x.code.toLowerCase() === code)
  const legLabel = m.scope.legislatureN(report.legislature ?? 0)
  const sessionName = session ? sessionTitle(session, lang, m) : null
  // Datenstand: gewählte Session, sonst die Legislatur (Sitzungstage aus ihrer jüngsten Session)
  const legStand = useStandHeads(session ? {} : { [council]: { status: report.status, downloadedAt: report.source.downloadedAt, end: report.end, session: report.sessions?.at(-1) ?? null } })
  // Kopf zur Laufzeit (Fraktionsseiten werden nicht vorgerendert). Beschreibung aus dem Kopf der Seite:
  // Rat und Zeitraum, die Frage des ersten Abschnitts (nennt die Fraktion); mit Stand. Unbekannte
  // Fraktion ohne Index wie andere fehlende Seiten.
  const kicker = m.group.kicker(m.council[report.council], sessionName ? m.group.periodBoth(legLabel, sessionName) : legLabel)
  usePageHead({
    lang,
    path: `${council}/${scope}/group/${code}/`,
    title,
    description: g ? withStand(`${kicker}. ${m.group.agreeTitleWith(pick(g.abbr, lang))}`, session ? [session] : legStand, m) : m.group.notFound,
    noindex: !g,
  })
  if (!g) {
    return (
      <main className="page wrap" id="main">
        <p className="state">
          {m.group.notFound} <Link href={reportPath(lang, council, `leg${report.legislature}`)}>{m.group.toLegislature(legLabel)}</Link>
        </p>
      </main>
    )
  }
  // Sitze immer aus der Legislatur: Alle Berichte der Legislatur tragen die Sitze ihrer Basis,
  // also den Stand der letzten Abstimmung der jüngsten Session (methode.md). Darum mit dieser
  // Session beschriften, nie mit der gewählten (DI, Befund PR 95).
  const latestId = report.sessions?.at(-1)
  const latest = latestId ? sessions.find((s) => s.id === latestId) : undefined
  const seatsAsOf = latest ? sessionTitle(latest, lang, m) : null
  const total = report.councilSeats.total
  const patterns = patternsOf(report)
  const sessionBelow = !session || session.belowMinimum

  const abbr = pick(g.abbr, lang)
  const hall = introHall({ council: report.council, groups, councilSeats: report.councilSeats }, lang)
  const legPath = reportPath(lang, council, `leg${report.legislature}`)
  return (
    <main className="page rd-page group-page" id="main">
      <PageHero
        id="group-h"
        crumbs={[...councilCrumbs(lang, m, session ?? { council: report.council, title: report.title, start: report.start }, council, scope), { label: m.crumbs.group(abbr) }]}
        tags={
          <>
            {/* Rat und Zeitraum stehen im Umschalter und im Wähler. Bei einer Session bleibt die Kapsel: Nur sie
                sagt, dass die Seite Legislatur und Session zugleich zeigt */}
            {sessionName && <span className="tag tag-outline">{m.group.periodBoth(legLabel, sessionName)}</span>}
            <StandCapsule heads={session ? [session] : legStand} />
          </>
        }
        title={m.crumbs.group(abbr)}
        titleAside={<CouncilSwitch council={council} scope={scope} page="group" group={code} />}
        lead={<p className="rd-lead">{pick(g.name, lang)}</p>}
        aside={
          total > 0 ? (
            <figure className="card card-l rd-group-hall">
              {seatsAsOf && <figcaption className="rd-small">{m.home.seatsAsOf(seatsAsOf)}</figcaption>}
              <SeatHall groups={groups} total={total} filled={[g.code]} faint label={m.group.hallAria(abbr, g.seats, total)} />
              <p className="rd-group-seats">
                {abbr} · {m.group.seats(g.seats, total)}
              </p>
            </figure>
          ) : undefined
        }
      >
        <PeriodPicker kind="group" sessions={sessions} scope={scope} council={council} group={code} name={sessionName ?? undefined} />
      </PageHero>

      <PageSection id="agree" title={m.group.agreeTitleWith(abbr)} sub={m.group.agreeSub(sessionBelow ? null : sessionName)}>
        <div className="card card-l rd-agree">
          <ul className="gagree">
            {groups
              .filter((x) => x.code !== g.code)
              .map((x) => {
                const leg = pairShare(report, g.code, x.code)
                const ses = sessionBelow || !session ? null : pairShare(session, g.code, x.code)
                const legText = leg != null ? pct(leg) : '–'
                const sesText = ses != null ? pct(ses) : null
                return (
                  <li key={x.code} aria-label={m.group.agreeRow(pick(x.abbr, lang), legText, sesText)}>
                    <span className="gagree-label" aria-hidden="true">
                      <span className="rd-dot" style={{ background: groupColor(x.code) }} />
                      {pick(x.abbr, lang)}
                    </span>
                    <span className="gagree-track" aria-hidden="true">
                      {leg != null && <span className="gagree-bar" style={{ width: `${leg * 100}%` }} />}
                      {ses != null && <span className="gagree-dot" style={{ left: `${ses * 100}%` }} />}
                    </span>
                    <span className="gagree-value" aria-hidden="true">
                      <strong className="num">{legText}</strong> {m.group.legShort}
                      {sesText && (
                        <>
                          {' · '}
                          <strong className="num">{sesText}</strong> {m.group.sessionShort}
                        </>
                      )}
                    </span>
                  </li>
                )
              })}
          </ul>
        </div>
        {/* Häppchen «Fraktion» im ersten Inhaltsabschnitt (nie im Kopf, nie direkt vor «Geschlossenheit») */}
        {hall && <Nugget id="fraktion" figure={() => <FraktionFigure halls={[hall]} order={groups.map((x) => x.code)} seatsNote={m.intro.seatsAsOf(seatsAsOf ?? legLabel)} />} />}
      </PageSection>

      <PageSection id="unity" title={m.group.unityTitle} sub={m.group.unitySub} tone="grey">
        <div className="rd-unity">
          <UnityValue report={report} code={g.code} label={m.group.legShort} note={m.group.unitySub} href={`${sectionPath(lang, 'votes', council, `leg${report.legislature}`)}${filterSearch({ unanimous: g.code })}`} />
          {session && (
            <UnityValue
              report={session}
              code={g.code}
              label={m.group.sessionLabel(sessionName ?? '', session.status === 'provisional')}
              note={m.group.unityNote}
              href={`${sectionPath(lang, 'votes', council, scope)}${filterSearch({ unanimous: g.code })}`}
            />
          )}
        </div>
        <Nugget id="geschlossen" figure={() => <GeschlossenFigure />} />
      </PageSection>

      {patterns && (
        <PageSection id="patterns" title={m.group.patternsTitle} sub={m.group.patternsSub(patterns.items.length)}>
          <ul className="rd-gpatterns">
            {patterns.items.map((it) => {
              const inMaj = it.majority.includes(g.code)
              return (
                <li key={it.index} className="card">
                  <PatternGlyph groups={groups} majority={it.majority} />
                  <strong className="rd-gp-names">{majorityName(groups, it.majority, lang, m)}</strong>
                  <span className={`tag ${inMaj ? 'status-done' : 'tag-neutral'}`}>
                    {abbr} {inMaj ? m.group.inMajority : m.group.notInMajority}
                  </span>
                </li>
              )
            })}
          </ul>
          <p className="rd-small">{m.group.note}</p>
        </PageSection>
      )}

      <PageSection id="next" title={m.bilanz.nextTitle} share={false} className="rd-next">
        <div className="rd-btns">
          {session && (
            <Link className="btn btn-primary" href={reportPath(lang, council, scope)}>
              {m.bilanz.kicker(m.council[report.council], sessionName ?? '')} <span aria-hidden="true">→</span>
            </Link>
          )}
          <Link className="btn btn-secondary" href={legPath}>
            {legLabel} <span aria-hidden="true">→</span>
          </Link>
        </div>
        <nav className="rd-other" aria-label={m.group.pick}>
          <p className="rd-h3">{m.group.otherGroup}</p>
          <ul className="rd-gchips">
            {groups.map((x) => (
              <li key={x.code}>
                <Link className="btn btn-secondary" href={groupPath(lang, council, scope, x.code)} aria-current={x.code === g.code ? 'page' : undefined}>
                  <span className="rd-dot" style={{ background: groupColor(x.code) }} aria-hidden="true" />
                  {pick(x.abbr, lang)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </PageSection>
    </main>
  )
}

function pairShare(report: ReportHead, a: GroupCode, b: GroupCode): number | null {
  const p = report.agreementMatrix.find((x) => (x.a === a && x.b === b) || (x.a === b && x.b === a))
  return p?.share ?? null
}

// Geschlossenheit: gezählte Abstimmungen, in denen alle Anwesenden gleich stimmten, als Anzahl
function UnityValue({ report, code, label, note, href }: { report: ReportHead; code: GroupCode; label: string; note: string; href: string }) {
  const { m } = useI18n()
  const u = report.unity.find((x) => x.group === code)
  if (!u || !u.of) return null
  // Als Anzahl wie auf der Legislaturseite und in der Werkstatt (V4, Konzeptprüfung K3)
  return (
    <div className="card card-l rd-unity-item">
      <span className="rd-small">{label}</span>
      <span className="rd-unity-value num">
        <NumLink text={m.bilanz.of(u.unanimous, u.of)} n={u.unanimous} href={u.unanimous > 0 ? href : null} />
      </span>
      <span className="rd-small">{note}</span>
    </div>
  )
}
