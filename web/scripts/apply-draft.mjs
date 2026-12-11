// Übernimmt einen Entwurf aus dem Redaktionszugang (/redaktion/api/entwurf/<id>) in die
// Inhaltsdateien und schreibt eine lesbare Liste der Änderungen (Workflow inhalte.yml).
// Aufruf: node scripts/apply-draft.mjs <entwurf.json> <aenderungen.md>
// Schreibt nur src/content/seiten/<seite>.json für Seiten aus schema.json; alles andere bricht ab.
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const [draftFile, reportFile] = process.argv.slice(2)
if (!draftFile || !reportFile) {
  console.error('Aufruf: node scripts/apply-draft.mjs <entwurf.json> <aenderungen.md>')
  process.exit(2)
}
const dir = join(import.meta.dirname, '..', 'src', 'content')
const pages = Object.keys(JSON.parse(readFileSync(join(dir, 'schema.json'), 'utf-8')).pages)
const draft = JSON.parse(readFileSync(draftFile, 'utf-8'))
const files = draft?.files
if (!files || typeof files !== 'object' || Array.isArray(files) || Object.keys(files).length === 0) {
  console.error('Entwurf ohne Dateien')
  process.exit(1)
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
for (const [page, doc] of Object.entries(files)) {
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
writeFileSync(reportFile, report.length ? report.join('\n') : 'Keine Änderung gegenüber main.\n')
console.log(report.length ? `${report.filter((l) => l.startsWith('| ') && !l.startsWith('| Feld')).length} Felder geändert` : 'keine Änderung')
