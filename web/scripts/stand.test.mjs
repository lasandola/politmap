// Probe für src/lib/stand.ts: Wort, Zeichen und Satz für alle Kombinationen von state, reason und next in de, fr, it,
// Zuordnung, Kopfkarte und Karte der Vorlage. Die Kataloge laden Inhalte (JSON), darum über Vite. Aufruf: npm test.
import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { inTime } from '../src/lib/inTime.ts'
import { STAND_NEXT, STAND_REASONS, mandateStatus, sidesOfDraft, standClasses, standCounts, standEntries, standFileOf, standHeadline, standLine, standOf, standOnCards, standSentence, standSign, standSubject, standWord } from '../src/lib/stand.ts'

const root = fileURLToPath(new URL('..', import.meta.url))
let server
const cat = {}
before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  for (const l of ['de', 'fr', 'it']) cat[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default
})
after(() => server?.close())

const e = (state, reason, next = null, more = {}) => ({ number: 1, state, reason, next, date: '2026-12-18', ...more })
const ALL = Object.entries(STAND_REASONS).flatMap(([s, rs]) => rs.flatMap((r) => (s === 'open' ? STAND_NEXT : [null]).map((n) => e(s, r, n))))
const SIDES = [
  { against: [], inFavour: [] },
  { against: ['NR'], inFavour: [] },
  { against: ['NR'], inFavour: ['SR'] },
  { against: ['SR'], inFavour: ['NR'] },
  { against: ['NR', 'SR'], inFavour: [] },
  { against: [], inFavour: ['NR', 'SR'], partial: true },
]

test('Jede Kombination hat in jeder Sprache Wort, Zeichen, Satz und Zeile', () => {
  assert.equal(ALL.length, 3 + 1 + 10 * 5 + 1 + 2 + 5 + 1)
  for (const [l, m] of Object.entries(cat))
    for (const x of ALL)
      for (const sides of SIDES)
        for (const type of ['MOTION', 'POSTULAT', null]) {
          const at = `${l} ${x.state}/${x.reason}/${x.next}`
          const sentence = standSentence(x, m, sides, type)
          assert.match(sentence, /^\p{Lu}.*\.$/u, at)
          const texts = [sentence, standWord(x, m), standWord(x, m, true), standLine(x, m, sides)]
          for (const t of texts) {
            assert.ok(t && !/undefined|null|  /.test(t), `${at}: ${t}`)
            if (l === 'fr') assert.doesNotMatch(t, /(^|[^\u202f])[:;?!»]|«(?!\u202f)/, at)
            assert.doesNotMatch(t, /in Kraft|Volksabstimmung|en vigueur|votation populaire|in vigore/i, at)
          }
          assert.ok(['ok', 'open', 'no', 'end'].includes(standSign(x)))
        }
})

test('Wortlaut auf Deutsch', () => {
  const m = cat.de
  const s = (x, sides, type) => standSentence(x, m, sides, type)
  assert.equal(s(e('open', 'difference', 'SR')), 'Geht zurück an den Ständerat.')
  assert.equal(s(e('open', 'acceptedOnce', 'NR')), 'Als Nächstes stimmt der Nationalrat ab.')
  assert.equal(s(e('open', 'rejectedOnce', 'NR')), 'Der Ständerat lehnte ab. Als Nächstes stimmt der Nationalrat ab.')
  assert.equal(s(e('open', 'difference', 'conciliation')), 'Als Nächstes sucht die Einigungskonferenz eine Lösung.')
  assert.equal(s(e('failed', 'finalRejected'), SIDES[2]), 'Der Nationalrat lehnte in der Schlussabstimmung ab, der Ständerat war dafür.')
  assert.equal(standLine(e('failed', 'finalRejected', null, { rejectedBy: ['NR'], acceptedBy: ['SR'] }), m), 'gescheitert, Nationalrat dagegen, Ständerat dafür')
  // Der Beschluss eines einzigen Rats ist keiner des Parlaments
  assert.equal(standWord(e('decided', 'oneCouncil'), m, true), 'Beschlossen')
  assert.equal(standWord(e('decided', 'finalAccepted'), m, true), 'Vom Parlament beschlossen')
  assert.notEqual(s(e('mandate', 'accepted'), SIDES[0], 'MOTION'), s(e('mandate', 'accepted'), SIDES[0], 'POSTULAT'))
})

test('Unbekanntes und Fehlendes fällt weg', () => {
  assert.deepEqual(standEntries(undefined), [])
  assert.deepEqual(standEntries([e('neu', 'x'), e('decided', 'rejected'), e('open', 'difference', null), e('failed', 'rejected', 'NR'), e('toString', 'x'), null]), [])
  assert.equal(standEntries(ALL).length, ALL.length)
  assert.equal(standFileOf('<html>'), null)
  assert.equal(standFileOf({ kind: 'stories', businesses: {} }), null)
  assert.ok(standFileOf({ kind: 'stand', businesses: {} }))
})

test('Zuordnung: über die Nummer, ohne Nummer nur bei genau einem Eintrag', () => {
  const one = e('decided', 'agreed')
  const two = { ...one, number: 2 }
  assert.equal(standOf([one, two], '2'), two)
  assert.equal(standOf([one, two], null), null)
  assert.equal(standOf([one], null), one)
  assert.equal(standOf([one], '3'), null)
  assert.equal(standOf([], null), null)
})

const rules = { stand: { decision_classes: { accept: ['a'], agree: ['g'], reject: ['r'], final_yes: ['y'] } } }
const dec = (council, key) => ({ date: '2026-12-18', council, key, name: { de: '', fr: '', it: '' } })

test('Seiten aus den amtlichen Beschlüssen', () => {
  const c = standClasses(rules)
  assert.equal(standClasses({}), null)
  const x = e('failed', 'rejected')
  assert.deepEqual(sidesOfDraft(x, { decisions: [dec('NR', 'a'), dec('SR', 'r'), dec('SR', 'verfahren')] }, c), { against: ['SR'], inFavour: ['NR'] })
  // Zustimmung zur Ablehnung des anderen Rats ist eine Ablehnung
  assert.deepEqual(sidesOfDraft(x, { decisions: [dec('NR', 'r'), dec('SR', 'g')] }, c), { against: ['NR', 'SR'], inFavour: [] })
  assert.deepEqual(sidesOfDraft(x, { decisions: [dec('NR', 'r')] }, null), { against: [], inFavour: [] })
})

test('Kopfkarte: alle Vorlagen zählen, das Paket nicht', () => {
  const d = (number, n = 1) => ({ number, title: null, firstCouncil: null, decisions: Array(n).fill(dec('NR', 'a')) })
  const h = standHeadline([e('decided', 'agreed'), { ...e('failed', 'rejected'), number: 10 }], [d(0), d(1), d(10), d(14, 0), d(2)])
  assert.deepEqual(h, { kind: 'many', drafts: ['decided', 'unclear', 'failed', 'none'] })
  const c = standCounts(h.drafts, cat.de)
  assert.equal(c.title, '1 von 4 Vorlagen beschlossen')
  assert.equal(c.rest, '1 ist gescheitert, zu 1 gibt es keinen Beschluss der Räte und bei 1 ist die Lage nicht eindeutig.')
  assert.deepEqual(standCounts(['decided', 'decided'], cat.de), { title: '2 von 2 Vorlagen beschlossen', rest: '' })
  assert.equal(standCounts(['failed', 'failed'], cat.de).title, 'Keine von 2 Vorlagen beschlossen')
  assert.equal(standCounts(['recommendation', 'unclear'], cat.de).title, 'Keine von 2 Vorlagen beschlossen')
  assert.equal(standCounts(['agreed', 'open'], cat.de).title, 'Noch keine von 2 Vorlagen beschlossen')
  assert.equal(standHeadline([], [d(1), d(2)]), null)
  assert.equal(standHeadline([{ ...e('mandate', 'accepted'), number: 0 }], [d(0)]).kind, 'one')
  assert.equal(standHeadline([e('decided', 'agreed')], undefined).kind, 'one')
})

// Entscheide als [Rat, Schlüssel] in ihrer Folge
const draftOf = (...list) => ({ decisions: list.map(([c, k, de]) => ({ ...dec(c, k), name: { de: de ?? '', fr: '', it: '' } })) })
const full = standClasses({ stand: { decision_classes: { accept: ['a', '1101016'], reject: ['r'], difference: ['d'], conciliation: ['c'], conciliation_no: ['cn'], unclear: ['u'] } } })
const say = (x, draft, l = 'de', type) => standSentence(x, cat[l], sidesOfDraft(x, draft, full), type)
const lineOf = (x, draft, l = 'de') => standLine(x, cat[l], sidesOfDraft(x, draft, full))

test('Auftrag an den Bundesrat: Vergangenheit, Teilannahme über den amtlichen Namen', () => {
  const x = e('mandate', 'accepted')
  const partly = draftOf(['SR', 'a', 'Annahme'], ['NR', '1101016', 'Annahme (teilweise) '])
  assert.equal(say(x, draftOf(['NR', 'a', 'Annahme']), 'de', 'MOTION'), 'Das Parlament hat den Bundesrat beauftragt, die Motion umzusetzen.')
  assert.equal(say(x, partly, 'de', 'MOTION'), 'Das Parlament hat den Bundesrat beauftragt, die angenommenen Teile der Motion umzusetzen.')
  assert.equal(say(x, null, 'de', 'POSTULAT'), 'Der Bundesrat erhielt den Auftrag, das Anliegen zu prüfen und Bericht zu erstatten.')
  assert.match(say(x, partly, 'fr', 'MOTION'), /les parties adoptées de la motion/)
  assert.match(say(x, partly, 'it', 'MOTION'), /le parti accolte della mozione/)
  // Auch ohne Regeln
  assert.equal(sidesOfDraft(x, partly, null).partial, true)
})

test('Amtlicher Status neben dem Auftrag, nur wenn er mehr sagt', () => {
  const x = e('mandate', 'accepted')
  assert.equal(mandateStatus(x, { de: 'Überwiesen an den Bundesrat', fr: 'Transmis au Conseil fédéral' }, 'fr'), '')
  assert.equal(mandateStatus(x, { de: 'Bericht in Erfüllung des Vorstosses liegt vor', fr: 'Rapport' }, 'fr'), 'Rapport')
  assert.equal(mandateStatus(x, null, 'de'), '')
  assert.equal(mandateStatus(e('open', 'acceptedOnce', 'NR'), { de: 'In Kommission' }, 'de'), '')
})

test('Rat am Zug hat schon beschlossen: geht zurück, sonst stimmt er als Nächstes ab', () => {
  // 21.498, 17.480
  const no = e('open', 'rejectedOnce', 'NR')
  const d = draftOf(['NR', 'a'], ['SR', 'r'])
  assert.equal(say(no, d), 'Der Ständerat lehnte ab, der Nationalrat war dafür. Geht zurück an den Nationalrat.')
  assert.equal(say(no, d, 'fr'), 'Le Conseil des États a refusé, le Conseil national était pour. Retour au Conseil national.')
  assert.equal(say(no, d, 'it'), 'Il Consiglio degli Stati ha respinto, il Consiglio nazionale era a favore. Torna al Consiglio nazionale.')
  assert.equal(lineOf(no, d), 'noch offen, geht zurück an den Nationalrat')
  // 16.498: Nein des Ständerats, der Nationalrat hält fest
  const yes = e('open', 'acceptedOnce', 'SR')
  assert.equal(say(yes, draftOf(['NR', 'a'], ['SR', 'r'], ['NR', 'a'])), 'Der Ständerat lehnte ab, der Nationalrat war dafür. Geht zurück an den Ständerat.')
  // 26.023, Vorlage 2 und 3: Der andere Rat hat noch nichts entschieden
  assert.equal(say(no, draftOf(['SR', 'r'])), 'Der Ständerat lehnte ab. Als Nächstes stimmt der Nationalrat ab.')
  assert.equal(lineOf(no, draftOf(['SR', 'r'])), 'noch offen, geht an den Nationalrat')
  assert.equal(say(yes, draftOf(['NR', 'a'])), 'Als Nächstes stimmt der Ständerat ab.')
  assert.equal(lineOf(no, undefined), 'noch offen, geht an den Nationalrat')
})

test('Ablehnung: Freitext des anderen Rats zählt nicht, ohne Regeln neutral', () => {
  const x = e('failed', 'rejected')
  assert.equal(say(x, draftOf(['NR', 'u'], ['SR', 'r'])), 'Der Ständerat lehnte ab.')
  const unknown = (y, l) => standSentence(y, cat[l])
  assert.deepEqual(['de', 'fr', 'it'].map((l) => unknown(x, l)), ['Abgelehnt.', 'Refusé.', 'Respinto.'])
  assert.deepEqual(['de', 'fr', 'it'].map((l) => unknown(e('failed', 'noFollowUp'), l)), ['Keine Folge gegeben.', 'Aucune suite donnée.', 'Nessun seguito dato.'])
  assert.equal(standSentence(e('failed', 'noFollowUp'), cat.fr, SIDES[4]), 'Aucun des deux conseils n’a donné suite.')
  assert.equal(standSentence(e('failed', 'noFollowUp'), cat.it, SIDES[4]), 'Nessuna delle due Camere ha dato seguito.')
})

test('Einigungskonferenz: wer den Antrag ablehnte, wenn die Beschlüsse es sagen', () => {
  const x = e('failed', 'conciliationRejected')
  // 24.073, Vorlage 2
  assert.equal(say(x, draftOf(['NR', 'd'], ['SR', 'c'], ['NR', 'cn'])), 'Der Nationalrat lehnte den Antrag der Einigungskonferenz ab, der Ständerat war dafür.')
  // Eine frühere Differenz ist keine Zustimmung zum Antrag
  assert.equal(say(x, draftOf(['SR', 'd'], ['NR', 'cn'])), 'Der Nationalrat lehnte den Antrag der Einigungskonferenz ab.')
  assert.equal(say(x, null), 'Der Antrag der Einigungskonferenz wurde abgelehnt.')
})

test('Unterzeile: Vorlage, Vorstoss oder Geschäft; italienisches Datum mit Artikel', () => {
  const none = { number: 0 }
  assert.equal(standSubject({ number: 2 }, 'STANDESINITIATIVE'), 'draft')
  assert.equal(standSubject(none, 'MOTION'), 'proposal')
  assert.equal(standSubject({ number: null }, 'PETITION'), 'business')
  assert.equal(standSubject(none, 'STANDESINITIATIVE'), 'business')
  assert.match(cat.de.standNow.sub('business', '1. Mai'), /^Was aus diesem Geschäft geworden ist/)
  assert.match(cat.fr.standNow.sub('business', '1er mai'), /^Ce qu’est devenu cet objet/)
  const it = (day) => cat.it.standNow.sub('business', day)
  assert.equal(it('11 dicembre 2026'), 'Che cosa ne è stato di questo oggetto, dati dell’11 dicembre 2026.')
  assert.match(it('8 marzo 2026'), /dati dell’8 marzo/)
  assert.match(it('1 marzo 2026'), /dati del 1° marzo/)
  for (const day of ['10', '18', '28', '31']) assert.match(it(`${day} marzo 2026`), new RegExp(`dati del ${day} marzo`))
})

test('Kopfkarte zählt auf Französisch und Karten nur bei mehreren Vorlagen', () => {
  assert.equal(cat.fr.standNow.count(0, 11, true), 'Aucun des 11 projets n’est encore adopté')
  assert.equal(cat.fr.standNow.count(0, 2, false), 'Aucun des 2 projets n’est adopté')
  // 25.081: Die Kopfkarte nennt nur die Empfehlung, die Karten tragen ihr Zeichen trotzdem
  const d = (number) => ({ number, title: null, firstCouncil: null, decisions: [dec('NR', 'a')] })
  const entries = [e('recommendation', 'finalAccepted'), { ...e('failed', 'rejected'), number: 3 }]
  assert.equal(standHeadline(entries, [d(1), d(2), d(3)]).kind, 'one')
  assert.equal(standOnCards([d(1), d(2), d(3)]), true)
  assert.equal(standOnCards([d(0), d(1)]), false)
  assert.equal(standOnCards(undefined), false)
})

test('Frist: Zu spät ist wie nicht vorhanden, Fehler bleiben Fehler', async () => {
  const after = (ms, v) => new Promise((r) => setTimeout(r, ms, v))
  assert.equal(await inTime(Promise.resolve('da'), 20), 'da')
  assert.equal(await inTime(after(60, 'spät'), 10), null)
  await assert.rejects(inTime(Promise.reject(new Error('x')), 20))
})
