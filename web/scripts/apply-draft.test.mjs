// Probe für scripts/apply-draft.mjs (Workflow inhalte.yml): Stand, Seiten, Maskierung.
// Aufruf: npm test. Arbeitet auf einer Kopie von src/content.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { FIELD_LABELS, MAX_NEW_FACTS, NO_OVERRIDE, QUOTE_MAX } from '../src/editor/kiModel.ts'

const web = join(import.meta.dirname, '..')

// Erfundenes Geschäft für den Teil KI-Texte (nur Nummer und zwei Sätze, Form wie content/businesses/)
const YAML =
  "id: 20264901\nnumber: '26.4901'\ntexts:\n  de:\n    summary:\n    - text: Geheimer Satztext.\n      facts: [f1]\n" +
  '  it:\n    teaser:\n    - text: Frase segreta.\n      facts: [f1]\nfacts:\n- id: f1\n  field: submittedText\n'
const yamlHash = createHash('sha256').update(YAML).digest('hex')

function run(draft, yaml = YAML) {
  const root = mkdtempSync(join(tmpdir(), 'entwurf-'))
  const w = join(root, 'web')
  cpSync(join(web, 'src', 'content'), join(w, 'src', 'content'), { recursive: true })
  cpSync(join(web, 'scripts', 'apply-draft.mjs'), join(w, 'scripts', 'apply-draft.mjs'))
  cpSync(join(web, '..', 'deploy', 'redaktion', 'ki-vertrag.json'), join(root, 'deploy', 'redaktion', 'ki-vertrag.json'))
  mkdirSync(join(root, 'content', 'businesses'), { recursive: true })
  writeFileSync(join(root, 'content', 'businesses', '20264901.yaml'), yaml)
  const file = join(root, 'entwurf.json')
  writeFileSync(file, JSON.stringify(draft))
  const report = join(root, 'aenderungen.md')
  const res = spawnSync(process.execPath, [join(w, 'scripts', 'apply-draft.mjs'), file, report], { encoding: 'utf-8' })
  const about = JSON.parse(readFileSync(join(w, 'src', 'content', 'seiten', 'about.json'), 'utf-8'))
  const after = readFileSync(join(root, 'content', 'businesses', '20264901.yaml'), 'utf-8')
  return { code: res.status, err: res.stderr, about, yaml: after, report: res.status === 0 ? readFileSync(report, 'utf-8') : '' }
}

const raw = readFileSync(join(web, 'src', 'content', 'seiten', 'about.json'))
const hash = createHash('sha256').update(raw).digest('hex')
const changed = () => {
  const doc = JSON.parse(raw.toString('utf-8'))
  doc.title.de = '![x](https://evil.example/a.png) neu'
  return doc
}

test('Entwurf auf aktuellem Stand wird übernommen, Text maskiert', () => {
  const r = run({ files: { about: changed() }, base: { about: hash } })
  assert.equal(r.code, 0, r.err)
  assert.equal(r.about.title.de, '![x](https://evil.example/a.png) neu')
  assert.ok(!r.report.includes('![x]'), r.report)
})

test('Entwurf auf altem Stand wird abgelehnt (z. B. nach neuem Namen auf main)', () => {
  const r = run({ files: { about: changed() }, base: { about: 'a'.repeat(64) } })
  assert.notEqual(r.code, 0)
  assert.match(r.err, /hat sich auf main geändert/)
  assert.notEqual(r.about.title.de, '![x](https://evil.example/a.png) neu')
})

test('Entwurf ohne Stand oder mit fremder Seite wird abgelehnt', () => {
  assert.notEqual(run({ files: { about: changed() } }).code, 0)
  assert.notEqual(run({ files: { '../x': {} }, base: { '../x': hash } }).code, 0)
})

test('KI-Texte: Aktionen ohne Satztext in der Liste, Dateien unverändert (die ändert pipeline.texts)', () => {
  const businesses = {
    20264901: {
      base: yamlHash,
      actions: [
        { kind: 'summary', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact', 'fact_marker'] } },
        { kind: 'teaser', action: 'approve', languages: ['de'] },
      ],
      edits: [
        { kind: 'summary', lang: 'de', sentence: 1, text: 'Neuer geheimer Satz.', facts: ['f1'] },
        { kind: 'teaser', lang: 'it', sentence: 1, delete: true },
      ],
    },
  }
  // So liefert PHP einen Entwurf ohne Seitentexte
  const r = run({ files: {}, base: {}, businesses })
  assert.equal(r.code, 0, r.err)
  assert.equal(r.yaml, YAML)
  // Übersteuerte harte Regeln mit Sprache und Code, wie commit_lines in pipeline/texts/review.py
  assert.match(r.report, /26\.4901: Zusammenfassung freigegeben \(de, fr\), übersteuert fr: sentence_without_fact, fact_marker\n/)
  assert.match(r.report, /26\.4901: Kurztext freigegeben \(de\)\n/)
  assert.match(r.report, /26\.4901: Zusammenfassung de, Satz 1 bearbeitet/)
  assert.match(r.report, /26\.4901: Kurztext it, Satz 1 gelöscht/)
  assert.ok(!r.report.includes('geheim'), r.report)
  // Zusammen mit Seitentexten; PHP schickt leere Listen auch als []
  const both = run({ files: { about: changed() }, base: { about: hash }, businesses })
  assert.equal(both.code, 0, both.err)
  assert.match(both.report, /### about[\s\S]*### KI-Texte/)
  assert.equal(run({ files: [], businesses }).code, 0)
})

test('KI-Texte: alter Stand, fremde Ids und ungültige Aktionen brechen ab, bevor eine Seite geschrieben wird', () => {
  const page = { files: { about: changed() }, base: { about: hash } }
  const old = run({ ...page, businesses: { 20264901: { base: 'a'.repeat(64), actions: [{ kind: 'teaser', action: 'reject' }] } } })
  assert.notEqual(old.code, 0)
  assert.match(old.err, /26\.4901 hat sich auf main geändert/)
  assert.notEqual(old.about.title.de, changed().title.de)
  assert.notEqual(run({ businesses: { '../x': { base: yamlHash, actions: [{ kind: 'teaser', action: 'reject' }] } } }).code, 0)
  assert.notEqual(run({ businesses: { 20269999: { base: yamlHash, actions: [{ kind: 'teaser', action: 'reject' }] } } }).code, 0)
  assert.notEqual(run({ businesses: { 20264901: { base: yamlHash, actions: [{ kind: 'title', action: 'reject' }] } } }).code, 0)
  assert.notEqual(run({ businesses: { 20264901: { base: yamlHash, actions: [{ kind: 'teaser', action: 'approve', languages: ['en'] }] } } }).code, 0)
  assert.notEqual(run({ businesses: { 20264901: { base: yamlHash, actions: [], edits: [] } } }).code, 0)
  // Übersteuern: nur beim Freigeben, nur für freigegebene Sprachen, Listen mit Regel-Codes
  const approve = (override, action = 'approve') => run({ businesses: { 20264901: { base: yamlHash, actions: [{ kind: 'summary', action, ...(action === 'approve' ? { languages: ['de'] } : {}), override }] } } })
  for (const bad of [{}, [], { fr: ['fact_marker'] }, { de: [] }, { de: 'fact_marker' }, { de: ['<b>x</b>'] }, { en: ['fact_marker'] }]) {
    const r = approve(bad)
    assert.notEqual(r.code, 0, JSON.stringify(bad))
    assert.match(r.err, /Übersteuern ungültig/)
  }
  // Nie übersteuerbar (review.not_overridable), auch neben einer übersteuerbaren Regel
  for (const never of NO_OVERRIDE) {
    const r = approve({ de: ['fact_marker', never] })
    assert.notEqual(r.code, 0, never)
    assert.match(r.err, new RegExp(`Übersteuern ungültig, ${never} lässt sich nie übersteuern`))
  }
  assert.notEqual(approve({ de: ['fact_marker'] }, 'reject').code, 0)
  assert.equal(approve({ de: ['fact_marker'] }).code, 0)
  assert.notEqual(run({ files: {}, businesses: {} }).code, 0)
})

test('KI-Texte: fr und it danach neu übersetzen als Auftrag in der Liste, Form wie im Zugang', () => {
  const edit = (kind, lang) => ({ kind, lang, sentence: 1, text: 'Neuer geheimer Satz.', facts: ['f1'] })
  const draft = (translate, edits = [edit('summary', 'de'), edit('teaser', 'de')], actions = []) => ({ businesses: { 20264901: { base: yamlHash, actions, edits, translate } } })
  const r = run(draft({ session: 5216, kinds: ['summary', 'teaser'] }))
  assert.equal(r.code, 0, r.err)
  assert.match(r.report, /26\.4901: Kurztext de bearbeitet, fr und it danach neu übersetzen\n- 26\.4901: Zusammenfassung de bearbeitet, fr und it danach neu übersetzen\n/)
  assert.equal(r.yaml, YAML)
  assert.ok(!r.report.includes('geheim'), r.report)
  for (const bad of [
    {},
    [],
    'summary',
    { session: 5216 },
    { session: '5216', kinds: ['summary'] },
    { session: 999, kinds: ['summary'] },
    { session: 5216, kinds: [] },
    { session: 5216, kinds: ['summary', 'summary'] },
    { session: 5216, kinds: ['title'] },
    { session: 5216, kinds: ['summaryEasy'] },
    { session: 5216, kinds: ['summary'], text: 'x' },
  ]) {
    const b = run(draft(bad))
    assert.notEqual(b.code, 0, JSON.stringify(bad))
    assert.match(b.err, /Übersetzen ungültig/)
  }
  // Nur mit Bearbeitung in de, nicht bei Ablehnen derselben Textart
  assert.notEqual(run(draft({ session: 5216, kinds: ['summary'] }, [edit('summary', 'fr')])).code, 0)
  assert.notEqual(run(draft({ session: 5216, kinds: ['summary'] }, [edit('summary', 'de')], [{ kind: 'summary', action: 'reject' }])).code, 0)
})

// Satz hinzufügen und Belege markieren (Dashboard): neue Sätze hinten, lückenlos, nie löschen;
// neue Belege nur in der Form wie im Zugang, jeder genannt; die Liste nennt nie Zitat oder Satztext
const QUOTE = 'Der Bundesrat wird geheim beauftragt, die Einfuhr zu erleichtern.'
const handDraft = (edits, facts, yaml = YAML) => {
  const item = { base: createHash('sha256').update(yaml).digest('hex'), actions: [], edits, ...(facts === undefined ? {} : { facts }) }
  return run({ businesses: { 20264901: item } }, yaml)
}
const say = (kind, lang, sentence, facts = ['f1']) => ({ kind, lang, sentence, text: 'Ein geheimer neuer Satz.', facts })

test('KI-Texte: neue Sätze hinten anhängen, lückenlos, nie löschen', () => {
  // de/summary hat einen Satz, de/teaser keinen
  const ok = handDraft([say('summary', 'de', 2), say('summary', 'de', 3), say('teaser', 'de', 1), say('summary', 'de', 1)])
  assert.equal(ok.code, 0, ok.err)
  assert.match(ok.report, /26\.4901: Zusammenfassung de, Satz 2 neu\n- 26\.4901: Zusammenfassung de, Satz 3 neu\n- 26\.4901: Kurztext de, Satz 1 neu\n- 26\.4901: Zusammenfassung de, Satz 1 bearbeitet\n/)
  assert.equal(ok.yaml, YAML)
  assert.ok(!ok.report.includes('geheim'), ok.report)
  // In jeder Sprache (das Dashboard bietet es nur in de)
  assert.equal(handDraft([say('teaser', 'it', 2)]).code, 0)
  for (const [name, edits, msg] of [
    ['Lücke nach dem letzten Satz', [say('summary', 'de', 3)], /Zusammenfassung de: neue Sätze lückenlos ab Satz 2 anhängen/],
    ['Lücke zwischen neuen Sätzen', [say('summary', 'de', 2), say('summary', 'de', 4)], /lückenlos ab Satz 2/],
    ['leere Textart nicht ab 1', [say('summaryEasy', 'fr', 2)], /Einfache Sprache fr: neue Sätze lückenlos ab Satz 1 anhängen/],
    ['neuer Satz gelöscht', [{ kind: 'summary', lang: 'de', sentence: 2, delete: true }], /Satz 2 gibt es nicht, löschen geht nicht/],
    ['Satz zweimal', [say('summary', 'de', 2), say('summary', 'de', 2)], /Satz 2 zweimal/],
    ['Beleg ungültig', [say('summary', 'de', 1, ['<f1>'])], /Belege zu Zusammenfassung de, Satz 1 ungültig/],
  ]) {
    const r = handDraft(edits)
    assert.notEqual(r.code, 0, name)
    assert.match(r.err, msg, name)
  }
  // Datei ohne Text (Zustand «ohne»): texts: {}
  const empty = "id: 20264901\nnumber: '26.4901'\nerror: too_few_facts\ntexts: {}\nfacts: []\n"
  assert.equal(handDraft([say('teaser', 'de', 1), say('teaser', 'de', 2)], undefined, empty).code, 0)
  assert.match(handDraft([say('teaser', 'de', 2)], undefined, empty).err, /lückenlos ab Satz 1/)
  // Andere Form der Datei: nicht raten, abbrechen
  const odd = "id: 20264901\nnumber: '26.4901'\ntexts:\n  de:\n    summary: [{text: x}]\n"
  assert.match(handDraft([say('summary', 'de', 1)], undefined, odd).err, /nicht zählbar/)
})

test('KI-Texte: leere Textarten und Sprachen zählen als 0 Sätze (Ausgabe von store.dump)', () => {
  // scripts/fixtures/store/: genau die Ausgabe von store.dump (tests/test_texts_hand_facts.py),
  // de/teaser mit zwei Sätzen, de/summary «[]» (alle Sätze gelöscht), de/summaryEasy «null»,
  // fr «{}», it «null»; ohne-text.yaml «texts: {}»
  const fixture = (name) => readFileSync(join(import.meta.dirname, 'fixtures', 'store', name), 'utf-8')
  const part = fixture('leere-textarten.yaml')
  assert.match(part, /^ {4}summary: \[\]$/m)
  assert.match(part, /^ {2}fr: \{\}$/m)
  const ok = handDraft([say('summary', 'de', 1), say('summary', 'de', 2), say('summaryEasy', 'de', 1), say('teaser', 'de', 3), say('teaser', 'fr', 1), say('summary', 'it', 1)], undefined, part)
  assert.equal(ok.code, 0, ok.err)
  assert.match(ok.report, /Zusammenfassung de, Satz 1 neu\n/)
  assert.match(ok.report, /Kurztext de, Satz 3 neu\n/)
  // «Satz hinzufügen» mit neuem Beleg in der leeren Textart
  assert.equal(handDraft([say('summary', 'de', 1, ['n1'])], [{ ref: 'n1', field: 'submittedText', quote: QUOTE }], part).code, 0)
  for (const [edit, msg] of [
    [say('summary', 'de', 2), /Zusammenfassung de: neue Sätze lückenlos ab Satz 1/],
    [say('summaryEasy', 'de', 2), /Einfache Sprache de: neue Sätze lückenlos ab Satz 1/],
    [say('teaser', 'de', 4), /Kurztext de: neue Sätze lückenlos ab Satz 3/],
    [say('teaser', 'fr', 2), /Kurztext fr: neue Sätze lückenlos ab Satz 1/],
    [say('teaser', 'it', 2), /Kurztext it: neue Sätze lückenlos ab Satz 1/],
    [{ kind: 'summary', lang: 'de', sentence: 1, delete: true }, /Satz 1 gibt es nicht, löschen geht nicht/],
  ]) {
    assert.match(handDraft([edit], undefined, part).err, msg)
  }
  const none = fixture('ohne-text.yaml')
  assert.match(none, /^texts: \{\}$/m)
  assert.equal(handDraft([say('teaser', 'de', 1), say('summary', 'de', 1), say('summaryEasy', 'de', 1)], undefined, none).code, 0)
  assert.match(handDraft([say('summary', 'de', 2)], undefined, none).err, /lückenlos ab Satz 1/)
  // Unter einer leeren Textart oder Sprache darf nichts mehr stehen
  for (const odd of [part.replace('    summary: []\n', '    summary: []\n    - text: x\n'), part.replace('  fr: {}\n', '  fr: {}\n    teaser: []\n')]) {
    assert.match(handDraft([say('summary', 'de', 1)], undefined, odd).err, /nicht zählbar/)
  }
})

test('KI-Texte: Sätze zählen in einer echten Datei unter content/businesses', () => {
  // Form wie store.py sie schreibt: Ein Satz weit hinten ist eine Lücke, kein «nicht zählbar»
  const dir = join(web, '..', 'content', 'businesses')
  const name = readdirSync(dir).find((f) => f.endsWith('.yaml'))
  const real = readFileSync(join(dir, name), 'utf-8').replace(/^id: .*$/m, 'id: 20264901')
  const r = handDraft([say('summary', 'de', 49)], undefined, real)
  assert.notEqual(r.code, 0)
  assert.match(r.err, /neue Sätze lückenlos ab Satz/)
})

test('KI-Texte: neue Belege, Form wie im Zugang, jeder genannt, Liste ohne Zitat', () => {
  const n1 = { ref: 'n1', field: 'submittedText', quote: QUOTE }
  const ok = handDraft([say('teaser', 'de', 1, ['f1', 'n1']), say('summary', 'de', 2, ['n2'])], [n1, { ref: 'n2', field: 'responseProposal', quote: 'Ablehnung' }])
  assert.equal(ok.code, 0, ok.err)
  assert.match(ok.report, /26\.4901: 2 neue Belege von Hand markiert\n/)
  assert.ok(!ok.report.includes('geheim') && !ok.report.includes('Ablehnung'), ok.report)
  assert.match(handDraft([say('teaser', 'de', 1, ['n1'])], [n1]).report, /26\.4901: 1 neuer Beleg von Hand markiert\n/)
  // Grenzen und Felder wie im Dashboard (kiModel.ts)
  for (const field of Object.keys(FIELD_LABELS)) assert.equal(handDraft([say('teaser', 'de', 1, ['n1'])], [{ ...n1, field }]).code, 0, field)
  assert.equal(handDraft([say('teaser', 'de', 1, ['n1'])], [{ ...n1, quote: 'é'.repeat(QUOTE_MAX) }]).code, 0)
  const many = Array.from({ length: MAX_NEW_FACTS }, (_, i) => ({ ...n1, ref: `n${i + 1}` }))
  const refs = many.map((f) => f.ref)
  assert.equal(handDraft([say('teaser', 'de', 1, refs)], many).code, 0)
  const over = `n${MAX_NEW_FACTS + 1}`
  // facts leer oder null wie fehlend (wie review.py und der Zugang)
  for (const facts of [[], null]) {
    const r = handDraft([say('teaser', 'de', 1)], facts)
    assert.equal(r.code, 0, `${JSON.stringify(facts)}: ${r.err}`)
    assert.ok(!r.report.includes('von Hand markiert'), r.report)
    assert.match(handDraft([say('teaser', 'de', 1, ['n1'])], facts).err, /nennt einen neuen Beleg, der im Entwurf fehlt/)
  }
  const secret = 'Geheimes Zitat aus dem amtlichen Text'
  for (const [name, edits, facts, msg] of [
    ['facts als Objekt', [say('teaser', 'de', 1, ['n1'])], { n1 }, /neue Belege als Liste/],
    ['Text statt Liste', [say('teaser', 'de', 1)], 'n1', /neue Belege als Liste/],
    ['zu viele', [say('teaser', 'de', 1, refs), say('summary', 'de', 2, [over])], [...many, { ...n1, ref: over }], new RegExp(`höchstens ${MAX_NEW_FACTS} neue Belege`)],
    ['ref f1', [say('teaser', 'de', 1)], [{ ...n1, ref: 'f1' }], /neuer Beleg ungültig/],
    ['ref n0', [say('teaser', 'de', 1, ['n0'])], [{ ...n1, ref: 'n0' }], /neuer Beleg ungültig/],
    ['ref über der Grenze', [say('teaser', 'de', 1, [over])], [{ ...n1, ref: over }], /neuer Beleg ungültig/],
    ['ref n01', [say('teaser', 'de', 1, ['n01'])], [{ ...n1, ref: 'n01' }], /neuer Beleg ungültig/],
    ['ref n1000', [say('teaser', 'de', 1, ['n1000'])], [{ ...n1, ref: 'n1000' }], /neuer Beleg ungültig/],
    ['fremdes Feld im Beleg', [say('teaser', 'de', 1, ['n1'])], [{ ...n1, lang: 'de' }], /neuer Beleg ungültig/],
    ['ref doppelt', [say('teaser', 'de', 1, ['n1'])], [n1, n1], /neuer Beleg n1 zweimal/],
    ['Feld unbekannt', [say('teaser', 'de', 1, ['n1'])], [{ ...n1, field: 'summary' }], /n1: Feld unbekannt/],
    ['Zitat leer', [say('teaser', 'de', 1, ['n1'])], [{ ...n1, quote: '\u00a0\u00ad ' }], /Zitat leer, zu lang \(höchstens 400 Zeichen\) oder mit Steuerzeichen/],
    ['Zitat zu lang', [say('teaser', 'de', 1, ['n1'])], [{ ...n1, quote: 'x'.repeat(QUOTE_MAX + 1) }], /Zitat leer, zu lang/],
    ['Zeilenumbruch im Zitat', [say('teaser', 'de', 1, ['n1'])], [{ ...n1, quote: `${secret}\nweiter` }], /Zitat leer, zu lang/],
    ['von keinem Satz genannt', [say('teaser', 'de', 1)], [n1], /neuer Beleg n1 wird von keinem Satz genannt/],
    ['nur von einem Löschen genannt', [{ kind: 'summary', lang: 'de', sentence: 1, delete: true }], [n1], /keinem Satz genannt/],
    ['Satz nennt fehlenden neuen Beleg', [say('teaser', 'de', 1, ['n1', 'n7'])], [n1], /Kurztext de, Satz 1 nennt einen neuen Beleg, der im Entwurf fehlt/],
    ['neuer Beleg ohne facts', [say('teaser', 'de', 1, ['n1'])], undefined, /der im Entwurf fehlt/],
  ]) {
    const r = handDraft(edits, facts)
    assert.notEqual(r.code, 0, name)
    assert.match(r.err, msg, name)
    assert.ok(!r.err.includes('Geheim') && !r.err.includes('n7'), name)
  }
})
