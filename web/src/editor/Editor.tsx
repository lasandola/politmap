import { type Dispatch, type SetStateAction, useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState } from 'react'
import App from '../App'
import { MARKER, markerFields, markerId } from '../content'
import { type ContentError, type ContentLang, LANGS, textErrors, validateAll } from '../content/rules'
import { navigate } from '../lib/route'
import { type Doc, addItem, fieldOf, fromHtml, getAt, itemOf, moveItem, removeItem, setText, textFields, toHtml } from './model'
import { type RunsResponse, type Session, loadPageHashes, loadRuns, publish } from './api'
import { type StepState, Kept, KeptNotes, Steps } from './Kept'
import { type KeptItem, MIN, askedRuns, clock, focusLater, leftText, plural, useSent, when } from './sentView'
import { type PageSent, type SentPages, sentPages } from './pageTexts'
import { pageTexts, schema } from './pages'
import { PAGES_PREFIX, mergeRuns } from './sentStore'
import type { View } from './view'
import { PanelNav } from './RedNav'

// Editor für die redaktionellen Texte (7.12.2026). Er zeigt die echte Website mit denselben
// Komponenten. Ein Klick auf einen Text öffnet ihn an Ort und Stelle; Karten und Aufzählungen
// haben Knöpfe zum Verschieben, Hinzufügen und Löschen. Rechts stehen alle Felder der Seite, auch
// die unsichtbaren (Suchmaschinen), mit den drei Sprachen und den Fehlern der Prüfung.
// Die Kataloge lesen im Editor live aus denselben JSON-Objekten (content/index.ts, Modus editor);
// der Editor ändert diese Objekte und zeichnet neu.

const docs = pageTexts.docs
const PAGE_IDS = Object.keys(schema.pages)
const LANG_NAMES: Record<ContentLang, string> = { de: 'Deutsch', fr: 'Français', it: 'Italiano' }

const pageName = (p: string) => schema.pages[p]?.label ?? p

// Zuletzt veröffentlicht, für die Schritte; key: aufbewahrter Entwurf
export interface SentInfo {
  key: string
  at: string
  pages: string[]
  run: number | null
  message: string
}

export type EditorStatus = { kind: 'ok' | 'error' | 'busy'; text: string } | null
type Lock = 'offen' | 'neu' | null

type Selected = { page: string; path: string } | null

function routeOf(lang: ContentLang, page: string) {
  return `${import.meta.env.BASE_URL}${lang}/${schema.pages[page].route}`
}

// Seite und Sprache aus der Adresse, sonst Startseite Deutsch
function initial(): { page: string; lang: ContentLang } {
  const m = /^\/(de|fr|it)\/([a-z]*\/?)$/.exec(location.pathname.slice(import.meta.env.BASE_URL.length - 1))
  const lang = (m?.[1] as ContentLang | undefined) ?? 'de'
  const page = PAGE_IDS.find((p) => schema.pages[p].route === (m?.[2] ?? '')) ?? 'home'
  return { page, lang }
}

// Element, das einen markierten Text trägt: der nächste Block oder Link
const BLOCK = 'h1,h2,h3,h4,p,li,dt,dd,a,button,summary,label,th,td,figcaption'

function scanMarkers(root: HTMLElement) {
  for (const el of root.querySelectorAll('[data-cms]')) el.removeAttribute('data-cms')
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const text = n.nodeValue ?? ''
    if (!text.includes('⁣')) continue
    const m = new RegExp(MARKER.source).exec(text)
    if (!m) continue
    const host = (n.parentElement?.closest(BLOCK) ?? n.parentElement) as HTMLElement | null
    if (host && !host.dataset.cms && root.contains(host)) host.dataset.cms = String(markerId(m[1]))
  }
}

// status liegt in EditorRoot: Ein Wechsel der Ansicht während des Sendens verliert weder Sperre noch Meldung
export function Editor({
  session,
  onSwitch,
  sent,
  setSent,
  status,
  setStatus,
}: {
  session: Session | null
  onSwitch: (v: View) => void
  sent: SentInfo | null
  setSent: (s: SentInfo | null) => void
  status: EditorStatus
  setStatus: Dispatch<SetStateAction<EditorStatus>>
}) {
  const [{ page, lang }, setPlace] = useState(initial)
  const [, bump] = useReducer((x: number) => x + 1, 0)
  const [selected, setSelected] = useState<Selected>(null)
  const [editing, setEditing] = useState<{ el: HTMLElement; page: string; path: string } | null>(null)
  const [hover, setHover] = useState<{ el: HTMLElement; page: string; path: string } | null>(null)
  const [touched, setTouched] = useState<Record<string, Set<ContentLang>>>({})
  const preview = useRef<HTMLDivElement>(null)
  // Gesendete Entwürfe, aufbewahrt bis zum grünen Lauf (pageTexts.ts, sentStore.ts)
  const [runs, setRuns] = useState<RunsResponse | null>(null)
  const runsNow = useRef<RunsResponse | null>(null)
  const alive = useRef(false)
  const [news, setNews] = useState('') // nur für Screenreader: Lauf grün
  const [now, setNow] = useState(() => Date.now())
  const [keptOpen, setKeptOpen] = useState<string | null>(null)
  const [recalling, setRecalling] = useState(false)
  const [hidden, setHidden] = useState<string | null>(null)
  const kept = useSent(sentPages, runs, now)
  const openSent = kept.items.filter((k) => k.state === 'offen').map((k) => k.e)
  const lockOf = (p: string): Lock => pageTexts.lock(p, openSent, now)
  const lockNow = useRef(lockOf)
  useEffect(() => {
    lockNow.current = lockOf
  })
  useEffect(() => void pageTexts.ready.then(bump), [])

  // Seite und Sprache in der Adresse: Die App liest sie von dort
  useEffect(() => {
    const target = routeOf(lang, page)
    if (location.pathname !== target) navigate(target)
  }, [page, lang])

  // Marken nach jedem Zeichnen neu zuordnen, auch wenn Daten nachgeladen werden
  useLayoutEffect(() => {
    const root = preview.current
    if (!root) return
    let frame = 0
    const run = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => scanMarkers(root))
    }
    run()
    const obs = new MutationObserver(run)
    obs.observe(root, { childList: true, subtree: true, characterData: true })
    return () => {
      obs.disconnect()
      cancelAnimationFrame(frame)
    }
  })

  const fieldAt = (el: HTMLElement) => {
    const f = markerFields[Number(el.dataset.cms)]
    return f && schema.pages[f.page] ? f : null
  }

  // Klicks in der Vorschau: markierter Text öffnet das Feld, Links führen nirgends hin
  useEffect(() => {
    const root = preview.current
    if (!root) return
    const onClick = (e: MouseEvent) => {
      const t = e.target as HTMLElement
      if (t.closest('.ed-inline, .ed-item')) return
      const host = t.closest<HTMLElement>('[data-cms]')
      const f = host ? fieldAt(host) : null
      if (host && f && fieldOf(schema.pages[f.page], f.path)) {
        e.preventDefault()
        e.stopPropagation()
        // Text aus einer anderen Datei derselben Seite (z. B. Häppchen auf der Startseite): rechts diese Datei zeigen
        setPlace((p) => (p.page === f.page ? p : { ...p, page: f.page }))
        setSelected(f)
        setEditing(lockNow.current(f.page) ? null : { el: host, ...f })
        return
      }
      if (t.closest('a')) {
        e.preventDefault()
        e.stopPropagation()
      }
    }
    const onOver = (e: MouseEvent) => {
      const host = (e.target as HTMLElement).closest<HTMLElement>('[data-cms]')
      const f = host ? fieldAt(host) : null
      if (host && f && itemOf(f.path)) setHover({ el: host, ...f })
    }
    root.addEventListener('click', onClick, true)
    root.addEventListener('mouseover', onOver)
    return () => {
      root.removeEventListener('click', onClick, true)
      root.removeEventListener('mouseover', onOver)
    }
  }, [])

  const errors = useMemo(() => validateAll(schema, docs), [touched, page, lang]) // eslint-disable-line react-hooks/exhaustive-deps
  const changedPages = pageTexts.changed()

  // Leiste: Ein offenes Vorschaufeld derselben Stelle und Sprache geht zu, sein Text steht dann in der Leiste
  const closeInline = useCallback((p: string, path: string, l: ContentLang) => {
    if (pageTexts.closeField(p, path, l)) setEditing(null)
  }, [])

  const change = useCallback((p: string, path: string, l: ContentLang, text: string) => {
    closeInline(p, path, l) // der zuletzt getippte Text gewinnt
    setText(docs[p], path, l, text)
    setTouched((t) => ({ ...t, [`${p}:${path}`]: new Set([...(t[`${p}:${path}`] ?? []), l]) }))
    bump()
  }, [closeInline])

  const structure = useCallback((p: string, fn: (doc: Doc) => string | void) => {
    const next = fn(docs[p])
    setTouched((t) => ({ ...t, [`${p}:#structure`]: new Set(LANGS) }))
    setHover(null)
    bump()
    if (typeof next === 'string') setSelected({ page: p, path: next })
  }, [])

  // Deutsch geändert, Französisch oder Italienisch nicht: Hinweis vor dem Veröffentlichen
  const stale = Object.entries(touched)
    .filter(([k, s]) => !k.endsWith('#structure') && s.has('de') && (!s.has('fr') || !s.has('it')))
    .map(([k]) => k)

  // Seiten, deren Text ausgewechselt ist: Hinweis «Deutsch geändert …» gilt nur für das, was jetzt dasteht
  const retouch = useCallback((pages: string[], from?: SentPages) => {
    const fresh = pages.flatMap((p) => (from?.draft[p]?.changes ?? []).flatMap((c) => (c.lang ? [[`${p}:${c.path}`, c.lang] as const] : [])))
    setTouched((t) => {
      const next = Object.fromEntries(Object.entries(t).filter(([k]) => !pages.includes(k.slice(0, k.indexOf(':')))))
      for (const [k, l] of fresh) next[k] = new Set([...(next[k] ?? []), l])
      return next
    })
    // Ein offenes Feld zeigte noch den Text von vorher; Getipptes ist schon übernommen (PageTexts.drop)
    if (document.activeElement?.closest('.ed-inline')) focusLater('ed-count')
    setEditing((x) => (x && pages.includes(x.page) ? null : x))
    setHover(null)
  }, [])

  // Neue Läufe oder ein geänderter Speicher (auch aus einem anderen Tab): Grün gilt als Stand. Rot zählt
  // nicht mehr, die Seite zeigt wieder den Text von vorher; neue Bearbeitungen bleiben samt Gesendetem
  const reconcile = useCallback(() => {
    if (!alive.current) return
    const r = runsNow.current
    const { adopted, dropped } = pageTexts.reconcile(sentPages.list(), r ? [...r.runs, ...(r.asked ?? [])] : null, Date.now(), r?.absent)
    if (adopted.length) setNews(`Übernommen um ${clock.format(new Date())}: ${adopted.map(pageName).join(', ')}. In einigen Minuten auf der Website.`)
    if (adopted.length || dropped.length) setStatus((x) => (x?.kind === 'ok' ? null : x)) // «gestartet» gilt nicht mehr
    for (const d of dropped) {
      if (d.kept) sentPages.take(d.key, d.inside)
      if (d.reset.length) retouch(d.reset)
      const names = [...d.reset, ...d.inside].map(pageName).join(', ')
      if (d.kept || !names) continue
      const text = `Gesendeter Entwurf (${names}) gilt hier nicht mehr: in einem anderen Tab gelöscht oder neu gesendet. ${d.inside.length ? 'Deine Änderungen bleiben im Entwurf.' : 'Hier steht wieder der Text von vorher.'} Vor dem Senden die Seite neu laden, sonst fehlt vielleicht der neuste Stand.`
      setStatus((x) => (x?.kind === 'busy' ? x : { kind: 'error', text }))
    }
    bump()
  }, [retouch, setStatus])
  useEffect(() => {
    alive.current = true
    const off = sentPages.subscribe(reconcile)
    return () => {
      alive.current = false
      off()
    }
  }, [reconcile])

  const fetchRuns = useCallback(() => {
    loadRuns([...new Set([...pageTexts.pending().flatMap((e) => e.run ?? []), ...askedRuns(sentPages)])].slice(0, 20))
      .catch((e: unknown): RunsResponse => ({ runs: [], errors: [e instanceof Error ? e.message : String(e)] }))
      .then((res) => {
        runsNow.current = mergeRuns(runsNow.current, res)
        setRuns(runsNow.current)
        setNow(Date.now())
        reconcile()
      })
  }, [reconcile])
  useEffect(() => {
    if (sent || sentPages.list().length || pageTexts.pending().length) fetchRuns()
  }, [sent, fetchRuns])
  const waiting = kept.waiting || pageTexts.pending().some((e) => now - Date.parse(e.at) < 60 * MIN)
  useEffect(() => {
    if (!waiting) return
    const id = setInterval(fetchRuns, 20_000)
    return () => clearInterval(id)
  }, [waiting, fetchRuns])

  // Nach jeder Änderung: Was nicht mehr im Entwurf steht, gilt nicht mehr als zurückgeholt
  useEffect(() => {
    pageTexts.settle()
    sentPages.keepTaken(pageTexts.changed())
  })

  // Wartet eine Übernahme noch auf den Start, verdrängte ein neuer Start sie (der Zugang antwortet 409)
  const saveWait = kept.items.some(({ e, state }) => {
    if (state !== 'offen') return false
    const age = now - Date.parse(e.at)
    const mine = kept.seen?.find((r) => e.run !== null && r.id === e.run)
    return age < 30 * MIN && (mine ? mine.state === 'wartet' : age < 3 * MIN)
  })
  const busy = status?.kind === 'busy' || pageTexts.sending
  // Gesperrte Seiten: die gezeigte und solche mit Änderungen
  const locked = PAGE_IDS.filter((p) => p === page || changedPages.includes(p)).flatMap((p) => {
    const why = lockOf(p)
    return why ? [{ p, why }] : []
  })
  const canPublish = changedPages.length > 0 && !errors.length && !busy && !saveWait && !locked.some((x) => changedPages.includes(x.p))

  const onPublish = async () => {
    if (!canPublish || pageTexts.sending) return
    setStatus({ kind: 'busy', text: 'Wird veröffentlicht …' })
    setNews('')
    pageTexts.sending = true
    const before = touched
    try {
      // Geänderte Seiten mit dem Stand, auf dem die Änderung beruht (draft.ts); was ab jetzt
      // dazukommt, bleibt eine Änderung
      const { body, draft } = await pageTexts.prepare()
      const res = await publish(session, body)
      const at = new Date().toISOString()
      const local = session?.mode !== 'server'
      const key = `${PAGES_PREFIX}${crypto.randomUUID()}`
      const entry = { key, at, run: res.run, draft }
      // Ein Schreiben auf die Platte hat keinen Lauf
      pageTexts.sent(entry, local)
      const { stored, gone } = local ? { stored: true, gone: [] } : sentPages.send(entry, kept.next)
      setTouched((t) => Object.fromEntries(Object.entries(t).filter(([k, v]) => v !== before[k])))
      setKeptOpen(null)
      setNow(Date.now())
      if (local) setStatus({ kind: 'ok', text: res.message })
      else {
        setSent({ key, at, pages: Object.keys(draft), run: res.run, message: res.message })
        const text = `${stored ? '' : 'Der Browser konnte den Entwurf nicht aufbewahren.'}${gone.map((e) => ` Weggefallen: gesendeter Entwurf vom ${when(e.at)}.`).join('')}`.trim()
        setStatus({ kind: 'ok', text: `Veröffentlichen gestartet. ${text}`.trim() })
      }
    } catch (e) {
      setStatus({ kind: 'error', text: e instanceof Error ? e.message : String(e) })
    } finally {
      pageTexts.sending = false
    }
  }

  const onDiscard = () => {
    if (!changedPages.length || busy || pageTexts.sending) return
    pageTexts.dropField()
    pageTexts.discard()
    setTouched({})
    setEditing(null)
    setSelected(null)
    bump()
  }

  // «Zurückholen»: zuerst den Stand auf der Website lesen. Der Eintrag bleibt aufbewahrt, bis neu
  // veröffentlicht ist
  const onRecall = async (e: SentPages) => {
    setRecalling(true)
    try {
      const site = await loadPageHashes()
      const r = await pageTexts.recall(e, site, (p) => kept.elsewhere(p, e.key))
      const left = leftText(r.left, pageName)
      sentPages.take(e.key, r.taken)
      if (r.taken.length) {
        retouch(r.taken, e)
        setPlace((x) => (r.taken.includes(x.page) ? x : { ...x, page: r.taken[0] }))
      }
      setStatus({ kind: r.left.length ? 'error' : 'ok', text: `${r.taken.length ? `Entwurf zurückgeholt: ${r.taken.map(pageName).join(', ')}.` : ''}${left}`.trim() })
      bump()
      if (r.taken.length) focusLater('ed-count')
    } catch (x) {
      setStatus({ kind: 'error', text: `Nicht zurückgeholt: ${x instanceof Error ? x.message : String(x)}` })
    } finally {
      setRecalling(false)
    }
  }
  const onDeleteKept = (k: KeptItem<PageSent>) => {
    // Stand unbekannt: Das Gesendete gilt auch in diesem Tab nicht mehr
    const reset = pageTexts.drop(k.e.key)?.reset ?? []
    if (reset.length) retouch(reset)
    sentPages.remove(k.e.key)
    if (sent?.key === k.e.key) setSent(null)
    setStatus({ kind: 'ok', text: `Gesendeter Entwurf im Browser gelöscht.${reset.length ? ` Wieder der Text von vorher: ${reset.map(pageName).join(', ')}.` : ''}` })
    focusLater('ed-count')
  }
  // Übernommen (gesperrte Seite oder Schritte nach dem Senden): erst neu laden, wenn die Website den neuen Text hat, sonst
  // wäre die Sperre weg und der Stand immer noch alt
  const onLoadNew = async (pages: string[]) => {
    try {
      const site = await loadPageHashes()
      if (pages.some((p) => pageTexts.isOld(p, site[p]))) {
        setStatus({ kind: 'error', text: 'Noch kein neuer Stand auf der Website. Der Upload dauert nach der Übernahme einige Minuten.' })
        return
      }
    } catch {
      // nicht lesbar (z. B. abgemeldet): Das Neuladen zeigt es
    }
    location.reload()
  }

  // Schritte: zuletzt Veröffentlichtes, nach dem Neuladen der neuste noch offene Entwurf
  const openKept = kept.items.find((k) => k.state === 'offen' && k.e.key !== hidden)?.e
  const info: SentInfo | null = sent && !kept.shown.some((k) => k.e.key === sent.key) ? sent : openKept ? { ...openKept, pages: Object.keys(openKept.draft), message: '' } : null

  return (
    <div className="ed-shell">
      <div className="ed-preview" ref={preview}>
        <App />
        {editing && (
          <InlineEditor
            key={`${editing.page}:${editing.path}:${lang}`}
            target={editing}
            lang={lang}
            onTake={() => {
              setTouched((t) => ({ ...t, [`${editing.page}:${editing.path}`]: new Set([...(t[`${editing.page}:${editing.path}`] ?? []), lang]) }))
              bump()
            }}
            onDone={(text) => {
              pageTexts.dropField()
              if (text != null) change(editing.page, editing.path, lang, text)
              setEditing(null)
            }}
          />
        )}
        {hover && !editing && hover.el.isConnected && !lockOf(hover.page) && (
          <ItemControls key={`${hover.page}:${hover.path}`} target={hover} root={preview.current} onChange={structure} />
        )}
      </div>
      <aside className="ed-panel" aria-label="Redaktion">
        <PanelNav onSwitch={onSwitch} session={session} />
        <div className="ed-row">
          <label>
            Seite
            <select value={page} onChange={(e) => (setEditing(null), setSelected(null), setPlace({ page: e.target.value, lang }))}>
              {PAGE_IDS.map((p) => (
                <option key={p} value={p}>
                  {schema.pages[p].label}
                </option>
              ))}
            </select>
          </label>
          <div className="ed-seg" role="group" aria-label="Sprache">
            {LANGS.map((l) => (
              <button key={l} type="button" aria-pressed={l === lang} title={LANG_NAMES[l]} onClick={() => (setEditing(null), setPlace({ page, lang: l }))}>
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <p className="ed-hint">Text auf der Seite anklicken, um ihn zu ändern. Karten und Aufzählungen zeigen beim Darüberfahren Knöpfe.</p>

        <div role="status" id="ed-lock">
          {locked.length > 0 && (
            <div className="ed-lock">
              {locked.map(({ p, why }) => (
                <p key={p}>
                  <strong>{pageName(p)} ist gesperrt:</strong>{' '}
                  {why === 'offen'
                    ? 'schon gesendet, aber noch nicht übernommen. Hier steht noch der alte Text. Sobald der Lauf fertig ist (meist 5 bis 10 Minuten), geht es weiter.'
                    : `Der gesendete Text ist übernommen, hier steht noch der alte.${changedPages.includes(p) ? ' Deine Änderungen an dieser Seite zuerst kopieren, dann' : ' Einige Minuten warten, dann'} «Neuen Stand laden».`}
                </p>
              ))}
              {locked.some((x) => x.why === 'neu') && (
                <button type="button" onClick={() => void onLoadNew(locked.filter((x) => x.why === 'neu').map((x) => x.p))}>
                  Neuen Stand laden
                </button>
              )}
            </div>
          )}
        </div>

        <Fields locked={!!lockOf(page)} page={page} lang={lang} selected={selected} onSelect={setSelected} onEdit={closeInline} onChange={change} onStructure={structure} errors={errors} />

        <footer className="ed-foot">
          {errors.length > 0 && (
            <details className="ed-errors" open>
              <summary>
                {errors.length} {errors.length === 1 ? 'Fehler' : 'Fehler'}: so nicht veröffentlichbar
              </summary>
              <ul>
                {errors.slice(0, 12).map((e, i) => (
                  <li key={i}>
                    <button type="button" className="ed-link" onClick={() => (setPlace({ page: e.page, lang }), setSelected({ page: e.page, path: e.path.replace(/ \[\w+\]$/, '') }))}>
                      {schema.pages[e.page]?.label ?? e.page}, {e.path}
                    </button>
                    : {e.message}
                  </li>
                ))}
              </ul>
            </details>
          )}
          {stale.length > 0 && errors.length === 0 && (
            <p className="ed-warn">
              Deutsch geändert, Französisch oder Italienisch noch nicht nachgeführt: {stale.length} {stale.length === 1 ? 'Feld' : 'Felder'}. Veröffentlichen geht trotzdem.
            </p>
          )}
          {(info || kept.items.length > 0 || sentPages.unsaved()) && (
            <div className="ed-sent">
              {info && (
                <Progress
                  info={info}
                  runs={kept.seen}
                  failed={!!runs?.errors?.length}
                  now={now}
                  onReload={() => void onLoadNew(info.pages)}
                  onHide={() => {
                    setHidden(info.key)
                    setSent(null)
                    focusLater('ed-count')
                  }}
                />
              )}
              {kept.shown.length > 0 && (
                <Kept
                  items={kept.shown}
                  size={(e) => {
                    const all = Object.values(e.draft)
                    return `${plural(all.reduce((n, d) => n + d.changes.length, 0), 'Änderung', 'Änderungen')} in ${plural(all.length, 'Seite', 'Seiten')}`
                  }}
                  back={(e) => Object.keys(e.draft).every((p) => changedPages.includes(p) && sentPages.isTaken(e.key, p))}
                  again="veröffentlichst"
                  texts={(e) => <KeptTexts e={e} />}
                  open={keptOpen}
                  setOpen={setKeptOpen}
                  busy={recalling || busy}
                  onRecall={(e) => void onRecall(e)}
                  onReload={() => location.reload()}
                  onDelete={onDeleteKept}
                />
              )}
              <KeptNotes store={sentPages} next={kept.next} save="Veröffentlichen" />
            </div>
          )}
          {/* Nicht übernommener Entwurf: gemeldet, sobald der Lauf rot endet oder nach dem Laden */}
          <p className="ki-sr" role="status">
            {kept.shown.length > 0 ? `${plural(kept.shown.length, 'gesendeter Entwurf', 'gesendete Entwürfe')} nicht bestätigt; zurückholen in der Seitenleiste unten.` : ''}
          </p>
          <p className="ki-sr" role="status">
            {news}
          </p>
          <div role="status">{status && <p className={`ed-status ed-${status.kind}`}>{status.text}</p>}</div>
          {saveWait && changedPages.length > 0 && <p className="ed-hint" id="ed-wait">Veröffentlichen geht wieder, sobald die Übernahme «Inhalte» läuft: Ein neuer Start verdrängte die wartende.</p>}
          <div className="ed-row">
            <span className="ed-count" id="ed-count" tabIndex={-1}>{changedPages.length ? `Geändert: ${changedPages.map((p) => schema.pages[p].label).join(', ')}` : 'Keine Änderungen'}</span>
          </div>
          <div className="ed-row">
            <button type="button" className="ed-ghost" aria-disabled={!changedPages.length || busy || undefined} onClick={onDiscard}>
              Verwerfen
            </button>
            {/* aria-disabled statt disabled: Der Fokus bleibt nach dem Senden auf dem Knopf */}
            <button type="button" className="ed-primary" aria-disabled={!canPublish || undefined} aria-describedby="ed-lock ed-wait" onClick={() => void onPublish()}>
              {session?.mode === 'server' ? 'Veröffentlichen' : 'Lokal speichern'}
            </button>
          </div>
          {session?.mode === 'server' && <p className="ed-hint">Veröffentlichen prüft die Texte automatisch. Ist alles in Ordnung, sind sie nach wenigen Minuten online.</p>}
        </footer>
      </aside>
    </div>
  )
}

// --- Gesendete Entwürfe -----------------------------------------------------------------------

function Progress({ info, runs, failed, now, onReload, onHide }: { info: SentInfo; runs: RunsResponse['runs'] | null; failed: boolean; now: number; onReload: () => void; onHide: () => void }) {
  const run = info.run === null ? undefined : runs?.find((r) => r.id === info.run)
  const age = now - Date.parse(info.at)
  let state: StepState = 'run'
  let text = 'läuft … meist 5 bis 10 Min.'
  if (!run) text = failed ? 'Stand unter «Konto» nicht lesbar' : age < 3 * MIN ? 'wartet auf den Start …' : 'noch nicht unter «Konto»; dort nachsehen'
  else if (run.state === 'wartet') text = 'wartet auf den Start …'
  else if (run.state === 'erfolgreich') [state, text] = ['done', 'nach main übernommen']
  else if (run.state !== 'läuft') [state, text] = ['fail', `${run.state}: bitte nachsehen, ob der Entwurf übernommen ist.`]
  const done = state === 'done'
  return (
    <div className="ki-prog">
      <Steps
        failUrl={run?.url}
        steps={[
          ['Übermittelt', `${clock.format(new Date(info.at))} · ${info.pages.map(pageName).join(', ')}`, 'done'],
          ['Übernommen', text, state],
          ['Auf der Website', done ? 'Upload nach «Inhalte», einige Minuten; dann «Neuen Stand laden»' : 'mit dem Upload danach', done ? 'run' : 'wait'],
        ]}
      />
      <div className="ki-prog-act">
        {done && (
          <button type="button" className="ki-btn ki-small" onClick={onReload}>
            Neuen Stand laden
          </button>
        )}
        <button type="button" className="ki-btn ki-small" onClick={onHide}>
          Ausblenden<span className="ki-sr"> (Stand der Übermittlung)</span>
        </button>
      </div>
      {info.message && <p className="ki-prog-msg">{info.message}</p>}
    </div>
  )
}

// Texte eines gesendeten Entwurfs, zum Kopieren auch auf altem Stand
function KeptTexts({ e }: { e: SentPages }) {
  return (
    <ul className="ki-draft-list">
      {Object.entries(e.draft).map(([p, d]) => (
        <li key={p}>
          <b>{pageName(p)}</b>
          <ul>
            {d.changes.map((c) => (
              <li key={`${c.path}-${c.lang ?? ''}-${c.text === 'gelöscht'}`}>
                {c.label}
                {c.lang ? ` ${c.lang}` : ''}: {c.lang ? <span lang={c.lang}>{c.text}</span> : c.text}
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  )
}

// --- Bearbeiten an Ort und Stelle ------------------------------------------------------------

const COPY = ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'lineHeight', 'letterSpacing', 'textTransform', 'textAlign', 'color', 'fontVariationSettings'] as const

function InlineEditor({
  target,
  lang,
  onTake,
  onDone,
}: {
  target: { el: HTMLElement; page: string; path: string }
  lang: ContentLang
  onTake: () => void // Getipptes steht jetzt im Entwurf, ohne «Übernehmen» (PageTexts.openField)
  onDone: (text: string | null) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const info = fieldOf(schema.pages[target.page], target.path)
  const rich = info?.field.kind === 'rich'
  const value = (getAt(docs[target.page], target.path) as Record<ContentLang, string> | undefined)?.[lang] ?? ''
  const [rect, setRect] = useState(() => target.el.getBoundingClientRect())
  const [link, setLink] = useState<string | null>(null)
  const [problems, setProblems] = useState<string[]>([])

  useLayoutEffect(() => {
    const el = target.el
    const div = box.current
    if (!div) return
    const cs = getComputedStyle(el)
    for (const k of COPY) div.style[k] = cs[k]
    div.innerHTML = toHtml(value, rich)
    el.style.visibility = 'hidden'
    div.focus()
    const sel = getSelection()
    sel?.selectAllChildren(div)
    sel?.collapseToEnd()
    let start = fromHtml(div, rich)
    const close = pageTexts.openField({
      page: target.page,
      path: target.path,
      lang,
      text: () => {
        const now = fromHtml(div, rich)
        return now === start ? null : now
      },
      onTake: () => {
        start = fromHtml(div, rich)
        onTake()
      },
    })
    const update = () => setRect(el.getBoundingClientRect())
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      close()
      el.style.visibility = ''
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  if (!info) return null
  const current = () => (box.current ? fromHtml(box.current, rich) : value)
  const check = () => setProblems(textErrors(current(), info.field, lang))
  const done = () => onDone(current() === value ? null : current())

  const exec = (cmd: string, arg?: string) => {
    box.current?.focus()
    document.execCommand(cmd, false, arg)
    check()
  }

  return (
    <div className="ed-inline" style={{ top: rect.top + window.scrollY - 44, left: rect.left + window.scrollX, width: Math.max(rect.width, 260) }}>
      <div className="ed-tools" onMouseDown={(e) => (e.target as HTMLElement).closest('button') && e.preventDefault()}>
        <span className="ed-label">
          {info.field.label} · {lang.toUpperCase()}
        </span>
        {rich && (
          <>
            <button type="button" title="Fett" onClick={() => exec('bold')}>
              <b>F</b>
            </button>
            <button type="button" title="Kursiv" onClick={() => exec('italic')}>
              <i>K</i>
            </button>
            <button type="button" title="Link" onClick={() => setLink('https://')}>
              Link
            </button>
            <button type="button" title="Link entfernen" onClick={() => exec('unlink')}>
              Link weg
            </button>
          </>
        )}
        <button type="button" className="ed-primary" onClick={done}>
          Übernehmen
        </button>
        <button type="button" className="ed-ghost" onClick={() => onDone(null)}>
          Abbrechen
        </button>
      </div>
      {link != null && (
        <form
          className="ed-linkform"
          onSubmit={(e) => {
            e.preventDefault()
            setLink(null)
            exec('createLink', link)
          }}
        >
          <input value={link} onChange={(e) => setLink(e.target.value)} list="ed-targets" aria-label="Linkziel" autoFocus />
          <datalist id="ed-targets">
            {['@method', '@data', '@about', '@strategy', '@report', 'mailto:', 'https://'].map((x) => (
              <option key={x} value={x} />
            ))}
          </datalist>
          <button type="submit">Setzen</button>
        </form>
      )}
      <div
        ref={box}
        className="ed-box"
        contentEditable
        suppressContentEditableWarning
        style={{ minHeight: rect.height }}
        onInput={check}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            done()
          } else if (e.key === 'Escape') onDone(null)
        }}
        onPaste={(e) => {
          e.preventDefault()
          document.execCommand('insertText', false, e.clipboardData.getData('text/plain').replace(/\s+/g, ' '))
        }}
      />
      {problems.length > 0 && <p className="ed-problem">{problems.join(' · ')}</p>}
    </div>
  )
}

// --- Karten und Aufzählungen ------------------------------------------------------------------

// Rahmen eines Eintrags: das kleinste Element, das alle Texte dieses Eintrags enthält und keinen eines anderen
function itemFrame(root: HTMLElement, page: string, list: string, id: string): HTMLElement | null {
  const mine: HTMLElement[] = []
  const others: HTMLElement[] = []
  for (const el of root.querySelectorAll<HTMLElement>('[data-cms]')) {
    const f = markerFields[Number(el.dataset.cms)]
    const it = f && f.page === page ? itemOf(f.path) : null
    if (!it || it.list !== list) continue
    ;(it.id === id ? mine : others).push(el)
  }
  if (!mine.length) return null
  let frame: HTMLElement | null = mine[0]
  while (frame && !mine.every((m) => frame!.contains(m))) frame = frame.parentElement
  while (frame && frame.parentElement && !others.some((o) => frame!.parentElement!.contains(o)) && frame.parentElement !== root) {
    // nicht über den Eintrag hinaus wachsen: nur, solange der Elternteil keinen anderen Eintrag enthält und klein bleibt
    if (frame.parentElement.children.length > 1) break
    frame = frame.parentElement
  }
  return frame
}

function ItemControls({ target, root, onChange }: { target: { el: HTMLElement; page: string; path: string }; root: HTMLElement | null; onChange: (page: string, fn: (doc: Doc) => string | void) => void }) {
  const it = itemOf(target.path)
  const list = it ? schema.pages[target.page].fields[it.list] : null
  const frame = it && root ? itemFrame(root, target.page, it.list, it.id) : null
  if (!it || !list || !frame) return null
  const arr = (getAt(docs[target.page], it.list) as { id: string }[]) ?? []
  const i = arr.findIndex((x) => x.id === it.id)
  const r = frame.getBoundingClientRect()
  const min = list.min ?? 1
  const max = list.max ?? 20
  const noun = list.kind === 'cards' ? 'Karte' : 'Eintrag'
  return (
    <>
      <div className="ed-frame" style={{ top: r.top + window.scrollY - 4, left: r.left + window.scrollX - 6, width: r.width + 12, height: r.height + 8 }} />
      <div className="ed-item" style={{ top: r.top + window.scrollY - 30, left: r.right + window.scrollX - 200 }}>
        <span className="ed-label">
          {noun} {i + 1} von {arr.length}
        </span>
        <button type="button" title="Nach vorne" disabled={i <= 0} onClick={() => onChange(target.page, (d) => moveItem(d, it.list, it.id, -1))}>
          ↑
        </button>
        <button type="button" title="Nach hinten" disabled={i >= arr.length - 1} onClick={() => onChange(target.page, (d) => moveItem(d, it.list, it.id, 1))}>
          ↓
        </button>
        <button type="button" title={`${noun} danach einfügen`} disabled={arr.length >= max} onClick={() => onChange(target.page, (d) => addItem(d, it.list, list, it.id))}>
          +
        </button>
        <button type="button" title={`${noun} löschen`} disabled={arr.length <= min} onClick={() => onChange(target.page, (d) => removeItem(d, it.list, it.id))}>
          ✕
        </button>
      </div>
    </>
  )
}

// --- Alle Felder der Seite ----------------------------------------------------------------------

function Fields({
  page,
  lang,
  selected,
  onSelect,
  onEdit,
  onChange,
  onStructure,
  errors,
  locked,
}: {
  locked: boolean
  page: string
  lang: ContentLang
  selected: Selected
  onSelect: (s: Selected) => void
  onEdit: (page: string, path: string, lang: ContentLang) => void // Cursor im Feld, noch nichts getippt
  onChange: (page: string, path: string, lang: ContentLang, text: string) => void
  onStructure: (page: string, fn: (doc: Doc) => string | void) => void
  errors: ContentError[]
}) {
  const ps = schema.pages[page]
  const fields = textFields(ps, docs[page])
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (selected?.page !== page) return
    ref.current?.querySelector(`[data-path="${CSS.escape(selected.path)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected, page])
  let lastList: string | undefined
  return (
    <div className="ed-fields" ref={ref}>
      {fields.map(({ path, field, list }) => {
        const head =
          list && list !== lastList ? (
            <div className="ed-listhead" key={`${list}#head`}>
              <span>{ps.fields[list].label}</span>
              <button
                type="button"
                className="ed-ghost"
                disabled={locked || ((getAt(docs[page], list) as unknown[]) ?? []).length >= (ps.fields[list].max ?? 20)}
                onClick={() => onStructure(page, (d) => addItem(d, list, ps.fields[list]))}
              >
                + {ps.fields[list].kind === 'cards' ? 'Karte' : 'Eintrag'}
              </button>
            </div>
          ) : null
        lastList = list
        const value = getAt(docs[page], path) as Record<ContentLang, string>
        const isSel = selected?.page === page && selected.path === path
        const errs = errors.filter((e) => e.page === page && (e.path === path || e.path.startsWith(`${path} [`)))
        return (
          <div key={path}>
            {head}
            <div className={`ed-field${isSel ? ' is-selected' : ''}${errs.length ? ' has-error' : ''}`} data-path={path} onClick={() => onSelect({ page, path })}>
              <div className="ed-field-label">
                {field.label}
                {field.max ? <span className="ed-max"> · höchstens {field.max} Zeichen</span> : null}
              </div>
              {(isSel ? LANGS : [lang]).map((l) => (
                <label key={l} className="ed-lang">
                  {isSel && <span>{l.toUpperCase()}</span>}
                  <textarea
                    rows={isSel ? 3 : 2}
                    readOnly={locked}
                    value={value?.[l] ?? ''}
                    onFocus={() => !locked && onEdit(page, path, l)}
                    onChange={(e) => onChange(page, path, l, e.target.value.replace(/\n/g, ' '))}
                  />
                  {field.max ? <span className={`ed-len${[...(value?.[l] ?? '')].length > field.max ? ' over' : ''}`}>{[...(value?.[l] ?? '')].length}</span> : null}
                </label>
              ))}
              {errs.map((e, i) => (
                <p key={i} className="ed-problem">
                  {e.path.slice(path.length).trim()} {e.message}
                </p>
              ))}
              {field.placeholders?.length ? <p className="ed-hint">Platzhalter für Werte aus den Regeln: {field.placeholders.map((p) => `{${p}}`).join(', ')}</p> : null}
            </div>
          </div>
        )
      })}
    </div>
  )
}
