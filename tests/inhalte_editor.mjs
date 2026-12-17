// Editor-Seite des Vertragstests «Inhalte» (tests/test_inhalte_vertrag.py): erzeugt Entwürfe mit
// dem Code des Editors (web/src/editor), wie Editor.tsx und KiTexte.tsx sie vor POST api/publish
// bauen. Nichts nachgebaut: Seiten ändert model.ts, KI-Texte ändert kiModel.ts auf den Daten des
// Dashboards (normalize), den Rumpf baut draft.ts.
//
// Aufruf: node --experimental-strip-types --no-warnings tests/inhalte_editor.mjs <auftrag.json>
// Auftrag: {"pages": [Schritt], "dashboard": <Datei von monitor texts dashboard>,
//           "businesses": [Schritt]}
//   Seiten:   {"op": "setText", "page", "path", "lang", "text"}
//             {"op": "moveItem", "page", "list", "id", "by"}
//   KI-Texte: {"op": "setAction", "id", "action"} {"op": "setEdit", "id", "edit"}
//             {"op": "setEditOverride", "id", "kind", "lang", "checks", "on"}
// Ausgabe (stdout, JSON): {"pages": Rumpf oder null, "businesses": Rumpf oder null}
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { businessesDraft, pagesDraft } from '../web/src/editor/draft.ts'
import { normalize, setAction, setEdit, setEditOverride } from '../web/src/editor/kiModel.ts'
import { moveItem, setText } from '../web/src/editor/model.ts'

const order = JSON.parse(readFileSync(process.argv[2], 'utf-8'))
const content = join(import.meta.dirname, '..', 'web', 'src', 'content')
const fail = (msg) => {
  console.error(msg)
  process.exit(1)
}

async function pages(steps) {
  // Wie Editor.tsx: alle Seiten aus schema.json, geladen aus src/content/seiten/, dazu eine Kopie
  // als Stand vor der Änderung
  const schema = JSON.parse(readFileSync(join(content, 'schema.json'), 'utf-8'))
  const ids = Object.keys(schema.pages)
  const docs = Object.fromEntries(ids.map((p) => [p, JSON.parse(readFileSync(join(content, 'seiten', `${p}.json`), 'utf-8'))]))
  const originals = JSON.parse(JSON.stringify(docs))
  for (const s of steps) {
    if (!docs[s.page]) fail(`Unbekannte Seite ${s.page}`)
    if (s.op === 'setText') setText(docs[s.page], s.path, s.lang, s.text)
    else if (s.op === 'moveItem') moveItem(docs[s.page], s.list, s.id, s.by)
    else fail(`Unbekannter Schritt ${s.op}`)
  }
  return pagesDraft(docs, originals, ids)
}

function businesses(file, steps) {
  const data = normalize(JSON.parse(readFileSync(file, 'utf-8')))
  let draft = {}
  for (const s of steps) {
    const b = data.businesses.find((x) => x.id === s.id)
    if (!b) fail(`Geschäft ${s.id} nicht im Dashboard`)
    if (s.op === 'setAction') draft = setAction(draft, b, s.action)
    else if (s.op === 'setEdit') draft = setEdit(draft, b, s.edit)
    else if (s.op === 'setEditOverride') draft = setEditOverride(draft, b, s.kind, s.lang, s.checks, s.on, data.hard)
    else fail(`Unbekannter Schritt ${s.op}`)
  }
  return businessesDraft(draft)
}

const out = {
  pages: order.pages ? await pages(order.pages) : null,
  businesses: order.businesses ? businesses(order.dashboard, order.businesses) : null,
}
process.stdout.write(JSON.stringify(out))
