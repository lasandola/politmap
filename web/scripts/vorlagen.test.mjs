// Probe für src/lib/vorlagen.ts: Abstimmungen nach Vorlage und Artikel, Gesetzesfolge, aufgeklappte
// Vorlage, Einordnung einer Abstimmung und Prüfung älterer Exporte. Zahlen, Titel und Sätze erfunden,
// keine Namen. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { articleKey, articleOrder, openByDefault, placeOfVote, sentenceIn, vorlagenOf, vorlagenView } from '../src/lib/vorlagen.ts'

const vote = (id, start, voteType, draft, subject = null) => ({
  id,
  start,
  voteType,
  subject: subject ? { de: subject, fr: subject, it: subject } : null,
  draft: draft == null ? null : { number: String(draft), title: { de: `Erlass ${draft}`, fr: `Acte ${draft}`, it: `Atto ${draft}` } },
  result: { yes: 10, no: 5, abstain: 0, outcome: 'accepted' },
  filtered: false,
  coalitionType: 'one_camp',
  pattern: null,
})
const sentence = (de) => ({ de, fr: `fr ${de}`, it: `it ${de}`, quotes: [{ text: 'Zitat aus der Quelle', source: 'antrag' }], status: 'ok' })
const article = (key, refs, heading = null) => ({ key, heading, votes: refs, bulletin: ['https://www.parlament.ch/de/ratsbetrieb/amtliches-bulletin/x'], sentence: sentence(`Satz zu ${key}.`) })
const ref = (council, voteId) => ({ council, session: 5216, voteNumber: 1, voteId })

const vorlagen = {
  ai: true,
  drafts: [
    {
      number: 1,
      title: { de: 'Bundesgesetz über das Beispiel', fr: 'Loi fédérale sur l’exemple', it: null },
      sentence: sentence('Satz zur Vorlage 1.'),
      articles: [
        article('Art. 10', [ref('nr', 'v4')], 'Inkrafttreten'),
        article('Anhang 1 - Beispielgesetz Art. 3', [ref('nr', 'v6')]),
        article('Art. 2a', [ref('nr', 'v2'), ref('sr', 's2')]),
        article('Ersatz von Ausdrücken', [ref('nr', 'v3')]),
        article('Art. 2', [ref('nr', 'v5')], 'Zweck'),
      ],
    },
    { number: 2, title: { de: 'Bundesbeschluss über das Beispiel', fr: null, it: null }, sentence: sentence('Satz zur Vorlage 2.'), articles: [] },
  ],
  review: { status: 'unreviewed', date: null, languages: [] },
  generated: { date: '2026-12-20', model: 'm', label: 'Modell A', family: 'f', checker: 'Modell B', configVersion: '0.23.0', promptVersion: '3' },
  source: { downloadedAt: '2026-12-20T08:00:00+00:00', business: { url: 'https://www.parlament.ch/de/x', downloadedAt: null }, bulletin: [], fedlex: [] },
}

const stations = [
  {
    council: 'sr',
    sessionId: 5215,
    votes: [vote('s1', '2026-09-21T18:52:00', 'overall', 1), vote('s2', '2026-09-21T18:40:00', 'detail', 1, 'Art. 2a')],
  },
  {
    council: 'nr',
    sessionId: 5216,
    votes: [
      vote('v1', '2026-12-01T10:29:00', 'entry', 1),
      vote('v2', '2026-12-01T10:17:00', 'detail', 1, 'Art. 2a'),
      vote('v3', '2026-12-01T10:15:00', 'detail', 1, 'Ersatz von Ausdrücken'),
      vote('v4', '2026-12-08T10:04:00', 'detail', 1, 'Art. 10'),
      vote('v5', '2026-12-01T10:16:00', 'detail', 1, 'Art. 2'),
      vote('v6', '2026-12-01T10:07:00', 'detail', 1, 'Beispielgesetz, Art. 3'),
      vote('v7', '2026-12-01T10:30:00', 'detail', 1, 'Antrag der Einigungskonferenz'),
      vote('v8', '2026-12-02T09:00:00', 'detail', 3, 'Art. 1'),
      vote('v9', '2026-12-03T09:00:00', 'procedural', null),
    ],
  },
]

test('articleKey: Erlass und Nummer wie die Pipeline', () => {
  assert.deepEqual(articleKey('Art. 2a'), { law: '', number: '2a' })
  assert.deepEqual(articleKey('Anhang 1 - BHÜG Art. 1'), { law: 'Anhang 1 - BHÜG', number: '1' })
  assert.deepEqual(articleKey('Finanzhaushaltgesetz, Art. 17e'), { law: 'Finanzhaushaltgesetz', number: '17e' })
  assert.deepEqual(articleKey('Ersatz von Ausdrücken'), { law: '', number: null })
})

test('articleOrder: ohne Nummer zuerst, dann Gesetzesfolge, andere Erlasse zuletzt', () => {
  const order = articleOrder(vorlagen.drafts[0].articles).map((x) => [x.article.key, x.kind])
  assert.deepEqual(order, [
    ['Ersatz von Ausdrücken', 'plain'],
    ['Art. 2', 'article'],
    ['Art. 2a', 'article'],
    ['Art. 10', 'article'],
    ['Anhang 1 - Beispielgesetz Art. 3', 'law'],
  ])
})

test('vorlagenView: jede Abstimmung genau einmal, ganze Vorlage zuerst, übrige zuletzt', () => {
  const list = vorlagenView(stations, vorlagen)
  const ids = list.flatMap((d) => d.groups.flatMap((g) => g.votes.map((p) => p.vote.id))).sort()
  assert.deepEqual(ids, ['s1', 's2', 'v1', 'v2', 'v3', 'v4', 'v5', 'v6', 'v7', 'v8', 'v9'])
  assert.deepEqual(list.map((d) => d.number), [1, 2, 3, null])
  const one = list[0]
  assert.deepEqual(one.groups.map((g) => g.key), ['whole', 'Ersatz von Ausdrücken', 'Art. 2', 'Art. 2a', 'Art. 10', 'Anhang 1 - Beispielgesetz Art. 3', 'rest'])
  // ganze Vorlage nach Zeit, über beide Räte
  assert.deepEqual(one.groups[0].votes.map((p) => [p.council, p.vote.id]), [['sr', 's1'], ['nr', 'v1']])
  // Artikel über Räte zusammengeführt, nach Zeit
  assert.deepEqual(one.groups[3].votes.map((p) => p.vote.id), ['s2', 'v2'])
  assert.deepEqual(one.groups[6].votes.map((p) => p.vote.id), ['v7'])
  assert.equal(one.votes.length, 9)
  // Vorlage 2 ohne Abstimmung: nur der Satz; Vorlage 3 ohne Kurzbeschrieb mit Titel aus der Abstimmung
  assert.equal(list[1].votes.length, 0)
  assert.equal(list[1].draft.sentence.de, 'Satz zur Vorlage 2.')
  assert.equal(list[2].draft, null)
  assert.equal(list[2].title.de, 'Erlass 3')
  assert.equal(list[3].groups[0].votes[0].vote.id, 'v9')
})

test('openByDefault: Differenzen zuerst, sonst die jüngste Abstimmung', () => {
  const list = vorlagenView(stations, vorlagen)
  assert.equal(openByDefault(list, new Set()), 1)
  assert.equal(openByDefault(list, new Set([3])), 3)
  assert.equal(openByDefault([], new Set()), null)
})

test('placeOfVote: Artikel über Rat und ID, sonst die Vorlage', () => {
  assert.equal(placeOfVote(vorlagen, 'sr', 's2', '1').article.key, 'Art. 2a')
  assert.equal(placeOfVote(vorlagen, 'sr', 'v2', '1').article, null)
  assert.equal(placeOfVote(vorlagen, 'nr', 'v1', '1').draft.number, 1)
  assert.equal(placeOfVote(vorlagen, 'nr', 'v8', '3'), null)
  assert.equal(placeOfVote(vorlagen, 'nr', 'v9', null), null)
})

test('sentenceIn: Sprache der Seite, leer auf Deutsch', () => {
  const s = sentence('Ein Satz.')
  assert.deepEqual(sentenceIn(s, 'fr'), { text: 'fr Ein Satz.', lang: 'fr' })
  assert.deepEqual(sentenceIn({ ...s, it: ' ' }, 'it'), { text: 'Ein Satz.', lang: 'de' })
})

test('vorlagenOf: ältere Exporte und fremde Formen ergeben null', () => {
  assert.equal(vorlagenOf(undefined), null)
  assert.equal(vorlagenOf({ ...vorlagen, ai: false }), null)
  assert.equal(vorlagenOf({ ...vorlagen, drafts: [] }), null)
  const ok = vorlagenOf(vorlagen)
  assert.equal(ok.drafts.length, 2)
  const broken = vorlagenOf({ ...vorlagen, drafts: [{ number: 1, title: vorlagen.drafts[0].title, sentence: null, articles: [{ key: 'Art. 1' }] }, vorlagen.drafts[1]] })
  assert.deepEqual(broken.drafts.map((d) => d.number), [2])
  assert.deepEqual(vorlagenOf({ ...vorlagen, source: { downloadedAt: null } }).source.fedlex, [])
})
