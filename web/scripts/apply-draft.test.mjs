// Probe für scripts/apply-draft.mjs (Workflow inhalte.yml): Stand, Seiten, Maskierung.
// Aufruf: npm test. Arbeitet auf einer Kopie von src/content.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

const web = join(import.meta.dirname, '..')

function run(draft) {
  const root = mkdtempSync(join(tmpdir(), 'entwurf-'))
  cpSync(join(web, 'src', 'content'), join(root, 'src', 'content'), { recursive: true })
  cpSync(join(web, 'scripts', 'apply-draft.mjs'), join(root, 'scripts', 'apply-draft.mjs'))
  const file = join(root, 'entwurf.json')
  writeFileSync(file, JSON.stringify(draft))
  const report = join(root, 'aenderungen.md')
  const res = spawnSync(process.execPath, [join(root, 'scripts', 'apply-draft.mjs'), file, report], { encoding: 'utf-8' })
  const about = JSON.parse(readFileSync(join(root, 'src', 'content', 'seiten', 'about.json'), 'utf-8'))
  return { code: res.status, err: res.stderr, about, report: res.status === 0 ? readFileSync(report, 'utf-8') : '' }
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
