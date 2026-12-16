// Probe für src/lib/keyVote.ts: entscheidende Abstimmung pro Geschäft. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { BUSINESS_KEY_TYPES, businessKeyRank, isBusinessKey } from '../src/lib/keyVote.ts'

test('Rang: Schluss vor Gesamt vor Vorstoss, übrige Typen ohne Rang', () => {
  assert.deepEqual(BUSINESS_KEY_TYPES, ['final', 'overall', 'proposal'])
  assert.ok(businessKeyRank('final') < businessKeyRank('overall'))
  assert.ok(businessKeyRank('overall') < businessKeyRank('proposal'))
  for (const t of ['entry', 'detail', 'procedural', 'unbekannt']) {
    assert.equal(businessKeyRank(t), null)
    assert.equal(isBusinessKey({ voteType: t }), false)
  }
  assert.equal(isBusinessKey({ voteType: 'proposal' }), true)
})
