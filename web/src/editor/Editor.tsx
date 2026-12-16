import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState } from 'react'
import App from '../App'
import { MARKER, markerFields, markerId } from '../content'
import { type ContentError, type ContentLang, type ContentSchema, LANGS, textErrors, validateAll } from '../content/rules'
import schemaJson from '../content/schema.json'
import about from '../content/seiten/about.json'
import data from '../content/seiten/data.json'
import home from '../content/seiten/home.json'
import method from '../content/seiten/method.json'
import nuggets from '../content/seiten/nuggets.json'
import strategy from '../content/seiten/strategy.json'
import { navigate } from '../lib/route'
import { type Doc, addItem, fieldOf, fromHtml, getAt, itemOf, moveItem, removeItem, setText, textFields, toHtml } from './model'
import { type Session, publish } from './api'
import type { View } from './view'
import { ViewSwitch } from './ViewSwitch'

// Editor für die redaktionellen Texte (7.12.2026). Er zeigt die echte Website mit denselben
// Komponenten. Ein Klick auf einen Text öffnet ihn an Ort und Stelle; Karten und Aufzählungen
// haben Knöpfe zum Verschieben, Hinzufügen und Löschen. Rechts stehen alle Felder der Seite, auch
// die unsichtbaren (Suchmaschinen), mit den drei Sprachen und den Fehlern der Prüfung.
// Die Kataloge lesen im Editor live aus denselben JSON-Objekten (content/index.ts, Modus editor);
// der Editor ändert diese Objekte und zeichnet neu.

const schema = schemaJson as unknown as ContentSchema
// Dieselben Objekte, die die Kataloge lesen: Änderungen hier erscheinen sofort auf der Seite
const docs: Record<string, Doc> = { home, nuggets, about, strategy, method, data } as unknown as Record<string, Doc>
const original = JSON.stringify(docs)
const originalDocs = JSON.parse(original) as Record<string, Doc>

// SHA-256 der Datei, wie sie in src/content/seiten/ liegt (2 Leerzeichen, Zeilenende)
async function fileHash(doc: Doc): Promise<string> {
  const bytes = new TextEncoder().encode(`${JSON.stringify(doc, null, 2)}\n`)
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}
const PAGE_IDS = Object.keys(schema.pages)
const LANG_NAMES: Record<ContentLang, string> = { de: 'Deutsch', fr: 'Français', it: 'Italiano' }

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

export function Editor({ session, onSwitch }: { session: Session | null; onSwitch: (v: View) => void }) {
  const [{ page, lang }, setPlace] = useState(initial)
  const [, bump] = useReducer((x: number) => x + 1, 0)
  const [selected, setSelected] = useState<Selected>(null)
  const [editing, setEditing] = useState<{ el: HTMLElement; page: string; path: string } | null>(null)
  const [hover, setHover] = useState<{ el: HTMLElement; page: string; path: string } | null>(null)
  const [status, setStatus] = useState<{ kind: 'ok' | 'error' | 'busy'; text: string } | null>(null)
  const [theme, setTheme] = useState<'light' | 'dark'>(() => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'))
  const [touched, setTouched] = useState<Record<string, Set<ContentLang>>>({})
  const preview = useRef<HTMLDivElement>(null)

  // Seite und Sprache in der Adresse: Die App liest sie von dort
  useEffect(() => {
    const target = routeOf(lang, page)
    if (location.pathname !== target) navigate(target)
  }, [page, lang])

  useEffect(() => {
    const root = document.documentElement
    root.dataset.theme = theme
    root.dataset.themeChosen = '1'
  }, [theme])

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
        setEditing({ el: host, ...f })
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
  const changedPages = PAGE_IDS.filter((p) => JSON.stringify(docs[p]) !== JSON.stringify(originalDocs[p]))

  const change = useCallback((p: string, path: string, l: ContentLang, text: string) => {
    setText(docs[p], path, l, text)
    setTouched((t) => ({ ...t, [`${p}:${path}`]: new Set([...(t[`${p}:${path}`] ?? []), l]) }))
    bump()
  }, [])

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

  const onPublish = async () => {
    if (errors.length) return
    setStatus({ kind: 'busy', text: 'Wird veröffentlicht …' })
    try {
      const files = Object.fromEntries(changedPages.map((p) => [p, docs[p]]))
      // Stand, auf dem die Änderung beruht: Hat sich die Datei auf main inzwischen geändert (z. B.
      // neuer Name), lehnt der Workflow ab, statt das Neuere zu überschreiben.
      const base = Object.fromEntries(await Promise.all(changedPages.map(async (p) => [p, await fileHash(originalDocs[p])] as const)))
      const res = await publish(session, files, base)
      for (const p of changedPages) originalDocs[p] = JSON.parse(JSON.stringify(docs[p]))
      setTouched({})
      setStatus({ kind: 'ok', text: res.message })
    } catch (e) {
      setStatus({ kind: 'error', text: e instanceof Error ? e.message : String(e) })
    }
  }

  const onDiscard = () => {
    for (const p of PAGE_IDS) {
      const fresh = JSON.parse(JSON.stringify(originalDocs[p])) as Doc
      for (const k of Object.keys(docs[p])) delete docs[p][k]
      Object.assign(docs[p], fresh)
    }
    setTouched({})
    setEditing(null)
    setSelected(null)
    bump()
  }

  return (
    <div className="ed-shell">
      <div className="ed-preview" ref={preview}>
        <App />
        {editing && (
          <InlineEditor
            key={`${editing.page}:${editing.path}:${lang}`}
            target={editing}
            lang={lang}
            onDone={(text) => {
              if (text != null) change(editing.page, editing.path, lang, text)
              setEditing(null)
            }}
          />
        )}
        {hover && !editing && hover.el.isConnected && (
          <ItemControls key={`${hover.page}:${hover.path}`} target={hover} root={preview.current} onChange={structure} />
        )}
      </div>
      <aside className="ed-panel" aria-label="Redaktion">
        <header className="ed-head">
          <strong>Politmap · Redaktion</strong>
          <ViewSwitch view="seiten" onSwitch={onSwitch} />
          {session?.mode === 'server' ? (
            // Konto: Stand der Veröffentlichungen, Notfallcodes, Token, Abmelden (deploy/redaktion/index.php)
            <a className="ed-user" href={`${import.meta.env.BASE_URL}konto`}>
              Konto
            </a>
          ) : (
            session?.user && <span className="ed-user">{session.user}</span>
          )}
        </header>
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
          <button type="button" className="ed-ghost" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? 'Hell' : 'Dunkel'}
          </button>
        </div>
        <p className="ed-hint">Text auf der Seite anklicken, um ihn zu ändern. Karten und Aufzählungen zeigen beim Darüberfahren Knöpfe.</p>

        <Fields page={page} lang={lang} selected={selected} onSelect={setSelected} onChange={change} onStructure={structure} errors={errors} />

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
          {status && <p className={`ed-status ed-${status.kind}`}>{status.text}</p>}
          <div className="ed-row">
            <span className="ed-count">{changedPages.length ? `Geändert: ${changedPages.map((p) => schema.pages[p].label).join(', ')}` : 'Keine Änderungen'}</span>
          </div>
          <div className="ed-row">
            <button type="button" className="ed-ghost" disabled={!changedPages.length} onClick={onDiscard}>
              Verwerfen
            </button>
            <button type="button" className="ed-primary" disabled={!changedPages.length || errors.length > 0 || status?.kind === 'busy'} onClick={onPublish}>
              {session?.mode === 'server' ? 'Veröffentlichen' : 'Lokal speichern'}
            </button>
          </div>
          {session?.mode === 'server' && <p className="ed-hint">Veröffentlichen prüft die Texte automatisch. Ist alles in Ordnung, sind sie nach wenigen Minuten online.</p>}
        </footer>
      </aside>
    </div>
  )
}

// --- Bearbeiten an Ort und Stelle ------------------------------------------------------------

const COPY = ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'lineHeight', 'letterSpacing', 'textTransform', 'textAlign', 'color', 'fontVariationSettings'] as const

function InlineEditor({ target, lang, onDone }: { target: { el: HTMLElement; page: string; path: string }; lang: ContentLang; onDone: (text: string | null) => void }) {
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
    const update = () => setRect(el.getBoundingClientRect())
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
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
  onChange,
  onStructure,
  errors,
}: {
  page: string
  lang: ContentLang
  selected: Selected
  onSelect: (s: Selected) => void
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
                disabled={((getAt(docs[page], list) as unknown[]) ?? []).length >= (ps.fields[list].max ?? 20)}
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
                    value={value?.[l] ?? ''}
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
