import { type ReactNode, useEffect, useState } from 'react'
import type { SessionReport } from '../data/types'
import { formatDateTime, formatDay, formatDayShort, listJoin, useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { type CheckFile, type CheckStatus, type ScheduleInput, addDays, checkStatus, checkView, parseCheckFile, toMinute, weekPlan, weekdayOf } from '../lib/checkState'
import { ruleValues } from '../lib/rulesView'
import { zurichDay } from '../lib/schedule'
import { legislatureCalendar, sessionTitle, slotOf } from '../lib/sessions'
import { useReveal } from '../lib/useReveal'
import { useWidth } from '../lib/useWidth'
import type { IndexedSession } from '../lib/sessions'
import { Timeline } from '../viz/Timeline'
import { CheckTimeline } from '../viz/CheckTimeline'
import { DocPage, DocSection, FootSection, RichList, RichP } from './doc/DocLayout'
import { jumpTo } from './doc/scroll'
import { Rich } from './doc/Rich'
import { type CouncilKey, useExamples } from './doc/useExamples'
import { shortCommit } from './doc/vals'
import { PageWait } from '../layout/PageWait'
import { ErrorState } from '../layout/States'
import { StatusIcon } from '../layout/StatusIcon'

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


// Zustand der Prüfung im Browser (lib/checkState.ts): erst nach dem Laden, nie beim Vorrendern
// (navigator.webdriver), damit die gespeicherte Seite keine veraltete Uhrzeit trägt. pruefung.json
// schreibt der Auslöser auf dem Hosting; fehlt sie oder ist sie unlesbar, gilt nur der Zeitplan.
function useCheckLive(input: ScheduleInput | null): CheckStatus | null {
  const [now, setNow] = useState<Date | null>(null)
  const [file, setFile] = useState<CheckFile | null>(null)
  const key = input ? JSON.stringify(input) : null
  useEffect(() => {
    if (!key || navigator.webdriver) return
    let alive = true
    const load = () =>
      fetch(`${import.meta.env.BASE_URL}pruefung.json`, { cache: 'no-store' })
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null)
        .then((x) => alive && setFile(parseCheckFile(x)))
    const tick = () => setNow(new Date())
    tick()
    load()
    const t1 = setInterval(tick, 30_000)
    const t2 = setInterval(load, 5 * 60_000)
    return () => {
      alive = false
      clearInterval(t1)
      clearInterval(t2)
    }
  }, [key])
  return input && now ? checkStatus(now, input, file) : null
}

const zurichTime = (iso: string) =>
  new Intl.DateTimeFormat('de-CH', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Europe/Zurich' }).format(new Date(iso))

const STATES = ['active', 'grace', 'paused', 'delayed'] as const

export function DataPage({ sessions, failed }: { sessions: IndexedSession[] | null; failed: boolean }) {
  const { lang, m } = useI18n()
  const p = usePages()
  const t = p.data
  const b = p.dataBoard
  const ex = useExamples(sessions, failed)
  const { open, toggle } = useReveal(SECTIONS)
  const base0 = ex.NR ?? ex.SR
  const reports0 = (['NR', 'SR'] as CouncilKey[]).flatMap((k) => (ex[k] ? [{ k, r: ex[k] as SessionReport }] : []))
  const u0 = base0?.updates
  // Zeitplan für den Zustand der Prüfung: nur mit updates.checks (schedule.yaml ab 1.1.0)
  const schedule: ScheduleInput | null =
    u0?.checks && base0
      ? {
          checks: u0.checks,
          sessionTimes: u0.duringSession,
          weekly: u0.outsideSession ?? null,
          sessions: reports0.map(({ r }) => ({ start: r.start, end: r.end, lastVoteAt: r.lastVoteAt ?? null })),
        }
      : null
  const live = useCheckLive(schedule)

  if (ex.state === 'loading') return <PageWait text={m.state.loading} stand={false} />
  const base = base0
  if (!base) return <ErrorState wrap />

  const reports = reports0
  const titles = [...new Set(reports.map(({ r }) => sessionTitle(r, lang, m)))]
  const latest = reports.map(({ r }) => r.source.downloadedAt).sort().at(-1) ?? base.source.downloadedAt
  const asOf = formatDateTime(latest, m)
  // Genauer Stand je Rat (nur auf dieser Seite, 16.12.2026, in der Karte «Gezählt»): Beginn der letzten
  // Abstimmung mit Uhrzeit (lastVoteAt, Zürcher Zeit; ältere Exporte: grösster Beginn in votes, dann grösste id)
  const lastOf = (r: SessionReport) =>
    r.lastVoteAt ??
    r.votes.reduce<{ start: string; id: string } | null>((a, v) => (!a || v.start > a.start || (v.start === a.start && Number(v.id) > Number(a.id)) ? v : a), null)?.start ??
    null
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
  const weekday = u?.outsideSession ? (t.updates.weekdays[u.outsideSession.isoWeekday - 1] ?? null) : null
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

  // --- Tafel: Zustand der Prüfung ---------------------------------------------------------------
  const weekdays = t.updates.weekdays
  const weekdayName = (day: string) => weekdays[weekdayOf(day) - 1]
  // Tag und Monat bleiben auf einer Zeile
  const dayMonth = (day: string) => formatDay(day, m).replace(' ', '\u00a0')
  const fullDay = (day: string) => b.live.date(weekdayName(day), dayMonth(day))
  // Ab übermorgen mit Datum: «Montag» allein wäre an einem Montag mehrdeutig
  const dayLabel = (day: string, from: string) => (day === from ? b.live.today : day === addDays(from, 1) ? b.live.tomorrow : fullDay(day))
  const whenText = (x: { day: string; time: string } | null, from: string) => (x ? `${dayLabel(x.day, from)}, ${x.time}` : null)
  const timeOf = (iso: string | null, from: string) => {
    if (!iso) return null
    const day = zurichDay(new Date(iso))
    return day === from ? b.live.time(zurichTime(iso)) : b.live.dayTime(day === addDays(from, -1) ? b.live.yesterday : formatDay(day, m), zurichTime(iso))
  }
  const ago = live?.sinceCheck ?? null

  const livePanel = u?.checks && (
    <div className="glass-panel">
      <div className="gp-col gp-main">
        <span className="gp-label">{b.live.label}</span>
        {/* Nur die Zustandszeile meldet Änderungen (immer im DOM, damit die erste Meldung ankommt) */}
        <span className="gp-state" role="status">
          {live && (
            <>
              <span className={`pc-dot is-${live.state} on-glass`} aria-hidden="true" />
              {live.state === 'active' ? b.live.state.active(u.checks.intervalMinutes) : b.live.state[live.state]}
            </>
          )}
        </span>
        {live ? (
          <>
            <span className="gp-sub">
              {live.state === 'active'
                ? b.live.sub.active(u.checks.until)
                : live.state === 'grace'
                  ? b.live.sub.grace(live.graceUntil)
                  : live.state === 'paused'
                    ? b.live.sub.paused(whenText(live.nextFull, live.today))
                    : b.live.sub.delayed}
            </span>
          </>
        ) : (
          <span className="gp-sub">{b.live.wait}</span>
        )}
      </div>
      <i className="gp-rule" aria-hidden="true" />
      <div className="gp-col">
        <span className="gp-label">{b.live.lastCheck}</span>
        <span className={`gp-value${live && !live.lastCheckAt ? ' is-none' : ''}`}>{live ? (timeOf(live.lastCheckAt, live.today) ?? b.live.none) : '–'}</span>
        <span className="gp-sub">
          {[live?.lastCheckOk === false ? b.live.notAccepted : null, live?.nextCheck ? b.live.nextCheck(live.nextCheck) : null].filter(Boolean).join(' · ')}
        </span>
      </div>
      <i className="gp-rule" aria-hidden="true" />
      <div className="gp-col">
        <span className="gp-label">{b.live.lastFull}</span>
        <span className={`gp-value${live && !live.lastFullAt ? ' is-none' : ''}`}>{live ? (timeOf(live.lastFullAt, live.today) ?? b.live.none) : '–'}</span>
        <span className="gp-sub">
          {live?.nextFull ? b.live.nextFull(whenText(live.nextFull, live.today) as string) : null}
        </span>
      </div>
    </div>
  )

  const nowMin = live ? live.minute : null
  const graceEndMin = (() => {
    // Vor dem Fenster gehört der Nachlauf zum Vortag, nicht auf die Achse von heute
    if (!live?.graceUntil || !u?.checks || live.minute < toMinute(u.checks.from)) return null
    const g = toMinute(live.graceUntil)
    return g < toMinute(u.checks.until) ? g + 1440 : g
  })()
  const stateCard = (k: (typeof STATES)[number]) => {
    const c = b.today.cards
    const cur = live?.state === k
    const head = c[k].title
    const line =
      k === 'active'
        ? c.active.line(u?.checks?.intervalMinutes ?? 0)
        : k === 'grace'
          ? c.grace.line(live?.scheduled === 'grace' ? live.graceUntil : null)
          : k === 'paused'
            ? c.paused.line(live ? whenText(live.nextFull, live.today) : null)
            : c.delayed.line(live?.state === 'delayed' && ago != null ? b.today.ago(ago) : null)
    const text =
      k === 'active'
        ? c.active.text(u?.checks?.from ?? '', u?.checks?.until ?? '')
        : k === 'grace'
          ? c.grace.text(u?.checks?.until ?? '', u?.checks?.nightGraceMinutes ?? 0)
          : c[k].text
    return (
      <li key={k} className={`card pc-card${cur ? ' is-current' : ''}`} aria-current={cur ? 'true' : undefined}>
        <span className="pc-head">
          <span className={`pc-dot is-${k}`} aria-hidden="true" />
          {head}
          {cur && <span className="chip pc-now">{c.current}</span>}
        </span>
        <span className="pc-line">{line}</span>
        <span className="note">{text}</span>
      </li>
    )
  }

  // Ansicht nach Zustand (lib/checkState.ts): Sessionstag, Tag nach dem Ende, Woche. Vor dem Laden im
  // Browser und ohne wöchentlichen Lauf im Export der Ablauf eines Sessionstags ohne «jetzt».
  const view = live && schedule ? checkView(live.today, schedule) : 'sample'
  const atText = (x: { day: string; time: string }) =>
    x.day === live?.today ? b.today.at.today(x.time) : b.today.at.day(weekdayName(x.day), dayMonth(x.day), x.time)
  const nextAt = live?.nextFull ? atText(live.nextFull) : null
  const week = live && schedule && view === 'week' ? weekPlan(live.today, schedule) : []
  const weekRuns = week.flatMap((d) => d.runs.map((r) => ({ ...r, day: d.day })))
  const closingDay = weekRuns.find((r) => r.kind === 'closing')?.day
  const hint =
    !live
      ? b.today.hint.neutral
      : view === 'closing' && live.scheduled === 'grace'
        ? b.today.hint.closingGrace(live.graceUntil)
        : view === 'closing' && nextAt && live.nextFull?.day !== live.today
          ? b.today.hint.closingDone(nextAt)
          : view === 'session' && live.scheduled === 'grace' && live.minute < toMinute(u0?.checks?.from ?? '00:00')
            ? b.today.hint.night(live.graceUntil)
            : view === 'week'
              ? b.today.hint.week(nextAt ?? '')
              : b.today.hint[view]

  const abruf = u?.checks ? (() => {
    const { checks: c, duringSession } = u
    const allTimes = listJoin(duringSession, m)
    const aria = [
      ...(view === 'week'
        ? [
            b.today.ariaWeek(fullDay(week[0].day), fullDay(week[week.length - 1].day)),
            week.some((d) => d.sessionDay)
              ? b.today.ariaDays(listJoin(week.filter((d) => d.sessionDay).map((d) => fullDay(d.day)), m), allTimes)
              : null,
            closingDay ? b.today.ariaAfter(fullDay(closingDay), allTimes) : null,
            ...weekRuns.filter((r) => r.kind === 'weekly').map((r) => b.today.ariaWeekly(atText(r))),
          ]
        : [view === 'closing' ? b.today.ariaClosing(allTimes) : b.today.aria(allTimes, c.intervalMinutes, c.from, c.until)]),
      nextAt ? b.today.ariaNext(nextAt) : null,
    ]
    // Legende: nur Zeichen, die in der Ansicht vorkommen
    const daily = view === 'session' || view === 'sample'
    const legend: [string, string][] = [
      ...(view !== 'week' || weekRuns.some((r) => r.kind === 'weekly') ? [['full', b.today.legend.full] as [string, string]] : []),
      ...(weekRuns.some((r) => r.kind !== 'weekly') ? [['small', b.today.legend.small(allTimes)] as [string, string]] : []),
      ...(week.some((d) => d.sessionDay) ? [['window', b.today.legend.sessionDay] as [string, string]] : []),
      ...(daily
        ? ([
            ['dot', b.today.legend.check],
            ['window', b.today.legend.window(c.from, c.until)],
            ['grace', b.today.legend.grace],
          ] as [string, string][])
        : []),
    ]
    return (
      <FootSection id="today" title={view === 'week' ? b.today.weekTitle : b.today.title} sub={b.today.sub} tone="grey">
        <div className="card ct-card">
          <p className="note">{hint}</p>
          <CheckTimeline
            plan={
              view === 'week'
                ? {
                    kind: 'week',
                    days: week.map((d) => ({ ...d, ...formatDayShort(d.day, m) })),
                    today: live?.today ?? '',
                    next: live?.nextFull ?? null,
                    nextLabel: b.today.next,
                  }
                : { kind: 'day', checks: daily ? c : null, sessionTimes: duringSession, sessionDay: view === 'session', graceEnd: view === 'session' ? graceEndMin : null }
            }
            now={view === 'sample' ? null : nowMin}
            label={aria.filter(Boolean).join(' ')}
            nowLabel={b.today.now}
          />
          <ul className="ct-legend">
            {legend.map(([key, text]) => (
              <li key={key}>
                <span className={`ct-key ct-key-${key}`} aria-hidden="true" />
                {text}
              </li>
            ))}
          </ul>
        </div>
        <ul className="pc-cards">{STATES.map(stateCard)}</ul>
        <p className="note foot-note">{b.today.why(c.intervalMinutes)}</p>
        {/* In der Wochenansicht steht der wöchentliche Lauf schon im Satz über der Grafik */}
        {weekday && view !== 'week' && <p className="note foot-note">{t.tiles.weekly(weekday, u.outsideSession.time)}</p>}
      </FootSection>
    )
  })() : null

  // --- Tafel: Was ausgewertet ist -------------------------------------------------------------
  const provisional = reports.some(({ r }) => r.status === 'provisional')
  const endDay = reports.map(({ r }) => r.end).sort().at(-1) ?? base.end
  const minMinority = ruleValues(base.source).minMinority
  const shortStamp = (iso: string) => m.status.standTime(formatDay(zurichDay(new Date(iso)), m), zurichTime(iso))
  const counted = (
    <div className="card cnt-card">
      <div className="cnt-head">
        <span className="eyebrow">{t.tiles.counted}</span>
        {minMinority != null && <span className="note">{b.evaluated.countedNote(pctText(minMinority, m))}</span>}
      </div>
      {reports.map(({ k, r }) => {
        const last = lastOf(r)
        const share = r.totals.votes ? r.totals.counted / r.totals.votes : 0
        return (
          <div key={k} className="cnt-council">
            <div className="cnt-top">
              <span className="cnt-name">{m.council[k]}</span>
              <span className="cnt-num">
                <b>{r.totals.counted}</b> {b.evaluated.of(r.totals.votes)}
              </span>
            </div>
            <div className="cnt-bar" role="img" aria-label={b.evaluated.barLabel(m.council[k], r.totals.counted, r.totals.votes)}>
              <i style={{ width: `${share * 100}%` }} />
              <i className="rest" />
            </div>
            <span className="note">
              {[
                b.evaluated.notCounted(r.totals.votes - r.totals.counted),
                last ? b.evaluated.lastVote(r.lastVoteAt ? shortStamp(r.lastVoteAt) : last.slice(11, 16)) : null,
                b.evaluated.fetched(shortStamp(r.source.downloadedAt)),
              ]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </div>
        )
      })}
    </div>
  )

  const jump = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault()
    if (!open.has(id)) toggle(id)
    jumpTo(id)
  }

  const evaluated = (
    <FootSection id="evaluated" title={b.evaluated.title} sub={b.evaluated.sub}>
      <div className="foot-grid two">
        <div className="card foot-card">
          <span className="eyebrow">{t.tiles.source}</span>
          <span className="foot-h3">{base.source.name}</span>
          <span className="note">{b.evaluated.sourceText}</span>
          <ul className="ok-chips" aria-label={b.evaluated.conditions}>
            {b.evaluated.chips.map((c) => (
              <li key={c} className="ok-chip">
                <CheckMark />
                {c}
              </li>
            ))}
          </ul>
          <a className="foot-link" href="#source" onClick={jump('source')}>
            {b.evaluated.conditions}
          </a>
        </div>
        <div className="card foot-card">
          <span className="eyebrow">{t.tiles.evaluated}</span>
          <span className="foot-h3">{listJoin(titles, m)}</span>
          <span className="foot-row">
            <span className={provisional ? 'badge status is-open' : 'badge status'}>
              <StatusIcon provisional={provisional} />
              {provisional ? m.status.provisional : m.status.final}
            </span>
            <span className="note">{provisional ? b.evaluated.running(formatDay(endDay, m)) : b.evaluated.closed(formatDay(endDay, m, true))}</span>
          </span>
          <span className="note">
            {b.evaluated.rules(rulesVersions)}
            {' · '}
            <a href="#downloads" onClick={jump('downloads')}>
              {b.evaluated.downloads}
            </a>
          </span>
        </div>
      </div>
      {counted}
    </FootSection>
  )

  // --- Tafel: Abdeckung ------------------------------------------------------------------------
  const leg = base.legislature
  const cal = legislatureCalendar(leg)
  const coverage = (
    <FootSection id="cover" title={t.coverage.title} tone="grey">
      <div className="foot-grid two">
        {reports.map(({ k }) => {
          const all = (sessions ?? []).filter((x) => x.id.startsWith(`${k.toLowerCase()}-`))
          const own = all.filter((x) => x.legislature === leg)
          const slots = cal.slots.map((sl) => own.some((x) => { const o = slotOf(x); return o && o.season === sl.season && o.year === sl.year }))
          const done = slots.filter(Boolean).length
          const special = own.filter((x) => !slotOf(x)).length
          const first = [...all].sort((a, c) => a.start.localeCompare(c.start))[0]
          return (
            <div key={k} className="card foot-card cov-card">
              <span className="cov-top">
                <span className="cnt-name">{m.council[k]}</span>
                <span className="cnt-num">
                  <b>{done}</b> {b.coverage.ofSessions(cal.slots.length)}
                </span>
              </span>
              <span className="note">{[special ? b.coverage.special(special) : null, first ? b.coverage.since(sessionTitle(first, lang, m)) : null].filter(Boolean).join(' · ')}</span>
              <span className="cov-grid" role="img" aria-label={b.coverage.gridLabel(m.council[k], done, cal.slots.length)} style={{ gridTemplateColumns: `repeat(${cal.slots.length}, minmax(0, 1fr))` }}>
                {slots.map((x, i) => (
                  <i key={i} className={x ? 'is-done' : undefined} />
                ))}
              </span>
              <span className="note cov-ends">
                <span>{m.season[cal.slots[0].season](cal.slots[0].year)}</span>
                <span>{m.season[cal.slots.at(-1)!.season](cal.slots.at(-1)!.year)}</span>
              </span>
            </div>
          )
        })}
      </div>
      <p className="note foot-note">{b.coverage.hint(leg)}</p>
    </FootSection>
  )

  // --- Tafel: Ablauf ---------------------------------------------------------------------------
  const pipeline = (
    <FootSection id="flow" title={t.pipeline.title}>
      <ol className="card abl-steps" aria-label={t.pipeline.schemeLabel}>
        {t.pipeline.steps.map(({ id, title, sub }, i) => (
          <li key={id} className={id === 'check' ? 'is-check' : undefined}>
            <span className="abl-n" aria-hidden="true">
              {i + 1}
            </span>
            <strong>{title}</strong>
            <span className="note">{sub}</span>
          </li>
        ))}
      </ol>
      <p className="note foot-note">{b.pipelineNote}</p>
    </FootSection>
  )

  // --- Tafel: Downloads, Versionen, Lizenz ------------------------------------------------------
  const versionLine = b.rest.versionsText(
    [
      b.rest.rules(rulesVersions),
      topicsVersions ? b.rest.topics(topicsVersions) : null,
      u ? b.rest.schedule(u.scheduleVersion) : null,
      b.rest.code(codes),
    ].filter((x): x is string => !!x),
  )
  const rest = (
    <FootSection id="files" title={b.rest.title} tone="grey">
      <div className="foot-grid three">
        <a className="card foot-card foot-link-card" href="#downloads" onClick={jump('downloads')}>
          <span className="foot-h4">{b.rest.downloads}</span>
          <span className="note">{b.rest.downloadsText}</span>
        </a>
        <a className="card foot-card foot-link-card" href="#versions" onClick={jump('versions')}>
          <span className="foot-h4">{b.rest.versions}</span>
          <span className="note">{versionLine}</span>
        </a>
        <a className="card foot-card foot-link-card" href="#license" onClick={jump('license')}>
          <span className="foot-h4">{b.rest.license}</span>
          <span className="note">{b.rest.licenseText}</span>
        </a>
      </div>
      <p className="card foot-alert">
        <strong>{b.rest.errorTitle}</strong>
        <span>{b.rest.errorText}</span>
        <a href="#contact" onClick={jump('contact')}>
          {b.rest.errorLink}
        </a>
      </p>
    </FootSection>
  )

  return (
    <DocPage
      crumb={m.nav.data}
      kicker={t.kicker}
      title={t.title}
      intro={t.intro}
      hero={livePanel}
      toc={SECTIONS.map((id) => ({ id, title: titleOf[id] }))}
      detailsTitle={b.detailsTitle}
      top={
        <>
          {abruf}
          {evaluated}
          {coverage}
          {pipeline}
          {rest}
        </>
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
      />

      <DocSection {...sec('updates')} lead={t.updates.lead(times, weekday, u?.outsideSession?.time ?? null, checks)}>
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

function pctText(share: number, m: { punct: { percent: string } }): string {
  return `${Math.round(share * 100)}${m.punct.percent}`
}

// Häkchen der Bedingungen (Schmuck, das Wort steht daneben)
function CheckMark(): ReactNode {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
