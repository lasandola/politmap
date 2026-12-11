// Datenmodell des Editors: Felder über ihren Pfad lesen und ändern, Listen umordnen, Auszeichnung
// zwischen Text (**fett**, *kursiv*, [Text](Ziel), {platzhalter}) und HTML im Eingabefeld umwandeln.
// Pfade wie in content/rules.ts: «sections.scope.lead», «principles.items[ethik]», «principles[rules].title».
import type { ContentLang, FieldSchema, PageSchema } from '../content/rules'

export type Json = unknown
export type Doc = Record<string, Json>
export type LocalizedField = Record<ContentLang, string> & { id?: string }

const STEP = /([^.[\]]+)|\[([^\]]+)\]/g

function steps(path: string): { key: string; byId: boolean }[] {
  return [...path.matchAll(STEP)].map((m) => (m[1] != null ? { key: m[1], byId: false } : { key: m[2], byId: true }))
}

export function getAt(doc: Json, path: string): Json {
  let cur: Json = doc
  for (const s of steps(path)) {
    if (cur == null || typeof cur !== 'object') return undefined
    cur = s.byId ? (cur as { id?: string }[]).find((x) => x?.id === s.key) : (cur as Record<string, Json>)[s.key]
  }
  return cur
}

// Liste und id eines Eintrags: «principles.items[ethik]» → { list: 'principles.items', id: 'ethik', rest: '' }
export function itemOf(path: string): { list: string; id: string; rest: string } | null {
  const m = /^(.*?)\[([^\]]+)\](.*)$/.exec(path)
  return m ? { list: m[1], id: m[2], rest: m[3].replace(/^\./, '') } : null
}

// Schema eines Felds, auch für Felder in Listen und Karten
export function fieldOf(page: PageSchema, path: string): { field: FieldSchema; list?: FieldSchema } | null {
  const it = itemOf(path)
  if (!it) return page.fields[path] ? { field: page.fields[path] } : null
  const list = page.fields[it.list]
  if (!list) return null
  if (list.kind === 'list') return { field: { kind: list.item as 'plain' | 'rich', label: list.label }, list }
  const sub = (list.item as Record<string, FieldSchema>)[it.rest]
  return sub ? { field: { ...sub, label: `${list.label}: ${sub.label}` }, list } : null
}

export function setText(doc: Json, path: string, lang: ContentLang, text: string) {
  const f = getAt(doc, path) as LocalizedField | undefined
  if (f && typeof f === 'object') f[lang] = text
}

const NEW_TEXT: Record<ContentLang, string> = { de: 'Neuer Punkt', fr: 'Nouveau point', it: 'Nuovo punto' }
const NEW_TITLE: Record<ContentLang, string> = { de: 'Neue Karte', fr: 'Nouvelle carte', it: 'Nuova scheda' }
const NEW_BODY: Record<ContentLang, string> = { de: 'Text der Karte', fr: 'Texte de la carte', it: 'Testo della scheda' }

function newId(list: { id?: string }[]): string {
  for (;;) {
    const id = `neu-${Math.random().toString(36).slice(2, 6)}`
    if (!list.some((x) => x.id === id)) return id
  }
}

export function moveItem(doc: Json, list: string, id: string, by: -1 | 1) {
  const arr = getAt(doc, list) as { id?: string }[]
  const i = arr.findIndex((x) => x.id === id)
  const j = i + by
  if (i < 0 || j < 0 || j >= arr.length) return
  ;[arr[i], arr[j]] = [arr[j], arr[i]]
}

export function removeItem(doc: Json, list: string, id: string) {
  const arr = getAt(doc, list) as { id?: string }[]
  const i = arr.findIndex((x) => x.id === id)
  if (i >= 0) arr.splice(i, 1)
}

// Neuer Eintrag nach «after» (oder am Ende); gibt den Pfad des ersten Textfelds zurück
export function addItem(doc: Json, list: string, schema: FieldSchema, after?: string): string {
  const arr = getAt(doc, list) as { id?: string }[]
  const id = newId(arr)
  const item =
    schema.kind === 'cards'
      ? { id, ...Object.fromEntries(Object.keys(schema.item as object).map((k, n) => [k, { ...(n === 0 ? NEW_TITLE : NEW_BODY) }])) }
      : { id, ...NEW_TEXT }
  const i = after ? arr.findIndex((x) => x.id === after) : -1
  arr.splice(i < 0 ? arr.length : i + 1, 0, item)
  return schema.kind === 'cards' ? `${list}[${id}].${Object.keys(schema.item as object)[0]}` : `${list}[${id}]`
}

// Alle Textfelder einer Seite mit Pfad und Schema, in der Reihenfolge des Schemas
export function textFields(page: PageSchema, doc: Json): { path: string; field: FieldSchema; list?: string }[] {
  const out: { path: string; field: FieldSchema; list?: string }[] = []
  for (const [path, field] of Object.entries(page.fields)) {
    if (field.kind === 'plain' || field.kind === 'rich') out.push({ path, field })
    else {
      const arr = (getAt(doc, path) as { id: string }[] | undefined) ?? []
      for (const item of arr) {
        if (field.kind === 'list') out.push({ path: `${path}[${item.id}]`, field: { kind: field.item as 'plain' | 'rich', label: field.label }, list: path })
        else for (const [k, sub] of Object.entries(field.item as Record<string, FieldSchema>)) out.push({ path: `${path}[${item.id}].${k}`, field: { ...sub, label: `${field.label}: ${sub.label}` }, list: path })
      }
    }
  }
  return out
}

// --- Auszeichnung <-> HTML im Eingabefeld ----------------------------------------------------

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const TOKEN = /\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|\*([^*\s][^*]*)\*|\{(\w+)\}/g

export function toHtml(text: string, rich: boolean): string {
  let out = ''
  let last = 0
  for (const m of text.matchAll(TOKEN)) {
    const at = m.index ?? 0
    const isMarkup = m[5] == null
    if (isMarkup && !rich) continue
    out += esc(text.slice(last, at))
    if (m[1] != null) out += `<strong>${esc(m[1])}</strong>`
    else if (m[2] != null) out += `<a href="${esc(m[3])}">${esc(m[2])}</a>`
    else if (m[4] != null) out += `<em>${esc(m[4])}</em>`
    else out += `<span class="ed-ph" contenteditable="false" data-ph="${esc(m[5])}">${esc(m[5])}</span>`
    last = at + m[0].length
  }
  return out + esc(text.slice(last))
}

export function fromHtml(root: Node, rich: boolean): string {
  const walk = (n: Node): string => {
    if (n.nodeType === Node.TEXT_NODE) return (n.nodeValue ?? '').replace(/[\n\r\t]+/g, ' ').replace(/ /g, ' ')
    if (n.nodeType !== Node.ELEMENT_NODE) return ''
    const el = n as HTMLElement
    if (el.dataset.ph) return `{${el.dataset.ph}}`
    const inner = [...el.childNodes].map(walk).join('')
    if (el.tagName === 'BR') return ' '
    if (!rich) return inner
    const tag = el.tagName
    // Leerzeichen gehören nicht in die Auszeichnung: «**fett **» würde nicht erkannt
    const wrap = (mark: string) => {
      const t = inner.trim()
      if (!t) return inner
      const lead = inner.slice(0, inner.length - inner.trimStart().length)
      const trail = inner.slice(inner.trimEnd().length)
      return `${lead}${mark}${t}${mark}${trail}`
    }
    if (tag === 'STRONG' || tag === 'B') return wrap('**')
    if (tag === 'EM' || tag === 'I') return wrap('*')
    if (tag === 'A') {
      const href = el.getAttribute('href') ?? ''
      return href ? `[${inner.trim()}](${href})` : inner
    }
    if (tag === 'SPAN' && el.style.fontWeight && Number(el.style.fontWeight) >= 600) return wrap('**')
    if (tag === 'SPAN' && el.style.fontStyle === 'italic') return wrap('*')
    return inner
  }
  // Marken der Vorschau und andere unsichtbare Formatzeichen fallen weg (Supervision CG1), weicher Trennstrich bleibt
  return [...root.childNodes].map(walk).join('').replace(/[^\P{Cf}\u00AD]/gu, '').replace(/ {2,}/g, ' ').replace(/\*\*\*\*/g, '').trim()
}
