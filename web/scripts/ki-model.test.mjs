// Probe für das Datenmodell der Ansicht KI-Texte (src/editor/kiModel.ts): Zählen, Filtern,
// Entwurf (Spec 6), harte Befunde und ihr Übersteuern, Läufe. Testdaten: scripts/fixtures/ki-texte.json
// (von Hand, erfundene Geschäfte und Sätze, Format wie `monitor texts dashboard`).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import {
  ADD_SENTENCE,
  FIELD_LABELS,
  KINDS,
  KIND_LABEL,
  MAX_NEW_FACTS,
  QUOTE_MAX,
  QUOTE_MIN,
  addedEdits,
  canWrite,
  cleanQuote,
  draftFacts,
  factOf,
  findQuote,
  keptSentences,
  markRefs,
  matchFact,
  MISMATCH,
  mergeDetails,
  missingDetails,
  nextSentence,
  normalizeQuote,
  quoteProblem,
  sourceFields,
  LANGS,
  MAX_TRANSLATE,
  NO_OVERRIDE,
  RUN_COST,
  TRANSLATE_HINT,
  TRANSLATE_SHORT,
  allDeleted,
  approveAll,
  approveAllLangs,
  approveOptions,
  blockedHint,
  canAct,
  canOverride,
  canRegenerate,
  canRegenerateKind,
  canRewrite,
  clearAction,
  clearEdit,
  clearKind,
  counts,
  draftSize,
  dropFromUndo,
  filterList,
  hardFindings,
  inSession,
  kindDraftText,
  kindMode,
  kindsRejected,
  langDraft,
  langNote,
  langOn,
  langOverridden,
  legislatureText,
  legislatures,
  looseEdits,
  normalize,
  openKey,
  overrideText,
  overriddenIn,
  payload,
  reasonOptions,
  handValid,
  rejectWhole,
  resetWhole,
  resetWholeInDraft,
  retranslateLabel,
  retranslateLangs,
  rewriteOption,
  runFinished,
  runKey,
  runRequest,
  sameDraft,
  scopeOf,
  scopeOptions,
  selectable,
  sessionIds,
  setAction,
  setEdit,
  setEditOverride,
  setLang,
  setTranslate,
  shownSentences,
  translateCount,
  translateKeeps,
  translateOffered,
  translateOn,
  undoResetWhole,
  undoWhole,
  waitsForTeaser,
  whyBesidesTeaser,
  wholeInDraft,
} from '../src/editor/kiModel.ts'

const raw = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures', 'ki-texte.json'), 'utf-8'))
const data = normalize(raw)
const biz = (n) => data.businesses.find((b) => b.number === n)
const all = { session: 'alle', sub: '', group: '', why: '', q: '' }
const actionsOf = (d, b) => payload(d)[b.id]?.actions ?? []

test('Testdaten im Format der Spec, ohne Namen', () => {
  assert.equal(data.businesses.length, raw.businesses.length)
  assert.deepEqual(sessionIds(data), ['5301', '5216', '5215', '5214'])
  // Geschäfte ohne Datei: fehlende Teile ergänzt
  const open = biz('26.4905')
  assert.equal(open.fileHash, null)
  assert.equal(open.kinds.summary.state, 'offen')
  assert.equal(open.kinds.summary.langs.it, 'offen')
  assert.deepEqual(open.findings, [])
  // Der Hinweis «Name eines Ratsmitglieds» nennt nie einen Namen (Detail wie pipeline/texts/checks.py)
  const nameDetail = /^((Satz|Fakt \w+) nennt ein Ratsmitglied( mit Vor- und Nachnamen)?)?$/
  for (const b of data.businesses) for (const f of b.findings) if (f.check === 'person_name') assert.match(f.detail, nameDetail)
})

// Wie `monitor texts dashboard --details` (split in pipeline/texts/dashboard.py)
const DETAIL_FIELDS = ['texts', 'facts', 'findings', 'history', 'previous']
const newest = (b) => Math.max(...b.sessions)
const { businesses: rawList, ...rawHead } = raw
const overview = {
  ...rawHead,
  overview: rawList.map((b) => (b.fileHash ? { ...Object.fromEntries(Object.entries(b).filter(([k]) => !DETAIL_FIELDS.includes(k))), details: newest(b) } : b)),
}
const part = (s) => ({ generatedAt: raw.generatedAt, commit: raw.commit, businesses: rawList.filter((b) => b.fileHash && newest(b) === s) })

test('Übersicht und Session-Dateien: Liste sofort gleich, nach dem Laden alles gleich', () => {
  const board = normalize(overview)
  const ids = (list) => list.map((b) => b.id)
  assert.deepEqual(ids(board.businesses), ids(data.businesses))
  assert.deepEqual(counts(board.businesses), counts(data.businesses))
  assert.deepEqual(reasonOptions(board.businesses), reasonOptions(data.businesses))
  for (const [i, b] of board.businesses.entries()) {
    const full = data.businesses[i]
    assert.equal(b.details, full.fileHash ? newest(full) : undefined)
    for (const k of KINDS) assert.equal(waitsForTeaser(b, k), waitsForTeaser(full, k))
    assert.equal(wholeInDraft({}, b), wholeInDraft({}, full))
  }
  // Nur die Session des gewählten Geschäfts fehlt; danach ist sie ganz da, die anderen warten weiter
  const id = biz('26.4901').id
  assert.deepEqual(missingDetails(board, [id, String(id)]), [5216])
  const one = mergeDetails(board, part(5216), 5216)
  assert.deepEqual(missingDetails(one, [id]), [])
  assert.deepEqual(one.businesses.find((b) => b.id === id), biz('26.4901'))
  const sessions = missingDetails(one, ids(one.businesses))
  assert.ok(sessions.length > 0 && !sessions.includes(5216))
  assert.deepEqual(sessions.reduce((d, s) => mergeDetails(d, part(s), s), one), data)
})

test('Session-Datei aus einem neueren Stand: Sätze und Hash bleiben zusammen', () => {
  const board = normalize(overview)
  const b = biz('26.4901')
  const later = { ...part(5216), generatedAt: '2026-12-16T11:58:00Z', commit: '1111111', businesses: part(5216).businesses.map((x) => (x.id === b.id ? { ...x, fileHash: 'f'.repeat(64) } : x)) }
  const merged = mergeDetails(board, later, 5216)
  const got = merged.businesses.find((x) => x.id === b.id)
  assert.equal(got.fileHash, 'f'.repeat(64))
  assert.equal(setAction({}, got, { kind: 'teaser', action: 'reject' })[b.id].base, got.fileHash)
  // Schon Geladenes bleibt, denn der Entwurf beruht darauf
  assert.deepEqual(mergeDetails(merged, part(5216), 5216), merged)
  // Fehlt das Geschäft in der Datei, wartet es weiter; falsche Form bricht ab
  const without = mergeDetails(board, { ...part(5216), businesses: [] }, 5216)
  assert.deepEqual(missingDetails(without, [b.id]), [5216])
  assert.throws(() => mergeDetails(board, {}, 5216), /Unerwartetes Format/)
  assert.throws(() => normalize({}), /Unerwartetes Format/)
})

test('Session-Datei aus einem älteren Stand: abgelehnt (Upload läuft gerade)', () => {
  const board = normalize(overview)
  const old = (x) => () => mergeDetails(board, { ...part(5216), ...x }, 5216)
  const mismatch = { message: MISMATCH }
  assert.throws(old({ generatedAt: '2026-12-16T09:58:00Z', commit: '1111111' }), mismatch)
  assert.throws(old({ generatedAt: '2026-12-16T09:58:00Z' }), mismatch)
  // Nicht als neuer erkennbar: gleiche Zeit mit anderem Commit, ohne oder mit unlesbarer Zeit
  assert.throws(old({ commit: '1111111' }), mismatch)
  assert.throws(old({ generatedAt: undefined }), mismatch)
  assert.throws(old({ generatedAt: 'gestern' }), mismatch)
  // Die Übersicht wartet danach weiter und nimmt die passende Datei an
  const id = biz('26.4901').id
  assert.deepEqual(missingDetails(board, [id]), [5216])
  assert.deepEqual(missingDetails(mergeDetails(board, part(5216), 5216), [id]), [])
})

test('Zählen, Filtern, Gründe', () => {
  const c = counts(filterList(data.businesses, { ...all, session: '5216' }))
  assert.deepEqual(c, { ganz: 1, teil: 1, nichts: 1, quelle: 0, abgelehnt: 0, ohne: 1, offen: 2 })
  assert.equal(filterList(data.businesses, all).length, data.businesses.length)
  assert.equal(filterList(data.businesses, { ...all, sub: '5214' }).length, 1)
  // 26.4912 ist seit config/texts.yaml 0.22.0 ganz frei (ein Name ist nur ein Hinweis)
  assert.equal(filterList(data.businesses, { ...all, group: 'teil' }).length, 2)
  assert.deepEqual(filterList(data.businesses, { ...all, q: 'velo' }).map((b) => b.number), ['26.4901'])
  assert.deepEqual(filterList(data.businesses, { ...all, q: '25.490' }).length, 4)
  const why = reasonOptions(data.businesses)
  assert.ok(why.some(([w, n]) => w === 'Quelle geändert' && n === 1))
  assert.equal(filterList(data.businesses, { ...all, why: 'zu wenig amtlicher Text' }).length, 1)
  // «Im Entwurf»: nur Geschäfte mit Änderungen im Entwurf
  const drafted = setAction({}, biz('26.4901'), { kind: 'teaser', action: 'reject' })
  assert.deepEqual(filterList(data.businesses, { ...all, group: 'entwurf' }, drafted).map((b) => b.number), ['26.4901'])
  assert.deepEqual(filterList(data.businesses, { ...all, group: 'entwurf' }), [])
  // Reihenfolge: nichts freigegeben zuerst, noch ohne Text zuletzt
  assert.equal(data.businesses[0].state, 'nichts')
  assert.equal(data.businesses.at(-1).state, 'offen')
})

test('Session-Wahl: «Alle» zuerst und vorgewählt, dann die neuste Session, über Legislaturen', () => {
  assert.deepEqual(scopeOptions(data), [
    { value: 'alle', label: 'Alle' },
    { value: '5301', label: 'Aktuelle Session', name: 'Wintersession 2027' },
  ])
  // Vorwahl und unbekannte Werte: «Alle»
  assert.equal(scopeOf(data, 'alle'), 'alle')
  assert.equal(scopeOf(data, ''), 'alle')
  assert.equal(scopeOf(data, '5216'), 'alle')
  assert.equal(scopeOf(data, '5301'), '5301')
  assert.deepEqual(scopeOptions({ ...data, sessions: {} }), [{ value: 'alle', label: 'Alle' }])
  // «Alle» umfasst die 52. und die 53. Legislatur, die Auswahl einer Session bleibt
  assert.equal(data.businesses.filter((b) => inSession(b, all)).length, data.businesses.length)
  assert.deepEqual(filterList(data.businesses, { ...all, session: '5301' }).map((b) => b.number), ['27.4910'])
  assert.deepEqual(filterList(data.businesses, { ...all, sub: '5301' }).map((b) => b.number), ['27.4910'])
  // Legislatur aus den Sessionen des Geschäfts, nicht aus der neusten Session der Daten
  assert.deepEqual(legislatures(biz('26.4905')), [52])
  assert.equal(legislatureText(biz('26.4905')), 'der 52. Legislatur')
  assert.equal(legislatureText(biz('27.4910')), 'der 53. Legislatur')
  const both = { ...biz('26.4905'), sessions: [5301, 5216, 5215] }
  assert.deepEqual(legislatures(both), [52, 53])
  assert.equal(legislatureText(both), 'der 52. und 53. Legislatur')
  assert.equal(legislatureText({ ...both, sessions: [5401, 5216, 5301] }), 'der 52., 53. und 54. Legislatur')
  assert.equal(legislatureText({ ...both, sessions: [] }), '')
})

test('Harte Befunde: Freigeben in dieser Sprache nur mit «harte Regel übersteuern»', () => {
  const b = biz('26.4901')
  assert.equal(hardFindings(b, 'summaryEasy', 'fr').length, 1)
  assert.equal(hardFindings(b, 'summaryEasy', 'de').length, 0)
  // Weicher Befund (Zahl ohne Beleg): Freigeben geht in allen Sprachen, ohne Übersteuern
  const soft = approveOptions({}, b, 'summary', data.labels, data.hard)
  assert.ok(LANGS.every((l) => soft[l].allowed && !soft[l].needsOverride && !canOverride(soft[l])))
  const hard = approveOptions({}, b, 'summaryEasy', data.labels, data.hard)
  assert.equal(hard.fr.allowed, true)
  assert.equal(hard.fr.reason, null)
  // Der Hinweis sagt, dass die Sprache erst mit dem Übersteuern freigegeben werden kann
  assert.equal(hard.fr.note, 'harte Regel: Satz ohne Beleg · lässt sich erst mit «harte Regel übersteuern» freigeben')
  assert.deepEqual(hard.fr.checks, ['sentence_without_fact'])
  assert.deepEqual(hard.fr.blocked, [])
  assert.ok(hard.fr.needsOverride && canOverride(hard.fr))
  // Ohne Übersteuern nicht wählbar, mit Übersteuern schon
  assert.equal(selectable(hard.fr, false), false)
  assert.equal(selectable(hard.fr, true), true)
  assert.ok(hard.de.allowed && hard.it.allowed && !hard.de.needsOverride)
  // Schalter fr ohne Übersteuern: nichts im Entwurf; mit Übersteuern: Freigabe mit override
  assert.deepEqual(setLang({}, b, 'summaryEasy', 'fr', true, false, data.hard), {})
  assert.deepEqual(actionsOf(setLang({}, b, 'summaryEasy', 'fr', true, true, data.hard), b), [
    { kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } },
  ])
  // Übersteuern ohne harten Befund zählt nicht (de ist automatisch freigegeben: «von Hand freigeben»)
  assert.deepEqual(actionsOf(setLang({}, b, 'summaryEasy', 'de', true, true, data.hard), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de'] }])
  // «Alle freigeben»: de und it gelten schon (automatisch), fr braucht «harte Regel übersteuern»
  assert.deepEqual(approveAllLangs({}, b, 'summaryEasy', data.hard), [])
  // Harter Befund im deutschen Kurztext: erst mit Übersteuern
  const unknown = approveOptions({}, biz('26.4903'), 'teaser', data.labels, data.hard)
  assert.ok(unknown.de.allowed && unknown.de.needsOverride)
  assert.deepEqual(unknown.de.checks, ['unknown_fact'])
  assert.ok(selectable(unknown.fr, false) && selectable(unknown.it, false))
  // Ohne Text in einer Sprache kein Freigeben und kein Übersteuern (missing_text)
  const missing = approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard)
  assert.equal(missing.de.reason, 'kein Text in dieser Sprache')
  assert.ok(!missing.de.allowed && !canOverride(missing.de) && !selectable(missing.de, true))
  assert.deepEqual(missing.de.checks, [])
})

test('Häkchen «harte Regel übersteuern» ohne Bearbeitung: gibt frei und nimmt zurück (21.12.2026)', () => {
  const b = biz('26.4901')
  const opts = approveOptions({}, b, 'summaryEasy', data.labels, data.hard)
  assert.equal(langOverridden({}, b, 'summaryEasy', 'fr', opts.fr), false)
  // An: fr von Hand freigegeben, mit den Regeln mit aktuellem hartem Befund
  const on = setLang({}, b, 'summaryEasy', 'fr', true, true, data.hard)
  assert.deepEqual(actionsOf(on, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  assert.equal(langOverridden(on, b, 'summaryEasy', 'fr', opts.fr), true)
  // Sprachen ohne harten Befund haben kein Häkchen
  assert.equal(langOverridden(on, b, 'summaryEasy', 'de', opts.de), false)
  // Aus: Übersteuern und die Freigabe, die es gesetzt hat, fallen weg; andere Sprachen bleiben
  assert.deepEqual(setLang(on, b, 'summaryEasy', 'fr', false, false, data.hard), {})
  const both = setLang(on, b, 'summaryEasy', 'de', true, false, data.hard)
  assert.deepEqual(actionsOf(setLang(both, b, 'summaryEasy', 'fr', false, false, data.hard), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de'] }])
  // Neuer harter Befund: das Häkchen ist wieder aus, bis es neu gesetzt ist
  const more = { ...opts.fr, checks: [...opts.fr.checks, 'fact_marker'] }
  assert.equal(langOverridden(on, b, 'summaryEasy', 'fr', more), false)
  // Nie übersteuerbar (missing_text): kein Häkchen, keine Freigabe
  const missing = approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard)
  assert.ok(!missing.de.needsOverride && !canOverride(missing.de))
  assert.equal(langOverridden({}, biz('25.4908'), 'summaryEasy', 'de', missing.de), false)
  assert.deepEqual(setLang({}, biz('25.4908'), 'summaryEasy', 'de', true, true, data.hard), {})
  // Nie übersteuerbar (quote_not_found am ganzen Geschäft): kein Häkchen, keine Freigabe
  const quote = biz('26.4911')
  const q = approveOptions({}, quote, 'summary', data.labels, data.hard)
  for (const l of LANGS) {
    assert.ok(!q[l].needsOverride && !canOverride(q[l]), l)
    assert.equal(langOverridden({}, quote, 'summary', l, q[l]), false)
    assert.deepEqual(setLang({}, quote, 'summary', l, true, true, data.hard), {})
  }
})

test('Häkchen «harte Regel übersteuern»: neuer harter Befund nach dem Übersteuern im Entwurf', () => {
  // Entwurf von vorher: fr übersteuert «Satz ohne Beleg»; neue Daten bringen einen zweiten harten Befund
  const b = biz('26.4901')
  const draft = setLang({}, b, 'summaryEasy', 'fr', true, true, data.hard)
  const later = structuredClone(b)
  const old = later.findings.find((f) => f.check === 'sentence_without_fact')
  later.findings.push({ ...old, check: 'fact_marker', label: 'Belegmarke', sentence: 1 })
  const o = approveOptions(draft, later, 'summaryEasy', data.labels, data.hard).fr
  assert.deepEqual(o.checks, ['sentence_without_fact', 'fact_marker'])
  // Häkchen aus, die Sprache steht aber noch mit dem alten Übersteuern im Entwurf
  assert.equal(langOverridden(draft, later, 'summaryEasy', 'fr', o), false)
  assert.equal(langOn(draft, later, 'summaryEasy', 'fr'), true)
  assert.deepEqual(actionsOf(draft, later), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  // «zurücknehmen»: Sprache und Übersteuern fallen aus dem Entwurf
  assert.deepEqual(setLang(draft, later, 'summaryEasy', 'fr', false, false, data.hard), {})
  // Neu ankreuzen: übersteuert alle aktuellen Regeln, das Häkchen ist wieder an
  const again = setLang(draft, later, 'summaryEasy', 'fr', true, true, data.hard)
  assert.deepEqual(actionsOf(again, later), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact', 'fact_marker'] } }])
  assert.equal(langOverridden(again, later, 'summaryEasy', 'fr', approveOptions(again, later, 'summaryEasy', data.labels, data.hard).fr), true)
})

test('Schalter: sofort im Entwurf, Übersteuern hängt an der Sprache, keine fällt still weg', () => {
  const b = biz('26.4901')
  const opts = approveOptions({}, b, 'summaryEasy', data.labels, data.hard)
  // fr mit Übersteuern an, dann de «von Hand freigeben»
  let d = setLang({}, b, 'summaryEasy', 'fr', true, true, data.hard)
  d = setLang(d, b, 'summaryEasy', 'de', true, false, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } }])
  assert.ok(langOn(d, b, 'summaryEasy', 'fr') && langOn(d, b, 'summaryEasy', 'de') && !langOn(d, b, 'summaryEasy', 'it'))
  // Zustand im Entwurf, pro Sprache und für die Textart in Worten
  assert.deepEqual(langDraft(d, b, 'summaryEasy', 'fr'), { state: 'hand', over: ['sentence_without_fact'], edited: false })
  assert.equal(langDraft(d, b, 'summaryEasy', 'it'), null)
  assert.equal(kindMode(d, b, 'summaryEasy'), 'approve')
  assert.equal(kindDraftText(d, b, 'summaryEasy', data.labels), 'freigegeben de, fr · übersteuert fr Satz ohne Beleg')
  assert.equal(kindDraftText(d, b, 'teaser', data.labels), null)
  // Schalter aus nimmt das Übersteuern mit; die letzte Sprache aus leert den Entwurf
  const off = setLang(d, b, 'summaryEasy', 'fr', false, false, data.hard)
  assert.deepEqual(actionsOf(off, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de'] }])
  assert.deepEqual(setLang(off, b, 'summaryEasy', 'de', false, false, data.hard), {})
  // Wieder an ohne Übersteuern: geht nicht (harter Befund)
  assert.equal(setLang(off, b, 'summaryEasy', 'fr', true, false, data.hard), off)
  // Der Hinweis bei der Sprache zeigt das Übersteuern, nicht mehr «lässt sich erst mit …»
  assert.equal(langNote(opts.fr, [], data.labels), 'harte Regel: Satz ohne Beleg · lässt sich erst mit «harte Regel übersteuern» freigeben')
  assert.equal(langNote(opts.fr, opts.fr.checks, data.labels), 'übersteuert: Satz ohne Beleg')
  assert.equal(langNote(opts.de, [], data.labels), null)
  // Abgelehnt oder aufgehoben im Entwurf: kein Schalter
  const rej = setAction({}, b, { kind: 'summaryEasy', action: 'reject' })
  assert.equal(setLang(rej, b, 'summaryEasy', 'de', true, false, data.hard), rej)
  assert.equal(kindMode(rej, b, 'summaryEasy'), 'reject')
  assert.equal(kindDraftText(rej, b, 'summaryEasy', data.labels), 'abgelehnt')
  assert.deepEqual(langDraft(rej, b, 'summaryEasy', 'de'), { state: 'abgelehnt', over: [], edited: false })
  // Ohne Datei kein Entwurf
  assert.deepEqual(setLang({}, biz('26.4905'), 'teaser', 'de', true), {})
})

test('Alle freigeben: nur Sprachen, die noch nicht freigegeben sind, ohne Übersteuern', () => {
  const b = biz('26.4901')
  // Zusammenfassung: weicher Befund in allen Sprachen
  assert.deepEqual(approveAllLangs({}, b, 'summary', data.hard), ['de', 'fr', 'it'])
  const d = approveAll({}, b, 'summary', data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summary', action: 'approve', languages: ['de', 'fr', 'it'] }])
  assert.deepEqual(approveAllLangs(d, b, 'summary', data.hard), [])
  assert.equal(approveAll(d, b, 'summary', data.hard), d)
  // Nach einer einzelnen Sprache die übrigen; automatisch freigegebene bleiben unberührt
  const mixed = structuredClone(b)
  mixed.kinds.summary.langs.fr = 'freigegeben'
  const one = setLang({}, mixed, 'summary', 'it', true, false, data.hard)
  assert.deepEqual(approveAllLangs(one, mixed, 'summary', data.hard), ['de'])
  assert.deepEqual(actionsOf(approveAll(one, mixed, 'summary', data.hard), mixed)[0].languages, ['de', 'it'])
  // Gültig von Hand freigegeben: nichts mehr
  assert.deepEqual(approveAllLangs({}, biz('25.4902'), 'summary', data.hard), [])
  // Bearbeitete Sprache: gilt durch die Bearbeitung, nicht im Knopf
  const ed = setEdit({}, b, { kind: 'summary', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] })
  assert.deepEqual(approveAllLangs(ed, b, 'summary', data.hard), ['fr', 'it'])
  // Abgelehnt im Entwurf: nichts
  assert.deepEqual(approveAllLangs(setAction({}, b, { kind: 'summary', action: 'reject' }), b, 'summary', data.hard), [])
})

test('Bearbeitung: gibt die Sprache frei; harte Regel übersteuern direkt im Entwurf', () => {
  const b = biz('26.4901')
  const edited = setEdit({}, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'La Confédération devrait payer pour cela.', facts: ['f2'] })
  const after = approveOptions(edited, b, 'summaryEasy', data.labels, data.hard)
  assert.ok(after.fr.allowed && after.fr.viaEdit && !after.fr.needsOverride)
  assert.equal(selectable(after.fr, true), false) // Häkchen gesetzt durch die Bearbeitung
  // «harte Regel übersteuern» nur mit Regeln, die hier einen harten Befund haben
  assert.deepEqual(after.fr.checks, ['sentence_without_fact'])
  assert.ok(canOverride(after.fr))
  // Ohne Übersteuern bleibt die Bearbeitung allein (keine Freigabe nötig)
  assert.deepEqual(actionsOf(edited, b), [])
  assert.equal(kindDraftText(edited, b, 'summaryEasy', data.labels), 'freigegeben fr · 1 Satz bearbeitet')
  assert.deepEqual(langDraft(edited, b, 'summaryEasy', 'fr'), { state: 'hand', over: [], edited: true })
  // Der Schalter lässt eine bearbeitete Sprache in Ruhe
  assert.equal(setLang(edited, b, 'summaryEasy', 'fr', true, true, data.hard), edited)
  assert.equal(setLang(edited, b, 'summaryEasy', 'fr', false, false, data.hard), edited)
  // Das Häkchen der bearbeiteten Sprache schreibt direkt in den Entwurf; override gilt nur für
  // Sprachen der Freigabe, darum kommt fr hinein
  const d = setEditOverride(edited, b, 'summaryEasy', 'fr', after.fr.checks, true, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  assert.equal('held' in payload(d)[20264901], false) // nur im Editor
  assert.equal(draftSize(d).changes, 2)
  // Schalter der übrigen Sprachen behalten das Übersteuern der bearbeiteten Sprache
  const opts = approveOptions(d, b, 'summaryEasy', data.labels, data.hard)
  const pend = actionsOf(d, b)[0]
  const both = setLang(setLang(d, b, 'summaryEasy', 'de', true, false, data.hard), b, 'summaryEasy', 'it', true, false, data.hard)
  assert.deepEqual(actionsOf(both, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr', 'it'], override: { fr: ['sentence_without_fact'] } }])
  assert.equal(kindDraftText(both, b, 'summaryEasy', data.labels), 'freigegeben de, fr, it · übersteuert fr Satz ohne Beleg · 1 Satz bearbeitet')
  // Hinweis der bearbeiteten Sprache: was im Entwurf übersteuert ist
  assert.equal(langNote(opts.fr, pend.override.fr, data.labels), 'übersteuert: Satz ohne Beleg')
  // Übersteuern aus: mit der letzten Regel geht die Sprache wieder aus der Freigabe
  assert.deepEqual(actionsOf(setEditOverride(d, b, 'summaryEasy', 'fr', after.fr.checks, false, data.hard), b), [])
  // Bearbeitung verwerfen: Übersteuern und Sprache fallen weg, nichts wird still freigegeben
  assert.deepEqual(clearEdit(d, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2 }), {})
  assert.deepEqual(actionsOf(clearEdit(both, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2 }), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'it'] }])
  // Bearbeitung gleich wie der Satz in der Datei: fällt weg, ebenso das Übersteuern
  const orig = b.texts.fr.summaryEasy[1]
  assert.deepEqual(setEdit(d, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: orig.text, facts: orig.facts ?? [] }), {})
  // Ohne Bearbeitung kein direktes Übersteuern
  assert.deepEqual(setEditOverride({}, b, 'summaryEasy', 'fr', ['sentence_without_fact'], true, data.hard), {})
  // Bearbeitung in einer Sprache ohne harten Befund: kein Häkchen
  const de = approveOptions(setEdit({}, b, { kind: 'summaryEasy', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] }), b, 'summaryEasy', data.labels, data.hard)
  assert.deepEqual(de.de.checks, [])
  assert.ok(!canOverride(de.de))
  assert.equal(de.de.note, null)
  // Harter Befund in der bearbeiteten Sprache: das Häkchen «harte Regel übersteuern»
  const other = approveOptions(setEdit({}, biz('26.4903'), { kind: 'teaser', lang: 'de', sentence: 1, text: 'Ein Postulat verlangt einen Bericht.', facts: ['f1'] }), biz('26.4903'), 'teaser', data.labels, data.hard)
  assert.deepEqual(other.de.checks, ['unknown_fact'])
  assert.ok(canOverride(other.de) && other.de.note === 'harte Regel: Beleg unbekannt')
})

test('Name eines Ratsmitglieds: Hinweis, sperrt nicht und braucht kein Übersteuern (seit config/texts.yaml 0.22.0)', () => {
  // 26.4912: Satz 3 der deutschen Zusammenfassung nennt einen erfundenen vollen Namen (wie in
  // tests/test_texts_override.py); der Befund ist ein Hinweis (warn), keine harte Regel
  const b = biz('26.4912')
  assert.ok(!data.hard.includes('person_name'))
  const name = b.findings.find((f) => f.check === 'person_name')
  assert.ok(name.level === 'warn' && !name.hard)
  assert.equal(overriddenIn(b, name, 'summary', 'de'), false)
  assert.deepEqual(hardFindings(b, 'summary', 'de'), [])
  assert.equal('fullName' in b.kinds.summary, false)
  // Ältere Daten mit fullName: ohne Wirkung
  const odd = normalize({ businesses: [{ id: 1, state: 'teil', kinds: { summary: { state: 'gesperrt', fullName: ['de'] } } }] })
  assert.equal('fullName' in odd.businesses[0].kinds.summary, false)
  // Freigeben ohne Übersteuern, auch in der bearbeiteten Sprache kein Häkchen
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  for (const l of LANGS) assert.ok(opts[l].allowed && !opts[l].needsOverride && !canOverride(opts[l]) && opts[l].reason === null, l)
  assert.deepEqual(actionsOf(setLang({}, b, 'summary', 'fr', true, false, data.hard), b), [{ kind: 'summary', action: 'approve', languages: ['fr'] }])
  const d = setEdit({}, b, { kind: 'summary', lang: 'de', sentence: 3, text: 'Laut Anna Muster gilt das Gesetz neu.', facts: ['f1'] })
  const e = approveOptions(d, b, 'summary', data.labels, data.hard)
  assert.ok(e.de.allowed && e.de.viaEdit && !canOverride(e.de) && e.de.note === null)
  assert.deepEqual(payload(d)[b.id].edits, [{ kind: 'summary', lang: 'de', sentence: 3, text: 'Laut Anna Muster gilt das Gesetz neu.', facts: ['f1'] }])
})

test('Übersteuert pro Textart und Sprache, aus kinds[K].overridden', () => {
  const b = biz('25.4902')
  const marker = b.findings.find((f) => f.check === 'fact_marker')
  assert.equal(overriddenIn(b, marker, 'summary', 'de'), true)
  assert.equal(marker.hard, true) // hard bleibt
  assert.equal(overriddenIn(biz('26.4903'), biz('26.4903').findings.find((f) => f.check === 'unknown_fact'), 'teaser', 'de'), false)
  assert.equal(overriddenIn(b, { check: 'ai_contradiction', level: 'fail', hard: false, overridden: true, kind: 'summary', lang: 'de' }, 'summary', 'de'), false) // nur harte
  assert.deepEqual(b.kinds.summary.overridden, { de: ['fact_marker'] })
  assert.deepEqual(biz('26.4901').kinds.summary.overridden, {})
  assert.deepEqual(biz('26.4905').kinds.summary.overridden, {}) // ohne Datei ergänzt
  assert.equal(b.kinds.summary.state, 'hand')
  // Befund ohne Textart: übersteuert in der Textart, die ihn in jeder Sprache übersteuert, nicht
  // aus findings[].overridden (das gilt nur überall)
  const loose = structuredClone(b)
  const fact = { check: 'unknown_fact', label: 'Beleg unbekannt', level: 'fail', hard: true, overridden: false, source: 'regel', lang: 'de', kind: null, sentence: null, detail: '' }
  loose.kinds.summary.overridden = { de: ['unknown_fact'], fr: ['unknown_fact'], it: ['unknown_fact'] }
  assert.equal(overriddenIn(loose, fact, 'summary', 'fr'), true)
  assert.equal(overriddenIn(loose, fact, 'teaser', 'fr'), false)
  assert.equal(overriddenIn(loose, { ...fact, overridden: true }, 'teaser', 'de'), false)
  loose.kinds.summary.overridden = { de: ['unknown_fact'], fr: ['unknown_fact'] }
  assert.equal(overriddenIn(loose, fact, 'summary', 'de'), false) // it fehlt
  // An der Textart ohne Sprache: in der gewählten Sprache
  const kindOnly = { ...fact, kind: 'summary', lang: null }
  assert.equal(overriddenIn(loose, kindOnly, 'summary', 'fr'), true)
  assert.equal(overriddenIn(loose, kindOnly, 'summary', 'it'), false)
  // Nie übersteuerbar, auch wenn die Daten es nennen
  loose.kinds.summary.overridden = { de: ['quote_not_found'], fr: ['quote_not_found'], it: ['quote_not_found'] }
  assert.equal(overriddenIn(loose, { ...fact, check: 'quote_not_found' }, 'summary', 'de'), false)
  // Gültig freigegeben (auch mit übersteuertem Befund): nicht neu wählbar, kein neues Übersteuern
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  assert.ok(opts.de.approved && !selectable(opts.de, true) && !canOverride(opts.de))
  assert.equal(opts.de.note, null)
  // Freigabe verfallen (Text geändert): Übersteuern wieder nötig, mit den harten Regeln dort
  const gone = structuredClone(b)
  gone.kinds.summary.langs.de = 'gesperrt'
  const again = approveOptions({}, gone, 'summary', data.labels, data.hard)
  assert.ok(again.de.needsOverride && !again.de.approved)
  assert.deepEqual(actionsOf(setLang({}, gone, 'summary', 'de', true, true, data.hard), gone), [{ kind: 'summary', action: 'approve', languages: ['de'], override: { de: ['fact_marker'] } }])
  assert.equal(overrideText({ fr: ['sentence_without_fact', 'fact_marker'], de: ['unknown_fact'] }, data.labels), 'de Beleg unbekannt; fr Satz ohne Beleg, Belegmarke im Text')
})

test('Nie übersteuerbar: missing_text und quote_not_found wie review.not_overridable', () => {
  // Gleiche Liste wie config/texts.yaml (review.not_overridable)
  const yaml = readFileSync(join(import.meta.dirname, '..', '..', 'config', 'texts.yaml'), 'utf-8')
  const block = /^ {2}not_overridable:\n((?: {4}- .+\n)+)/m.exec(yaml)
  assert.ok(block, 'review.not_overridable fehlt in config/texts.yaml')
  assert.deepEqual([...block[1].matchAll(/- (\S+)/g)].map((m) => m[1]), [...NO_OVERRIDE])
  // Zitat nicht im amtlichen Text (ohne Textart): sperrt jede Sprache, kein Übersteuern, kein Freigeben
  const b = biz('26.4911')
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  for (const l of LANGS) {
    assert.deepEqual(opts[l].blocked, ['quote_not_found'])
    assert.deepEqual(opts[l].checks, [])
    assert.ok(!opts[l].allowed && !canOverride(opts[l]) && !selectable(opts[l], true), l)
    assert.equal(opts[l].reason, 'nicht freizugeben, nie übersteuerbar: Zitat steht nicht im amtlichen Text')
    assert.equal(opts[l].note, null)
  }
  assert.deepEqual(approveAllLangs({}, b, 'summary', data.hard), [])
  // Auch mit Übersteuern kommt nichts in die Freigabe
  for (const l of LANGS) assert.deepEqual(setLang({}, b, 'summary', l, true, true, data.hard), {})
  // Was hilft: nicht Bearbeiten, nur «Von Grund auf neu schreiben lassen»
  const hint = blockedHint(opts, data.labels)
  assert.match(hint, /^«Zitat steht nicht im amtlichen Text» lässt sich nie übersteuern/)
  assert.match(hint, /Bearbeiten und «Neu schreiben lassen» ändern die Belegliste nicht/)
  assert.match(hint, /«Von Grund auf neu schreiben lassen»/)
  assert.equal(blockedHint(approveOptions({}, biz('26.4901'), 'summaryEasy', data.labels, data.hard), data.labels), null)
  // Neben einer übersteuerbaren Regel: auch diese wird nicht angeboten (die Sprache bliebe gesperrt)
  const mixed = structuredClone(biz('26.4901'))
  mixed.findings.push({ ...b.findings[0] })
  const m = approveOptions({}, mixed, 'summaryEasy', data.labels, data.hard)
  assert.deepEqual(m.fr.checks, [])
  assert.equal(m.fr.reason, 'nicht freizugeben, nie übersteuerbar: Zitat steht nicht im amtlichen Text')
  assert.equal(m.fr.note, 'harte Regel: Satz ohne Beleg')
  // Bearbeitet: die Sprache bleibt in der Freigabe der Bearbeitung, ohne Übersteuern
  const ed = setEdit({}, mixed, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'Texte nouveau.', facts: ['f2'] })
  const e = approveOptions(ed, mixed, 'summaryEasy', data.labels, data.hard)
  assert.ok(e.fr.allowed && e.fr.viaEdit && !canOverride(e.fr))
  assert.equal(e.fr.note, 'harte Regel: Satz ohne Beleg · harte Regel, nie übersteuerbar: Zitat steht nicht im amtlichen Text')
  // An einem Satz (falls die Regel einmal so meldet): bearbeiten oder neu schreiben lassen
  const atSentence = structuredClone(biz('26.4901'))
  atSentence.findings.push({ ...b.findings[0], kind: 'summaryEasy', lang: 'fr', sentence: 1 })
  assert.match(blockedHint(approveOptions({}, atSentence, 'summaryEasy', data.labels, data.hard), data.labels), /Den Satz mit einem anderen Beleg bearbeiten oder neu schreiben lassen/)
  // Kein Text: Grund wie bisher
  assert.equal(approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard).de.reason, 'kein Text in dieser Sprache')
})

test('Bearbeitete Sprache, schon vorher freigegeben: Verwerfen stellt die Freigabe wieder her', () => {
  const b = biz('26.4901')
  const slot = { kind: 'summaryEasy', lang: 'fr', sentence: 2 }
  let d = setAction({}, b, { kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } })
  d = setEdit(d, b, { ...slot, text: 'Texte nouveau.', facts: ['f2'] })
  d = setEditOverride(d, b, 'summaryEasy', 'fr', ['fact_marker'], true, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact', 'fact_marker'] } }])
  // Beide Regeln aus: fr bleibt in der Freigabe, denn sie stand schon vorher darin
  d = setEditOverride(d, b, 'summaryEasy', 'fr', ['sentence_without_fact'], false, data.hard)
  d = setEditOverride(d, b, 'summaryEasy', 'fr', ['fact_marker'], false, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'] }])
  // Bearbeitung verworfen: die Freigabe wie vor dem ersten Häkchen
  assert.deepEqual(actionsOf(clearEdit(d, b, slot), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } }])
  // «Rückgängig» nimmt auch das direkte Übersteuern weg; Verwerfen stellt danach nichts her
  const undone = clearAction(setEditOverride(d, b, 'summaryEasy', 'fr', ['fact_marker'], true, data.hard), b, 'summaryEasy')
  assert.deepEqual(actionsOf(undone, b), [])
  assert.deepEqual(clearEdit(undone, b, slot), {})
  // Ablehnen nimmt Bearbeitungen und ihr Übersteuern weg
  const rejected = setAction(setEditOverride(d, b, 'summaryEasy', 'fr', ['fact_marker'], true, data.hard), b, { kind: 'summaryEasy', action: 'reject' })
  assert.deepEqual(payload(rejected)[20264901], { base: b.fileHash, actions: [{ kind: 'summaryEasy', action: 'reject' }], edits: [] })
  assert.equal('held' in rejected[20264901], false)
})

test('Offene Bearbeitungen: Speichern warnt, keine geht still verloren', () => {
  const b = biz('26.4901')
  const orig = b.texts.fr.summaryEasy[1]
  const open = { id: b.id, kind: 'summaryEasy', lang: 'fr', n: 2, text: orig.text, facts: [...(orig.facts ?? [])] }
  assert.equal(openKey(open), '20264901:summaryEasy:fr:2')
  // Nur geöffnet oder nur Leerzeichen anders: nichts zu melden
  assert.deepEqual(looseEdits(data, {}, [open]), [])
  assert.deepEqual(looseEdits(data, {}, [{ ...open, text: `  ${orig.text} ` }]), [])
  // Anderer Text oder anderer Beleg: nicht übernommen
  const changed = { ...open, text: 'Texte nouveau.' }
  assert.deepEqual(looseEdits(data, {}, [changed]), [changed])
  assert.equal(looseEdits(data, {}, [{ ...open, facts: ['f2'] }]).length, 1)
  // Belege in anderer Folge zählen nicht als Änderung
  const de = { id: b.id, kind: 'summary', lang: 'de', n: 1, text: b.texts.de.summary[0].text, facts: [...b.texts.de.summary[0].facts].reverse() }
  assert.deepEqual(looseEdits(data, {}, [de]), [])
  // Übernommen: gleich wie im Entwurf
  const d = setEdit({}, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: changed.text, facts: changed.facts })
  assert.deepEqual(looseEdits(data, d, [changed]), [])
  assert.equal(looseEdits(data, d, [open]).length, 1)
  // Ohne Geschäft oder Satz: nichts
  assert.deepEqual(looseEdits(data, {}, [{ ...changed, n: 9 }, { ...changed, id: 1 }]), [])
})

test('Freigabe von Hand nur aus langs (gültiger Hash), nicht aus review.kinds.languages', () => {
  const b = structuredClone(biz('25.4902'))
  assert.deepEqual(approveAllLangs({}, b, 'summary', data.hard), [])
  // Text in fr geändert: Freigabe verfallen, auch wenn review.kinds sie noch nennt
  b.kinds.summary.langs.fr = 'gesperrt'
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  assert.equal(opts.fr.approved, false)
  assert.ok(opts.de.approved && opts.it.approved)
  assert.deepEqual(approveAllLangs({}, b, 'summary', data.hard), ['fr'])
  assert.deepEqual(b.review.kinds.summary.languages, ['de', 'fr', 'it'])
})

test('Entwurf: eine Aktion pro Textart, Bearbeitungen pro Satz, Form wie Spec 6', () => {
  const b = biz('26.4901')
  let d = setAction({}, b, { kind: 'summary', action: 'approve', languages: ['it', 'de', 'fr', 'de'] })
  d = setAction(d, b, { kind: 'teaser', action: 'reset' })
  d = setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 2, text: '  Der Bund soll dafür  zusätzliche Mittel bereitstellen. ', facts: ['f2', 'f2'] })
  d = setEdit(d, b, { kind: 'summary', lang: 'fr', sentence: 3, delete: true })
  assert.deepEqual(draftSize(d), { businesses: 1, changes: 4 })
  assert.deepEqual(payload(d), {
    20264901: {
      base: b.fileHash,
      actions: [
        { kind: 'teaser', action: 'reset' },
        { kind: 'summary', action: 'approve', languages: ['de', 'fr', 'it'] },
      ],
      edits: [
        { kind: 'summary', lang: 'de', sentence: 2, text: 'Der Bund soll dafür zusätzliche Mittel bereitstellen.', facts: ['f2'] },
        { kind: 'summary', lang: 'fr', sentence: 3, delete: true },
      ],
      // Bearbeitung in de: fr und it danach neu übersetzen (vorgewählt)
      translate: { session: 5216, kinds: ['summary'] },
    },
  })
  const shown = shownSentences(d, b, 'summary', 'de')
  assert.equal(shown[1].edited, true)
  assert.equal(shown[1].original.text, 'Der Bund soll dafür jedes Jahr zusätzliche Mittel bereitstellen.')
  assert.equal(shownSentences(d, b, 'summary', 'fr')[2].deleted, true)
  // Ablehnen schliesst Bearbeitungen derselben Textart aus, eine Bearbeitung hebt Ablehnen auf
  const rejected = setAction(d, b, { kind: 'summary', action: 'reject' })
  assert.deepEqual(payload(rejected)[20264901].edits, [])
  const again = setEdit(rejected, b, { kind: 'summary', lang: 'it', sentence: 1, text: 'Testo nuovo.', facts: ['f1'] })
  assert.deepEqual(payload(again)[20264901].actions.map((a) => a.action), ['reset'])
  // Unveränderte Bearbeitung fällt weg, leerer Entwurf entfernt das Geschäft
  const same = setEdit({}, b, { kind: 'teaser', lang: 'de', sentence: 1, text: b.texts.de.teaser[0].text, facts: ['f1'] })
  assert.deepEqual(same, {})
  assert.deepEqual(clearAction(setAction({}, b, { kind: 'teaser', action: 'reject' }), b, 'teaser'), {})
  assert.deepEqual(setAction({}, b, { kind: 'teaser', action: 'approve', languages: [] }), {})
  // Übersteuern nur für Sprachen der Freigabe, ohne leere Listen und Doppel; ohne Übersteuern kein Feld
  const over = setAction({}, b, { kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact', 'sentence_without_fact'], de: ['fact_marker'], it: [] } })
  assert.deepEqual(payload(over)[20264901].actions, [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  const plain = setAction({}, b, { kind: 'summaryEasy', action: 'approve', languages: ['de'], override: { fr: ['sentence_without_fact'] } })
  assert.deepEqual(payload(plain)[20264901].actions, [{ kind: 'summaryEasy', action: 'approve', languages: ['de'] }])
  // Eine Bearbeitung derselben Textart lässt die Freigabe mit Übersteuern stehen
  const kept = setEdit(over, b, { kind: 'summaryEasy', lang: 'fr', sentence: 1, text: 'Texte nouveau.', facts: ['f1'] })
  assert.deepEqual(payload(kept)[20264901].actions, payload(over)[20264901].actions)
  // Ohne Datei kein Entwurf
  assert.deepEqual(setAction({}, biz('26.4905'), { kind: 'teaser', action: 'reject' }), {})
})

test('Was die Oberfläche anbietet', () => {
  assert.equal(canAct(biz('26.4901')), true)
  assert.equal(canAct(biz('26.4904')), false) // zu wenig amtlicher Text
  assert.equal(canAct(biz('25.4906')), false) // Quelle geändert
  assert.equal(canRegenerate(biz('25.4906')) && canRegenerate(biz('25.4907')), true)
  assert.equal(canRewrite(biz('26.4901'), 'summary'), true)
  assert.equal(canRewrite(biz('26.4901'), 'teaser'), false) // freigegeben
  assert.equal(canRewrite(biz('25.4908'), 'summary'), false) // abgelehnt (Eingriff)
  // Abgelehnte Textart: nur «von Grund auf neu», für das ganze Geschäft
  assert.equal(canRegenerateKind(biz('25.4908'), 'summary'), true)
  assert.equal(canRegenerateKind(biz('25.4908'), 'teaser'), false)
  assert.equal(canRegenerateKind(biz('26.4901'), 'summary'), false)
  // Textart fehlt (keine Sätze): neu schreiben, wenn die Bedingungen erfüllt sind
  assert.deepEqual(rewriteOption(biz('25.4908'), 'summaryEasy'), { allowed: true, reason: null })
  // Drei Textarten von Hand abgelehnt: «abgelehnt», aber bedienbar («Ablehnung aufheben»)
  const all3 = biz('25.4914')
  assert.equal(all3.state, 'abgelehnt')
  assert.ok(kindsRejected(all3) && canAct(all3) && canRegenerate(all3))
  assert.equal(rewriteOption(all3, 'summary'), null)
  // Das ganze Geschäft abgelehnt (review.status): nicht bedienbar, nur von Grund auf neu
  assert.ok(!kindsRejected(biz('25.4907')) && !canAct(biz('25.4907')))
  // Ältere Daten zählten es als «nichts»: normalize macht «abgelehnt» daraus
  const old = normalize({ ...raw, businesses: raw.businesses.map((b) => (b.number === '25.4914' ? { ...b, state: 'nichts' } : b)) })
  assert.equal(old.businesses.find((b) => b.number === '25.4914').state, 'abgelehnt')
  const two = structuredClone(raw.businesses.find((b) => b.number === '25.4914'))
  delete two.review.kinds.summaryEasy
  assert.equal(normalize({ businesses: [{ ...two, state: 'nichts' }] }).businesses[0].state, 'nichts')
  assert.equal(normalize({ businesses: [{ ...two, state: 'quelle' }] }).businesses[0].state, 'quelle')
})

test('Ganzes Geschäft ablehnen: drei reject im Entwurf, Rückgängig, Ablehnung aufheben', () => {
  const b = biz('26.4901')
  // Vorher im Entwurf: Freigabe und Bearbeitung; beides fällt weg
  let before = approveAll({}, b, 'summary', data.hard)
  before = setEdit(before, b, { kind: 'teaser', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] })
  const d = rejectWhole(before, b)
  assert.deepEqual(payload(d)[20264901], {
    base: b.fileHash,
    actions: [
      { kind: 'teaser', action: 'reject' },
      { kind: 'summary', action: 'reject' },
      { kind: 'summaryEasy', action: 'reject' },
    ],
    edits: [],
  })
  assert.ok(wholeInDraft(d, b) && !wholeInDraft(before, b) && !wholeInDraft({}, b))
  // Rückgängig am Band: der Entwurf des Geschäfts wie vorher; ohne bekannten Stand nur die Ablehnungen weg
  assert.deepEqual(undoWhole(d, b, before[20264901]), before)
  assert.deepEqual(undoWhole(d, b, null), {})
  assert.deepEqual(undoWhole(d, b), {})
  // Eine Textart schon in der Datei abgelehnt: keine Aktion für sie, ein Aufheben fällt weg
  const part = biz('25.4908')
  const reset = setAction({}, part, { kind: 'summary', action: 'reset' })
  const pd = rejectWhole(reset, part)
  assert.deepEqual(payload(pd)[part.id].actions, [
    { kind: 'teaser', action: 'reject' },
    { kind: 'summaryEasy', action: 'reject' },
  ])
  assert.ok(wholeInDraft(pd, part) && !wholeInDraft(reset, part))
  // Nur eine Textart abgelehnt: nicht ganz
  assert.equal(wholeInDraft(setAction({}, b, { kind: 'teaser', action: 'reject' }), b), false)
  // Nach dem Speichern: «Ablehnung aufheben» = Eingriff aufheben für jede Textart mit Eingriff
  const all3 = biz('25.4914')
  assert.deepEqual(payload(resetWhole({}, all3))[all3.id].actions, [
    { kind: 'teaser', action: 'reset' },
    { kind: 'summary', action: 'reset' },
    { kind: 'summaryEasy', action: 'reset' },
  ])
  assert.equal(wholeInDraft({}, all3), false)
  assert.equal(kindDraftText(resetWhole({}, all3), all3, 'teaser', data.labels), 'Eingriff aufgehoben')
  // Textart ganz aus dem Entwurf: Aktion und Bearbeitungen
  assert.deepEqual(clearKind(before, b, 'teaser'), approveAll({}, b, 'summary', data.hard))
  assert.deepEqual(clearKind(clearKind(before, b, 'teaser'), b, 'summary'), {})
})

test('Neu schreiben lassen nur, wo der Lauf es tut (rewrite_kinds)', () => {
  const ok = biz('26.4901')
  const variant = (fn) => {
    const b = structuredClone(ok)
    fn(b)
    return rewriteOption(b, 'summary', data.labels)
  }
  assert.equal(rewriteOption(ok, 'teaser'), null) // freigegeben: nichts zu sagen
  assert.equal(rewriteOption(biz('25.4906'), 'summary'), null) // Quelle geändert: anderer Weg
  assert.equal(rewriteOption(biz('26.4904'), 'summary'), null) // zu wenig amtlicher Text
  assert.match(
    variant((b) => (b.review = { status: 'unreviewed', kinds: { summary: { status: 'approved', languages: ['de'] } } })).reason,
    /Eingriff von Hand/,
  )
  assert.match(variant((b) => (b.review = { status: 'reviewed' })).reason, /geprüft/)
  assert.match(variant((b) => (b.history = b.history.filter((h) => h.what !== 'KI-Prüfung'))).reason, /keine KI-Prüfung/)
  const outdated = { check: 'ai_check_outdated', label: 'KI-Prüfung veraltet', level: 'fail', hard: false, source: 'regel', lang: null, sentence: null, detail: '' }
  assert.match(variant((b) => b.findings.push({ ...outdated, kind: 'teaser' })).reason, /nicht mehr aktuell/)
  // Veraltet nur an einer Textart mit Eingriff: zählt nicht (die Bearbeitung ist ihre Prüfung)
  const held = variant((b) => {
    b.findings.push({ ...outdated, kind: 'teaser' })
    b.review = { status: 'unreviewed', kinds: { teaser: { status: 'approved', languages: ['de', 'fr', 'it'] } } }
  })
  assert.deepEqual(held, { allowed: true, reason: null })
  const quote = { check: 'quote_not_found', level: 'fail', hard: true, source: 'regel', lang: 'de', kind: null, sentence: null, detail: '' }
  assert.match(variant((b) => b.findings.push(quote)).reason, /«Zitat steht nicht im amtlichen Text» hängt am ganzen Geschäft/)
  assert.match(variant((b) => (b.findings = b.findings.filter((f) => f.level !== 'fail'))).reason, /Kein Befund sperrt/)
  // Nicht übersetzt: ohne KI-Prüfung, Regelbefund in de an einer Textart
  const untranslated = (fn) =>
    variant((b) => {
      b.history = [{ what: 'geschrieben' }, { what: 'nicht übersetzt' }]
      fn(b)
    })
  assert.deepEqual(
    untranslated(() => {}),
    { allowed: true, reason: null },
  )
  assert.match(untranslated((b) => (b.findings = b.findings.filter((f) => f.lang !== 'de'))).reason, /deutschen Fassung/)
  assert.match(untranslated((b) => b.history.push({ what: 'KI-Prüfung' })).reason, /nicht übersetzt/)
})

test('Laufknopf gesperrt, bis alle Läufe dieser Art seit dem Start fertig sind', () => {
  assert.equal(runKey(runRequest(biz('25.4908'), 'rewrite', ['summaryEasy'])), 'texte:25.4908')
  assert.equal(runKey(runRequest(biz('25.4908'), 'regenerate')), 'texte:25.4908')
  assert.equal(runKey({ type: 'veroeffentlichen' }), 'datenlauf')
  const since = '2026-12-16T10:00:00Z'
  const run = (state, created, label = 'KI-Texte') => ({ workflow: 'texte.yml', label, state, created })
  assert.equal(runFinished([], 'KI-Texte', since), false)
  assert.equal(runFinished([run('erfolgreich', '2026-12-16T09:30:00Z')], 'KI-Texte', since), false) // älter
  assert.equal(runFinished([run('läuft', '2026-12-16T10:00:20Z')], 'KI-Texte', since), false)
  assert.equal(runFinished([run('erfolgreich', '2026-12-16T09:59:40Z')], 'KI-Texte', since), true) // Uhr knapp daneben
  assert.equal(runFinished([run('wartet', '2026-12-16T10:03:00Z'), run('fehlgeschlagen', '2026-12-16T10:00:10Z')], 'KI-Texte', since), false)
  assert.equal(runFinished([run('erfolgreich', '2026-12-16T10:00:10Z', 'Datenlauf')], 'KI-Texte', since), false)
  assert.equal(runFinished([run('Trockenlauf', '2026-12-16T10:00:10Z')], 'KI-Texte', since), false) // lokal: bis zum Neuladen
})

test('Läufe nach Spec 7: eine Session, Nummer, Textarten nur mit rewrite', () => {
  const b = biz('25.4908')
  assert.deepEqual(runRequest(b, 'write'), { type: 'texte', session: 5215, ids: ['25.4908'] })
  assert.deepEqual(runRequest(b, 'rewrite', ['summaryEasy', 'teaser']), { type: 'texte', session: 5215, ids: ['25.4908'], kinds: ['teaser', 'summaryEasy'], force: 'rewrite' })
  assert.deepEqual(runRequest(biz('25.4906'), 'regenerate'), { type: 'texte', session: 5215, ids: ['25.4906'], force: 'regenerate' })
  // «fr und it neu übersetzen»: wie rewrite, eine Textart, force translate (deploy/redaktion/lib.php)
  assert.deepEqual(runRequest(b, 'translate', ['summary']), { type: 'texte', session: 5215, ids: ['25.4908'], kinds: ['summary'], force: 'translate' })
  assert.equal(runKey(runRequest(b, 'translate', ['summary'])), runKey(runRequest(b, 'write'))) // gleiche Sperre wie alle KI-Läufe
})

test('fr und it neu übersetzen als Laufknopf: nur mit translateDue aus den Daten', () => {
  const b = biz('25.4902')
  assert.deepEqual(retranslateLangs(b, 'summary'), ['fr', 'it'])
  assert.deepEqual(retranslateLangs(b, 'teaser'), [])
  assert.equal(retranslateLabel(['fr', 'it']), 'fr und it neu übersetzen')
  assert.equal(retranslateLabel(['it']), 'it neu übersetzen')
  assert.deepEqual(runRequest(b, 'translate', ['summary']), { type: 'texte', session: Math.max(...b.sessions), ids: ['25.4902'], kinds: ['summary'], force: 'translate' })
  // Kosten wie beim Häkchen
  assert.match(RUN_COST.translate, /0\.2 Rappen pro Textart/)
  assert.match(TRANSLATE_HINT, /0\.2 Rp\./)
  // Ältere Exporte ohne das Feld: kein Knopf; de, Fremdes und Unsinn fallen weg
  const old = normalize({ businesses: [{ id: 1, number: '26.1', sessions: [5216], state: 'teil', kinds: { summary: { state: 'gesperrt' } } }] }).businesses[0]
  assert.deepEqual(old.kinds.summary.translateDue, [])
  assert.deepEqual(retranslateLangs(old, 'summary'), [])
  const odd = normalize({ businesses: [{ id: 1, number: '26.1', sessions: [5216], state: 'teil', kinds: { summary: { state: 'gesperrt', translateDue: ['it', 'de', 'xx', 3, 'fr'] } } }] }).businesses[0]
  assert.deepEqual(odd.kinds.summary.translateDue, ['fr', 'it'])
  // Ohne gültige Session (der Zugang verlangt eine vierstellige) und bei abgelehnter Textart: kein Knopf
  assert.deepEqual(retranslateLangs({ ...odd, sessions: [] }, 'summary'), [])
  const rejected = structuredClone(odd)
  rejected.review = { kinds: { summary: { status: 'rejected' } } }
  assert.deepEqual(retranslateLangs(rejected, 'summary'), [])
})

test('Alle Sätze einer Sprache gelöscht: Sprache fällt aus der Freigabe, sonst lehnte die Pipeline ab', () => {
  const b = biz('26.4901')
  const del = (d, kind, lang, n) => setEdit(d, b, { kind, lang, sentence: n, delete: true })
  const approved = approveAll({}, b, 'summary', data.hard)
  let d = del(del(approved, 'summary', 'de', 1), 'summary', 'de', 2)
  assert.equal(allDeleted(d, b, 'summary', 'de'), false)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summary', action: 'approve', languages: ['de', 'fr', 'it'] }])
  // Letzter Satz gelöscht: kein approve mit de («keine Sätze zum Freigeben», pipeline/texts/review.py)
  d = del(d, 'summary', 'de', 3)
  assert.equal(allDeleted(d, b, 'summary', 'de'), true)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summary', action: 'approve', languages: ['fr', 'it'] }])
  assert.equal(payload(d)[b.id].edits.length, 3)
  assert.equal(langDraft(d, b, 'summary', 'de').state, 'fehlt')
  assert.equal(kindDraftText(d, b, 'summary', data.labels), 'freigegeben fr, it · 3 Sätze gelöscht')
  // Die Spalte bietet nichts mehr an, und kein Weg legt de wieder in die Freigabe
  const o = approveOptions(d, b, 'summary', data.labels, data.hard).de
  assert.ok(o.emptied && o.viaEdit && !canOverride(o) && !o.checks.length)
  assert.deepEqual(setEditOverride(d, b, 'summary', 'de', ['fact_marker'], true, data.hard), d)
  assert.deepEqual(setLang(d, b, 'summary', 'de', true, false, data.hard), d)
  assert.deepEqual(approveAll(d, b, 'summary', data.hard), d)
  assert.deepEqual(actionsOf(setAction(d, b, { kind: 'summary', action: 'approve', languages: ['de', 'fr'] }), b), [{ kind: 'summary', action: 'approve', languages: ['fr'] }])
  // Ein Satz zurück: de gilt über die Bearbeitung; alle zurück: die Freigabe wie vorher
  d = clearEdit(d, b, { kind: 'summary', lang: 'de', sentence: 3 })
  assert.equal(allDeleted(d, b, 'summary', 'de'), false)
  d = clearEdit(clearEdit(d, b, { kind: 'summary', lang: 'de', sentence: 1 }), b, { kind: 'summary', lang: 'de', sentence: 2 })
  assert.deepEqual(d, approved)
  // Mit Übersteuern: es fällt mit der Sprache weg und kommt mit ihr zurück; die Freigabe ohne
  // Sprache fällt ganz weg, die Bearbeitungen bleiben
  const over = setLang({}, b, 'summaryEasy', 'fr', true, true, data.hard)
  assert.deepEqual(actionsOf(over, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  let e = [1, 2, 3].reduce((x, n) => del(x, 'summaryEasy', 'fr', n), over)
  assert.deepEqual(actionsOf(e, b), [])
  assert.equal(payload(e)[b.id].edits.length, 3)
  e = [1, 2, 3].reduce((x, n) => clearEdit(x, b, { kind: 'summaryEasy', lang: 'fr', sentence: n }), e)
  assert.deepEqual(e, over)
  // Ablehnen danach: nichts bleibt in held
  const r = setAction([1, 2, 3].reduce((x, n) => del(x, 'summaryEasy', 'fr', n), over), b, { kind: 'summaryEasy', action: 'reject' })
  assert.deepEqual(payload(r)[b.id].actions, [{ kind: 'summaryEasy', action: 'reject' }])
  assert.equal('held' in r[b.id], false)
})

test('Rückgängig nach dem Start eines Laufs: das Geschäft fällt aus jedem Schritt des Stapels', () => {
  const b = biz('26.4901')
  const o = biz('26.4903')
  const id = String(b.id)
  // Freigeben, «Rückgängig» der Karte, dann eine Änderung an einem anderen Geschäft
  const s1 = approveAll({}, b, 'summary', data.hard)
  const s2 = clearKind(s1, b, 'summary')
  const s3 = setAction(s2, o, { kind: 'teaser', action: 'reject' })
  const open = (x) => ({ id: x.id, kind: 'teaser', lang: 'de', n: 1, text: 'Offen.', facts: [] })
  const steps = [
    { draft: {}, text: 'b freigegeben' },
    { draft: s1, text: 'b aus dem Entwurf' },
    { draft: s2, text: 'o abgelehnt', whole: { [id]: null, [o.id]: null }, closed: [open(b), open(o)] },
  ]
  const out = dropFromUndo(steps, s3, id)
  // Die zwei Schritte zu b ändern nichts mehr und fallen weg; der zu o bleibt, ohne b
  assert.deepEqual(
    out.map((x) => x.text),
    ['o abgelehnt'],
  )
  assert.deepEqual(out[0].whole, { [o.id]: null })
  assert.deepEqual(
    out[0].closed.map((x) => x.id),
    [o.id],
  )
  assert.ok(out.every((x) => !(id in x.draft)))
  // Ein Schritt, der b und o ändert, bleibt für o
  const both = setAction(approveAll({}, b, 'summary', data.hard), o, { kind: 'teaser', action: 'reject' })
  const kept = dropFromUndo([{ draft: {}, text: 'beide' }], both, id)
  assert.deepEqual(
    kept.map((x) => x.text),
    ['beide'],
  )
  // Ohne das Geschäft im Stapel: unverändert
  assert.deepEqual(dropFromUndo(steps, s3, '1'), steps)
  // Gleicher Entwurf unabhängig von der Folge der Geschäfte
  assert.ok(sameDraft({ [o.id]: s3[o.id], [id]: s1[id] }, { [id]: s1[id], [o.id]: s3[o.id] }))
  assert.equal(sameDraft(s1, s3), false)
})

test('Ablehnung aufheben im Entwurf: Band statt Knopf, Rückgängig nimmt nur die Aufheben weg', () => {
  const all3 = biz('25.4914')
  const r = resetWhole({}, all3)
  assert.ok(resetWholeInDraft(r, all3))
  assert.equal(resetWholeInDraft({}, all3), false)
  // Eine Textart wieder aus dem Entwurf: nicht mehr ganz aufgehoben, der Knopf kommt zurück
  assert.equal(resetWholeInDraft(clearAction(r, all3, 'teaser'), all3), false)
  assert.deepEqual(undoResetWhole(r, all3), {})
  // Nur bei einem Geschäft mit drei abgelehnten Textarten
  const b = biz('26.4901')
  assert.equal(resetWholeInDraft(setAction({}, b, { kind: 'teaser', action: 'reset' }), b), false)
})

test('fr und it danach neu übersetzen: Häkchen pro Textart mit Bearbeitung in de, vorgewählt', () => {
  const b = biz('26.4901')
  const id = String(b.id)
  const ed = (d, kind, lang, n, text = 'Neuer Satz.') => setEdit(d, b, { kind, lang, sentence: n, text, facts: ['f1'] })
  // Ohne Bearbeitung in de kein Häkchen; eine Bearbeitung nur in fr auch nicht
  assert.equal(translateOffered({}, b, 'summary'), false)
  const fr = ed({}, 'summary', 'fr', 1, 'Texte nouveau.')
  assert.equal(translateOffered(fr, b, 'summary'), false)
  assert.equal('translate' in payload(fr)[id], false)
  // Bearbeitung in de: vorgewählt, Session wie runRequest (neuste des Geschäfts)
  let d = ed({}, 'summary', 'de', 1)
  assert.ok(translateOffered(d, b, 'summary') && translateOn(d, b, 'summary'))
  assert.deepEqual(payload(d)[id].translate, { session: runRequest(b, 'write').session, kinds: ['summary'] })
  assert.equal(kindDraftText(d, b, 'summary', data.labels), `freigegeben de · 1 Satz bearbeitet · ${TRANSLATE_SHORT}`)
  // Zweite Textart: eigenes Häkchen, Folge wie KINDS
  d = ed(d, 'teaser', 'de', 1)
  assert.deepEqual(payload(d)[id].translate.kinds, ['teaser', 'summary'])
  assert.equal(translateCount(d), 1)
  // Abwählen pro Textart; die Wahl bleibt bei weiteren Bearbeitungen derselben Textart und geht
  // nicht an den Zugang
  const off = setTranslate(d, b, 'summary', false)
  assert.deepEqual(payload(off)[id].translate, { session: 5216, kinds: ['teaser'] })
  assert.equal('noTranslate' in payload(off)[id], false)
  assert.equal(kindDraftText(off, b, 'summary', data.labels), 'freigegeben de · 1 Satz bearbeitet')
  assert.equal(translateOn(ed(off, 'summary', 'de', 2), b, 'summary'), false)
  // Wieder an: derselbe Entwurf (auch für den Rückgängig-Stapel); gleicher Zustand ändert nichts
  assert.deepEqual(setTranslate(off, b, 'summary', true), d)
  assert.ok(sameDraft(setTranslate(off, b, 'summary', true), d))
  assert.equal(setTranslate(d, b, 'summary', true), d)
  const empty = {}
  assert.equal(setTranslate(empty, b, 'summary', true), empty)
  // Beide abgewählt: kein Feld translate, die Bearbeitungen bleiben
  const none = setTranslate(off, b, 'teaser', false)
  assert.equal('translate' in payload(none)[id], false)
  assert.equal(payload(none)[id].edits.length, 2)
  assert.equal(translateCount(none), 0)
  // Letzte Bearbeitung in de zurückgenommen: Auftrag und Wahl fallen weg; eine neue Bearbeitung
  // ist wieder vorgewählt
  const back = clearEdit(off, b, { kind: 'summary', lang: 'de', sentence: 1 })
  assert.deepEqual(payload(back)[id].translate.kinds, ['teaser'])
  assert.equal(back[id].noTranslate, undefined)
  assert.ok(translateOn(ed(back, 'summary', 'de', 1), b, 'summary'))
  // Ablehnen, «Rückgängig» der Karte und das ganze Geschäft ablehnen nehmen den Auftrag mit
  assert.deepEqual(payload(setAction(d, b, { kind: 'summary', action: 'reject' }))[id].translate.kinds, ['teaser'])
  assert.deepEqual(payload(clearKind(d, b, 'teaser'))[id].translate.kinds, ['summary'])
  assert.equal('translate' in payload(rejectWhole(d, b))[id], false)
  assert.deepEqual(undoWhole(rejectWhole(d, b), b, null), {})
  assert.deepEqual(undoWhole(rejectWhole(d, b), b, d[id]), d)
  // Satz in de gelöscht: übersetzen; alle Sätze in de gelöscht: nichts zu übersetzen
  const del = (x, n) => setEdit(x, b, { kind: 'summary', lang: 'de', sentence: n, delete: true })
  assert.ok(translateOn(del({}, 1), b, 'summary'))
  const gone = b.texts.de.summary.reduce((x, _, i) => del(x, i + 1), {})
  assert.ok(allDeleted(gone, b, 'summary', 'de'))
  assert.equal(translateOffered(gone, b, 'summary'), false)
  assert.equal('translate' in payload(gone)[id], false)
  assert.deepEqual(setTranslate(gone, b, 'summary', true), gone)
  // Ohne gültige Session kein Auftrag (der Zugang verlangt eine vierstellige)
  const nos = { ...b, sessions: [] }
  const dn = setEdit({}, nos, { kind: 'summary', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] })
  assert.equal(translateOffered(dn, nos, 'summary'), false)
  assert.equal('translate' in payload(dn)[id], false)
  // Neuste Session mehrerer
  const two = biz('25.4902')
  assert.equal(payload(setEdit({}, two, { kind: 'teaser', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] }))[two.id].translate.session, 5216)
  // Grenze wie in inhalte.yml (Zugang: gleiche Vertragsdatei)
  const wf = readFileSync(join(import.meta.dirname, '..', '..', '.github', 'workflows', 'inhalte.yml'), 'utf-8')
  assert.match(wf, new RegExp(`MAX_TRANSLATE: ${MAX_TRANSLATE}\\b`))
})

test('fr und it neu übersetzen: nur von Hand bearbeitetes fr oder it bleibt', () => {
  const b = biz('26.4901')
  const d = setEdit({}, b, { kind: 'summary', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] })
  assert.ok(!translateKeeps(d, b, 'summary', 'fr') && !translateKeeps(d, b, 'summary', 'it') && !translateKeeps(d, b, 'summary', 'de'))
  // Im selben Entwurf bearbeitet: bleibt
  const both = setEdit(d, b, { kind: 'summary', lang: 'fr', sentence: 1, text: 'Texte nouveau.', facts: ['f1'] })
  assert.ok(translateKeeps(both, b, 'summary', 'fr') && !translateKeeps(both, b, 'summary', 'it'))
  // Datei: gültig von Hand freigegeben, aber nicht bearbeitet: wird ersetzt (Freigabe verfällt)
  const hand = structuredClone(biz('25.4902'))
  assert.equal(hand.kinds.summary.langs.fr, 'hand')
  assert.equal(translateKeeps({}, hand, 'summary', 'fr'), false)
  // Von Hand bearbeitet (review.history edited) und gültig freigegeben: bleibt
  hand.review.history.push({ date: '2026-12-16', kind: 'summary', action: 'edited', languages: ['fr'] })
  assert.ok(translateKeeps({}, hand, 'summary', 'fr') && !translateKeeps({}, hand, 'summary', 'it'))
  assert.equal(translateKeeps({}, hand, 'teaser', 'fr'), false)
  // Danach neu übersetzt: Die alte Bearbeitung zählt nicht mehr; eine spätere wieder
  hand.review.history.push({ date: '2026-12-17', kind: 'summary', action: 'translated', languages: ['fr', 'it'] })
  assert.equal(translateKeeps({}, hand, 'summary', 'fr'), false)
  hand.review.history.push({ date: '2026-12-18', kind: 'summary', action: 'edited', languages: ['fr'] })
  assert.equal(translateKeeps({}, hand, 'summary', 'fr'), true)
  // Freigabe verfallen (Text seither geändert): wird ersetzt
  hand.kinds.summary.handLanguages = ['de', 'it']
  assert.equal(translateKeeps({}, hand, 'summary', 'fr'), false)
})

test('fr und it neu übersetzen: von Hand freigegeben wie die Pipeline (handLanguages, hand_edited_languages)', () => {
  const base = structuredClone(biz('25.4902'))
  base.review.history.push({ date: '2026-12-16', kind: 'summary', action: 'edited', languages: ['fr'] })
  // Gültig von Hand freigegeben trotz hartem Befund: langs sagt «gesperrt», handLanguages nennt fr.
  // Die Pipeline behält fr (hand_languages prüft nur den Hash), die Spalte sagt «bleibt»
  const hard = structuredClone(base)
  hard.kinds.summary.langs.fr = 'gesperrt'
  assert.ok(handValid(hard, 'summary', 'fr') && translateKeeps({}, hard, 'summary', 'fr'))
  // Umgekehrt: langs «hand», aber nicht unter handLanguages: wird neu übersetzt
  const notHand = structuredClone(base)
  notHand.kinds.summary.handLanguages = ['de']
  assert.ok(!handValid(notHand, 'summary', 'fr') && !translateKeeps({}, notHand, 'summary', 'fr'))
  // Ältere Exporte ohne handLanguages: wie bisher aus langs
  const old = structuredClone(base)
  delete old.kinds.summary.handLanguages
  assert.ok(handValid(old, 'summary', 'fr') && translateKeeps({}, old, 'summary', 'fr'))
  old.kinds.summary.langs.fr = 'gesperrt'
  assert.ok(!handValid(old, 'summary', 'fr') && !translateKeeps({}, old, 'summary', 'fr'))
  // normalize: handLanguages nur, wenn die Daten es nennen (leer ist etwas anderes als fehlt)
  const raw1 = (kinds) => normalize({ businesses: [{ id: 1, state: 'teil', kinds: { summary: { state: 'hand', langs: { de: 'hand', fr: 'hand', it: 'hand' }, ...kinds } } }] }).businesses[0]
  assert.equal(raw1({}).kinds.summary.handLanguages, undefined)
  assert.deepEqual(raw1({ handLanguages: [] }).kinds.summary.handLanguages, [])
  assert.equal(handValid(raw1({ handLanguages: [] }), 'summary', 'fr'), false)
  assert.deepEqual(raw1({ handLanguages: ['it', 'xx', 'fr'] }).kinds.summary.handLanguages, ['fr', 'it'])
  // translated ohne Sprachen setzt nichts zurück (wie die Pipeline); mit fr schon
  const tr = structuredClone(base)
  tr.review.history.push({ date: '2026-12-17', kind: 'summary', action: 'translated', languages: [] })
  tr.review.history.push({ date: '2026-12-17', kind: 'summary', action: 'translated' })
  assert.equal(translateKeeps({}, tr, 'summary', 'fr'), true)
  tr.review.history.push({ date: '2026-12-17', kind: 'summary', action: 'translated', languages: ['it'] })
  assert.equal(translateKeeps({}, tr, 'summary', 'fr'), true)
  tr.review.history.push({ date: '2026-12-17', kind: 'summary', action: 'translated', languages: ['fr'] })
  assert.equal(translateKeeps({}, tr, 'summary', 'fr'), false)
  // Einträge anderer Textarten zählen nicht
  tr.review.history.push({ date: '2026-12-18', kind: 'teaser', action: 'edited', languages: ['fr'] })
  assert.equal(translateKeeps({}, tr, 'summary', 'fr'), false)
})

// --- Handtext mit markierten Belegen (Spec Handtext 2 und 4) ----------------------------------------

test('Vergleichsform der Zitate wie normalize in pipeline/texts/source.py', () => {
  // Fall aus tests/test_texts_checks.py
  assert.equal(normalizeQuote('l’assurance «x»  –  y'), normalizeQuote('l\'assurance "x" - y'))
  // Weitere Fälle, Erwartung gerechnet mit pipeline.texts.source.normalize
  const cases = [
    ['l\u2019assurance \u00abx\u00bb  \u2013  y', 'l\'assurance "x" - y'],
    [' Art.\u00a017f\u202fMinVG ', 'Art. 17f MinVG'],
    ['Zeile eins\nZeile zwei\r\n\tdrei', 'Zeile eins Zeile zwei drei'],
    ['Ge\u00adsch\u00e4ft', 'Ge sch\u00e4ft'],
    ['Cafe\u0301 \u201eBern\u201c \u2039x\u203a', 'Caf\u00e9 "Bern" "x"'],
    ['a\u200bb\u2060c', 'a b\u2060c'],
    ['\u2009\u2013\u2014\u2011\u2010\u2012', '-----'],
    ['\u001cx\u0085y\ufeff', 'x y\ufeff'],
    ['`\u00b4\u2018\u2019', "''''"],
    ['  ', ''],
    ['\u3000Bund\u205fund\u2028Kantone\u2029', 'Bund und Kantone'],
  ]
  for (const [text, want] of cases) assert.equal(normalizeQuote(text), want, JSON.stringify(text))
  // Markierung: Zeilenumbruch als Leerzeichen (im Entwurf keine Steuerzeichen), sonst wörtlich
  assert.equal(cleanQuote('  erste Zeile.\n  Zweite\u00a0Zeile '), 'erste Zeile. Zweite\u00a0Zeile')
  // Stelle im Feld trotz anderer Anführungszeichen und Zeilenumbruch
  const text = 'Ein  Satz\n«zitiert» – hier.'
  const at = findQuote(text, 'Satz "zitiert" -')
  assert.deepEqual(at, [5, 21])
  assert.equal(text.slice(...at), 'Satz\n«zitiert» –')
  assert.equal(findQuote(text, 'nicht da'), null)
})

test('Vertragsdatei: jede Textart hat eine Bezeichnung, Typen und Werte passen zusammen', () => {
  // Kind und Lang in kiModel.ts sind feste Typen; kommt in config/texts.yaml etwas dazu, hier rot
  assert.deepEqual([...KINDS], Object.keys(KIND_LABEL))
  assert.deepEqual([...LANGS], ['de', 'fr', 'it'])
})

test('Grenzen und Feldnamen wie config/texts.yaml (facts, source.field_labels)', () => {
  const yaml = readFileSync(join(import.meta.dirname, '..', '..', 'config', 'texts.yaml'), 'utf-8')
  assert.equal(Number(/^ {2}quote_min_chars: (\d+)/m.exec(yaml)?.[1]), QUOTE_MIN)
  assert.equal(Number(/^ {2}quote_max_chars: (\d+)/m.exec(yaml)?.[1]), QUOTE_MAX)
  const block = /^ {2}field_labels:\n((?: {4}\w+: .+\n)+)/m.exec(yaml)
  assert.ok(block, 'source.field_labels fehlt in config/texts.yaml')
  assert.deepEqual(Object.fromEntries([...block[1].matchAll(/^ {4}(\w+): (.+)$/gm)].map((m) => [m[1], m[2].trim()])), FIELD_LABELS)
  // Felder in der Folge der Bezeichnungen, leere weg, unbekannte danach
  assert.deepEqual(sourceFields({ response: 'r', x: 'y', title: 'T', submittedText: ' ' }), [['title', 'T'], ['response', 'r'], ['x', 'y']])
})

test('Markierung als Beleg: Länge, ganzes Feld, wörtlich im Feld', () => {
  const field = 'Der Bundesrat wird beauftragt, die Einfuhr von Ersatzteilen zu befreien.'
  assert.equal(quoteProblem(field, 'submittedText', 'die Einfuhr von Ersatzteilen'), null)
  assert.match(quoteProblem(field, 'submittedText', 'die Einfuhr'), /mindestens 15 Zeichen \(jetzt 11\)/)
  assert.match(quoteProblem(field, 'submittedText', 'die Ausfuhr von Ersatzteilen'), /^Steht so nicht im eingereichten Text\. Prüfe Leerzeichen und Satzzeichen oder markiere die Stelle im Text oben\.$/)
  assert.match(quoteProblem('Die Betriebe warten lange.', 'statementOfReasons', 'die Einfuhr von Ersatzteilen'), /^Steht so nicht in der Begründung\. /)
  assert.match(quoteProblem('x'.repeat(500), 'response', 'x'.repeat(QUOTE_MAX + 1)), /höchstens 400 Zeichen/)
  assert.equal(quoteProblem('x'.repeat(500), 'response', 'x'.repeat(QUOTE_MAX)), null)
  // Kürzer nur, wenn es das ganze Feld ist (Antrag des Bundesrats «Ablehnung»)
  assert.equal(quoteProblem('Ablehnung', 'responseProposal', ' Ablehnung '), null)
  assert.match(quoteProblem('Ablehnung', 'responseProposal', ''), /markieren/)
  // Nur Leerraum (auch weiche Trennzeichen) stünde in der Vergleichsform in jedem Feld
  assert.match(quoteProblem(field, 'submittedText', '\u00ad'.repeat(20)), /markieren/)
  assert.match(quoteProblem(undefined, 'response', 'irgendwas Langes hier'), /gibt es hier nicht/)
  // Typografische Unterschiede zählen nicht (normalize)
  assert.equal(quoteProblem('Sie nennt das «dringend nötig».', 'response', 'nennt das "dringend nötig"'), null)
})

test('Satz hinzufügen: hinten anhängen, lückenlos, nie löschen; gibt de frei', () => {
  const b = biz('26.4904') // Zustand «ohne»: Datei mit error, ohne Sätze
  assert.ok(!canAct(b) && canWrite(b))
  assert.ok(canWrite(biz('26.4901')) && !canWrite(biz('26.4905')) && !canWrite(biz('25.4906')))
  assert.equal(nextSentence({}, b, 'teaser', 'de'), 1)
  const add = (d, kind, n, text, facts = ['f1']) => setEdit(d, b, { kind, lang: 'de', sentence: n, text, facts })
  let d = add({}, 'summary', 1, 'Erster Satz von Hand.')
  // Eine Nummer über der nächsten freien gilt als die nächste freie
  d = add(d, 'summary', 7, 'Zweiter Satz.')
  d = add(d, 'summary', 3, 'Dritter Satz.')
  assert.deepEqual(addedEdits(d, b, 'summary', 'de').map((e) => e.sentence), [1, 2, 3])
  assert.equal(nextSentence(d, b, 'summary', 'de'), 4)
  assert.deepEqual(shownSentences(d, b, 'summary', 'de').map((s) => [s.n, s.added, s.original]), [[1, true, null], [2, true, null], [3, true, null]])
  // Ersetzen bleibt an der Stelle, Entfernen in der Mitte rückt nach, leerer Text entfernt
  d = add(d, 'summary', 2, '  Zweiter   Satz, neu. ')
  assert.equal(shownSentences(d, b, 'summary', 'de')[1].text, 'Zweiter Satz, neu.')
  const gone = clearEdit(d, b, { kind: 'summary', lang: 'de', sentence: 2 })
  assert.deepEqual(addedEdits(gone, b, 'summary', 'de').map((e) => [e.sentence, e.text]), [[1, 'Erster Satz von Hand.'], [2, 'Dritter Satz.']])
  assert.deepEqual(setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 1, delete: true }), setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 1, text: ' ', facts: [] }))
  assert.equal(keptSentences(gone, b, 'summary', 'de'), 2)
  // Entwurf: Satznummern ab 1, mit Text; die Bearbeitung in de gibt de frei, fr und it danach neu übersetzen
  assert.deepEqual(payload(gone)[b.id], {
    base: b.fileHash,
    actions: [],
    edits: [
      { kind: 'summary', lang: 'de', sentence: 1, text: 'Erster Satz von Hand.', facts: ['f1'] },
      { kind: 'summary', lang: 'de', sentence: 2, text: 'Dritter Satz.', facts: ['f1'] },
    ],
    translate: { session: 5216, kinds: ['summary'] },
  })
  assert.ok(translateOffered(gone, b, 'summary') && translateOn(gone, b, 'summary'))
  assert.equal(kindDraftText(gone, b, 'summary', data.labels), `freigegeben de · 2 Sätze neu · ${TRANSLATE_SHORT}`)
  assert.equal(kindMode(gone, b, 'summary'), 'approve')
  // «Text fehlt» gilt mit einem neuen Satz in de nicht mehr; fr und it bleiben ohne Text
  const opts = approveOptions(gone, b, 'summary', data.labels, data.hard)
  assert.ok(opts.de.viaEdit && opts.de.allowed && !opts.de.blocked.length)
  assert.deepEqual(opts.fr.blocked, ['missing_text'])
  assert.equal(opts.fr.reason, 'kein Text in dieser Sprache')
  // Alle neuen Sätze weg: kein Entwurf
  assert.deepEqual(clearEdit(clearEdit(gone, b, { kind: 'summary', lang: 'de', sentence: 1 }), b, { kind: 'summary', lang: 'de', sentence: 1 }), {})

  // Bestehende Textart: Satz n+1 nach den Sätzen der Datei, auch wenn einer davon gelöscht ist
  const v = biz('26.4901')
  let w = setEdit({}, v, { kind: 'summary', lang: 'de', sentence: 2, delete: true })
  assert.equal(nextSentence(w, v, 'summary', 'de'), 4)
  w = setEdit(w, v, { kind: 'summary', lang: 'de', sentence: 4, text: 'Ein neuer letzter Satz.', facts: ['f3'] })
  assert.deepEqual(
    payload(w)[v.id].edits.map((e) => [e.sentence, 'delete' in e]),
    [
      [2, true],
      [4, false],
    ],
  )
  assert.equal(shownSentences(w, v, 'summary', 'de')[3].added, true)
  assert.equal(kindDraftText(w, v, 'summary', data.labels), `freigegeben de · 1 Satz neu · 1 Satz gelöscht · ${TRANSLATE_SHORT}`)
  // Alle Sätze der Datei gelöscht, aber ein neuer da: nicht «alle gelöscht», de bleibt freigegeben
  let all = setEdit({}, v, { kind: 'teaser', lang: 'de', sentence: 1, delete: true })
  assert.ok(allDeleted(all, v, 'teaser', 'de'))
  all = setEdit(all, v, { kind: 'teaser', lang: 'de', sentence: 2, text: 'Neuer Kurztext.', facts: ['f1'] })
  assert.ok(!allDeleted(all, v, 'teaser', 'de') && translateOn(all, v, 'teaser'))
  // Ablehnen nimmt neue Sätze mit; ein neuer Satz hebt Ablehnen auf
  const rej = setAction(w, v, { kind: 'summary', action: 'reject' })
  assert.deepEqual(addedEdits(rej, v, 'summary', 'de'), [])
  assert.deepEqual(actionsOf(setEdit(rej, v, { kind: 'summary', lang: 'de', sentence: 4, text: 'Wieder da.', facts: ['f1'] }), v), [])
})

test('Neue Belege: markiert im amtlichen Text, im Entwurf pro Geschäft, fallen mit der letzten Nennung', () => {
  const b = biz('26.4904')
  const quote = 'Landwirtschaftsbetriebe warten heute oft mehrere Wochen auf Ersatzteile'
  const marks = [
    { key: 'mark:1', field: 'statementOfReasons', quote: `  ${quote}\n` },
    { key: 'mark:2', field: 'statementOfReasons', quote: 'In der Erntezeit steht eine Maschine so im entscheidenden Moment still.' },
    // dieselbe Stelle wie der Beleg f1 der Datei: wird f1
    { key: 'mark:3', field: 'submittedText', quote: 'Der Bundesrat wird beauftragt, die Einfuhr von Ersatzteilen für Landmaschinen von den Zöllen zu befreien.' },
  ]
  assert.deepEqual(markRefs({}, b, marks, ['mark:2', 'mark:1']), { 'mark:1': 'n1', 'mark:2': 'n2' })
  let d = setEdit({}, b, { kind: 'teaser', lang: 'de', sentence: 1, text: 'Eine Motion will Ersatzteile zollfrei machen.', facts: ['mark:3', 'mark:1'] }, marks)
  assert.deepEqual(draftFacts(d, b), [{ ref: 'n1', field: 'statementOfReasons', quote }])
  assert.deepEqual(payload(d)[b.id].edits[0].facts, ['f1', 'n1'])
  assert.equal(factOf(d, b, 'n1').quote, quote)
  assert.equal(factOf(d, b, 'f1').field, 'submittedText')
  // Dieselbe Stelle noch einmal markiert: derselbe Beleg
  assert.equal(matchFact(d, b, 'statementOfReasons', `${quote.replace(' ', '  ')}`), 'n1')
  assert.equal(matchFact(d, b, 'submittedText', marks[2].quote), 'f1')
  assert.equal(matchFact(d, b, 'response', quote), null)
  d = setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 1, text: 'Betriebe warten auf Ersatzteile.', facts: ['mark:9'] }, [{ key: 'mark:9', field: 'statementOfReasons', quote }])
  assert.deepEqual(payload(d)[b.id].edits.at(-1).facts, ['n1'])
  d = setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 2, text: 'In der Ernte steht die Maschine still.', facts: ['mark:2'] }, marks)
  // Entwurf: neue Belege nach Nummer, nur ref, field, quote; ungenannte Markierungen fallen weg
  assert.deepEqual(payload(d)[b.id].facts, [
    { ref: 'n1', field: 'statementOfReasons', quote },
    { ref: 'n2', field: 'statementOfReasons', quote: marks[1].quote },
  ])
  assert.deepEqual(Object.keys(payload(d)[b.id]), ['base', 'actions', 'edits', 'facts', 'translate'])
  // Fällt die letzte Bearbeitung, die n2 nennt, fällt n2 mit; n1 bleibt, solange ein Satz ihn nennt
  const less = clearEdit(d, b, { kind: 'summary', lang: 'de', sentence: 2 })
  assert.deepEqual(draftFacts(less, b).map((x) => x.ref), ['n1'])
  const none = clearEdit(clearEdit(less, b, { kind: 'summary', lang: 'de', sentence: 1 }), b, { kind: 'teaser', lang: 'de', sentence: 1 })
  assert.deepEqual(none, {})
  // Abwählen in einer Bearbeitung nimmt ihn ebenso weg
  const unpicked = setEdit(d, b, { kind: 'summary', lang: 'de', sentence: 2, text: 'In der Ernte steht die Maschine still.', facts: [] })
  assert.deepEqual(draftFacts(unpicked, b).map((x) => x.ref), ['n1'])
  // Frei gewordene Nummer wird wieder vergeben; höchstens MAX_NEW_FACTS
  assert.deepEqual(markRefs(less, b, [{ key: 'mark:1', field: 'response', quote: 'etwas ganz anderes hier' }], ['mark:1']), { 'mark:1': 'n2' })
  const full = { [b.id]: { ...d[b.id], facts: Array.from({ length: MAX_NEW_FACTS }, (_, i) => ({ ref: `n${i + 1}`, field: 'title', quote: `Zitat ${i + 1}` })) } }
  assert.deepEqual(markRefs(full, b, [{ key: 'mark:1', field: 'response', quote: 'noch eine Stelle hier' }], ['mark:1']), { 'mark:1': null })
  // Verwerfen des Entwurfs: keine Belege
  assert.deepEqual(draftFacts({}, b), [])
})

test('Satz hinzufügen offen: Speichern warnt, sobald Text oder Beleg da ist', () => {
  const b = biz('26.4904')
  const open = { id: b.id, kind: 'teaser', lang: 'de', n: ADD_SENTENCE, text: '', facts: [] }
  assert.deepEqual(looseEdits(data, {}, [open]), [])
  assert.equal(looseEdits(data, {}, [{ ...open, text: 'Ein Satz.' }]).length, 1)
  assert.equal(looseEdits(data, {}, [{ ...open, facts: ['f1'] }]).length, 1)
  assert.equal(openKey(open), `${b.id}:teaser:de:0`)
})

test('Wartet auf den Kurztext: nur Zustände, Kurztext-Grund fällt aus den Gründen', () => {
  const b = biz('26.4903')
  // Zusammenfassung: gesperrt, jede Sprache freigegeben, Kurztext gesperrt
  assert.equal(waitsForTeaser(b, 'summary'), true)
  assert.deepEqual(whyBesidesTeaser(b, 'summary'), [])
  // Eine Sprache gesperrt: eigener Grund, wartet nicht; Gründe unverändert
  assert.equal(waitsForTeaser(b, 'summaryEasy'), false)
  assert.deepEqual(whyBesidesTeaser(b, 'summaryEasy'), b.kinds.summaryEasy.why)
  // Der Kurztext selbst wartet nie
  assert.equal(waitsForTeaser(b, 'teaser'), false)
  const kind = (k, state, langs, why = b.kinds[k].why) => ({ ...b.kinds[k], state, langs, why })
  const all = (s) => ({ de: s, fr: s, it: s })
  // Kurztext freigegeben (auch von Hand): wartet nicht
  for (const t of ['freigegeben', 'hand']) {
    const x = { ...b, kinds: { ...b.kinds, teaser: kind('teaser', t, all(t)) } }
    assert.equal(waitsForTeaser(x, 'summary'), false)
  }
  // Kurztext abgelehnt: wartet; von Hand freigegebene Sprachen zählen als freigegeben
  const hand = { ...b, kinds: { ...b.kinds, teaser: kind('teaser', 'abgelehnt', all('abgelehnt')), summary: kind('summary', 'gesperrt', { de: 'hand', fr: 'freigegeben', it: 'hand' }) } }
  assert.equal(waitsForTeaser(hand, 'summary'), true)
  // Sprache ohne Text: sperrt die fehlende Übersetzung, wartet nicht
  const gap = { ...b, kinds: { ...b.kinds, summary: kind('summary', 'gesperrt', { de: 'freigegeben', fr: 'fehlt', it: 'fehlt' }, ['Übersetzung fehlt']) } }
  assert.equal(waitsForTeaser(gap, 'summary'), false)
  assert.deepEqual(whyBesidesTeaser(gap, 'summary'), ['Übersetzung fehlt'])
  // Freigegebene Textart wartet nicht
  assert.equal(waitsForTeaser(biz('25.4902'), 'summary'), false)
})
