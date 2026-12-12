// Probe für src/lib/stories.ts: Datei prüfen und ordnen, Wahl der Satzvorlagen, Kacheln und die Logik des
// Betrachters (Session-Stories, docs/methode.md). Zahlen erfunden, angelehnt an die Wintersession 2026.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  STORY_CARD_MS,
  bandMax,
  boxCells,
  cardBox,
  cardComplete,
  cardCouncils,
  cardTone,
  entryStacks,
  isRunning,
  neighborX,
  patternVerdict,
  spreadLabels,
  storiesOf,
  tapZone,
  viewerFrame,
  viewerReducer,
  voteDiff,
  voteVerdict,
  votesVerdict,
} from '../src/lib/stories.ts'

const order = ['G', 'S', 'GL', 'M-E', 'RL', 'V']
const g = (group, yes, no, position, abstain = 0, absent = 0) => ({ group, yes, no, abstain, absent, position })
const vote = (groups, result, against, extra = {}) => ({
  id: '1',
  start: '2026-12-10T10:00:00',
  businessId: 1,
  number: '26.001',
  title: { de: 'T', fr: 'T', it: 'T' },
  voteType: 'overall',
  subject: null,
  draft: null,
  result: { abstain: 0, absent: 0, president: 1, qualifiedMajority: false, ...result },
  groups,
  seatsWithoutGroup: 0,
  groupSumsMatch: true,
  against,
  ...extra,
})

test('Anzeigedauer als Konstante', () => {
  assert.equal(STORY_CARD_MS, 7000)
})

test('storiesOf: nur Stories-Dateien, Fraktionen in displayOrder, unbekannte Karten fallen weg', () => {
  assert.equal(storiesOf(null), null)
  assert.equal(storiesOf({ kind: 'sessionBoth', sessionId: 1, stacks: [] }), null)
  const raw = {
    kind: 'stories',
    sessionId: 5216,
    status: 'provisional',
    start: '2026-11-30',
    end: '2026-12-18',
    councils: {
      sr: { displayOrder: order, seats: { total: 46, other: 3, groups: [{ code: 'V', seats: 6 }, { code: 'G', seats: 3 }] } },
    },
    stacks: [
      {
        id: '2026-12-10',
        kind: 'day',
        date: '2026-12-10',
        cards: [
          { type: 'overallVote', scope: 'day', council: 'sr', vote: vote([g('V', 0, 4, 'no'), g('G', 3, 0, 'yes')], { yes: 3, no: 4, outcome: 'rejected' }, ['G']) },
          { type: 'neu', scope: 'day' },
        ],
      },
      { id: 'leer', kind: 'day', date: '2026-12-09', cards: [{ type: 'neu' }] },
    ],
  }
  const s = storiesOf(raw)
  assert.deepEqual(s.councils.sr.seats.groups.map((x) => x.code), ['G', 'V'])
  assert.equal(s.stacks.length, 1)
  assert.equal(s.stacks[0].cards.length, 1)
  assert.deepEqual(s.stacks[0].cards[0].vote.groups.map((x) => x.group), ['G', 'V'])
  assert.deepEqual(s.topicFields, [])
})

test('storiesOf: Karten ohne Pflichtfelder fallen weg statt abzustürzen', () => {
  const ok = vote([g('V', 0, 4, 'no')], { yes: 0, no: 4, outcome: 'rejected' }, [])
  assert.equal(cardComplete({ type: 'closest', scope: 'day', council: 'nr', vote: ok }), true)
  assert.equal(cardComplete({ type: 'closest', scope: 'day', council: 'nr' }), false)
  assert.equal(cardComplete({ type: 'closest', scope: 'day', council: 'xx', vote: ok }), false)
  assert.equal(cardComplete({ type: 'closest', scope: 'day', council: 'nr', vote: { ...ok, result: { yes: 1 } } }), false)
  assert.equal(cardComplete({ type: 'overview', scope: 'day', sittingDay: 1, week: 1, weeks: 3, councils: { nr: { sitting: true } } }), true)
  assert.equal(cardComplete({ type: 'overview', scope: 'day', week: 1, weeks: 3, councils: {} }), false)
  assert.equal(cardComplete({ type: 'votes', scope: 'day', councils: { nr: { votes: 3, businesses: 1 } } }), false)
  assert.equal(cardComplete({ type: 'topics', scope: 'sofar', councils: { sr: ['a', 2] } }), false)
  assert.equal(cardComplete({ type: 'topicBoth', scope: 'day', councils: { nr: 2 } }), false)
  assert.equal(cardComplete({ type: 'pattern', scope: 'sofar', councils: { nr: { counted: 9, top: { majority: ['V'] } } } }), false)
  assert.equal(cardComplete({ type: 'pattern', scope: 'sofar', councils: { nr: { counted: 0, top: null } } }), true)
  const s = storiesOf({
    kind: 'stories',
    sessionId: 1,
    councils: {},
    stacks: [{ id: 'sofar', kind: 'sofar', date: '2026-12-10', cards: [{ type: 'topicBoth', scope: 'sofar', councils: {} }, { type: 'votes', scope: 'sofar', councils: { nr: null } }] }],
  })
  assert.equal(s.stacks.length, 1)
  assert.equal(s.stacks[0].cards.length, 1)
})

test('Kacheln: während der Session neuster Tag, bisher, ältere Tage; danach bisher zuerst', () => {
  const stacks = [
    { id: '2026-12-10', kind: 'day' },
    { id: '2026-12-08', kind: 'day' },
    { id: '2026-12-07', kind: 'day' },
    { id: 'sofar', kind: 'sofar' },
  ]
  assert.deepEqual(entryStacks(stacks, true).map((s) => s.id), ['2026-12-10', 'sofar', '2026-12-08', '2026-12-07'])
  assert.deepEqual(entryStacks(stacks, false).map((s) => s.id), ['sofar', '2026-12-10', '2026-12-08', '2026-12-07'])
  const s = { status: 'provisional', start: '2026-11-30', end: '2026-12-18' }
  assert.equal(isRunning(s, '2026-12-12'), true)
  assert.equal(isRunning(s, '2026-12-19'), false)
  assert.equal(isRunning({ ...s, status: 'final' }, '2026-12-12'), false)
})

test('Fläche und Räte einer Karte', () => {
  assert.equal(cardTone({ type: 'overview', scope: 'day' }), 'overview')
  assert.equal(cardTone({ type: 'overview', scope: 'sofar' }), 'sofar')
  assert.equal(cardTone({ type: 'topicBoth', scope: 'day' }), 'topic')
  assert.equal(cardTone({ type: 'closest', scope: 'day' }), 'result')
  assert.equal(cardTone({ type: 'pattern', scope: 'sofar' }), 'sofar')
  assert.deepEqual(cardCouncils({ type: 'closest', council: 'sr', vote: {} }), ['sr'])
  assert.deepEqual(cardCouncils({ type: 'topics', councils: { sr: [], nr: [] } }), ['nr', 'sr'])
})

test('Vorlage Ergebnis: «Nur die SVP dagegen» ohne «mehrheitlich», wenn keine Ja-Stimme', () => {
  const v = vote([g('S', 7, 0, 'yes'), g('M-E', 12, 1, 'yes'), g('V', 0, 4, 'no')], { yes: 35, no: 5, outcome: 'accepted' }, ['V'])
  assert.deepEqual(voteVerdict(v), { k: 'only', group: 'V', side: 'against', mostly: false })
  const w = vote([g('S', 7, 0, 'yes'), g('V', 1, 4, 'no')], { yes: 8, no: 4, outcome: 'accepted' }, ['V'])
  assert.deepEqual(voteVerdict(w), { k: 'only', group: 'V', side: 'against', mostly: true })
})

test('Vorlage Ergebnis: mehrere Fraktionen, abgelehnt «dafür», alle, ohne Ergebnis', () => {
  const two = vote([g('G', 23, 0, 'yes'), g('M-E', 0, 30, 'no'), g('RL', 0, 24, 'no')], { yes: 125, no: 65, outcome: 'accepted' }, ['M-E', 'RL'])
  assert.deepEqual(voteVerdict(two), { k: 'groups', groups: ['M-E', 'RL'], side: 'against', mostly: false })
  const rej = vote([g('G', 3, 0, 'yes'), g('V', 0, 6, 'no')], { yes: 3, no: 6, outcome: 'rejected' }, ['G'])
  assert.deepEqual(voteVerdict(rej), { k: 'only', group: 'G', side: 'for', mostly: false })
  const all = vote([g('G', 3, 0, 'yes'), g('V', 6, 0, 'yes')], { yes: 9, no: 0, outcome: 'accepted' }, [])
  assert.deepEqual(voteVerdict(all), { k: 'all', outcome: 'accepted' })
  const split = vote([g('G', 3, 0, 'yes'), g('V', 3, 3, 'split')], { yes: 6, no: 3, outcome: 'accepted' }, [])
  assert.deepEqual(voteVerdict(split), { k: 'outcome', outcome: 'accepted' })
  const tie = vote([g('G', 3, 3, 'split')], { yes: 3, no: 3, outcome: 'undetermined' }, [])
  assert.deepEqual(voteVerdict(tie), { k: 'outcome', outcome: 'undetermined' })
})

test('Knappste: Unterschied Ja − Nein', () => {
  assert.equal(voteDiff(vote([], { yes: 99, no: 91, outcome: 'accepted' }, [])), 8)
  assert.equal(voteDiff(vote([], { yes: 22, no: 21, outcome: 'accepted' }, [])), 1)
})

test('Vorlage Abstimmungen: Geschäfte nur bei verschiedener Anzahl, sonst Abstimmungen', () => {
  const card = (nr, sr) => ({ type: 'votes', scope: 'day', councils: { nr: { votes: nr[0], businesses: nr[1], perBusiness: [] }, ...(sr ? { sr: { votes: sr[0], businesses: sr[1], perBusiness: [] } } : {}) } })
  assert.deepEqual(votesVerdict(card([72, 1], [10, 9])), { k: 'businesses', councils: [{ council: 'nr', n: 1 }, { council: 'sr', n: 9 }] })
  assert.deepEqual(votesVerdict(card([12, 3], [10, 3])), { k: 'votes', councils: [{ council: 'nr', n: 12 }, { council: 'sr', n: 10 }] })
  assert.deepEqual(votesVerdict(card([12, 3])), { k: 'votes', councils: [{ council: 'nr', n: 12 }] })
})

test('Vorlage häufigste Mehrheit: Rekord nur aus position und basis', () => {
  const pc = (position, basis = 'legislature', belowMinimum = false) => ({
    counted: 100,
    minVotes: 30,
    belowMinimum,
    top: { index: 0, majority: [], others: [], count: 40, share: 0.4, tie: false, scale: { value: 0.4, min: 0.1, max: 0.3, median: 0.2, sessions: 5, basis, position } },
    other: { count: 0, maxCount: 0 },
  })
  const card = (nr, sr) => ({ type: 'pattern', scope: 'sofar', councils: { ...(nr ? { nr } : {}), ...(sr ? { sr } : {}) } })
  assert.deepEqual(patternVerdict(card(pc('above'), pc('within'))), { k: 'record', council: 'nr', dir: 'above', basis: 'legislature' })
  assert.deepEqual(patternVerdict(card(pc('within'), pc('below', 'previous_legislature'))), { k: 'record', council: 'sr', dir: 'below', basis: 'previous_legislature' })
  assert.deepEqual(patternVerdict(card(pc('above'), pc('above'))), { k: 'record', council: 'both', dir: 'above', basis: 'legislature' })
  assert.deepEqual(patternVerdict(card(pc('within'), pc('within'))), { k: 'within', council: 'both' })
  assert.deepEqual(patternVerdict(card(pc('within'))), { k: 'within', council: 'nr' })
  assert.deepEqual(patternVerdict(card(pc('above', 'legislature', true))), { k: 'plain' })
  assert.deepEqual(patternVerdict(card(pc(null))), { k: 'plain' })
})

test('Band und Beschriftungen', () => {
  assert.equal(bandMax([0.49, 0.39]), 0.6)
  assert.equal(bandMax([0.71]), 0.8)
  assert.deepEqual(spreadLabels([10, 12, 100], 13, 0, 200), [10, 23, 100])
  assert.deepEqual(spreadLabels([195, 198], 13, 0, 200), [187, 200])
  assert.deepEqual(boxCells([{ votes: 2 }, { votes: 1 }]), [0, 1, 3])
})

test('Betrachter: blättern, anhalten, von selbst weiter bis zur letzten Karte', () => {
  let s = { idx: 0, n: 3, playing: true }
  s = viewerReducer(s, { t: 'prev' })
  assert.equal(s.idx, 0)
  s = viewerReducer(s, { t: 'ended' })
  assert.equal(s.idx, 1)
  s = viewerReducer(s, { t: 'toggle' })
  assert.equal(s.playing, false)
  // angehalten: kein Weiterblättern von selbst
  assert.equal(viewerReducer(s, { t: 'ended' }), s)
  s = viewerReducer(s, { t: 'next' })
  assert.equal(s.idx, 2)
  assert.equal(viewerReducer(s, { t: 'next' }), s)
  s = viewerReducer({ ...s, playing: true }, { t: 'ended' })
  assert.deepEqual(s, { idx: 2, n: 3, playing: false })
  assert.equal(viewerReducer(s, { t: 'goto', i: 9 }).idx, 2)
  assert.equal(viewerReducer(s, { t: 'goto', i: 0 }).idx, 0)
})

test('Tippen: Drittel', () => {
  assert.equal(tapZone(10, 390), -1)
  assert.equal(tapZone(195, 390), 0)
  assert.equal(tapZone(380, 390), 1)
  assert.equal(tapZone(5, 0), 0)
})

test('Rahmen und Kartengrösse nach Fenster', () => {
  assert.equal(viewerFrame(390, 844), 'full')
  assert.equal(viewerFrame(844, 390), 'full')
  assert.equal(viewerFrame(768, 1024), 'portrait')
  assert.equal(viewerFrame(1024, 768), 'landscape')
  assert.equal(viewerFrame(1280, 800), 'landscape')
  assert.equal(viewerFrame(900, 1200), 'portrait')
  assert.deepEqual(cardBox('landscape', 1280, 800), { cw: 1040, ch: 585 })
  assert.deepEqual(cardBox('landscape', 1024, 768), { cw: 784, ch: 441 })
  assert.deepEqual(cardBox('portrait', 768, 1024), { cw: 400, ch: 712 })
  assert.deepEqual(cardBox('full', 390, 844), { cw: 390, ch: 844 })
  assert.equal(neighborX(0, 400, 24), 0)
  assert.equal(neighborX(1, 400, 24), 200 + 24 + 172)
  assert.equal(neighborX(-2, 400, 24), -(396 + 344 + 24))
})
