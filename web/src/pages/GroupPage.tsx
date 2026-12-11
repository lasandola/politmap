import type { AggregateHead, GroupCode, ReportHead, SessionReport } from '../data/types'
import { listJoin, pct, pick, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { DataStatus } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { councilCrumbs } from '../lib/crumbs'
import { abbrs, groupColor, orderedGroups } from '../lib/groups'
import { patternsOf } from '../lib/patterns'
import { type CouncilSlug, groupPath, reportPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { GeschlossenFigure, Nugget } from '../viz/Nugget'
import { PatternGlyph } from '../viz/PatternGlyph'
import type { IndexedSession } from '../viz/Timeline'

interface Props {
  report: AggregateHead // Legislatur
  session: SessionReport | null // gewählte Session, sonst nur die Legislatur
  council: CouncilSlug
  scope: string
  code: string // Fraktionscode klein, z. B. m-e
  sessions: IndexedSession[] // für den Titel der jüngsten Session (Stand der Sitze)
}

// Fraktionsansicht (Vision PR 4, Regel 12): immer alle Fraktionen in fester Folge, keine
// Sortierung, keine Erfolgsquote, nie einzelne Ratsmitglieder. Übereinstimmung mit jeder anderen
// Fraktion (Balken Legislatur, Punkt Session), Geschlossenheit und die Muster der Legislatur mit
// der Stelle der Fraktion. Alle Werte aus agreementMatrix, unity und patterns der Exporte.
export function GroupPage({ report, session, council, scope, code, sessions }: Props) {
  const { lang, m } = useI18n()
  const groups = orderedGroups(report)
  const g = groups.find((x) => x.code.toLowerCase() === code)
  const legLabel = m.scope.legislatureN(report.legislature ?? 0)
  const sessionName = session ? sessionTitle(session, lang, m) : null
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
  const names = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)

  return (
    <main className="page group-page wrap" id="main">
      <Breadcrumbs
        items={[
          ...councilCrumbs(lang, m, session ?? { council: report.council, title: report.title, start: report.start }, council, scope),
          { label: m.crumbs.group(pick(g.abbr, lang)) },
        ]}
      />
      <section className="group-head" aria-labelledby="group-h">
        <DataStatus report={session ?? report} />
        <p className="kicker">{m.group.kicker(m.council[report.council], sessionName ? m.group.periodBoth(legLabel, sessionName) : legLabel)}</p>
        <nav className="group-pick" aria-label={m.group.pick}>
          {groups.map((x) => (
            <Link key={x.code} href={groupPath(lang, council, scope, x.code)} aria-current={x.code === g.code ? 'page' : undefined}>
              <span className="swatch" style={{ background: groupColor(x.code) }} aria-hidden="true" />
              {pick(x.abbr, lang)}
            </Link>
          ))}
        </nav>
        <h1 id="group-h">{pick(g.name, lang)}</h1>
        <p className="group-sub">
          {[pick(g.abbr, lang), m.group.seats(g.seats, total), seatsAsOf ? m.home.seatsAsOf(seatsAsOf) : ''].filter(Boolean).join(' · ')}
        </p>
      </section>

      <section className="leg-card" aria-labelledby="group-agree-h">
        <div className="module-head">
          <h2 id="group-agree-h">{m.group.agreeTitle}</h2>
          <p className="module-sub">{m.group.agreeSub(sessionBelow ? null : sessionName)}</p>
        </div>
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
                    <span className="swatch" style={{ background: groupColor(x.code) }} />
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
                        <span className="num">{sesText}</span> {m.group.sessionShort}
                      </>
                    )}
                  </span>
                </li>
              )
            })}
        </ul>
        <p className="gagree-axis" aria-hidden="true">
          <span>0 %</span>
          <span>50 %</span>
          <span>100 %</span>
        </p>
      </section>

      <div className="leg-grid">
        <section className="leg-card" aria-labelledby="group-unity-h">
          <div className="module-head">
            <h2 id="group-unity-h">{m.group.unityTitle}</h2>
            <p className="module-sub">{m.group.unitySub}</p>
          </div>
          <div className="gunity">
            <UnityValue report={report} code={g.code} label={m.group.legShort} />
            {session && <UnityValue report={session} code={g.code} label={m.group.sessionLabel(sessionName ?? '', session.status === 'provisional')} muted />}
          </div>
          <p className="note">{m.group.unityNote}</p>
          <Nugget id="geschlossen" figure={() => <GeschlossenFigure />} />
        </section>

        {patterns && (
          <section className="leg-card" aria-labelledby="group-patterns-h">
            <div className="module-head">
              <h2 id="group-patterns-h">{m.group.patternsTitle}</h2>
              <p className="module-sub">{m.group.patternsSub(patterns.items.length)}</p>
            </div>
            <ul className="gpatterns">
              {patterns.items.map((it) => {
                const inMaj = it.majority.includes(g.code)
                return (
                  <li key={it.index}>
                    <PatternGlyph groups={groups} majority={it.majority} />
                    <span className="gpatterns-text">
                      <strong>{names(it.majority)}</strong>
                      <span className={inMaj ? 'gpatterns-in' : undefined}>
                        {pick(g.abbr, lang)} {inMaj ? m.group.inMajority : m.group.notInMajority}
                      </span>
                    </span>
                  </li>
                )
              })}
            </ul>
          </section>
        )}
      </div>

      <p className="note group-note">
        {m.group.note} <Link href={reportPath(lang, council, `leg${report.legislature}`)}>{m.group.toLegislature(legLabel)} →</Link>
      </p>
    </main>
  )
}

function pairShare(report: ReportHead, a: GroupCode, b: GroupCode): number | null {
  const p = report.agreementMatrix.find((x) => (x.a === a && x.b === b) || (x.a === b && x.b === a))
  return p?.share ?? null
}

// Geschlossenheit: gezählte Abstimmungen, in denen alle Anwesenden gleich stimmten, als Anzahl
function UnityValue({ report, code, label, muted = false }: { report: ReportHead; code: GroupCode; label: string; muted?: boolean }) {
  const { m } = useI18n()
  const u = report.unity.find((x) => x.group === code)
  if (!u || !u.of) return null
  // Als Anzahl wie auf der Legislaturseite und in der Werkstatt (V4, Konzeptprüfung K3)
  const value = m.bilanz.of(u.unanimous, u.of)
  return (
    <div className={`gunity-item${muted ? ' muted' : ''}`}>
      <span className="gunity-value num">{value}</span>
      <span className="gunity-label">{label}</span>
    </div>
  )
}
