// Probe für src/lib/decided.ts («Entschieden» auf der Startseite, Redesign Etappe 2): Auswahl aus den
// Stories und den Schlussabstimmungen, umstrittenste zuerst. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { finalsDecided, sessionDecided } from '../src/lib/decided.ts'

const t = (de) => ({ de, fr: de, it: de })
const vote = (yes, no, outcome = 'accepted') => ({
  voteType: 'overall',
  result: { yes, no, abstain: 0, absent: 0, president: 1, outcome },
  groups: [
    { group: 'A', yes, no: 0, abstain: 0, absent: 0, position: 'yes' },
    { group: 'B', yes: 0, no, abstain: 0, absent: 0, position: 'no' },
  ],
})
const decision = (businessId, yes, no, extra = {}) => ({
  type: 'decision', scope: 'day', council: 'nr', businessId, number: `26.0${businessId}`, title: t(`G${businessId}`),
  draft: { number: 1, title: null }, businessType: null, basis: 'official', class: 'adopted', yesMeans: 'adopt', vote: vote(yes, no), ...extra,
})

test('Je Rat, Geschäft und Vorlage der jüngste Eintrag, knappste zuerst', () => {
  const stacks = [
    { id: '2026-12-01', kind: 'day', date: '2026-12-01', cards: [decision(1, 100, 90), decision(2, 150, 40)] },
    { id: '2026-12-02', kind: 'day', date: '2026-12-02', cards: [decision(1, 120, 70)] },
    { id: 'sofar', kind: 'sofar', date: '2026-12-02', cards: [] },
  ]
  const out = sessionDecided(stacks)
  assert.deepEqual(out.map((d) => [d.businessId, d.date]), [[1, '2026-12-02'], [2, '2026-12-01']])
  assert.deepEqual(out[0].rows[0].against, ['B'])
})

test('Ja heisst Ablehnung: kein Eintrag (sonst wäre «angenommen» missverständlich)', () => {
  const stacks = [{ id: 'd', kind: 'day', date: '2026-12-01', cards: [decision(3, 100, 90, { yesMeans: 'reject' })] }]
  assert.deepEqual(sessionDecided(stacks), [])
})

test('Schlussabstimmungen: je Rat die massgebliche Abstimmung', () => {
  const v = (yes, no, start) => ({ id: start, start, result: { yes, no, abstain: 0, absent: 0, president: 0, outcome: 'accepted' }, groups: [{ group: 'B', position: 'no' }], opposed: true })
  const finals = [{ businessId: 9, number: '26.009', title: t('G9'), type: null, draft: null, topicFields: [], votes: { nr: [v(100, 90, '2026-10-02T09:00:00')], sr: [v(30, 10, '2026-10-02T08:00:00')] }, opposed: true }]
  const out = finalsDecided(finals, { nr: [{ code: 'B' }], sr: [{ code: 'B' }] })
  assert.equal(out.length, 1)
  assert.deepEqual(out[0].rows.map((r) => [r.council, r.yes, r.against]), [['nr', 100, ['B']], ['sr', 30, ['B']]])
  assert.equal(out[0].date, '2026-10-02')
})
