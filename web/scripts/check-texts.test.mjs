// Probe für scripts/check-texts.mjs: Die echten Kataloge bestehen, eine feste Schwelle in einem
// künstlichen Katalog fällt auf und nennt den Regelschlüssel.
// Aufruf: npm test
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

const script = join(import.meta.dirname, 'check-texts.mjs')

function run(files, allow = []) {
  const dir = mkdtempSync(join(tmpdir(), 'texte-'))
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(join(dir, name, '..'), { recursive: true })
    writeFileSync(join(dir, name), text)
  }
  const allowFile = join(dir, 'allow.json')
  writeFileSync(allowFile, JSON.stringify(allow))
  const r = spawnSync(process.execPath, [script, dir, '--allow', allowFile], { encoding: 'utf-8' })
  return { code: r.status, out: r.stdout + r.stderr }
}

const catalog = (body) => `const de = {\n${body}\n}\nexport default de\n`

test('echte Kataloge bestehen', () => {
  const r = spawnSync(process.execPath, [script], { encoding: 'utf-8' })
  assert.equal(r.status, 0, r.stdout + r.stderr)
})

test('fällt auf: feste Mindestzahl, mit Regelschlüssel', () => {
  const r = run({ 'de.ts': catalog(`  minimum: 'Ab 30 gezählten Abstimmungen erscheint die Kernzahl.',`) })
  assert.equal(r.code, 1, r.out)
  assert.match(r.out, /de\.ts:2: Zahl 30 fest im Text/)
  assert.match(r.out, /filter\.min_counted_votes/)
})

test('fällt auf: feste Schwelle als Prozentangabe in einem Template', () => {
  const r = run({ 'pages/fr.ts': catalog('  side: (g: string) => `${g} a une position dès 50 % des voix.`,') })
  assert.equal(r.code, 1, r.out)
  assert.match(r.out, /pages\/fr\.ts:2: Prozentangabe 50/)
  assert.match(r.out, /group_position\.min_share_for_side/)
})

test('fällt auf: Prozentangabe unter 2 und Sitzzahl ohne Regel', () => {
  const r = run({ 'it.ts': catalog(`  a: 'Scarto di 0,5 per cento.',\n  b: 'Il Consiglio ha 200 seggi.',`) })
  assert.equal(r.code, 1, r.out)
  assert.match(r.out, /Prozentangabe 0,5/)
  assert.match(r.out, /Zahl 200 fest im Text/)
})

test('Parameter, Einzahl und Ausdrücke in ${…} bestehen', () => {
  const r = run({
    'de.ts': catalog(
      [
        '  minimum: (v: number) => `Ab ${v} gezählten Abstimmungen.`,',
        "  count: (n: number) => (n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`),",
        "  share: (s: string) => `${/^(8|11?(?!\\d))/.test(s) ? 'l’' : 'le '}${s} %`,",
        '  nested: (n: number) => `${n > 30 ? `${n} viele` : `${n} wenige`} Abstimmungen`,',
        '  // Kommentar mit 30 und 50 % zählt nicht',
      ].join('\n'),
    ),
  })
  assert.equal(r.code, 0, r.out)
})

test('Allowlist erlaubt nur die genannte Stelle', () => {
  const files = { 'de.ts': catalog(`  a: 'Beispiel aus Schritt 3',\n  b: 'Mindestens 3 Mitglieder.',`) }
  const allow = [{ file: 'de.ts', text: 'Schritt 3', reason: 'Nummer des Schritts' }]
  const r = run(files, allow)
  assert.equal(r.code, 1, r.out)
  assert.doesNotMatch(r.out, /Schritt 3/)
  assert.match(r.out, /de\.ts:3: Zahl 3 fest im Text «Mindestens 3 Mitglieder\.»; entspricht config\/rules\.yaml group_position\.min_members\.NR/)
})

test('fällt auf: Eintrag der Allowlist ohne Treffer oder ohne Begründung', () => {
  const files = { 'de.ts': catalog(`  a: 'Kein Zahlwort hier',`) }
  assert.match(run(files, [{ file: 'de.ts', text: 'Schritt 3', reason: 'alt' }]).out, /trifft keinen Text mehr/)
  assert.match(run(files, [{ file: 'de.ts', text: 'Schritt 3', reason: '' }]).out, /braucht file, text und reason/)
})
