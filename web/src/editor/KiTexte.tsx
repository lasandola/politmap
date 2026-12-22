import { type ReactNode, type RefObject, useCallback, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { type RunsResponse, type Session, type SourceResult, forgetKiDetails, loadKiDetails, loadKiTexte, loadRuns, loadSource, publishBusinesses, startRun } from './api'
import { businessesDraft } from './draft'
import { type LeftWhy, type SentDraft, type SentState, MAX_SENT, SENT_PREFIX, mergeRuns, recall, sentState, sentStore, surplus } from './sentStore'
import {
  type ApproveOption,
  type BizDraft,
  type Business,
  type Draft,
  type Filter,
  type Finding,
  type KiData,
  type Kind,
  type KindState,
  type Lang,
  type Mark,
  type OpenEdit,
  type RunInfo,
  type RunKind,
  type RunRequest,
  type ShownSentence,
  type UndoStep,
  ACTION_LABEL,
  ADD_SENTENCE,
  GROUPS,
  KINDS,
  KIND_LABEL,
  LANGS,
  MAX_NEW_FACTS,
  MAX_TRANSLATE,
  NO_OVERRIDE,
  RUN_COST,
  STATE_LABEL,
  TRANSLATE_DRAFT,
  TRANSLATE_HINT,
  TRANSLATE_LABEL,
  TRANSLATE_SHORT,
  WAITING_LABEL,
  adoptRun,
  addedEdits,
  waitsForTeaser,
  whyBesidesTeaser,
  allDeleted,
  approveAll,
  approveAllLangs,
  approveOptions,
  blockedHint,
  canAct,
  canOverride,
  canRegenerate,
  canRegenerateKind,
  canWrite,
  cleanQuote,
  clearAction,
  clearEdit,
  clearKind,
  counts,
  draftAction,
  draftEdits,
  draftFacts,
  draftOverride,
  draftSize,
  dropFromUndo,
  factOf,
  fieldIn,
  fieldLabel,
  filterList,
  findQuote,
  findingLabel,
  handLangs,
  handValid,
  inSession,
  intervention,
  isMarkKey,
  keptSentences,
  kindDraftText,
  kindMode,
  kindsRejected,
  langDraft,
  langNote,
  langOn,
  langOverridden,
  legislatureText,
  looseEdits,
  markRefs,
  matchFact,
  MISMATCH,
  mergeDetails,
  missingDetails,
  newestSession,
  nextSentence,
  normalize,
  normalizeQuote,
  openKey,
  overrideText,
  overriddenIn,
  percent,
  quoteProblem,
  reasonOptions,
  rejectWhole,
  resetWhole,
  resetWholeInDraft,
  retranslateLabel,
  retranslateLangs,
  rewriteOption,
  runFinished,
  runKey,
  runLabel,
  runRequest,
  sameDraft,
  scopeOf,
  scopeOptions,
  sentenceFindings,
  sentencesOf,
  sessionIds,
  setAction,
  setEdit,
  setEditOverride,
  setLang,
  setTranslate,
  shownSentences,
  sourceFields,
  translateCount,
  translateKeeps,
  translateOffered,
  translateOn,
  undoResetWhole,
  undoWhole,
  wholeInDraft,
} from './kiModel'
import type { View } from './view'
import { RedNav } from './RedNav'

// Ansicht «KI-Texte» im Editor (/redaktion/de/ki-texte/, docs/inhalte.md). Bedienung nach dem
// Entwurf vom 16.12.2026: eine Scrollfläche für die Arbeit, links die Liste als schmale Leiste,
// rechts das Geschäft mit drei Karten (Kurztext, Zusammenfassung, Einfache Sprache), darin de, fr
// und it nebeneinander. Schalter pro Sprache, «Alle freigeben» und «Ablehnen» wirken sofort im
// Entwurf; jede Aktion meldet sich mit «Rückgängig», die Leiste unten zeigt den Entwurf und nach
// dem Speichern den Fortschritt. Laufknöpfe zeigen vor dem Start, was passiert und was es kostet.

const PAGE = 60
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/
const stamp = new Intl.DateTimeFormat('de-CH', { timeZone: 'Europe/Zurich', day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const clock = new Intl.DateTimeFormat('de-CH', { timeZone: 'Europe/Zurich', hour: '2-digit', minute: '2-digit' })
const MIN = 60_000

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
const KIND_SHORT: Record<Kind, string> = { teaser: 'K', summary: 'Z', summaryEasy: 'E' }
const KIND_GEN: Record<Kind, string> = { teaser: 'des Kurztexts', summary: 'der Zusammenfassung', summaryEasy: 'der Einfachen Sprache' }
const ALL_KINDS = 'Kurztext, Zusammenfassung, Einfache Sprache'
const TEASER_REJECT = 'Ohne Kurztext erscheint nichts von diesem Geschäft auf der Website, auch nicht Zusammenfassung und Einfache Sprache.'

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

// Fokus nach dem nächsten Zeichnen (der Knopf kann neu entstehen oder wegfallen)
function focusLater(...ids: string[]) {
  requestAnimationFrame(() => {
    for (const id of ids) {
      const el = document.getElementById(id)
      if (el) {
        el.focus()
        return
      }
    }
  })
}

// Daten einmal pro Seitenaufruf laden, auch über einen Wechsel zu den Seitentexten hinweg; ebenso
// die Wahl «Kürzel mit einer Taste» (nur im Speicher, nichts im Browser abgelegt)
let cache: KiData | null = null
let shortcutsOn = true

type Status = { kind: 'ok' | 'error' | 'busy'; text: string } | null

// Gespeicherter Entwurf: Zeit (ISO), Geschäfte, Anzahl Änderungen, Meldung des Zugangs; loaded:
// Stand der Daten, der danach geladen wurde
export interface Sent {
  at: string
  ids: string[]
  changes: number
  local: boolean
  message: string
  loaded: string | null
  translate: string[] // Nummern der Geschäfte mit «fr und it danach neu übersetzen»
  run: number | null // Lauf «Inhalte» dieses Entwurfs
  key: string | null // aufbewahrter Entwurf (sentStore.ts), lokal keiner
}

// Gespeichert mit «fr und it danach neu übersetzen»: Zeit (ISO), Textarten, Trockenlauf. Das
// Geschäft bleibt bis zum Neuladen der Seite gesperrt wie nach einem KI-Lauf: Die Übersetzung
// ändert die Datei, ein Entwurf auf dem Stand dazwischen schlüge fehl.
export interface Translating {
  at: string
  kinds: Kind[]
  local: boolean
}

export interface KiTexteProps {
  session: Session | null
  draft: Draft
  setDraft: (fn: (d: Draft) => Draft) => void
  undo: UndoStep[]
  setUndo: (fn: (u: UndoStep[]) => UndoStep[]) => void
  submitted: Record<string, string>
  setSubmitted: (fn: (s: Record<string, string>) => Record<string, string>) => void
  sent: Sent | null
  setSent: (fn: (s: Sent | null) => Sent | null) => void
  started: Record<string, string>
  setStarted: (fn: (s: Record<string, string>) => Record<string, string>) => void
  translating: Record<string, Translating>
  setTranslating: (fn: (s: Record<string, Translating>) => Record<string, Translating>) => void
  onSwitch: (v: View) => void
}

// Gestartete Läufe: Knöpfe bleiben gesperrt, bis der Lauf in «Letzte Läufe» fertig ist
interface RunLock {
  started: Record<string, string>
  runs: RunInfo[]
  onStarted: (key: string, at: string) => void
}

// --- Zeichen ------------------------------------------------------------------------------------

type IconName = 'check' | 'cross' | 'bang' | 'dash' | 'ring' | 'undo' | 'pen' | 'left' | 'right' | 'draft' | 'plus' | 'mark'
const ICON: Record<IconName, ReactNode> = {
  check: <path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />,
  cross: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />,
  bang: (
    <>
      <path d="M12 5v9" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="12" cy="18.5" r="1.6" fill="currentColor" />
    </>
  ),
  dash: <path d="M7 12h10" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />,
  ring: <circle cx="12" cy="12" r="5.5" fill="none" stroke="currentColor" strokeWidth="2.2" />,
  undo: (
    <>
      <path d="M9 7L4.5 11.5 9 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M5 11.5h9a5 5 0 010 10h-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </>
  ),
  pen: <path d="M4 20l1-4L16 5l3 3L8 19z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />,
  plus: <path d="M12 5.5v13M5.5 12h13" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />,
  mark: (
    <>
      <path d="M5 19h14" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M8 15l1-3.5L15.5 5 18 7.5 11.5 14z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
    </>
  ),
  left: <path d="M14.5 6l-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />,
  right: <path d="M9.5 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />,
  draft: (
    <>
      <rect x="5" y="4" width="14" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="3 2.4" />
      <path d="M8.5 10h7M8.5 14h5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </>
  ),
}
function Icon({ name }: { name: IconName }) {
  return (
    <svg className="ki-i" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {ICON[name]}
    </svg>
  )
}
const GLYPH: Record<string, IconName> = { freigegeben: 'check', hand: 'check', gesperrt: 'bang', wartet: 'ring', fehlt: 'dash', ohne: 'dash', abgelehnt: 'cross', offen: 'ring', reset: 'undo' }

function Pill({ state }: { state: KindState }) {
  return <span className={`ki-pill ki-s-${state}`}>{STATE_LABEL[state] ?? state}</span>
}

// Zustand einer Textart als Pille: «wartet auf Kurztext» statt «gesperrt», wenn nur der Kurztext
// sperrt (waitsForTeaser); sonst wie Pill
function KindPill({ b, kind }: { b: Business; kind: Kind }) {
  if (waitsForTeaser(b, kind)) return <span className="ki-pill ki-s-wartet">{WAITING_LABEL}</span>
  return <Pill state={fileState(b, kind)} />
}

// Zustand im Entwurf: gestrichelt, immer mit Wort (abgelehnt in Sienna)
function DraftPill({ children, reject }: { children: ReactNode; reject?: boolean }) {
  return <span className={`ki-pill is-draft${reject ? ' ki-s-abgelehnt' : ''}`}>{children}</span>
}

// --- Seite --------------------------------------------------------------------------------------

// Oberkante der klebenden Köpfe: unter der Pille der Navigation (top von .ki-bizhead, aus --rn-clear
// in editor.css; RedNav misst die Pille). Ohne geöffnetes Geschäft 8 px wie bisher.
function stuckTop(): number {
  const head = document.querySelector('.ki-bizhead')
  return head ? parseFloat(getComputedStyle(head).top) || 0 : 8
}

export function KiTexte(props: KiTexteProps) {
  const { session, draft, setDraft, undo, setUndo, submitted, setSubmitted, sent, setSent, started, setStarted, translating, setTranslating, onSwitch } = props
  const [data, setData] = useState<KiData | null>(cache)
  const [loadError, setLoadError] = useState<string | null>(null)
  // Datei der Session des offenen Geschäfts nicht geladen (id: Geschäft); retry zählt die Versuche
  const [detailError, setDetailError] = useState<{ id: number; text: string } | null>(null)
  const [retry, setRetry] = useState(0)
  // Nummer des zuletzt nachgeladenen Geschäfts, für die Meldung «geladen» (Statusregion)
  const [loaded, setLoaded] = useState('')
  const [filter, setFilter] = useState<Filter>({ session: 'alle', sub: '', group: '', why: '', q: '' })
  const [shown, setShown] = useState(PAGE)
  const [curId, setCurId] = useState<number | null>(hashId)
  const [status, setStatus] = useState<Status>(null)
  const [runs, setRuns] = useState<RunsResponse | null>(null)
  const [runsBusy, setRunsBusy] = useState(true)
  const [showDraft, setShowDraft] = useState(false)
  // «Speichern» mit offenen Bearbeitungen: zuerst warnen
  const [confirmSave, setConfirmSave] = useState(false)
  // Offene Bearbeitungsfelder pro Satz (openKey); sie bleiben beim Wechsel des Geschäfts stehen
  const [editing, setEditing] = useState<Record<string, OpenEdit>>({})
  const [showFacts, setShowFacts] = useState<Record<string, boolean>>({})
  // Entwurf eines Geschäfts vor «Ganzes Geschäft ablehnen», für «Rückgängig» am Band; fällt mit
  // jeder anderen Änderung am Geschäft weg (dann nimmt das Band nur die Ablehnungen zurück)
  const [wholeBefore, setWholeBefore] = useState<Record<string, BizDraft | null>>({})
  const [askWhole, setAskWhole] = useState(false)
  const [help, setHelp] = useState(false)
  const [shortcuts, setShortcutsState] = useState(shortcutsOn)
  const [pop, setPop] = useState<'runs' | 'publish' | null>(null)
  const [toast, setToast] = useState<{ text: string; undo: boolean; n: number } | null>(null)
  const [toastHeld, setToastHeld] = useState(false)
  const [reloading, setReloading] = useState(false)
  const [now, setNow] = useState(() => Date.now())
  const narrow = useMedia('(max-width: 1099px)')
  const titleRef = useRef<HTMLHeadingElement>(null)
  const workRef = useRef<HTMLDivElement>(null)
  const toastRef = useRef<HTMLDivElement>(null)
  const afterOpen = useRef<'scroll' | 'focus' | null>(null)
  // Gesendete Entwürfe, aufbewahrt bis zum grünen Lauf (sentStore.ts); keptOpen: Texte gezeigt
  const kept = useSyncExternalStore(sentStore.subscribe, sentStore.list)
  const [keptOpen, setKeptOpen] = useState<string | null>(null)
  const [recalling, setRecalling] = useState(false)
  // Geschäfte, die «Speichern» gerade übermittelt: bis zur Antwort nicht zu ändern
  const [sending, setSending] = useState<string[]>([])
  useEffect(() => sentStore.keepTaken(Object.keys(draft)), [draft])
  // Entwurf für Rückmeldungen nach await (Start eines Laufs)
  const draftRef = useRef(draft)
  useEffect(() => {
    draftRef.current = draft
  })
  const setShortcuts = (on: boolean) => {
    shortcutsOn = on
    setShortcutsState(on)
  }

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

  // Link auf ein Geschäft (#g<id>) auch ohne Neuladen
  useEffect(() => {
    const on = () => setCurId(hashId())
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])

  const fetchRuns = useCallback(() => {
    // Auch die Läufe der gesendeten Entwürfe, die nicht mehr unter den letzten sind
    const ids = sentStore.list().flatMap((e) => (e.run === null ? [] : [e.run]))
    loadRuns(ids.slice(0, 20))
      .catch((e: unknown): RunsResponse => ({ runs: [], errors: [e instanceof Error ? e.message : String(e)] }))
      .then((res) => setRuns((old) => mergeRuns(old, res)))
      .finally(() => {
        setRunsBusy(false)
        setNow(Date.now())
      })
  }, [])
  useEffect(fetchRuns, [fetchRuns])
  const refreshRuns = useCallback(() => {
    setRunsBusy(true)
    fetchRuns()
  }, [fetchRuns])

  // Meldung: 6 s, solange weder Zeiger noch Fokus darauf liegen
  const say = useCallback((text: string, withUndo = true) => setToast((t) => ({ text, undo: withUndo, n: (t?.n ?? 0) + 1 })), [])
  useEffect(() => {
    if (!toast || toastHeld) return
    const id = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(id)
  }, [toast, toastHeld])
  // Höhe der Meldung als --ki-toast-h, solange sie steht: scroll-padding rechnet sie mit, damit sie
  // kein Element mit Fokus verdeckt (WCAG 2.4.11); Esc schliesst sie
  useEffect(() => {
    const el = toastRef.current
    const root = document.documentElement
    if (!toast || !el) return
    const set = () => root.style.setProperty('--ki-toast-h', `${Math.ceil(el.getBoundingClientRect().height) + 12}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => {
      ro.disconnect()
      root.style.removeProperty('--ki-toast-h')
    }
  }, [toast])
  const closeToast = () => {
    const inside = !!document.activeElement?.closest('.ki-toast')
    setToast(null)
    setToastHeld(false)
    if (inside) focusLater('ki-undo', 'ki-draft-what')
  }

  const size = draftSize(draft)
  const openEdits = Object.values(editing)
  const looseList = data ? looseEdits(data, draft, openEdits) : []
  const byId = (id: string | number) => data?.businesses.find((b) => String(b.id) === String(id)) ?? null
  // Nicht übernommen: offene, geänderte Bearbeitungen (das Häkchen «harte Regel übersteuern»
  // wirkt sofort im Entwurf)
  const loose: LooseItem[] = looseList.flatMap((e) => {
    const b = byId(e.id)
    const what = e.n === ADD_SENTENCE ? 'neuer Satz nicht übernommen' : `Satz ${e.n}: Bearbeitung nicht übernommen`
    return b ? [{ key: openKey(e), b, kind: e.kind, text: `${KIND_LABEL[e.kind]} ${e.lang}, ${what}`, target: `ki-ta-${openKey(e)}` }] : []
  })
  // Ungespeicherter Entwurf oder offene Bearbeitungen: vor dem Verlassen der Seite warnen (gesendet,
  // aber nicht aufbewahrt: EditorRoot, in jeder Ansicht)
  const dirty = size.changes > 0 || loose.length > 0
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])

  const sessions = useMemo(() => (data ? sessionIds(data) : []), [data])
  // Session-Wahl: «Alle» (vorgewählt) oder «Aktuelle Session»
  const scopes = useMemo(() => (data ? scopeOptions(data) : []), [data])
  const session0 = data ? scopeOf(data, filter.session) : 'alle'
  const f0: Filter = { ...filter, session: session0 }
  const inScope = useMemo(() => (data ? data.businesses.filter((b) => inSession(b, f0)) : []), [data, f0.session, f0.sub]) // eslint-disable-line react-hooks/exhaustive-deps
  const c = counts(inScope)
  const why = reasonOptions(inScope)
  const inDraftCount = inScope.filter((b) => String(b.id) in draft).length
  // Gibt es den gewählten Grund in dieser Auswahl nicht mehr, gilt «Jeder Grund»; ist der Filter des
  // gewählten Stands hier nicht zu sehen (z. B. nach dem Wechsel der Session), gelten alle
  const groupShown = !f0.group || f0.group === 'entwurf' || GROUPS.some((g) => g.key === f0.group && (g.always || c[g.key]))
  const f: Filter = { ...f0, why: why.some(([w]) => w === f0.why) ? f0.why : '', group: groupShown ? f0.group : '' }
  const list = data ? filterList(data.businesses, f, draft) : []
  // Am Desktop ist ohne Wahl das erste Geschäft der Liste offen, am Handy die Liste
  const cur = (curId != null ? byId(curId) : null) ?? (!narrow ? (list[0] ?? null) : null)
  const ix = cur ? list.findIndex((b) => b.id === cur.id) : -1
  const prev = ix > 0 ? list[ix - 1] : null
  const next = ix >= 0 ? (list[ix + 1] ?? null) : (list[0] ?? null)

  // Geschäfte, die nach «Neuen Stand laden» ganz da sein müssen: im Entwurf, mit offenem Feld, gezeigt
  const neededRef = useRef<(string | number)[]>([])
  const curRef = useRef<number | null>(null)
  useEffect(() => {
    curRef.current = cur?.id ?? null
    neededRef.current = [...Object.keys(draft), ...openEdits.map((e) => e.id), ...(cur ? [cur.id] : [])]
  })
  // Sätze und Befunde des offenen Geschäfts: erst jetzt laden, mit allen seiner Session. Ein neuer
  // Stand (generatedAt, commit) fängt neu an, damit nie eine alte Session-Datei hineinkommt.
  const curKey = cur?.id
  const pending = cur?.details
  const failed = !!cur && detailError?.id === cur.id
  const curName = cur ? String(cur.number ?? cur.id) : ''
  const version = data ? `${data.generatedAt} ${data.commit}` : ''
  // Beim Suchen wechselt am Desktop das erste Geschäft der Liste mit jedem Buchstaben: kurz warten,
  // damit nicht jede Zwischenstufe eine Datei lädt. Ein gewähltes Geschäft lädt sofort.
  const wait = filter.q && curId !== curKey ? 300 : 0
  useEffect(() => {
    if (pending === undefined || curKey === undefined) return
    let off = false
    const load = async () => {
      try {
        const raw = await loadKiDetails(pending)
        if (off || !cache) return
        const merged = mergeDetails(cache, raw, pending)
        if (missingDetails(merged, [curKey]).length) throw new Error(MISMATCH)
        cache = merged
        setData(merged)
        setLoaded(curName)
      } catch (e) {
        if (off) return
        // Eine Datei, die nicht passt, nicht im Speicher lassen: Der nächste Versuch holt sie neu
        forgetKiDetails(pending)
        setDetailError({ id: curKey, text: e instanceof Error ? e.message : String(e) })
      }
    }
    const timer = setTimeout(() => void load(), wait)
    return () => {
      off = true
      clearTimeout(timer)
      setDetailError(null)
    }
  }, [curKey, curName, pending, version, retry, wait])

  const update = (p: Partial<Filter>) => {
    setFilter((x) => ({ ...x, session: session0, why: f.why, group: f.group, ...p }))
    setShown(PAGE)
  }

  const open = (b: Business | null, focus = false) => {
    if (b) {
      afterOpen.current = focus ? 'focus' : 'scroll'
      history.replaceState(null, '', `#g${b.id}`)
      setCurId(b.id)
      const at = list.findIndex((x) => x.id === b.id)
      if (at >= shown) setShown(at + 1)
    } else {
      const was = cur?.id
      history.replaceState(null, '', location.pathname + location.search)
      setCurId(null)
      focusLater(`ki-row-${was}`)
    }
  }
  // Nach dem Öffnen: Geschäft oben zeigen (eine Scrollfläche), Zeile in der Leiste sichtbar. Sofort, auch
  // wenn die Sätze noch laden (Nummer und Titel stehen schon da): danach springt nichts mehr.
  useEffect(() => {
    const mode = afterOpen.current
    if (!mode || !cur) return
    afterOpen.current = null
    const work = workRef.current
    if (work) {
      // Geschäftskopf genau an seiner klebenden Stelle unter der Pille der Navigation
      const top = work.getBoundingClientRect().top + scrollY + parseFloat(getComputedStyle(work).paddingTop) - stuckTop()
      if (scrollY > top || narrow) scrollTo({ top: Math.max(0, top) })
    }
    if (mode === 'focus' || narrow) titleRef.current?.focus({ preventScroll: true })
    document.getElementById(`ki-row-${cur.id}`)?.scrollIntoView({ block: 'nearest' })
  }, [cur?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const go = (d: number) => {
    const t = d > 0 ? next : prev
    if (t) open(t, true)
  }
  // Zur Karte einer Textart: oben unter dem Geschäftskopf, Fokus auf ihren Titel
  const jump = (k: Kind) => {
    const card = document.getElementById(`ki-card-${k}`)
    if (!card) return
    const bh = document.querySelector('.ki-bizhead')?.getBoundingClientRect().height ?? 0
    scrollTo({ top: Math.max(0, card.getBoundingClientRect().top + scrollY - stuckTop() - bh - 8) })
    document.getElementById(`ki-card-h-${k}`)?.focus({ preventScroll: true })
  }

  // Jeder Schritt im Entwurf: auf den Stapel für «Rückgängig», mit Meldung. whole: «Ganzes Geschäft
  // ablehnen» (merkt sich den Entwurf des Geschäfts davor); jede andere Änderung an einem Geschäft
  // vergisst diesen Stand. close: offene Bearbeitungsfelder, die der Schritt schliesst; Rückgängig
  // öffnet sie wieder.
  const change = (text: string, fn: (d: Draft) => Draft, opt: { whole?: string; close?: (e: OpenEdit) => boolean } = {}): boolean => {
    const nextDraft = fn(draft)
    if (sameDraft(nextDraft, draft)) return false
    const closed = opt.close ? openEdits.filter(opt.close) : []
    setUndo((u) => [...u.slice(-99), { draft, text, whole: wholeBefore, ...(closed.length ? { closed } : {}) }])
    setDraft(() => nextDraft)
    if (closed.length) {
      const keys = new Set(closed.map(openKey))
      setEditing((x) => Object.fromEntries(Object.entries(x).filter(([k]) => !keys.has(k))))
    }
    setWholeBefore((w) => {
      const out = { ...w }
      for (const id of new Set([...Object.keys(draft), ...Object.keys(nextDraft)])) {
        if (JSON.stringify(draft[id]) === JSON.stringify(nextDraft[id])) continue
        if (id === opt.whole) out[id] = draft[id] ?? null
        else delete out[id]
      }
      return out
    })
    setConfirmSave(false)
    setStatus((s) => (s?.kind === 'busy' ? s : null))
    say(text, true)
    return true
  }
  // Für Schritte nach await: die Fassung mit dem Entwurf von dann
  const changeRef = useRef(change)
  useEffect(() => {
    changeRef.current = change
  })
  const undoLast = () => {
    const last = undo.at(-1)
    if (!last) return
    const fromToast = !!document.activeElement?.closest('.ki-toast')
    setUndo((u) => u.slice(0, -1))
    setDraft(() => last.draft)
    setWholeBefore(last.whole ?? {})
    if (last.closed?.length) {
      const back = last.closed
      setEditing((x) => ({ ...Object.fromEntries(back.map((e) => [openKey(e), e])), ...x }))
    }
    setConfirmSave(false)
    say(`Rückgängig: ${last.text}`, false)
    // Der Knopf in der Meldung fällt weg: Fokus auf «Rückgängig» in der Leiste
    if (fromToast) {
      setToastHeld(false)
      focusLater('ki-undo', 'ki-draft-what')
    }
  }
  // Nicht übernommene Bearbeitungen (offene Felder mit Änderung), die ein Schritt schliesst
  const looseIn = (test: (e: OpenEdit) => boolean) => looseList.filter(test).length
  const lostText = (dropped: number, open: number) =>
    [dropped ? `${plural(dropped, 'Bearbeitung fällt', 'Bearbeitungen fallen')} weg` : '', open ? `${plural(open, 'offenes Feld', 'offene Felder')} geschlossen` : '']
      .filter(Boolean)
      .map((x) => ` · ${x}`)
      .join('')

  // Laufende Übernahme «Inhalte» nach dem Speichern: alle 20 s nachsehen, höchstens 30 Minuten
  const seen = runs ? [...runs.runs, ...(runs.asked ?? [])] : null
  const adopt = sent && !sent.local ? adoptRun(seen ?? [], sent.at, sent.run) : null
  const sentAge = sent ? now - Date.parse(sent.at) : 0
  const adopting = !!sent && !sent.local && (!adopt || adopt.state === 'wartet' || adopt.state === 'läuft') && sentAge < 30 * MIN
  // Aufbewahrte Entwürfe: grün fällt weg, rot und unbekannt stehen über der Leiste. Auch nach dem
  // Neuladen nachsehen, solange ein Lauf offen ist (höchstens eine Stunde nach dem Speichern)
  const keptStates = kept.map((e): KeptItem => ({ e, state: sentState(e, seen, now, runs?.absent), url: seen?.find((r) => e.run !== null && r.id === e.run)?.url ?? null }))
  const keptShown = keptStates.filter((k) => k.state === 'abgelehnt' || k.state === 'unbekannt')
  const keptNext = surplus(keptStates, 1) // fällt beim nächsten Speichern weg
  // Noch in einem anderen gesendeten Entwurf, der nicht rot ist: bleibt gesperrt
  const sentElsewhere = (id: string, key: string) => keptStates.some((k) => k.e.key !== key && k.state !== 'abgelehnt' && id in k.e.draft)
  const keptWaiting = keptStates.some((k) => k.state === 'offen' && now - Date.parse(k.e.at) < 60 * MIN)
  useEffect(() => {
    for (const { e, state } of keptStates) {
      if (state === 'übernommen') sentStore.remove(e.key)
      else if (state === 'abgelehnt') sentStore.markRed(e.key)
    }
  })
  useEffect(() => {
    const on = (e: StorageEvent) => {
      if (e.key === null || e.key.startsWith(SENT_PREFIX)) sentStore.changed()
    }
    addEventListener('storage', on)
    return () => removeEventListener('storage', on)
  }, [])
  useEffect(() => {
    if (!adopting && !keptWaiting) return
    const id = setInterval(fetchRuns, 20_000)
    return () => clearInterval(id)
  }, [adopting, keptWaiting, fetchRuns])
  // Wartet die Übernahme noch auf den Start, verdrängte ein neuer Start sie (der Zugang antwortet 409)
  const saveWait = !!sent && !sent.local && (adopt ? adopt.state === 'wartet' : sentAge < 3 * MIN) && sentAge < 30 * MIN

  // Offene Bearbeitungen: zuerst warnen, speichern erst mit «Trotzdem speichern» (force)
  const onSave = async (force = false) => {
    if (!size.changes || saveWait) return
    // KI-Lauf für ein Geschäft im Entwurf gestartet: Ändert er die Datei, lehnte der Workflow den
    // ganzen Entwurf ab (Hash). Nicht speichern, die Geschäfte nennen
    const running = Object.keys(draft).filter((id) => {
      const b = byId(id)
      return !!b && (!!started[runKey(runRequest(b, 'write'))] || id in translating)
    })
    if (running.length) {
      const names = running.map((id) => byId(id)?.number ?? id).join(', ')
      setConfirmSave(false)
      setShowDraft(true)
      setStatus({
        kind: 'error',
        text: `Nicht gespeichert: Für ${names} ist ein KI-Lauf gestartet. Ändert er die Datei, lehnte der Workflow den ganzen Entwurf ab. ${running.length === 1 ? 'Dieses Geschäft' : 'Diese Geschäfte'} zuerst aus dem Entwurf nehmen (Liste «Im Entwurf»).`,
      })
      return
    }
    // Höchstens MAX_TRANSLATE Übersetzungen pro Entwurf (so viele Läufe startet «Inhalte»)
    const nTr = translateCount(draft)
    if (nTr > MAX_TRANSLATE) {
      setConfirmSave(false)
      setStatus({
        kind: 'error',
        text: `Nicht gespeichert: «${TRANSLATE_LABEL}» ist bei ${nTr} Geschäften gesetzt, höchstens ${MAX_TRANSLATE} pro Entwurf. Bei einigen das Häkchen abwählen oder in zwei Schritten speichern.`,
      })
      return
    }
    if (loose.length && !force) {
      setConfirmSave(true)
      return
    }
    setConfirmSave(false)
    setStatus({ kind: 'busy', text: 'Wird übermittelt …' })
    setSending(Object.keys(draft))
    try {
      const body = businessesDraft(draft)
      const res = await publishBusinesses(session, body)
      const at = new Date()
      const ids = Object.keys(body.businesses)
      const local = session?.mode !== 'server'
      const trIds = ids.filter((id) => body.businesses[id].translate)
      setSubmitted((s) => ({ ...s, ...Object.fromEntries(ids.map((id) => [id, clock.format(at)])) }))
      if (trIds.length) setTranslating((t) => ({ ...t, ...Object.fromEntries(trIds.map((id) => [id, { at: at.toISOString(), kinds: body.businesses[id].translate?.kinds ?? [], local }])) }))
      setEditing((e) => Object.fromEntries(Object.entries(e).filter(([, x]) => !ids.includes(String(x.id)))))
      // Aufbewahren, bevor der Entwurf hier geleert wird; ein Trockenlauf hat keinen Lauf
      const key = local ? null : `${SENT_PREFIX}${crypto.randomUUID()}`
      const stored = !key || sentStore.put({ key, at: at.toISOString(), run: res.run, draft })
      // Ältere Kopien erst löschen, wenn die neue sicher liegt
      const gone: SentDraft[] = []
      if (key && stored) {
        sentStore.resent(ids)
        for (const e of keptNext) {
          if (sentStore.list().length <= MAX_SENT) break
          sentStore.remove(e.key)
          gone.push(e)
        }
      }
      setKeptOpen(null)
      // Nur das Gesendete aus dem Entwurf: Was seit dem Klick dazukam, bleibt, auch für «Rückgängig»
      const rest = <T,>(x: Record<string, T>) => Object.fromEntries(Object.entries(x).filter(([id]) => !ids.includes(id)))
      setDraft(rest)
      setUndo((u) => ids.reduce((steps, id) => dropFromUndo(steps, rest(draftRef.current), id), u.slice(undo.length)))
      setWholeBefore(rest)
      setShowDraft(false)
      setSent(() => ({ at: at.toISOString(), ids, changes: size.changes, local, message: res.message, loaded: null, translate: trIds.map((id) => byId(id)?.number ?? id), run: res.run, key }))
      setStatus(null)
      say(
        `Gespeichert: ${plural(size.changes, 'Änderung', 'Änderungen')} übermittelt.${trIds.length ? ` fr und it werden danach neu übersetzt (${plural(trIds.length, 'Geschäft', 'Geschäfte')}).` : ''} Der Stand steht unten in der Leiste.${stored ? '' : ' Der Browser konnte den Entwurf nicht aufbewahren.'}${gone.map((e) => ` Weggefallen: gesendeter Entwurf vom ${when(e.at)}.`).join('')}`,
        false,
      )
      refreshRuns()
    } catch (e) {
      setStatus({ kind: 'error', text: e instanceof Error ? e.message : String(e) })
    } finally {
      setSending([])
    }
  }

  // «Neuen Stand laden»: api/ki-texte neu, nur wenn der Website-Lauf eine neue Datei geschrieben hat.
  // Der Entwurf bleibt für Geschäfte, deren Datei gleich blieb (sonst lehnte der Workflow ab).
  // Was schon offen oder im Entwurf ist, kommt gleich mit seinen Sätzen, sonst bleibt der alte Stand.
  // again: «Noch einmal laden» am Geschäft; ohne neuen Stand nur dessen Session noch einmal.
  // Verglichen wird erst unmittelbar vor dem Ersetzen, mit dem Stand von dann (cache, draftRef): Während
  // des Ladens kann ein Geschäft dazukommen oder der Entwurf sich ändern.
  const reloadData = async (again = false) => {
    if (!data) return
    setReloading(true)
    if (again) setDetailError(null)
    const id0 = curRef.current
    try {
      let fresh = normalize(await loadKiTexte())
      if (fresh.generatedAt === cache?.generatedAt && fresh.commit === cache.commit) {
        if (again) {
          forgetKiDetails()
          setRetry((n) => n + 1)
          return
        }
        say(`Noch kein neuer Stand: weiter der Stand vom ${when(data.generatedAt)}. Der Website-Lauf nach «Inhalte» dauert einige Minuten.`, false)
        return
      }
      forgetKiDetails()
      for (let need = missingDetails(fresh, neededRef.current); need.length; need = missingDetails(fresh, neededRef.current)) {
        const parts = await Promise.all(need.map((s) => loadKiDetails(s)))
        need.forEach((s, i) => {
          fresh = mergeDetails(fresh, parts[i], s)
        })
        if (missingDetails(fresh, neededRef.current).some((s) => need.includes(s))) throw new Error(MISMATCH)
      }
      const next = fresh
      const before = cache
      const draftNow = draftRef.current
      const known = (id: string | number) => before?.businesses.find((b) => String(b.id) === String(id)) ?? null
      const hash = (id: string) => next.businesses.find((b) => String(b.id) === id)?.fileHash ?? null
      const same = (id: string | number) => hash(String(id)) === (known(id)?.fileHash ?? null)
      const dropped = Object.entries(draftNow)
        .filter(([id, d]) => hash(id) !== d.base)
        .map(([id]) => known(id)?.number ?? id)
      cache = next
      setData(next)
      setDetailError(null)
      setDraft((d) => Object.fromEntries(Object.entries(d).filter(([id, x]) => hash(id) === x.base)))
      setWholeBefore((w) => Object.fromEntries(Object.entries(w).filter(([id]) => id in draftNow && hash(id) === draftNow[id].base)))
      setUndo(() => [])
      setSubmitted((s) => Object.fromEntries(Object.entries(s).filter(([id]) => same(id))))
      setEditing((e) => Object.fromEntries(Object.entries(e).filter(([, x]) => same(x.id))))
      setSent((s) => (s ? { ...s, loaded: next.generatedAt } : s))
      say(`Neuer Stand geladen (${when(next.generatedAt)}).${dropped.length ? ` Entwurf verworfen für ${dropped.join(', ')}: Datei inzwischen geändert.` : ''}`, false)
    } catch (e) {
      const text = e instanceof Error ? e.message : String(e)
      forgetKiDetails()
      // «Noch einmal laden»: Meldung am Geschäft statt unten, ausser es ist inzwischen ein anderes offen
      if (again && id0 !== null && curRef.current === id0) setDetailError({ id: id0, text })
      else say(`Neuer Stand nicht geladen: ${text}`, false)
    } finally {
      setReloading(false)
    }
  }

  // Gesperrt nach dem Speichern («gespeichert», Übersetzung): Ein abgelehnter Entwurf gibt frei
  const release = (e: SentDraft, ids: string[]) => {
    setSubmitted((s) => Object.fromEntries(Object.entries(s).filter(([id]) => !ids.includes(id))))
    setTranslating((t) => Object.fromEntries(Object.entries(t).filter(([id, x]) => !ids.includes(id) || x.at !== e.at)))
  }
  // «Zurückholen»: zuerst den Stand auf der Website lesen und die Sätze der Geschäfte laden, dann mit
  // dem Entwurf von dann vergleichen. Der Eintrag bleibt aufbewahrt, bis neu gespeichert ist.
  const onRecall = async (e: SentDraft) => {
    setRecalling(true)
    try {
      const fresh = normalize(await loadKiTexte())
      if (!cache) return
      const ids = Object.keys(e.draft).filter((id) => cache?.businesses.find((b) => String(b.id) === id)?.fileHash === e.draft[id].base)
      const need = missingDetails(cache, ids)
      const parts = await Promise.all(need.map((s) => loadKiDetails(s)))
      let merged = cache
      need.forEach((s, i) => {
        merged = mergeDetails(merged, parts[i], s)
      })
      cache = merged
      setData(merged)
      const busy = (b: Business): LeftWhy | null => {
        const id = String(b.id)
        if (sentElsewhere(id, e.key)) return 'gesendet'
        return started[runKey(runRequest(b, 'write'))] || (id in translating && translating[id].at !== e.at) ? 'KI-Lauf' : null
      }
      const r = recall(e, merged, draftRef.current, busy, fresh)
      const name = (id: string) => merged.businesses.find((b) => String(b.id) === id)?.number ?? id
      const left = (Object.keys(LEFT_TEXT) as LeftWhy[])
        .map((why) => [r.left.filter((x) => x.why === why).map((x) => name(x.id)), LEFT_TEXT[why]] as const)
        .filter(([l]) => l.length)
        .map(([l, text]) => ` Nicht zurückgeholt: ${l.join(', ')} (${text}).`)
        .join('')
      if (!r.taken.length) {
        say(left.trim(), false)
        return
      }
      sentStore.take(e.key, r.taken)
      release(e, r.taken)
      changeRef.current(`Entwurf zurückgeholt: ${plural(r.taken.length, 'Geschäft', 'Geschäfte')}.${left}`, () => r.draft)
      focusLater('ki-draft-what')
    } catch (x) {
      forgetKiDetails()
      say(`Nicht zurückgeholt: ${x instanceof Error ? x.message : String(x)}`, false)
    } finally {
      setRecalling(false)
    }
  }
  const onDeleteKept = (k: KeptItem) => {
    sentStore.remove(k.e.key)
    if (k.state === 'abgelehnt') release(k.e, Object.keys(k.e.draft).filter((id) => !sentElsewhere(id, k.e.key)))
    setSent((s) => (s?.key === k.e.key ? null : s))
    say('Gesendeter Entwurf im Browser gelöscht.', false)
    focusLater('ki-draft-what')
  }

  const onReload = () => void reloadData()
  // Der Knopf fällt weg, sobald es lädt: Fokus auf die Überschrift des Geschäfts, sie bleibt stehen
  const onRetry = () => {
    titleRef.current?.focus({ preventScroll: true })
    void reloadData(true)
  }

  // Tastenkürzel (Hilfe mit «?» bzw. «Kürzel»): j/k, 1/2/3, ⌘Z/Ctrl+Z; Esc schliesst
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || document.querySelector('dialog[open]')) return
      const t = e.target instanceof Element ? e.target : null
      const inField = !!t?.closest('input, textarea, select, [contenteditable="true"]')
      if (e.key === 'Escape') {
        // Fenster und Liste zuerst, dann die Meldung (sie kann ein Element mit Fokus verdecken,
        // WCAG 2.4.11), erst dann am Handy zurück zur Liste
        if (pop) {
          e.preventDefault()
          setPop(null)
          focusLater(`ki-pop-btn-${pop}`)
        } else if (showDraft) {
          setShowDraft(false)
          focusLater('ki-draft-what')
        } else if (keptOpen) {
          setKeptOpen(null)
          focusLater(`ki-kept-view-${keptOpen}`)
        } else if (toast) closeToast()
        else if (narrow && curId != null && !inField) open(null)
        return
      }
      if (inField) return
      if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'z') {
        e.preventDefault()
        undoLast()
        return
      }
      if (e.metaKey || e.ctrlKey || e.altKey || !shortcuts) return
      if (e.key === 'j') go(1)
      else if (e.key === 'k') go(-1)
      else if (e.key === '1' || e.key === '2' || e.key === '3') jump(KINDS[Number(e.key) - 1])
      else if (e.key === '?') setHelp(true)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  // Fenster im Kopf: beim Öffnen Fokus auf seinen Titel; Klick daneben schliesst
  const openPop = (which: 'runs' | 'publish') => {
    if (pop === which) {
      setPop(null)
      return
    }
    setPop(which)
    focusLater(which === 'runs' ? 'ki-runs-h' : 'ki-pub-h')
  }
  useEffect(() => {
    if (!pop) return
    const off = (e: PointerEvent) => {
      if (!(e.target instanceof Element) || !e.target.closest('.ki-pop, .ki-pop-btn')) setPop(null)
    }
    addEventListener('pointerdown', off)
    return () => removeEventListener('pointerdown', off)
  }, [pop])

  // Nach dem Start eines KI-Laufs: Das Geschäft fällt aus dem Rückgängig-Stapel (dropFromUndo),
  // seine offenen Felder und Rückfragen schliessen (es ist bis zum Neuladen gesperrt)
  const onStarted = (key: string, at: string) => {
    setStarted((s) => ({ ...s, [key]: at }))
    if (!key.startsWith('texte:') || !data) return
    const nums = key.slice('texte:'.length).split(',')
    for (const b of data.businesses.filter((x) => nums.includes(x.number ?? String(x.id)))) {
      const id = String(b.id)
      setUndo((u) => dropFromUndo(u, draftRef.current, id))
      setWholeBefore((w) => without(w, id))
      setEditing((x) => Object.fromEntries(Object.entries(x).filter(([, e]) => e.id !== b.id)))
    }
  }
  const lock: RunLock = { started, runs: runs?.runs ?? [], onStarted }
  const server = session?.mode === 'server'

  // --- Aktionen im Geschäft (alle über change, also mit Meldung und Rückgängig) ---
  const hard = data?.hard ?? []
  const labels = data?.labels ?? {}
  const ruleNames = (checks: readonly string[]) => checks.map((x) => labels[x] || x).join(', ')
  // Meldung, wenn eine Bearbeitung in de die Übersetzung auslöst oder wegfallen lässt
  const trNote = (after: Draft, b: Business, k: Kind) => {
    const was = translateOn(draft, b, k)
    const now = translateOn(after, b, k)
    return now && !was ? ` · ${TRANSLATE_SHORT} (Häkchen bei de)` : was && !now ? ' · fr und it werden nicht mehr neu übersetzt' : ''
  }
  const ctl: Ctl = {
    data: data as KiData,
    draft,
    labels,
    editing,
    showFacts,
    lock,
    session,
    titleRef,
    translating,
    onRun: refreshRuns,
    setLang: (b, k, l, on) => change(`${KIND_LABEL[k]} · ${l} ${on ? 'freigegeben (im Entwurf)' : 'aus dem Entwurf genommen'}`, (d) => setLang(d, b, k, l, on, false, hard)),
    // Häkchen «harte Regel übersteuern» einer nicht bearbeiteten Sprache (Entscheid vom
    // 21.12.2026): an gibt die Sprache mit dem Übersteuern frei, aus nimmt beides zurück
    overrideLang: (b, k, l, checks, on) =>
      change(
        on ? `${KIND_LABEL[k]} · ${l} von Hand freigegeben, harte Regel übersteuert: ${ruleNames(checks)} (im Entwurf)` : `${KIND_LABEL[k]} · ${l}: Übersteuern und Freigabe zurückgenommen (im Entwurf)`,
        (d) => setLang(d, b, k, l, on, on, hard),
      ),
    approveAll: (b, k) => {
      const langs = approveAllLangs(draft, b, k, hard)
      change(`${KIND_LABEL[k]} freigegeben: ${langList(langs)} (im Entwurf)`, (d) => approveAll(d, b, k, hard))
      focusLater(`ki-ck-${k}`)
    },
    reject: (b, k) => {
      const mine = (e: OpenEdit) => e.id === b.id && e.kind === k
      const lost = lostText(draftEdits(draft, b, k).length, looseIn(mine))
      change(`${KIND_LABEL[k]} abgelehnt (im Entwurf)${lost}`, (d) => setAction(d, b, { kind: k, action: 'reject' }), { close: mine })
      focusLater(`ki-ck-${k}`)
    },
    reset: (b, k) => {
      const mine = (e: OpenEdit) => e.id === b.id && e.kind === k
      const lost = lostText(draftEdits(draft, b, k).length, looseIn(mine))
      change(`${KIND_LABEL[k]}: Eingriff aufgehoben (im Entwurf)${lost}`, (d) => setAction(d, b, { kind: k, action: 'reset' }), { close: mine })
      focusLater(`ki-ck-${k}`)
    },
    clearKind: (b, k) => {
      change(`${KIND_LABEL[k]} aus dem Entwurf genommen`, (d) => clearKind(d, b, k))
      focusLater(`ki-aa-${k}`, `ki-rj-${k}`, `ki-card-h-${k}`)
    },
    editOverride: (b, k, l, checks, on) =>
      change(`${KIND_LABEL[k]} · ${l}: harte Regel ${on ? 'übersteuert' : 'nicht mehr übersteuert'} (im Entwurf)`, (d) => setEditOverride(d, b, k, l, checks, on, hard)),
    setTranslate: (b, k, on) => change(`${KIND_LABEL[k]}: ${on ? TRANSLATE_SHORT : 'fr und it werden nicht neu übersetzt'} (im Entwurf)`, (d) => setTranslate(d, b, k, on)),
    startEdit: (b, k, l, s) => {
      const e: OpenEdit = { id: b.id, kind: k, lang: l, n: s.n, text: s.text, facts: [...s.facts] }
      setEditing((x) => ({ ...x, [openKey(e)]: x[openKey(e)] ?? e }))
    },
    // «Satz hinzufügen» (nur de): leeres Feld unter dem letzten Satz, Nummer erst beim Übernehmen
    addSentence: (b, k) => {
      const e: OpenEdit = { id: b.id, kind: k, lang: 'de', n: ADD_SENTENCE, text: '', facts: [] }
      setEditing((x) => ({ ...x, [openKey(e)]: x[openKey(e)] ?? e }))
    },
    changeEdit: (e) => setEditing((x) => ({ ...x, [openKey(e)]: e })),
    cancelEdit: (e) => {
      setEditing((x) => without(x, openKey(e)))
      focusLater(e.n === ADD_SENTENCE ? addId(e.id, e.kind) : `ki-s-${openKey(e)}`)
    },
    commitEdit: (b, e) => {
      const text = e.text.replace(/\s+/g, ' ').trim()
      setEditing((x) => without(x, openKey(e)))
      const n = e.n === ADD_SENTENCE ? nextSentence(draft, b, e.kind, e.lang) : e.n
      if (text) {
        const isNew = n > sentencesOf(b, e.kind, e.lang).length
        const before = draftFacts(draft, b).map((x) => x.ref)
        const next = setEdit(draft, b, { kind: e.kind, lang: e.lang, sentence: n, text, facts: e.facts }, e.marks ?? [])
        const fresh = draftFacts(next, b)
          .map((x) => x.ref)
          .filter((r) => !before.includes(r))
        const facts = fresh.length ? ` · ${plural(fresh.length, 'neuer Beleg', 'neue Belege')} ${fresh.join(', ')}` : ''
        change(`${isNew ? 'Neuer Satz' : 'Satz'} ${n} (${e.lang}) ${KIND_GEN[e.kind]} ${isNew ? 'hinzugefügt' : 'bearbeitet'}, ${e.lang} damit freigegeben (im Entwurf)${facts}${trNote(next, b, e.kind)}`, () => next)
      }
      focusLater(`ki-s-${openKey({ ...e, n })}`, addId(e.id, e.kind))
    },
    deleteSentence: (b, e) => {
      setEditing((x) => without(x, openKey(e)))
      const next = setEdit(draft, b, { kind: e.kind, lang: e.lang, sentence: e.n, delete: true })
      if (e.n > sentencesOf(b, e.kind, e.lang).length) {
        change(`Neuer Satz ${e.n} (${e.lang}) ${KIND_GEN[e.kind]} entfernt (im Entwurf)${trNote(next, b, e.kind)}`, () => next)
        focusLater(addId(e.id, e.kind))
        return
      }
      // Letzter Satz: Ohne Satz erscheint die Textart in keiner Sprache; die Sprache fällt aus der Freigabe
      const empty = allDeleted(next, b, e.kind, e.lang)
      const out = empty && langOn(draft, b, e.kind, e.lang) ? ', aus der Freigabe genommen' : ''
      change(
        `Satz ${e.n} (${e.lang}) ${KIND_GEN[e.kind]} wird gelöscht (im Entwurf)${empty ? ` · ${e.lang} ohne Satz${out}: «${KIND_LABEL[e.kind]}» erscheint in keiner Sprache` : ''}${trNote(next, b, e.kind)}`,
        () => next,
      )
      focusLater(`ki-s-${openKey(e)}`)
    },
    clearEdit: (b, k, l, n) => {
      const next = clearEdit(draft, b, { kind: k, lang: l, sentence: n })
      const isNew = n > sentencesOf(b, k, l).length
      change(`${isNew ? `Neuer Satz ${n} (${l}) ${KIND_GEN[k]} entfernt` : `Bearbeitung von Satz ${n} (${l}) ${KIND_GEN[k]} zurückgenommen`}${trNote(next, b, k)}`, () => next)
      focusLater(`ki-s-${openKey({ id: b.id, kind: k, lang: l, n })}`, addId(b.id, k))
    },
    toggleFacts: (b, k) => setShowFacts((x) => ({ ...x, [`${b.id}:${k}`]: !x[`${b.id}:${k}`] })),
    askWhole: () => setAskWhole(true),
    undoWhole: (b) => {
      const id = String(b.id)
      change(`${b.number ?? b.id}: ganze Ablehnung zurückgenommen`, (d) => undoWhole(d, b, id in wholeBefore ? wholeBefore[id] : undefined))
      focusLater('ki-whole-btn', 'ki-whole-btn-m', 'ki-biz-h')
    },
    resetWhole: (b) => {
      change(`${b.number ?? b.id}: Ablehnung aufgehoben, alle Textarten (im Entwurf)`, (d) => resetWhole(d, b))
      focusLater('ki-reset-undo', 'ki-biz-h')
    },
    undoResetWhole: (b) => {
      change(`${b.number ?? b.id}: Aufheben der Ablehnung zurückgenommen`, (d) => undoResetWhole(d, b))
      focusLater('ki-whole-btn', 'ki-whole-btn-m', 'ki-biz-h')
    },
    jump,
    go,
    open,
    back: () => open(null),
  }
  const confirmWhole = (b: Business) => {
    const mine = (e: OpenEdit) => e.id === b.id
    const n = looseIn(mine)
    setAskWhole(false)
    change(`${b.number ?? b.id} ganz abgelehnt: ${ALL_KINDS} (im Entwurf)${lostText(0, n)}`, (d) => rejectWhole(d, b), { whole: String(b.id), close: mine })
    focusLater('ki-whole-undo')
  }

  return (
    <div className="ki-page">
      <a className="ki-skip" href="#ki-biz">
        Zum Geschäft
      </a>
      {/* Nur die Pille klebt: Kopf ausserhalb des roten Bands, das Band liegt darunter (editor.css) */}
      <header className="rs-head">
        <div className="ki-top">
          <RedNav view="ki" onSwitch={onSwitch} session={session}>
            <button
              type="button"
              id="ki-pop-btn-runs"
              className="rn-btn ki-pop-btn"
              aria-expanded={pop === 'runs'}
              aria-controls="ki-pop-runs"
              onClick={() => openPop('runs')}
            >
              <span className="ki-lg">Letzte&nbsp;</span>Läufe
            </button>
            <button
              type="button"
              id="ki-pop-btn-publish"
              className="rn-btn ki-pop-btn ki-hide-s"
              aria-expanded={pop === 'publish'}
              aria-controls="ki-pop-publish"
              onClick={() => openPop('publish')}
            >
              Jetzt veröffentlichen
            </button>
            <button type="button" className="rn-btn" onClick={() => setHelp(true)}>
              Kürzel
            </button>
          </RedNav>
          <div className="ki-pop" id="ki-pop-runs" hidden={pop !== 'runs'}>
            <Runs runs={runs} busy={runsBusy} onRefresh={refreshRuns} />
          </div>
          <div className="ki-pop" id="ki-pop-publish" hidden={pop !== 'publish'} aria-labelledby="ki-pub-h">
            <h2 id="ki-pub-h" className="ki-pop-h" tabIndex={-1}>
              Auf der Website
            </h2>
            <p className="ki-text">
              Gespeicherte Freigaben, Ablehnungen und Bearbeitungen prüft der Workflow «Inhalte» und übernimmt sie nach main. Auf der Website erscheinen sie erst mit dem
              nächsten Datenlauf oder mit «Jetzt veröffentlichen».
            </p>
            {pop === 'publish' && (
              <RunButton
                kind="publish"
                label="Jetzt veröffentlichen"
                what="Startet den Datenlauf: Er rechnet den Export mit allen Textänderungen auf main neu, prüft ihn und lädt die Website hoch, wenn der Prüfbericht grün ist. Danach sind die Texte online."
                req={{ type: 'veroeffentlichen' }}
                session={session}
                lock={lock}
                onDone={refreshRuns}
                bare
                onCancel={() => {
                  setPop(null)
                  focusLater('ki-pop-btn-publish')
                }}
              />
            )}
          </div>
        </div>
      </header>
      <div className="ki-band on-brand rs-band">
        <section className="rs-hero" aria-labelledby="ki-h1">
          <div className="rs-hero-in">
            <div className="rs-kaps">
              <span className="rs-kap">KI-Texte</span>
              <span className="rs-upd">
                {data
                  ? `Stand ${when(data.generatedAt)} · Texte auf main${data.commit ? ` (${data.commit})` : ''}${data.configVersion ? ` · Texte-Regeln ${data.configVersion}` : ''}`
                  : 'wird geladen'}
              </span>
            </div>
            <div className="rs-title">
              <h1 id="ki-h1" className="rs-h1">
                Texte prüfen und freigeben
              </h1>
              <p className="rs-lead">Kurztext, Zusammenfassung und Einfache Sprache pro Geschäft, in Deutsch, Französisch und Italienisch.</p>
            </div>
            {data && (
              <div className="ki-seg" role="group" aria-label="Session">
                {scopes.map((o) => (
                  <button key={o.value} type="button" aria-pressed={session0 === o.value} title={o.name} onClick={() => update({ session: o.value, sub: '' })}>
                    {o.label}
                    {o.name ? <span className="ki-seg-sub"> · {o.name}</span> : null}
                  </button>
                ))}
              </div>
            )}
            {data && (
              <div className="ki-overview">
                <Bar counts={c} total={inScope.length} />
                <div className="ki-filters" role="group" aria-label="Filter">
                  <div className="ki-pills">
                    <button type="button" aria-pressed={!f.group} onClick={() => update({ group: '' })}>
                      <b>{inScope.length}</b> Alle<span className="ki-sr"> Geschäfte mit Abstimmung{session0 !== 'alle' && data.sessions[session0] ? ` in der ${data.sessions[session0]}` : ''}</span>
                    </button>
                    {GROUPS.filter((g) => g.always || c[g.key]).map((g) => (
                      <button key={g.key} type="button" aria-pressed={f.group === g.key} onClick={() => update({ group: f.group === g.key ? '' : g.key })}>
                        <i className={`ki-sw ki-c-${g.key}`} aria-hidden="true" />
                        <b>{c[g.key]}</b> {g.label}
                      </button>
                    ))}
                    <button type="button" aria-pressed={f.group === 'entwurf'} onClick={() => update({ group: f.group === 'entwurf' ? '' : 'entwurf' })}>
                      <i className="ki-sw ki-c-entwurf" aria-hidden="true" />
                      <b>{inDraftCount}</b> Im Entwurf
                    </button>
                  </div>
                  <div className="ki-ov-sel">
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
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      <div className={`ki-wrap ki-work${cur || !data ? ' is-detail' : ' is-list'}`} ref={workRef}>
        {data && (
          <Rail
            list={list}
            shown={shown}
            onMore={() => setShown(shown + PAGE)}
            all={session0 === 'alle'}
            data={data}
            cur={cur}
            draft={draft}
            submitted={submitted}
            q={filter.q}
            onQuery={(q) => update({ q })}
            onOpen={(b) => open(b, narrow)}
          />
        )}
        <main className="ki-biz" id="ki-biz" tabIndex={-1}>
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
          {data && !cur && !narrow && <p className="ki-empty">Kein Geschäft passt zu diesem Filter.</p>}
          {data && cur && (
            <Biz
              key={cur.id}
              b={cur}
              ctl={ctl}
              prev={prev}
              next={next}
              narrow={narrow}
              submittedAt={submitted[String(cur.id)] ?? null}
              sending={sending.includes(String(cur.id))}
              loadError={detailError?.id === cur.id ? detailError.text : null}
              onRetry={onRetry}
            />
          )}
        </main>
      </div>

      {/* Laden und Geladen für Screenreader: immer da, damit jede Änderung gemeldet wird (WCAG 4.1.3);
          Fehler stehen als role="alert" am Ort */}
      <p className="ki-sr" id="ki-load-live" role="status">
        {loadError || failed ? '' : !data || pending !== undefined ? 'KI-Texte werden geladen …' : loaded === curName && loaded ? `KI-Texte zu ${loaded} geladen.` : ''}
      </p>

      {/* Nicht übernommener Entwurf: gemeldet, sobald der Lauf rot endet oder nach dem Laden */}
      <p className="ki-sr" id="ki-kept-live" role="status">
        {data && keptShown.length > 0 ? `${plural(keptShown.length, 'gesendeter Entwurf', 'gesendete Entwürfe')} nicht bestätigt; zurückholen in der Leiste unten.` : ''}
      </p>

      <div className="ki-toast-live" role="status" aria-live="polite" aria-atomic="true">
        {toast && (
          <div
            className="ki-toast"
            key={toast.n}
            ref={toastRef}
            onPointerEnter={() => setToastHeld(true)}
            onPointerLeave={() => setToastHeld(false)}
            onFocus={() => setToastHeld(true)}
            onBlur={() => setToastHeld(false)}
          >
            <span>{toast.text}</span>
            {toast.undo && undo.length > 0 && (
              <button type="button" className="ki-btn ki-small" onClick={undoLast}>
                <Icon name="undo" />
                Rückgängig
              </button>
            )}
          </div>
        )}
      </div>

      <DraftBar
        size={size}
        draft={draft}
        byId={byId}
        open={showDraft}
        setOpen={(o) => {
          setShowDraft(o)
          if (o) setKeptOpen(null)
        }}
        kept={
          <>
            {sentStore.unsaved() && (
              <div className="ki-draft-warn">
                <p>
                  <strong>Nicht aufbewahrt:</strong> Der Browser konnte den gesendeten Entwurf nicht speichern. Seite offen lassen, bis er übernommen ist.
                </p>
              </div>
            )}
            {keptShown.length > 0 && data && (
              <Kept
                items={keptShown}
                draft={draft}
                byId={byId}
                open={keptOpen}
                setOpen={(key) => {
                  setKeptOpen(key)
                  if (key) setShowDraft(false)
                }}
                busy={recalling || reloading}
                onRecall={(e) => void onRecall(e)}
                onReload={onReload}
                onDelete={onDeleteKept}
              />
            )}
            {keptNext.length > 0 && (
              <p className="ki-small ki-save-why">
                Höchstens {MAX_SENT} gesendete Entwürfe bleiben im Browser. Beim nächsten Speichern fällt weg: Entwurf vom {keptNext.map((e) => when(e.at)).join(', ')}.
              </p>
            )}
          </>
        }
        status={status}
        server={server}
        labels={labels}
        undo={undo}
        onUndo={undoLast}
        onDiscard={() => {
          if (!change('Entwurf verworfen', () => ({}))) return
          setShowDraft(false)
          focusLater('ki-draft-what')
        }}
        onRemove={(b, what) => {
          if (what.type === 'biz') change(`${b.number ?? b.id}: ganz aus dem Entwurf genommen`, (d) => without(d, String(b.id)))
          else if (what.type === 'whole') change(`${b.number ?? b.id}: ganze Ablehnung zurückgenommen`, (d) => undoWhole(d, b, String(b.id) in wholeBefore ? wholeBefore[String(b.id)] : undefined))
          else if (what.type === 'action') change(`${b.number ?? b.id} · ${KIND_LABEL[what.kind]} aus dem Entwurf genommen`, (d) => clearAction(d, b, what.kind))
          else if (what.type === 'translate') change(`${b.number ?? b.id} · ${KIND_LABEL[what.kind]}: fr und it werden nicht neu übersetzt`, (d) => setTranslate(d, b, what.kind, false))
          else {
            const next = clearEdit(draft, b, what)
            change(`${b.number ?? b.id} · ${KIND_LABEL[what.kind]} ${what.lang}, Satz ${what.sentence}: Bearbeitung entfernt${trNote(next, b, what.kind)}`, () => next)
          }
        }}
        onOpen={(b, kind, target) => {
          setConfirmSave(false)
          open(b)
          if (kind) requestAnimationFrame(() => (target ? document.getElementById(target)?.focus() : jump(kind)))
        }}
        onSave={onSave}
        saveWait={saveWait}
        loose={confirmSave ? loose : []}
        onKeep={() => setConfirmSave(false)}
        running={(b) => !!started[runKey(runRequest(b, 'write'))] || String(b.id) in translating}
        progress={
          sent && !keptShown.some((k) => k.e.key === sent.key) ? (
            <Progress
              sent={sent}
              adopt={adopt}
              runsError={!!runs?.errors?.length}
              now={now}
              started={started}
              reloading={reloading}
              onReload={onReload}
              onHide={() => setSent(() => null)}
              publish={
                <RunButton
                  kind="publish"
                  label="Jetzt veröffentlichen"
                  what="Startet den Datenlauf: Er rechnet den Export mit allen Textänderungen auf main neu, prüft ihn und lädt die Website hoch, wenn der Prüfbericht grün ist. Danach sind die Texte online."
                  req={{ type: 'veroeffentlichen' }}
                  session={session}
                  lock={lock}
                  onDone={refreshRuns}
                  small
                />
              }
            />
          ) : null
        }
      />

      {data && cur && (
        <WholeDialog
          b={cur}
          open={askWhole}
          draft={draft}
          loose={looseIn((e) => e.id === cur.id)}
          onClose={() => {
            setAskWhole(false)
            focusLater('ki-whole-btn', 'ki-whole-btn-m')
          }}
          onConfirm={() => confirmWhole(cur)}
        />
      )}
      <HelpDialog open={help} onClose={() => setHelp(false)} shortcuts={shortcuts} setShortcuts={setShortcuts} />
    </div>
  )
}

// Knopf «Satz hinzufügen» einer Textart (Fokus nach Abbrechen oder Entfernen)
const addId = (id: number, kind: Kind) => `ki-add-${id}-${kind}`

function without<T>(x: Record<string, T>, key: string): Record<string, T> {
  const out = { ...x }
  delete out[key]
  return out
}

interface LooseItem {
  key: string
  b: Business
  kind: Kind
  text: string
  target: string
}

// Bedienung des Geschäfts: Daten, Entwurf und alle Aktionen (KiTexte hält den Zustand)
interface Ctl {
  data: KiData
  draft: Draft
  labels: Record<string, string>
  editing: Record<string, OpenEdit>
  showFacts: Record<string, boolean>
  lock: RunLock
  session: Session | null
  titleRef: RefObject<HTMLHeadingElement | null>
  translating: Record<string, Translating>
  onRun: () => void
  setLang: (b: Business, k: Kind, l: Lang, on: boolean) => void
  overrideLang: (b: Business, k: Kind, l: Lang, checks: string[], on: boolean) => void
  approveAll: (b: Business, k: Kind) => void
  reject: (b: Business, k: Kind) => void
  reset: (b: Business, k: Kind) => void
  clearKind: (b: Business, k: Kind) => void
  editOverride: (b: Business, k: Kind, l: Lang, checks: string[], on: boolean) => void
  setTranslate: (b: Business, k: Kind, on: boolean) => void
  startEdit: (b: Business, k: Kind, l: Lang, s: ShownSentence) => void
  addSentence: (b: Business, k: Kind) => void
  changeEdit: (e: OpenEdit) => void
  cancelEdit: (e: OpenEdit) => void
  commitEdit: (b: Business, e: OpenEdit) => void
  deleteSentence: (b: Business, e: OpenEdit) => void
  clearEdit: (b: Business, k: Kind, l: Lang, n: number) => void
  toggleFacts: (b: Business, k: Kind) => void
  askWhole: () => void
  undoWhole: (b: Business) => void
  resetWhole: (b: Business) => void
  undoResetWhole: (b: Business) => void
  jump: (k: Kind) => void
  go: (d: number) => void
  open: (b: Business | null, focus?: boolean) => void
  back: () => void
}

// --- Kopf: Stand der Freigabe ---------------------------------------------------------------------

function Bar({ counts: c, total }: { counts: Record<string, number>; total: number }) {
  const groups = GROUPS.filter((g) => g.always || c[g.key])
  const label = `Stand der Freigabe: ${groups.map((g) => `${g.label} ${c[g.key]} (${percent(c[g.key], total)} Prozent)`).join(', ')}`
  return (
    <div className="ki-ov-bar">
      <span className="ki-ov-h" aria-hidden="true">
        Stand der Freigabe
      </span>
      <div className="ki-bar" role="img" aria-label={label}>
        {GROUPS.map((g) =>
          c[g.key] ? <i key={g.key} className={`ki-c-${g.key}`} style={{ flexGrow: c[g.key] }} title={`${g.label}: ${c[g.key]} (${percent(c[g.key], total)} %)`} /> : null,
        )}
      </div>
    </div>
  )
}

// --- Liste als Leiste ---------------------------------------------------------------------------

function Marks({ b, draft }: { b: Business; draft: Draft }) {
  // Ohne Text: der Zustand des Geschäfts; im Zustand «ohne» mit Sätzen von Hand im Entwurf die Marken
  if ((b.state === 'ohne' && !(String(b.id) in draft)) || b.state === 'offen') return <Pill state={b.kinds.teaser.state} />
  return (
    <span className="ki-marks">
      {KINDS.map((k) => {
        const mode = kindMode(draft, b, k)
        const waits = waitsForTeaser(b, k)
        const st = mode === 'approve' ? 'hand' : mode === 'reject' ? 'abgelehnt' : mode === 'reset' ? 'reset' : waits ? 'wartet' : fileState(b, k)
        const text = mode ? `im Entwurf ${kindDraftText(draft, b, k, {}) ?? ''}` : waits ? WAITING_LABEL : STATE_LABEL[fileState(b, k)]
        return (
          <span key={k} className={`ki-mk ki-s-${st}${mode ? ' is-draft' : ''}`}>
            <span aria-hidden="true">{KIND_SHORT[k]}</span>
            <Icon name={GLYPH[st] ?? 'dash'} />
            <span className="ki-sr">
              {KIND_LABEL[k]}: {text}.
            </span>
          </span>
        )
      })}
    </span>
  )
}

function Rail({
  list,
  shown,
  onMore,
  all,
  data,
  cur,
  draft,
  submitted,
  q,
  onQuery,
  onOpen,
}: {
  list: Business[]
  shown: number
  onMore: () => void
  all: boolean
  data: KiData
  cur: Business | null
  draft: Draft
  submitted: Record<string, string>
  q: string
  onQuery: (q: string) => void
  onOpen: (b: Business) => void
}) {
  // ↑/↓ zwischen den Geschäften der Leiste
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    const items = [...document.querySelectorAll<HTMLButtonElement>('.ki-ri')]
    const at = items.indexOf(e.target as HTMLButtonElement)
    if (at < 0) return
    e.preventDefault()
    items[Math.max(0, Math.min(items.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))]?.focus()
  }
  return (
    <nav className="ki-rail" aria-label="Geschäfte">
      <div className="ki-rail-h">
        <p className="ki-rail-count" aria-live="polite">
          <b>{list.length}</b> {list.length === 1 ? 'Geschäft' : 'Geschäfte'} · was zu tun ist zuerst
        </p>
        <label className="ki-sr" htmlFor="ki-q">
          Nummer oder Titel suchen
        </label>
        <input id="ki-q" className="ki-search" type="search" placeholder="Nummer oder Titel suchen" value={q} onChange={(e) => onQuery(e.target.value)} />
      </div>
      {list.length > 0 ? (
        <ul className="ki-rlist" onKeyDown={onKey}>
          {list.slice(0, shown).map((b) => {
            const id = String(b.id)
            const n = (draft[id]?.actions.length ?? 0) + (draft[id]?.edits.length ?? 0)
            const tag = submitted[id] ? (
              <span className="ki-tag">übermittelt</span>
            ) : wholeInDraft(draft, b) ? (
              <span className="ki-tag is-draft is-reject">ganz abgelehnt</span>
            ) : n ? (
              <span className="ki-tag is-draft">Entwurf {n}</span>
            ) : null
            return (
              <li key={b.id}>
                <button type="button" id={`ki-row-${b.id}`} className="ki-ri" aria-current={cur?.id === b.id ? 'true' : undefined} onClick={() => onOpen(b)}>
                  <span className="ki-ri-top">
                    <span className="ki-ri-num">{b.number ?? b.id}</span>
                    {tag}
                  </span>
                  <span className="ki-ri-ttl" title={b.title ?? undefined}>
                    {b.title}
                  </span>
                  {all && (
                    <span className="ki-ri-sess">
                      {[...b.sessions]
                        .sort((x, y) => y - x)
                        .map((s) => data.sessions[String(s)] ?? s)
                        .join(', ')}
                    </span>
                  )}
                  <Marks b={b} draft={draft} />
                </button>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="ki-empty">Kein Geschäft passt zu diesem Filter.</p>
      )}
      {list.length > shown && (
        <button type="button" className="ki-btn ki-more" onClick={onMore}>
          Weitere zeigen ({list.length - shown})
        </button>
      )}
    </nav>
  )
}

// --- Laufknöpfe -------------------------------------------------------------------------------------

function RunButton({
  kind,
  label,
  srLabel,
  what,
  warn,
  req,
  session,
  lock,
  onDone,
  primary,
  small,
  bare,
  onCancel,
}: {
  kind: RunKind
  label: string
  // nur für Screenreader angehängt, z. B. die Textart: «fr und it neu übersetzen (Zusammenfassung)»
  srLabel?: string
  what: string
  warn?: string
  req: RunRequest
  session: Session | null
  lock: RunLock
  onDone: () => void
  primary?: boolean
  small?: boolean
  // ohne eigenen Knopf (im Popover «Jetzt veröffentlichen» des Kopfs): gleich die Bestätigung
  bare?: boolean
  onCancel?: () => void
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
  const shown = bare ? !locked : open && !locked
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
    <div className={`ki-run${small ? ' is-small' : ''}`}>
      {!bare && (
        <button
          type="button"
          className={`ki-btn${primary ? ' ki-primary' : ''}${small ? ' ki-small' : ''}`}
          aria-expanded={open}
          aria-controls={id}
          disabled={locked}
          aria-describedby={since ? `${id}-lock` : undefined}
          onClick={() => (setOpen(!open), setSt(null))}
        >
          {label}
          {srLabel ? <span className="ki-sr"> ({srLabel})</span> : null}
        </button>
      )}
      {since && (
        <p className="ki-small" id={`${id}-lock`}>
          {locked
            ? `Gestartet um ${stamp.format(new Date(since))}. Gesperrt, bis der Lauf unter «Letzte Läufe» fertig ist (dort «Aktualisieren») oder die Seite neu geladen wird, damit kein zweiter ${kind === 'publish' ? '' : 'bezahlter '}Lauf entsteht.`
            : `Der Lauf vom ${stamp.format(new Date(since))} ist fertig (Ergebnis unter «Letzte Läufe»).${kind === 'publish' ? '' : ' Den neuen Stand zeigt das Dashboard erst nach dem Website-Lauf, der danach folgt (einige Minuten); dann die Seite neu laden, vorher den Entwurf speichern oder verwerfen.'}`}
        </p>
      )}
      <div id={id} className="ki-confirm" hidden={!shown}>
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
          <button type="button" className="ki-btn" onClick={() => (bare ? onCancel?.() : setOpen(false))}>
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
    <section aria-labelledby="ki-runs-h" aria-busy={busy || undefined}>
      <div className="ki-card-top">
        <h2 id="ki-runs-h" className="ki-pop-h" tabIndex={-1}>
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

// --- Geschäft -----------------------------------------------------------------------------------

// Harter Befund: «hart» und sperrend; in dieser Textart und Sprache von Hand übersteuert:
// «übersteuert», sperrt dort nicht (overriddenIn, pro Textart gerechnet); im Entwurf übersteuert:
// «übersteuert · Entwurf» (Linie statt Füllung)
function Chip({ f, over, draftOver, labels, lang }: { f: Finding; over: boolean; draftOver?: boolean; labels: Record<string, string>; lang?: boolean }) {
  const hard = f.level === 'fail' && f.hard && !over && !draftOver
  const cls = draftOver ? 'is-over-draft' : `${f.level === 'fail' && !over ? 'is-fail' : 'is-warn'}${hard ? ' is-hard' : ''}${over ? ' is-overridden' : ''}`
  return (
    <li className={`ki-chip ${cls}`}>
      {hard && <span className="ki-hard">hart</span>}
      {over && <span className="ki-over">{labels.overridden || 'übersteuert'}</span>}
      {draftOver && <span className="ki-over">übersteuert · Entwurf</span>}
      <span className="ki-chip-name">{findingLabel(f, labels)}</span>
      {f.detail ? <span className="ki-chip-detail"> {f.detail}</span> : null}
      {f.source === 'ki' ? <span className="ki-chip-src"> · KI-Prüfung</span> : null}
      {lang && f.lang ? <span className="ki-chip-src"> · {f.lang}</span> : null}
    </li>
  )
}

// Solange die Sätze fehlen (b.details), stehen Kopf, Titel und Links schon da, darunter «werden geladen»
// oder der Fehler; danach bleiben dieselben Elemente stehen, auch der Fokus auf der Überschrift.
function Biz({
  b,
  ctl,
  prev,
  next,
  narrow,
  submittedAt,
  sending,
  loadError,
  onRetry,
}: {
  b: Business
  ctl: Ctl
  prev: Business | null
  next: Business | null
  narrow: boolean
  submittedAt: string | null
  sending: boolean // wird gerade übermittelt
  loadError: string | null
  onRetry: () => void
}) {
  const pending = b.details !== undefined
  const { data, draft, lock } = ctl
  const sessions = [...b.sessions].sort((x, y) => y - x).map((s) => data.sessions[String(s)] ?? String(s))
  // KI-Lauf für dieses Geschäft gestartet: Ändert er die Datei, lehnte der Workflow einen Entwurf
  // auf dem alten Stand ab; darum bis zum Neuladen nichts freigeben oder bearbeiten
  const runAt = lock.started[runKey(runRequest(b, 'write'))] ?? null
  // Gespeichert mit «fr und it danach neu übersetzen»: Die Übersetzung ändert die Datei danach,
  // darum ebenso bis zum Neuladen gesperrt, auch ohne Laufknöpfe
  const tr = ctl.translating[String(b.id)] ?? null
  const trKinds = tr ? tr.kinds.map((k) => `«${KIND_LABEL[k]}»`).join(', ') : ''
  const frozen = !!submittedAt || !!tr || sending
  const acting = canAct(b) && !frozen && !runAt
  // Sätze von Hand schreiben: auch im Zustand «ohne» (zu wenig amtlicher Text, Spec Handtext 4)
  const writing = canWrite(b) && !frozen && !runAt
  const handText = b.state === 'ohne' && canWrite(b)
  const inDraft = String(b.id) in draft
  const whole = wholeInDraft(draft, b)
  const fileRejected = kindsRejected(b)
  // «Ablehnung aufheben» steht im Entwurf: Band mit «Rückgängig» statt des Knopfs
  const unrejected = fileRejected && resetWholeInDraft(draft, b)
  const collapsed = whole || (fileRejected && !inDraft)
  const bizFindings = b.findings.filter((f) => f.kind == null && f.level === 'fail')
  const opts0 = approveOptions(draft, b, 'teaser', data.labels, data.hard)
  const blocked = blockedHint(opts0, data.labels)
  const headRef = useRef<HTMLDivElement>(null)
  // Höhe des klebenden Geschäftskopfs als --ki-bh: Kartenköpfe kleben darunter, scroll-padding
  useEffect(() => {
    const el = headRef.current
    if (!el) return
    const root = document.documentElement
    const set = () => root.style.setProperty('--ki-bh', `${Math.ceil(el.getBoundingClientRect().height)}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const wholeBtn = (id: string) =>
    acting && !whole && !unrejected ? (
      fileRejected ? (
        <button type="button" id={id} className="ki-btn ki-whole" disabled={pending} onClick={() => ctl.resetWhole(b)}>
          <Icon name="undo" />
          Ablehnung aufheben
        </button>
      ) : (
        <button type="button" id={id} className="ki-btn ki-danger ki-whole" disabled={pending} onClick={ctl.askWhole}>
          <Icon name="cross" />
          Ganzes Geschäft ablehnen
        </button>
      )
    ) : null
  const regen = canRegenerate(b) || KINDS.some((k) => canRegenerateKind(b, k))
  const textual = b.state !== 'offen' && b.state !== 'ohne'
  // Karten der Textarten: mit Text, oder ohne Text zum Schreiben von Hand
  const cards = textual || handText

  const head = (
    <div className="ki-bizhead" ref={headRef}>
      {narrow && (
        <button type="button" className="ki-navbtn ki-back" onClick={ctl.back}>
          <Icon name="left" />
          Liste
        </button>
      )}
      <h2 id="ki-biz-h" className="ki-biz-h" tabIndex={-1} ref={ctl.titleRef}>
        {b.number ?? b.id}
        <span className="ki-sr"> {b.title}</span>
      </h2>
      <span className="ki-bt" aria-hidden="true" title={b.title ?? undefined}>
        {b.title}
      </span>
      <span className="ki-nav">
        <button type="button" className="ki-navbtn" disabled={!prev} onClick={() => ctl.go(-1)} aria-label={`Voriges Geschäft${prev ? ` ${prev.number ?? prev.id}` : ''}`}>
          <Icon name="left" />
          <kbd aria-hidden="true">k</kbd>
        </button>
        <button type="button" className="ki-navbtn" disabled={!next} onClick={() => ctl.go(1)} aria-label={`Nächstes Geschäft${next ? ` ${next.number ?? next.id}` : ''}`}>
          <kbd aria-hidden="true">j</kbd>
          <Icon name="right" />
        </button>
      </span>
      <span className="ki-whole-d">{wholeBtn('ki-whole-btn')}</span>
    </div>
  )
  const intro = (
    <>
      <p className="ki-biz-title">{b.title}</p>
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
    </>
  )

  if (pending)
    return (
      <article className="ki-bizin is-pending" aria-labelledby="ki-biz-h">
        {head}
        <div className="ki-bizintro">
          {intro}
          <span className="ki-whole-m">{wholeBtn('ki-whole-btn-m')}</span>
        </div>
        {loadError ? (
          <div className="ki-note ki-note-error" role="alert">
            <p>
              <strong>KI-Texte nicht geladen:</strong> {loadError}
            </p>
            <button type="button" className="ki-btn ki-small" onClick={onRetry}>
              Noch einmal laden
            </button>
          </div>
        ) : (
          <p className="ki-empty">KI-Texte werden geladen …</p>
        )}
      </article>
    )

  return (
    <article className="ki-bizin" aria-labelledby="ki-biz-h">
      {head}

      <div className="ki-bizintro">
        {intro}

        {runAt && !submittedAt && canAct(b) && (
          <div className="ki-strip is-info">
            <p>
              KI-Lauf für dieses Geschäft gestartet um {stamp.format(new Date(runAt))}. Freigeben und Bearbeiten erst wieder nach dem nächsten Website-Lauf und Neuladen: Ändert der Lauf die
              Datei, lehnte der Workflow einen Entwurf auf dem alten Stand ab.
            </p>
          </div>
        )}
        {submittedAt && (
          <div className="ki-strip is-info">
            <p>
              <Icon name="draft" /> Übermittelt um {submittedAt}. Gesperrt, bis der neue Stand da ist (Leiste unten, «Neuen Stand laden»); so lehnt der Workflow nichts ab, weil sich die Datei
              inzwischen geändert hat.
              {tr && !tr.local ? (
                <>
                  {' '}
                  <b>fr und it werden danach neu übersetzt</b> ({trKinds}): Sobald «Inhalte» den Entwurf übernommen hat, startet ein Lauf «KI-Texte» für dieses Geschäft, Stand unter «Letzte
                  Läufe». Bis zum Neuladen der Seite gesperrt.
                </>
              ) : null}
              {tr?.local ? (
                <>
                  {' '}
                  <b>{TRANSLATE_LABEL}</b> ({trKinds}): Auf dem Hosting startete «Inhalte» danach einen Lauf «KI-Texte»; lokal Trockenlauf, keine Übersetzung.
                </>
              ) : null}
            </p>
          </div>
        )}
        {tr && !submittedAt && (
          <div className="ki-strip is-info">
            <p>
              <Icon name="draft" /> <b>{tr.local ? TRANSLATE_LABEL : 'fr und it werden neu übersetzt'}</b> ({trKinds}), gespeichert um {clock.format(new Date(tr.at))}
              {tr.local ? ' (lokal: Trockenlauf, keine Übersetzung)' : ': Lauf «KI-Texte» nach der Übernahme «Inhalte», Stand unter «Letzte Läufe»'}. Freigeben und Bearbeiten erst wieder nach
              dem Website-Lauf danach und Neuladen der Seite: Ändert die Übersetzung die Datei, lehnte der Workflow einen Entwurf auf dem alten Stand ab.
            </p>
          </div>
        )}
        {b.error && (
          <div className="ki-strip is-info">
            <p>
              {b.error}.{' '}
              {handText
                ? 'Die KI hat hier keinen Text geschrieben. Du kannst ihn von Hand schreiben; Belege markierst du im amtlichen Text.'
                : 'Die Pipeline schreibt keinen Text, damit sie nichts dazuerfinden muss.'}
            </p>
          </div>
        )}
        {whole && (
          <div className="ki-strip is-reject">
            <p>
              <Icon name="cross" /> <b>Im Entwurf: ganzes Geschäft abgelehnt.</b> Kurztext, Zusammenfassung und Einfache Sprache in de, fr und it. Vom Geschäft erscheint nichts auf der Website,
              und kein Modell schreibt die Texte von selbst neu.
            </p>
            <button type="button" id="ki-whole-undo" className="ki-btn" onClick={() => ctl.undoWhole(b)}>
              <Icon name="undo" />
              Rückgängig
            </button>
          </div>
        )}
        {unrejected && (
          <div className="ki-strip is-info">
            <p>
              <Icon name="undo" /> <b>Im Entwurf: Ablehnung aufgehoben.</b> {ALL_KINDS} gehen nach dem Speichern wieder an die automatische Prüfung.
            </p>
            {acting && (
              <button type="button" id="ki-reset-undo" className="ki-btn" onClick={() => ctl.undoResetWhole(b)}>
                <Icon name="undo" />
                Rückgängig<span className="ki-sr"> (Ablehnung bleibt)</span>
              </button>
            )}
          </div>
        )}
        {fileRejected && !whole && !unrejected && (
          <div className="ki-strip is-block">
            <p>
              <Icon name="cross" /> <b>Ganzes Geschäft abgelehnt</b> (alle drei Textarten von Hand). Es erscheint nichts. «Ablehnung aufheben» gibt die Texte wieder der automatischen Prüfung;
              «Von Grund auf neu schreiben lassen» (unten) schreibt alles neu.
            </p>
          </div>
        )}
        {(b.state === 'quelle' || (b.state === 'abgelehnt' && !fileRejected)) && (
          <div className="ki-strip is-block">
            <p>
              {b.state === 'quelle'
                ? 'Der amtliche Text hat sich geändert, nachdem hier von Hand eingegriffen wurde. Darum erscheint nichts, und kein Lauf schreibt das Geschäft von selbst neu. Hilft nur «Von Grund auf neu schreiben lassen» (unten).'
                : 'Das ganze Geschäft ist abgelehnt: Es erscheint nichts, und kein Modell schreibt es von selbst neu. Hilft nur «Von Grund auf neu schreiben lassen» (unten).'}
            </p>
          </div>
        )}
        {bizFindings.length > 0 && !collapsed && (
          <div className="ki-strip is-block">
            <p>
              <b>Befund am ganzen Geschäft</b> (gilt für alle Textarten):
            </p>
            <ul className="ki-chips">
              {bizFindings.map((x, i) => (
                <Chip key={i} f={x} over={false} labels={data.labels} lang />
              ))}
            </ul>
            {blocked && <p className="ki-small">{blocked}</p>}
          </div>
        )}
        <span className="ki-whole-m">{wholeBtn('ki-whole-btn-m')}</span>
        {cards && (
          <nav className="ki-jump" aria-label="Textarten">
            {KINDS.map((k, i) => {
              const mode = kindMode(draft, b, k)
              return (
                <a
                  key={k}
                  href={`#ki-card-${k}`}
                  onClick={(e) => {
                    e.preventDefault()
                    ctl.jump(k)
                  }}
                >
                  <kbd aria-hidden="true">{i + 1}</kbd>
                  {KIND_LABEL[k]}
                  {mode ? (
                    <DraftPill reject={mode === 'reject'}>Entwurf: {mode === 'approve' ? 'freigegeben' : mode === 'reject' ? 'abgelehnt' : 'aufgehoben'}</DraftPill>
                  ) : (
                    <KindPill b={b} kind={k} />
                  )}
                </a>
              )
            })}
          </nav>
        )}
      </div>

      {b.state === 'offen' ? (
        <div className="ki-strip is-info">
          <p>
            Noch kein KI-Text. Er kommt mit dem Rückstand{legislatureText(b) ? ` ${legislatureText(b)}` : ''}, Session für Session, oder einzeln über «Text schreiben lassen».
          </p>
          <RunButton
            kind="write"
            label="Text schreiben lassen"
            primary
            what="Startet einen KI-Lauf nur für dieses Geschäft. Die KI schreibt alle drei Textarten aus dem amtlichen Text, ein zweites Modell prüft sie. Was die Prüfungen erlauben, kommt direkt nach main."
            req={runRequest(b, 'write')}
            session={ctl.session}
            lock={lock}
            onDone={ctl.onRun}
          />
        </div>
      ) : (
        cards && KINDS.map((k) => <KindCard key={k} b={b} kind={k} ctl={ctl} acting={acting} writing={writing} collapsed={collapsed} frozen={frozen} />)
      )}

      {next && (
        <div className="ki-next">
          <button type="button" className="ki-btn ki-primary" onClick={() => ctl.go(1)}>
            Weiter zu {next.number ?? next.id}
            <Icon name="right" />
          </button>
        </div>
      )}

      <section className="ki-bizfoot" aria-labelledby="ki-bf-h">
        <h3 id="ki-bf-h" className="ki-h3">
          Läufe und Verlauf
        </h3>
        {!frozen && regen && inDraft && (
          <p className="ki-small">Laufknöpfe erst, wenn der Entwurf dieses Geschäfts gespeichert oder verworfen ist: Ein Lauf ändert die Datei, danach lehnte der Workflow den Entwurf ab.</p>
        )}
        {!frozen && regen && !inDraft && (
          <RunButton
            kind="regenerate"
            label="Von Grund auf neu schreiben lassen"
            what={
              canRegenerate(b)
                ? 'Schreibt dieses Geschäft von Grund auf neu, aus dem heutigen amtlichen Text. Alle Eingriffe von Hand (Freigaben, Ablehnungen, Bearbeitungen) fallen weg, der Verlauf bleibt; danach prüft das zweite Modell.'
                : 'Eine Textart ist von Hand abgelehnt; darum schreibt kein Lauf sie von selbst neu. Dieser Lauf schreibt das ganze Geschäft von Grund auf neu, aus dem heutigen amtlichen Text: Belegliste, alle Textarten, Übersetzung, danach prüft das zweite Modell.'
            }
            warn={
              canRegenerate(b)
                ? undefined
                : 'Neu geschrieben wird das ganze Geschäft, nicht nur diese Textart. Alle Freigaben und Ablehnungen von Hand in diesem Geschäft fallen weg, auch die der anderen Textarten, und ebenso alle Bearbeitungen. Der Verlauf bleibt.'
            }
            req={runRequest(b, 'regenerate')}
            session={ctl.session}
            lock={lock}
            onDone={ctl.onRun}
          />
        )}
        {acting && !regen && textual && <p className="ki-small">«Von Grund auf neu schreiben lassen» erscheint, sobald eine Textart abgelehnt und gespeichert ist (nach dem nächsten Website-Lauf).</p>}
        {b.history.length > 0 && (
          <details className="ki-hist-d">
            <summary>Verlauf ({b.history.length})</summary>
            <ul className="ki-hist">
              {b.history.map((h, i) => (
                <li key={i}>
                  <b>{h.what}</b>
                  {h.date ? ` · ${when(h.date)}` : ''}
                  {h.detail ? ` · ${h.detail}` : ''}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
    </article>
  )
}

// --- Karte pro Textart ----------------------------------------------------------------------------

// Zustand der Textart in der Datei, für die Anzeige: im Zustand «ohne» hat keine Textart einen Satz
// («fehlt»); was der Entwurf daraus macht, sagt der Zustand im Entwurf daneben
function fileState(b: Business, kind: Kind, lang?: Lang): KindState {
  if (b.state === 'ohne') return 'fehlt'
  return lang ? b.kinds[kind].langs[lang] : b.kinds[kind].state
}

function KindCard({ b, kind, ctl, acting, writing, collapsed, frozen }: { b: Business; kind: Kind; ctl: Ctl; acting: boolean; writing: boolean; collapsed: boolean; frozen: boolean }) {
  const { data, draft, labels } = ctl
  const k = b.kinds[kind]
  const label = KIND_LABEL[kind]
  const rk = intervention(b, kind)
  const mode = kindMode(draft, b, kind)
  const dtext = kindDraftText(draft, b, kind, labels)
  const opts = approveOptions(draft, b, kind, labels, data.hard)
  const allLangs = acting && mode !== 'reject' && mode !== 'reset' ? approveAllLangs(draft, b, kind, data.hard) : []
  const hand = handLangs(b, kind)
  const stale = rk?.status === 'approved' ? (rk.languages ?? []).filter((l) => !hand.includes(l)) : []
  const on = rk?.date ? ` am ${when(rk.date)}` : ''
  const notes: string[] = []
  if (rk?.status === 'rejected') notes.push(`von Hand abgelehnt${on}`)
  else if (rk?.status === 'approved') {
    notes.push(hand.length ? `von Hand freigegeben${on} (${langList(hand)})` : `Freigabe von Hand${on}`)
    if (stale.length) notes.push(`ohne Wirkung in ${langList(stale)} (Text seither geändert oder harte Regel)`)
  }
  const kept = overrideText(k.overridden, labels)
  if (kept) notes.push(`harte Regel übersteuert: ${kept}`)
  if (rk?.edited?.length) notes.push(`bearbeitet (${langList(rk.edited)})`)
  if (k.online === true) notes.push('auf der Website')
  if (k.online === false && (k.state === 'freigegeben' || k.state === 'hand')) notes.push('noch nicht auf der Website')
  const rows = Math.max(0, ...LANGS.map((l) => shownSentences(draft, b, kind, l).length))
  // Bearbeiten im Satz und «Satz hinzufügen» (de): nicht bei abgelehnter Textart (Datei oder
  // Entwurf) und nicht bei Aufheben; im Zustand «ohne» nur so (writing ohne acting)
  const editable = writing && rk?.status !== 'rejected' && mode !== 'reject' && mode !== 'reset'
  const adding = editable ? (ctl.editing[openKey({ id: b.id, kind, lang: 'de', n: ADD_SENTENCE })] ?? null) : null
  const addN = nextSentence(draft, b, kind, 'de')
  // Zeilen mit neuem Satz in de: fr und it entstehen per Übersetzung
  const deAdded = new Set(addedEdits(draft, b, kind, 'de').map((e) => e.sentence))
  const trOn = translateOn(draft, b, kind)
  const noTeaser = kind === 'teaser' && editable && keptSentences(draft, b, kind, 'de') === 0
  const factsOpen = !!ctl.showFacts[`${b.id}:${kind}`]
  const rw = rewriteOption(b, kind, labels)
  // fr bzw. it stehen noch auf einer älteren deutschen Fassung (kinds[K].translateDue), etwa nach
  // einer gescheiterten Übersetzung: Knopf «fr und it neu übersetzen» (force translate)
  const due = retranslateLangs(b, kind)
  const inDraft = String(b.id) in draft
  const prev = b.previous?.[kind]
  const laterRuns = [rw?.allowed ? '«Neu schreiben lassen»' : '', due.length ? `«${retranslateLabel(due)}»` : ''].filter(Boolean)
  const blocked = blockedHint(opts, labels)
  const kindBlocked = blocked && LANGS.some((l) => opts[l].hard.some((f) => f.check === 'quote_not_found' && f.kind != null)) ? blocked : null
  // Sperrt nur der Kurztext: Grund durch «Zum Kurztext» ersetzt, weitere Gründe bleiben
  const waiting = waitsForTeaser(b, kind)
  const why = whyBesidesTeaser(b, kind)
  const toTeaser = waiting && !collapsed

  return (
    <section className={`ki-kcard${mode ? ` is-${mode}` : ''}${collapsed ? ' is-collapsed' : ''}`} id={`ki-card-${kind}`} aria-labelledby={`ki-card-h-${kind}`}>
      <div className="ki-kcard-h">
        <div className="ki-kcard-state">
          <h3 id={`ki-card-h-${kind}`} tabIndex={-1}>
            {label}
          </h3>
          <div className="ki-st">
            <KindPill b={b} kind={kind} />
            {mode && dtext && (
              <>
                <span className="ki-arrow" aria-hidden="true">
                  →
                </span>
                <DraftPill reject={mode === 'reject'}>
                  <Icon name="draft" />
                  Entwurf: {dtext}
                </DraftPill>
              </>
            )}
          </div>
          {(notes.length > 0 || why.length > 0 || toTeaser) && (
            <p className="ki-st-note">
              {[why.length && !collapsed ? why.join(' · ') : '', ...notes].filter(Boolean).join(' · ')}
              {toTeaser && (
                <>
                  {why.length || notes.length ? ' · ' : ''}
                  <button type="button" className="ki-linkbtn ki-small" onClick={() => ctl.jump('teaser')}>
                    Zum Kurztext
                  </button>
                </>
              )}
            </p>
          )}
        </div>
        {(acting || (writing && mode)) && !collapsed && (
          <div className="ki-kcard-act">
            {acting && mode !== 'reject' && mode !== 'reset' && allLangs.length > 0 && (
              <button type="button" id={`ki-aa-${kind}`} className="ki-btn ki-primary" onClick={() => ctl.approveAll(b, kind)}>
                <Icon name="check" />
                {allLangs.length === LANGS.length ? 'Alle freigeben' : `Freigeben: ${langList(allLangs)}`}
                <span className="ki-sr"> ({label})</span>
              </button>
            )}
            {mode && (
              <button type="button" id={`ki-ck-${kind}`} className="ki-btn" onClick={() => ctl.clearKind(b, kind)}>
                <Icon name="undo" />
                Rückgängig<span className="ki-sr"> ({label} aus dem Entwurf nehmen)</span>
              </button>
            )}
            {acting && mode !== 'reject' && mode !== 'reset' && rk?.status !== 'rejected' && (
              <button type="button" id={`ki-rj-${kind}`} className="ki-btn ki-danger" onClick={() => ctl.reject(b, kind)}>
                <Icon name="cross" />
                Ablehnen<span className="ki-sr"> ({label})</span>
              </button>
            )}
            {acting && rk && mode !== 'reset' && mode !== 'reject' && (
              <button type="button" className="ki-btn" onClick={() => ctl.reset(b, kind)}>
                Eingriff aufheben<span className="ki-sr"> ({label})</span>
              </button>
            )}
          </div>
        )}
      </div>

      {!collapsed && (
        <div className="ki-kcard-b">
          {mode === 'reject' && (
            <div className="ki-strip is-reject">
              <p>
                <Icon name="cross" /> «{label}» erscheint nie, und kein Modell schreibt die Textart später neu.{kind === 'teaser' ? <b> {TEASER_REJECT}</b> : null}
              </p>
            </div>
          )}
          {mode === 'reset' && (
            <div className="ki-strip is-info">
              <p>Die Freigabe oder Ablehnung von Hand für «{label}» fällt weg; es gilt wieder die automatische Prüfung.</p>
            </div>
          )}
          {acting && rk?.status === 'rejected' && mode !== 'reset' && (
            <p className="ki-small">Abgelehnt: Zum Bearbeiten zuerst «Eingriff aufheben» speichern. Neu schreiben lässt sich eine abgelehnte Textart nur mit dem ganzen Geschäft (unten).</p>
          )}
          {acting && mode !== 'reject' && mode !== 'reset' && kindBlocked && <p className="ki-small ki-warn">{kindBlocked}</p>}
          {waiting && mode !== 'reject' && mode !== 'reset' && (
            <p className="ki-small">
              Alle Sprachen sind freigegeben. Die Textart erscheint aber frühestens, wenn der Kurztext freigegeben ist.{acting ? ' Freigeben oder Ablehnen hier hebt die Sperre nicht auf.' : ''}
            </p>
          )}
          {noTeaser && (
            <p className="ki-small ki-warn">
              Ohne Kurztext erscheint vom Geschäft nichts auf der Website, auch nicht Zusammenfassung und Einfache Sprache. Zuerst den Kurztext schreiben.
            </p>
          )}
          {rows > 0 || editable || LANGS.some((l) => opts[l].hard.length) ? (
            <>
              <div className="ki-lgrid">
                <span className="ki-sp" aria-hidden="true" />
                {LANGS.map((l) => (
                  <LangHead key={l} b={b} kind={kind} lang={l} o={opts[l]} ctl={ctl} acting={acting} writing={editable} mode={mode} />
                ))}
              </div>
              {rows > 0 || adding ? (
                <ol className="ki-rows" aria-label={`${label}, Sätze in de, fr und it`}>
                  {Array.from({ length: rows }, (_, i) => (
                    <li key={i} className="ki-srow">
                      <span className="ki-sn" aria-hidden="true">
                        {i + 1}
                      </span>
                      {LANGS.map((l) => (
                        <SentCell
                          key={l}
                          b={b}
                          kind={kind}
                          lang={l}
                          s={shownSentences(draft, b, kind, l)[i]}
                          ctl={ctl}
                          editable={editable}
                          factsOpen={factsOpen}
                          fromDe={l !== 'de' && deAdded.has(i + 1) ? (trOn ? 'entsteht per Übersetzung aus de' : 'ohne Übersetzung bleibt dieser Satz leer') : null}
                        />
                      ))}
                    </li>
                  ))}
                  {adding && (
                    <li className="ki-srow is-add">
                      <span className="ki-sn" aria-hidden="true">
                        {addN}
                      </span>
                      <div className="ki-cell is-editing is-add">
                        <span className="ki-ltag">de</span>
                        <EditForm
                          b={b}
                          e={adding}
                          n={addN}
                          added
                          last={false}
                          draft={draft}
                          onChange={ctl.changeEdit}
                          onCancel={() => ctl.cancelEdit(adding)}
                          onCommit={() => ctl.commitEdit(b, adding)}
                          onDelete={() => ctl.cancelEdit(adding)}
                        />
                      </div>
                    </li>
                  )}
                </ol>
              ) : (
                <p className="ki-small">Kein Text in dieser Textart.</p>
              )}
              {editable && !adding && (
                <div className="ki-addrow">
                  <button type="button" id={addId(b.id, kind)} className="ki-btn ki-small" onClick={() => ctl.addSentence(b, kind)}>
                    <Icon name="plus" />
                    Satz hinzufügen<span className="ki-sr"> ({label}, de, Satz {addN})</span>
                  </button>
                  <span className="ki-hint">in de; fr und it entstehen per Übersetzung</span>
                </div>
              )}
              {rows > 0 && (
                <p className="ki-card-note">
                  <button type="button" className="ki-linkbtn" aria-expanded={factsOpen} onClick={() => ctl.toggleFacts(b, kind)}>
                    {factsOpen ? 'Belege ausblenden' : 'Belege mit Zitat zeigen'}
                  </button>
                  {editable ? <span> · Satz anklicken zum Bearbeiten</span> : null}
                </p>
              )}
            </>
          ) : (
            <p className="ki-small">Kein Text in dieser Textart.</p>
          )}
        </div>
      )}

      {!collapsed && !frozen && (rw || due.length > 0 || (prev && prev.length > 0)) && (
        <div className="ki-kcard-f">
          {inDraft && laterRuns.length > 0 && <p className="ki-small">{laterRuns.join(' und ')} erst, wenn der Entwurf dieses Geschäfts gespeichert oder verworfen ist.</p>}
          {rw?.allowed && !inDraft && (
            <RunButton
              kind="rewrite"
              label="Neu schreiben lassen"
              small
              what={`Nur dieses Geschäft geht an die KI, und nur «${label}» wird neu geschrieben, mit den Befunden als Hinweis (zuerst deutsch, dann neu übersetzt). Freigegebene Textarten bleiben, wie sie sind. Übernommen wird der neue Text nur, wenn danach mehr freigegeben ist.`}
              req={runRequest(b, 'rewrite', [kind])}
              session={ctl.session}
              lock={ctl.lock}
              onDone={ctl.onRun}
            />
          )}
          {rw && !rw.allowed && <p className="ki-small">«Neu schreiben lassen» geht hier nicht: {rw.reason}</p>}
          {due.length > 0 && !inDraft && (
            <RunButton
              kind="translate"
              label={retranslateLabel(due)}
              srLabel={label}
              small
              what={`In ${due.join(' und ')} fehlt noch die Übersetzung der heutigen deutschen Fassung. Läuft die Übersetzung nach dem Speichern noch (unter «Letzte Läufe»), warte sie ab und lade die Seite danach neu. Sonst hat sie nicht geklappt: Die KI übersetzt «${label}» in ${due.join(' und ')} neu, Satz für Satz aus de, nur für dieses Geschäft. Die deutsche Fassung bleibt, wie sie ist. Von Hand bearbeitetes fr oder it bleibt auch. Eine Freigabe von Hand in einer neu übersetzten Sprache verfällt. Danach laufen die Regeln neu; die KI-Prüfung gibt in fr und it nur Hinweise.`}
              req={runRequest(b, 'translate', [kind])}
              session={ctl.session}
              lock={ctl.lock}
              onDone={ctl.onRun}
            />
          )}
          {prev && prev.length > 0 && (
            <details className="ki-prev">
              <summary>Wortlaut vor dem Neuschreiben (de)</summary>
              <ol>
                {prev.map((s, i) => (
                  <li key={i} lang="de">
                    {s.text}
                  </li>
                ))}
              </ol>
            </details>
          )}
        </div>
      )}
    </section>
  )
}

// Kopf einer Sprachspalte: Zustand der Datei → Zustand im Entwurf, Schalter, Übersteuern
function LangHead({
  b,
  kind,
  lang,
  o,
  ctl,
  acting,
  writing,
  mode,
}: {
  b: Business
  kind: Kind
  lang: Lang
  o: ApproveOption
  ctl: Ctl
  acting: boolean
  writing: boolean // Sätze schreiben (Bearbeiten, «Satz hinzufügen»), auch im Zustand «ohne»
  mode: ReturnType<typeof kindMode>
}) {
  const { draft, labels } = ctl
  const fileSt = fileState(b, kind, lang)
  // Sprache ohne Satz (in der Datei und im Entwurf), die sich von Hand schreiben lässt: de mit
  // «Satz hinzufügen», fr und it per Übersetzung aus de
  const noText = writing && keptSentences(draft, b, kind, lang) === 0 && !o.emptied
  const dr = langDraft(draft, b, kind, lang)
  const key = `${b.id}:${kind}:${lang}`
  const on = langOn(draft, b, kind, lang)
  // «Text fehlt» zeigt hier schon der Zustand; mit einem neuen Satz gilt der Befund nicht mehr
  const stillMissing = (f: Finding) => !(f.check === 'missing_text' && writing && (noText || addedEdits(draft, b, kind, lang).length > 0))
  const own = b.findings.filter((f) => f.sentence == null && f.kind === kind && (f.lang == null || f.lang === lang) && stillMissing(f))
  const rules = draftOverride(draft, b, kind, lang)
  const ruleNames = (checks: readonly string[]) => checks.map((c) => labels[c] || c).join(', ')
  const bizQuote = b.findings.some((f) => f.level === 'fail' && f.kind == null && NO_OVERRIDE.includes(f.check))
  const looseHard = o.hard.some((f) => f.kind == null && !NO_OVERRIDE.includes(f.check))
  const hintId = `ki-h-${key}`
  let ctl0: ReactNode = null
  if (noText && lang !== 'de') {
    ctl0 = (
      <p className="ki-hint">
        {translateOn(draft, b, kind)
          ? 'entsteht per Übersetzung aus de'
          : translateOffered(draft, b, kind)
            ? `bleibt ohne Text: «${TRANSLATE_LABEL}» ist bei de abgewählt`
            : 'entsteht per Übersetzung, sobald de einen Satz hat'}
      </p>
    )
  } else if (noText) ctl0 = <p className="ki-hint">noch ohne Satz: unten «Satz hinzufügen»</p>
  else if (!acting && !(writing && o.viaEdit)) ctl0 = null
  else if (mode === 'reject') ctl0 = <p className="ki-hint">wird mit der Textart abgelehnt</p>
  else if (mode === 'reset') ctl0 = <p className="ki-hint">zurück zur automatischen Prüfung</p>
  else if (o.viaEdit) {
    const note = langNote(o, rules, labels)
    ctl0 = o.emptied ? (
      <p className="ki-hint is-hard">
        alle Sätze gelöscht: ohne Text in {lang} erscheint «{KIND_LABEL[kind]}» in keiner Sprache{kind === 'teaser' ? ', und vom Geschäft erscheint nichts' : ''}; nichts freizugeben
      </p>
    ) : (
      <>
        <p className="ki-hint">freigegeben durch die Bearbeitung</p>
        {lang === 'de' && translateOffered(draft, b, kind) && (
          <div className="ki-translate">
            <label className="ki-check">
              <input type="checkbox" checked={translateOn(draft, b, kind)} aria-describedby={`ki-tr-${b.id}-${kind}`} onChange={(e) => ctl.setTranslate(b, kind, e.target.checked)} />
              <span>
                {TRANSLATE_LABEL}
                <span className="ki-sr"> ({KIND_LABEL[kind]})</span>
              </span>
            </label>
            <p className="ki-hint" id={`ki-tr-${b.id}-${kind}`}>
              {TRANSLATE_HINT}
            </p>
          </div>
        )}
        {canOverride(o) && (
          <label className="ki-check">
            <input type="checkbox" checked={o.checks.some((c) => rules.includes(c))} onChange={(e) => ctl.editOverride(b, kind, lang, o.checks, e.target.checked)} />
            <span>
              harte Regel übersteuern<span className="ki-sr"> ({lang})</span>
              <small>gilt für: {ruleNames(o.checks)}; steht sofort im Entwurf</small>
            </span>
          </label>
        )}
        {note && <p className="ki-hint">{note}</p>}
      </>
    )
  } else if (o.approved) {
    const keptOver = b.kinds[kind].overridden[lang] ?? []
    ctl0 = <p className="ki-hint">gilt schon (von Hand){keptOver.length ? ` · übersteuert: ${ruleNames(keptOver)}` : ''}. Aufheben nur mit «Eingriff aufheben».</p>
  } else if (!o.allowed) {
    ctl0 = <p className="ki-hint is-hard">{bizQuote && o.blocked.length ? 'gesperrt durch den Befund am ganzen Geschäft (oben)' : o.reason}</p>
  } else if (o.needsOverride) {
    // Häkchen statt Rückfrage (Entscheid vom 21.12.2026): wirkt sofort im Entwurf
    const overOn = langOverridden(draft, b, kind, lang, o)
    const left = o.checks.filter((c) => !rules.includes(c))
    ctl0 = (
      <>
        <label className="ki-check">
          <input type="checkbox" id={`ki-sw-${key}`} checked={overOn} aria-describedby={hintId} onChange={(e) => ctl.overrideLang(b, kind, lang, o.checks, e.target.checked)} />
          <span>
            harte Regel übersteuern<span className="ki-sr"> ({lang})</span>
            {/* aria-hidden: die Regeln liest der Hinweis (aria-describedby) schon vor */}
            <small aria-hidden="true">gilt für: {ruleNames(o.checks)}; gibt {lang} von Hand frei, steht sofort im Entwurf</small>
          </span>
        </label>
        <p className={overOn ? 'ki-hint' : 'ki-hint is-hard'} id={hintId}>
          {overOn ? (
            `von Hand freigegeben · übersteuert: ${ruleNames(o.checks)} (im Entwurf)`
          ) : on && left.length ? (
            // Übersteuern von früher im Entwurf, seither ein neuer harter Befund: die Freigabe
            // steht noch im Entwurf, gilt aber nicht; neu ankreuzen übersteuert alle aktuellen Regeln
            <>
              neuer harter Befund: {ruleNames(left)}; {lang} steht noch im Entwurf, wird so nicht erscheinen. Neu ankreuzen übersteuert alle: {ruleNames(o.checks)} ·{' '}
              <button type="button" className="ki-linkbtn ki-small" onClick={() => ctl.overrideLang(b, kind, lang, o.checks, false)}>
                zurücknehmen<span className="ki-sr"> ({lang})</span>
              </button>
            </>
          ) : (
            `hart: ${ruleNames(o.checks)}. Irrt die Regel nicht, den Satz bearbeiten${rewriteOption(b, kind, labels)?.allowed ? ' oder neu schreiben lassen' : ''}.`
          )}
          {looseHard ? ' Ein harter Befund ohne Textart (etwa in einem Beleg) gilt erst als übersteuert, wenn die Textart in allen Sprachen von Hand freigegeben ist und ihn in jeder übersteuert.' : ''}
        </p>
      </>
    )
  } else {
    ctl0 = (
      <>
        <button type="button" id={`ki-sw-${key}`} className="ki-lsw" aria-pressed={on} onClick={() => ctl.setLang(b, kind, lang, !on)}>
          <span className="ki-box" aria-hidden="true">
            <Icon name="check" />
          </span>
          <span className="ki-sr">{lang} </span>
          {fileSt === 'freigegeben' ? 'von Hand freigeben' : 'freigeben'}
        </button>
        {!on && fileSt === 'freigegeben' && <p className="ki-hint">gilt schon (automatisch); von Hand schützt vor späteren Befunden</p>}
        {/* nur noch bei veralteten Daten: Übersteuern im Entwurf, der harte Befund ist seither weg */}
        {on && dr && dr.over.length > 0 && (
          <p className="ki-hint">
            übersteuert: {ruleNames(dr.over)} ·{' '}
            <button type="button" className="ki-linkbtn ki-small" onClick={() => ctl.setLang(b, kind, lang, false)}>
              zurücknehmen<span className="ki-sr"> ({lang})</span>
            </button>
          </p>
        )}
      </>
    )
  }
  const draftLabel = dr ? (dr.state === 'reset' ? 'automatisch' : dr.state === 'abgelehnt' ? 'abgelehnt' : dr.state === 'fehlt' ? 'fehlt (ohne Satz)' : 'von Hand freigegeben') : null
  // fr und it bei «fr und it danach neu übersetzen»: was mit dieser Sprache geschieht
  const trHint =
    (acting || writing) && !noText && lang !== 'de' && translateOn(draft, b, kind)
      ? translateKeeps(draft, b, kind, lang)
        ? 'bleibt: von Hand bearbeitet, wird nicht neu übersetzt'
        : `wird danach aus de neu übersetzt${on || handValid(b, kind, lang) ? '; die Freigabe von Hand verfällt dabei' : ''}`
      : null
  return (
    <div className={`ki-lhead${dr?.state === 'hand' ? ' is-draft' : ''}`} lang="de">
      <div className="ki-lname">
        <b>{lang}</b>
        <Pill state={fileSt} />
        {draftLabel && (
          <>
            <span className="ki-arrow" aria-hidden="true">
              →
            </span>
            <span className="ki-sr">im Entwurf: </span>
            <DraftPill reject={dr?.state === 'abgelehnt' || dr?.state === 'fehlt'}>{draftLabel}</DraftPill>
          </>
        )}
      </div>
      <div className="ki-lctl">
        {ctl0}
        {trHint && <p className="ki-hint ki-tr-hint">{trHint}</p>}
      </div>
      {own.length > 0 && (
        <ul className="ki-chips" aria-label={`Befunde ohne Satz (${lang})`}>
          {own.map((x, i) => (
            <Chip key={i} f={x} over={overriddenIn(b, x, kind, lang)} draftOver={!overriddenIn(b, x, kind, lang) && rules.includes(x.check)} labels={labels} />
          ))}
        </ul>
      )}
    </div>
  )
}

// Satz in einer Sprache: der Satz selbst ist der Knopf zum Bearbeiten. fromDe: Zeile mit neuem Satz
// in de, hier ohne Satz (fr, it): was mit der Sprache geschieht
function SentCell({
  b,
  kind,
  lang,
  s,
  ctl,
  editable,
  factsOpen,
  fromDe,
}: {
  b: Business
  kind: Kind
  lang: Lang
  s: ShownSentence | undefined
  ctl: Ctl
  editable: boolean
  factsOpen: boolean
  fromDe?: string | null
}) {
  const { labels, draft } = ctl
  if (!s)
    return (
      <div className="ki-cell is-empty">
        <span className="ki-ltag">{lang}</span>
        <p className="ki-stext">{fromDe ? <span className="ki-fromde">{fromDe}</span> : '–'}</p>
      </div>
    )
  const key = openKey({ id: b.id, kind, lang, n: s.n })
  const open = ctl.editing[key]
  if (open && editable)
    return (
      <div className="ki-cell is-editing">
        <span className="ki-ltag">{lang}</span>
        <EditForm
          b={b}
          e={open}
          n={s.n}
          added={s.added}
          draft={draft}
          last={!s.added && shownSentences(draft, b, kind, lang).every((x) => x.deleted || x.n === s.n)}
          onChange={ctl.changeEdit}
          onCancel={() => ctl.cancelEdit(open)}
          onCommit={() => ctl.commitEdit(b, open)}
          onDelete={() => ctl.deleteSentence(b, open)}
        />
      </div>
    )
  const own = s.added ? [] : sentenceFindings(b, kind, lang, s.n)
  const over = draftOverride(draft, b, kind, lang)
  const changed = s.edited || s.deleted || s.added
  const body = s.deleted ? <del>{s.text}</del> : s.text
  return (
    <div className={`ki-cell${s.edited || s.added ? ' is-edited' : ''}${s.deleted ? ' is-deleted' : ''}`}>
      <span className="ki-ltag">{lang}</span>
      {editable ? (
        <button type="button" id={`ki-s-${key}`} className="ki-stext" lang={lang} onClick={() => ctl.startEdit(b, kind, lang, s)}>
          <span className="ki-sr" lang="de">
            {s.added ? 'Neuen ' : ''}Satz {s.n} ({lang}) bearbeiten:{' '}
          </span>
          {body}
          <span className="ki-pen">
            <Icon name="pen" />
          </span>
        </button>
      ) : (
        <p className="ki-stext" lang={lang}>
          {body}
        </p>
      )}
      {changed && (
        <p className="ki-before">
          <span className="ki-mark">{s.deleted ? 'wird gelöscht' : s.added ? 'neu, von Hand' : 'bearbeitet'}</span>
          {s.edited && s.original && (
            <span>
              vorher: <del lang={lang}>{s.original.text}</del>
            </span>
          )}
          {editable && (
            <button type="button" className="ki-linkbtn ki-small" onClick={() => ctl.clearEdit(b, kind, lang, s.n)}>
              {s.added ? 'entfernen' : 'zurücknehmen'}
              <span className="ki-sr">
                {' '}
                ({s.added ? 'neuer ' : ''}Satz {s.n}, {lang})
              </span>
            </button>
          )}
        </p>
      )}
      {own.length > 0 && (
        <ul className={`ki-chips${changed ? ' is-stale' : ''}`} aria-label={`Befunde zu Satz ${s.n} (${lang})`}>
          {changed && <li className="ki-chip-note">galt für den alten Satz; die Regeln laufen nach dem Speichern neu:</li>}
          {own.map((x, i) => (
            <Chip key={i} f={x} over={overriddenIn(b, x, kind, lang)} draftOver={!changed && !overriddenIn(b, x, kind, lang) && over.includes(x.check)} labels={labels} />
          ))}
        </ul>
      )}
      <p className="ki-facts">
        {s.facts.length ? (
          s.facts.map((id) => {
            const f = factOf(draft, b, id)
            return (
              <span key={id} className={`ki-fact${f?.isNew ? ' is-new' : ''}`} title={f?.quote ?? 'Beleg fehlt in der Liste'}>
                {id}
                {f?.isNew ? <span className="ki-sr"> (neu, von dir markiert)</span> : null}
              </span>
            )
          })
        ) : (
          <span className="ki-nofact">ohne Beleg</span>
        )}
      </p>
      {factsOpen && s.facts.length > 0 && (
        <div className="ki-quotes">
          {s.facts.map((id) => {
            const f = factOf(draft, b, id)
            return (
              <p key={id}>
                <b>{id}</b> <span lang={quoteLang(f ?? undefined)}>{f?.quote ?? 'Beleg fehlt in der Liste'}</span>
                {f?.field ? <small> · {fieldLabel(f.field)}</small> : null}
                {f?.isNew ? <small> · neu, von dir markiert</small> : null}
              </p>
            )
          })}
        </div>
      )}
    </div>
  )
}

// Eintrag in der Auswahl «Belege»: Beleg der Datei, neuer Beleg im Entwurf oder Markierung in diesem
// Feld (noch nicht im Entwurf)
interface FactChoice {
  id: string // Id der Bearbeitung (f…, n… oder mark:…)
  ref: string // gezeigte Nummer
  quote: string
  field?: string | null
  lang?: string | null
  isNew: boolean
}

function EditForm({
  b,
  e,
  n,
  added,
  draft,
  last,
  onChange,
  onCancel,
  onCommit,
  onDelete,
}: {
  b: Business
  e: OpenEdit
  n: number // Satznummer (bei «Satz hinzufügen» die nächste freie)
  added: boolean // neuer Satz (hinten angehängt), nicht aus der Datei
  draft: Draft
  last: boolean // einziger Satz, der in dieser Sprache bleibt
  onChange: (e: OpenEdit) => void
  onCancel: () => void
  onCommit: () => void
  onDelete: () => void
}) {
  const area = useRef<HTMLTextAreaElement>(null)
  const markBtn = useRef<HTMLButtonElement>(null)
  const id = useId()
  const [srcOpen, setSrcOpen] = useState(false)
  useEffect(() => {
    const el = area.current
    if (!el) return
    el.focus()
    el.setSelectionRange(el.value.length, el.value.length)
  }, [])
  const marks = e.marks ?? []
  const refs = markRefs(draft, b, marks, e.facts)
  // Belegliste des Geschäfts, neue Belege des Entwurfs, Markierungen dieses Felds; Ids, die der Satz
  // nennt, aber keine Liste kennt, zum Abwählen dazu
  const all: FactChoice[] = [
    ...Object.entries(b.facts).map(([fid, f]) => ({ id: fid, ref: fid, quote: f.quote ?? f.statement ?? '', field: f.field, lang: f.lang, isNew: false })),
    ...draftFacts(draft, b).map((f) => ({ id: f.ref, ref: f.ref, quote: f.quote, field: f.field, lang: 'de', isNew: true })),
    ...marks.map((m) => ({ id: m.key, ref: refs[m.key] ?? 'neu', quote: m.quote, field: m.field, lang: 'de', isNew: true })),
  ]
  for (const x of e.facts) if (!all.some((c) => c.id === x)) all.push({ id: x, ref: x, quote: 'Beleg fehlt in der Belegliste', isNew: false })
  const clean = e.text.replace(/\s+/g, ' ').trim()
  const toggle = (fid: string, on: boolean) => onChange({ ...e, facts: on ? [...e.facts.filter((y) => y !== fid), fid] : e.facts.filter((y) => y !== fid) })
  // Markierte Stelle als Beleg: dieselbe Stelle wie ein Beleg der Datei, ein neuer Beleg oder eine
  // Markierung gibt deren Id (angehakt); sonst eine neue Markierung, sofort angehakt
  const mark = (field: string, quote: string): string => {
    const q = cleanQuote(quote)
    const known = matchFact(draft, b, field, q)
    if (known) {
      if (!e.facts.includes(known)) toggle(known, true)
      return `Dieselbe Stelle wie Beleg ${known}: angehakt.`
    }
    const same = marks.find((m) => m.field === field && normalizeQuote(m.quote) === normalizeQuote(q))
    if (same) {
      if (!e.facts.includes(same.key)) toggle(same.key, true)
      return 'Schon markiert: angehakt.'
    }
    const picked = [...e.facts.filter(isMarkKey), 'mark:probe']
    const probe: Mark = { key: 'mark:probe', field, quote: q }
    const ref = markRefs(draft, b, [...marks, probe], picked)['mark:probe']
    if (!ref) return `Höchstens ${MAX_NEW_FACTS} neue Belege pro Geschäft.`
    const key = `mark:${Math.max(0, ...marks.map((m) => Number(m.key.slice(5)) || 0)) + 1}`
    onChange({ ...e, marks: [...marks, { key, field, quote: q }], facts: [...e.facts, key] })
    return `Als neuer Beleg ${ref} übernommen und angehakt.`
  }
  const what = added ? `Neuer Satz ${n} (${e.lang}) ${KIND_GEN[e.kind]}` : `Satz ${n} (${e.lang}) ${KIND_GEN[e.kind]} bearbeiten`
  return (
    <div
      className={`ki-edit${srcOpen ? ' is-wide' : ''}`}
      onKeyDown={(ev) => {
        if (ev.key === 'Escape') {
          ev.preventDefault()
          onCancel()
        } else if (ev.key === 'Enter' && (ev.metaKey || ev.ctrlKey)) {
          ev.preventDefault()
          if (clean) onCommit()
        }
      }}
    >
      <label className="ki-edit-label" htmlFor={`ki-ta-${openKey(e)}`}>
        {what}
      </label>
      <textarea
        id={`ki-ta-${openKey(e)}`}
        ref={area}
        lang={e.lang}
        value={e.text}
        rows={3}
        onChange={(ev) => onChange({ ...e, text: ev.target.value.replace(/\n/g, ' ') })}
        aria-describedby={`${id}-len ${id}-keys`}
      />
      <p className="ki-small" id={`${id}-len`}>
        {[...clean].length} Zeichen
      </p>
      <fieldset className="ki-factpick">
        <legend>Belege</legend>
        {all.length ? (
          all.map((c) => (
            <label key={c.id} className={c.isNew ? 'is-new' : undefined}>
              <input type="checkbox" checked={e.facts.includes(c.id)} onChange={(ev) => toggle(c.id, ev.target.checked)} />
              <span>
                <b>{c.ref}</b>
                {c.isNew ? <span className="ki-newtag">neu, von dir markiert</span> : null} <span lang={quoteLang(c)}>{c.quote}</span>
                {c.isNew && c.field ? <small> · {fieldLabel(c.field)}</small> : null}
              </span>
            </label>
          ))
        ) : (
          <p className="ki-small">Keine Belege in der Liste.</p>
        )}
      </fieldset>
      <button
        type="button"
        ref={markBtn}
        className="ki-btn ki-small"
        aria-expanded={srcOpen}
        aria-controls={`${id}-src`}
        onClick={() => setSrcOpen(!srcOpen)}
      >
        <Icon name="mark" />
        {srcOpen ? 'Amtlichen Text schliessen' : 'Stelle im amtlichen Text markieren'}
      </button>
      {srcOpen && (
        <SourcePanel
          id={`${id}-src`}
          b={b}
          draft={draft}
          marks={marks}
          refs={refs}
          onMark={mark}
          onClose={() => {
            setSrcOpen(false)
            requestAnimationFrame(() => markBtn.current?.focus())
          }}
        />
      )}
      {!e.facts.length && <p className="ki-hint is-hard">Ohne Beleg sperrt die harte Regel «Satz ohne Beleg»; ist der Befund neu, lässt er sich nach dem nächsten Website-Lauf übersteuern.</p>}
      <p className="ki-hint">
        Zählt als Prüfung: {e.lang} gilt danach als von Hand freigegeben, ein bisheriges Übersteuern fällt weg. Die Regeln laufen nach dem Speichern neu.
        {added && e.lang === 'de' ? ` fr und it entstehen per Übersetzung («${TRANSLATE_LABEL}», vorgewählt).` : ''}
        {' Im Mittelpunkt steht die Sache: Namen von Ratsmitgliedern nur, wenn sie dazugehören (etwa die Urheberin oder der Urheber); ein Name erscheint danach als Hinweis.'}
      </p>
      <div className="ki-row">
        <button type="button" className="ki-btn ki-primary ki-small" disabled={!clean} onClick={onCommit}>
          Übernehmen
        </button>
        <button type="button" className="ki-btn ki-small" onClick={onCancel}>
          Abbrechen
        </button>
        {e.n !== ADD_SENTENCE && (
          <button type="button" className="ki-btn ki-danger ki-small" onClick={onDelete} aria-describedby={last ? `${id}-last` : undefined}>
            {added ? 'Satz entfernen' : 'Satz löschen'}
          </button>
        )}
      </div>
      {last && (
        <p className="ki-hint" id={`${id}-last`}>
          Letzter Satz in {e.lang}: Ohne Satz erscheint «{KIND_LABEL[e.kind]}» in keiner Sprache{e.kind === 'teaser' ? ', und vom Geschäft erscheint nichts' : ''} (Regel «Text fehlt»). Eine Freigabe von {e.lang} im Entwurf fällt dann weg.
        </p>
      )}
      <p className="ki-hint" id={`${id}-keys`}>
        ⌘↵ bzw. Ctrl+Enter übernimmt, Esc bricht ab
      </p>
    </div>
  )
}

// Auswahl im amtlichen Text: Feld und Zitat, oder was fehlt
type Pick = { field: string; quote: string; problem: string | null } | { field: null; quote: ''; problem: string }

// Panel «Stelle im amtlichen Text markieren» in der Bearbeitung (kein Modal, Spec Handtext 4): der
// amtliche Text der neusten Session des Geschäfts, Feld für Feld (api/quelle, beim ersten Öffnen
// geladen, danach im Speicher). Bestehende Belege sind unterlegt. Markieren mit Maus oder Finger
// innerhalb eines Feldes, dann «Markierung als Beleg übernehmen»; für Tastatur und Screenreader
// darunter «Zitat einfügen» mit Feldwahl. Geprüft wird wie in der Pipeline (quoteProblem).
function SourcePanel({
  id,
  b,
  draft,
  marks,
  refs,
  onMark,
  onClose,
}: {
  id: string
  b: Business
  draft: Draft
  marks: Mark[]
  refs: Record<string, string | null>
  onMark: (field: string, quote: string) => string
  onClose: () => void
}) {
  const session = newestSession(b)
  const [res, setRes] = useState<SourceResult | null>(null)
  const [pick, setPick] = useState<Pick | null>(null)
  // Ergebnis von «übernehmen» in einem Status, der immer da ist; n wechselt mit jeder Meldung, damit
  // auch dieselbe Meldung noch einmal angesagt wird
  const [said, setSaid] = useState<{ n: number; text: string; at: 'mark' | 'paste' } | null>(null)
  const [paste, setPaste] = useState('')
  const [pasteField, setPasteField] = useState('')
  const textRef = useRef<HTMLDivElement>(null)
  const uid = useId()
  useEffect(() => {
    let on = true
    loadSource(session).then((r) => on && setRes(r))
    return () => {
      on = false
    }
  }, [session])
  const fields = useMemo(() => (res?.ok ? sourceFields(res.file.businesses[String(b.id)]).map(([k, v]) => [k, v.normalize('NFC')] as [string, string]) : []), [res, b.id])
  const texts = useMemo(() => Object.fromEntries(fields), [fields])
  // Auswahl verfolgen: nur Auswahlen, die im Text des Panels beginnen oder enden; ein Klick
  // daneben (etwa auf den Knopf) lässt die letzte Auswahl stehen
  useEffect(() => {
    const on = () => {
      const root = textRef.current
      const sel = getSelection()
      if (!root || !sel || !sel.rangeCount) return
      const r = sel.getRangeAt(0)
      const inside = (x: Node) => root.contains(x)
      const fieldOf = (x: Node) => (x instanceof Element ? x : x.parentElement)?.closest<HTMLElement>('[data-field]') ?? null
      if (r.collapsed) {
        if (inside(r.startContainer)) setPick(null)
        return
      }
      if (!inside(r.startContainer) && !inside(r.endContainer)) return
      const a = fieldOf(r.startContainer)
      const z = fieldOf(r.endContainer)
      if (!a || a !== z || !inside(a)) {
        setPick({ field: null, quote: '', problem: 'Nur innerhalb eines Feldes markieren.' })
        return
      }
      const field = a.dataset.field ?? ''
      const quote = cleanQuote(sel.toString())
      setPick({ field, quote, problem: quoteProblem(texts[field], field, quote) })
    }
    document.addEventListener('selectionchange', on)
    return () => document.removeEventListener('selectionchange', on)
  }, [texts])
  const ok = !!pick && pick.field !== null && !pick.problem
  const say = (text: string, at: 'mark' | 'paste') => setSaid((x) => ({ n: (x?.n ?? 0) + 1, text, at }))
  const take = () => {
    // Knopf nur aria-disabled: ein Klick ohne gültige Markierung sagt, was fehlt
    if (!pick || pick.field === null || pick.problem) {
      say(pick?.problem ?? 'Zuerst eine Stelle im amtlichen Text markieren.', 'mark')
      return
    }
    say(onMark(pick.field, pick.quote), 'mark')
    getSelection()?.removeAllRanges()
    setPick(null)
  }
  const pasteFieldNow = pasteField && pasteField in texts ? pasteField : (fields[0]?.[0] ?? '')
  const takePaste = () => {
    const problem = quoteProblem(texts[pasteFieldNow], pasteFieldNow, paste)
    if (problem) {
      say(problem, 'paste')
      return
    }
    say(onMark(pasteFieldNow, paste), 'paste')
    setPaste('')
  }
  // Im Feld «Zitat einfügen» übernehmen Enter und ⌘↵/Ctrl+Enter das Zitat (es hat keine
  // Zeilenumbrüche), nicht den ganzen Satz der Bearbeitung
  const pasteKeys = (ev: React.KeyboardEvent<HTMLElement>, plain: boolean) => {
    if (ev.key !== 'Enter' || ev.nativeEvent.isComposing || (!plain && !ev.metaKey && !ev.ctrlKey)) return
    ev.preventDefault()
    ev.stopPropagation()
    takePaste()
  }
  // Unterlegt: Belege der Datei (deutsche Zitate), neue Belege im Entwurf, Markierungen hier
  const known: { label: string; field: string; quote: string; isNew: boolean }[] = [
    ...Object.entries(b.facts)
      .filter(([, f]) => f.field && f.quote && (f.lang == null || f.lang === 'de'))
      .map(([fid, f]) => ({ label: fid, field: f.field as string, quote: f.quote as string, isNew: false })),
    ...draftFacts(draft, b).map((f) => ({ label: f.ref, field: f.field, quote: f.quote, isNew: true })),
    ...marks.map((m) => ({ label: refs[m.key] ?? 'neu', field: m.field, quote: m.quote, isNew: true })),
  ]
  // Hinweis zur Auswahl, ohne aria-live (er wechselt bei jeder Bewegung der Auswahl); der Knopf
  // nennt ihn als Beschreibung, das Ergebnis meldet der Status darunter
  let hint = 'Eine Stelle im amtlichen Text markieren (mit Maus oder Finger, innerhalb eines Feldes).'
  if (pick?.problem) hint = pick.problem
  else if (pick && pick.field !== null) hint = `Markiert ${fieldIn(pick.field)}: «${pick.quote}» (${[...pick.quote].length} Zeichen).`
  return (
    <section
      className="ki-src"
      id={id}
      aria-labelledby={`${uid}-h`}
      onKeyDown={(ev) => {
        // Esc schliesst zuerst das Panel, nicht die ganze Bearbeitung
        if (ev.key !== 'Escape') return
        ev.preventDefault()
        ev.stopPropagation()
        onClose()
      }}
    >
      <div className="ki-src-top">
        <h4 id={`${uid}-h`} className="ki-src-h">
          Amtlicher Text (de)
        </h4>
        <button type="button" className="ki-btn ki-small" onClick={onClose}>
          Schliessen<span className="ki-sr"> (amtlicher Text)</span>
        </button>
      </div>
      {!res && (
        <p className="ki-hint" aria-busy="true">
          Amtlicher Text wird geladen …
        </p>
      )}
      {res && (!res.ok || !fields.length) && (
        <p className="ki-hint">{res.ok || res.missing ? 'Amtlicher Text noch nicht da (entsteht beim nächsten Website-Lauf).' : `Amtlicher Text nicht geladen: ${res.error}`}</p>
      )}
      {fields.length > 0 && (
        <>
          <div className="ki-src-text" ref={textRef}>
            {fields.map(([field, text]) => (
              <div key={field} className="ki-src-field">
                <h5 className="ki-src-fh">{fieldLabel(field)}</h5>
                <div className="ki-src-body" data-field={field} lang="de">
                  {highlight(
                    text,
                    known.filter((k) => k.field === field),
                  )}
                </div>
              </div>
            ))}
          </div>
          <div className="ki-src-act">
            <button
              type="button"
              className="ki-btn ki-primary ki-small"
              aria-disabled={!ok}
              aria-describedby={`${uid}-hint`}
              onMouseDown={(ev) => ev.preventDefault()}
              onClick={take}
            >
              <Icon name="check" />
              Markierung als Beleg übernehmen
            </button>
            <p className="ki-hint" id={`${uid}-hint`}>
              {hint}
            </p>
            <p className="ki-hint ki-src-said" role="status">
              {said?.at === 'mark' && <span key={said.n}>{said.text}</span>}
            </p>
          </div>
          <div className="ki-src-paste" onKeyDown={(ev) => pasteKeys(ev, false)}>
            <p className="ki-hint" id={`${uid}-pastehint`}>
              Oder per Tastatur: Feld wählen, Zitat aus dem amtlichen Text einfügen, mit Enter übernehmen. Geprüft wird wie bei der Markierung.
            </p>
            <label className="ki-field">
              <span className="ki-src-fl">Feld</span>
              <select value={pasteFieldNow} onChange={(ev) => setPasteField(ev.target.value)}>
                {fields.map(([k]) => (
                  <option key={k} value={k}>
                    {fieldLabel(k)}
                  </option>
                ))}
              </select>
            </label>
            <label className="ki-edit-label" htmlFor={`${uid}-paste`}>
              Zitat einfügen
            </label>
            <textarea
              id={`${uid}-paste`}
              lang="de"
              rows={2}
              value={paste}
              aria-describedby={`${uid}-pastehint`}
              onChange={(ev) => setPaste(ev.target.value)}
              onKeyDown={(ev) => pasteKeys(ev, true)}
            />
            <div className="ki-row">
              <button type="button" className="ki-btn ki-small" onClick={takePaste}>
                Zitat prüfen und als Beleg übernehmen
              </button>
            </div>
            <p className="ki-hint ki-src-said" role="status">
              {said?.at === 'paste' && <span key={said.n}>{said.text}</span>}
            </p>
          </div>
        </>
      )}
    </section>
  )
}

// Feldtext mit unterlegten Belegen (gleiche Vergleichsform wie die Prüfung, findQuote). Die Nummer
// steht als Zeichen am Ende der Stelle (CSS, data-refs), nicht im Text, damit eine Markierung den
// Wortlaut nicht verändert.
function highlight(text: string, facts: { label: string; quote: string; isNew: boolean }[]): ReactNode {
  const spans = facts.flatMap((f) => {
    const at = findQuote(text, f.quote)
    return at ? [{ ...f, from: at[0], to: at[1] }] : []
  })
  if (!spans.length) return text
  const cuts = [...new Set([0, text.length, ...spans.flatMap((x) => [x.from, x.to])])].sort((x, y) => x - y)
  const out: ReactNode[] = []
  for (let i = 0; i + 1 < cuts.length; i++) {
    const [from, to] = [cuts[i], cuts[i + 1]]
    const on = spans.filter((x) => x.from <= from && x.to >= to)
    const piece = text.slice(from, to)
    if (!on.length) {
      out.push(piece)
      continue
    }
    const ends = on.filter((x) => x.to === to).map((x) => x.label)
    out.push(
      <mark key={from} className={`ki-src-mark${on.every((x) => x.isNew) ? ' is-new' : ''}`} data-refs={ends.length ? ends.join(', ') : undefined}>
        {piece}
      </mark>,
    )
  }
  return out
}

// --- Dialoge --------------------------------------------------------------------------------------

// Natives <dialog> mit showModal: Fokus bleibt im Dialog, Esc schliesst. Erster Fokus auf dem
// Element mit data-autofocus (React setzt für autoFocus kein Attribut, showModal nähme sonst das erste)
function Modal({ open, onClose, labelledBy, children, className }: { open: boolean; onClose: () => void; labelledBy: string; children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) {
      d.showModal()
      d.querySelector<HTMLElement>('[data-autofocus]')?.focus()
    }
    if (!open && d.open) d.close()
  }, [open])
  return (
    <dialog ref={ref} className={`ki-dialog${className ? ` ${className}` : ''}`} aria-labelledby={labelledBy} onClose={onClose}>
      {open ? children : null}
    </dialog>
  )
}

function WholeDialog({ b, open, draft, loose, onClose, onConfirm }: { b: Business; open: boolean; draft: Draft; loose: number; onClose: () => void; onConfirm: () => void }) {
  const lost: string[] = []
  for (const k of KINDS) {
    const a = draftAction(draft, b, k)
    if (a?.action === 'approve') lost.push(`Freigabe ${KIND_GEN[k]} im Entwurf (${langList(a.languages)})`)
    if (a?.action === 'reset') lost.push(`«Eingriff aufheben» ${KIND_GEN[k]} im Entwurf`)
    const iv = intervention(b, k)
    if (iv?.status === 'approved') lost.push(`Freigabe von Hand ${KIND_GEN[k]}${iv.date ? ` vom ${when(iv.date)}` : ''}`)
  }
  const eds = draftEdits(draft, b).length
  if (eds) lost.push(`${plural(eds, 'Bearbeitung', 'Bearbeitungen')} im Entwurf`)
  if (loose) lost.push(`${plural(loose, 'offenes Feld', 'offene Felder')} mit nicht übernommener Bearbeitung (Rückgängig öffnet ${loose === 1 ? 'es' : 'sie'} wieder)`)
  const already = KINDS.filter((k) => intervention(b, k)?.status === 'rejected')
  return (
    <Modal open={open} onClose={onClose} labelledBy="ki-dw-h">
      <h2 id="ki-dw-h">{b.number ?? b.id} ganz ablehnen?</h2>
      <p className="ki-dsub">{b.title}</p>
      <ul>
        <li>
          Kurztext, Zusammenfassung und Einfache Sprache werden in de, fr und it abgelehnt
          {already.length ? ` (${already.map((k) => KIND_LABEL[k]).join(', ')} schon in der Datei)` : ''}.
        </li>
        <li>Vom Geschäft erscheint nichts auf der Website. Kein Modell schreibt die Texte von selbst neu.</li>
        {lost.length > 0 && <li>Es fallen weg: {lost.join('; ')}.</li>}
      </ul>
      <p className="ki-small">
        Geht zuerst in den Entwurf. Rückgängig bis zum Speichern hier am Geschäft oder in der Leiste unten; danach mit «Ablehnung aufheben» oder «Von Grund auf neu schreiben lassen».
      </p>
      <div className="ki-row">
        <button type="button" className="ki-btn ki-danger-solid" onClick={onConfirm}>
          <Icon name="cross" />
          Ganzes Geschäft ablehnen
        </button>
        <button type="button" className="ki-btn" data-autofocus onClick={onClose}>
          Abbrechen
        </button>
      </div>
    </Modal>
  )
}

function HelpDialog({ open, onClose, shortcuts, setShortcuts }: { open: boolean; onClose: () => void; shortcuts: boolean; setShortcuts: (on: boolean) => void }) {
  return (
    <Modal open={open} onClose={onClose} labelledBy="ki-dh-h">
      <h2 id="ki-dh-h">Tastenkürzel</h2>
      <dl className="ki-keys">
        <dt>
          <kbd>j</kbd> <kbd>k</kbd>
        </dt>
        <dd>nächstes bzw. voriges Geschäft</dd>
        <dt>
          <kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd>
        </dt>
        <dd>zu Kurztext, Zusammenfassung, Einfache Sprache</dd>
        <dt>
          <kbd>⌘Z</kbd> / <kbd>Ctrl+Z</kbd>
        </dt>
        <dd>Rückgängig: letzter Schritt im Entwurf (nicht in einem Textfeld)</dd>
        <dt>
          <kbd>↑</kbd> <kbd>↓</kbd>
        </dt>
        <dd>in der Liste: Geschäft wählen, Enter öffnet</dd>
        <dt>
          <kbd>⌘↵</kbd> / <kbd>Ctrl+Enter</kbd>
        </dt>
        <dd>Bearbeitung übernehmen</dd>
        <dt>
          <kbd>Esc</kbd>
        </dt>
        <dd>Bearbeitung oder Rückfrage abbrechen, Fenster schliessen, am Handy zurück zur Liste</dd>
        <dt>
          <kbd>?</kbd>
        </dt>
        <dd>diese Hilfe</dd>
      </dl>
      <label className="ki-check">
        <input type="checkbox" checked={shortcuts} onChange={(e) => setShortcuts(e.target.checked)} />
        <span>
          Kürzel mit einer Taste (j, k, 1 bis 3, ?) an
          <small>Ausschalten, wenn sie mit einer Spracheingabe oder einem Hilfsmittel kollidieren. Gilt bis zum Neuladen.</small>
        </span>
      </label>
      <p className="ki-small">Kein Kürzel für «Speichern»: Speichern startet einen Workflow und soll nie aus Gewohnheit passieren.</p>
      <div className="ki-row">
        <button type="button" className="ki-btn ki-primary" data-autofocus onClick={onClose}>
          Schliessen
        </button>
      </div>
    </Modal>
  )
}

// --- Entwurf und Fortschritt ----------------------------------------------------------------------

type StepState = 'done' | 'run' | 'fail' | 'wait' | 'skip'

function Progress({
  sent,
  adopt,
  runsError,
  now,
  started,
  reloading,
  onReload,
  onHide,
  publish,
}: {
  sent: Sent
  adopt: RunInfo | null
  runsError: boolean
  now: number
  started: Record<string, string>
  reloading: boolean
  onReload: () => void
  onHide: () => void
  publish: ReactNode
}) {
  const age = now - Date.parse(sent.at)
  // Schritt 2 aus GET api/laeufe (Lauf «Inhalte» seit dem Speichern); lokal nur Trockenlauf
  let s2: StepState = 'run'
  let t2 = 'Workflow «Inhalte», meist 5 bis 10 Min.'
  const trText = sent.translate.length ? ` · danach übersetzt «KI-Texte» fr und it neu (${sent.translate.join(', ')}), Stand unter «Letzte Läufe»` : ''
  if (sent.local) {
    s2 = 'skip'
    t2 = `lokal: Trockenlauf, kein Workflow${sent.translate.length ? ', keine Übersetzung' : ''}`
  } else if (!adopt) {
    t2 = runsError ? 'Stand unter «Letzte Läufe» nicht lesbar' : age < 3 * MIN ? 'wartet auf den Start …' : 'noch nicht unter «Letzte Läufe»; dort nachsehen'
  } else if (adopt.state === 'wartet') t2 = 'wartet auf den Start …'
  else if (adopt.state === 'läuft') t2 = 'läuft … meist 5 bis 10 Min.'
  else if (adopt.state === 'erfolgreich') {
    s2 = 'done'
    t2 = `nach main übernommen${trText}`
  } else {
    s2 = 'fail'
    // «Inhalte» kann auch nach dem Commit rot enden
    t2 = `${adopt.state}: bitte nachsehen, ob der Entwurf übernommen ist.`
  }
  const ready = s2 === 'done' || s2 === 'skip'
  // Schritt 3: Den Website-Lauf nach «Inhalte» zeigt api/laeufe nicht; erst «Neuen Stand laden» sieht ihn
  const s3: StepState = sent.loaded ? 'done' : ready ? 'run' : 'wait'
  const t3 = sent.loaded ? `geladen (Stand ${when(sent.loaded)})` : ready ? 'Website-Lauf nach «Inhalte», einige Minuten; dann «Neuen Stand laden»' : 'Website-Lauf baut das Dashboard neu'
  const pub = started.datenlauf && Date.parse(started.datenlauf) >= Date.parse(sent.at) ? started.datenlauf : null
  const s4: StepState = pub ? 'run' : 'wait'
  const t4 = pub ? `Datenlauf gestartet um ${clock.format(new Date(pub))}, etwa 10 bis 20 Min.; Stand unter «Letzte Läufe»` : 'mit dem nächsten Datenlauf (Zeitplan) oder «Jetzt veröffentlichen»'
  const steps: [string, string, StepState][] = [
    ['Übermittelt', `${clock.format(new Date(sent.at))} · ${plural(sent.ids.length, 'Geschäft', 'Geschäfte')}${sent.local ? ' (Trockenlauf)' : ''}`, 'done'],
    ['Übernommen', t2, s2],
    ['Neuer Stand', t3, s3],
    ['Auf der Website', t4, s4],
  ]
  const curStep = steps.findIndex(([, , s]) => s !== 'done' && s !== 'skip')
  const at = curStep < 0 ? 3 : curStep
  const WORD: Record<StepState, string> = { done: 'erledigt', run: 'läuft', fail: 'fehlgeschlagen', wait: 'wartet', skip: 'entfällt' }
  return (
    <div className="ki-prog">
      <ol className="ki-steps" aria-label="Stand der Übermittlung">
        {steps.map(([title, text, st], i) => (
          <li key={title} className={`is-${st}${i === at ? ' is-cur' : ''}`}>
            <span className="ki-step-n" aria-hidden="true">
              {st === 'done' ? <Icon name="check" /> : st === 'fail' ? <Icon name="cross" /> : i + 1}
            </span>
            <span>
              {i === at && <span className="ki-stepof">Schritt {i + 1} von 4: </span>}
              <b>{title}</b>
              <span className="ki-sr"> ({WORD[st]})</span>
              <small>
                {text}
                {i === 1 && st === 'fail' && adopt?.url ? (
                  <>
                    {' '}
                    <a href={adopt.url} rel="noopener noreferrer" target="_blank">
                      Lauf auf GitHub<span className="ki-sr"> (neues Fenster)</span>
                    </a>
                  </>
                ) : null}
              </small>
            </span>
          </li>
        ))}
      </ol>
      <div className="ki-prog-act">
        {ready && !sent.loaded && (
          <button type="button" className="ki-btn ki-primary ki-small" disabled={reloading} onClick={onReload}>
            {reloading ? 'Wird geladen …' : 'Neuen Stand laden'}
          </button>
        )}
        {ready && publish}
        <button type="button" className="ki-btn ki-small" onClick={onHide}>
          Ausblenden<span className="ki-sr"> (Stand der Übermittlung)</span>
        </button>
      </div>
      {sent.message && <p className="ki-prog-msg">{sent.message}</p>}
    </div>
  )
}

// Gesendete Entwürfe, deren Lauf rot endete oder deren Stand unbekannt ist: zurückholen, ansehen
// (Texte zum Kopieren, auch auf altem Stand) oder löschen
interface KeptItem {
  e: SentDraft
  state: SentState
  url: string | null
}
const LEFT_TEXT: Record<LeftWhy, string> = {
  geändert: 'Datei inzwischen geändert; Text unter «Ansehen»',
  'im Entwurf': 'schon im Entwurf',
  'KI-Lauf': 'KI-Lauf gestartet',
  gesendet: 'noch in einem anderen gesendeten Entwurf',
}

function Kept({
  items,
  draft,
  byId,
  open,
  setOpen,
  busy,
  onRecall,
  onReload,
  onDelete,
}: {
  items: KeptItem[]
  draft: Draft
  byId: (id: string) => Business | null
  open: string | null
  setOpen: (key: string | null) => void
  busy: boolean
  onRecall: (e: SentDraft) => void
  onReload: () => void
  onDelete: (k: KeptItem) => void
}) {
  const [ask, setAsk] = useState<string | null>(null)
  return (
    <div className="ki-draft-warn ki-kept" role="group" aria-label="Gesendete Entwürfe">
      {items.map((k) => {
        const { e, state, url } = k
        const size = draftSize(e.draft)
        const name = `Entwurf vom ${when(e.at)}`
        const back = Object.keys(e.draft).every((id) => id in draft && sentStore.isTaken(e.key, id))
        const sr = <span className="ki-sr"> ({name})</span>
        const cancel = () => {
          setAsk(null)
          focusLater(`ki-kept-ask-${e.key}`)
        }
        return (
          <div key={e.key} className="ki-kept-item">
            <p>
              <strong>{state === 'abgelehnt' ? 'Lauf fehlgeschlagen:' : 'Übernahme unbekannt:'}</strong> {name}, {plural(size.changes, 'Änderung', 'Änderungen')} in{' '}
              {plural(size.businesses, 'Geschäft', 'Geschäften')}.{' '}
              Bitte{' '}
              {url ? (
                <a href={url} rel="noopener noreferrer" target="_blank">
                  auf GitHub<span className="ki-sr"> (neues Fenster)</span>
                </a>
              ) : (
                'auf GitHub'
              )}{' '}
              nachsehen, ob er übernommen ist.
            </p>
            {back && <p>Im Entwurf; bleibt hier aufbewahrt, bis du neu speicherst.</p>}
            {ask === e.key ? (
              <div
                className="ki-row"
                onKeyDown={(ev) => {
                  if (ev.key !== 'Escape') return
                  ev.preventDefault()
                  cancel()
                }}
              >
                <button type="button" className="ki-btn ki-small ki-danger-solid" onClick={() => onDelete(k)}>
                  Endgültig löschen{sr}
                </button>
                <button type="button" id={`ki-kept-keep-${e.key}`} className="ki-btn ki-small" onClick={cancel}>
                  Abbrechen
                </button>
              </div>
            ) : (
              <div className="ki-row">
                {!back && (
                  <button type="button" className="ki-btn ki-small" aria-disabled={busy || undefined} onClick={() => !busy && onRecall(e)}>
                    Zurückholen{sr}
                  </button>
                )}
                <button type="button" id={`ki-kept-view-${e.key}`} className="ki-btn ki-small" aria-expanded={open === e.key} onClick={() => setOpen(open === e.key ? null : e.key)}>
                  {open === e.key ? 'Liste schliessen' : 'Ansehen'}
                  {sr}
                </button>
                <button type="button" className="ki-btn ki-small" aria-disabled={busy || undefined} onClick={() => !busy && onReload()}>
                  Neuen Stand laden
                </button>
                <button
                  type="button"
                  id={`ki-kept-ask-${e.key}`}
                  className="ki-btn ki-small"
                  onClick={() => {
                    setAsk(e.key)
                    focusLater(`ki-kept-keep-${e.key}`)
                  }}
                >
                  Löschen{sr}
                </button>
              </div>
            )}
            {open === e.key && (
              <ul className="ki-draft-list">
                {Object.entries(e.draft).map(([id, d]) => {
                  const b = byId(id)
                  return (
                    <li key={id}>
                      <b>{b?.number ?? id}</b> <span className="ki-small">{b?.title}</span>
                      {b?.fileHash !== d.base && <p className="ki-small ki-warn">Datei inzwischen geändert: Text bei Bedarf von hier kopieren.</p>}
                      <ul>
                        {d.actions.map((a) => (
                          <li key={a.kind}>
                            {KIND_LABEL[a.kind]}: {ACTION_LABEL[a.action]}
                            {a.action === 'approve' ? ` (${langList(a.languages)})` : ''}
                          </li>
                        ))}
                        {d.edits.map((x) => (
                          <li key={`${x.kind}-${x.lang}-${x.sentence}`}>
                            {KIND_LABEL[x.kind]} {x.lang}, Satz {x.sentence}: {'delete' in x ? 'löschen' : <span lang={x.lang}>{x.text}</span>}
                          </li>
                        ))}
                        {(d.facts ?? []).map((x) => (
                          <li key={x.ref}>
                            Neuer Beleg {x.ref}: «{x.quote}»
                          </li>
                        ))}
                      </ul>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        )
      })}
    </div>
  )
}

type DraftItem = { type: 'action'; kind: Kind } | { type: 'edit'; kind: Kind; lang: Lang; sentence: number } | { type: 'translate'; kind: Kind } | { type: 'whole' } | { type: 'biz' }

function DraftBar({
  size,
  draft,
  byId,
  open,
  setOpen,
  status,
  server,
  labels,
  undo,
  onUndo,
  onDiscard,
  onRemove,
  onOpen,
  onSave,
  saveWait,
  loose,
  onKeep,
  running,
  progress,
  kept,
}: {
  size: { businesses: number; changes: number }
  draft: Draft
  byId: (id: string) => Business | null
  open: boolean
  setOpen: (o: boolean) => void
  status: Status
  server: boolean
  labels: Record<string, string>
  undo: UndoStep[]
  onUndo: () => void
  onDiscard: () => void
  onRemove: (b: Business, what: DraftItem) => void
  onOpen: (b: Business, kind?: Kind, target?: string) => void
  onSave: (force?: boolean) => void
  saveWait: boolean
  loose: LooseItem[] // nach «Speichern»: offene, geänderte Bearbeitungen
  onKeep: () => void
  running: (b: Business) => boolean // KI-Lauf für das Geschäft gestartet: nicht zu speichern
  progress: ReactNode
  kept: ReactNode // gesendete, nicht übernommene Entwürfe
}) {
  // Höhe der Leiste als --ki-draft-h: scroll-padding (Fokus nie verdeckt, WCAG 2.4.11) und Abstand
  const ref = useRef<HTMLElement>(null)
  const warnRef = useRef<HTMLDivElement>(null)
  const warn = loose.length > 0 && size.changes > 0
  const last = undo.at(-1)
  // Warnung beim Speichern: Fokus auf die Warnung, nach «Abbrechen» zurück auf «Speichern»
  useEffect(() => {
    if (warn) warnRef.current?.focus()
  }, [warn])
  const keep = () => {
    onKeep()
    focusLater('ki-save')
  }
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
  }, [])
  const has = size.changes > 0
  return (
    <section className="ki-draft" aria-label="Entwurf" ref={ref}>
      <div className="ki-wrap">
        {progress}
        {kept}
        {open && has && (
          <div className="ki-sheet" id="ki-draft-list">
            <div className="ki-sheet-top">
              <h2 className="ki-sheet-h">Im Entwurf</h2>
              {/* Unter 720 px steht «Verwerfen» nicht in der Zeile unten */}
              <button type="button" className="ki-btn ki-small ki-only-s" onClick={onDiscard}>
                Alles verwerfen
              </button>
            </div>
            <ul className="ki-draft-list">
              {Object.entries(draft).map(([id, d]) => {
                const b = byId(id)
                if (!b) return null
                const whole = wholeInDraft(draft, b)
                return (
                  <li key={id}>
                    <button type="button" className="ki-linkbtn" onClick={() => onOpen(b)}>
                      {b.number ?? id}
                    </button>{' '}
                    <span className="ki-small">{b.title}</span>
                    {running(b) && (
                      <p className="ki-small ki-warn">
                        KI-Lauf gestartet: Ändert er die Datei, lehnte der Workflow den ganzen Entwurf ab.{' '}
                        <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'biz' })}>
                          Geschäft aus dem Entwurf nehmen<span className="ki-sr"> ({b.number ?? id})</span>
                        </button>
                      </p>
                    )}
                    <ul>
                      {whole ? (
                        <li>
                          <span>
                            <b>ganzes Geschäft ablehnen</b> ({ALL_KINDS})
                          </span>
                          <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'whole' })}>
                            Entfernen<span className="ki-sr"> ({b.number ?? id}, ganze Ablehnung)</span>
                          </button>
                        </li>
                      ) : (
                        <>
                          {d.actions.map((a) => (
                            <li key={a.kind}>
                              <span>
                                {KIND_LABEL[a.kind]}: <b>{ACTION_LABEL[a.action]}</b>
                                {a.action === 'approve' ? ` (${langList(a.languages)})` : ''}
                                {a.action === 'approve' && a.override ? ` · harte Regel übersteuert: ${overrideText(a.override, labels)}` : ''}
                              </span>
                              <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'action', kind: a.kind })}>
                                Entfernen<span className="ki-sr"> ({b.number ?? id}, {KIND_LABEL[a.kind]})</span>
                              </button>
                            </li>
                          ))}
                          {d.edits.map((e) => (
                            <li key={`${e.kind}-${e.lang}-${e.sentence}`}>
                              <span>
                                {KIND_LABEL[e.kind]} {e.lang}, Satz {e.sentence}:{' '}
                                <b>{'delete' in e ? 'löschen' : e.sentence > sentencesOf(b, e.kind, e.lang).length ? 'neu' : 'bearbeitet'}</b>
                              </span>
                              <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'edit', kind: e.kind, lang: e.lang, sentence: e.sentence })}>
                                Entfernen<span className="ki-sr"> ({b.number ?? id}, {KIND_LABEL[e.kind]} {e.lang}, Satz {e.sentence})</span>
                              </button>
                            </li>
                          ))}
                          {(d.facts ?? []).length > 0 && (
                            <li>
                              <span>
                                {plural(d.facts?.length ?? 0, 'neuer Beleg', 'neue Belege')}: <b>{(d.facts ?? []).map((x) => x.ref).join(', ')}</b> (von dir markiert, fallen mit den Sätzen, die
                                sie nennen)
                              </span>
                            </li>
                          )}
                          {(d.translate?.kinds ?? []).map((k) => (
                            <li key={`tr-${k}`}>
                              <span>
                                {KIND_LABEL[k]}: <b>{TRANSLATE_DRAFT}</b>
                              </span>
                              <button type="button" className="ki-btn ki-small" onClick={() => onRemove(b, { type: 'translate', kind: k })}>
                                Entfernen<span className="ki-sr"> ({b.number ?? id}, {KIND_LABEL[k]}: fr und it nicht neu übersetzen)</span>
                              </button>
                            </li>
                          ))}
                        </>
                      )}
                    </ul>
                  </li>
                )
              })}
            </ul>
          </div>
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
              <strong>Nicht übernommen:</strong> Hier ist etwas offen, aber noch nicht im Entwurf. «Speichern» schickt es nicht mit.
            </p>
            <ul>
              {loose.map((x) => (
                <li key={x.key}>
                  <button type="button" className="ki-linkbtn" onClick={() => onOpen(x.b, x.kind, x.target)}>
                    {x.b.number ?? x.b.id} · {x.text}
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
        <p className={`ki-status${status ? ` is-${status.kind}` : ''}`} role="status">
          {status?.text}
        </p>
        <div className="ki-draft-row">
          <button
            type="button"
            id="ki-draft-what"
            className="ki-draft-what"
            aria-expanded={has ? open : undefined}
            aria-controls={has ? 'ki-draft-list' : undefined}
            aria-disabled={!has || undefined}
            onClick={() => has && setOpen(!open)}
          >
            <span className={`ki-count${has ? ' has' : ''}`} aria-hidden="true">
              {size.changes}
            </span>
            <span className="ki-draft-text">
              <b>
                {has ? (
                  <>
                    <span className="ki-lg">
                      Entwurf: {plural(size.changes, 'Änderung', 'Änderungen')} in {plural(size.businesses, 'Geschäft', 'Geschäften')}
                    </span>
                    <span className="ki-sm">Entwurf: {plural(size.changes, 'Änderung', 'Änderungen')}</span>
                  </>
                ) : (
                  'Entwurf: leer'
                )}
              </b>
              <span className="ki-draft-last">
                {has ? (last ? `Zuletzt: ${last.text}` : '') : 'Freigaben, Ablehnungen und Bearbeitungen sammeln sich hier bis zum Speichern.'}
              </span>
            </span>
          </button>
          <div className="ki-draft-act">
            <button type="button" id="ki-undo" className="ki-btn" disabled={!last} onClick={onUndo} title="⌘Z bzw. Ctrl+Z" aria-label={last ? `Rückgängig: ${last.text}` : 'Rückgängig'}>
              <Icon name="undo" />
              <span className="ki-lbl">Rückgängig</span>
            </button>
            <button type="button" className="ki-btn ki-hide-s" disabled={!has} aria-expanded={has ? open : undefined} aria-controls={has ? 'ki-draft-list' : undefined} onClick={() => setOpen(!open)}>
              {open && has ? 'Liste schliessen' : 'Ansehen'}
            </button>
            <button type="button" className="ki-btn ki-hide-s" disabled={!has} onClick={onDiscard}>
              Verwerfen
            </button>
            <button
              type="button"
              id="ki-save"
              className="ki-btn ki-primary"
              disabled={!has || status?.kind === 'busy' || saveWait}
              aria-describedby={saveWait && has ? 'ki-save-why' : undefined}
              onClick={() => onSave()}
            >
              {server ? 'Speichern' : <>Speichern<span className="ki-lg"> (Trockenlauf)</span></>}
            </button>
          </div>
        </div>
        {saveWait && has && (
          <p className="ki-small ki-save-why" id="ki-save-why">
            Speichern geht wieder, sobald die Übernahme «Inhalte» läuft: Ein neuer Start verdrängte die wartende.
          </p>
        )}
      </div>
    </section>
  )
}
