// Probe für das Datenmodell des Editors (src/editor/model.ts): Pfade, Listen, Karten.
// Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { validateAll } from '../src/content/rules.ts'
import { addItem, getAt, itemOf, moveItem, removeItem, setText, textFields } from '../src/editor/model.ts'

const dir = join(import.meta.dirname, '..', 'src', 'content')
const schema = JSON.parse(readFileSync(join(dir, 'schema.json'), 'utf-8'))
const load = () => Object.fromEntries(Object.keys(schema.pages).map((p) => [p, JSON.parse(readFileSync(join(dir, 'seiten', `${p}.json`), 'utf-8'))]))

test('Pfade lesen und schreiben', () => {
  const docs = load()
  assert.equal(getAt(docs.method, 'sections.filter.lead').de.includes('{minVotes}'), true)
  assert.equal(getAt(docs.home, 'principles[raete].title').de, docs.home.principles[1].title.de)
  setText(docs.about, 'principles.items[nachpruefbar]', 'fr', 'Vérifiable.')
  assert.equal(docs.about.principles.items[3].fr, 'Vérifiable.')
  assert.deepEqual(itemOf('principles[rules].title'), { list: 'principles', id: 'rules', rest: 'title' })
})

test('Listen und Karten umordnen, ergänzen, löschen', () => {
  const docs = load()
  moveItem(docs.home, 'principles', 'raete', -1)
  assert.deepEqual(docs.home.principles.map((c) => c.id), ['raete', 'geschaeft', 'gezaehlt', 'nachpruefbar'])
  const path = addItem(docs.home, 'principles', schema.pages.home.fields.principles, 'geschaeft')
  assert.match(path, /^principles\[neu-[a-z0-9]{1,4}\]\.title$/)
  assert.equal(docs.home.principles[2].id, itemOf(path).id)
  // Neue Einträge bestehen die Prüfung (alle Sprachen, keine Ziffern)
  addItem(docs.strategy, 'offer.items', schema.pages.strategy.fields['offer.items'])
  assert.deepEqual(validateAll(schema, docs), [])
  removeItem(docs.home, 'principles', 'gezaehlt')
  assert.equal(docs.home.principles.length, 4)
  assert.ok(textFields(schema.pages.home, docs.home).some((f) => f.path === path))
})
