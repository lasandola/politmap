import { type RefObject, useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { type RunsResponse, type Session, loadKiTexte, loadRuns, publishBusinesses, startRun } from './api'
import {
  type ApproveSelection,
  type Business,
  type Draft,
  type Filter,
  type Finding,
  type KiData,
  type Kind,
  type KindState,
  type Lang,
  type Picks,
  type RunInfo,
  type RunKind,
  type RunRequest,
  ACTION_LABEL,
  FULL_NAME,
  GROUPS,
  KINDS,
  KIND_LABEL,
  LANGS,
  NAME_CHECK,
  NO_OVERRIDE,
  RUN_COST,
  STATE_LABEL,
  approveChoice,
  approveOptions,
  approveSelection,
  blockedHint,
  canAct,
  canOverride,
  canRegenerate,
  canRegenerateKind,
  choiceOf,
  choiceText,
  clearAction,
  clearEdit,
  counts,
  draftAction,
  draftEdits,
  draftOverride,
  draftSize,
  filterList,
  findingLabel,
  fullNameHint,
  fullNameIn,
  handLangs,
  inSession,
  intervention,
  langNote,
  legislatureText,
  normalize,
  overrideText,
  overriddenIn,
  ownChoice,
  ownPending,
  payload,
  percent,
  pickKey,
  reasonLine,
  reasonOptions,
  rewriteOption,
  runFinished,
  runKey,
  runLabel,
  runRequest,
  sameChoice,
  scopeOf,
  scopeOptions,
  selectable,
  sentenceFindings,
  sentencesOf,
  sessionIds,
  setAction,
  setEdit,
  setEditKeeping,
  setEditOverride,
  shownSentences,
  toggleLang,
  toggleOverride,
  unapplied,
  unappliedPicks,
  wholeFindings,
} from './kiModel'
import type { View } from './view'
import { ViewSwitch } from './ViewSwitch'

// Ansicht «KI-Texte» im Editor (/redaktion/de/ki-texte/, docs/inhalte.md). Aufbau wie der von der
// Projektleitung gutgeheissene Entwurf: roter Kopf mit Session-Wahl, Kacheln als Filter und dem
// Stand der Freigabe als Balken auf weisser Karte; darunter Suche, Grund-Filter, Tabelle und das
// Geschäft im Detail. Aktionen sammeln sich als Entwurf, «Speichern» schickt ihn an api/publish;
// Laufknöpfe zeigen vor dem Start, was passiert und was es kostet.

const PAGE = 60
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/
const stamp = new Intl.DateTimeFormat('de-CH', { timeZone: 'Europe/Zurich', day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })

function when(x: string | null | undefined): string {
  if (!x) return ''
  const d = DAY.exec(x)
  if (d) return `${Number(d[3])}.${Number(d[2])}.${d[1]}`
  const t = new Date(x)
  return Number.isNaN(t.getTime()) ? x : stamp.format(t)
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`
const langList = (ls: readonly string[]) => ls.join(', ')
// Sprache eines Belegzitats (amtlicher Text in de, fr oder it), für lang (WCAG 3.1.2)
const quoteLang = (f: { lang?: string | null } | undefined) => (f?.lang && (LANGS as readonly string[]).includes(f.lang) ? f.lang : undefined)

function useMedia(query: string): boolean {
  const [hit, setHit] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const m = matchMedia(query)
    const on = () => setHit(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [query])
  return hit
}

function hashId(): number | null {
  const m = /^#g(\d+)$/.exec(location.hash)
  return m ? Number(m[1]) : null
}

// Daten einmal pro Seitenaufruf laden, auch über einen Wechsel zu den Seitentexten hinweg
let cache: KiData | null = null

type Status = { kind: 'ok' | 'error' | 'busy'; text: string } | null

export interface KiTexteProps {
  session: Session | null
  draft: Draft
  setDraft: (fn: (d: Draft) => Draft) => void
  submitted: Record<string, string>
  setSubmitted: (fn: (s: Record<string, string>) => Record<string, string>) => void
  started: Record<string, string>
  setStarted: (fn: (s: Record<string, string>) => Record<string, string>) => void
  onSwitch: (v: View) => void
}

// Gestartete Läufe: Knöpfe bleiben gesperrt, bis der Lauf in «Letzte Läufe» fertig ist
interface RunLock {
  started: Record<string, string>
  runs: RunInfo[]
  onStarted: (key: string, at: string) => void
}

export function KiTexte({ session, draft, setDraft, submitted, setSubmitted, started, setStarted, onSwitch }: KiTexteProps) {
  const [data, setData] = useState<KiData | null>(cache)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>({ session: 'alle', sub: '', group: '', why: '', q: '' })
  const [shown, setShown] = useState(PAGE)
  // Gewählte Textart; ohne Wahl die erste, die nicht freigegeben ist
  const [kindSel, setKind] = useState<Kind | null>(null)
  const [curId, setCurId] = useState<number | null>(hashId)
  // Link auf ein Geschäft (#g<id>) auch ohne Neuladen
  useEffect(() => {
    const on = () => {
      setKind(null)
      setCurId(hashId())
    }
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  const [lang, setLang] = useState<Lang>('de')
  const [status, setStatus] = useState<Status>(null)
  const [runs, setRuns] = useState<RunsResponse | null>(null)
  const [runsBusy, setRunsBusy] = useState(true)
  const [theme, setTheme] = useState<'light' | 'dark'>(() => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'))
  const [showDraft, setShowDraft] = useState(false)
  // Häkchen im Feld «… freigeben», die erst «Freigeben» übernimmt (pro Geschäft und Textart, nur
  // wenn geändert); Speichern warnt, solange welche nicht übernommen sind
  const [picks, setPicks] = useState<Picks>({})
  const [confirmSave, setConfirmSave] = useState(false)
  const narrow = useMedia('(max-width: 1099px)')
  const titleRef = useRef<HTMLHeadingElement>(null)
  const focusTitle = useRef(false)

  useEffect(() => {
    if (cache) return
    loadKiTexte().then(
      (raw) => {
        cache = normalize(raw)
        setData(cache)
      },
      (e: unknown) => setLoadError(e instanceof Error ? e.message : String(e)),
    )
  }, [])

  const fetchRuns = useCallback(() => {
    loadRuns()
      .then(setRuns, (e: unknown) => setRuns({ runs: [], errors: [e instanceof Error ? e.message : String(e)] }))
      .finally(() => setRunsBusy(false))
  }, [])
  useEffect(fetchRuns, [fetchRuns])
  const refreshRuns = useCallback(() => {
    setRunsBusy(true)
    fetchRuns()
  }, [fetchRuns])

  useEffect(() => {
    const root = document.documentElement
    root.dataset.theme = theme
    root.dataset.themeChosen = '1'
  }, [theme])

  // Ungespeicherter Entwurf oder nicht übernommene Häkchen: vor dem Verlassen der Seite warnen
  const size = draftSize(draft)
  const loose = data ? unappliedPicks(data, draft, picks, (b) => !!submitted[String(b.id)] || !!started[runKey(runRequest(b, 'write'))]) : []
  const dirty = size.changes > 0 || loose.length > 0
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])
  const onPick = (b: Business, k: Kind, sel: ApproveSelection | null) => {
    setConfirmSave(false)
    setPicks((p) => {
      const out = { ...p }
      if (sel) out[pickKey(b, k)] = sel
      else delete out[pickKey(b, k)]
      return out
    })
  }

  const sessions = useMemo(() => (data ? sessionIds(data) : []), [data])
  // Session-Wahl: «Alle» (vorgewählt) oder «Aktuelle Session»
  const scopes = useMemo(() => (data ? scopeOptions(data) : []), [data])
  const session0 = data ? scopeOf(data, filter.session) : 'alle'
  const f0: Filter = { ...filter, session: session0 }
  const inScope = useMemo(() => (data ? data.businesses.filter((b) => inSession(b, f0)) : []), [data, f0.session, f0.sub]) // eslint-disable-line react-hooks/exhaustive-deps
  const c = counts(inScope)
  const why = reasonOptions(inScope)
  // Gibt es den gewählten Grund in dieser Auswahl nicht mehr, gilt «Jeder Grund»; ist die Kachel
  // des gewählten Stands hier nicht zu sehen (z. B. nach dem Wechsel der Session), gelten alle
  const groupShown = !f0.group || GROUPS.some((g) => g.key === f0.group && (g.always || c[g.key]))
  const f: Filter = { ...f0, why: why.some(([w]) => w === f0.why) ? f0.why : '', group: groupShown ? f0.group : '' }
  const list = useMemo(() => (data ? filterList(data.businesses, f) : []), [data, f.session, f.sub, f.group, f.why, f.q]) // eslint-disable-line react-hooks/exhaustive-deps
  const cur = data?.businesses.find((b) => b.id === curId) ?? null
  const kind: Kind = kindSel ?? (cur ? (KINDS.find((x) => cur.kinds[x].state !== 'freigegeben' && cur.kinds[x].state !== 'hand') ?? 'teaser') : 'teaser')
  const overlay = narrow && !!cur

  const update = (p: Partial<Filter>) => {
    setFilter((x) => ({ ...x, session: session0, why: f.why, group: f.group, ...p }))
    setShown(PAGE)
  }

  const open = (b: Business | null, k: Kind | null = null) => {
    if (b) {
      setKind(k)
      setLang('de')
      focusTitle.current = true
      history.replaceState(null, '', `#g${b.id}`)
      setCurId(b.id)
    } else {
      const was = curId
      history.replaceState(null, '', location.pathname + location.search)
      setCurId(null)
      requestAnimationFrame(() => document.getElementById(`ki-row-${was}`)?.focus())
    }
  }

  useEffect(() => {
    if (cur && focusTitle.current) {
      focusTitle.current = false
      titleRef.current?.focus()
    }
  }, [cur])

  useEffect(() => {
    if (!cur) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) open(null)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  // Am Handy liegt das Geschäft über der Liste: Hintergrund nicht scrollen
  useEffect(() => {
    document.documentElement.classList.toggle('ki-lock', overlay)
    return () => document.documentElement.classList.remove('ki-lock')
  }, [overlay])

  // Nicht übernommene Häkchen: zuerst warnen, speichern erst mit «Trotzdem speichern» (force)
  const onSave = async (force = false) => {
    if (!size.changes) return
    if (loose.length && !force) {
      setConfirmSave(true)
      return
    }
    setConfirmSave(false)
    setStatus({ kind: 'busy', text: 'Wird übermittelt …' })
    try {
      const body = payload(draft)
      const res = await publishBusinesses(session, body)
      const t = stamp.format(new Date())
      setSubmitted((s) => ({ ...s, ...Object.fromEntries(Object.keys(body).map((id) => [id, t])) }))
      setPicks((p) => Object.fromEntries(Object.entries(p).filter(([k]) => !(k.split(':')[0] in body))))
      setDraft(() => ({}))
      setShowDraft(false)
      setStatus({ kind: 'ok', text: res.message })
    } catch (e) {
      setStatus({ kind: 'error', text: e instanceof Error ? e.message : String(e) })
    }
  }

  const byId = (id: string) => data?.businesses.find((b) => String(b.id) === id) ?? null
  const lock: RunLock = { started, runs: runs?.runs ?? [], onStarted: (key, at) => setStarted((s) => ({ ...s, [key]: at })) }

  return (
    <div className={`ki-page${overlay ? ' has-overlay' : ''}`}>
      <header className="ki-band on-brand" inert={overlay}>
        <div className="ki-wrap">
          <div className="ki-top">
            <span className="ki-kicker">Politmap · Redaktion</span>
            <div className="ki-top-tools">
              <ViewSwitch view="ki" onSwitch={onSwitch} onBrand />
              {session?.mode === 'server' ? (
                <a className="ki-top-link" href={`${import.meta.env.BASE_URL}konto`}>
                  Konto
                </a>
              ) : (
                session?.user && <span className="ki-top-user">{session.user}</span>
              )}
              <button type="button" className="ki-top-btn" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
                {theme === 'dark' ? 'Hell' : 'Dunkel'}
              </button>
            </div>
          </div>
          <h1 className="ki-h1">KI-Texte</h1>
          <p className="ki-sub">
            {data
              ? `Texte auf main${data.commit ? ` (${data.commit})` : ''}, Stand ${when(data.generatedAt)}${data.configVersion ? ` · Texte-Regeln ${data.configVersion}` : ''}`
              : 'Kurztexte, Zusammenfassungen und einfache Sprache pro Geschäft'}
          </p>
          {data && (
            <>
              <div className="ki-seg" role="group" aria-label="Session">
                {scopes.map((o) => (
                  <button key={o.value} type="button" aria-pressed={session0 === o.value} title={o.name} onClick={() => update({ session: o.value, sub: '' })}>
                    {o.label}
                  </button>
                ))}
              </div>
              <div className="ki-tiles" role="group" aria-label="Nach Stand filtern">
                <button type="button" className="ki-tile" aria-pressed={!f.group} onClick={() => update({ group: '' })}>
                  <b>{inScope.length}</b>
                  <span>Geschäfte mit Abstimmung{session0 !== 'alle' && data.sessions[session0] ? ` in der ${data.sessions[session0]}` : ''}</span>
                </button>
                {GROUPS.filter((g) => g.always || c[g.key]).map((g) => (
                  <button key={g.key} type="button" className="ki-tile" aria-pressed={f.group === g.key} onClick={() => update({ group: f.group === g.key ? '' : g.key })}>
                    <b>{c[g.key]}</b>
                    <span>{g.label}</span>
                  </button>
                ))}
              </div>
              <Progress counts={c} total={inScope.length} />
            </>
          )}
        </div>
      </header>

      <main className="ki-main">
        <div className="ki-wrap">
          {!data && !loadError && (
            <p className="ki-empty" aria-busy="true">
              KI-Texte werden geladen …
            </p>
          )}
          {loadError && (
            <div className="ki-note ki-note-error" role="alert">
              <p>
                <strong>KI-Texte nicht geladen:</strong> {loadError}
              </p>
              <p>Die Daten entstehen bei jedem Website-Lauf. Lokal: Datei mit KI_TEXTE angeben (docs/inhalte.md).</p>
            </div>
          )}

          <div className="ki-cards" inert={overlay}>
            <section className="ki-card" aria-labelledby="ki-pub-h">
              <h2 id="ki-pub-h" className="ki-card-h">
                Auf der Website
              </h2>
              <p className="ki-text">
                Gespeicherte Freigaben, Ablehnungen und Bearbeitungen prüft der Workflow «Inhalte» und übernimmt sie nach main. Auf der Website erscheinen sie erst mit dem
                nächsten Datenlauf oder mit «Jetzt veröffentlichen».
              </p>
              <RunButton
                kind="publish"
                label="Jetzt veröffentlichen"
                what="Startet den Datenlauf: Er rechnet den Export mit allen Textänderungen auf main neu, prüft ihn und lädt die Website hoch, wenn der Prüfbericht grün ist. Danach sind die Texte online."
                req={{ type: 'veroeffentlichen' }}
                session={session}
                lock={lock}
                onDone={refreshRuns}
              />
            </section>
            <Runs runs={runs} busy={runsBusy} onRefresh={refreshRuns} />
          </div>

          {data && (
            <>
              <div className="ki-tools" inert={overlay}>
                <label className="ki-field ki-search">
                  <span className="ki-sr">Suchen</span>
                  <input type="search" placeholder="Nummer oder Titel suchen" value={filter.q} onChange={(e) => update({ q: e.target.value })} />
                </label>
                {session0 === 'alle' && (
                  <label className="ki-field">
                    <span className="ki-sr">Session</span>
                    <select value={filter.sub} onChange={(e) => update({ sub: e.target.value })}>
                      <option value="">Alle Sessionen</option>
                      {sessions.map((s) => (
                        <option key={s} value={s}>
                          {data.sessions[s]}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="ki-field">
                  <span className="ki-sr">Grund</span>
                  <select value={f.why} onChange={(e) => update({ why: e.target.value })}>
                    <option value="">Jeder Grund</option>
                    {why.map(([w, n]) => (
                      <option key={w} value={w}>
                        {w} ({n})
                      </option>
                    ))}
                  </select>
                </label>
                <span className="ki-count" aria-live="polite">
                  {plural(list.length, 'Geschäft', 'Geschäfte')}
                </span>
              </div>

              <div className={`ki-grid${cur ? ' is-open' : ''}`}>
                <div className="ki-listcol" inert={overlay}>
                  <Table list={list.slice(0, shown)} all={session0 === 'alle'} data={data} curId={curId} draft={draft} onOpen={open} compact={!!cur} />
                  {list.length === 0 && <p className="ki-empty">Kein Geschäft passt zu diesem Filter.</p>}
                  {list.length > shown && (
                    <button type="button" className="ki-btn ki-more" onClick={() => setShown(shown + PAGE)}>
                      Weitere zeigen ({list.length - shown})
                    </button>
                  )}
                </div>
                {cur && (
                  <Detail
                    key={cur.id}
                    b={cur}
                    data={data}
                    kind={kind}
                    lang={lang}
                    setKind={setKind}
                    setLang={setLang}
                    draft={draft}
                    setDraft={setDraft}
                    picks={picks}
                    onPick={(k, sel) => onPick(cur, k, sel)}
                    submittedAt={submitted[String(cur.id)] ?? null}
                    session={session}
                    lock={lock}
                    dialog={narrow}
                    titleRef={titleRef}
                    onClose={() => open(null)}
                    onRun={refreshRuns}
                  />
                )}
              </div>
            </>
          )}
        </div>
      </main>

      <DraftBar
        size={size}
        draft={draft}
        byId={byId}
        open={showDraft}
        setOpen={setShowDraft}
        status={status}
        server={session?.mode === 'server'}
        onDiscard={() => {
          setDraft(() => ({}))
          setStatus(null)
        }}
        labels={data?.labels ?? {}}
        onRemove={(b, what) => setDraft((d) => (what.type === 'action' ? clearAction(d, b, what.kind) : clearEdit(d, b, what)))}
        onOpen={(b, k) => {
          setConfirmSave(false)
          open(b, k)
        }}
        onSave={onSave}
        loose={confirmSave ? loose : []}
        onKeep={() => setConfirmSave(false)}
      />
    </div>
  )
}

// --- Kopf: Stand der Freigabe ---------------------------------------------------------------------

function Progress({ counts: c, total }: { counts: Record<string, number>; total: number }) {
  const groups = GROUPS.filter((g) => g.always || c[g.key])
  const label = `Stand der Freigabe: ${groups.map((g) => `${g.label} ${c[g.key]} (${percent(c[g.key], total)} Prozent)`).join(', ')}`
  return (
    <div className="ki-prog">
      <h2 className="ki-prog-h">Stand der Freigabe</h2>
      <div className="ki-bar" role="img" aria-label={label}>
        {GROUPS.map((g) => (c[g.key] ? <i key={g.key} className={`ki-c-${g.key}`} style={{ flexGrow: c[g.key] }} /> : null))}
      </div>
      <ul className="ki-legend">
        {groups.map((g) => (
          <li key={g.key}>
            <i className={`ki-c-${g.key}`} aria-hidden="true" />
            {g.label} <b>{c[g.key]}</b> <small>{percent(c[g.key], total)}&#8239;%</small>
          </li>
        ))}
      </ul>
    </div>
  )
}

// --- Tabelle (am Handy Karten, darum ausdrückliche Rollen) ---------------------------------------

function Pill({ state }: { state: KindState }) {
  return <span className={`ki-pill ki-s-${state}`}>{STATE_LABEL[state] ?? state}</span>
}

function Table({ list, all, data, curId, draft, onOpen, compact }: { list: Business[]; all: boolean; data: KiData; curId: number | null; draft: Draft; onOpen: (b: Business) => void; compact: boolean }) {
  if (!list.length) return null
  return (
    <div className="ki-list">
      <table className={`ki-table${compact ? ' is-compact' : ''}`} role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">
              Geschäft
            </th>
            {KINDS.map((k) => (
              <th key={k} role="columnheader" scope="col">
                {KIND_LABEL[k]}
              </th>
            ))}
            <th role="columnheader" scope="col">
              Grund
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {list.map((b) => {
            const pending = draft[String(b.id)]
            const merged = b.state === 'ohne' || b.state === 'offen'
            return (
              <tr key={b.id} role="row" aria-current={curId === b.id ? 'true' : undefined} onClick={(e) => !(e.target as HTMLElement).closest('a,button') && onOpen(b)}>
                <td role="cell" data-l="Geschäft">
                  <button type="button" id={`ki-row-${b.id}`} className="ki-open" onClick={() => onOpen(b)}>
                    <span className="ki-num">{b.number ?? b.id}</span>
                    <span className="ki-ttl">{b.title}</span>
                  </button>
                  {all && <span className="ki-ttl">{[...b.sessions].sort((x, y) => y - x).map((s) => data.sessions[String(s)] ?? s).join(', ')}</span>}
                  {pending && <span className="ki-mark">im Entwurf</span>}
                </td>
                {merged ? (
                  <td role="cell" data-l="Texte" colSpan={3}>
                    <Pill state={b.kinds.teaser.state} />
                  </td>
                ) : (
                  KINDS.map((k) => (
                    <td key={k} role="cell" data-l={KIND_LABEL[k]}>
                      <Pill state={b.kinds[k].state} />
                    </td>
                  ))
                )}
                <td role="cell" data-l="Grund" className="ki-why">
                  {reasonLine(b)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

// --- Laufknöpfe -------------------------------------------------------------------------------------

function RunButton({
  kind,
  label,
  what,
  warn,
  req,
  session,
  lock,
  onDone,
  primary,
}: {
  kind: RunKind
  label: string
  what: string
  warn?: string
  req: RunRequest
  session: Session | null
  lock: RunLock
  onDone: () => void
  primary?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [st, setSt] = useState<Status>(null)
  const id = useId()
  // Nach dem Start gesperrt, bis alle Läufe dieser Art seit dem Start fertig sind (Liste «Letzte
  // Läufe») oder die Seite neu geladen ist: kein zweiter Lauf, keine doppelten Kosten
  const key = runKey(req)
  const since = lock.started[key] ?? null
  const done = since ? runFinished(lock.runs, runLabel(req), since) : false
  const locked = !!since && !done
  const start = async () => {
    setSt({ kind: 'busy', text: 'Wird gestartet …' })
    try {
      const res = await startRun(session, req)
      lock.onStarted(key, new Date().toISOString())
      setSt({ kind: 'ok', text: res.message })
      setOpen(false)
      onDone()
    } catch (e) {
      setSt({ kind: 'error', text: e instanceof Error ? e.message : String(e) })
    }
  }
  return (
    <div className="ki-run">
      <button
        type="button"
        className={`ki-btn${primary ? ' ki-primary' : ''}`}
        aria-expanded={open}
        aria-controls={id}
        disabled={locked}
        aria-describedby={since ? `${id}-lock` : undefined}
        onClick={() => (setOpen(!open), setSt(null))}
      >
        {label}
      </button>
      {since && (
        <p className="ki-small" id={`${id}-lock`}>
          {locked
            ? `Gestartet um ${stamp.format(new Date(since))}. Gesperrt, bis der Lauf unter «Letzte Läufe» fertig ist (dort «Aktualisieren») oder die Seite neu geladen wird, damit kein zweiter ${kind === 'publish' ? '' : 'bezahlter '}Lauf entsteht.`
            : `Der Lauf vom ${stamp.format(new Date(since))} ist fertig (Ergebnis unter «Letzte Läufe»). Den neuen Stand zeigt das Dashboard nach dem Website-Lauf; dann die Seite neu laden.`}
        </p>
      )}
      <div id={id} className="ki-confirm" hidden={!open || locked}>
        <p>{what}</p>
        {warn && (
          <p className="ki-warn">
            <strong>Achtung:</strong> {warn}
          </p>
        )}
        <p>
          <strong>Kosten:</strong> {RUN_COST[kind]}.
        </p>
        <div className="ki-row">
          <button type="button" className="ki-btn ki-primary" disabled={st?.kind === 'busy'} onClick={start}>
            Lauf starten
          </button>
          <button type="button" className="ki-btn" onClick={() => setOpen(false)}>
            Abbrechen
          </button>
        </div>
      </div>
      <p className={`ki-status${st ? ` is-${st.kind}` : ''}`} role="status">
        {st?.text}
      </p>
    </div>
  )
}

const RUN_STATE: Record<string, string> = { wartet: 'offen', läuft: 'offen', erfolgreich: 'freigegeben', fehlgeschlagen: 'gesperrt', abgebrochen: 'fehlt', übersprungen: 'fehlt' }

function Runs({ runs, busy, onRefresh }: { runs: RunsResponse | null; busy: boolean; onRefresh: () => void }) {
  return (
    <section className="ki-card" aria-labelledby="ki-runs-h" aria-busy={busy || undefined}>
      <div className="ki-card-top">
        <h2 id="ki-runs-h" className="ki-card-h">
          Letzte Läufe
        </h2>
        <button type="button" className="ki-btn ki-small" onClick={onRefresh} disabled={busy}>
          Aktualisieren
        </button>
      </div>
      {runs?.errors?.map((e) => (
        <p key={e} className="ki-status is-error">
          {e}
        </p>
      ))}
      {runs && !runs.runs.length && !runs.errors?.length && <p className="ki-text">{runs.local ? 'Lokal: keine Läufe. Gestartete Läufe erscheinen hier als Trockenlauf.' : 'Noch keine Läufe.'}</p>}
      {runs && runs.runs.length > 0 && (
        <ul className="ki-runs">
          {runs.runs.slice(0, 8).map((r, i) => (
            <li key={`${r.workflow}-${r.created}-${i}`}>
              <span className="ki-run-what">{r.label}</span>
              <span className={`ki-pill ki-s-${RUN_STATE[r.state] ?? 'fehlt'}`}>{r.state}</span>
              <span className="ki-run-when">{when(r.created)}</span>
              {r.url && (
                <a href={r.url} rel="noopener noreferrer" target="_blank">
                  auf GitHub<span className="ki-sr"> (neues Fenster)</span>
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

// --- Detail -----------------------------------------------------------------------------------------

const TEASER_REJECT = 'Ohne Kurztext erscheint nichts von diesem Geschäft auf der Website, auch nicht Zusammenfassung und einfache Sprache.'
const ruleList = (checks: readonly string[], labels: Record<string, string>) => checks.map((c) => `«${labels[c] || c}»`).join(' und ')
const EXPLAIN = {
  approve: (k: string, labels: Record<string, string>) =>
    `«${k}» gilt in den gewählten Sprachen als von Hand geprüft und erscheint trotz KI-Befund oder weicher Regel. Eine Sprache mit harter Regel lässt sich erst freigeben, wenn «harte Regel übersteuern» gesetzt ist; die genannten Regeln gelten dort dann als von Hand geprüft. ${ruleList(NO_OVERRIDE, labels)} lassen sich nie übersteuern. Ändert sich der Text später, verfallen Freigabe und Übersteuern für diese Sprache.`,
  reject: (kind: Kind) => `«${KIND_LABEL[kind]}» erscheint nie, und kein Modell schreibt die Textart später neu.${kind === 'teaser' ? ` ${TEASER_REJECT}` : ''}`,
  reset: (k: string) => `Die Freigabe oder Ablehnung von Hand für «${k}» fällt weg; es gilt wieder die automatische Prüfung.`,
  edit: 'Die Bearbeitung zählt als Prüfung: Die Textart gilt danach in dieser Sprache als von Hand freigegeben. Nach dem Speichern prüft der Workflow die Regeln neu; harte Befunde sperren weiter. Ein neuer harter Befund aus der Bearbeitung erscheint nach dem nächsten Website-Lauf; dann lässt er sich mit «harte Regel übersteuern» freigeben.',
  editName:
    'Ausnahme Namensregel: Erkennt sie in der Bearbeitung einen neuen Namen eines Ratsmitglieds, übernimmt der Workflow den ganzen Entwurf nicht, damit kein Name ins öffentliche Repo kommt. Irrt die Regel, gleich hier unter «… freigeben» bei dieser Sprache «Namensregel übersteuern» setzen. Ein voller Name lässt sich nie übersteuern.',
  // Sprache mit vollem Namen (kinds[K].fullName): kein «Namensregel übersteuern»
  editFullName:
    'In dieser Textart und Sprache nennt ein Satz oder Beleg ein Ratsmitglied mit vollem Namen (Vor- und Nachname); das lässt sich nie übersteuern. Jeden Satz mit dem Namen ohne ihn schreiben und nur Belege ohne Namen wählen, sonst bleibt die Sprache gesperrt. Nennt die Bearbeitung einen neuen Namen, übernimmt der Workflow den ganzen Entwurf nicht.',
}

// Harter Befund: «hart» und sperrend; in dieser Textart und Sprache von Hand übersteuert:
// «übersteuert», sperrt dort nicht (overriddenIn, pro Textart gerechnet)
function Chip({ f, over, labels }: { f: Finding; over: boolean; labels: Record<string, string> }) {
  const hard = f.level === 'fail' && f.hard && !over
  return (
    <li className={`ki-chip is-${f.level === 'fail' && !over ? 'fail' : 'warn'}${hard ? ' is-hard' : ''}${over ? ' is-overridden' : ''}`}>
      {hard && <span className="ki-hard">hart</span>}
      {over && <span className="ki-over">{labels.overridden || 'übersteuert'}</span>}
      <span className="ki-chip-name">{findingLabel(f, labels)}</span>
      {f.detail ? <span className="ki-chip-detail"> {f.detail}</span> : null}
      {f.source === 'ki' ? <span className="ki-chip-src"> · KI-Prüfung</span> : null}
      {f.lang && f.sentence == null ? <span className="ki-chip-src"> · {f.lang}</span> : null}
    </li>
  )
}

interface DetailProps {
  b: Business
  data: KiData
  kind: Kind
  lang: Lang
  setKind: (k: Kind) => void
  setLang: (l: Lang) => void
  draft: Draft
  setDraft: (fn: (d: Draft) => Draft) => void
  picks: Picks
  onPick: (k: Kind, sel: ApproveSelection | null) => void
  submittedAt: string | null
  session: Session | null
  lock: RunLock
  dialog: boolean
  titleRef: RefObject<HTMLHeadingElement | null>
  onClose: () => void
  onRun: () => void
}

function Detail({ b, data, kind, lang, setKind, setLang, draft, setDraft, picks, onPick, submittedAt, session, lock, dialog, titleRef, onClose, onRun }: DetailProps) {
  const k = b.kinds[kind]
  const label = KIND_LABEL[kind]
  const sessions = [...b.sessions].sort((x, y) => y - x).map((s) => data.sessions[String(s)] ?? String(s))
  // KI-Lauf für dieses Geschäft gestartet: Ändert er die Datei, lehnte der Workflow einen Entwurf
  // auf dem alten Stand ab; darum bis zum Neuladen nichts freigeben oder bearbeiten
  const runAt = lock.started[runKey(runRequest(b, 'write'))] ?? null
  const acting = canAct(b) && !submittedAt && !runAt
  const inDraft = !!draft[String(b.id)]
  const rk = intervention(b, kind)
  const hand = handLangs(b, kind)
  const stale = rk?.status === 'approved' ? (rk.languages ?? []).filter((l) => !hand.includes(l)) : []
  const on = rk?.date ? ` am ${when(rk.date)}` : ''
  let handNote = ''
  if (rk?.status === 'rejected') handNote = ` · von Hand abgelehnt${on}`
  else if (rk?.status === 'approved') {
    handNote = hand.length ? ` · von Hand freigegeben${on} (${langList(hand)})` : ` · Freigabe von Hand${on}`
    if (stale.length) {
      const named = stale.every((l) => fullNameIn(b, kind, l))
      handNote += ` · ohne Wirkung in ${langList(stale)} (${named ? 'voller Name' : 'Text seither geändert oder harte Regel'})`
    }
  }
  const kept = overrideText(k.overridden, data.labels)
  if (kept) handNote += ` · harte Regel übersteuert: ${kept}`
  const rw = rewriteOption(b, kind, data.labels)
  const regenKind = canRegenerateKind(b, kind)
  const pendingAction = draftAction(draft, b, kind)
  const whole = wholeFindings(b, kind, lang)
  const sents = shownSentences(draft, b, kind, lang)
  const prev = b.previous?.[kind]
  const labels = data.labels
  // Bearbeiteter Satz; gilt nur für die gewählte Textart und Sprache
  const [editingAt, setEditingAt] = useState<{ kind: Kind; lang: Lang; n: number } | null>(null)
  const editing = editingAt && editingAt.kind === kind && editingAt.lang === lang ? editingAt.n : null
  const setEditing = (n: number | null) => setEditingAt(n == null ? null : { kind, lang, n })

  return (
    <section
      id="ki-detail"
      className="ki-detail"
      aria-labelledby="ki-detail-h"
      role={dialog ? 'dialog' : undefined}
    >
      <div className="ki-detail-top">
        <h2 id="ki-detail-h" className="ki-detail-h" tabIndex={-1} ref={titleRef}>
          {b.number ?? b.id}
        </h2>
        <button type="button" className="ki-close" aria-label="Geschäft schliessen" onClick={onClose}>
          ×
        </button>
      </div>
      <p className="ki-detail-title">{b.title}</p>
      <p className="ki-links">
        {b.url && (
          <a href={b.url} rel="noopener noreferrer" target="_blank">
            parlament.ch<span className="ki-sr"> (neues Fenster)</span>
          </a>
        )}
        <a href={`/de/business/${b.id}/`} rel="noopener" target="_blank">
          Auf der Website<span className="ki-sr"> (neues Fenster)</span>
        </a>
        <span>{sessions.join(', ')}</span>
      </p>

      {runAt && !submittedAt && canAct(b) && (
        <p className="ki-note">
          KI-Lauf für dieses Geschäft gestartet um {stamp.format(new Date(runAt))}. Freigeben und Bearbeiten erst wieder nach dem nächsten Website-Lauf und Neuladen: Ändert der Lauf die
          Datei, lehnte der Workflow einen Entwurf auf dem alten Stand ab.
        </p>
      )}
      {submittedAt && (
        <p className="ki-note">
          Übermittelt um {submittedAt}. Das Dashboard zeigt den neuen Stand nach dem nächsten Website-Lauf; bis dahin hier nichts weiter ändern (sonst lehnt der Workflow ab, weil
          sich die Datei inzwischen geändert hat).
        </p>
      )}
      {b.error && (
        <p className="ki-note">
          {b.error}. Die Pipeline schreibt keinen Text, damit sie nichts dazuerfinden muss.
        </p>
      )}

      {b.state === 'offen' ? (
        <>
          <p className="ki-note">
            Noch kein KI-Text. Er kommt mit dem Rückstand{legislatureText(b) ? ` ${legislatureText(b)}` : ''}, Session für Session, oder einzeln über «Text schreiben lassen».
          </p>
          <RunButton
            kind="write"
            label="Text schreiben lassen"
            primary
            what="Startet einen KI-Lauf nur für dieses Geschäft. Die KI schreibt alle drei Textarten aus dem amtlichen Text, ein zweites Modell prüft sie. Was die Prüfungen erlauben, kommt direkt nach main."
            req={runRequest(b, 'write')}
            session={session}
            lock={lock}
            onDone={onRun}
          />
        </>
      ) : (
        <>
          {(b.state === 'quelle' || b.state === 'abgelehnt') && (
            <div className="ki-note">
              <p>
                {b.state === 'quelle'
                  ? 'Der amtliche Text hat sich geändert, nachdem hier von Hand eingegriffen wurde. Darum erscheint nichts, und kein Lauf schreibt das Geschäft von selbst neu.'
                  : 'Das ganze Geschäft ist abgelehnt: Es erscheint nichts, und kein Modell schreibt es von selbst neu.'}
              </p>
              {canRegenerate(b) && !submittedAt && (
                <RunButton
                  kind="regenerate"
                  label="Von Grund auf neu schreiben lassen"
                  what="Schreibt dieses Geschäft von Grund auf neu, aus dem heutigen amtlichen Text. Alle Eingriffe von Hand (Freigaben, Ablehnungen, Bearbeitungen) fallen weg, der Verlauf bleibt; danach prüft das zweite Modell."
                  req={runRequest(b, 'regenerate')}
                  session={session}
                  lock={lock}
                  onDone={onRun}
                />
              )}
            </div>
          )}

          <div className="ki-tabs" role="group" aria-label="Textart">
            {KINDS.map((x) => (
              <button key={x} type="button" aria-pressed={x === kind} onClick={() => setKind(x)}>
                <span className={`ki-dot ki-s-${b.kinds[x].state}`} aria-hidden="true" />
                {KIND_LABEL[x]}
                <span className="ki-sr">: {STATE_LABEL[b.kinds[x].state]}</span>
                {(draftAction(draft, b, x) || draftEdits(draft, b, x).length > 0) && <span className="ki-mark">Entwurf</span>}
              </button>
            ))}
          </div>
          <div className="ki-tabs" role="group" aria-label="Sprache">
            {LANGS.map((l) => (
              <button key={l} type="button" aria-pressed={l === lang} onClick={() => setLang(l)}>
                <span className={`ki-dot ki-s-${k.langs[l]}`} aria-hidden="true" />
                {l}
                <span className="ki-sr">: {STATE_LABEL[k.langs[l]]}</span>
              </button>
            ))}
          </div>

          <div className="ki-state">
            <Pill state={k.state} />
            {k.why.length > 0 && <span className="ki-why">{k.why.join(' · ')}</span>}
            {k.online === true && <span className="ki-online">auf der Website</span>}
            {k.online === false && (k.state === 'freigegeben' || k.state === 'hand') && <span className="ki-online">noch nicht auf der Website</span>}
          </div>
          <p className="ki-small">
            In {lang}: {STATE_LABEL[k.langs[lang]]}
            {fullNameIn(b, kind, lang) ? ` · ${FULL_NAME}` : ''}
            {handNote}
            {rk?.edited?.length ? ` · bearbeitet (${langList(rk.edited)})` : ''}
          </p>

          {whole.length > 0 && (
            <ul className="ki-chips" aria-label="Befunde ohne Satz">
              {whole.map((x, i) => (
                <Chip key={i} f={x} over={overriddenIn(b, x, kind, lang)} labels={labels} />
              ))}
            </ul>
          )}

          {sents.length ? (
            <ol className="ki-sents" aria-label={`${label}, ${lang}`}>
              {sents.map((s) => {
                const own = sentenceFindings(b, kind, lang, s.n)
                const facts = s.facts.map((id) => [id, b.facts[id]] as const)
                return (
                  <li key={s.n} className={`ki-sent${s.edited ? ' is-edited' : ''}${s.deleted ? ' is-deleted' : ''}`}>
                    <span className="ki-n" aria-hidden="true">
                      {s.n}
                    </span>
                    <div className="ki-sent-body">
                      {editing === s.n ? (
                        <EditForm
                          b={b}
                          kind={kind}
                          lang={lang}
                          n={s.n}
                          text={s.text}
                          facts={s.facts}
                          nameRule={!data.hard.length || data.hard.includes(NAME_CHECK)}
                          fullName={fullNameIn(b, kind, lang)}
                          onDone={(e) => {
                            if (e) setDraft((d) => setEditKeeping(d, b, e, picks[pickKey(b, kind)] ?? null, labels, data.hard))
                            setEditing(null)
                          }}
                        />
                      ) : (
                        <>
                          <p className="ki-sent-text">
                            {s.deleted && <span className="ki-mark">wird gelöscht</span>}
                            {s.edited && <span className="ki-mark">bearbeitet</span>}
                            {s.deleted ? <del lang={lang}>{s.text}</del> : <span lang={lang}>{s.text}</span>}
                          </p>
                          {s.edited && (
                            <p className="ki-small">
                              Vorher:{' '}
                              <span className="ki-before" lang={lang}>
                                {s.original.text}
                              </span>
                            </p>
                          )}
                          {own.length > 0 && (
                            <ul className="ki-chips" aria-label={`Befunde zu Satz ${s.n}`}>
                              {own.map((x, i) => (
                                <Chip key={i} f={x} over={overriddenIn(b, x, kind, lang)} labels={labels} />
                              ))}
                            </ul>
                          )}
                          {facts.length > 0 && (
                            <details className="ki-facts">
                              <summary>{plural(facts.length, 'Beleg', 'Belege')}</summary>
                              {facts.map(([id, fact]) => (
                                <blockquote key={id} lang={quoteLang(fact)}>
                                  {fact?.quote ?? 'Beleg fehlt in der Liste'}
                                  <small>
                                    {id}
                                    {fact?.field ? ` · ${fact.field}` : ''}
                                    {fact?.lang ? ` · ${fact.lang}` : ''}
                                  </small>
                                </blockquote>
                              ))}
                            </details>
                          )}
                          {acting && rk?.status !== 'rejected' && pendingAction?.action !== 'reject' && (
                            <div className="ki-row">
                              <button type="button" className="ki-btn ki-small" onClick={() => setEditing(s.n)}>
                                Bearbeiten<span className="ki-sr"> (Satz {s.n})</span>
                              </button>
                              {(s.edited || s.deleted) && (
                                <button type="button" className="ki-btn ki-small" onClick={() => setDraft((d) => clearEdit(d, b, { kind, lang, sentence: s.n }))}>
                                  Bearbeitung verwerfen<span className="ki-sr"> (Satz {s.n})</span>
                                </button>
                              )}
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  </li>
                )
              })}
            </ol>
          ) : (
            <p className="ki-small">Kein Text in dieser Sprache.</p>
          )}

          {acting && (
            <Actions
              key={kind}
              b={b}
              kind={kind}
              label={label}
              draft={draft}
              setDraft={setDraft}
              pick={picks[pickKey(b, kind)] ?? null}
              onPick={(sel) => onPick(kind, sel)}
              labels={labels}
              hardList={data.hard}
              rk={rk}
            />
          )}
          {acting && rk?.status === 'rejected' && (
            <p className="ki-small">Abgelehnt: Zum Bearbeiten zuerst «Eingriff aufheben» speichern. Neu schreiben lässt sich eine abgelehnte Textart nur mit dem ganzen Geschäft.</p>
          )}
          {!submittedAt && (rw?.allowed || regenKind) && inDraft && (
            <p className="ki-small">
              Laufknöpfe erst, wenn der Entwurf dieses Geschäfts gespeichert oder verworfen ist: Ein Lauf ändert die Datei, danach lehnte der Workflow den Entwurf ab.
            </p>
          )}
          {!submittedAt && rw?.allowed && !inDraft && (
            <RunButton
              kind="rewrite"
              label="Neu schreiben lassen"
              what={`Nur dieses Geschäft geht an die KI, und nur «${label}» wird neu geschrieben, mit den Befunden als Hinweis (zuerst deutsch, dann neu übersetzt). Freigegebene Textarten bleiben, wie sie sind. Übernommen wird der neue Text nur, wenn danach mehr freigegeben ist.`}
              req={runRequest(b, 'rewrite', [kind])}
              session={session}
              lock={lock}
              onDone={onRun}
            />
          )}
          {!submittedAt && regenKind && !inDraft && (
            <RunButton
              kind="regenerate"
              label="Von Grund auf neu schreiben lassen"
              what={`«${label}» ist von Hand abgelehnt; darum schreibt kein Lauf sie von selbst neu. Dieser Lauf schreibt das ganze Geschäft von Grund auf neu, aus dem heutigen amtlichen Text: Belegliste, alle Textarten, Übersetzung, danach prüft das zweite Modell.`}
              warn="Neu geschrieben wird das ganze Geschäft, nicht nur diese Textart. Alle Freigaben und Ablehnungen von Hand in diesem Geschäft fallen weg, auch die der anderen Textarten, und ebenso alle Bearbeitungen. Der Verlauf bleibt."
              req={runRequest(b, 'regenerate')}
              session={session}
              lock={lock}
              onDone={onRun}
            />
          )}
          {!submittedAt && rw && !rw.allowed && <p className="ki-small">«Neu schreiben lassen» geht hier nicht: {rw.reason}</p>}

          {prev && prev.length > 0 && (
            <>
              <h3 className="ki-h3">Wortlaut vor dem Neuschreiben (de)</h3>
              <ol className="ki-sents is-prev">
                {prev.map((s, i) => (
                  <li key={i} className="ki-sent">
                    <span className="ki-n" aria-hidden="true">
                      {i + 1}
                    </span>
                    <p className="ki-sent-text">{s.text}</p>
                  </li>
                ))}
              </ol>
            </>
          )}
        </>
      )}

      {b.history.length > 0 && (
        <>
          <h3 className="ki-h3">Verlauf</h3>
          <ul className="ki-hist">
            {b.history.map((h, i) => (
              <li key={i}>
                <b>{h.what}</b>
                {h.date ? ` · ${when(h.date)}` : ''}
                {h.detail ? ` · ${h.detail}` : ''}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Actions({
  b,
  kind,
  label,
  draft,
  setDraft,
  pick,
  onPick,
  labels,
  hardList,
  rk,
}: {
  b: Business
  kind: Kind
  label: string
  draft: Draft
  setDraft: DetailProps['setDraft']
  pick: ApproveSelection | null
  onPick: (sel: ApproveSelection | null) => void
  labels: Record<string, string>
  hardList: string[]
  rk: ReturnType<typeof intervention>
}) {
  const opts = approveOptions(draft, b, kind, labels, hardList)
  const pending = draftAction(draft, b, kind)
  const pendingApprove = pending?.action === 'approve' ? pending : null
  // Häkchen der Sprachen ohne Bearbeitung und ihr «harte Regel übersteuern»: geändert im Zustand
  // des Dashboards (pick, bleibt beim Wechsel der Textart), sonst aus der Freigabe im Entwurf bzw.
  // vorgewählt (nur Sprachen ohne gültige Freigabe und ohne harten Befund; Übersteuern nie). Erst
  // «Freigeben» legt sie in den Entwurf. Bei einer bearbeiteten Sprache schreiben beide Häkchen
  // zum Übersteuern direkt in den Entwurf (setEditOverride). Übersteuern und Sprache hängen
  // zusammen (toggleLang, toggleOverride).
  const sel = pick ?? approveSelection(opts, pendingApprove)
  const chosen = approveChoice(opts, sel, hardList, pending)
  const own = ownChoice(opts, chosen)
  const loose = unapplied(opts, sel, pending, hardList)
  // Ohne Satz in jeder Sprache gibt es nichts freizugeben (Zustand «fehlt»)
  const hasText = LANGS.some((l) => sentencesOf(b, kind, l).length > 0)
  const offered = LANGS.filter((l) => canOverride(opts[l]))
  const nameHere = offered.some((l) => opts[l].checks.includes(NAME_CHECK))
  const looseFinding = offered.some((l) => opts[l].hard.some((f) => f.kind == null && !NO_OVERRIDE.includes(f.check)))
  const stacked = LANGS.some((l) => canOverride(opts[l]) || opts[l].nameOverride)
  const blocked = blockedHint(opts, labels)
  const named = fullNameHint(opts)
  const ruleNames = (checks: string[]) => checks.map((c) => labels[c] || c).join(', ')
  const editOver = (l: Lang) => draftOverride(draft, b, kind, l)
  const id = useId()

  return (
    <div className="ki-actions">
      {pending && (
        <p className="ki-pending">
          Im Entwurf: {label} {ACTION_LABEL[pending.action]}
          {pendingApprove ? ` (${langList(pendingApprove.languages)})` : ''}
          {pendingApprove?.override ? ` · harte Regel übersteuert: ${overrideText(pendingApprove.override, labels)}` : ''}{' '}
          <button
            type="button"
            className="ki-btn ki-small"
            onClick={() => {
              setDraft((d) => clearAction(d, b, kind))
              onPick(null)
            }}
          >
            Rückgängig
          </button>
          {pending.action === 'reject' && kind === 'teaser' && <span className="ki-small ki-warn ki-block">{TEASER_REJECT}</span>}
        </p>
      )}
      {hasText && pending?.action !== 'reject' && pending?.action !== 'reset' && (
        <fieldset className="ki-approve">
          <legend>{label} freigeben</legend>
          <div className={`ki-checks${stacked ? ' is-stacked' : ''}`}>
            {LANGS.map((l) => {
              const o = opts[l]
              // Übersteuert: bei einer bearbeiteten Sprache, was im Entwurf steht, sonst das Häkchen
              const rules = o.viaEdit ? editOver(l) : sel.over.includes(l) && canOverride(o) ? o.checks : []
              const ticked = o.viaEdit ? o.checks.some((c) => rules.includes(c)) : sel.over.includes(l)
              const free = selectable(o, ticked)
              // Mit hartem Befund wartet die Sprache auf «harte Regel übersteuern»: dann fokussierbar
              // bleiben (aria-disabled), damit der Fokus beim Abwählen nicht verloren geht
              const waits = o.needsOverride && !free
              const kept = o.approved && !o.viaEdit ? (b.kinds[kind].overridden[l] ?? []) : []
              const state = o.viaEdit
                ? 'durch Bearbeitung'
                : o.reason
                  ? o.reason
                  : o.approved
                    ? `schon von Hand freigegeben${kept.length ? `, übersteuert: ${ruleNames(kept)}` : ''}`
                    : null
              const desc = [state, langNote(o, rules, labels)].filter(Boolean).join(' · ')
              return (
                <div key={l} className="ki-lang">
                  <label className={free || o.viaEdit || o.approved ? '' : 'is-off'}>
                    <input
                      type="checkbox"
                      checked={o.allowed && (o.viaEdit || o.approved || (free && sel.langs.includes(l)))}
                      disabled={!free && !waits}
                      aria-disabled={waits || undefined}
                      aria-describedby={desc ? `${id}-${l}` : undefined}
                      onChange={(e) => onPick(toggleLang(opts, sel, l, e.target.checked))}
                    />
                    {l}
                    {desc && <small id={`${id}-${l}`}>{desc}</small>}
                  </label>
                  {canOverride(o) && (
                    <label className="ki-override">
                      <input
                        type="checkbox"
                        checked={ticked}
                        aria-describedby={`${id}-${l}-o`}
                        onChange={(e) =>
                          o.viaEdit ? setDraft((d) => setEditOverride(d, b, kind, l, o.checks, e.target.checked, hardList)) : onPick(toggleOverride(opts, sel, l, e.target.checked))
                        }
                      />
                      harte Regel übersteuern<span className="ki-sr"> ({l})</span>
                      <small id={`${id}-${l}-o`}>
                        gilt für: {ruleNames(o.checks)}
                        {o.viaEdit ? '; steht sofort im Entwurf' : o.needsOverride ? `; setzt auch das Häkchen ${l}` : ''}
                      </small>
                    </label>
                  )}
                  {o.nameOverride && (
                    <label className="ki-override">
                      <input
                        type="checkbox"
                        checked={rules.includes(NAME_CHECK)}
                        aria-describedby={`${id}-${l}-n`}
                        onChange={(e) => setDraft((d) => setEditOverride(d, b, kind, l, [NAME_CHECK], e.target.checked, hardList))}
                      />
                      Namensregel übersteuern<span className="ki-sr"> ({l})</span>
                      <small id={`${id}-${l}-n`}>Nur bei Fehlalarm, etwa wenn ein Nachname auch ein gewöhnliches Wort ist. Ein voller Name lässt sich nie übersteuern. Steht sofort im Entwurf.</small>
                    </label>
                  )}
                </div>
              )
            })}
          </div>
          {offered.length > 0 && (
            <p className="ki-small">
              Übersteuern nur, wenn die Regel hier irrt
              {nameHere ? ', etwa bei einem gewöhnlichen Wort, das wie der Name eines Ratsmitglieds lautet; ein voller Name lässt sich nie übersteuern' : ''}. Sonst den Satz bearbeiten oder, wo
              angeboten, neu schreiben lassen.
              {looseFinding ? ' Ein harter Befund ohne Textart (etwa in einem Beleg) gilt erst als übersteuert, wenn die Textart in allen Sprachen von Hand freigegeben ist und ihn in jeder übersteuert.' : ''}
            </p>
          )}
          {LANGS.some((l) => opts[l].nameOverride) && (
            <p className="ki-small">
              «Namensregel übersteuern» bei einer bearbeiteten Sprache: Erkennt die Regel in der Bearbeitung einen neuen Namen eines Ratsmitglieds, übernimmt der Workflow den Entwurf nur so. Das
              hilft nur bei Fehlalarmen der Nachnamen (gleichlautende Wörter), nie bei einem vollen Namen.
            </p>
          )}
          {blocked && <p className="ki-small ki-warn">{blocked}</p>}
          {named && <p className="ki-small ki-warn">{named}</p>}
          <p className="ki-small ki-choice" role="status">
            {choiceText(own, labels, opts)}
            {loose ? ' Noch nicht übernommen.' : ''}
          </p>
          <button
            type="button"
            className="ki-btn ki-primary"
            disabled={!own.languages.length && sameChoice(chosen, choiceOf(pending))}
            onClick={() => {
              setDraft((d) => setAction(d, b, { kind, action: 'approve', languages: chosen.languages, override: chosen.override }))
              onPick(null)
            }}
          >
            {ownPending(opts, pending).length ? 'Freigabe ändern' : 'Freigeben'}
          </button>
          <p className="ki-small">{EXPLAIN.approve(label, labels)}</p>
        </fieldset>
      )}
      <div className="ki-row">
        {rk?.status !== 'rejected' && pending?.action !== 'reject' && (
          <button
            type="button"
            className="ki-btn"
            onClick={() => {
              setDraft((d) => setAction(d, b, { kind, action: 'reject' }))
              onPick(null)
            }}
          >
            Ablehnen
          </button>
        )}
        {rk && pending?.action !== 'reset' && (
          <button
            type="button"
            className="ki-btn"
            onClick={() => {
              setDraft((d) => setAction(d, b, { kind, action: 'reset' }))
              onPick(null)
            }}
          >
            Eingriff aufheben
          </button>
        )}
      </div>
      <p className="ki-small">
        {[rk?.status !== 'rejected' && pending?.action !== 'reject' ? EXPLAIN.reject(kind) : '', rk && pending?.action !== 'reset' ? EXPLAIN.reset(label) : ''].filter(Boolean).join(' ')}
      </p>
    </div>
  )
}

function EditForm({
  b,
  kind,
  lang,
  n,
  text,
  facts,
  nameRule,
  fullName,
  onDone,
}: {
  b: Business
  kind: Kind
  lang: Lang
  n: number
  text: string
  facts: string[]
  nameRule: boolean
  fullName: boolean
  onDone: (e: Parameters<typeof setEdit>[2] | null) => void
}) {
  const [value, setValue] = useState(text)
  const [chosen, setChosen] = useState<string[]>(facts)
  const area = useRef<HTMLTextAreaElement>(null)
  const id = useId()
  useEffect(() => area.current?.focus(), [])
  // Belegliste des Geschäfts; Ids, die der Satz nennt, aber die Liste nicht kennt, zum Abwählen dazu
  const all: [string, { quote?: string; statement?: string; field?: string | null; lang?: string | null }][] = [
    ...Object.entries(b.facts),
    ...facts.filter((x) => !(x in b.facts)).map((x) => [x, { quote: 'Beleg fehlt in der Belegliste' }] as [string, { quote: string }]),
  ]
  const clean = value.replace(/\s+/g, ' ').trim()
  return (
    <div className="ki-edit" onKeyDown={(e) => e.key === 'Escape' && (e.preventDefault(), onDone(null))}>
      <label className="ki-edit-label" htmlFor={`${id}-t`}>
        Satz {n} ({lang})
      </label>
      <textarea id={`${id}-t`} ref={area} lang={lang} value={value} rows={3} onChange={(e) => setValue(e.target.value.replace(/\n/g, ' '))} aria-describedby={`${id}-len`} />
      <p className="ki-small" id={`${id}-len`}>
        {[...clean].length} Zeichen
      </p>
      <fieldset className="ki-factpick">
        <legend>Belege aus der Belegliste</legend>
        {all.length ? (
          all.map(([fid, fact]) => (
            <label key={fid}>
              <input type="checkbox" checked={chosen.includes(fid)} onChange={(e) => setChosen((x) => (e.target.checked ? [...x, fid] : x.filter((y) => y !== fid)))} />
              <span>
                <b>{fid}</b> <span lang={quoteLang(fact)}>{fact.quote ?? fact.statement ?? ''}</span>
                {fact.field ? <small> · {fact.field}</small> : null}
              </span>
            </label>
          ))
        ) : (
          <p className="ki-small">Keine Belege in der Liste.</p>
        )}
      </fieldset>
      {!chosen.length && (
        <p className="ki-small ki-warn">Ohne Beleg sperrt die harte Regel «Satz ohne Beleg». Ist der Befund neu, erscheint er nach dem nächsten Website-Lauf und lässt sich dann mit «harte Regel übersteuern» freigeben.</p>
      )}
      <p className="ki-small">
        {EXPLAIN.edit}
        {nameRule && !fullName ? ` ${EXPLAIN.editName}` : ''}
      </p>
      {fullName && <p className="ki-small ki-warn">{EXPLAIN.editFullName}</p>}
      <div className="ki-row">
        <button
          type="button"
          className="ki-btn ki-primary"
          disabled={!clean}
          onClick={() => onDone({ kind, lang, sentence: n, text: clean, facts: all.map(([x]) => x).filter((x) => chosen.includes(x)) })}
        >
          In den Entwurf
        </button>
        <button type="button" className="ki-btn" onClick={() => onDone(null)}>
          Abbrechen
        </button>
        <button type="button" className="ki-btn ki-danger" onClick={() => onDone({ kind, lang, sentence: n, delete: true })}>
          Satz löschen
        </button>
      </div>
    </div>
  )
}

// --- Entwurf ------------------------------------------------------------------------------------------

type DraftItem = { type: 'action'; kind: Kind } | { type: 'edit'; kind: Kind; lang: Lang; sentence: number }

function DraftBar({
  size,
  draft,
  byId,
  open,
  setOpen,
  status,
  server,
  labels,
  onDiscard,
  onRemove,
  onOpen,
  onSave,
  loose,
  onKeep,
}: {
  size: { businesses: number; changes: number }
  draft: Draft
  byId: (id: string) => Business | null
  open: boolean
  setOpen: (o: boolean) => void
  status: Status
  server: boolean
  labels: Record<string, string>
  onDiscard: () => void
  onRemove: (b: Business, what: DraftItem) => void
  onOpen: (b: Business, kind?: Kind) => void
  onSave: (force?: boolean) => void
  loose: { b: Business; kind: Kind }[] // nach «Speichern»: Häkchen, die nicht übernommen sind
  onKeep: () => void
}) {
  // Höhe der Leiste als --ki-draft-h: scroll-padding (Fokus nie verdeckt, WCAG 2.4.11) und Abstand
  const ref = useRef<HTMLElement>(null)
  const warnRef = useRef<HTMLDivElement>(null)
  const saveRef = useRef<HTMLButtonElement>(null)
  const warn = loose.length > 0 && size.changes > 0
  // Warnung beim Speichern: Fokus auf die Warnung, nach «Abbrechen» zurück auf «Speichern»
  useEffect(() => {
    if (warn) warnRef.current?.focus()
  }, [warn])
  const keep = () => {
    onKeep()
    requestAnimationFrame(() => saveRef.current?.focus())
  }
  const shown = size.changes > 0 || !!status
  useEffect(() => {
    const el = ref.current
    const root = document.documentElement
    if (!el) return
    const set = () => root.style.setProperty('--ki-draft-h', `${Math.ceil(el.getBoundingClientRect().height)}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => {
      ro.disconnect()
      root.style.removeProperty('--ki-draft-h')
    }
  }, [shown])
  if (!shown) return null
  return (
    <section className="ki-draft" aria-label="Entwurf" ref={ref}>
      <div className="ki-wrap">
        {open && size.changes > 0 && (
          <ul className="ki-draft-list" id="ki-draft-list">
            {Object.entries(draft).map(([id, d]) => {
              const b = byId(id)
              if (!b) return null
              return (
                <li key={id}>
                  <button type="button" className="ki-linkbtn" onClick={() => onOpen(b)}>
                    {b.number ?? id}
                  </button>
                  <ul>
                    {d.actions.map((a) => (
                      <li key={a.kind}>
                        {KIND_LABEL[a.kind]}: {ACTION_LABEL[a.action]}
                        {a.action === 'approve' ? ` (${langList(a.languages)})` : ''}
                        {a.action === 'approve' && a.override ? ` · harte Regel übersteuert: ${overrideText(a.override, labels)}` : ''}{' '}
                        <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'action', kind: a.kind })}>
                          Entfernen
                        </button>
                      </li>
                    ))}
                    {d.edits.map((e) => (
                      <li key={`${e.kind}-${e.lang}-${e.sentence}`}>
                        {KIND_LABEL[e.kind]} {e.lang}, Satz {e.sentence}: {'delete' in e ? 'löschen' : 'bearbeitet'}{' '}
                        <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'edit', kind: e.kind, lang: e.lang, sentence: e.sentence })}>
                          Entfernen
                        </button>
                      </li>
                    ))}
                  </ul>
                </li>
              )
            })}
          </ul>
        )}
        {warn && (
          <div
            className="ki-draft-warn"
            ref={warnRef}
            tabIndex={-1}
            aria-labelledby="ki-draft-warn-h"
            onKeyDown={(e) => {
              if (e.key !== 'Escape') return
              e.preventDefault()
              keep()
            }}
          >
            <p id="ki-draft-warn-h">
              <strong>Nicht übernommen:</strong> Hier sind Häkchen geändert, aber nicht mit «Freigeben» in den Entwurf gelegt. «Speichern» schickt sie nicht mit.
            </p>
            <ul>
              {loose.map(({ b, kind }) => (
                <li key={`${b.id}:${kind}`}>
                  <button type="button" className="ki-linkbtn" onClick={() => onOpen(b, kind)}>
                    {b.number ?? b.id} · {KIND_LABEL[kind]}
                  </button>
                </li>
              ))}
            </ul>
            <div className="ki-row">
              <button type="button" className="ki-btn" onClick={() => onSave(true)}>
                Trotzdem speichern
              </button>
              <button type="button" className="ki-btn" onClick={keep}>
                Abbrechen
              </button>
            </div>
          </div>
        )}
        <div className="ki-draft-row">
          <p className={`ki-status${status ? ` is-${status.kind}` : ''}`} role="status">
            {status?.text}
          </p>
          {size.changes > 0 && (
            <>
              <span className="ki-draft-count">
                Entwurf: {plural(size.changes, 'Änderung', 'Änderungen')} in {plural(size.businesses, 'Geschäft', 'Geschäften')}
              </span>
              <button type="button" className="ki-btn ki-small" aria-expanded={open} aria-controls="ki-draft-list" onClick={() => setOpen(!open)}>
                {open ? 'Liste schliessen' : 'Ansehen'}
              </button>
              <button type="button" className="ki-btn" onClick={onDiscard}>
                Verwerfen
              </button>
              <button type="button" className="ki-btn ki-primary" ref={saveRef} disabled={status?.kind === 'busy'} onClick={() => onSave()}>
                {server ? 'Speichern' : 'Speichern (Trockenlauf)'}
              </button>
            </>
          )}
        </div>
      </div>
    </section>
  )
}
