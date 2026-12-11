// Prüft die redaktionellen Inhaltsdateien (src/content/seiten/*.json) gegen src/content/schema.json.
// Läuft vor jedem Build (npm run build) und im Workflow, der Änderungen aus dem Editor veröffentlicht.
// Ein Fehler bricht ab: Dann wird nichts gebaut, und die Website bleibt beim letzten guten Stand.
// Die Regeln selbst stehen in src/content/rules.ts; der Editor zeigt dieselben Fehler beim Schreiben.
//
// Aufruf: node --experimental-strip-types scripts/check-content.mjs [Ordner]   (Standard: src/content)

import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { validateAll } from '../src/content/rules.ts'

const dir = process.argv[2] ?? join(import.meta.dirname, '..', 'src', 'content')
const schema = JSON.parse(readFileSync(join(dir, 'schema.json'), 'utf-8'))
const docs = {}
const errors = []
for (const f of readdirSync(join(dir, 'seiten')).filter((x) => x.endsWith('.json'))) {
  try {
    const raw = readFileSync(join(dir, 'seiten', f), 'utf-8')
    const doc = JSON.parse(raw)
    docs[f.replace(/\.json$/, '')] = doc
    // Genau die Form, die Editor und Workflow schreiben: Der Redaktionszugang vergleicht Hashes dieser
    // Dateien (Supervision CM1); anders formatiert, würde jede Veröffentlichung abgelehnt
    if (raw !== `${JSON.stringify(doc, null, 2)}\n`) {
      errors.push({ page: f.replace(/\.json$/, ''), path: '', message: 'Form weicht ab: JSON mit 2 Leerzeichen Einzug und Zeilenende am Schluss' })
    }
  } catch (e) {
    errors.push({ page: f, path: '', message: `nicht lesbar: ${e.message}` })
  }
}
errors.push(...validateAll(schema, docs))

if (errors.length) {
  console.error(`Inhalte: ${errors.length} Fehler\n${errors.map((e) => `- seiten/${e.page}.json ${e.path}: ${e.message}`).join('\n')}`)
  process.exit(1)
}
console.log(`Inhalte: ${Object.keys(schema.pages).length} Seiten geprüft, keine Fehler`)
