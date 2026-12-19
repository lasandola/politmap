// Probe für scripts/check-content.mjs: Die echten Inhalte bestehen, typische Fehler aus dem Editor fallen auf.
// Aufruf: npm test
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

const src = join(import.meta.dirname, '..', 'src', 'content')
const script = join(import.meta.dirname, 'check-content.mjs')

function run(mutate) {
  const dir = mkdtempSync(join(tmpdir(), 'inhalte-'))
  cpSync(src, dir, { recursive: true })
  if (mutate) {
    const file = join(dir, 'seiten', `${mutate.page}.json`)
    const doc = JSON.parse(readFileSync(file, 'utf-8'))
    mutate.change(doc)
    writeFileSync(file, mutate.raw ? mutate.raw(doc) : `${JSON.stringify(doc, null, 2)}\n`)
  }
  const r = spawnSync(process.execPath, ['--experimental-strip-types', '--no-warnings', script, dir], { encoding: 'utf-8' })
  return { code: r.status, out: r.stdout + r.stderr }
}

test('echte Inhalte bestehen', () => {
  const r = run()
  assert.equal(r.code, 0, r.out)
})

const cases = [
  ['leere Übersetzung', 'about', (d) => (d.title.fr = '')],
  ['HTML', 'about', (d) => (d.intro.de = 'Text <script>x</script>')],
  ['Ziffer statt Platzhalter', 'about', (d) => (d.intro.de = 'Mindestens 30 Abstimmungen.')],
  ['Auszeichnung im plain-Feld', 'home', (d) => (d.title.de = '**Wer** mit wem?')],
  ['offene Auszeichnung', 'about', (d) => (d.intro.de = 'Text **fett')],
  ['fremdes Linkziel', 'about', (d) => (d.intro.de = '[x](javascript:alert)')],
  ['Link auf fremden Server ohne Schema', 'about', (d) => (d.intro.de = '[x](//evil.example)')],
  ['unbekannte Seite', 'about', (d) => (d.intro.de = '[x](@admin)')],
  ['zu langer Suchtitel', 'home', (d) => (d.seo.title.de = 'x'.repeat(61))],
  ['doppelte id', 'strategy', (d) => (d.offer.items[1].id = d.offer.items[0].id)],
  ['zu viele Karten', 'home', (d) => d.principles.push(...Array.from({ length: 6 }, (_, i) => ({ ...d.principles[0], id: `k${'abcdef'[i]}` })))],
  ['leere Liste', 'strategy', (d) => (d.offer.items = [])],
  ['Feld fehlt', 'about', (d) => delete d.who],
  ['Feld ohne Schema', 'about', (d) => (d.extra = { de: 'a', fr: 'b', it: 'c' })],
  ['Platzhalter entfernt', 'method', (d) => (d.sections.filter.lead.it = d.sections.filter.lead.it.replace('{minVotes}', 'trenta'))],
  ['Zahl statt Platzhalter', 'method', (d) => (d.sections.filter.lead.de = d.sections.filter.lead.de.replace('{minVotes}', '{minVotes} (also 30)'))],
  ['unbekannter Platzhalter', 'method', (d) => (d.sections.axis.lead.de += ' {minVotes}')],
  ['Französisch ohne schmales Leerzeichen', 'about', (d) => (d.title.fr = 'Qui ?')],
  ['Marke aus der Vorschau (unsichtbare Zeichen)', 'about', (d) => (d.title.de = `\u2063\u200b\u2064${d.title.de}`)],
  ['Zeichen ohne Breite', 'home', (d) => (d.title.de = `Ab\u200dc`)],
  ['Ziffer im Häppchen', 'nuggets', (d) => (d.items[0].text.de += ' Mindestens 5 Sitze.')],
  ['Ziffer in der Fundstelle ausserhalb der Artikelnummer', 'nuggets', (d) => (d.items[1].source.it += ', stato 2026')],
  ['Häppchen ohne feste id', 'nuggets', (d) => (d.items[2].id = 'neu-abcd')],
  ['Häppchen fehlt', 'nuggets', (d) => d.items.pop()],
  ['zu lange Häppchen-Frage', 'nuggets', (d) => (d.items[0].question.fr = 'x'.repeat(61))],
  ['Häppchen reise fehlt', 'nuggets', (d) => (d.items = d.items.filter((n) => n.id !== 'reise'))],
  ['Häppchen kommission fehlt', 'nuggets', (d) => (d.items = d.items.filter((n) => n.id !== 'kommission'))],
  ['Häppchen doppelt statt kommission', 'nuggets', (d) => (d.items[4] = { ...d.items[3] })],
  ['zu langer Häppchen-Text', 'nuggets', (d) => (d.items[4].text.it = 'x'.repeat(381))],
  ['Werkstatt-Erklärung fehlt', 'workshop', (d) => (d.items = d.items.filter((n) => n.id !== 'cohesion'))],
  ['Ziffer in der Werkstatt-Erklärung', 'workshop', (d) => (d.items[0].says.de += ' Etwa 57 Prozent.')],
  ['Häppchen session fehlt', 'nuggets', (d) => (d.items = d.items.filter((n) => n.id !== 'session'))],
  ['Häppchen geschlossen fehlt', 'nuggets', (d) => (d.items = d.items.filter((n) => n.id !== 'geschlossen'))],
  ['Häppchen legislatur fehlt', 'nuggets', (d) => (d.items = d.items.filter((n) => n.id !== 'legislatur'))],
  ['Häppchen doppelt statt legislatur', 'nuggets', (d) => (d.items[7] = { ...d.items[6] })],
  ['zu langer Text im Häppchen legislatur', 'nuggets', (d) => (d.items.find((n) => n.id === 'legislatur').text.fr = 'x'.repeat(381))],
  ['Ziffer statt ausgeschriebener Zahl im Häppchen session', 'nuggets', (d) => (d.items.find((n) => n.id === 'session').text.de = d.items.find((n) => n.id === 'session').text.de.replace('viermal', '4-mal'))],
  ['Jahr als Bereich ohne «Art.»', 'nuggets', (d) => (d.items[3].source.de = 'Grundlage: Parlamentsgesetz, Stand 2025 bis 2026')],
  ['Bereich mit Jahr nach der Artikelnummer', 'nuggets', (d) => (d.items[3].source.fr = 'Base\u202f: loi sur le Parlement, art. 89 à 93, état 2026')],
  ['italienischer Bereich ohne Endnummer', 'nuggets', (d) => (d.items[3].source.it = 'Base: legge sul Parlamento, art. 84 e da 89 a, 2026')],
]
for (const [name, page, change] of cases) {
  test(`fällt auf: ${name}`, () => {
    const r = run({ page, change })
    assert.equal(r.code, 1, r.out)
  })
}

test('fällt auf: andere Dateiform (Hash im Redaktionszugang)', () => {
  const r = run({ page: 'about', change: () => {}, raw: (d) => JSON.stringify(d) })
  assert.equal(r.code, 1, r.out)
  assert.match(r.out, /Form weicht ab/)
})

test('Fundstellen mit Artikelnummern bestehen', () => {
  const r = run({ page: 'nuggets', change: (d) => (d.items[2].source.de = 'Grundlage: Bundesverfassung, Art. 148, 149 und 150; Parlamentsgesetz, Art. 61a') })
  assert.equal(r.code, 0, r.out)
})

test('Fundstellen mit Bereichen von Artikeln bestehen', () => {
  const r = run({
    page: 'nuggets',
    change: (d) => {
      d.items[1].source.de = 'Grundlage: Parlamentsgesetz, Art. 44, 74 und 89 bis 93; Bundesverfassung, Art. 141'
      d.items[1].source.fr = 'Base\u202f: loi sur le Parlement, art. 89 à 93 et 141'
      d.items[1].source.it = 'Base: legge sul Parlamento, art. 44 e da 89 a 93; Costituzione federale, art. 141'
    },
  })
  assert.equal(r.code, 0, r.out)
})

test('kursiv, fett und erlaubte Links bestehen', () => {
  const r = run({ page: 'about', change: (d) => (d.intro.de = '*Kursiv*, **fett**, [Methode](@method#axis), [Mail](mailto:a@b.ch), [x](https://parlament.ch).') })
  assert.equal(r.code, 0, r.out)
})
