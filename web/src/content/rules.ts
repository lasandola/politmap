// Regeln für die redaktionellen Inhaltsdateien, geteilt von der Prüfung vor dem Build
// (scripts/check-content.mjs) und vom Editor, der dieselben Fehler sofort anzeigt.
// Ohne Abhängigkeiten, damit Node die Datei direkt ausführen kann (nur löschbare Typen).
//
// Geprüft wird nur, was die Website kaputt machen oder Falsches zeigen könnte, nicht der Stil:
// - jedes Feld steht im Schema, jedes Pflichtfeld ist da, in allen drei Sprachen und nicht leer;
// - nur erlaubte Auszeichnung (plain: keine, rich: **fett**, *kursiv*, [Text](Ziel)), kein HTML;
// - Links nur auf Abschnitte, eigene Seiten, eigene Dateien, E-Mail oder https;
// - Listen und Karten mit eindeutiger id und Anzahl innerhalb von min und max; mit ids im Schema
//   genau diese Einträge (die Website ordnet sie Grafiken zu, z. B. die Häppchen in nuggets.json);
// - Höchstlängen (Titel und Beschreibung für Suchmaschinen);
// - keine Ziffern: Zahlen aus Regeln oder Daten setzt die Website über Platzhalter wie {minVotes}
//   ein, nie der Text (Datenintegrität); jeder Platzhalter eines Felds muss in jeder Sprache stehen.
//   Ausnahmen im Schema: digits: true (ganzes Feld) und digits: 'articles' (nur Artikelnummern nach
//   «Art.» in Fundstellen von Gesetzen, z. B. «Art. 148, 149 und 156» oder «Art. 89 bis 93»: keine Zahl
//   aus Regeln oder Daten);
// - Französisch mit schmalem geschütztem Leerzeichen vor : ; ? ! und in « ».

export const LANGS = ['de', 'fr', 'it'] as const
export type ContentLang = (typeof LANGS)[number]
export const LINK_PAGES = ['report', 'votes', 'method', 'data', 'about', 'strategy', 'privacy']

export interface FieldSchema {
  kind: 'plain' | 'rich' | 'list' | 'cards'
  label: string
  max?: number
  min?: number
  item?: 'plain' | 'rich' | Record<string, FieldSchema>
  placeholders?: string[]
  digits?: boolean | 'articles'
  ids?: string[]
}
export interface PageSchema {
  label: string
  route: string
  fields: Record<string, FieldSchema>
}
export interface ContentSchema {
  version: number
  pages: Record<string, PageSchema>
}
export interface ContentError {
  page: string
  path: string // z. B. principles.items[ethik] [fr]
  message: string
}

type Json = unknown
const isObject = (v: Json): v is Record<string, Json> => v !== null && typeof v === 'object' && !Array.isArray(v)
export const isLocalized = (v: Json): v is Record<ContentLang, string> => isObject(v) && 'de' in v

// Artikelnummern in Fundstellen (digits: 'articles'): «Art. 61», «art. 148, 149, 150 et 156», «Art. 61a»,
// auch Bereiche «Art. 89 bis 93», «art. 89 à 93», «art. 84 e da 89 a 93» (nur zwischen zwei Artikelnummern)
const ART = '\\d+[a-z]?'
const ART_ITEM = `(?:${ART}(?: (?:bis|à) ${ART})?|da ${ART} a ${ART})`
const ARTICLES = new RegExp(`\\bart\\.[ \\u00a0]${ART_ITEM}(?:(?:, | (?:und|et|e) )${ART_ITEM})*`, 'gi')

const TOKEN = /\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|\*([^*\s][^*]*)\*/g

export function hrefError(href: string): string | null {
  if (/^#[a-z0-9-]+$/.test(href)) return null
  if (href.startsWith('@')) {
    const page = href.slice(1).split('#')[0]
    return LINK_PAGES.includes(page) ? null : `Link auf unbekannte Seite «${href}» (erlaubt: ${LINK_PAGES.map((p) => '@' + p).join(', ')})`
  }
  if (/^mailto:[^@\s]+@[^@\s]+\.[a-z]+$/i.test(href)) return null
  if (/^https:\/\/[^\s/]+\.[^\s]+$/.test(href)) return null
  if (/^\/(?!\/)[a-z0-9._/-]+$/i.test(href)) return null
  return `Linkziel «${href}» nicht erlaubt (#anker, @seite, mailto:, https://, /datei)`
}

// Fehler eines einzelnen Texts in einer Sprache (auch für die Anzeige im Editor)
export function textErrors(text: unknown, field: Pick<FieldSchema, 'kind' | 'max' | 'placeholders' | 'digits'>, lang: ContentLang): string[] {
  const out: string[] = []
  if (typeof text !== 'string' || text.trim() === '') return ['leer oder fehlt']
  if (text !== text.trim()) out.push('Leerzeichen am Anfang oder Ende')
  if (/\s{2,}/.test(text.replace(/ /g, ''))) out.push('doppelte Leerzeichen oder Zeilenumbruch')
  if (/<\/?[a-z!]/i.test(text)) out.push('HTML ist nicht erlaubt')
  // Unsichtbare Formatzeichen (z. B. Marken aus der Editor-Vorschau, Supervision CG1); erlaubt bleibt nur der weiche Trennstrich
  if (/[^\P{Cf}\u00AD]/u.test(text)) out.push('unsichtbare Formatzeichen sind nicht erlaubt')
  const allowed = field.placeholders ?? []
  const used = [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1])
  for (const name of used) {
    if (!allowed.includes(name)) {
      out.push(`Platzhalter {${name}} gibt es in diesem Feld nicht${allowed.length ? ` (erlaubt: ${allowed.map((a) => `{${a}}`).join(', ')})` : ''}`)
    }
  }
  for (const name of allowed) if (!used.includes(name)) out.push(`Platzhalter {${name}} fehlt: die Zahl käme sonst nicht mehr aus den Regeln`)
  if (/[{}]/.test(text.replace(/\{\w+\}/g, ''))) out.push('geschweifte Klammer ohne gültigen Platzhalter')
  if (field.digits === 'articles') {
    if (/\d/.test(text.replace(ARTICLES, ''))) out.push('Ziffern nur als Artikelnummer nach «Art.» (Fundstelle), sonst über Platzhalter')
  } else if (!field.digits && /\d/.test(text)) out.push('Ziffern sind nicht erlaubt: Zahlen aus Regeln oder Daten setzt die Website über Platzhalter ein')
  if (field.max && [...text].length > field.max) out.push(`${[...text].length} Zeichen, höchstens ${field.max}`)
  let rest = text
  if (field.kind === 'rich') {
    rest = text.replace(TOKEN, (_all, bold?: string, label?: string, href?: string, em?: string) => {
      if (href) {
        const e = hrefError(href)
        if (e) out.push(e)
      }
      return bold ?? label ?? em ?? ''
    })
  }
  if (/[*`[\]]|\]\(/.test(rest)) out.push(field.kind === 'rich' ? 'Auszeichnung nicht geschlossen oder nicht erlaubt' : 'Auszeichnung ist in diesem Feld nicht erlaubt')
  const bare = rest.replace(/https?:\/\/\S+|mailto:\S+/g, '')
  if (lang === 'fr' && (/[^ ][:;?!](\s|$)/.test(bare) || /«[^ ]|[^ ]»/.test(bare))) {
    out.push('Französisch: vor : ; ? ! und innerhalb von « » gehört ein schmales geschütztes Leerzeichen (U+202F)')
  }
  return out
}

// Alle Blätter (Felder mit Sprachen und Listen) einer Datei mit ihrem Pfad, ohne in Listen abzusteigen
export function leaves(value: Json, path: string[] = []): [string, Json][] {
  if (isLocalized(value) || Array.isArray(value) || !isObject(value)) return [[path.join('.'), value]]
  return Object.entries(value).flatMap(([k, v]) => leaves(v, [...path, k]))
}

export function validatePage(id: string, page: PageSchema, doc: Json): ContentError[] {
  const errors: ContentError[] = []
  const fail = (path: string, message: string) => errors.push({ page: id, path, message })
  const checkLocalized = (at: string, value: Json, field: Pick<FieldSchema, 'kind' | 'max' | 'placeholders' | 'digits'>) => {
    if (!isLocalized(value)) return fail(at, 'erwartet ein Feld mit de, fr und it')
    const extra = Object.keys(value).filter((k) => !(LANGS as readonly string[]).includes(k) && k !== 'id')
    if (extra.length) fail(at, `unbekannte Schlüssel ${extra.join(', ')}`)
    for (const lang of LANGS) for (const msg of textErrors(value[lang], field, lang)) fail(`${at} [${lang}]`, msg)
  }
  const found = new Map(leaves(doc))
  for (const path of found.keys()) if (!page.fields[path]) fail(path, 'Feld steht nicht im Schema')
  for (const [path, field] of Object.entries(page.fields)) {
    if (!found.has(path)) {
      fail(path, 'fehlt')
      continue
    }
    const value = found.get(path)
    if (field.kind !== 'list' && field.kind !== 'cards') {
      checkLocalized(path, value, field)
      continue
    }
    if (!Array.isArray(value)) {
      fail(path, 'erwartet eine Liste')
      continue
    }
    const min = field.min ?? 1
    const max = field.max ?? 20
    if (value.length < min || value.length > max) fail(path, `${value.length} Einträge, erlaubt ${min} bis ${max}`)
    const ids = new Set<string>()
    value.forEach((item: Json, i) => {
      const id = isObject(item) && typeof item.id === 'string' ? item.id : null
      const at = `${path}[${id ?? i}]`
      if (id === null || !/^[a-z0-9-]{1,40}$/.test(id)) fail(at, 'id fehlt oder enthält andere Zeichen als a–z, 0–9 und -')
      else if (ids.has(id)) fail(at, 'id doppelt')
      if (id) ids.add(id)
      if (field.kind === 'list') checkLocalized(at, item, { kind: field.item as 'plain' | 'rich' })
      else {
        const sub = field.item as Record<string, FieldSchema>
        for (const [key, f] of Object.entries(sub)) checkLocalized(`${at}.${key}`, isObject(item) ? item[key] : undefined, f)
        const extra = Object.keys(isObject(item) ? item : {}).filter((k) => k !== 'id' && !(k in sub))
        if (extra.length) fail(at, `unbekannte Felder ${extra.join(', ')}`)
      }
      if (id && field.ids && !field.ids.includes(id)) fail(at, `nur diese Einträge sind vorgesehen: ${field.ids.join(', ')} (die Website ordnet sie Grafiken zu)`)
    })
    for (const id of field.ids ?? []) if (!ids.has(id)) fail(`${path}[${id}]`, 'fehlt: die Website ordnet diesen Eintrag einer Grafik zu')
  }
  return errors
}

export function validateAll(schema: ContentSchema, docs: Record<string, Json>): ContentError[] {
  const errors: ContentError[] = []
  for (const id of Object.keys(docs)) if (!schema.pages[id]) errors.push({ page: id, path: '', message: 'Seite steht nicht in schema.json' })
  for (const [id, page] of Object.entries(schema.pages)) {
    if (!(id in docs)) errors.push({ page: id, path: '', message: 'Datei fehlt' })
    else errors.push(...validatePage(id, page, docs[id]))
  }
  return errors
}
