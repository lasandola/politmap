// Übernimmt einen Entwurf aus dem Redaktionszugang (/redaktion/api/entwurf/<id>) in die
// Inhaltsdateien und schreibt eine lesbare Liste der Änderungen (Workflow inhalte.yml).
// Aufruf: node scripts/apply-draft.mjs <entwurf.json> <aenderungen.md>
// Schreibt nur src/content/seiten/<seite>.json für Seiten aus schema.json; alles andere bricht ab.
// KI-Texte (Teil `businesses`, Dashboard): hier nur Form und Stand prüfen und die Aktionen ohne
// Satztext auflisten (Commit-Text, mit übersteuerten harten Regeln); die Dateien ändert danach
// `python -m pipeline.texts apply-draft`. Namen von Ratsmitgliedern (neue Namen in einer
// Bearbeitung, ein voller Name bei override person_name) prüft erst die Pipeline: Die Namen
// kommen aus den Rohdaten, und die lädt der Workflow erst nach diesem Schritt. `translate` (fr und
// it nach einer Bearbeitung in de neu übersetzen) steht in der Liste als Auftrag; welche Aufträge
// gelten, schreibt danach `pipeline.texts apply-draft --translate-out`.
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
const KINDS = { teaser: 'Kurztext', summary: 'Zusammenfassung', summaryEasy: 'Einfache Sprache' }
const LANGS = ['de', 'fr', 'it']
const ACTIONS = { approve: 'freigegeben', reject: 'abgelehnt', reset: 'Eingriff aufgehoben' }
// Nie übersteuerbar (review.not_overridable in config/texts.yaml, wie NO_OVERRIDE im Dashboard
// und NOT_OVERRIDABLE im Zugang; Probe scripts/apply-draft.test.mjs)
const NO_OVERRIDE = ['missing_text', 'quote_not_found']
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
  for (const e of edits) {
    if (!isObj(e) || !KINDS[e.kind] || !LANGS.includes(e.lang) || !Number.isInteger(e.sentence) || e.sentence < 1) fail(`Geschäft ${number}: Bearbeitung ungültig`)
    if (e.delete !== true && typeof e.text !== 'string') fail(`Geschäft ${number}: Bearbeitung ohne Text`)
    // Nie den Satztext: Der Commit nennt nur Nummer, Textart, Sprache und Satz
    kiLines.push(`- ${number}: ${KINDS[e.kind]} ${e.lang}, Satz ${e.sentence} ${e.delete === true ? 'gelöscht' : 'bearbeitet'}`)
  }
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
