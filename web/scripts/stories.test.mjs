// Probe für src/lib/stories.ts: Datei prüfen und ordnen, Kurzname, Wahl der Satzvorlagen, Kacheln und die
// Logik des Betrachters (Session-Stories, docs/methode.md). Zahlen erfunden, angelehnt an die Wintersession 2026.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  STORY_CARD_MS,
  bandMax,
  boxCells,
  byCouncil,
  cardBox,
  cardComplete,
  cardCouncils,
  cardSplit,
  cardTone,
  decisionSay,
  decisionSign,
  entryStacks,
  headlineCards,
  isRunning,
  listDraft,
  multiDraft,
  draftNumbersIn,
  fitCounts,
  neighborX,
  patternVerdict,
  scoreMode,
  sessionStatus,
  shortName,
  isBill,
  initKind,
  longName,
  showDraft,
  spreadLabels,
  storiesOf,
  tapZone,
  viewerFrame,
  viewerReducer,
  voteVerdict,
  viewCards,
  sessionMatters,
  majoritySide,
  dayNum,
} from '../src/lib/stories.ts'
import { firstTeaser } from '../src/lib/aiTexts.ts'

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
const T = (de) => ({ de, fr: de, it: de })
const bt = (code) => ({ code, label: T(code) })
const decision = (extra = {}) => ({
  type: 'decision',
  scope: 'day',
  council: 'nr',
  businessId: 20260023,
  number: '26.023',
  title: T('Paket «Stabilisierung und Weiterentwicklung der Beziehungen Schweiz–EU (Bilaterale III)»'),
  draft: { number: 9, title: T('Bundesbeschluss über einen Verpflichtungskredit') },
  businessType: bt('GESCHAEFTDESBUNDESRA'),
  basis: 'official',
  class: 'agreed',
  nextStep: 'agreed',
  effort: 34,
  debateDay: 3,
  topicFields: ['europe'],
  vote: null,
  ...extra,
})
const item = (extra = {}) => ({
  council: 'sr',
  businessId: 20193766,
  number: '19.3766',
  title: T('Finanzsystem und Klima. Explizite Aufnahme der Klimarisiken in die treuhänderische Pflicht'),
  draft: { number: 0, title: T('Finanzsystem und Klima. Explizite Aufnahme der Klimarisiken in die treuhänderische Pflicht') },
  businessType: bt('MOTION'),
  basis: 'official',
  class: 'rejected',
  ...extra,
})
const RULES = { quietBelow: 5, scaleDigits: 2, maxDecisions: 3, maxAlso: 8, maxSessionDecisions: 8 }

test('Anzeigedauer als Konstante', () => {
  assert.equal(STORY_CARD_MS, 7000)
})

test('storiesOf: nur Stories-Dateien ab 0.15.0, Fraktionen in displayOrder, unbekannte Karten fallen weg', () => {
  assert.equal(storiesOf(null), null)
  assert.equal(storiesOf({ kind: 'sessionBoth', sessionId: 1, stacks: [], rules: RULES }), null)
  const raw = {
    kind: 'stories',
    sessionId: 5216,
    status: 'provisional',
    start: '2026-11-30',
    end: '2026-12-18',
    rules: RULES,
    councils: {
      sr: { displayOrder: order, seats: { total: 46, other: 3, groups: [{ code: 'V', seats: 6 }, { code: 'G', seats: 3 }] } },
    },
    stacks: [
      {
        id: '2026-12-10',
        kind: 'day',
        date: '2026-12-10',
        cards: [
          decision({ council: 'sr', vote: vote([g('V', 0, 4, 'no'), g('G', 3, 0, 'yes')], { yes: 3, no: 4, outcome: 'rejected' }, ['G']) }),
          { type: 'alsoDecided', scope: 'day', items: [item({ vote: { yes: 29, no: 13, outcome: 'accepted', against: ['V', 'G'] } })] },
          { type: 'neu', scope: 'day' },
        ],
      },
      { id: 'leer', kind: 'day', date: '2026-12-09', cards: [{ type: 'neu' }] },
    ],
  }
  const s = storiesOf(raw)
  assert.deepEqual(s.councils.sr.seats.groups.map((x) => x.code), ['G', 'V'])
  assert.equal(s.stacks.length, 1)
  assert.equal(s.stacks[0].cards.length, 2)
  assert.deepEqual(s.stacks[0].cards[0].vote.groups.map((x) => x.group), ['G', 'V'])
  assert.deepEqual(s.stacks[0].cards[1].items[0].vote.against, ['G', 'V'])
  assert.deepEqual(s.topicFields, [])
  // Exporte bis 0.14.0 (ohne rules.maxDecisions, alte Kartentypen): ganz ausgeblendet
  assert.equal(storiesOf({ ...raw, rules: { quietBelow: 5, minDayCards: 3, scaleDigits: 2 } }), null)
})

test('storiesOf: Karten ohne Pflichtfelder fallen weg statt abzustürzen', () => {
  const ok = vote([g('V', 0, 4, 'no')], { yes: 0, no: 4, outcome: 'rejected' }, [])
  assert.equal(cardComplete(decision({ vote: ok })), true)
  assert.equal(cardComplete(decision()), true)
  assert.equal(cardComplete(decision({ vote: { ...ok, result: { yes: 1 } } })), false)
  assert.equal(cardComplete(decision({ council: 'xx' })), false)
  assert.equal(cardComplete(decision({ class: 'beschlossen' })), false)
  assert.equal(cardComplete(decision({ draft: null })), false)
  // Alte Kartentypen gibt es nicht mehr
  assert.equal(cardComplete({ type: 'closest', scope: 'day', council: 'nr', vote: ok }), false)
  assert.equal(cardComplete({ type: 'topics', scope: 'day', councils: {} }), false)
  assert.equal(cardComplete({ type: 'overview', scope: 'day', sittingDay: 1, week: 1, weeks: 3, councils: { nr: { sitting: true } } }), true)
  assert.equal(cardComplete({ type: 'overview', scope: 'day', week: 1, weeks: 3, councils: {} }), false)
  assert.equal(cardComplete({ type: 'alsoDecided', scope: 'day', items: [] }), false)
  assert.equal(cardComplete({ type: 'alsoDecided', scope: 'day', items: [item({ vote: { yes: 1 } })] }), false)
  assert.equal(cardComplete({ type: 'alsoDecided', scope: 'day', items: [item({ vote: null })] }), true)
  assert.equal(cardComplete({ type: 'sessionDecisions', scope: 'sofar', items: [item({ status: null })] }), false)
  assert.equal(cardComplete({ type: 'sessionDecisions', scope: 'sofar', items: [item({ date: '2026-12-10', status: null })] }), true)
  const day = { businessId: 1, number: '26.023', title: T('X'), votes: 73, debateDay: 2, debateDays: 3, closest: null }
  assert.equal(cardComplete({ type: 'wholeDay', scope: 'day', councils: { nr: day } }), true)
  assert.equal(cardComplete({ type: 'wholeDay', scope: 'day', councils: { nr: { ...day, votes: '73' } } }), false)
  assert.equal(cardComplete({ type: 'pattern', scope: 'sofar', councils: { nr: { counted: 9, top: { majority: ['V'] } } } }), false)
  assert.equal(cardComplete({ type: 'pattern', scope: 'sofar', councils: { nr: { counted: 0, top: null } } }), true)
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

test('Fläche, Aufbau und Räte einer Karte', () => {
  assert.equal(cardTone({ type: 'overview', scope: 'day' }), 'overview')
  assert.equal(cardTone({ type: 'overview', scope: 'sofar' }), 'sofar')
  assert.equal(cardTone({ type: 'decision', scope: 'day' }), 'result')
  assert.equal(cardTone({ type: 'wholeDay', scope: 'day' }), 'topic')
  assert.equal(cardTone({ type: 'alsoDecided', scope: 'day' }), 'topic')
  assert.equal(cardTone({ type: 'sessionDecisions', scope: 'sofar' }), 'sofar')
  assert.equal(cardTone({ type: 'pattern', scope: 'sofar' }), 'sofar')
  assert.equal(cardSplit({ type: 'decision' }), true)
  assert.equal(cardSplit({ type: 'alsoDecided' }), false)
  assert.deepEqual(cardCouncils(decision({ council: 'sr' })), ['sr'])
  assert.deepEqual(cardCouncils({ type: 'alsoDecided', items: [item({ council: 'sr' }), item({ council: 'nr' })] }), ['nr', 'sr'])
  assert.deepEqual(cardCouncils({ type: 'wholeDay', councils: { nr: {} } }), ['nr'])
  assert.deepEqual(
    byCouncil([item({ council: 'sr', number: 'a' }), item({ council: 'nr', number: 'b' }), item({ council: 'sr', number: 'c' })]).map((x) => [x.council, x.items.map((i) => i.number)]),
    [
      ['nr', ['b']],
      ['sr', ['a', 'c']],
    ],
  )
})

test('Kurzname: Klammer am Ende, Text vor dem ersten Punkt, sonst der ganze Titel', () => {
  // 1. Klammer am Titelende, auch vor schliessenden Anführungszeichen
  assert.deepEqual(shortName('Paket «Stabilisierung und Weiterentwicklung der Beziehungen Schweiz–EU (Bilaterale III)»', 'de'), { text: 'Bilaterale III', full: false })
  assert.deepEqual(shortName('Paquet « Stabilisation et développement des relations Suisse-UE (Bilatérales III) »', 'fr'), { text: 'Bilatérales III', full: false })
  assert.deepEqual(shortName('Pacchetto «Stabilizzazione e sviluppo delle relazioni Svizzera–UE (Bilaterali III)»', 'it'), { text: 'Bilaterali III', full: false })
  // Titel mit «Änderung»: keine Klammer, sondern Regel 2
  assert.deepEqual(shortName('Bankengesetz. Änderung («Public Liquidity Backstop»)', 'de'), { text: 'Bankengesetz', full: false })
  assert.deepEqual(shortName('Loi sur les banques. Modification (public liquidity backstop)', 'fr'), { text: 'Loi sur les banques', full: false })
  assert.equal(shortName('Die Kosten der ärztlichen Beratungen im Zusammenhang mit einer Impfung', 'de', false).full, true)
  assert.equal(isBill({ code: 'MOTION' }), false)
  assert.equal(isBill({ code: 'GESCHAEFTDESBUNDESRA' }), true)
  assert.deepEqual(shortName('Legge sulle banche. Modifica («Public Liquidity Backstop»)', 'it'), { text: 'Legge sulle banche', full: false })
  // Klammer zu lang: Regel 2 oder 3
  assert.deepEqual(shortName('Bundesgesetz über X (eine sehr lange Klammer mit mehr als dreissig Zeichen)', 'de'), { text: 'Bundesgesetz über X (eine sehr lange Klammer mit mehr als dreissig Zeichen)', full: true })
  // 2. vor dem ersten «. », höchstens 40 Zeichen, keine Abkürzung
  assert.deepEqual(shortName('Finanzsystem und Klima. Explizite Aufnahme der Klimarisiken', 'de'), { text: 'Finanzsystem und Klima', full: false })
  assert.equal(shortName('Art. 5 der Bundesverfassung wird geändert', 'de').full, true)
  // 3. sonst ganz (auch, wenn der Text vor dem Punkt zu lang ist)
  const long = 'Abkommen zwischen der Schweiz und der Europäischen Union über den automatischen Informationsaustausch über Finanzkonten. Änderung'
  assert.deepEqual(shortName(long, 'de'), { text: long, full: true })
  // 3. über 40 Zeichen: vor dem ersten Bindewort, wenn der Rest mindestens 12 Zeichen hat
  assert.deepEqual(shortName('Voranschlag 2027 mit integriertem Aufgaben- und Finanzplan 2028-2030', 'de'), { text: 'Voranschlag 2027', full: false })
  assert.deepEqual(shortName('Bundesgesetz über die Arbeitsbedingungen in der Pflege sowie Änderung des Gesundheitsberufegesetzes', 'de'), {
    text: 'Bundesgesetz über die Arbeitsbedingungen in der Pflege',
    full: false,
  })
  assert.deepEqual(shortName('Budget 2027 assorti du plan intégré des tâches et des finances 2028-2030 avec annexe', 'fr'), { text: 'Budget 2027 assorti du plan intégré des tâches et des finances 2028-2030', full: false })
  assert.deepEqual(shortName('Loi fédérale sur les conditions de travail dans les soins infirmiers ainsi que modification', 'fr').text, 'Loi fédérale sur les conditions de travail dans les soins infirmiers')
  assert.deepEqual(shortName('Preventivo 2027 con piano integrato dei compiti e delle finanze 2028-2030', 'it'), { text: 'Preventivo 2027', full: false })
  assert.deepEqual(shortName('Legge federale sulle condizioni di lavoro nelle cure nonché modifica della legge', 'it').text, 'Legge federale sulle condizioni di lavoro nelle cure')
  // Rest unter 12 Zeichen, Titel höchstens 40 Zeichen, Bindewort nur in Klammern: ganz
  assert.equal(shortName('Ein Gesetz mit sehr vielen weiteren Bestimmungen im Anhang', 'de').full, true)
  assert.equal(shortName('Zusammenarbeit mit der EU in der Bildung', 'de').full, true)
  assert.equal(shortName('Bundesgesetz über X (eine sehr lange Klammer mit mehr als dreissig Zeichen) und Anhang', 'de').full, true)
  // das Wort zählt nur ganz («mitwirken» ist kein «mit»), Satzzeichen vor dem Schnitt fallen weg
  assert.equal(shortName('Bundesgesetz über das Mitwirken der Kantone und die Mitsprache der Gemeinden', 'de').full, true)
  assert.equal(shortName('Effiziente Nutzung des Trinkwassers in allen Anlagen, mit Vorgaben für Geräte', 'de').text, 'Effiziente Nutzung des Trinkwassers in allen Anlagen')
})

test('Mehrere Entwürfe: Entscheid gilt nur für eine Vorlage', () => {
  const d = { number: 1, title: null }
  // Schale bekannt: allein die Anzahl zählt
  assert.equal(multiDraft(d, 3), true)
  assert.equal(multiDraft({ number: 2, title: null }, 1), false)
  // ohne Schale: Nummer über 1 oder ein anderer Entwurf (ab 1) in der Datei
  assert.equal(multiDraft(d, null), false)
  assert.equal(multiDraft({ number: 9, title: null }, null), true)
  assert.equal(multiDraft(d, null, [1, 2]), true)
  assert.equal(multiDraft(d, null, [0, 1]), false)
  const stories = {
    stacks: [
      { cards: [{ type: 'decision', businessId: 7, draft: { number: 1 } }, { type: 'alsoDecided', items: [{ businessId: 7, draft: { number: 3 } }, { businessId: 8, draft: { number: 0 } }] }] },
      { cards: [{ type: 'sessionDecisions', items: [{ businessId: 7, draft: { number: 1 } }] }] },
    ],
  }
  assert.deepEqual(draftNumbersIn(stories, 7).sort(), [1, 3])
  assert.deepEqual(draftNumbersIn(stories, 8), [0])
})

test('Entwurf unter dem Kurznamen nur bei mehreren Entwürfen', () => {
  const d = { number: 1, title: T('Bundesgesetz über die Banken') }
  assert.equal(showDraft(d, 'Bankengesetz. Änderung', 'Bundesgesetz über die Banken', 2), true)
  assert.equal(showDraft(d, 'Bankengesetz. Änderung', 'Bundesgesetz über die Banken', 1), false)
  // ohne Schale: unbekannt, nur ein Entwurf mit Nummer über 1 zählt als «mehrere»
  assert.equal(showDraft(d, 'Bankengesetz. Änderung', 'Bundesgesetz über die Banken', null), false)
  assert.equal(showDraft({ ...d, number: 9 }, 'Paket', 'Bundesbeschluss', null), true)
  // gleich wie das Geschäft oder ohne Titel: nie
  assert.equal(showDraft({ number: 2, title: T('A') }, 'A', 'A', 3), false)
  assert.equal(showDraft({ number: 2, title: null }, 'A', '', 3), false)
  assert.equal(listDraft('Bundesbeschluss Ib', 'Voranschlag 2027'), true)
  assert.equal(listDraft('Finanzsystem und Klima', 'Finanzsystem und Klima'), false)
  assert.equal(listDraft(null, 'X'), false)
})

test('Satz der Entscheidkarte aus class, basis und nextStep', () => {
  assert.deepEqual(decisionSay(decision()), { k: 'official', council: 'nr', cls: 'agreed', next: 'agreed' })
  assert.deepEqual(decisionSay(decision({ class: 'difference', nextStep: 'backToOther' })), { k: 'official', council: 'nr', cls: 'difference', next: 'backToOther' })
  assert.deepEqual(decisionSay(decision({ council: 'sr', class: 'adopted', nextStep: 'otherCouncil' })), { k: 'official', council: 'sr', cls: 'adopted', next: 'otherCouncil' })
  assert.deepEqual(decisionSay(decision({ class: 'rejected', nextStep: null })), { k: 'official', council: 'nr', cls: 'rejected', next: null })
  // nach Abstimmung: Art der Abstimmung, bei einer Motion «Motion angenommen/abgelehnt»
  const ov = vote([], { yes: 38, no: 0, outcome: 'accepted' }, [])
  assert.deepEqual(decisionSay(decision({ council: 'sr', basis: 'vote', class: 'adopted', nextStep: null, vote: ov })), { k: 'vote', council: 'sr', result: 'adopted', via: 'overall' })
  assert.deepEqual(decisionSay(decision({ basis: 'vote', class: 'adopted', vote: { ...ov, voteType: 'final' } })).via, 'final')
  // Ja hiess Ablehnung: die Klasse zählt, nicht das Ergebnis der Abstimmung
  const mo = vote([], { yes: 25, no: 12, outcome: 'accepted' }, [], { voteType: 'detail' })
  assert.deepEqual(decisionSay({ ...item({ basis: 'vote', class: 'rejected' }), vote: mo }), { k: 'vote', council: 'sr', result: 'rejected', via: 'motion' })
  // Postulat, parlamentarische Initiative, Standesinitiative: Typname statt «In der Abstimmung» (R9)
  assert.equal(decisionSay({ ...item({ basis: 'vote', class: 'adopted', businessType: bt('POSTULAT') }), vote: mo }).via, 'postulate')
  assert.equal(decisionSay({ ...item({ basis: 'vote', class: 'adopted', businessType: bt('PARLAMENTARISCHEINIT') }), vote: mo }).via, 'parlInit')
  assert.equal(decisionSay({ ...item({ basis: 'vote', class: 'adopted', businessType: bt('STANDESINITIATIVE') }), vote: mo }).via, 'cantonInit')
  assert.equal(decisionSay({ ...item({ basis: 'vote', class: 'adopted', businessType: bt('GESCHAEFTDESBUNDESRA') }), vote: mo }).via, 'vote')
  assert.equal(decisionSay({ ...item({ basis: 'vote', class: 'adopted', businessType: null }), vote: mo }).via, 'vote')
  assert.equal(decisionSign('adopted'), 'yes')
  assert.equal(decisionSign('rejected'), 'no')
  assert.equal(decisionSign('agreed'), 'agreed')
  assert.equal(decisionSign('difference'), 'difference')
})

test('Zeilen der Einordnung: Hauptentscheide in Wahlfolge, ohne Karte keine Zeile', () => {
  const a = decision()
  const b = decision({ council: 'sr', businessId: 20250054, draft: { number: 1, title: null } })
  const overview = {
    type: 'overview',
    scope: 'day',
    headlines: [
      { council: 'sr', businessId: 20250054, draft: 1, class: 'adopted' },
      { council: 'nr', businessId: 20260023, draft: 9, class: 'agreed' },
      { council: 'nr', businessId: 1, draft: null, class: 'adopted' },
    ],
  }
  assert.deepEqual(headlineCards(overview, [overview, a, b]), [b, a])
  assert.deepEqual(headlineCards({ type: 'overview', scope: 'day' }, [a]), [])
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

test('Entscheidkarte: erster Satz des KI-Teasers nur mit exportierten Texten', () => {
  const s = (text) => ({ text, facts: [] })
  const texts = {
    teaser: { de: [s('Das Parlament berät einen Kredit.'), s('Zweiter Satz.')], fr: [], it: [s('Il Parlamento discute un credito.')] },
    summary: { de: [], fr: [], it: [] },
    summaryEasy: { de: [], fr: [], it: [] },
    review: { status: 'reviewed', date: '2026-12-14', languages: ['de'] },
    checks: { status: 'ok', aiCheck: true, warnings: [] },
    generated: { date: '2026-12-14', model: 'x' },
  }
  assert.deepEqual(firstTeaser(texts, 'de'), { text: 'Das Parlament berät einen Kredit.', lang: 'de', reviewed: true, mark: 'reviewed' })
  // fehlt die Sprache: Deutsch, gekennzeichnet nach der Sprache des Satzes
  assert.deepEqual(firstTeaser(texts, 'fr'), { text: 'Das Parlament berät einen Kredit.', lang: 'de', reviewed: true, mark: 'reviewed' })
  assert.deepEqual(firstTeaser(texts, 'it'), { text: 'Il Parlamento discute un credito.', lang: 'it', reviewed: false, mark: 'unreviewed' })
  // ohne Texte (lokale Exporte des 14.12.) oder ohne Teaser: kein Satz
  assert.equal(firstTeaser(undefined, 'de'), null)
  assert.equal(firstTeaser({ ...texts, teaser: { de: [], fr: [], it: [] } }, 'de'), null)
})

test('Resultat neben dem Entscheid: Ja = Ablehnung benennen, Widerspruch ohne yesMeans nur als Stimmen', () => {
  // Ja hiess Annahme oder unbekannt, Klasse und Ergebnis passen
  assert.equal(scoreMode('adopted', 'adopt', 'accepted'), 'normal')
  assert.equal(scoreMode('adopted', null, 'accepted'), 'normal')
  assert.equal(scoreMode('rejected', undefined, 'rejected'), 'normal')
  assert.equal(scoreMode('difference', null, 'accepted'), 'normal')
  // Ja hiess Ablehnung: Antrag auf Ablehnung angenommen (Vorlage abgelehnt) oder abgelehnt (Vorlage angenommen)
  assert.equal(scoreMode('rejected', 'reject', 'accepted'), 'reject')
  assert.equal(scoreMode('adopted', 'reject', 'rejected'), 'reject')
  assert.equal(scoreMode('agreed', 'reject', 'accepted'), 'reject')
  // ohne yesMeans widersprechen sich Klasse und Ergebnis: nur «Abstimmung: 113 Ja, 65 Nein»
  assert.equal(scoreMode('rejected', null, 'accepted'), 'bare')
  assert.equal(scoreMode('adopted', undefined, 'rejected'), 'bare')
  // auch mit Angabe: passt sie nicht, nie «angenommen» neben «lehnt ab»
  assert.equal(scoreMode('rejected', 'adopt', 'accepted'), 'bare')
  assert.equal(scoreMode('adopted', 'reject', 'accepted'), 'bare')
  // Stimmengleichheit widerspricht keiner Klasse
  assert.equal(scoreMode('rejected', null, 'undetermined'), 'normal')
})

test('«bisher»: Abstimmung jünger als der letzte amtliche Beschluss zeigt Tag und Klasse des Eintrags', () => {
  const base = { council: 'sr', basis: 'vote', class: 'adopted', date: '2026-12-14' }
  // amtlicher Beschluss des anderen Rats vom April, Abstimmung im Ständerat am 14.12.: Stand nach Abstimmung
  assert.deepEqual(sessionStatus({ ...base, status: { class: 'adopted', council: 'nr', date: '2026-04-28' } }), { k: 'vote', cls: 'adopted', council: 'sr', date: '2026-12-14' })
  assert.deepEqual(sessionStatus({ ...base, status: null }), { k: 'vote', cls: 'adopted', council: 'sr', date: '2026-12-14' })
  // Beschluss am selben Tag oder später: amtlich
  assert.deepEqual(sessionStatus({ ...base, status: { class: 'difference', council: 'sr', date: '2026-12-14' } }), { k: 'official', cls: 'difference', council: 'sr', date: '2026-12-14' })
  assert.deepEqual(sessionStatus({ ...base, basis: 'official', status: { class: 'agreed', council: 'nr', date: '2026-12-08' } }), { k: 'official', cls: 'agreed', council: 'nr', date: '2026-12-08' })
  assert.deepEqual(sessionStatus({ ...base, basis: 'official', status: null }), { k: 'pending' })
})

test('Listen auf Karten fester Höhe: nur ganze Einträge, Platz für «+n weitere»', () => {
  // alle passen: keine Reserve
  assert.deepEqual(fitCounts([[40, 80, 120]], 120, 30), [3])
  // einer ragt hinaus: Reserve für «+n weitere», je Gruppe die Einträge davor
  assert.deepEqual(fitCounts([[40, 80, 120, 160]], 130, 30), [2])
  // Räte nebeneinander: je Spalte gekürzt
  assert.deepEqual(fitCounts([[40, 80, 160], [50, 90]], 130, 30), [2, 2])
  // Räte untereinander: die zweite Gruppe fällt ganz weg
  assert.deepEqual(fitCounts([[40, 80], [140, 180]], 130, 30), [2, 0])
  assert.deepEqual(fitCounts([], 100, 30), [])
})

test('Liste ohne Ja-Bedeutung, Zeichen widerspricht dem Resultat: nur Stimmen mit Wort (Review R14)', () => {
  // 7.12., 26.3523: amtlich abgelehnt, Abstimmung 20 Ja zu 13 Nein angenommen, yesMeans unbekannt
  assert.equal(scoreMode('rejected', null, 'accepted'), 'bare')
  assert.equal(scoreMode('rejected', undefined, 'accepted'), 'bare')
  // passt das Zeichen, bleibt «20:13»
  assert.equal(scoreMode('rejected', null, 'rejected'), 'normal')
})

test('Initiativen: Wortlaut «Folge geben» statt «angenommen» (Review R15)', () => {
  assert.equal(initKind({ code: 'PARLAMENTARISCHEINIT' }), 'parlInit')
  assert.equal(initKind({ code: 'STANDESINITIATIVE' }), 'cantonInit')
  assert.equal(initKind({ code: 'MOTION' }), null)
  assert.equal(initKind({ code: 'GESCHAEFTDESBUNDESRA' }), null)
  assert.equal(initKind(null), null)
  assert.equal(initKind(undefined), null)
})

test('Langer Kurzname: Schriftstufe kleiner statt Kürzung (Review R11)', () => {
  assert.equal(longName('Bundesgesetz über die Arbeitsbedingungen in der Pflege'), true)
  assert.equal(longName('Arbeitsbedingungen'), true)
  assert.equal(longName('Bilaterale III'), false)
  assert.equal(longName('Voranschlag 2027'), false)
})

test('Tafeln IG6Sache und IG7Schluss: Schluss am Stapel, Entscheide mit Abstimmung bis zum Tag', () => {
  const v1 = vote([g('S', 40, 0, 'yes'), g('V', 0, 60, 'no')], { yes: 120, no: 70, outcome: 'accepted' }, ['V'])
  const v2 = vote([g('S', 0, 40, 'no'), g('V', 60, 0, 'yes')], { yes: 60, no: 100, outcome: 'rejected' }, ['V'])
  const day14 = { id: '2026-12-14', kind: 'day', date: '2026-12-14', cards: [decision({ vote: v1 }), decision({ council: 'sr', number: '25.054', businessId: 2, vote: null })] }
  const day10 = { id: '2026-12-10', kind: 'day', date: '2026-12-10', cards: [decision({ number: '26.041', businessId: 3, draft: { number: 1, title: null }, vote: v2 })] }
  const listItem = (extra) => ({ ...item(extra), status: null })
  const sofar = {
    id: 'sofar',
    kind: 'sofar',
    date: '2026-12-16',
    cards: [
      {
        type: 'sessionDecisions',
        scope: 'sofar',
        items: [
          listItem({ council: 'nr', number: '26.099', businessId: 9, date: '2026-12-16' }),
          listItem({ council: 'nr', number: '26.023', businessId: 20260023, draft: { number: 9, title: null }, date: '2026-12-14' }),
          listItem({ council: 'sr', number: '25.054', businessId: 2, date: '2026-12-14' }),
        ],
      },
    ],
  }
  const stories = { stacks: [day14, day10, sofar] }
  const cards = viewCards(day14)
  assert.equal(cards.length, 3)
  assert.deepEqual(cards.at(-1), { type: 'outro', scope: 'day' })
  const m14 = sessionMatters(stories, '2026-12-14')
  // nur bis zum Stapeltag, Folge des Exports; ohne Abstimmung ohne Fraktionen
  assert.deepEqual(m14.map((x) => [x.item.number, x.vote ? x.vote.result.yes : null]), [['26.023', 120], ['25.054', null]])
  // früher Stapel ohne Eintrag der Liste: Entscheidkarten der Tage bis dahin
  const m10 = sessionMatters(stories, '2026-12-10')
  assert.deepEqual(m10.map((x) => [x.item.number, x.item.date]), [['26.041', '2026-12-10']])
  assert.equal(majoritySide(v1), 'yes')
  assert.equal(majoritySide(v2), 'no')
  assert.equal(majoritySide(vote([], { yes: 1, no: 1, outcome: 'undetermined' }, [])), null)
  assert.equal(dayNum('2026-12-07'), '7.12.')
})

test('«Wer mit wem»: Ja-Bedeutung von der Entscheidkarte, Stern nach Abstimmung (Review R2, R3)', () => {
  const v = vote([g('S', 40, 0, 'yes'), g('V', 0, 60, 'no')], { yes: 120, no: 70, outcome: 'accepted' }, ['V'])
  const day = { id: '2026-12-16', kind: 'day', date: '2026-12-16', cards: [decision({ basis: 'vote', class: 'rejected', yesMeans: 'reject', vote: v })] }
  const older = { id: '2026-12-15', kind: 'day', date: '2026-12-15', cards: [decision({ number: '26.041', businessId: 3, vote: v })] }
  const [a] = sessionMatters({ stacks: [day] }, '2026-12-16')
  assert.equal(a.yesMeans, 'reject')
  assert.equal(a.item.basis, 'vote')
  // Ja hiess Ablehnung: Zeile wie «Ausserdem entschieden» mit «Ja = Ablehnung»
  assert.equal(scoreMode(a.item.class, a.yesMeans, a.vote.result.outcome), 'reject')
  // ältere Exporte ohne yesMeans: null statt undefined
  const [b] = sessionMatters({ stacks: [older] }, '2026-12-15')
  assert.equal(b.yesMeans, null)
})
