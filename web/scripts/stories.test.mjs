// Probe für src/lib/stories.ts und src/lib/clips.ts: Datei prüfen und ordnen (neues Format ab Regeln 0.20.0
// und ältere Dateien), Kurzname, Wahl der Satzvorlagen, Folgen und Poster, Schlussentscheide vor dem Stand,
// Ergebnis eines Entscheid-Clips in Woche und Session (Stand statt Entscheid eines Tages), Zeiten der Clips samt
// Kürzung und der Zustand des Feeds (Session-Stories, docs/methode.md). Zahlen erfunden, angelehnt an die Wintersession 2026.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  alsoGroups,
  boardWeeks,
  cardComplete,
  decisionNext,
  decisionSay,
  decisionShown,
  decisionSign,
  decreeWord,
  draftNumbersIn,
  entryPosters,
  finalFor,
  finalsGroups,
  finalsOf,
  fitCounts,
  headlineCards,
  headlinesShown,
  initKind,
  initOf,
  isBill,
  isRunning,
  itemState,
  listDraft,
  listRows,
  longName,
  majoritySide,
  multiDraft,
  scoreMode,
  sessionStatus,
  shortName,
  stacksOf,
  storiesOf,
  viewCards,
  weeksFormat,
} from '../src/lib/stories.ts'
import { CLIP_BUDGET_MS, CLIP_HOLD_MIN_MS, CLIP_K_MIN, clipPlan, clipState, feedReducer, feedStart, overviewKind, planSeconds } from '../src/lib/clips.ts'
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

test('Zeile «Vorlage»: immer, wenn der Entwurf anders heisst als das Geschäft', () => {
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

test('«Folge gegeben» nur für die Initiative selbst: Entwurf ab Nummer 1 trägt die gewöhnlichen Wörter (Review R5)', () => {
  const pi = bt('PARLAMENTARISCHEINIT')
  // die Initiative selbst: Entwurf 0 oder ohne Nummer
  assert.equal(initOf({ businessType: pi, draft: { number: 0, title: null } }), 'parlInit')
  assert.equal(initOf({ businessType: pi, draft: { number: null, title: null } }), 'parlInit')
  assert.equal(initOf({ businessType: bt('STANDESINITIATIVE'), draft: { number: 0, title: null } }), 'cantonInit')
  // 22.405 Entwurf 1: Vorlage der Kommission mit Schlussabstimmung, «angenommen» statt «Folge gegeben»
  assert.equal(initOf({ businessType: pi, draft: { number: 1, title: null } }), null)
  assert.equal(initOf({ businessType: bt('STANDESINITIATIVE'), draft: { number: 2, title: null } }), null)
  assert.equal(initOf({ businessType: bt('MOTION'), draft: { number: 0, title: null } }), null)
  // Satz für Vorleser: Vorlage zur Initiative nach Abstimmung ohne «Folge»
  const voted = { council: 'nr', basis: 'vote', class: 'adopted', businessType: pi, vote: { voteType: 'other' } }
  assert.equal(decisionSay({ ...voted, draft: { number: 0, title: null } }).via, 'parlInit')
  assert.equal(decisionSay({ ...voted, draft: { number: 1, title: null } }).via, 'vote')
  assert.equal(decisionSay({ ...voted, draft: { number: 1, title: null }, vote: { voteType: 'final' } }).via, 'final')
})

test('Volksinitiative: Bundesbeschluss dazu heisst «Empfehlung beschlossen», nie «angenommen» (Review R4)', () => {
  const yes = { initiativeDecree: true }
  assert.deepEqual(decreeWord(yes, { final: null, cls: 'adopted' }), { k: 'adopted', final: false })
  assert.deepEqual(decreeWord(yes, { final: null, cls: 'rejected' }), { k: 'rejected', final: false })
  // Schlussentscheid der Folge vor der Klasse
  assert.deepEqual(decreeWord(yes, { final: 'adopted', cls: 'rejected' }), { k: 'adopted', final: true })
  assert.deepEqual(decreeWord(yes, { final: 'rejected', cls: 'adopted' }), { k: 'rejected', final: true })
  // «Räte einig», «noch nicht einig», «noch offen»: die gewöhnlichen Wörter
  for (const s of [{ final: null, cls: 'agreed' }, { final: null, cls: 'difference' }, { final: 'pending', cls: 'adopted' }]) assert.equal(decreeWord(yes, s), null)
  // kein Bundesbeschluss zu einer Volksinitiative, oder das Feld fehlt (Format bis Regeln 0.19.0): wie bisher
  assert.equal(decreeWord({ initiativeDecree: false }, { final: null, cls: 'adopted' }), null)
  assert.equal(decreeWord({}, { final: 'adopted', cls: 'adopted' }), null)
  // das Feld ist keine Pflicht: Karten und Einträge ohne es bleiben gültig, mit ihm auch
  assert.ok(cardComplete(decision()))
  assert.ok(cardComplete(decision({ initiativeDecree: true })))
  // in den Listen bleiben die Einträge in ihrer Gruppe
  const rows = [{ ...item({ class: 'adopted' }), initiativeDecree: true }, { ...item({ businessId: 2, class: 'rejected' }), initiativeDecree: true }]
  assert.deepEqual(alsoGroups(rows, new Map()).map((x) => [x.key, x.items.length]), [['adopted', 1], ['rejected', 1]])
})

test('Tag mit Schlussabstimmungen: finals des Tages gilt vor class, für Clip, Schlagzeilen und Listen (Review R7)', () => {
  // 18.12.2026, 26.051 Entwurf 1: Nationalrat lehnt in der Schlussabstimmung ab (44:151), Ständerat nimmt an (25:18)
  const d1 = { number: 1, title: null }
  const fin = finalItem({
    businessId: 20260051,
    number: '26.051',
    draft: d1,
    result: 'rejected',
    councils: { nr: { date: '2026-12-18', basis: 'vote', class: 'rejected', vote: { yes: 44, no: 151, outcome: 'rejected', against: [] } }, sr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote: { yes: 25, no: 18, outcome: 'accepted', against: [] } } },
  })
  const nr = decision({ council: 'nr', businessId: 20260051, number: '26.051', draft: d1, basis: 'vote', class: 'rejected', nextStep: null })
  const sr = decision({ council: 'sr', businessId: 20260051, number: '26.051', draft: d1, basis: 'vote', class: 'adopted', nextStep: null })
  const other = decision({ council: 'nr', businessId: 20250065, number: '25.065', draft: d1, basis: 'vote', class: 'adopted', nextStep: null })
  const also = { type: 'alsoDecided', scope: 'day', items: alsoItems(4) }
  const card = { type: 'finals', scope: 'day', items: [fin], summary: { adopted: 0, rejected: 1, pending: 0 } }
  assert.ok(cardComplete(card))
  const head = (c) => ({ council: c.council, businessId: c.businessId, draft: c.draft.number, class: c.class })
  const overview = overviewDay({ headlines: [nr, sr, other].map(head) })
  const stack = { kind: 'day', date: '2026-12-18', cards: [overview, nr, sr, other, card, also] }
  const finals = finalsOf(stack)
  // beide Clips desselben Entwurfs tragen das Ergebnis des Schlussentscheids, ohne Stern, je mit ihrem Rat
  for (const c of [nr, sr]) {
    const shown = decisionShown(c, finals)
    assert.deepEqual([shown.source, shown.final, shown.star], ['final', 'rejected', false])
    // Tag der Abstimmung: der Tag der Folge (date fehlt in Tageskarten)
    assert.deepEqual(shown.of, { council: c.council, date: null })
    // Fuss: «Stand ‹Tag›» statt «Wie es weitergeht», je Rat seine Schlussabstimmung
    assert.deepEqual(decisionNext(c, finalFor(finals, c)), { title: 'status', say: { k: 'final', result: 'rejected', open: [] }, arcs: { nr: 'no', sr: 'yes' } })
    // Bundesbeschluss zu einer Volksinitiative: «hat entschieden», nie «hat angenommen» ohne das Wort «Empfehlung»
    assert.deepEqual(decisionNext({ ...c, initiativeDecree: true }, finalFor(finals, c)).arcs, { nr: 'done', sr: 'done' })
  }
  // ohne Schlussentscheid bleibt der Tagesclip bei class und «Wie es weitergeht»
  const plain = decisionShown(other, finals)
  assert.deepEqual([plain.source, plain.final, plain.cls, plain.star, plain.of], ['class', null, 'adopted', true, null])
  assert.equal(decisionNext(other, finalFor(finals, other)).title, 'next')
  // Schlagzeilen: derselbe Schlussentscheid steht einmal, die übrigen bleiben
  assert.equal(headlineCards(overview, stack.cards).length, 3)
  assert.deepEqual(headlinesShown(overview, stack.cards, finals).map((h) => [h.card.council, h.card.number, h.shown.final]), [['nr', '26.051', 'rejected'], ['nr', '25.065', null]])
  assert.equal(headlinesShown(overview, stack.cards, new Map()).length, 3)
  // Zeile der Liste des Tages: finals schlägt class
  assert.equal(itemState({ ...item({ businessId: 20260051, draft: d1, class: 'adopted', basis: 'vote' }) }, finals).final, 'rejected')
  // Clips des Tages: finals nach den Entscheiden, vor «Ebenfalls entschieden»; die Zeit reicht bis 45 s
  assert.deepEqual(viewCards(stack).map((c) => c.type), ['overview', 'decision', 'decision', 'decision', 'finals', 'alsoDecided', 'outro'])
  const hall = stack.cards.map((c) => (c.type === 'decision' ? { ...c, vote: hallVote } : c))
  const plan = clipPlan({ ...stack, cards: hall })
  assert.deepEqual(plan.clips.map((c) => c.kind), ['overview-day', 'decision', 'decision', 'decision', 'finals', 'list', 'outro'])
  assert.ok(plan.ms <= CLIP_BUDGET_MS.day, String(plan.ms))
  assert.ok(plan.clips.every((c) => c.ms > 0))
  // zwölf Schlussentscheide wie am 18.12.2026: Es fällt kein Clip weg; was nicht passt, kürzt zuerst Standzeit, Raffung und Fenster
  const twelve = { ...card, items: Array.from({ length: 12 }, (_, i) => finalItem({ businessId: 3000 + i })), summary: { adopted: 12, rejected: 0, pending: 0 } }
  const full = clipPlan({ ...stack, cards: hall.map((c) => (c.type === 'finals' ? twelve : c)) })
  assert.equal(full.clips.length, 7)
  assert.ok(full.ms <= CLIP_BUDGET_MS.day + 40, String(full.ms))
})

test('Langer Kurzname: Schriftstufe kleiner statt Kürzung (Review R11)', () => {
  assert.equal(longName('Bundesgesetz über die Arbeitsbedingungen in der Pflege'), true)
  assert.equal(longName('Arbeitsbedingungen'), true)
  assert.equal(longName('Bilaterale III'), false)
  assert.equal(longName('Voranschlag 2027'), false)
})

// --- Clip-Feed (30.12.2026) -----------------------------------------------------------------------

const NEW_RULES = { quietBelow: 5, scaleDigits: 2, maxDecisions: 3, maxWeekDecisions: 5, maxSessionDecisions: 5 }
const overviewDay = (extra = {}) => ({ type: 'overview', scope: 'day', sittingDay: 8, week: 2, weeks: 3, councils: { nr: { sitting: true }, sr: { sitting: true } }, headlines: [], ...extra })
const overviewSpan = (scope, extra = {}) => ({
  type: 'overview',
  scope,
  sittingDay: 12,
  week: 3,
  weeks: 3,
  days: 5,
  from: '2026-12-14',
  decided: 81,
  councils: { nr: { sitting: true, days: 5, votes: 220 }, sr: { sitting: true, days: 5, votes: 83 } },
  headlines: [],
  ...extra,
})
const hallVote = vote([g('S', 40, 0, 'yes'), g('V', 0, 60, 'no')], { yes: 120, no: 70, outcome: 'accepted' }, ['V'])
const finalItem = (extra = {}) => ({
  businessId: 20260023,
  number: '26.023',
  title: T('Paket'),
  draft: { number: 9, title: null },
  businessType: bt('GESCHAEFTDESBUNDESRA'),
  councils: { nr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote: { yes: 120, no: 70, outcome: 'accepted', against: ['V'] } }, sr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote: { yes: 40, no: 3, outcome: 'accepted', against: [] } } },
  result: 'adopted',
  ...extra,
})
const alsoItems = (n) => Array.from({ length: n }, (_, i) => ({ ...item({ businessId: 1000 + i, number: `26.${100 + i}`, class: 'adopted' }), vote: null }))
const wholeDay = { type: 'wholeDay', scope: 'day', councils: { nr: { businessId: 5, number: '26.041', title: T('Voranschlag 2027'), votes: 34, debateDay: 2, closest: null } } }

test('Formate: Wochen nur mit rules.maxWeekDecisions, ältere Dateien bleiben lesbar', () => {
  const stacks = [
    { id: '2026-12-18', kind: 'day', date: '2026-12-18', cards: [overviewDay()] },
    { id: 'week-3', kind: 'week', week: 3, date: '2026-12-18', cards: [overviewSpan('week')] },
    { id: 'week-x', kind: 'week', week: 2, date: '2026-12-10', cards: [overviewSpan('week')] },
    { id: 'sofar', kind: 'sofar', date: '2026-12-18', cards: [overviewSpan('sofar')] },
  ]
  const file = (rules) => ({ kind: 'stories', sessionId: 5216, rulesVersion: '0.20.0', rules, councils: {}, stacks })
  assert.equal(weeksFormat({ rules: NEW_RULES }), true)
  assert.equal(weeksFormat({ rules: RULES }), false)
  // neues Format: Wochenfolge mit passender Kennung, die mit falscher Kennung fällt weg
  assert.deepEqual(storiesOf(file(NEW_RULES)).stacks.map((s) => s.id), ['2026-12-18', 'week-3', 'sofar'])
  // altes Format (erkannt an den Regeln, nicht an rulesVersion): keine Wochen
  assert.deepEqual(storiesOf(file(RULES)).stacks.map((s) => s.id), ['2026-12-18', 'sofar'])
  assert.equal(cardComplete({ type: 'finals', scope: 'week', items: [finalItem()], summary: { adopted: 1, rejected: 0, pending: 0 } }), true)
  assert.equal(cardComplete({ type: 'finals', scope: 'week', items: [finalItem()] }), false)
})

test('Poster und Tafel: Tag, Woche, Session; ausserhalb der Session umgekehrt; fehlende Folgen fehlen', () => {
  const day = (id, week) => ({ id, kind: 'day', date: id, cards: [overviewDay({ week })] })
  const stories = {
    stacks: [day('2026-12-08', 2), day('2026-12-07', 2), day('2026-12-01', 1), { id: 'week-2', kind: 'week', week: 2, date: '2026-12-08', cards: [] }, { id: 'week-1', kind: 'week', week: 1, date: '2026-12-03', cards: [] }, { id: 'sofar', kind: 'sofar', date: '2026-12-08', cards: [] }],
  }
  assert.deepEqual(entryPosters(stories, true).map((s) => s.id), ['2026-12-08', 'week-2', 'sofar'])
  assert.deepEqual(entryPosters(stories, false).map((s) => s.id), ['sofar', 'week-2', '2026-12-08'])
  const old = { stacks: stories.stacks.filter((s) => s.kind !== 'week') }
  assert.deepEqual(entryPosters(old, true).map((s) => s.id), ['2026-12-08', 'sofar'])
  assert.deepEqual(stacksOf(old, 'week'), [])
  // Tafel: je Woche die Wochenfolge und ihre Tage in Zeitfolge; ohne Wochenfolge nur die Tage
  assert.deepEqual(boardWeeks(stories).map((w) => [w.week, w.stack?.id ?? null, w.days.map((d) => d.id)]), [
    [1, 'week-1', ['2026-12-01']],
    [2, 'week-2', ['2026-12-07', '2026-12-08']],
  ])
  assert.deepEqual(boardWeeks(old).map((w) => [w.week, w.stack]), [[1, null], [2, null]])
  const s = { status: 'provisional', start: '2026-11-30', end: '2026-12-18' }
  assert.equal(isRunning(s, '2026-12-12'), true)
  assert.equal(isRunning(s, '2026-12-19'), false)
  assert.equal(isRunning({ ...s, status: 'final' }, '2026-12-12'), false)
})

test('Clips einer Folge: Schluss immer, Häufigste Mehrheit nur in der Session', () => {
  const pattern = { type: 'pattern', scope: 'day', councils: {} }
  const day = { kind: 'day', cards: [overviewDay(), decision({ vote: hallVote }), pattern] }
  assert.deepEqual(viewCards(day).map((c) => c.type), ['overview', 'decision', 'outro'])
  assert.deepEqual(viewCards({ kind: 'sofar', cards: [overviewSpan('sofar'), pattern] }).map((c) => c.type), ['overview', 'pattern', 'outro'])
  assert.deepEqual(viewCards(day).at(-1), { type: 'outro', scope: 'day' })
  assert.equal(majoritySide(hallVote), 'yes')
  assert.equal(majoritySide(vote([], { yes: 1, no: 1, outcome: 'undetermined' }, [])), null)
})

test('Auftakt nie leer: Rückfall, wenn Felder fehlen oder die Datei älter ist', () => {
  assert.equal(overviewKind(overviewDay()), 'overview-day')
  assert.equal(overviewKind(overviewSpan('week')), 'overview-week')
  assert.equal(overviewKind(overviewSpan('sofar')), 'overview-session')
  // alte Datei: Auftakt der Session ohne days, from, decided, votes
  const old = { type: 'overview', scope: 'sofar', sittingDay: 8, week: 2, weeks: 3, councils: { nr: { sitting: true }, sr: { sitting: true } } }
  assert.equal(overviewKind(old), 'overview-fallback')
  assert.equal(cardComplete(old), true)
  for (const missing of ['days', 'from', 'decided']) assert.equal(overviewKind(overviewSpan('week', { [missing]: undefined })), 'overview-fallback')
  assert.equal(overviewKind(overviewSpan('sofar', { councils: { nr: { sitting: true, days: 5 }, sr: { sitting: true, days: 5, votes: 83 } } })), 'overview-fallback')
  // der Rückfall hat seine eigene Zeit, die Folge bleibt vollständig
  const plan = clipPlan({ kind: 'sofar', cards: [old] })
  assert.deepEqual(plan.clips.map((c) => [c.kind, c.ms]), [['overview-fallback', 4500], ['outro', 2000]])
})

test('Schlussentscheide vor dem Stand: Entscheid-Clip und Zeile zeigen result statt status', () => {
  const fin = finalItem()
  const stack = { cards: [{ type: 'finals', scope: 'week', items: [fin], summary: { adopted: 1, rejected: 0, pending: 0 } }] }
  const finals = finalsOf(stack)
  const status = { class: 'difference', council: 'sr', date: '2026-12-16', nextStep: 'backToOther' }
  const card = decision({ scope: 'week', date: '2026-12-15', class: 'adopted', nextStep: 'otherCouncil', status })
  assert.equal(finalFor(finals, card), fin)
  // im Stapel mit finals: Ergebnis der Schlussabstimmung, beide Räte entschieden, kein offener Rat
  assert.deepEqual(decisionNext(card, finalFor(finals, card)), { title: 'status', say: { k: 'final', result: 'adopted', open: [] }, arcs: { nr: 'yes', sr: 'yes' } })
  // ohne Eintrag in finals: der Stand am Ende des Zeitraums (Rat und Schritt aus status)
  assert.deepEqual(decisionNext(card, null), { title: 'status', say: { k: 'backToOther', other: 'nr' }, arcs: { sr: 'done', nr: 'next' } })
  // anderer Entwurf desselben Geschäfts: kein Schlussentscheid
  assert.equal(finalFor(finals, decision({ draft: { number: 1, title: null } })), null)
  // am Tag ohne Schlussentscheid im Tagesstapel gilt die Karte selbst (mit finals des Tages: eigener Test)
  assert.deepEqual(decisionNext(decision({ nextStep: 'otherCouncil', class: 'adopted' }), null), { title: 'next', say: { k: 'otherCouncil', other: 'sr' }, arcs: { nr: 'done', sr: 'next' } })
  assert.deepEqual(decisionNext(decision({ basis: 'vote', class: 'adopted', nextStep: null })), { title: 'next', say: { k: 'pending' }, arcs: { nr: 'voted', sr: 'none' } })
  assert.deepEqual(decisionNext(decision({ class: 'adopted', nextStep: null })).arcs, { nr: 'done', sr: 'earlier' })
  assert.deepEqual(decisionNext(decision({ class: 'rejected', nextStep: null })).arcs, { nr: 'done', sr: 'none' })
  // Zeile der Liste: finals schlägt status, ohne Stern
  const row = { ...item({ council: 'nr', businessId: 20260023, draft: { number: 9, title: null }, class: 'adopted', basis: 'vote' }), date: '2026-12-15', status }
  assert.deepEqual(itemState(row, finals), { final: 'adopted', cls: 'adopted', star: false, council: null, date: null, next: null })
  assert.equal(itemState(row, new Map()).cls, 'difference')
  assert.equal(itemState(row, new Map()).next, 'backToOther')
  // Gruppen: angenommen, abgelehnt, noch offen; ein offener Schlussentscheid steht unter «noch offen»
  const open = { ...row, businessId: 7, status: null }
  assert.deepEqual(alsoGroups([row, open], new Map()).map((x) => [x.key, x.items.length]), [['adopted', 1], ['open', 1]])
  assert.deepEqual(alsoGroups([row], finals).map((x) => x.key), ['adopted'])
  assert.deepEqual(finalsGroups({ items: [fin, finalItem({ result: 'pending' }), finalItem({ result: 'rejected' })] }).map((x) => x.key), ['adopted', 'rejected', 'open'])
  assert.equal(listRows(finalsGroups({ items: [fin, finalItem({ result: 'pending' })] })), 4)
})

// Wintersession 2026, Woche 3 und Session: class der Karte ist der Entscheid des Rats an seinem Tag, gross
// steht der Stand am Ende des Zeitraums
const weekCard = (extra = {}) => decision({ scope: 'week', draft: { number: 1, title: T('Bundesbeschluss Ia über den Voranschlag') }, date: '2026-12-14', class: 'difference', nextStep: 'backToOther', status: null, yesMeans: 'adopt', vote: hallVote, ...extra })

test('Ergebnis in Woche und Session: Schlussentscheid vor Stand vor Klasse, am Tag ohne Schlussentscheid die Klasse', () => {
  const none = new Map()
  const agreed = { class: 'agreed', council: 'sr', date: '2026-12-15', nextStep: 'agreed' }
  // (b) 26.041: Nationalrat am 14.12. «noch nicht einig», Ständerat stimmt am 15.12. zu: gross «Räte einig»
  const moved = decisionShown(weekCard({ status: agreed }), none)
  assert.deepEqual([moved.source, moved.final, moved.cls, moved.star, moved.council, moved.date, moved.next], ['status', null, 'agreed', false, 'sr', '2026-12-15', 'agreed'])
  assert.equal(decisionSign(moved.cls), 'agreed')
  // (a) 26.051: Schlussabstimmung abgelehnt, der Stand kennt sie nicht (agreed vom 8.12.): result gilt, ohne Stern
  const fin = finalItem({ draft: { number: 1, title: null }, result: 'rejected' })
  const finals = finalsOf({ cards: [{ type: 'finals', scope: 'week', items: [fin], summary: { adopted: 0, rejected: 1, pending: 0 } }] })
  const lost = weekCard({ date: '2026-12-18', basis: 'vote', class: 'rejected', nextStep: null, status: { class: 'agreed', council: 'nr', date: '2026-12-08', nextStep: 'agreed' } })
  const closed = decisionShown(lost, finals)
  assert.deepEqual([closed.source, closed.final, closed.star, closed.next], ['final', 'rejected', false, null])
  // (a) vor (b): auch ein amtlicher Kandidat mit jüngerem Stand zeigt das Ergebnis der Schlussabstimmungen
  assert.deepEqual([decisionShown(weekCard({ status: agreed }), finals).source, decisionShown(weekCard({ status: agreed }), finals).final], ['final', 'rejected'])
  // ohne Eintrag in finals gälte die Abstimmung des Kandidaten (jünger als der Stand), nie der ältere Stand «einig»
  assert.deepEqual([decisionShown(lost, none).source, decisionShown(lost, none).cls, decisionShown(lost, none).star], ['class', 'rejected', true])
  // anderer Entwurf desselben Geschäfts: kein Schlussentscheid
  assert.equal(decisionShown(weekCard({ draft: { number: 2, title: null }, status: agreed }), finals).source, 'status')
  // (c) ohne Stand: die Klasse des Kandidaten
  const plain = decisionShown(weekCard(), none)
  assert.deepEqual([plain.source, plain.cls, plain.star], ['class', 'difference', false])
  // (c) Kandidat nach Abstimmung, jünger als der letzte amtliche Beschluss: Klasse der Abstimmung mit Hinweis
  const voted = decisionShown(weekCard({ basis: 'vote', class: 'adopted', nextStep: null, status: { class: 'difference', council: 'sr', date: '2026-12-08', nextStep: 'backToOther' } }), none)
  assert.deepEqual([voted.source, voted.cls, voted.star], ['class', 'adopted', true])
  // Tagesclips bleiben ohne Schlussentscheid im Tagesstapel bei class, auch mit status daneben
  const day = decisionShown(decision({ draft: { number: 1, title: null }, class: 'difference', status: agreed }), none)
  assert.deepEqual([day.source, day.final, day.cls, day.of], ['class', null, 'difference', null])
  assert.equal(decisionShown(decision({ basis: 'vote', class: 'adopted' }), none).star, true)
})

test('Zeile zur Abstimmung: Rat und Tag des Kandidaten, sobald das Ergebnis nicht von dort stammt', () => {
  const none = new Map()
  const of = (extra, finals = none) => decisionShown(weekCard(extra), finals).of
  // Stand vom anderen Rat, von einem späteren Tag oder mit anderer Klasse: Zeile mit Rat und Tag der Abstimmung
  assert.deepEqual(of({ status: { class: 'agreed', council: 'sr', date: '2026-12-15', nextStep: 'agreed' } }), { council: 'nr', date: '2026-12-14' })
  assert.deepEqual(of({ status: { class: 'difference', council: 'nr', date: '2026-12-16', nextStep: 'backToOther' } }), { council: 'nr', date: '2026-12-14' })
  assert.deepEqual(of({ status: { class: 'agreed', council: 'nr', date: '2026-12-14', nextStep: 'agreed' } }), { council: 'nr', date: '2026-12-14' })
  // Beschluss ohne Rat: der Stand gilt, die Zeile steht
  assert.deepEqual(of({ status: { class: 'agreed', council: null, date: '2026-12-15', nextStep: null } }), { council: 'nr', date: '2026-12-14' })
  // Stand ist der Entscheid des Kandidaten selbst: keine Zeile, der Kopf nennt Rat und Tag
  assert.equal(of({ status: { class: 'difference', council: 'nr', date: '2026-12-14', nextStep: 'backToOther' } }), null)
  assert.equal(of({}), null)
  assert.equal(of({ basis: 'vote', class: 'adopted', status: null }), null)
  // Schlussentscheid: das Ergebnis stammt aus beiden Räten, die Abstimmung darunter ist die eines Rats
  const fin = finalItem({ draft: { number: 1, title: null } })
  const finals = finalsOf({ cards: [{ type: 'finals', scope: 'sofar', items: [fin], summary: { adopted: 1, rejected: 0, pending: 0 } }] })
  assert.deepEqual(of({ date: '2026-12-18', basis: 'vote', class: 'adopted' }, finals), { council: 'nr', date: '2026-12-18' })
  // am Tag nur mit einem Schlussentscheid im Tagesstapel
  assert.equal(decisionShown(decision({ draft: { number: 1, title: null } }), none).of, null)
})

test('Fuss eines Schlussentscheids: endgültig ohne nächsten Schritt, offen mit dem Rat, der fehlt', () => {
  const card = weekCard({ date: '2026-12-18', basis: 'vote', class: 'adopted', nextStep: null })
  const nr = finalItem().councils.nr
  for (const result of ['adopted', 'rejected']) assert.deepEqual(decisionNext(card, finalItem({ result })).say, { k: 'final', result, open: [] })
  // abgelehnt: bei den Räten steht, wer in der Schlussabstimmung ablehnte (ein Rat genügt)
  const no = { ...nr, class: 'rejected' }
  assert.deepEqual(decisionNext(card, finalItem({ result: 'rejected', councils: { nr: no, sr: finalItem().councils.sr } })).arcs, { nr: 'no', sr: 'yes' })
  assert.deepEqual(decisionNext(card, finalItem({ result: 'rejected', councils: { nr: no, sr: no } })).arcs, { nr: 'no', sr: 'no' })
  // offen: nur der Nationalrat hat im Zeitraum eine Schlussabstimmung
  assert.deepEqual(decisionNext(card, finalItem({ result: 'pending', councils: { nr } })), { title: 'status', say: { k: 'final', result: 'pending', open: ['sr'] }, arcs: { nr: 'yes', sr: 'none' } })
  // offen, weil die Klasse eines Rats nicht bestimmbar ist: kein Rat fehlt, dieser Rat «hat abgestimmt»
  const unclear = finalItem({ result: 'pending', councils: { nr, sr: { ...finalItem().councils.sr, class: null } } })
  assert.deepEqual(decisionNext(card, unclear), { title: 'status', say: { k: 'final', result: 'pending', open: [] }, arcs: { nr: 'yes', sr: 'voted' } })
  // sonst folgt der Fuss dem Stand (status.nextStep), nicht der Karte
  const status = { class: 'agreed', council: 'sr', date: '2026-12-15', nextStep: 'agreed' }
  assert.deepEqual(decisionNext(weekCard({ status })), { title: 'status', say: { k: 'agreed' }, arcs: { nr: 'done', sr: 'done' } })
})

test('Entscheid ohne Abstimmungsobjekt in Woche und Session: Ergebnis, Zeile und beide Räte mit Stand', () => {
  // 26.042 in einer früheren Auswahl: Nationalrat am 16.12. ohne massgebliche Abstimmung, Ständerat stimmt am selben Tag zu
  const card = weekCard({ scope: 'sofar', date: '2026-12-16', vote: null, yesMeans: null, effort: 1, status: { class: 'agreed', council: 'sr', date: '2026-12-16', nextStep: 'agreed' } })
  assert.equal(cardComplete(card), true)
  const shown = decisionShown(card, new Map())
  // Ergebnis und Zeichen aus dem Stand, Rat und Tag der Abstimmungen als Zeile
  assert.deepEqual([shown.source, shown.cls, decisionSign(shown.cls)], ['status', 'agreed', 'agreed'])
  assert.deepEqual(shown.of, { council: 'nr', date: '2026-12-16' })
  // Zeile «Vorlage» steht, sobald der Entwurf anders heisst als das Geschäft
  assert.equal(listDraft(card.draft.title.de, card.title.de), true)
  // Fuss: Satz zum Stand und ein Zustand für jeden Rat, keiner ohne Angabe
  const next = decisionNext(card)
  assert.deepEqual(next, { title: 'status', say: { k: 'agreed' }, arcs: { nr: 'done', sr: 'done' } })
  // eigener Ablauf ohne Halbrund: Zeile, Kästchen, Stand und beide Räte haben ihren Beginn
  const clip = clipPlan({ kind: 'sofar', cards: [card] }).clips[0]
  assert.equal(clip.kind, 'decision-novote')
  for (const phase of ['word', 'name', 'sub', 'key', 'hall', 'score', 'next', 'arc-nr', 'arc-sr']) assert.match(clip.vars[`--t-${phase}`], /^\d+(\.\d+)?ms$/, phase)
  // ohne Stand und ohne Abstimmung bleibt der Entscheid des Tages, mit dem Rat am Zug
  const alone = weekCard({ vote: null, status: null })
  assert.deepEqual([decisionShown(alone, new Map()).cls, decisionShown(alone, new Map()).of], ['difference', null])
  assert.deepEqual(decisionNext(alone).arcs, { nr: 'done', sr: 'next' })
})

test('Schlussentscheide: Klasse eines Rats kann fehlen, die Abstimmung nie', () => {
  const sr = finalItem().councils.sr
  const card = (councils, result = 'pending') => ({ type: 'finals', scope: 'week', items: [finalItem({ councils, result })], summary: { adopted: 0, rejected: 0, pending: 1 } })
  // class null: aus der Schlussabstimmung nicht bestimmbar, die Karte bleibt
  assert.equal(cardComplete(card({ nr: { date: '2026-12-18', basis: 'official', class: null, vote: sr.vote }, sr })), true)
  // ohne Abstimmung ist es kein Schlussentscheid
  assert.equal(cardComplete(card({ nr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote: null }, sr })), false)
  assert.equal(cardComplete(card({ nr: { date: '2026-12-18', basis: 'vote', class: 'unbekannt', vote: sr.vote }, sr })), false)
  // die Zeile zeigt dann nur die Stimmen, kein Ergebnis
  assert.equal(scoreMode(null, undefined, 'accepted'), 'bare')
  assert.equal(scoreMode('adopted', undefined, 'accepted'), 'normal')
  // offen bleibt offen, in der Gruppe «noch offen»
  assert.deepEqual(finalsGroups(card({ nr: { ...sr, class: null }, sr })).map((x) => x.key), ['open'])
})

test('clipPlan: Grunddauern, Phasen als Variablen, Rechenbeispiel der Spec (48 600 auf 45 000)', () => {
  const dec = decision({ vote: hallVote })
  const cards = [overviewDay(), dec, dec, dec, wholeDay, { type: 'alsoDecided', scope: 'day', items: alsoItems(20) }]
  const base = clipPlan({ kind: 'sofar', cards })
  // 20 Zeilen und ein Zwischentitel: Schritt 8000 / 21, Fenster 8000
  assert.deepEqual(base.clips.map((c) => [c.kind, c.ms]), [['overview-day', 5000], ['decision', 8000], ['decision', 8000], ['decision', 8000], ['wholeDay', 6000], ['list', 11600], ['outro', 2000]])
  assert.equal(base.ms, 48600)
  assert.equal(base.clips[1].vars['--t-hall'], '1500ms')
  assert.equal(base.clips[1].vars['--w-hall'], '2800ms')
  assert.equal(base.clips[1].vars['--clip-ms'], '8000ms')
  assert.equal(base.clips[5].vars['--n-rows'], '21')
  // Tag: 3600 zu viel, Schritt 1 kürzt die sechs Standzeiten um je 600 auf 400, k bleibt 1
  const day = clipPlan({ kind: 'day', cards })
  assert.equal(day.budget, CLIP_BUDGET_MS.day)
  assert.equal(day.ms, 45000)
  assert.deepEqual(day.clips.map((c) => c.hold), [400, 400, 400, 400, 400, 400, 0])
  assert.ok(day.clips.every((c) => c.k === 1))
  assert.equal(day.clips[1].vars['--t-hall'], '1500ms')
  assert.equal(day.clips[1].ms, 7400)
  assert.equal(planSeconds(day), 45)
  assert.equal(planSeconds({ ms: 1000 }), 5)
  assert.equal(planSeconds({ ms: 71140 }), 70)
})

test('clipPlan: Kürzung in Stufen, es fällt nie ein Clip weg', () => {
  const dec = decision({ vote: hallVote })
  const also = { type: 'alsoDecided', scope: 'day', items: alsoItems(20) }
  // Stufe 2: Standzeit am Minimum, dann raffen (Beginnzeiten und Fenster mal k)
  const four = clipPlan({ kind: 'day', cards: [overviewDay(), dec, dec, dec, dec, also] })
  assert.ok(four.clips.every((c) => c.kind === 'outro' || c.hold === CLIP_HOLD_MIN_MS))
  assert.ok(four.clips[0].k < 1 && four.clips[0].k > CLIP_K_MIN)
  assert.ok(Math.abs(four.ms - 45000) <= 40)
  assert.equal(four.clips[1].vars['--t-hall'], `${Math.round(1500 * four.clips[0].k * 100) / 100}ms`)
  // Stufe 3 und 4: k am Minimum, Fenster der Liste gekürzt, die Folge läuft länger als die Obergrenze
  const many = clipPlan({ kind: 'day', cards: [overviewDay(), dec, dec, dec, dec, dec, dec, dec, dec, also] })
  assert.equal(many.clips.length, 11)
  assert.ok(many.clips.every((c) => c.k === CLIP_K_MIN))
  assert.ok(many.ms > many.budget)
  const list = many.clips.at(-2)
  // Fenster der Zeilen an der Untergrenze: 4000 · k, auf 21 Zeilen verteilt
  assert.equal(list.vars['--w-rows'], `${Math.round(((4000 * CLIP_K_MIN) / 21) * 100) / 100}ms`)
  // Ergebnis auf 10 ms gerundet
  assert.ok(many.clips.every((c) => c.ms % 10 === 0))
  // Woche und Session haben mehr Zeit
  assert.ok(CLIP_BUDGET_MS.day < CLIP_BUDGET_MS.week && CLIP_BUDGET_MS.week < CLIP_BUDGET_MS.sofar)
})

test('Feed: ein Clip spielt einmal, nie von selbst weiter; ohne Bewegung spielt nichts', () => {
  let s = feedStart(0, false)
  assert.equal(clipState(s, 0), 'playing')
  assert.equal(clipState(s, 1), null)
  // Menü oder Blatt offen: der Lauf ruht, ohne den Zustand zu ändern
  assert.equal(clipState(s, 0, true), 'paused')
  s = feedReducer(s, { t: 'toggle' })
  assert.equal(clipState(s, 0), 'paused')
  s = feedReducer(s, { t: 'toggle' })
  s = feedReducer(s, { t: 'ended', i: 0 })
  // Ende: Endbild, der Feed bleibt auf dem Clip stehen
  assert.equal(s.idx, 0)
  assert.equal(clipState(s, 0), 'ended')
  // Antippen auf dem Endbild spielt von vorn (neuer Schlüssel der Bühne)
  s = feedReducer(s, { t: 'toggle' })
  assert.equal(clipState(s, 0), 'playing')
  assert.equal(s.gens[0], 1)
  // verlassen: endet sofort auf dem Endbild; der neue Clip spielt zum ersten Mal
  s = feedReducer(s, { t: 'at', i: 1 })
  assert.equal(clipState(s, 0), 'ended')
  assert.equal(clipState(s, 1), 'playing')
  assert.equal(s.moved, true)
  // zurück zu einem gespielten Clip: Endbild, kein zweiter Lauf von selbst
  s = feedReducer(s, { t: 'at', i: 0 })
  assert.equal(clipState(s, 0), 'ended')
  assert.equal(clipState(s, 1), 'ended')
  // «ended» eines Clips, der nicht läuft, ändert nichts
  assert.equal(feedReducer(s, { t: 'ended', i: 1 }), s)
  // neue Folge: von vorn
  assert.deepEqual(feedReducer(s, { t: 'open', i: 0, still: false }), feedStart(0, false))
  // «Bewegung reduzieren»: nie ein Lauf, Antippen ändert nichts, besuchte Clips gelten als gesehen
  let r = feedStart(0, true)
  assert.equal(clipState(r, 0), 'ended')
  assert.equal(feedReducer(r, { t: 'toggle' }), r)
  r = feedReducer(r, { t: 'at', i: 2 })
  assert.deepEqual(r.played, [0, 2])
  assert.equal(r.run, null)
})

test('Feed: Sprung über mehrere Clips (Pos1, Ende, «Alle Clips») lässt die Clips dazwischen ungespielt (Review R2)', () => {
  // Clip 0 ist zu Ende, «Ende» springt zu Clip 5; der Feed gleitet über 1 bis 4
  let s = feedReducer(feedStart(0, false), { t: 'ended', i: 0 })
  s = feedReducer(s, { t: 'go', i: 5 })
  assert.equal(s.jump, 5)
  for (const i of [1, 2, 3, 4]) s = feedReducer(s, { t: 'at', i })
  assert.equal(s.idx, 0)
  assert.deepEqual(s.played, [0])
  assert.equal(s.run, null)
  // am Ziel: Der Clip wird aktiv und spielt; dazwischen gilt keiner als gespielt
  s = feedReducer(s, { t: 'at', i: 5 })
  assert.deepEqual([s.idx, s.jump, clipState(s, 5)], [5, null, 'playing'])
  assert.deepEqual(s.played, [0])
  // danach von Hand zu Clip 3: Er spielt zum ersten Mal von selbst
  s = feedReducer(s, { t: 'at', i: 3 })
  assert.equal(clipState(s, 3), 'playing')
  assert.equal(clipState(s, 5), 'ended')
  // Sprung während eines laufenden Clips: Er läuft weiter, bis das Ziel erreicht ist, und endet dann auf dem Endbild
  let p = feedReducer(feedStart(1, false), { t: 'go', i: 4 })
  p = feedReducer(p, { t: 'at', i: 2 })
  assert.equal(clipState(p, 1), 'playing')
  p = feedReducer(p, { t: 'at', i: 4 })
  assert.deepEqual(p.played, [1])
  assert.equal(clipState(p, 2), null)
  // eigene Geste unterwegs (Wischen, Rad): kein Sprung mehr, der nächste aktive Clip zählt wieder
  let f = feedReducer(feedStart(0, false), { t: 'go', i: 5 })
  f = feedReducer(f, { t: 'free' })
  assert.equal(f.jump, null)
  f = feedReducer(f, { t: 'at', i: 2 })
  assert.deepEqual([f.idx, clipState(f, 2)], [2, 'playing'])
  // Ziel ist der aktive Clip: nichts unterwegs; ohne Sprung ändert «free» nichts
  const same = feedStart(2, false)
  assert.equal(feedReducer(same, { t: 'go', i: 2 }), same)
  assert.equal(feedReducer(same, { t: 'free' }), same)
  // neue Folge: kein Sprung unterwegs
  assert.equal(feedReducer(feedReducer(same, { t: 'go', i: 4 }), { t: 'open', i: 0, still: false }).jump, null)
  // «Bewegung reduzieren»: Der Sprung kommt ohne Gleiten an, nur das Ziel gilt als gesehen
  let r = feedReducer(feedStart(0, true), { t: 'go', i: 5 })
  r = feedReducer(r, { t: 'at', i: 5 })
  assert.deepEqual(r.played, [0, 5])
})
