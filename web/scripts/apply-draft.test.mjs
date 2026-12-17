// Probe für scripts/apply-draft.mjs (Workflow inhalte.yml): Stand, Seiten, Maskierung.
// Aufruf: npm test. Arbeitet auf einer Kopie von src/content.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { NO_OVERRIDE } from '../src/editor/kiModel.ts'

const web = join(import.meta.dirname, '..')

// Erfundenes Geschäft für den Teil KI-Texte (nur Nummer und ein Satz, wie content/businesses/)
const YAML = "id: 20264901\nnumber: '26.4901'\ntexts:\n  de:\n    summary:\n    - text: Geheimer Satztext.\n      facts: [f1]\n"
const yamlHash = createHash('sha256').update(YAML).digest('hex')

function run(draft) {
  const root = mkdtempSync(join(tmpdir(), 'entwurf-'))
  const w = join(root, 'web')
  cpSync(join(web, 'src', 'content'), join(w, 'src', 'content'), { recursive: true })
  cpSync(join(web, 'scripts', 'apply-draft.mjs'), join(w, 'scripts', 'apply-draft.mjs'))
  mkdirSync(join(root, 'content', 'businesses'), { recursive: true })
  writeFileSync(join(root, 'content', 'businesses', '20264901.yaml'), YAML)
  const file = join(root, 'entwurf.json')
  writeFileSync(file, JSON.stringify(draft))
  const report = join(root, 'aenderungen.md')
  const res = spawnSync(process.execPath, [join(w, 'scripts', 'apply-draft.mjs'), file, report], { encoding: 'utf-8' })
  const about = JSON.parse(readFileSync(join(w, 'src', 'content', 'seiten', 'about.json'), 'utf-8'))
  const yaml = readFileSync(join(root, 'content', 'businesses', '20264901.yaml'), 'utf-8')
  return { code: res.status, err: res.stderr, about, yaml, report: res.status === 0 ? readFileSync(report, 'utf-8') : '' }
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
        { kind: 'summary', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact', 'person_name'] } },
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
  assert.match(r.report, /26\.4901: Zusammenfassung freigegeben \(de, fr\), übersteuert fr: sentence_without_fact, person_name\n/)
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
  for (const bad of [{}, [], { fr: ['person_name'] }, { de: [] }, { de: 'person_name' }, { de: ['<b>x</b>'] }, { en: ['person_name'] }]) {
    const r = approve(bad)
    assert.notEqual(r.code, 0, JSON.stringify(bad))
    assert.match(r.err, /Übersteuern ungültig/)
  }
  // Nie übersteuerbar (review.not_overridable), auch neben einer übersteuerbaren Regel
  for (const never of NO_OVERRIDE) {
    const r = approve({ de: ['person_name', never] })
    assert.notEqual(r.code, 0, never)
    assert.match(r.err, new RegExp(`Übersteuern ungültig, ${never} lässt sich nie übersteuern`))
  }
  assert.notEqual(approve({ de: ['person_name'] }, 'reject').code, 0)
  assert.equal(approve({ de: ['person_name'] }).code, 0)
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
