// Probe für src/lib/reise.ts: Runden, Knoten, Schritte und offenes Ende des Wegs durch beide Räte auf der
// Geschäftsseite. Zahlen und Schlüssel erfunden, Klassen wie im Export unter source.rules. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { decisionClasses, draftsOf, inCouncils, journeyOfDraft, reiseOf, stepOfVote, stepsOf } from '../src/lib/reise.ts'

const rules = { stories: { decision_classes: { adopted: ['a1'], agreed: ['g1'], difference: ['d1'], rejected: ['r1'] } } }
const name = (de) => ({ de, fr: de, it: de })
const vote = (id, start, draft) => ({
  id,
  start,
  voteType: 'detail',
  subject: null,
  draft: draft == null ? null : { number: String(draft), title: null },
  result: { yes: 10, no: 5, abstain: 0, outcome: 'accepted' },
  filtered: false,
  coalitionType: 'one_camp',
  pattern: 0,
})
const station = (council, votes) => ({ report: `${council}-1`, council, sessionId: 1, title: name('S'), start: '', end: '', status: 'final', downloadedAt: '', votes })

test('Klassen nur aus den Regeln, ohne Regeln null', () => {
  const c = decisionClasses(rules)
  assert.equal(c.get('d1'), 'difference')
  assert.equal(c.get('x'), undefined)
  assert.equal(decisionClasses({}), null)
  assert.equal(decisionClasses(undefined), null)
})

test('Runden aus Beschlüssen und Abstimmungen, Knoten pro Vorlage, Ende nach letzter Klasse', () => {
  const item = {
    stations: [station('sr', [vote('1', '2026-09-21T09:00:00', 1)]), station('nr', [vote('2', '2026-12-01T10:00:00', 1), vote('3', '2026-12-01T11:00:00', null)])],
    business: {
      drafts: [
        { number: 0, title: name('leer'), firstCouncil: 'SR', decisions: [] },
        {
          number: 1,
          title: name('V1'),
          firstCouncil: 'SR',
          decisions: [
            { date: '2026-09-21', council: 'SR', key: 'a1', name: name('Beschluss') },
            { date: '2026-12-01', council: 'NR', key: 'd1', name: name('Abweichung') },
            { date: null, council: null, key: 'zz', name: name('ohne Tag') },
          ],
        },
        { number: 2, title: name('V2'), firstCouncil: 'SR', decisions: [{ date: '2026-12-02', council: 'SR', key: 'a1', name: name('Beschluss') }] },
        { number: 3, title: name('V3'), firstCouncil: 'NR', decisions: [{ date: '2026-12-02', council: 'SR', key: 'q', name: name('Anderes') }] },
      ],
    },
  }
  const r = reiseOf(item, decisionClasses(rules))
  assert.deepEqual(r.rounds, [
    { date: '2026-09-21', council: 'sr' },
    { date: '2026-12-01', council: 'nr' },
    { date: '2026-12-02', council: 'sr' },
  ])
  assert.deepEqual(r.rows.map((x) => x.number), [1, 2, 3])
  const [v1, v2, v3] = r.rows
  assert.deepEqual(v1.nodes.map((n) => [n.round, n.cls]), [[0, 'adopted'], [1, 'difference']])
  assert.equal(v1.undated.length, 1)
  assert.deepEqual(v1.tail, { kind: 'difference', to: 'sr', rounds: 1 })
  assert.deepEqual(v1.votes.map((c) => c.length), [1, 1, 0])
  assert.deepEqual(v2.tail, { kind: 'pending', to: 'nr' })
  assert.equal(v3.nodes[0].cls, 'other')
  assert.equal(v3.tail.kind, 'last')
  assert.deepEqual(r.loose.map((c) => c.map((v) => v.id)), [[], ['3'], []])
})

test('ohne Entwürfe im Export: alle Abstimmungen lose, keine Zeilen', () => {
  const r = reiseOf({ stations: [station('nr', [vote('1', '2026-12-01T10:00:00', 1)])], business: {} }, null)
  assert.equal(r.hasDrafts, false)
  assert.equal(r.rows.length, 0)
  assert.equal(r.loose[0].length, 1)
})

test('Räte einig: «Schluss» nur, wenn eine Schlussabstimmung sicher aussteht', () => {
  const agreedDraft = (number, title) => ({
    number,
    title: name(title),
    firstCouncil: 'NR',
    decisions: [
      { date: '2026-09-21', council: 'NR', key: 'a1', name: name('Beschluss') },
      { date: '2026-12-01', council: 'SR', key: 'g1', name: name('Zustimmung') },
    ],
  })
  const tails = (drafts, status, votes = []) => reiseOf({ stations: [station('sr', votes)], business: { drafts, status } }, decisionClasses(rules)).rows.map((r) => r.tail)
  const open = name('Im Rat noch nicht behandelt')
  // Bundesgesetz, nicht erledigt: Schlussabstimmung steht aus
  assert.deepEqual(tails([agreedDraft(1, 'Bundesgesetz über X')], open), [{ kind: 'agreed', finalPending: true }])
  // Einfacher oder nicht unterscheidbarer Bundesbeschluss (Voranschlag): keine Behauptung
  assert.deepEqual(tails([agreedDraft(1, 'Bundesbeschluss I über den Voranschlag')], open), [{ kind: 'agreed', finalPending: false }])
  // Erledigtes Geschäft: auch beim Bundesgesetz kein offenes Ende
  assert.deepEqual(tails([agreedDraft(1, 'Bundesgesetz über X')], name('Erledigt')), [{ kind: 'agreed', finalPending: false }])
  // Amtlich zur Schlussabstimmung angesetzt, nur ein Entwurf: steht aus; mit mehreren Entwürfen offen gelassen
  const planned = name('Geplant für die Schlussabstimmung')
  assert.deepEqual(tails([agreedDraft(1, 'Bundesbeschluss über Y')], planned), [{ kind: 'agreed', finalPending: true }])
  assert.deepEqual(tails([agreedDraft(1, 'Bundesbeschluss über Y'), agreedDraft(2, 'Bundesbeschluss über Z')], planned), [
    { kind: 'agreed', finalPending: false },
    { kind: 'agreed', finalPending: false },
  ])
  // Motion ohne Entwurfstitel als Gesetz: keine Behauptung
  assert.deepEqual(tails([agreedDraft(1, 'Mehr Transparenz')], name('Überwiesen an den Bundesrat')), [{ kind: 'agreed', finalPending: false }])
  // Schlussabstimmung zur Vorlage schon in den Daten: nicht mehr offen
  const final = { ...vote('9', '2026-12-19T08:00:00', 1), voteType: 'final' }
  assert.deepEqual(tails([agreedDraft(1, 'Bundesgesetz über X')], open, [final]), [{ kind: 'agreed', finalPending: false }])
})

// Schritte einer Vorlage aus Beschlüssen [Tag, Rat, Schlüssel, Name] und Abstimmungen [Tag, Rat, Typ, Ergebnis]
const steps = (decisions, votes = [], { status = 'In Beratung', title = 'Bundesbeschluss', running = true } = {}) => {
  const placed = votes.map(([date, council, voteType, outcome = 'accepted'], i) => {
    const v = { ...vote(`${i}`, `${date}T10:00:00`, 1), voteType }
    return { council, vote: { ...v, result: { ...v.result, outcome } } }
  })
  const stations = ['nr', 'sr'].map((c) => station(c, placed.filter((p) => p.council === c).map((p) => p.vote)))
  const drafts = [{ number: 1, title: name(title), firstCouncil: 'SR', decisions: decisions.map(([date, council, key, n = key]) => ({ date, council, key, name: name(n) })) }]
  const { rows } = reiseOf({ stations, business: { drafts, status: name(status) } }, decisionClasses(rules))
  return stepsOf(journeyOfDraft(rows[0] ?? null, placed), running)
}
const brief = (list) => list.map((s) => [s.councils.join('+'), s.from, s.to, s.cls, s.open])

test('Schritte: Runden desselben Rats zusammen, letzter Beschluss zählt, dann der andere Rat', () => {
  const s = steps([['2026-09-28', 'SR', 'x', 'Beginn'], ['2026-09-30', 'SR', 'a1'], ['2026-12-07', 'NR', 'x'], ['2026-12-16', 'NR', 'd1']], [['2026-12-08', 'nr', 'detail']])
  assert.deepEqual(brief(s), [
    ['sr', '2026-09-28', '2026-09-30', 'adopted', null],
    ['nr', '2026-12-07', '2026-12-16', 'difference', null],
    ['sr', null, null, null, 'again'],
  ])
  assert.deepEqual(s[0].decisions.map((d) => d.name.de), ['a1'])
})

test('Schritte: Schlussabstimmungen beider Räte am selben Tag sind einer, Zeichen aus dem Ergebnis', () => {
  const decisions = [['2026-09-21', 'NR', 'a1'], ['2026-12-01', 'SR', 'g1'], ['2026-12-18', 'NR', 'x', 'Ablehnung in der Schlussabstimmung'], ['2026-12-18', 'SR', 'x', 'Annahme in der Schlussabstimmung']]
  const s = steps(decisions, [['2026-12-18', 'nr', 'final', 'rejected'], ['2026-12-18', 'sr', 'final']])
  assert.deepEqual(brief(s).at(-1), ['nr+sr', '2026-12-18', '2026-12-18', 'rejected', null])
  assert.deepEqual(s.at(-1).outcomes, { nr: 'rejected', sr: 'accepted' })
  assert.equal(s.length, 3)
  assert.equal(steps([], [['2026-12-18', 'nr', 'final'], ['2026-12-18', 'sr', 'final']]).at(-1).cls, 'adopted')
  // Einigungskonferenz: gleicher Tag, ein Schritt; andere Beschlüsse am selben Tag bleiben getrennt
  assert.equal(steps([['2026-12-17', 'NR', 'x', 'Gemäss Einigungskonferenz'], ['2026-12-17', 'SR', 'x', 'Gemäss Einigungskonferenz']]).length, 1)
  assert.equal(steps([['2026-12-17', 'NR', 'a1'], ['2026-12-17', 'SR', 'd1']]).filter((x) => !x.open).length, 2)
})

test('Schritte: offenes Ende nur, solange die Räte beraten', () => {
  const first = [['2026-09-21', 'SR', 'a1']]
  assert.deepEqual(brief(steps(first)).at(-1), ['nr', null, null, null, 'undecided'])
  assert.equal(steps(first, [], { running: false }).length, 1)
  // Der Nationalrat stimmt schon ab, ohne Beschluss: sein Schritt ist der offene
  assert.deepEqual(brief(steps(first, [['2026-12-01', 'nr', 'detail']])).at(-1), ['nr', '2026-12-01', '2026-12-01', null, 'undecided'])
  assert.deepEqual(brief(steps([], [['2026-12-01', 'nr', 'detail']])), [['nr', '2026-12-01', '2026-12-01', null, 'undecided']])
  assert.deepEqual(brief(steps([...first, ['2026-12-01', 'NR', 'g1']], [], { title: 'Bundesgesetz' })).at(-1), ['nr+sr', null, null, null, 'final'])
  // Im ersten Rat abgelehnt: der andere hat noch nicht beschlossen
  assert.deepEqual(brief(steps([['2026-12-01', 'NR', 'r1']])).at(-1), ['sr', null, null, null, 'undecided'])
  assert.equal(inCouncils({ status: name('Mehrere Entwürfe in Beratung'), type: { code: 'X' } }), true)
  assert.equal(inCouncils({ status: name('Erledigt'), type: { code: 'X' } }), false)
  assert.equal(inCouncils({ status: name('Überwiesen an den Bundesrat'), type: { code: 'MOTION' } }), false)
  assert.equal(inCouncils({ status: name('In Kommission'), type: { code: 'POSTULAT' } }), false)
})

test('Schritte: ab drei Differenzen hintereinander ein Schritt beider Räte, eine oder zwei bleiben einzeln', () => {
  const first = ['2026-09-21', 'SR', 'a1']
  const back = [['2026-12-01', 'NR', 'd1'], ['2026-12-03', 'SR', 'd1'], ['2026-12-08', 'NR', 'd1'], ['2026-12-09', 'SR', 'd1']]
  const end = ['2026-12-10', 'NR', 'g1']
  const s = steps([first, ...back, end])
  assert.deepEqual(brief(s), [
    ['sr', '2026-09-21', '2026-09-21', 'adopted', null],
    ['nr+sr', '2026-12-01', '2026-12-09', 'difference', null],
    ['nr', '2026-12-10', '2026-12-10', 'agreed', null],
  ])
  assert.equal(s[1].rounds, 4)
  assert.equal(s[0].rounds, undefined)
  // Genau drei, danach offen: der Rat am Zug bleibt ein eigener Schritt
  const open = steps([first, ...back.slice(0, 3)])
  assert.deepEqual(brief(open).slice(1), [
    ['nr+sr', '2026-12-01', '2026-12-08', 'difference', null],
    ['sr', null, null, null, 'again'],
  ])
  assert.equal(open[1].rounds, 3)
  // Zwei bleiben einzeln; ein anderer Beschluss dazwischen trennt die Folge
  assert.deepEqual(steps([first, ...back.slice(0, 2), end]).map((x) => x.councils.length), [1, 1, 1, 1])
  assert.ok(steps([first, ...back.slice(0, 2), ['2026-12-05', 'NR', 'x'], ['2026-12-07', 'SR', 'd1']]).every((x) => !x.rounds))
})

test('Schritte: Verfahren verdrängt keinen Beschluss mit Klasse, auch nicht für das offene Ende', () => {
  const s = steps([['2026-09-23', 'NR', 'x', 'Beginn'], ['2026-09-23', 'NR', 'a1'], ['2026-09-23', 'NR', 'x', 'Fristverlängerung']])
  assert.deepEqual(brief(s), [
    ['nr', '2026-09-23', '2026-09-23', 'adopted', null],
    ['sr', null, null, null, 'undecided'],
  ])
  assert.deepEqual(s[0].decisions.map((d) => d.name.de), ['a1'])
  // Dringlichkeitsklausel: am selben Tag beschliessen beide Räte dasselbe, das ist ein Schritt; die Zustimmung davor bleibt
  const urgent = steps([['2026-06-10', 'SR', 'a1'], ['2026-06-12', 'NR', 'g1'], ['2026-06-12', 'SR', 'x', 'Klausel'], ['2026-06-12', 'NR', 'x', 'Klausel']], [], { running: false })
  assert.deepEqual(brief(urgent).map((x) => [x[0], x[3]]), [['sr', 'adopted'], ['nr', 'agreed'], ['nr+sr', 'other']])
  // Zustimmung und Einigungskonferenz am selben Tag: beide Räte, Zeichen vom Beschluss mit Klasse
  const joint = steps([['2026-03-02', 'SR', 'a1'], ['2026-03-18', 'SR', 'x', 'Gemäss Einigungskonferenz'], ['2026-03-18', 'NR', 'g1'], ['2026-03-18', 'NR', 'x', 'Gemäss Einigungskonferenz']]).at(-1)
  assert.deepEqual([joint.councils, joint.cls, joint.decisions.map((d) => d.name.de)], [['nr', 'sr'], 'agreed', ['g1', 'Gemäss Einigungskonferenz']])
})

test('Schritte: Beschluss in einer anderen Session ist ein eigener Schritt', () => {
  const s = steps([['2023-09-14', 'NR', 'a1'], ['2024-02-27', 'SR', 'a1'], ['2026-09-21', 'SR', 'x', 'Abschreibung'], ['2026-09-24', 'NR', 'x', 'Abschreibung']], [], { running: false })
  assert.deepEqual(brief(s).map((x) => x.slice(0, 4)), [
    ['nr', '2023-09-14', '2023-09-14', 'adopted'],
    ['sr', '2024-02-27', '2024-02-27', 'adopted'],
    ['sr', '2026-09-21', '2026-09-21', 'other'],
    ['nr', '2026-09-24', '2026-09-24', 'other'],
  ])
  // Eintreten in einer Session, Beschluss in einer späteren; Abstimmungen früherer Sessionen dehnen den Zeitraum nicht
  assert.deepEqual(brief(steps([['2025-03-13', 'SR', 'x', 'Eintreten'], ['2025-06-15', 'SR', 'a1']], [['2025-03-12', 'sr', 'detail'], ['2024-12-03', 'sr', 'detail']], { running: false })).map((x) => x.slice(1, 3)), [
    ['2025-03-12', '2025-03-13'],
    ['2025-06-15', '2025-06-15'],
  ])
})

test('Schritte: am selben Tag gilt die Folge der Beschlüsse im Export', () => {
  const d = [['2024-02-28', 'SR', 'a1'], ['2024-06-06', 'NR', 'd1'], ['2024-06-12', 'SR', 'd1'], ['2024-06-12', 'NR', 'g1']]
  const votes = [['2024-06-12', 'nr', 'detail'], ['2024-06-12', 'sr', 'detail']]
  assert.deepEqual(brief(steps(d, votes, { title: 'Bundesgesetz' })).map((x) => [x[0], x[3], x[4]]), [
    ['sr', 'adopted', null],
    ['nr', 'difference', null],
    ['sr', 'difference', null],
    ['nr', 'agreed', null],
    ['nr+sr', null, 'final'],
  ])
  // Umgekehrte Folge: der Ständerat stimmt zu
  assert.deepEqual(brief(steps([d[0], ['2024-06-12', 'NR', 'd1'], ['2024-06-12', 'SR', 'g1']], votes, { running: false })).map((x) => x[0]), ['sr', 'nr', 'sr'])
})

test('Schritte: Abweichung ohne Beschluss des anderen Rats ist keine Differenz', () => {
  const s = steps([['2026-06-10', 'NR', 'd1', 'Abweichung']])
  assert.deepEqual(brief(s), [
    ['nr', '2026-06-10', '2026-06-10', 'adopted', null],
    ['sr', null, null, null, 'undecided'],
  ])
  assert.equal(s[0].decisions[0].name.de, 'Abweichung')
  // Beim Zusammenfassen zählt sie nicht mit
  const run = steps([['2026-03-02', 'SR', 'd1'], ['2026-06-01', 'NR', 'd1'], ['2026-06-03', 'SR', 'd1'], ['2026-06-08', 'NR', 'd1'], ['2026-06-09', 'SR', 'g1']], [], { running: false })
  assert.deepEqual(run.map((x) => [x.cls, x.rounds]), [['adopted', undefined], ['difference', 3], ['agreed', undefined]])
})

test('Schritte: Zustimmung einigt die Räte nur nach einem Beschluss des anderen', () => {
  const cls = (list) => steps(list, [], { running: false }).map((x) => x.cls)
  assert.deepEqual(cls([['2026-03-02', 'NR', 'x', 'Rückweisung'], ['2026-06-17', 'SR', 'g1', 'Zustimmung']]), ['other', 'other'])
  assert.deepEqual(cls([['2026-03-02', 'NR', 'r1'], ['2026-06-17', 'SR', 'g1']]), ['rejected', 'other'])
  assert.deepEqual(cls([['2026-03-02', 'NR', 'd1'], ['2026-06-17', 'SR', 'g1']]), ['adopted', 'agreed'])
})

test('Schlussabstimmung: fehlt die Abstimmung eines Rats, zählt der amtliche Beschluss, wenn er die Annahme nennt', () => {
  const both = (nr) => [['2026-12-18', 'NR', 'x', nr], ['2026-12-18', 'SR', 'x', 'Annahme in der Schlussabstimmung']]
  const sr = [['2026-12-18', 'sr', 'final']]
  const s = steps(both('Annahme in der Schlussabstimmung'), sr, { running: false })
  assert.deepEqual([s.length, s[0].cls, s[0].outcomes], [1, 'adopted', { sr: 'accepted' }])
  assert.equal(steps(both('Ablehnung in der Schlussabstimmung'), sr, { running: false })[0].cls, 'other')
  // Die Abstimmung geht vor
  assert.equal(steps(both('Annahme in der Schlussabstimmung'), [...sr, ['2026-12-18', 'nr', 'final', 'rejected']], { running: false })[0].cls, 'rejected')
})

test('Vorstoss: Abstimmungen ohne Vorlage gehören zum einen Weg, sonst eine lose Karte ohne Schritte', () => {
  const motion = { number: 0, title: name('Vorstoss'), firstCouncil: 'SR', decisions: [{ date: '2026-03-03', council: 'SR', key: 'a1', name: name('Annahme') }, { date: '2026-06-01', council: 'NR', key: 'a1', name: name('Annahme') }] }
  const stations = [station('sr', [vote('1', '2026-03-03T10:00:00', 0)]), station('nr', [vote('2', '2026-06-01T10:00:00', null)])]
  const one = draftsOf({ stations, business: { drafts: [motion] } }, null, decisionClasses(rules))
  assert.deepEqual(one.map((x) => [x.d.number, x.d.title.de, x.d.votes.map((p) => p.vote.id), x.d.groups.flatMap((g) => g.votes).length]), [[0, 'Vorstoss', ['1', '2'], 2]])
  assert.deepEqual(stepsOf(one[0].journey, false).map((x) => x.councils.join()), ['sr', 'nr'])
  // Mit Vorlage 1: Die Zuordnung ist offen, die Abstimmung steht lose da, ohne Weg, auch bei einer Schlussabstimmung
  const final = { ...vote('2', '2026-06-01T10:00:00', null), voteType: 'final' }
  const two = draftsOf({ stations: [stations[0], station('nr', [final])], business: { drafts: [motion, { ...motion, number: 1 }] } }, null, decisionClasses(rules))
  const loose = two.find((x) => x.d.number == null)
  assert.equal(loose.d.votes.length, 1)
  assert.deepEqual(stepsOf(loose.journey, true), [])
  // Kein Schritt ohne Worte: ein Tag nur mit Abstimmungen, danach beschliesst der andere Rat
  assert.deepEqual(steps([['2026-06-02', 'SR', 'a1']], [['2026-03-09', 'nr', 'detail']], { running: false }).map((x) => x.councils.join()), ['sr'])
})

test('Schritt einer Abstimmung: über ihre ID, sonst Rat und Tag, sonst keiner', () => {
  const step = (council, day, votes, final = false) => ({ councils: [council], from: day, to: day, decisions: [], final, outcomes: {}, cls: null, open: null, votes })
  const steps = [step('nr', '2026-01-01', ['nr-1']), step('sr', '2026-01-02', ['sr-1']), step('nr', '2026-01-03', [], true)]
  const v = (id, day, voteType = 'overall') => ({ id, start: `${day}T10:00:00`, voteType })
  assert.equal(stepOfVote(steps, 'sr', v('1', '2026-01-02')), 1)
  assert.equal(stepOfVote(steps, 'nr', v('9', '2026-01-03', 'final')), 2)
  assert.equal(stepOfVote(steps, 'nr', v('9', '2026-01-03')), -1)
  assert.equal(stepOfVote(steps, 'nr', v('9', '2026-01-02')), -1)
})
