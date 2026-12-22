// Probe für scripts/fetch-data-lib.mjs: Auswahl der Releases wie deploy/site.py, Dateifilter und
// Lesen des Archivs mit fremden Einträgen.
// Aufruf: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { classify, isOwnFile, readReports, selectReleases, tarEntries } from './fetch-data-lib.mjs'

const NR = { council: 'nr', legislature: 52 }

/** Tar-Eintrag im ustar-Format; type '0' Datei, '2' symbolischer Link, '5' Ordner. */
function entry(name, body = '{}', type = '0') {
  const head = Buffer.alloc(512)
  const data = Buffer.from(type === '0' ? body : '')
  head.write(name, 0)
  head.write(`${data.length.toString(8).padStart(11, '0')}\0`, 124)
  head.write('        ', 148)
  head.write(type, 156)
  if (type === '2') head.write('/etc/passwd', 157)
  head.write('ustar\x0000', 257)
  const sum = head.reduce((a, b) => a + b, 0)
  head.write(`${sum.toString(8).padStart(6, '0')}\0 `, 148)
  return Buffer.concat([head, data, Buffer.alloc((512 - (data.length % 512)) % 512)])
}
const tar = (...entries) => Buffer.concat([...entries, Buffer.alloc(1024)])

test('neuster Release pro Rat und Legislatur, neuste Legislatur zuletzt', () => {
  const tags = [
    'daten-sr-leg52-20261222T064125Z',
    'daten-nr-leg52-20261221T233000Z',
    'daten-nr-leg52-20261222T064214Z',
    'daten-nr-leg100-20261201T000000Z',
    'daten-nr-leg52-20261219T193154Z',
  ]
  assert.deepEqual(
    selectReleases(tags).map((r) => r.tag),
    ['daten-nr-leg52-20261222T064214Z', 'daten-nr-leg100-20261201T000000Z', 'daten-sr-leg52-20261222T064125Z'],
  )
})

test('andere Tags zählen nicht: Session-Release, Website, fremder Rat, Zusatz', () => {
  const tags = ['daten-nr-5216-20261222T064214Z', 'website-20261222T064214Z', 'daten-xx-leg52-20261222T064214Z', 'daten-nr-leg52-20261222T064214Z-a']
  assert.deepEqual(selectReleases(tags), [])
})

test('Dateifilter: Berichte des Rats ja, Sachbereiche nein', () => {
  for (const n of ['nr-5216.json', 'nr-5216.head.json', 'nr-leg52.json', 'nr-leg52.head.json', 'nr-leg52-open.json', 'index-nr.json']) {
    assert.equal(classify(n, NR), 'keep', n)
    assert.ok(isOwnFile(n), n)
  }
  assert.equal(classify('nr-leg52-t12.json', NR), 'topic')
})

test('Dateifilter: Pfade, anderer Rat und andere Legislatur sind unbekannt', () => {
  for (const n of ['../nr-5216.json', '/nr-5216.json', './nr-5216.json', 'a/nr-5216.json', 'nr-5216.json\n', 'sr-5216.json', 'index-sr.json', 'nr-leg51.json', 'index.json', 'nr-5216.html']) {
    assert.equal(classify(n, NR), 'unknown', n)
  }
})

test('gelöscht wird nur Eigenes: Platzhalter, Abgeleitetes und Sachbereiche bleiben', () => {
  for (const n of ['index.json', 'session-5216.json', 'legislature-52.json', 'search-de.json', 'stories-5216.json', 'stand-5216.json', 'businesses', 'nr-leg52-t12.json', 'nr-notiz.json']) {
    assert.equal(isOwnFile(n), false, n)
  }
})

test('Archiv: nur erwartete Dateien, Links und Pfade nie', () => {
  const r = readReports(
    tar(
      entry('nr-5216.json', '{"id":"nr-5216"}'),
      entry('nr-leg52-t12.json', 'x'.repeat(600)),
      entry('nr-5215.json', '', '2'),
      entry('ordner', '', '5'),
      entry('../nr-5214.json'),
      entry('index-nr.json'),
    ),
    NR,
  )
  assert.deepEqual([...r.files.keys()], ['nr-5216.json', 'index-nr.json'])
  assert.equal(r.files.get('nr-5216.json').toString(), '{"id":"nr-5216"}')
  assert.equal(r.topics, 1)
  assert.deepEqual(r.unknown, ['nr-5215.json', 'ordner', '../nr-5214.json'])
})

test('Archiv ohne Index oder ohne Sessionsbericht ist ein Fehler', () => {
  assert.throws(() => readReports(tar(entry('nr-5216.json')), NR), /index-nr\.json fehlt/)
  assert.throws(() => readReports(tar(entry('index-nr.json'), entry('nr-leg52.json')), NR), /keine Sessionsberichte/)
})

test('beschädigtes oder abgeschnittenes Archiv ist ein Fehler', () => {
  const good = tar(entry('nr-5216.json', 'x'.repeat(2000)))
  const bad = Buffer.from(good)
  bad[0] ^= 1
  assert.throws(() => [...tarEntries(bad)], /beschädigt/)
  assert.throws(() => [...tarEntries(good.subarray(0, 1024))], /abgeschnitten/)
  assert.throws(() => [...tarEntries(good.subarray(0, 2560))], /abgeschnitten/)
})
