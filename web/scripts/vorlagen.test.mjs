// Probe für src/lib/vorlagen.ts: Abstimmungen nach Vorlage und Artikel, Gesetzesfolge, Kapitel,
// Kurztitel, Einordnung einer Abstimmung und Prüfung älterer Exporte. Zahlen, Titel und Sätze erfunden,
// keine Namen. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { articleKey, articleOrder, chaptersOf, debateId, debateRows, debatesOf, navUseful, placeOfVote, sentenceIn, shortTitles, slugOf, vorlagenOf, vorlagenView, parseVoteAnchor, voteAnchor } from '../src/lib/vorlagen.ts'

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

// Kapitel: Vorlage aus Artikeln mit Satz (key → Anzahl) und Abstimmungen ohne Satz (Gegenstand, Art, Rat).
// Namen erfunden
function draftWith(articles, loose, number = 1) {
  const votes = []
  const arts = articles.map(([key, n = 1], i) =>
    article(
      key,
      Array.from({ length: n }, (_, j) => {
        const id = `a${i}-${j}`
        votes.push(vote(id, `2026-12-01T10:${String(i).padStart(2, '0')}:0${j}`, 'detail', number, key))
        return ref('nr', id)
      }),
    ),
  )
  loose.forEach(([subject, type = 'detail'], i) => votes.push(vote(`l${i}`, `2026-12-02T10:${String(i).padStart(2, '0')}:00`, type, number, subject)))
  const v = { ...vorlagen, drafts: [{ number, title: { de: 'Erlass', fr: null, it: null }, sentence: sentence('Satz.'), articles: arts }] }
  return { list: vorlagenView([{ council: 'nr', sessionId: 5216, votes }], v), total: votes.length }
}
const outline = (chapters) => chapters.map((c) => [c.kind, c.label, c.votes])
const pills = (c) => c.entries.map((e) => e.pill)

test('chaptersOf: Folge, Summe und jede Abstimmung genau einmal', () => {
  const { list, total } = draftWith(
    [['Anhang 5', 2], ['Zoll Einfuhr'], ['Zoll Ausfuhr'], ['Ersatz von Ausdrücken'], ['Art. 10'], ['Art. 2', 2], ['Wassergesetz Art. 3'], ['Anhang 1 - Ziff. 2 Forstgesetz Art. 7'], ['Anhang 4 - Statistik']],
    [['Gesamtabstimmung', 'overall'], ['Eintreten', 'entry'], ['Art. 2 Abs. 3'], ['Anhang 10 - Bericht'], ['Zoll Durchfuhr'], [null], ['Titel, Art. 1 Abs. 2, Art. 2 und 3']],
  )
  const chapters = chaptersOf(list[0])
  assert.deepEqual(outline(chapters), [
    ['whole', null, 2],
    ['topic', 'Zoll', 3],
    ['own', null, 5],
    ['law', 'Forstgesetz', 1],
    ['law', 'Wassergesetz', 1],
    ['annex', 'Anhang 4', 1],
    ['annex', 'Anhang 5', 2],
    ['annex', 'Anhang 10', 1],
    ['rest', null, 2],
  ])
  const ids = chapters.flatMap((c) => c.entries.flatMap((e) => e.votes.map((p) => p.vote.id)))
  assert.equal(ids.length, total)
  assert.equal(new Set(ids).size, total)
  // Artikel nach Nummer, die Abstimmung ohne Satz beim gleichen Artikel, dann Titel ohne Artikel
  const own = chapters[2]
  assert.deepEqual(own.entries.map((e) => [e.label, e.votes.length, e.articles.length]), [['Art. 2', 3, 1], ['Art. 10', 1, 1], ['Ersatz von Ausdrücken', 1, 1]])
  assert.equal(own.votes, own.entries.reduce((n, e) => n + e.votes.length, 0))
})

test('chaptersOf: Schreibvarianten, Kurzform und Angaben der Stelle ergeben ein Gesetz', () => {
  const { list } = draftWith(
    [
      ['Anhang 1 - BHÜG Art. 3'],
      ['Bundesgesetz über die Überwachung von staatlichen Beihilfen Art. 3'],
      ['Anhang 6, Ziffer 5 Wald- und - weidegesetz Art. 47'],
      ['Änderung des Strassen- und Wegegesetzes Art. 2'],
      ['Anhang Ziff. 3BG über die Brücken Art. 2a'],
      ['Entsendegesetz 7. Abschnitt Art. 8a'],
    ],
    [['Anhang 6 Wald- und -weidegesetz Art. 47 Abs. 1bis'], ['Anhang 4 Strassen- und Wegegesetz Art. 2'], ['Anhang 1 - BHÜG Rückweisung'], ['2. Entsendegesetz Art. 8a Abs. 1'], ['Ziff. römisch II Art. 4']],
  )
  const chapters = chaptersOf(list[0])
  assert.deepEqual(outline(chapters), [
    ['own', null, 1],
    ['law', 'BG über die Brücken', 1],
    ['law', 'Bundesgesetz über die Überwachung von staatlichen Beihilfen', 3],
    ['law', 'Entsendegesetz', 2],
    ['law', 'Strassen- und Wegegesetz', 2],
    ['law', 'Wald- und -weidegesetz', 2],
  ])
  // Zwei amtliche Schlüssel auf Art. 3: beide Sätze bleiben, Rückweisung zuletzt
  const subsidies = chapters[2]
  assert.deepEqual(pills(subsidies), ['3', 'Rückweisung'])
  assert.deepEqual(subsidies.entries[0].articles.map((a) => a.key), ['Anhang 1 - BHÜG Art. 3', 'Bundesgesetz über die Überwachung von staatlichen Beihilfen Art. 3'])
})

test('chaptersOf: «Art. 41 d» = Art. 41d, «Art. 15a bis» = Art. 15abis', () => {
  const { list } = draftWith([['Waldgesetz Art. 41d']], [['Waldgesetz Art. 41 d Abs. 1 und 2'], ['Waldgesetz Art. 15a bis Abs. 1 -3'], ['Waldgesetz Art. 15b'], ['Waldgesetz Art. 15a Abs. 6'], ['Waldgesetz Art. 6 und 7']])
  const [law] = chaptersOf(list[0])
  assert.deepEqual(pills(law), ['6', '15a', '15abis', '15b', '41d'])
  assert.equal(law.entries[4].votes.length, 2)
  // Der amtliche Gegenstand bleibt in der Zeile unverändert
  assert.equal(law.entries[4].votes[1].vote.subject.de, 'Waldgesetz Art. 41 d Abs. 1 und 2')
})

test('chaptersOf: Anträge bleiben in «Weitere», nie ein Name als Kapitel oder Pille', () => {
  const subjects = ['Einzelantrag Muster Ziffer 3bis', 'Einzelantrag Muster Art. 5', 'Einzelantrag Beispiel Ziffer 9 Waldgesetz Art. 2', 'Antrag Muster (Art. 4)', 'Muster Art. 6', 'McMuster Art. 6', 'Musterrecht Art. 6 (Einzelantrag Muster)']
  const { list, total } = draftWith([['Einzelantrag Muster Art. 7'], ['Einzelantrag Beispiel'], ['Einzelantrag Muster']], [...subjects.map((s) => [s]), ['Ordnungsantrag Muster Anhang 5 Waldgesetz', 'procedural'], ['Waldgesetz Art. 1', 'procedural']])
  const chapters = chaptersOf(list[0])
  assert.deepEqual(outline(chapters), [
    ['law', 'Musterrecht', 1],
    ['rest', null, total - 1],
  ])
  const shown = chapters.flatMap((c) => [c.label, c.id, ...pills(c)]).filter(Boolean)
  assert.ok(shown.every((s) => !/antrag|beispiel|mcmuster|muster(?!recht)/i.test(s)), shown.join(' | '))
})

test('chaptersOf: Anker eindeutig und stabil', () => {
  const { list } = draftWith([['Wald- und Weidegesetz Art. 2a'], ['Art. 2a']], [['Gesamtabstimmung', 'overall'], [null]], 3)
  const chapters = chaptersOf(list[0])
  assert.deepEqual(chapters.map((c) => c.id), ['vorlage-3-ganze', 'vorlage-3-artikel', 'vorlage-3-wald-und-weidegesetz', 'vorlage-3-weitere'])
  assert.equal(chapters[2].entries[0].id, 'vorlage-3-wald-und-weidegesetz-art-2a')
  const ids = chapters.flatMap((c) => [c.id, ...c.entries.map((e) => e.id)])
  assert.equal(new Set(ids).size, ids.length)
  assert.equal(slugOf('Hochschulförderungs- und - koordinationsgesetz'), 'hochschulfoerderungs-und-koordinationsgesetz')
  assert.equal(chaptersOf(vorlagenView(stations, vorlagen).at(-1))[0].id, 'vorlage-ohne-weitere')
})

test('shortTitles: ab dem ersten unterscheidenden Wort, seltene Art des Erlasses bleibt', () => {
  assert.deepEqual(
    shortTitles([
      'Paket «Wald»',
      'Bundesbeschluss über die Genehmigung der Abkommen über den Wald',
      'Bundesbeschluss über die Genehmigung des Protokolls über das Wasser',
      'Bundesbeschluss über einen Kredit',
      'Bundesgesetz über die Umsetzung der Abkommen über den Wald',
      'Bundesgesetz über die Umsetzung des Protokolls über das Wasser',
    ]),
    ['Paket «Wald»', '… der Abkommen über den Wald', '… des Protokolls über das Wasser', '… einen Kredit', 'Bundesgesetz … der Abkommen über den Wald', 'Bundesgesetz … des Protokolls über das Wasser'],
  )
  // Einzeln, gleich oder nur ein gemeinsames Wort: ganz
  assert.deepEqual(shortTitles(['Bundesgesetz über den Wald']), ['Bundesgesetz über den Wald'])
  assert.deepEqual(shortTitles(['Gleicher Titel', 'Gleicher Titel']), ['Gleicher Titel', 'Gleicher Titel'])
  assert.deepEqual(shortTitles(['Loi sur l’eau', 'Loi relative au bois']), ['Loi sur l’eau', 'Loi relative au bois'])
  assert.deepEqual(shortTitles([]), [])
})

test('navUseful: ab zwei Vorlagen oder mehreren Kapiteln', () => {
  const ch = (n) => ({ chapters: Array.from({ length: n }, () => ({})) })
  assert.equal(navUseful([ch(2)]), false)
  assert.equal(navUseful([ch(3)]), true)
  assert.equal(navUseful([ch(1), ch(1)]), true)
  assert.equal(navUseful([]), false)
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

test('Anker einer Abstimmung: hin und zurück, andere Anker nicht', () => {
  assert.deepEqual(parseVoteAnchor(voteAnchor(1, 'nr', '39015')), { draft: 'vorlage-1', council: 'nr', voteId: '39015' })
  assert.equal(parseVoteAnchor('vorlage-1-entsendegesetz-art-2'), null)
  assert.equal(parseVoteAnchor('vorlage-1'), null)
})

test('Debatten: nach Rat, Session und Tag, Teile nur bei mehreren am selben Tag, Adresse in jeder Sprache', () => {
  const url = (id, lang = 'de') => `https://www.parlament.ch/${lang}/ratsbetrieb/amtliches-bulletin/x?SubjectId=${id}`
  const raw = (id, council, date) => ({ url: url(id), downloadedAt: null, council, date })
  const list = [raw(1, 'sr', '2026-09-28'), raw(2, 'sr', '2026-09-30'), raw(3, 'sr', '2026-09-30'), raw(4, 'nr', '2026-12-07'), raw(5, 'nr', '2027-01-20')]
  const debates = debatesOf(list)
  assert.equal(debateId(url(3, 'fr')), debateId(url(3)))
  assert.equal(debates.get(debateId(url(3, 'it'))).part, 2)
  assert.equal(debates.get('1').part, null)
  const at = (council, sessionId, start, end) => ({ council, sessionId, start: `${start}T00:00:00`, end: `${end}T00:00:00` })
  // Der Nationalrat hat im Dezember keine Station: dieselbe Session aus der Station des anderen Rats
  const rows = debateRows(debates.values(), [at('sr', 1, '2026-09-14', '2026-10-02'), at('sr', 2, '2026-11-30', '2026-12-18')])
  assert.deepEqual(rows.map((r) => [r.council, r.session?.sessionId ?? null, r.year, r.days.map((d) => d.debates.length)]), [
    ['sr', 1, '2026', [1, 2]],
    ['nr', 2, '2026', [1]],
    ['nr', null, '2027', [1]],
  ])
})

test('Debatten: ohne oder mit ungültigen Feldern wie bisher', () => {
  const bulletin = [{ url: 'https://x/de/a?SubjectId=1', downloadedAt: null }, { url: 'https://x/de/a?SubjectId=2', council: 'NR', date: '2026-12-07' }, { url: 'https://x/de/a?SubjectId=3', council: 'nr', date: '7.12.2026' }, null]
  const src = vorlagenOf({ ...vorlagen, source: { ...vorlagen.source, bulletin } }).source
  assert.equal(src.bulletin.length, 3)
  assert.ok(src.bulletin.every((b) => !('council' in b) && !('date' in b)))
  const debates = debatesOf(src.bulletin)
  assert.deepEqual([...debates.values()].map((d) => [d.n, d.council, d.part]), [[1, null, null], [2, null, null], [3, null, null]])
  assert.deepEqual(debateRows(debates.values(), []), [])
})
