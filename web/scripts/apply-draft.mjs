// Übernimmt einen Entwurf aus dem Redaktionszugang (/redaktion/api/entwurf/<id>) in die
// Inhaltsdateien und schreibt eine lesbare Liste der Änderungen (Workflow inhalte.yml).
// Aufruf: node scripts/apply-draft.mjs <entwurf.json> <aenderungen.md>
// Schreibt nur src/content/seiten/<seite>.json für Seiten aus schema.json; alles andere bricht ab.
// KI-Texte (Teil `businesses`, Dashboard): hier nur Form und Stand prüfen und die Aktionen ohne
// Satztext auflisten (Commit-Text, mit übersteuerten harten Regeln); die Dateien ändert danach
// `python -m pipeline.texts apply-draft`. Namen von Ratsmitgliedern sperren seit
// config/texts.yaml 0.22.0 nicht mehr; die Pipeline meldet sie danach als Hinweis person_name
// (mit den Namen aus den Rohdaten, die der Workflow erst nach diesem Schritt lädt). `translate` (fr und
// it nach einer Bearbeitung in de neu übersetzen) steht in der Liste als Auftrag; welche Aufträge
// gelten, schreibt danach `pipeline.texts apply-draft --translate-out`. Neue Belege (`facts`,
// im amtlichen Text markiert) und neue Sätze (hinten angehängt) prüft es hier nur in der Form;
// ob ein Zitat im amtlichen Text steht, prüft die Pipeline mit den Rohdaten. Die Liste nennt nie
// Zitat oder Satztext.
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const [draftFile, reportFile] = process.argv.slice(2)
if (!draftFile || !reportFile) {
  console.error('Aufruf: node scripts/apply-draft.mjs <entwurf.json> <aenderungen.md>')
  process.exit(2)
}
const dir = join(import.meta.dirname, '..', 'src', 'content')
const businessDir = join(import.meta.dirname, '..', '..', 'content', 'businesses')
const pages = Object.keys(JSON.parse(readFileSync(join(dir, 'schema.json'), 'utf-8')).pages)
const draft = JSON.parse(readFileSync(draftFile, 'utf-8'))
const isObj = (x) => !!x && typeof x === 'object' && !Array.isArray(x)
// Ohne Seitentexte kommt `files` leer ({} oder [] aus PHP)
const files = draft?.files ?? {}
const businesses = draft?.businesses ?? {}
const noFiles = (Array.isArray(files) && files.length === 0) || (isObj(files) && Object.keys(files).length === 0)
if ((!noFiles && !isObj(files)) || !isObj(businesses) || (noFiles && Object.keys(businesses).length === 0)) {
  console.error('Entwurf ohne Dateien')
  process.exit(1)
}
const fail = (msg) => {
  console.error(msg)
  process.exit(1)
}

// --- KI-Texte zuerst prüfen (vor dem Schreiben der Seiten): Form wie deploy/redaktion/lib.php,
// Stand wie die Datei auf main
// Textarten, Sprachen und Grenzen aus der Vertragsdatei (erzeugt aus config/texts.yaml mit
// `monitor texts vertrag`), wie Zugang und Dashboard; ohne sie bricht der Schritt ab
const vertrag = JSON.parse(readFileSync(join(import.meta.dirname, '..', '..', 'deploy', 'redaktion', 'ki-vertrag.json'), 'utf-8'))
const KIND_LABEL = { teaser: 'Kurztext', summary: 'Zusammenfassung', summaryEasy: 'Einfache Sprache' }
const KINDS = Object.fromEntries(vertrag.kinds.map((k) => [k, KIND_LABEL[k] ?? k]))
const LANGS = vertrag.languages
const ACTIONS = { approve: 'freigegeben', reject: 'abgelehnt', reset: 'Eingriff aufgehoben' }
const NO_OVERRIDE = vertrag.notOverridable // nie übersteuerbar (review.not_overridable)
// Neue Belege wie im Zugang
const MAX_NEW_FACTS = vertrag.maxNewFacts
const MAX_QUOTE_CHARS = vertrag.quoteMaxChars
const SOURCE_FIELDS = Object.keys(vertrag.sourceFields)
const FACT_ID = /^[A-Za-z0-9_-]{1,16}$/
const NEW_REF = /^n[0-9]+$/
// Verweis eines neuen Belegs: n1 bis n<MAX_NEW_FACTS>, ohne führende Null
const isNewRef = (ref) => typeof ref === 'string' && /^n[1-9][0-9]*$/.test(ref) && Number(ref.slice(1)) <= MAX_NEW_FACTS

// Sätze pro Sprache und Textart in der Datei auf main, Schlüssel «de/summary». store.py schreibt
// texts in Blockform: «  <Sprache>:», «    <Textart>:», je Satz eine Zeile «    - …», die übrigen
// Zeilen des Satzes tiefer eingerückt. Leer schreibt es eine Textart als «[]», eine Sprache als
// «{}» und texts als «texts: {}» (etwa wenn ein Entwurf alle Sätze löscht), fehlend als «null»:
// alles 0 Sätze, wie in review.py. Ohne YAML-Parser (der Schritt läuft nur mit node); eine
// andere Form gibt null, damit nichts falsch gezählt wird. Probe mit Ausgaben von store.dump:
// scripts/fixtures/store/ (tests/test_texts_hand_facts.py hält sie gleich).
const LANG_LINE = new RegExp(`^  (${LANGS.join('|')}):( \\{\\}| null)?$`)
const KIND_LINE = new RegExp(`^    (${Object.keys(KINDS).join('|')}):( \\[\\]| null)?$`)
function sentenceCounts(yaml) {
  const counts = new Map()
  let inTexts = false
  let key = null
  let lang = null
  for (const line of yaml.split('\n')) {
    if (line.trim() === '' || line.startsWith('#')) continue
    if (!line.startsWith(' ')) {
      inTexts = line === 'texts:'
      lang = key = null
      continue
    }
    if (!inTexts) continue
    const l = LANG_LINE.exec(line)
    const k = KIND_LINE.exec(line)
    if (l) [lang, key] = [l[2] ? null : l[1], null]
    else if (k && lang) {
      counts.set(`${lang}/${k[1]}`, 0)
      key = k[2] ? null : `${lang}/${k[1]}`
    } else if (line.startsWith('    - ') && key) counts.set(key, counts.get(key) + 1)
    else if (!line.startsWith('      ') || !key) return null
  }
  return counts
}

const kiLines = []
for (const [id, item] of Object.entries(businesses)) {
  if (!/^[1-9][0-9]{0,11}$/.test(id) || !isObj(item)) fail(`KI-Texte: Geschäft ${id.slice(0, 20)} ungültig`)
  const file = join(businessDir, `${id}.yaml`)
  if (!existsSync(file)) fail(`::error::Geschäft ${id}: keine Datei auf main`)
  const current = readFileSync(file)
  const number = /^number:\s*'?([0-9][0-9.]*)'?\s*$/m.exec(current.toString('utf-8'))?.[1] ?? id
  if (item.base !== createHash('sha256').update(current).digest('hex')) {
    fail(`::error::Geschäft ${number} hat sich auf main geändert, seit das Dashboard geladen wurde. Dashboard neu laden und die Änderung noch einmal machen.`)
  }
  const actions = item.actions ?? []
  const edits = item.edits ?? []
  if (!Array.isArray(actions) || !Array.isArray(edits) || actions.length + edits.length === 0) fail(`Geschäft ${number}: keine Änderung`)
  for (const a of actions) {
    if (!isObj(a) || !KINDS[a.kind] || !ACTIONS[a.action]) fail(`Geschäft ${number}: Aktion ungültig`)
    const langs = a.action === 'approve' ? a.languages : []
    if (!Array.isArray(langs) || (a.action === 'approve' && !langs.length) || langs.some((l) => !LANGS.includes(l))) fail(`Geschäft ${number}: Sprachen ungültig`)
    // Übersteuerte harte Regeln (override, nur beim Freigeben): nur Codes in die Liste, nie eine
    // Regel aus NO_OVERRIDE; ob es harte Regeln sind, prüft pipeline.texts apply-draft gegen
    // review.hard_checks
    const over = a.override
    if (over !== undefined && (a.action !== 'approve' || !isObj(over) || !Object.keys(over).length)) fail(`Geschäft ${number}: Übersteuern ungültig`)
    const overridden = []
    for (const l of LANGS) {
      if (!over || !(l in over)) continue
      const checks = over[l]
      if (!langs.includes(l) || !Array.isArray(checks) || !checks.length || checks.some((c) => typeof c !== 'string' || !/^[a-z][a-z_]{0,39}$/.test(c))) {
        fail(`Geschäft ${number}: Übersteuern ungültig`)
      }
      const never = checks.find((c) => NO_OVERRIDE.includes(c))
      if (never) fail(`Geschäft ${number}: Übersteuern ungültig, ${never} lässt sich nie übersteuern`)
      overridden.push(`${l}: ${checks.join(', ')}`)
    }
    if (over && Object.keys(over).some((l) => !LANGS.includes(l))) fail(`Geschäft ${number}: Übersteuern ungültig`)
    kiLines.push(`- ${number}: ${KINDS[a.kind]} ${ACTIONS[a.action]}${langs.length ? ` (${langs.join(', ')})` : ''}${overridden.length ? `, übersteuert ${overridden.join('; ')}` : ''}`)
  }
  // Neue Sätze: hinten angehängt, lückenlos ab Anzahl Sätze + 1, immer mit Text (nie löschen)
  const counts = edits.length ? sentenceCounts(current.toString('utf-8')) : new Map()
  if (!counts) fail(`::error::Geschäft ${number}: Sätze in der Datei nicht zählbar (Form von content/businesses geändert?)`)
  const slots = new Set()
  const added = new Map()
  for (const e of edits) {
    if (!isObj(e) || !KINDS[e.kind] || !LANGS.includes(e.lang) || !Number.isInteger(e.sentence) || e.sentence < 1) fail(`Geschäft ${number}: Bearbeitung ungültig`)
    if (e.delete !== true && typeof e.text !== 'string') fail(`Geschäft ${number}: Bearbeitung ohne Text`)
    if (e.delete !== true && (!Array.isArray(e.facts ?? []) || (e.facts ?? []).some((f) => typeof f !== 'string' || !FACT_ID.test(f)))) {
      fail(`Geschäft ${number}: Belege zu ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} ungültig`)
    }
    const key = `${e.lang}/${e.kind}`
    if (slots.has(`${key}/${e.sentence}`)) fail(`Geschäft ${number}: ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} zweimal`)
    slots.add(`${key}/${e.sentence}`)
    const n = counts.get(key) ?? 0
    if (e.sentence > n) {
      if (e.delete === true) fail(`Geschäft ${number}: ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} gibt es nicht, löschen geht nicht`)
      added.set(key, [...(added.get(key) ?? []), e.sentence])
    }
    // Nie den Satztext: Der Commit nennt nur Nummer, Textart, Sprache und Satz
    kiLines.push(`- ${number}: ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} ${e.delete === true ? 'gelöscht' : e.sentence > n ? 'neu' : 'bearbeitet'}`)
  }
  for (const [key, list] of added) {
    const n = counts.get(key) ?? 0
    const [lang, kind] = key.split('/')
    if (list.sort((a, b) => a - b).some((s, i) => s !== n + 1 + i)) fail(`Geschäft ${number}: ${KINDS[kind]} ${lang}: neue Sätze lückenlos ab Satz ${n + 1} anhängen`)
  }
  // Neue Belege: Form wie im Zugang (deploy/redaktion/lib.php, new_facts); jeder von einem Satz
  // genannt, und ein Satz nennt n… nur, wenn er unter facts steht. Meldungen ohne Zitat.
  // Fehlend, null und [] heissen: keine neuen Belege (wie review.py und der Zugang)
  const refs = new Set()
  const newFacts = item.facts ?? []
  if (!Array.isArray(newFacts)) fail(`Geschäft ${number}: neue Belege als Liste`)
  if (newFacts.length > MAX_NEW_FACTS) fail(`Geschäft ${number}: höchstens ${MAX_NEW_FACTS} neue Belege`)
  for (const f of newFacts) {
    if (!isObj(f) || Object.keys(f).some((k) => !['ref', 'field', 'quote'].includes(k)) || !isNewRef(f.ref)) {
      fail(`Geschäft ${number}: neuer Beleg ungültig`)
    }
    if (refs.has(f.ref)) fail(`Geschäft ${number}: neuer Beleg ${f.ref} zweimal`)
    refs.add(f.ref)
    if (!SOURCE_FIELDS.includes(f.field)) fail(`Geschäft ${number}: neuer Beleg ${f.ref}: Feld unbekannt`)
    // eslint-disable-next-line no-control-regex
    if (typeof f.quote !== 'string' || !/[^\s\u0085\u00ad\u200b]/u.test(f.quote) || [...f.quote].length > MAX_QUOTE_CHARS || /[\u0000-\u001f\u007f]/.test(f.quote)) {
      fail(`Geschäft ${number}: neuer Beleg ${f.ref}: Zitat leer, zu lang (höchstens ${MAX_QUOTE_CHARS} Zeichen) oder mit Steuerzeichen`)
    }
  }
  const named = new Set()
  for (const e of edits) {
    for (const f of e.delete === true ? [] : (e.facts ?? [])) {
      if (!NEW_REF.test(f)) continue
      if (!refs.has(f)) fail(`Geschäft ${number}: ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} nennt einen neuen Beleg, der im Entwurf fehlt`)
      named.add(f)
    }
  }
  for (const ref of refs) if (!named.has(ref)) fail(`Geschäft ${number}: neuer Beleg ${ref} wird von keinem Satz genannt`)
  if (refs.size) kiLines.push(`- ${number}: ${refs.size === 1 ? '1 neuer Beleg' : `${refs.size} neue Belege`} von Hand markiert`)
  // fr und it danach neu übersetzen: Form wie im Zugang (deploy/redaktion/lib.php, translate_order)
  const tr = item.translate
  if (tr !== undefined) {
    const deKinds = new Set(edits.filter((e) => e.lang === 'de').map((e) => e.kind))
    const kinds = isObj(tr) && Array.isArray(tr.kinds) ? tr.kinds : []
    const ok =
      isObj(tr) &&
      Object.keys(tr).every((k) => k === 'session' || k === 'kinds') &&
      Number.isInteger(tr.session) &&
      tr.session >= 1000 &&
      tr.session <= 9999 &&
      kinds.length > 0 &&
      new Set(kinds).size === kinds.length &&
      kinds.every((k) => typeof k === 'string' && Object.hasOwn(KINDS, k) && deKinds.has(k) && !actions.some((a) => a.kind === k && a.action !== 'approve'))
    if (!ok) fail(`Geschäft ${number}: Übersetzen ungültig`)
    for (const k of Object.keys(KINDS)) if (kinds.includes(k)) kiLines.push(`- ${number}: ${KINDS[k]} de bearbeitet, fr und it danach neu übersetzen`)
  }
}

// Felder mit ihrem Pfad; Listenelemente über ihre id, damit Verschieben als solches erkennbar ist
function flatten(value, path, out) {
  if (typeof value === 'string') out.set(path, value)
  else if (Array.isArray(value)) {
    out.set(`${path} (Reihenfolge)`, value.map((v, i) => v?.id ?? String(i)).join(', '))
    value.forEach((v, i) => flatten(v, `${path}[${v?.id ?? i}]`, out))
  } else if (value && typeof value === 'object') {
    for (const [k, v] of Object.entries(value)) if (k !== 'id') flatten(v, path ? `${path}.${k}` : k, out)
  }
  return out
}

// Text wörtlich zeigen: Markdown und HTML der Zusammenfassung maskieren (Supervision CK5, sonst lüde
// etwa ![](https://…) ein fremdes Bild)
const escape = (s) => s.replace(/[&\\`*_{}[\]()#+!|<>~-]/g, (c) => `&#${c.charCodeAt(0)};`)
const quote = (s) => (s === undefined ? '–' : `«${escape(s)}»`)
const report = []
for (const [page, doc] of Object.entries(noFiles ? {} : files)) {
  if (!pages.includes(page)) {
    console.error(`Unbekannte Seite im Entwurf: ${page}`)
    process.exit(1)
  }
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) {
    console.error(`Seite ${page}: kein Objekt`)
    process.exit(1)
  }
  const file = join(dir, 'seiten', `${page}.json`)
  const current = readFileSync(file)
  // Nur auf dem Stand anwenden, den der Editor geladen hatte; sonst würde ganz Neueres auf main
  // (z. B. ein neuer Name in allen Texten) mit dem alten Stand überschrieben
  const hash = createHash('sha256').update(current).digest('hex')
  if (draft.base?.[page] !== hash) {
    console.error(`::error::Seite ${page} hat sich auf main geändert, seit der Editor geladen wurde. Editor neu laden und die Änderung noch einmal machen.`)
    process.exit(1)
  }
  const before = flatten(JSON.parse(current.toString('utf-8')), '', new Map())
  const after = flatten(doc, '', new Map())
  const rows = []
  for (const key of new Set([...before.keys(), ...after.keys()])) {
    if (before.get(key) !== after.get(key)) rows.push(`| ${key} | ${quote(before.get(key))} | ${quote(after.get(key))} |`)
  }
  writeFileSync(file, `${JSON.stringify(doc, null, 2)}\n`)
  if (rows.length) report.push(`### ${page}`, '', '| Feld | vorher | neu |', '|---|---|---|', ...rows, '')
}
if (kiLines.length) report.push('### KI-Texte', '', ...kiLines, '')

writeFileSync(reportFile, report.length ? report.join('\n') : 'Keine Änderung gegenüber main.\n')
const fields = report.filter((l) => l.startsWith('| ') && !l.startsWith('| Feld')).length
console.log([fields ? `${fields} Felder geändert` : '', kiLines.length ? `${kiLines.length} Änderungen an KI-Texten` : ''].filter(Boolean).join(', ') || 'keine Änderung')
