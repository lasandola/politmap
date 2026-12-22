// Probe für gesendete Entwürfe der Seitentexte (src/editor/pageTexts.ts): Stand nach grünem und rotem
// Lauf, zweites Senden, neue Bearbeitungen und Zurückholen nur auf bekanntem Stand. Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileHash } from '../src/editor/draft.ts'
import { addItem, getAt, moveItem, removeItem, setText } from '../src/editor/model.ts'
import { PageTexts, pageChanges, pagesStore } from '../src/editor/pageTexts.ts'
import { PAGES_PREFIX, SENT_PREFIX, kiStore } from '../src/editor/sentStore.ts'

const dir = join(import.meta.dirname, '..', 'src', 'content')
const schema = JSON.parse(readFileSync(join(dir, 'schema.json'), 'utf-8'))
const load = () => Object.fromEntries(Object.keys(schema.pages).map((p) => [p, JSON.parse(readFileSync(join(dir, 'seiten', `${p}.json`), 'utf-8'))]))
const tab = (docs = load()) => new PageTexts(schema, docs)
const hashes = async (docs) => Object.fromEntries(await Promise.all(Object.entries(docs).map(async ([p, d]) => [p, await fileHash(d)])))
const PATH = 'principles.title'
const edit = (t, text, page = 'about', path = PATH) => setText(t.docs[page], path, 'de', text)
const text = (t) => t.docs.about.principles.title.de
const OLD = load().about.principles.title.de
async function send(t, key, run = 1) {
  const { body, draft } = await t.prepare()
  const e = { key, at: new Date().toISOString(), run, draft }
  t.sent(e)
  return { body, e }
}
const no = () => false
const run = (id, state) => ({ id, state, created: new Date().toISOString(), label: 'Inhalte', workflow: 'inhalte.yml' })
// Offenes Feld wie InlineEditor: getippt, noch nicht übernommen
function field(t, path, typed, lang = 'de', page = 'about') {
  let start = getAt(t.docs[page], path)[lang]
  const f = { typed, taken: 0 }
  f.close = t.openField({ page, path, lang, text: () => (f.typed === start ? null : f.typed), onTake: () => ((start = f.typed), f.taken++) })
  return f
}

test('Schema hat das Feld der Probe', () => assert.ok(schema.pages.about.fields[PATH] && OLD))

test('Rot ohne neue Bearbeitung: alter Text, Zurückholen bringt den gesendeten, neu senden gilt', async () => {
  const site = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  const { body, e } = await send(t, 'a')
  assert.equal(body.base.about, site.about)
  assert.deepEqual(t.changed(), [])
  assert.deepEqual(t.drop('a'), { reset: ['about'], inside: [] })
  assert.equal(t.drop('a'), null)
  assert.equal(text(t), OLD)
  assert.deepEqual(await t.recall(e, site, no), { taken: ['about'], left: [] })
  assert.equal(text(t), 'Eins')
  const again = await send(t, 'b')
  assert.equal(again.body.base.about, site.about)
  assert.deepEqual(again.body.files.about, e.draft.about.doc)
})

test('Rot mit neuer Bearbeitung: beides bleibt im Entwurf, auf dem alten Stand', async () => {
  const site = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  await send(t, 'a')
  setText(t.docs.about, PATH, 'fr', 'Deux')
  assert.deepEqual(t.drop('a'), { reset: [], inside: ['about'] })
  assert.equal(text(t), 'Eins')
  const { body } = await send(t, 'b')
  assert.equal(body.base.about, site.about)
  assert.equal(body.files.about.principles.title.fr, 'Deux')
})

test('Während des Sendens geändert: bleibt eine Änderung', async () => {
  const t = tab()
  edit(t, 'Eins')
  const p = t.prepare()
  edit(t, 'Zwei')
  const { body, draft } = await p
  t.sent({ key: 'a', at: new Date().toISOString(), run: 1, draft })
  assert.equal(body.files.about.principles.title.de, 'Eins')
  assert.deepEqual(t.changed(), ['about'])
  assert.equal(text(t), 'Zwei')
})

test('Zweites Senden: beide rot, der zweite enthält den ersten und lässt sich auch nach dem Neuladen holen', async () => {
  const site = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  const a = await send(t, 'a')
  setText(t.docs.about, PATH, 'fr', 'Deux')
  const b = await send(t, 'b')
  assert.equal(b.body.base.about, await fileHash(a.body.files.about))
  assert.deepEqual(t.drop('a'), { reset: [], inside: [] })
  assert.equal(text(t), 'Eins')
  // a liegt noch im offenen b
  assert.deepEqual((await t.recall(a.e, site, () => true)).left, [{ id: 'about', why: 'gesendet' }])
  assert.deepEqual(t.drop('b').reset, ['about'])
  assert.equal(text(t), OLD)
  assert.equal(b.e.draft.about.changes.length, 2)
  const fresh = tab()
  assert.deepEqual((await fresh.recall(b.e, site, no)).taken, ['about'])
  assert.equal(text(fresh), 'Eins')
  assert.equal(fresh.docs.about.principles.title.fr, 'Deux')
  assert.deepEqual((await fresh.recall(a.e, site, no)).left, [{ id: 'about', why: 'im Entwurf' }])
})

test('Erster grün, zweiter rot: Stand ist der erste, vor und nach dem Upload', async () => {
  const old = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  const a = await send(t, 'a')
  assert.deepEqual(t.reconcile([a.e], [run(1, 'erfolgreich')], Date.now()), { adopted: ['about'], dropped: [] })
  edit(t, 'Zwei')
  const b = await send(t, 'b', 2)
  assert.equal(b.e.draft.about.changes.length, 1)
  t.drop('b')
  assert.equal(text(t), 'Eins')
  const after = { ...old, about: await fileHash(a.body.files.about) }
  for (const site of [old, after]) {
    assert.deepEqual((await t.recall(b.e, site, no)).taken, ['about'])
    t.discard()
  }
  // Anderer Tab mit altem Stand: erst neu laden, danach geht es
  assert.deepEqual((await tab().recall(b.e, after, no)).left, [{ id: 'about', why: 'neuer Stand' }])
  const docs = load()
  docs.about = a.body.files.about
  assert.deepEqual((await tab(docs).recall(b.e, after, no)).taken, ['about'])
  // Zurückgeholt, wieder rot: Die Herkunft bleibt, auch über einen Stand hinweg
  const c = tab()
  await c.recall(b.e, old, no)
  assert.ok((await send(c, 'c')).e.draft.about.from.includes(after.about))
})

test('Fremde Änderung: nie überschreiben; schon online: nichts zu holen', async () => {
  const t = tab()
  edit(t, 'Eins')
  edit(t, 'Titel', 'data', 'title')
  const { e } = await send(t, 'a')
  const docs = load()
  setText(docs.about, PATH, 'it', 'Altro')
  docs.data = e.draft.data.doc
  const other = tab(docs)
  const r = await other.recall(e, await hashes(docs), no)
  assert.deepEqual(r, { taken: [], left: [{ id: 'about', why: 'geändert' }, { id: 'data', why: 'online' }] })
  assert.equal(text(other), OLD)
  // Fremder Stand auf der Website, Tab noch auf dem alten
  assert.equal((await tab().recall(e, await hashes(docs), no)).left[0].why, 'geändert')
  // Eigene Änderung in derselben Seite bleibt
  const mine = tab()
  edit(mine, 'Meins')
  assert.deepEqual((await mine.recall(e, await hashes(load()), no)).taken, ['data'])
  assert.equal(text(mine), 'Meins')
})

test('Verworfen: Text und Herkunft weg', async () => {
  const site = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  const { e } = await send(t, 'a')
  await t.recall(e, site, no)
  t.discard()
  assert.equal(text(t), OLD)
  edit(t, 'Neu')
  assert.deepEqual((await send(t, 'b')).e.draft.about.from, [site.about])
})

test('Änderungen: Felder, gelöscht, umgestellt', () => {
  const [a, b] = [load().home, load().home]
  assert.deepEqual(pageChanges(schema.pages.home, a, b), [])
  moveItem(b, 'principles', 'raete', -1)
  assert.deepEqual(pageChanges(schema.pages.home, a, b).map((c) => [c.path, c.text]), [['principles', 'Reihenfolge geändert']])
  removeItem(b, 'principles', 'raete')
  assert.deepEqual(pageChanges(schema.pages.home, a, b).map((c) => [c.path, c.text]), [['principles[raete]', 'gelöscht']])
})

test('Speicher: eigener Schlüssel, unabhängig von den KI-Texten; Unlesbares fällt weg', async () => {
  const m = new Map()
  const s = {
    get length() {
      return m.size
    },
    key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => m.set(k, v),
    removeItem: (k) => m.delete(k),
  }
  const t = tab()
  edit(t, 'Eins')
  const { e } = await send(t, `${PAGES_PREFIX}a`)
  const st = pagesStore(() => s)
  assert.deepEqual(st.send(e, []), { stored: true, gone: [] })
  m.set(`${PAGES_PREFIX}kaputt`, JSON.stringify({ at: e.at, draft: { about: { doc: {} } } }))
  m.set(`${SENT_PREFIX}x`, 'fremd')
  assert.deepEqual(pagesStore(() => s).list(), [e])
  assert.deepEqual([...m.keys()], [`${PAGES_PREFIX}a`, `${SENT_PREFIX}x`])
  assert.deepEqual(kiStore(() => s).list(), [])
  assert.equal(m.size, 1)
  // Zurückgeholt und neu gesendet: alte Kopie weg, erst wenn die neue liegt
  st.take(e.key, ['about'])
  const set = s.setItem
  s.setItem = () => {
    throw new Error('voll')
  }
  const next = { ...e, key: `${PAGES_PREFIX}b` }
  assert.equal(st.send(next, []).stored, false)
  assert.ok(m.has(e.key) && st.unsaved())
  s.setItem = set
  assert.equal(st.send(next, []).stored, true)
  assert.deepEqual([...m.keys()], [next.key])
})

test('Offenes Feld: Getipptes überlebt Zurückholen und roten Lauf, zählt als ungesendet', async () => {
  const site = await hashes(load())
  const t = tab()
  edit(t, 'Eins')
  const { e } = await send(t, 'a')
  const f = field(t, PATH, 'Eins')
  assert.equal(t.unsent(), false)
  f.typed = 'Eins und mehr'
  assert.ok(t.unsent() && !t.changed().length)
  assert.deepEqual(t.drop('a'), { reset: [], inside: ['about'] })
  assert.equal(text(t), 'Eins und mehr')
  assert.equal(f.taken, 1)
  // Zurückholen überschreibt Getipptes nicht
  const u = tab()
  field(u, PATH, 'Getippt')
  assert.deepEqual((await u.recall(e, site, no)).left, [{ id: 'about', why: 'im Entwurf' }])
  assert.equal(text(u), 'Getippt')
  // Schliessen (Seite, Sprache, Ansicht) übernimmt, «Abbrechen» nicht
  const v = tab()
  field(v, PATH, 'Bleibt').close()
  assert.equal(text(v), 'Bleibt')
  const g = field(v, PATH, 'Weg')
  v.dropField()
  g.close()
  assert.equal(text(v), 'Bleibt')
})

test('Offenes Feld, dann in der Leiste geändert: Das zuletzt Getippte gewinnt', async () => {
  const t = tab()
  const f = field(t, PATH, 'Vorschau')
  assert.equal(t.closeField('about', PATH, 'fr'), false)
  assert.equal(t.closeField('home', PATH, 'de'), false)
  assert.equal(text(t), OLD)
  assert.ok(t.closeField('about', PATH, 'de'))
  assert.equal(text(t), 'Vorschau') // die Leiste schreibt daran weiter
  assert.equal(f.taken, 1)
  edit(t, 'Vorschau und Leiste')
  assert.equal(t.closeField('about', PATH, 'de'), false)
  f.close() // Seite, Sprache oder Ansicht gewechselt
  assert.equal(text(t), 'Vorschau und Leiste')
  // auch bei Senden, rotem Lauf und Zurückholen
  const { e } = await send(t, 'a')
  assert.equal(e.draft.about.doc.principles.title.de, 'Vorschau und Leiste')
  assert.deepEqual(t.drop('a'), { reset: ['about'], inside: [] })
  assert.deepEqual((await t.recall(e, await hashes(load()), no)).taken, ['about'])
  assert.equal(text(t), 'Vorschau und Leiste')
})

test('«Neuen Stand laden»: erst, wenn die Website das zuletzt Übernommene hat', async () => {
  const t = tab()
  await t.ready
  const old = (await hashes(load())).about
  edit(t, 'Eins')
  const a = (await send(t, 'a')).e
  t.reconcile([a], [run(1, 'erfolgreich')], Date.now())
  assert.ok(t.isOld('about', old))
  assert.equal(t.isOld('about', a.draft.about.hash), false)
  edit(t, 'Zwei')
  const b = (await send(t, 'b', 2)).e
  t.reconcile([b], [run(2, 'erfolgreich')], Date.now())
  assert.ok(t.isOld('about', old) && t.isOld('about', a.draft.about.hash))
  assert.equal(t.isOld('about', b.draft.about.hash), false)
  assert.equal(t.isOld('about', 'fremd'), false) // neuer als alles hier
  // Zurück zum geladenen Text: Dann ist er der neue Stand
  edit(t, OLD)
  const c = (await send(t, 'c', 3)).e
  t.reconcile([c], [run(3, 'erfolgreich')], Date.now())
  assert.equal(c.draft.about.hash, old)
  assert.equal(t.isOld('about', old), false)
  assert.ok(t.isOld('about', b.draft.about.hash))
  // In einem anderen Tab gesendet
  const u = tab()
  await u.ready
  u.reconcile([a], [run(1, 'läuft')], Date.now())
  u.reconcile([a], [run(1, 'erfolgreich')], Date.now())
  assert.ok(u.isOld('about', old))
  assert.equal(u.isOld('about', a.draft.about.hash), false)
})

test('Neuer Eintrag gesendet, weitergetippt, rot: Eintrag und Text bleiben', async () => {
  const t = tab()
  const path = addItem(t.docs.home, 'principles', schema.pages.home.fields.principles)
  await send(t, 'a')
  field(t, path, 'Weitergetippt', 'de', 'home')
  assert.deepEqual(t.drop('a'), { reset: [], inside: ['home'] })
  assert.equal(getAt(t.docs.home, path).de, 'Weitergetippt')
  assert.deepEqual(t.changed(), ['home'])
})

test('Eintrag im Browser weg: Der Lauf entscheidet, sonst gilt das Gesendete nicht mehr', async () => {
  const site = await hashes(load())
  for (const [runs, absent, left] of [
    [[run(1, 'fehlgeschlagen')], [], 0],
    [[run(1, 'erfolgreich')], [], 1],
    [[run(1, 'läuft')], [], 1],
    [[], [], 1], // Abruf gescheitert: weiter fragen
  ]) {
    const t = tab()
    edit(t, 'Eins')
    await send(t, 'a')
    const r = t.reconcile([], runs, Date.now(), absent)
    assert.equal(r.dropped.length, left ? 0 : 1)
    assert.equal(text(t), left ? 'Eins' : OLD)
    assert.equal(t.pending().length, runs[0]?.state === 'läuft' || !runs.length ? 1 : 0)
  }
  // Ohne Lauf-ID, Stand unbekannt: bleibt mit Eintrag, fällt ohne; danach wieder auf dem alten Stand
  const t = tab()
  edit(t, 'Eins')
  const { e } = await send(t, 'a', null)
  const done = [run(9, 'fehlgeschlagen')]
  assert.deepEqual(t.reconcile([e], done, Date.now()).dropped, [])
  assert.deepEqual(t.reconcile([], done, Date.now()).dropped, [{ key: 'a', kept: false, reset: ['about'], inside: [] }])
  edit(t, 'Neu')
  assert.equal((await send(t, 'b')).body.base.about, site.about)
  // Lokal gespeichert: kein Lauf, kein Eintrag, bleibt Stand
  const l = tab()
  edit(l, 'Eins')
  l.sent({ key: 'x', at: new Date().toISOString(), run: null, draft: (await l.prepare()).draft }, true)
  assert.deepEqual(l.reconcile([], done, Date.now()), { adopted: [], dropped: [] })
  assert.equal(text(l), 'Eins')
})

test('Sperre: Seite mit offenem Entwurf von vor dem Neuladen, nach Grün bis zum neuen Stand', async () => {
  const a = tab()
  edit(a, 'Eins')
  const { e } = await send(a, 'a')
  const now = Date.now()
  assert.equal(a.lock('about', [e], now), null)
  const t = tab()
  assert.equal(t.lock('about', [e], now), 'offen') // auch bevor die Hashes da sind
  await t.ready
  assert.equal(t.lock('about', [e], now), 'offen')
  assert.equal(t.lock('home', [e], now), null)
  assert.equal(t.lock('about', [e], now + 61 * 60_000), null)
  t.reconcile([e], [run(1, 'läuft')], now)
  assert.equal(t.lock('about', [], now), 'offen') // anderer Tab sah Grün zuerst
  assert.deepEqual(t.reconcile([], [run(1, 'erfolgreich')], now).adopted, ['about'])
  assert.equal(t.lock('about', [], now), 'neu')
  // Rot gibt frei
  const r = tab()
  await r.ready
  r.reconcile([e], [run(1, 'läuft')], now)
  assert.deepEqual(r.reconcile([{ ...e, red: true }], [run(1, 'fehlgeschlagen')], now), { adopted: [], dropped: [] })
  assert.equal(r.lock('about', [], now), null)
  // Neu geladen mit dem neuen Stand
  const docs = load()
  docs.about = e.draft.about.doc
  const n = tab(docs)
  await n.ready
  assert.equal(n.lock('about', [e], now), null)
})
