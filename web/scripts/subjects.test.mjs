// Probe für localSubject (src/i18n/subjects.ts): Feste Formeln des Gegenstands erscheinen in der Sprache
// der Seite, jeder andere Gegenstand im Wortlaut der Quelle. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SUBJECT_FORMULAS, formulaKey, localSubject, plainNumeral } from '../src/i18n/subjects.ts'

test('Formel in der Sprache der Seite, gleich in welcher Sprache erfasst', () => {
  assert.equal(localSubject('Vote sur le postulat', 'de'), 'Abstimmung über das Postulat')
  assert.equal(localSubject('Abstimmung über das Postulat', 'fr'), 'Vote sur le postulat')
  assert.equal(localSubject('Vote sur le postulat', 'it'), 'Votazione sul postulato')
  assert.equal(localSubject('Vote sur la Motion', 'de'), 'Abstimmung über die Motion')
  assert.equal(localSubject('  Abstimmung über die  Kt. Iv. ', 'fr'), 'Vote sur l’initiative cantonale')
  assert.equal(localSubject("Vote sur l'initiative parlementaire.", 'de'), 'Abstimmung über die parlamentarische Initiative')
})

test('Andere Gegenstände bleiben im Wortlaut der Quelle', () => {
  for (const s of ['Art. 1 Abs. 1', 'Punkt 2 des Postulates', 'Abstimmung über Punkt 1 der Motion', 'Mesure 15', ''])
    for (const lang of ['de', 'fr', 'it']) assert.equal(localSubject(s, lang), s)
})

test('«römisch» vor einer römischen Zahl fällt weg, alles andere bleibt', () => {
  for (const [from, to] of [
    ['Ziffer römisch IIa', 'Ziffer IIa'],
    ['Ziffer Römisch I a', 'Ziffer I a'],
    ['Ziff. römisch II Ziffer 2, Ziff. römisch III und Massnahme 46', 'Ziff. II Ziffer 2, Ziff. III und Massnahme 46'],
    ['Chiff. rom. Ib, loi sur la surveillance des assurances', 'Chiff. Ib, loi sur la surveillance des assurances'],
    ['Chiff. rom I, art. 25, al. 4', 'Chiff. I, art. 25, al. 4'],
    ['Chiffre romain II, chiffre 3a, art. 25a', 'Chiffre II, chiffre 3a, art. 25a'],
    ['Art. 2, ch. rom. II, al. 1', 'Art. 2, ch. II, al. 1'],
    ['Ziffer römisch IIbis', 'Ziffer IIbis'],
    ['Ziffern römisch I und II', 'Ziffern I und II'],
    ['Ziffer römisch', 'Ziffer römisch'],
    ['Ziffer römisch in globo', 'Ziffer römisch in globo'],
    ['Ziffer 2 römisch-katholische Kirche', 'Ziffer 2 römisch-katholische Kirche'],
    ['Ziffer III Abs. 6', 'Ziffer III Abs. 6'],
  ]) {
    assert.equal(plainNumeral(from), to)
    for (const lang of ['de', 'fr', 'it']) assert.equal(localSubject(from, lang), to)
  }
})

test('Formeln vollständig und eindeutig', () => {
  const seen = new Set()
  for (const f of SUBJECT_FORMULAS) {
    for (const lang of ['de', 'fr', 'it']) assert.ok(f[lang]?.trim(), `${f.de}: ${lang} fehlt`)
    for (const s of [f.de, f.fr, f.it, ...(f.also ?? [])]) {
      const k = formulaKey(s)
      assert.ok(!seen.has(k), `doppelt: ${s}`)
      seen.add(k)
    }
  }
})
