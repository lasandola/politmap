// Probe für die Namen der Mehrheiten, die mit dem Unterschied beginnen (src/lib/majorityName.ts, Tafel
// MehrheitLesen, 20.12.2026), und den Wortlaut in de, fr, it. Die Kataloge laden Inhalte (JSON),
// darum über Vite. Aufruf: npm test. Fraktionen wie im Nationalrat, Zahlen keine.
import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { majorityNaming } from '../src/lib/majorityName.ts'

const root = fileURLToPath(new URL('..', import.meta.url))
let server
let majorityName
let voteMajorityName
const cat = {}

before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  ;({ majorityName, voteMajorityName } = await server.ssrLoadModule('/src/lib/majorityName.ts'))
  for (const l of ['de', 'fr', 'it']) cat[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default
})
after(() => server?.close())

const g = (code, de, fr, it) => ({ code, abbr: { de, fr, it } })
// Darstellungsfolge wie nach dem Laden
const nr = [g('G', 'Grüne', 'Verts', 'Verdi'), g('S', 'SP', 'PS', 'PS'), g('GL', 'GLP', 'PVL', 'PVL'), g('M-E', 'Mitte-EVP', 'Centre-PEV', 'Centro-PEV'), g('RL', 'FDP', 'PLR', 'PLR'), g('V', 'SVP', 'UDC', 'UDC')]
const sr = nr.filter((x) => x.code !== 'GL')

test('Art des Namens: weniger fehlende als dabei, sonst die Mehrheit', () => {
  assert.deepEqual(majorityNaming(nr, ['S', 'G', 'GL', 'M-E', 'RL']), { kind: 'except', missing: ['V'] })
  assert.deepEqual(majorityNaming(nr, ['V', 'RL', 'M-E', 'GL']), { kind: 'except', missing: ['G', 'S'] })
  assert.deepEqual(majorityNaming(nr, ['M-E', 'RL', 'V']).kind, 'members') // Gleichstand 3 : 3
  assert.deepEqual(majorityNaming(nr, nr.map((x) => x.code)).kind, 'members') // keine fehlt
  assert.deepEqual(majorityNaming(nr, []).kind, 'members')
  assert.deepEqual(majorityNaming(nr, ['G', 'S', 'GL', 'M-E', 'X']).kind, 'members') // Kürzel ausserhalb von groups
  // Ständerat ohne GLP: drei von fünf dabei, zwei fehlen
  assert.deepEqual(majorityNaming(sr, ['M-E', 'S', 'G']), { kind: 'except', missing: ['RL', 'V'] })
})

test('Wortlaut de, fr, it wie auf der Tafel', () => {
  const cases = [
    [['S', 'G', 'GL', 'M-E', 'RL'], 'Alle ausser SVP', 'Tous sauf l’UDC', 'Tutti tranne l’UDC'],
    [['GL', 'M-E', 'RL', 'V'], 'Alle ausser Grüne und SP', 'Tous sauf les Verts et le PS', 'Tutti tranne Verdi e PS'],
    [['G', 'S', 'GL', 'M-E'], 'Alle ausser FDP und SVP', 'Tous sauf le PLR et l’UDC', 'Tutti tranne PLR e UDC'],
    [['V', 'RL', 'M-E'], 'Mitte-EVP, FDP und SVP', 'Centre-PEV, PLR et UDC', 'Centro-PEV, PLR e UDC'],
  ]
  for (const [maj, de, fr, it] of cases) {
    assert.equal(majorityName(nr, maj, 'de', cat.de), de)
    assert.equal(majorityName(nr, maj, 'fr', cat.fr), fr)
    assert.equal(majorityName(nr, maj, 'it', cat.it), it)
  }
  assert.equal(majorityName(nr, ['S', 'G', 'GL', 'M-E', 'RL'], 'de', cat.de, true), 'alle ausser SVP')
  assert.equal(majorityName(nr, ['S', 'G', 'GL', 'M-E', 'RL'], 'fr', cat.fr, true), 'tous sauf l’UDC')
})

test('fr ohne Artikel, sobald ein Kürzel unbekannt ist; nie gemischt', () => {
  const other = [...nr.slice(0, 5), g('X', 'XY', 'XY', 'XY')]
  assert.equal(majorityName(other, ['G', 'S', 'GL', 'M-E'], 'fr', cat.fr), 'Tous sauf PLR et XY')
  assert.equal(majorityName(other, ['G', 'S', 'GL', 'M-E', 'RL'], 'it', cat.it), 'Tutti tranne XY')
})

test('Einzelne Abstimmung: «Alle ausser …» nur, wenn alle fehlenden dagegen stimmten', () => {
  const maj = ['G', 'S', 'GL', 'M-E', 'RL']
  // SVP dagegen: wie bei den Mustern
  assert.equal(voteMajorityName(nr, maj, ['V'], 'de', cat.de), 'Alle ausser SVP')
  assert.equal(voteMajorityName(nr, maj, ['V'], 'fr', cat.fr, true), 'tous sauf l’UDC')
  // SVP gespalten, enthalten oder abwesend (nicht in against): die Fraktionen der Mehrheit
  assert.equal(voteMajorityName(nr, maj, [], 'de', cat.de), 'Grüne, SP, GLP, Mitte-EVP und FDP')
  assert.equal(voteMajorityName(nr, maj, null, 'it', cat.it), 'Verdi, PS, PVL, Centro-PEV e PLR')
  // Zwei fehlen, nur eine dagegen
  assert.equal(voteMajorityName(nr, ['GL', 'M-E', 'RL', 'V'], ['S'], 'de', cat.de), 'GLP, Mitte-EVP, FDP und SVP')
  assert.equal(voteMajorityName(nr, ['GL', 'M-E', 'RL', 'V'], ['G', 'S'], 'de', cat.de), 'Alle ausser Grüne und SP')
  // Gleichstand bleibt bei den Fraktionen der Mehrheit, auch wenn alle übrigen dagegen stimmten
  assert.equal(voteMajorityName(nr, ['M-E', 'RL', 'V'], ['G', 'S', 'GL'], 'de', cat.de), 'Mitte-EVP, FDP und SVP')
})
