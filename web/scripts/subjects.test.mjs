// Probe für localSubject (src/i18n/subjects.ts): Feste Formeln des Gegenstands erscheinen in der Sprache
// der Seite, jeder andere Gegenstand im Wortlaut der Quelle. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SUBJECT_FORMULAS, formulaKey, localSubject } from '../src/i18n/subjects.ts'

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
