import { useState } from 'react'
import type { SessionReport } from '../data/types'
import { formatDateTime, formatDay, listJoin, useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { checkInterval, plannedUpdates, zurichDay } from '../lib/schedule'
import { sessionTitle } from '../lib/sessions'
import { useReveal } from '../lib/useReveal'
import { useWidth } from '../lib/useWidth'
import { type IndexedSession, Timeline } from '../viz/Timeline'
import { PipelineScheme } from '../viz/method/PipelineScheme'
import { DocPage, DocSection, RichList, RichP } from './doc/DocLayout'
import { Rich } from './doc/Rich'
import { type CouncilKey, useExamples } from './doc/useExamples'
import { shortCommit } from './doc/vals'
import { ErrorState } from '../layout/States'

const SECTIONS = ['source', 'coverage', 'pipeline', 'updates', 'downloads', 'versions', 'license', 'contact'] as const

// Alle Stände der KI-Texte in den gezeigten Bilanzen: jeder Text trägt die Version, mit der er geschrieben wurde
function textsVersions(reports: SessionReport[]) {
  const config = new Set<string>()
  const prompt = new Set<string>()
  for (const r of reports)
    for (const b of Object.values(r.businesses ?? {})) {
      const g = b.texts?.generated
      if (!g) continue
      config.add(g.configVersion)
      prompt.add(g.promptVersion)
    }
  const join = (x: Set<string>) => [...x].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })).join(', ')
  return config.size ? { config: join(config), prompt: join(prompt) } : null
}

function CouncilTimeline({ sessions, council }: { sessions: IndexedSession[]; council: string }) {
  const [ref, width] = useWidth<HTMLDivElement>(720)
  const own = sessions.filter((s) => s.id.startsWith(`${council}-`))
  const last = own.at(-1)
  if (!last) return null
  return (
    <div ref={ref} className="doc-timeline">
      <Timeline sessions={own} selectedId={last.id} width={Math.min(width, 720)} />
    </div>
  )
}

export function DataPage({ sessions, failed }: { sessions: IndexedSession[] | null; failed: boolean }) {
  const { lang, m } = useI18n()
  const p = usePages()
  const t = p.data
  const ex = useExamples(sessions, failed)
  const { open, toggle } = useReveal(SECTIONS)
  // Heute in Zürich, einmal beim Anzeigen bestimmt
  const [today] = useState(() => zurichDay(new Date()))

  if (ex.state === 'loading') return <p className="state wrap" aria-busy="true">{m.state.loading}</p>
  const base = ex.NR ?? ex.SR
  if (!base) return <ErrorState wrap />

  const reports = (['NR', 'SR'] as CouncilKey[]).flatMap((k) => (ex[k] ? [{ k, r: ex[k] as SessionReport }] : []))
  const titles = [...new Set(reports.map(({ r }) => sessionTitle(r, lang, m)))]
  const latest = reports.map(({ r }) => r.source.downloadedAt).sort().at(-1) ?? base.source.downloadedAt
  const asOf = formatDateTime(latest, m)
  // Genauer Stand je Rat (nur auf dieser Seite, 16.12.2026): Beginn der letzten Abstimmung mit Uhrzeit
  // (lastVoteAt, Zürcher Zeit; ältere Exporte: grösster Beginn in votes, dann grösste id) und Abruf
  const perCouncil = reports.map(({ k, r }) => {
    const last =
      r.lastVoteAt ??
      r.votes.reduce<{ start: string; id: string } | null>((a, v) => (!a || v.start > a.start || (v.start === a.start && Number(v.id) > Number(a.id)) ? v : a), null)?.start ??
      null
    // Mit Offset wie die Abrufzeit formatiert; Rückfall ohne Offset: Ortszeit aus dem Text
    const lastVote = r.lastVoteAt ? formatDateTime(r.lastVoteAt, m) : last ? m.status.standTime(formatDay(last.slice(0, 10), m, true), last.slice(11, 16)) : null
    return { k, text: t.tiles.perCouncil(m.council[k], lastVote, formatDateTime(r.source.downloadedAt, m)) }
  })
  const titleOf: Record<(typeof SECTIONS)[number], string> = {
    source: t.source.title,
    coverage: t.coverage.title,
    pipeline: t.pipeline.title,
    updates: t.updates.title,
    downloads: t.downloads.title,
    versions: t.versions.title,
    license: t.license.title,
    contact: t.contact.title,
  }
  const sec = (id: (typeof SECTIONS)[number]) => ({ id, title: titleOf[id], open: open.has(id), onToggle: () => toggle(id) })

  // Zeitplan aus dem Export (config/schedule.yaml), fehlt in älteren Exporten
  const u = base.updates
  const times = u?.duringSession.length ? listJoin(u.duringSession, m) : null
  const weekday = u ? (t.updates.weekdays[u.outsideSession.isoWeekday - 1] ?? null) : null
  // Unter dem letzten Abruf die geplanten Abrufe, nur solange eine Session läuft (10.12.2026)
  const planned = plannedUpdates(reports.map(({ r }) => r), today)
  const interval = checkInterval(reports.map(({ r }) => r), today)
  const checks = u?.checks ? { interval: u.checks.intervalMinutes, from: u.checks.from, until: u.checks.until } : null

  const tv = textsVersions(reports.map(({ r }) => r))
  const rulesVersions = [...new Set(reports.map(({ r }) => r.source.rulesVersion))].join(', ')
  // Zuordnung der Sachbereiche (config/topics.yaml), fehlt in älteren Exporten
  const topicsVersions = [...new Set(reports.flatMap(({ r }) => (r.topicFields ? [r.topicFields.version] : [])))].join(', ')
  const snapshots = reports.map(({ k, r }) => (reports.length > 1 ? `${k} ${r.source.snapshot}` : r.source.snapshot)).join(', ')
  const codes = [...new Set(reports.map(({ r }) => shortCommit(r.source.codeVersion)))].join(', ')
  const versionRows: [string, string, string][] = [
    [t.versions.rows.rules, '`config/rules.yaml`', rulesVersions],
    ...(tv
      ? ([
          [t.versions.rows.texts, '`config/texts.yaml`', tv.config],
          [t.versions.rows.prompts, t.versions.files.prompts, tv.prompt],
        ] as [string, string, string][])
      : []),
    ...(topicsVersions ? ([[t.versions.rows.topics, '`config/topics.yaml`', topicsVersions]] as [string, string, string][]) : []),
    ...(u ? ([[t.versions.rows.schedule, '`config/schedule.yaml`', u.scheduleVersion]] as [string, string, string][]) : []),
    [t.versions.rows.code, t.versions.files.code, codes],
    [t.versions.rows.snapshot, t.versions.files.snapshot, snapshots],
  ]
  const downloads = reports.filter(({ r }) => r.source.snapshotUrl)
  // Beginn der ausgewerteten Daten des Ständerats: Jahr der frühesten Session im Index
  const srStart = (sessions ?? []).filter((s) => s.id.startsWith('sr-')).map((s) => s.start).sort()[0]
  const srSince = srStart ? Number(srStart.slice(0, 4)) : null

  return (
    <DocPage
      crumb={m.nav.data}
      kicker={t.kicker}
      title={t.title}
      intro={t.intro}
      toc={SECTIONS.map((id) => ({ id, title: titleOf[id] }))}
      top={
        <dl className="doc-tiles">
          <div>
            <dt>{t.tiles.source}</dt>
            <dd>{base.source.name}</dd>
          </div>
          <div>
            <dt>{t.tiles.asOf}</dt>
            <dd>
              <time dateTime={latest}>{asOf}</time>
            </dd>
            {perCouncil.map(({ k, text }) => (
              <dd key={k} className="doc-tile-note">
                {text}
              </dd>
            ))}
            {planned.length > 0 && <dd className="doc-tile-note">{m.status.checked(planned.length > 1, interval)}</dd>}
            {/* Wöchentlicher Abruf ausserhalb der Session steht immer, sofern der Export einen Zeitplan hat (10.12.2026) */}
            {u && weekday && <dd className="doc-tile-note">{t.tiles.weekly(weekday, u.outsideSession.time)}</dd>}
          </div>
          <div>
            <dt>{t.tiles.evaluated}</dt>
            <dd>{listJoin(titles, m)}</dd>
          </div>
          <div>
            <dt>{t.tiles.counted}</dt>
            <dd>{t.tiles.countedValue(ex.NR?.totals.counted ?? null, ex.SR?.totals.counted ?? null)}</dd>
          </div>
        </dl>
      }
    >
      <DocSection {...sec('source')} lead={t.source.lead}>
        <div className="doc-table-wrap">
          <table className="doc-table">
            <thead>
              <tr>
                <th scope="col">{t.source.columns.rule}</th>
                <th scope="col">{t.source.columns.how}</th>
              </tr>
            </thead>
            <tbody>
              {t.source.rows.map(([rule, how]) => (
                <tr key={rule}>
                  <td>{rule}</td>
                  <td>{how}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <RichP text={t.source.rights} className="note" />
      </DocSection>

      <DocSection {...sec('coverage')} lead={t.coverage.lead} more={<RichList items={t.coverage.more(srSince)} />}>
        {reports.map(({ k }) => {
          const own = sessions?.filter((s) => s.id.startsWith(`${k.toLowerCase()}-`)) ?? []
          return (
            <div key={k} className="doc-coverage">
              <p className="doc-live">{t.coverage.evaluated(m.council[k], listJoin(own.map((s) => sessionTitle(s, lang, m)), m))}</p>
              {sessions && <CouncilTimeline sessions={sessions} council={k.toLowerCase()} />}
            </div>
          )
        })}
        <p className="note">{t.coverage.timelineHint}</p>
      </DocSection>

      <DocSection
        {...sec('pipeline')}
        lead={t.pipeline.lead}
        more={
          <>
            <RichList items={[t.pipeline.more.loaded, t.pipeline.more.codesIntro]} />
            <div className="doc-table-wrap">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th scope="col">{t.pipeline.more.columns.code}</th>
                    <th scope="col">{t.pipeline.more.columns.meaning}</th>
                    <th scope="col">{t.pipeline.more.columns.counts}</th>
                  </tr>
                </thead>
                <tbody>
                  {t.pipeline.more.codes.map(([code, meaning, counts]) => (
                    <tr key={code}>
                      <td>
                        <code className="rule-key">{code}</code>
                      </td>
                      <td>{meaning}</td>
                      <td>{counts}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <RichList items={[t.pipeline.more.unknown, t.pipeline.more.sums(ex.NR?.councilSeats.total ?? null, ex.SR?.councilSeats.total ?? null), t.pipeline.more.final, t.pipeline.more.checks]} />
          </>
        }
      >
        <PipelineScheme />
      </DocSection>

      <DocSection {...sec('updates')} lead={t.updates.lead(times, weekday, u?.outsideSession.time ?? null, checks)}>
        <RichP text={t.updates.gate} />
        <p className="note">{t.updates.why}</p>
      </DocSection>

      <DocSection {...sec('downloads')} lead={t.downloads.lead} more={<RichList items={t.downloads.more} />}>
        <RichList items={t.downloads.items} />
        <RichP text={t.downloads.legislature} />
        {downloads.length ? (
          <ul className="doc-list">
            {downloads.map(({ k, r }) => (
              <li key={k}>
                <a href={r.source.snapshotUrl ?? undefined}>{t.downloads.link(`${m.council[k]}, ${sessionTitle(r, lang, m)}`)}</a>
              </li>
            ))}
          </ul>
        ) : (
          <p className="note">{t.downloads.later}</p>
        )}
      </DocSection>

      <DocSection {...sec('versions')} lead={t.versions.lead}>
        <div className="doc-table-wrap">
          <table className="doc-table">
            <thead>
              <tr>
                <th scope="col">{t.versions.columns.what}</th>
                <th scope="col">{t.versions.columns.file}</th>
                <th scope="col">{t.versions.columns.state}</th>
              </tr>
            </thead>
            <tbody>
              {versionRows.map(([what, file, state]) => (
                <tr key={what}>
                  <td>{what}</td>
                  <td>
                    <Rich text={file} />
                  </td>
                  <td className="tabular">{state}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">{t.versions.after}</p>
      </DocSection>

      <DocSection {...sec('license')}>
        <RichList items={t.license.items} />
        <p className="doc-cite">{t.license.cite(asOf, base.source.rulesVersion)}</p>
      </DocSection>

      <DocSection {...sec('contact')} lead={t.contact.lead} />
    </DocPage>
  )
}
