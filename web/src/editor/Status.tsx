import { type ReactNode, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { BrandMark, BrandName } from '../layout/BrandMark'
import { type Session, loadStatus, startAction } from './api'
import {
  type ActionType,
  type IncidentView,
  type Line,
  type Metric,
  type RunTone,
  type StatusData,
  type Tone,
  type TimelineRow,
  type TimelineView,
  TONE_WORD,
  actionsView,
  asStatus,
  countText,
  dataMetrics,
  fetchedText,
  headView,
  hostingView,
  incidents,
  securityMetrics,
  timeline,
  when,
} from './statusModel'
import { ViewSwitch } from './ViewSwitch'
import { type View, viewPath } from './view'

// Seite «Status» der Redaktion (M18, Tafel DSStatus vom 17.12.2026): auf einen Blick, ob alles
// läuft, und die wichtigsten Handgriffe. Daten aus GET api/status (eine Minute zwischengespeichert,
// die Seite fragt jede Minute neu), Rechnung in statusModel.ts. Aktionen über POST api/aktion mit
// dem Token der Redaktion; «Früheren Stand holen» fragt vorher nach. Gestaltung: status.css.
// Zeitleiste: das SVG ist nur Bild (ab 900 px, ohne Links und Fokus); bedienbar ist die Liste der
// Läufe darunter, in jeder Breite.

const REFRESH_MS = 60_000

type Result = { kind: 'ok' | 'error'; text: string }
type Slot = ActionType | `incident-${number}` | 'hero'

const ACTION_LABEL: Record<ActionType, string> = {
  veroeffentlichen: 'Jetzt veröffentlichen',
  upload: 'Upload wiederholen',
  rerun: 'Rote Schritte neu starten',
  rollback: 'Früheren Stand holen',
}

export function Status({ session, onSwitch }: { session: Session | null; onSwitch: (v: View) => void }) {
  const [data, setData] = useState<StatusData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(() => new Date())
  const [busy, setBusy] = useState<Slot | null>(null)
  const [results, setResults] = useState<Partial<Record<Slot, Result>>>({})
  const [choice, setChoice] = useState<number | null>(null)
  const [asking, setAsking] = useState(0) // zählt jedes Öffnen der Rückfrage (Fokus auf die Wahl)
  const dialog = useRef<HTMLDialogElement>(null)

  const reload = useCallback(() => {
    loadStatus().then(
      (raw) => {
        const d = asStatus(raw)
        if (d) {
          setData(d)
          setError(null)
        } else setError('Antwort des Zugangs unbekannt. Bitte die Seite neu laden.')
        setNow(new Date())
      },
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    )
  }, [])

  useEffect(() => {
    reload()
    const timer = setInterval(() => {
      if (!document.hidden) reload()
    }, REFRESH_MS)
    const onVisible = () => {
      if (!document.hidden) reload()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [reload])

  const run = async (type: ActionType, slot: Slot, runId?: number) => {
    if (busy) return
    setBusy(slot)
    try {
      const body = type === 'rerun' || type === 'rollback' ? { type, run: runId ?? 0 } : { type }
      const res = await startAction(session, body)
      setResults((r) => ({ ...r, [slot]: { kind: 'ok', text: res.message } }))
      setTimeout(reload, 4000)
    } catch (e) {
      setResults((r) => ({ ...r, [slot]: { kind: 'error', text: e instanceof Error ? e.message : String(e) } }))
    } finally {
      setBusy(null)
    }
  }

  const head = data ? headView(data, now) : null
  const acts = data ? actionsView(data, now) : null
  const host = data ? hostingView(data, now) : null

  const button = (type: ActionType, slot: Slot, cls: string, label = ACTION_LABEL[type]) => {
    const missing = (type === 'rerun' && !acts?.rerun) || (type === 'rollback' && !acts?.rollback?.length)
    return (
      <button
        type="button"
        className={`sd-btn ${cls}`}
        aria-disabled={missing || busy !== null || undefined}
        onClick={() => {
          if (missing || busy) return
          if (type === 'rollback') {
            setChoice(acts?.rollback?.[0]?.id ?? null)
            setAsking((n) => n + 1)
            dialog.current?.showModal()
          } else run(type, slot, type === 'rerun' ? acts?.rerun?.id : undefined)
        }}
      >
        {busy === slot ? 'Wird gestartet …' : label}
      </button>
    )
  }
  const result = (slot: Slot) => (
    <p className={`sd-msg${results[slot] ? ` is-${results[slot]!.kind}` : ''}`} role="status">
      {results[slot]?.text}
    </p>
  )

  const repo = data && /^[\w.-]+\/[\w.-]+$/.test(data.repo) ? data.repo : null

  return (
    <div className="sd-page">
      <a className="sd-skip" href="#sd-main">
        Zum Inhalt
      </a>
      <div className="sd-brand on-brand">
        <header className="sd-header">
          <div className="sd-pill">
            <div className="sd-pill-l">
              <a className="brand sd-logo" href="/" aria-label="Politmap, zur Website">
                <BrandMark className="brand-mark" />
                <BrandName name="Politmap" />
              </a>
              <ViewSwitch view="status" onSwitch={onSwitch} glass />
            </div>
            <div className="sd-pill-r">
              <span className="sd-who">{session?.mode === 'local' ? 'Lokal' : 'Redaktion'}</span>
              {session?.mode === 'server' && (
                <a className="sd-konto" href={`${import.meta.env.BASE_URL}konto`}>
                  Konto
                </a>
              )}
            </div>
          </div>
        </header>
        <section className="sd-hero" aria-labelledby="sd-h1">
          <div className="sd-wrap sd-hero-in">
            <nav aria-label="Brotkrume" className="sd-crumb">
              <a href={viewPath('seiten')}>Redaktion</a>
              <svg viewBox="0 0 24 24" aria-hidden="true" className="sd-crumb-i">
                <path d="M9.5 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span aria-current="page">Status</span>
            </nav>
            <div className="sd-kaps">
              <span className="sd-kap">Status</span>
              <span className="sd-upd">{data ? `${fetchedText(data, now)} · jede Minute neu` : 'wird geladen'}</span>
            </div>
            <div className="sd-title">
              <h1 id="sd-h1" className="sd-h1">
                {head ? head.title : error ? 'Status nicht abrufbar' : 'Status wird geladen'}
              </h1>
              <p className="sd-leadline">{head ? head.lead : error ?? 'Einen Moment, die Angaben kommen von GitHub und der Website.'}</p>
            </div>
            {error && (
              <div className="sd-hero-btns">
                <button type="button" className="sd-btn sd-hb" onClick={reload}>
                  Noch einmal versuchen
                </button>
                {/Abgemeldet/.test(error) && (
                  <a className="sd-btn sd-glassbtn" href={viewPath('status')}>
                    Zur Anmeldung
                  </a>
                )}
              </div>
            )}
            {head && (
              <>
                <div className="sd-hero-btns">
                  {head.primary && button(head.primary, 'hero', 'sd-hb')}
                  {button('veroeffentlichen', head.primary ? 'veroeffentlichen' : 'hero', head.primary ? 'sd-glassbtn' : 'sd-hb')}
                </div>
                {result('hero')}
                <ul className="sd-bar" aria-label="Zustand auf einen Blick">
                  <BarCell label="Gesamt" value={head.total.value} sub={head.total.sub} tone={head.total.tone} />
                  {head.councils.map((c) => (
                    <BarCell key={c.council} label={`${c.name} online`} value={c.bar.value} sub={c.bar.sub} tone={c.bar.tone} />
                  ))}
                  {host && <BarCell label="Hosting bei Metanet" value={host.bar.value} sub={host.bar.sub} tone={host.bar.tone} />}
                </ul>
              </>
            )}
          </div>
        </section>
      </div>

      <main id="sd-main" tabIndex={-1} aria-busy={!data && !error ? true : undefined}>
        {data && head && acts && host && (
          <>
            <Section id="sd-incidents" title="Offene Störungen" lead="Eine Karte pro Ursache. Sie verschwindet, sobald der nächste Lauf derselben Art grün ist. Mail beim Öffnen, bei neuen Kommentaren und beim Schliessen.">
              <Incidents
                list={incidents(data, now)}
                problem={data.errors.issues}
                button={button}
                result={result}
              />
            </Section>

            <Section id="sd-councils" grey title="Räte" lead="An Sessionstagen muss jeder Rat den letzten festen Termin online haben. Sonst öffnet sich eine Störung.">
              <div className="sd-grid2">
                {head.councils.map((c) => (
                  <article key={c.council} className="sd-card sd-council" aria-labelledby={`sd-c-${c.council}`}>
                    <div className="sd-council-h">
                      <h3 id={`sd-c-${c.council}`} className="sd-h3">
                        {c.name}
                      </h3>
                      <span className={`sd-chip is-${c.state}`}>{c.chip}</span>
                    </div>
                    <dl className="sd-rows">
                      <Row label="Online" line={c.online} />
                      <Row label="Letzter Lauf" line={c.lastRun} />
                      <Row label="Letzte Prüfung" line={c.lastCheck} />
                      <Row label="Nächster fester Termin" line={{ text: c.next, tone: null }} />
                    </dl>
                  </article>
                ))}
              </div>
              {data.errors.recent && <p className="sd-problem">Läufe teilweise nicht abrufbar: {data.errors.recent}</p>}
            </Section>

            <Section id="sd-runs" title="Läufe heute" lead="Jeder Punkt ist ein Lauf auf GitHub, Zürcher Zeit. Die Liste darunter öffnet jeden Lauf.">
              <Timeline view={timeline(data, now)} problem={data.errors.runs} />
            </Section>

            <Section id="sd-data" grey title="Korrekte Daten" lead="Was die Prüfungen zuletzt ergeben haben. Zahlen sperren immer hart.">
              <Metrics list={dataMetrics(data, now)} />
            </Section>

            <Section id="sd-hosting" title="Hosting bei Metanet" lead={host.lead}>
              <div className="sd-grid2">
                <article className="sd-card sd-rowcard" aria-labelledby="sd-host-h">
                  <h3 id="sd-host-h" className="sd-h3">
                    Zustand
                  </h3>
                  <dl className="sd-rows is-wide">
                    {host.rows.map((r) => (
                      <Row key={r.label} label={r.label} line={r.line} />
                    ))}
                  </dl>
                </article>
                <article className="sd-card sd-rowcard" aria-labelledby="sd-host-m">
                  <h3 id="sd-host-m" className="sd-h3">
                    Letzte Meldungen
                  </h3>
                  {host.messages && host.messages.length > 0 ? (
                    <ul className="sd-hmsgs">
                      {host.messages.map((x) => (
                        <li key={x.key} className="sd-hmsg">
                          <span className="sd-hmsg-h">
                            <span className="sd-chip is-label">{x.chip}</span>
                            <span className="sd-sub">{x.when}</span>
                          </span>
                          <span className="sd-hmsg-t">{x.title}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="sd-empty">{host.empty}</p>
                  )}
                  {host.page && (
                    <p className="sd-hlink">
                      <a href={host.page} rel="noopener noreferrer">
                        Statusseite von Metanet öffnen
                      </a>
                    </p>
                  )}
                </article>
              </div>
              <div className="sd-alert">
                <span className="sd-chip is-label">So handelt das System</span>
                <span>{host.policy}</span>
              </div>
            </Section>

            <Section id="sd-security" grey title="Sicherheit" lead="Einstellungen auf GitHub und Zugänge. Was der Token der Redaktion nicht lesen darf, steht als «Von Hand prüfen» mit Link.">
              <Metrics list={securityMetrics(data, now)} />
            </Section>

            <Section id="sd-actions" title="Aktionen" lead="Jeder Klick startet einen Lauf auf GitHub mit dem Token der Redaktion. Der Lauf erscheint oben unter «Läufe heute».">
              <div className="sd-actions">
                <div className="sd-card sd-action">
                  <p>Zeitplan mit Veröffentlichung starten, wie im Dashboard der KI-Texte.</p>
                  {button('veroeffentlichen', 'veroeffentlichen', 'sd-b1')}
                  {result('veroeffentlichen')}
                </div>
                <div className="sd-card sd-action">
                  <p>Website aus dem aktuellen Stand neu bauen und hochladen.</p>
                  {button('upload', 'upload', 'sd-b2')}
                  {result('upload')}
                </div>
                <div className="sd-card sd-action">
                  <p>
                    Nur die gescheiterten Schritte des letzten roten Laufs, nichts Neues.{' '}
                    <span className="sd-sub">
                      {acts.rerun ? (
                        <>
                          Zuletzt rot:{' '}
                          {acts.rerun.url ? (
                            <a href={acts.rerun.url} rel="noopener noreferrer">
                              {acts.rerun.text}
                            </a>
                          ) : (
                            acts.rerun.text
                          )}
                          {acts.rerun.dataError && '. Gehört zu einer Störung der Klasse A (Daten): Ein Neustart hilft meist nicht.'}
                        </>
                      ) : (
                        'Gerade ist kein Lauf rot.'
                      )}
                    </span>
                  </p>
                  {button('rerun', 'rerun', 'sd-b2')}
                  {result('rerun')}
                </div>
                <div className="sd-card sd-action">
                  <p>
                    Einen der letzten Website-Stände zurückholen. Fragt vorher nach.{' '}
                    <span className="sd-sub">
                      {acts.online}
                      {acts.rollback === null ? ' Frühere Stände nicht abrufbar.' : acts.rollback.length === 0 ? ' Gerade kein früherer Stand gespeichert.' : ''}
                    </span>
                  </p>
                  {button('rollback', 'rollback', 'sd-b2')}
                  {result('rollback')}
                </div>
              </div>
            </Section>
          </>
        )}
      </main>
      <footer className="sd-foot">
        <div className="sd-wrap sd-foot-in">
          <span>Nur nach Anmeldung. Daten von GitHub und den Dateien der Website.</span>
          {data && <span>Abgerufen {when(data.fetchedAt, now)}</span>}
        </div>
      </footer>

      <dialog ref={dialog} className="sd-dialog" aria-labelledby="sd-dlg-h" onClose={() => setChoice(null)}>
        <form
          method="dialog"
          onSubmit={(e) => {
            e.preventDefault()
            const id = choice
            dialog.current?.close()
            if (id) run('rollback', 'rollback', id)
          }}
        >
          <h2 id="sd-dlg-h" className="sd-h3">
            Früheren Stand holen?
          </h2>
          <p>
            Die Website bekommt den Stand eines früheren Website-Laufs zurück, unverändert und nach dem Upload geprüft. Der nächste Datenlauf lädt danach wieder den neusten Stand hoch,
            ausser die Website-Läufe sind pausiert{' '}
            {repo && (
              <a href={`https://github.com/${repo}/settings/variables/actions`} rel="noopener noreferrer">
                (Einstellung auf GitHub)
              </a>
            )}
            .
          </p>
          {/* key: bei jedem Öffnen neu, damit autoFocus die gewählte Zeile trifft (showModal fokussiert sonst den ersten Link) */}
          <fieldset key={asking} className="sd-choices">
            <legend>Stand</legend>
            {(acts?.rollback ?? []).map((r) => (
              <label key={r.id} className="sd-choice">
                <input type="radio" name="sd-rollback" value={r.id} checked={choice === r.id} autoFocus={asking > 0 && choice === r.id} onChange={() => setChoice(r.id)} />
                <span>
                  {r.text} <span className="sd-sub">(Lauf {r.id})</span>
                </span>
              </label>
            ))}
          </fieldset>
          <div className="sd-dlg-btns">
            <button type="submit" className="sd-btn sd-b1" disabled={!choice}>
              Ja, diesen Stand holen
            </button>
            <button type="button" className="sd-btn sd-b2" onClick={() => dialog.current?.close()}>
              Abbrechen
            </button>
          </div>
        </form>
      </dialog>
    </div>
  )
}

function Section({ id, title, lead, grey, children }: { id: string; title: string; lead: string; grey?: boolean; children: ReactNode }) {
  return (
    <section className={`sd-sec${grey ? ' is-grey' : ''}`} aria-labelledby={`${id}-h`}>
      <div className="sd-wrap sd-sec-in">
        <div className="sd-sec-head">
          <h2 id={`${id}-h`} className="sd-h2">
            {title}
          </h2>
          <p className="sd-lead">{lead}</p>
        </div>
        {children}
      </div>
    </section>
  )
}

// Zeichen auf Glas (Kopf): rund mit «!» bei Problemen, Punkt sonst; das Wort steht daneben
function GlassMark({ tone }: { tone: Tone }) {
  if (tone === 'fail' || tone === 'warn') return <span className="sd-gmark is-alert" aria-hidden="true">!</span>
  return <span className={`sd-gmark is-${tone}`} aria-hidden="true" />
}

function BarCell({ label, value, sub, tone }: { label: string; value: string; sub: string; tone: Tone }) {
  return (
    <li className="sd-cell">
      <span className="sd-cell-l">{label}</span>
      <span className="sd-cell-v">
        <GlassMark tone={tone} />
        {value}
      </span>
      <span className="sd-cell-s">{sub}</span>
    </li>
  )
}

const Dot = ({ tone }: { tone: Tone }) => <span className={`sd-dot is-${tone}`} aria-hidden="true" />

function Row({ label, line }: { label: string; line: Line }) {
  return (
    <div className="sd-row">
      <dt>{label}</dt>
      <dd>
        {line.tone && <Dot tone={line.tone} />}
        {line.href ? (
          <a href={line.href} rel="noopener noreferrer">
            {line.text}
          </a>
        ) : (
          line.text
        )}
      </dd>
    </div>
  )
}

function Incidents({
  list,
  problem,
  button,
  result,
}: {
  list: IncidentView[] | null
  problem?: string
  button: (type: ActionType, slot: Slot, cls: string) => ReactNode
  result: (slot: Slot) => ReactNode
}) {
  if (list === null) return <p className="sd-card sd-problem-card">Störungen nicht abrufbar. {problem}</p>
  if (list.length === 0)
    return (
      <p className="sd-card sd-none-card">
        <Dot tone="ok" />
        Keine Störung offen.
      </p>
    )
  return (
    <ul className="sd-incidents">
      {list.map((i) => (
        <li key={i.number} className={`sd-card sd-incident is-${i.klass ?? 'x'}`}>
          <i className="sd-acc" aria-hidden="true" />
          <div className="sd-inc-main">
            <div className="sd-inc-meta">
              <span className={`sd-chip sd-klass is-${i.klass ?? 'x'}`}>
                <span className="sd-dot" aria-hidden="true" />
                {i.chip}
              </span>
              {i.fixed && <span className="sd-chip sd-fixed">Behoben, Bestätigung offen</span>}
              <span className="sd-sub">{i.since}</span>
            </div>
            <h3 className="sd-h3">{i.title}</h3>
            {(i.what || i.fixed) && <p className="sd-sec-text">{[i.what, i.fixed].filter(Boolean).join(' ')}</p>}
            {i.action && (
              <p className="sd-sec-text sd-next">
                <strong>Nächste Aktion:</strong> {i.action}
              </p>
            )}
            <dl className="sd-facts">
              {i.facts.map((f) => (
                <div key={f.label}>
                  <dt className="sd-sub">{f.label}</dt>
                  <dd className="sd-bt">{f.value}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="sd-inc-act">
            {i.actions.map((a, n) => (
              <span key={a}>{button(a, `incident-${i.number}`, n === 0 ? 'sd-b1' : 'sd-b2')}</span>
            ))}
            {i.toKi && (
              <a className="sd-btn sd-b2" href={viewPath('ki')}>
                Zum Dashboard KI-Texte
              </a>
            )}
            {i.links.map((l) => (
              <a key={l.href} className="sd-btn sd-b2" href={l.href} rel="noopener noreferrer">
                {l.label}
              </a>
            ))}
            {i.actions.length > 0 && result(`incident-${i.number}`)}
          </div>
        </li>
      ))}
    </ul>
  )
}

function Metrics({ list }: { list: Metric[] }) {
  return (
    <ul className="sd-metrics">
      {list.map((m) => (
        <li key={m.key} className="sd-card sd-metric">
          <span className="sd-metric-l">{m.label}</span>
          <span className="sd-metric-v">
            <Dot tone={m.tone} />
            {m.value}
          </span>
          <span className="sd-sub">{m.sub}</span>
          {m.href && (
            <a className="sd-metric-a" href={m.href} rel="noopener noreferrer">
              {m.linkLabel ?? 'Ansehen'}
              <span className="sd-sr">: {m.label}</span>
            </a>
          )}
        </li>
      ))}
    </ul>
  )
}

// Breite der Zeitleiste messen, damit die Schrift im SVG ihre Grösse behält
function useWidth<T extends HTMLElement>(fallback: number): [RefObject<T | null>, number] {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(fallback)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => setWidth(Math.round(el.getBoundingClientRect().width) || fallback)
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [fallback])
  return [ref, width]
}

const LEGEND: { tone: RunTone; text: string }[] = [
  { tone: 'ok', text: TONE_WORD.ok },
  { tone: 'fail', text: TONE_WORD.fail },
  { tone: 'cancelled', text: TONE_WORD.cancelled },
  { tone: 'running', text: TONE_WORD.running },
  { tone: 'planned', text: TONE_WORD.planned },
]

function Timeline({ view, problem }: { view: TimelineView; problem?: string }) {
  const [ref, width] = useWidth<HTMLDivElement>(1064)
  if (view.rows === null) return <p className="sd-card sd-problem-card">Läufe nicht abrufbar. {problem}</p>
  return (
    <div className="sd-card sd-tl">
      <div ref={ref} className="sd-tl-svg">
        <TimelineSvg view={view} rows={view.rows} width={Math.max(width, 600)} />
      </div>
      <ul className="sd-tl-list" aria-label="Läufe heute pro Workflow">
        {view.rows.map((r) => (
          <li key={r.key}>
            <div className="sd-tl-head">
              <strong>{r.name}</strong>
              <span className="sd-sub">{countText(r.counts)}</span>
            </div>
            {r.points.length > 0 && (
              <ul className="sd-tl-runs" aria-label={`Läufe ${r.name}, neuste zuerst, danach geplante in zeitlicher Folge`}>
                {[...r.points]
                  .sort((a, b) => {
                    const planned = Number(a.tone === 'planned') - Number(b.tone === 'planned')
                    return planned || (a.tone === 'planned' ? a.minute - b.minute : b.minute - a.minute)
                  })
                  .map((p) => (
                    <li key={p.key}>
                      {p.url ? (
                        <a className={`sd-run is-${p.tone}`} href={p.url} aria-label={p.label} rel="noopener noreferrer">
                          <span className="sd-run-dot" aria-hidden="true" />
                          {p.time}
                          <span className="sd-run-w" aria-hidden="true">
                            {TONE_WORD[p.tone].split(' ')[0]}
                          </span>
                        </a>
                      ) : (
                        <span className={`sd-run is-${p.tone}`} aria-label={p.label}>
                          <span className="sd-run-dot" aria-hidden="true" />
                          {p.time}
                          <span className="sd-run-w" aria-hidden="true">
                            geplant
                          </span>
                        </span>
                      )}
                    </li>
                  ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <ul className="sd-legend" aria-label="Legende">
        {LEGEND.map((l) => (
          <li key={l.tone}>
            <span className={`sd-key is-${l.tone}`} aria-hidden="true" />
            {l.text}
          </li>
        ))}
      </ul>
    </div>
  )
}

// Zeitleiste als SVG (ab 900 px): eine Zeile pro Workflow, 0 bis 24 Uhr. Nur Bild (aria-hidden,
// ohne Links): Punkte liegen dicht und wären zu kleine Ziele (WCAG 2.5.8); bedienbar ist die Liste.
function TimelineSvg({ view, rows, width }: { view: TimelineView; rows: TimelineRow[]; width: number }) {
  const left = width >= 900 ? 150 : 120
  const right = width - 20
  const top = 20
  const rowH = 40
  const last = top + 34 + (rows.length - 1) * rowH
  const height = last + 36
  const x = (minute: number) => left + ((right - left) * minute) / 1440
  const nowX = x(view.nowMinute)
  const hours = [0, 3, 6, 9, 12, 15, 18, 21, 24]
  const nowText = `${String(Math.floor(view.nowMinute / 60)).padStart(2, '0')}:${String(view.nowMinute % 60).padStart(2, '0')}`
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" focusable="false">
      <rect className="sd-tl-future" x={nowX} y={top} width={Math.max(0, right - nowX)} height={height - top - 14} />
      {hours.map((h) => (
        <g key={h}>
          <line className="sd-tl-grid" x1={x(h * 60)} y1={top} x2={x(h * 60)} y2={height - 2} />
          <text className="sd-tl-hour" x={x(h * 60)} y={14} textAnchor="middle">
            {`${String(h).padStart(2, '0')}:00`}
          </text>
        </g>
      ))}
      <line className="sd-tl-now" x1={nowX} y1={top} x2={nowX} y2={height - 2} />
      <text className="sd-tl-nowt" x={nowX + 6} y={height - 6} textAnchor={nowX > right - 90 ? 'end' : 'start'} dx={nowX > right - 90 ? -12 : 0}>
        jetzt {nowText}
      </text>
      {rows.map((r, i) => {
        const y = top + 34 + i * rowH
        return (
          <g key={r.key}>
            <text className="sd-tl-name" x={0} y={y + 5}>
              {r.name}
            </text>
            <line className="sd-tl-track" x1={left} y1={y} x2={right} y2={y} />
            {r.points.map((p) => (
              <g key={p.key}>
                <title>{p.label}</title>
                <Mark tone={p.tone} cx={x(p.minute)} cy={y} />
              </g>
            ))}
          </g>
        )
      })}
    </svg>
  )
}

// Form je Zustand (nicht nur Farbe): rot grösser mit Kreuz, abgelöst als Ring, läuft als dicker Ring,
// geplant gestrichelt
function Mark({ tone, cx, cy }: { tone: RunTone; cx: number; cy: number }) {
  if (tone === 'fail')
    return (
      <g className="sd-m is-fail">
        <circle cx={cx} cy={cy} r={8} />
        <path d={`M${cx - 3} ${cy - 3}l6 6M${cx + 3} ${cy - 3}l-6 6`} />
      </g>
    )
  const r = tone === 'planned' ? 7 : tone === 'cancelled' ? 5.5 : 6
  return <circle className={`sd-m is-${tone}`} cx={cx} cy={cy} r={r} />
}
