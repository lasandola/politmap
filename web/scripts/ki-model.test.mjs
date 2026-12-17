// Probe für das Datenmodell der Ansicht KI-Texte (src/editor/kiModel.ts): Zählen, Filtern,
// Entwurf (Spec 6), harte Befunde und ihr Übersteuern, Läufe. Testdaten: scripts/fixtures/ki-texte.json
// (von Hand, erfundene Geschäfte und Sätze, Format wie `monitor texts dashboard`).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import {
  FULL_NAME_HINT,
  LANGS,
  NAME_CHECK,
  NO_OVERRIDE,
  approveChoice,
  approveDefault,
  approveOptions,
  approveSelection,
  blockedHint,
  canAct,
  canOverride,
  canRegenerate,
  canRegenerateKind,
  canRewrite,
  choiceText,
  clearAction,
  clearEdit,
  counts,
  draftSize,
  filterList,
  fullNameHint,
  fullNameIn,
  hardFindings,
  inSession,
  langNote,
  legislatureText,
  legislatures,
  normalize,
  overrideText,
  overriddenIn,
  ownChoice,
  payload,
  pickKey,
  reasonOptions,
  rewriteOption,
  runFinished,
  runKey,
  runRequest,
  scopeOf,
  scopeOptions,
  selectable,
  sessionIds,
  setAction,
  setEdit,
  setEditKeeping,
  setEditOverride,
  shownSentences,
  toggleLang,
  toggleOverride,
  unapplied,
  unappliedPicks,
} from '../src/editor/kiModel.ts'

const raw = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures', 'ki-texte.json'), 'utf-8'))
const data = normalize(raw)
const biz = (n) => data.businesses.find((b) => b.number === n)
const all = { session: 'alle', sub: '', group: '', why: '', q: '' }
// Häkchen im Feld «… freigeben», die erst «Freigeben» übernimmt: Sprachen, «harte Regel übersteuern»
const pick = (langs, over = []) => ({ langs, over })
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
  // Der Befund «Name eines Ratsmitglieds» nennt nie einen Namen (Detail wie pipeline/texts/checks.py)
  const nameDetail = /^((Satz|Fakt \w+) nennt ein Ratsmitglied( mit Vor- und Nachnamen \(nicht übersteuerbar(, wo ein Satz ihn nennt)?\))?)?$/
  for (const b of data.businesses) for (const f of b.findings) if (f.check === 'person_name') assert.match(f.detail, nameDetail)
})

test('Zählen, Filtern, Gründe', () => {
  const c = counts(filterList(data.businesses, { ...all, session: '5216' }))
  assert.deepEqual(c, { ganz: 1, teil: 1, nichts: 1, quelle: 0, abgelehnt: 0, ohne: 1, offen: 2 })
  assert.equal(filterList(data.businesses, all).length, data.businesses.length)
  assert.equal(filterList(data.businesses, { ...all, sub: '5214' }).length, 1)
  assert.equal(filterList(data.businesses, { ...all, group: 'teil' }).length, 3)
  assert.deepEqual(filterList(data.businesses, { ...all, q: 'velo' }).map((b) => b.number), ['26.4901'])
  assert.deepEqual(filterList(data.businesses, { ...all, q: '25.490' }).length, 4)
  const why = reasonOptions(data.businesses)
  assert.ok(why.some(([w, n]) => w === 'Quelle geändert' && n === 1))
  assert.equal(filterList(data.businesses, { ...all, why: 'zu wenig amtlicher Text' }).length, 1)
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
  assert.ok(LANGS.every((l) => soft[l].allowed && !soft[l].needsOverride && !canOverride(soft[l]) && !soft[l].nameOverride))
  const hard = approveOptions({}, b, 'summaryEasy', data.labels, data.hard)
  assert.equal(hard.fr.allowed, true)
  assert.equal(hard.fr.reason, null)
  // Der Hinweis sagt, dass die Sprache erst mit dem Übersteuern freigegeben werden kann
  assert.equal(hard.fr.note, 'harte Regel: Satz ohne Beleg · lässt sich erst mit «harte Regel übersteuern» freigeben')
  assert.deepEqual(hard.fr.checks, ['sentence_without_fact'])
  assert.deepEqual(hard.fr.blocked, [])
  assert.ok(hard.fr.needsOverride && canOverride(hard.fr) && !hard.fr.nameOverride)
  // Ohne Häkchen «harte Regel übersteuern» nicht wählbar, mit Häkchen schon
  assert.equal(selectable(hard.fr, false), false)
  assert.equal(selectable(hard.fr, true), true)
  assert.ok(hard.de.allowed && hard.it.allowed && !hard.de.needsOverride)
  // Vorgewählt nur, was sich ohne Übersteuern freigeben lässt und noch keine gültige Freigabe hat
  assert.deepEqual(approveDefault(hard), ['de', 'it'])
  assert.deepEqual(approveSelection(hard, null), pick(['de', 'it']))
  // fr gewählt, aber ohne Übersteuern: fällt weg; mit Übersteuern: Freigabe mit override
  assert.deepEqual(approveChoice(hard, pick(['de', 'fr', 'it']), data.hard), { languages: ['de', 'it'], override: {} })
  assert.deepEqual(approveChoice(hard, pick(['de', 'fr', 'it'], ['fr']), data.hard), { languages: ['de', 'fr', 'it'], override: { fr: ['sentence_without_fact'] } })
  // Übersteuern ohne Häkchen bei der Sprache gibt sie nicht frei; Übersteuern ohne harten Befund zählt nicht
  assert.deepEqual(approveChoice(hard, pick(['de'], ['fr', 'de']), data.hard), { languages: ['de'], override: {} })
  // Name eines Ratsmitglieds im deutschen Kurztext: erst mit Übersteuern
  const name = approveOptions({}, biz('26.4903'), 'teaser', data.labels, data.hard)
  assert.ok(name.de.allowed && name.de.needsOverride)
  assert.deepEqual(name.de.checks, ['person_name'])
  assert.deepEqual(approveDefault(name), ['fr', 'it'])
  // Ohne Text in einer Sprache kein Freigeben und kein Übersteuern (missing_text)
  const missing = approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard)
  assert.equal(missing.de.reason, 'kein Text in dieser Sprache')
  assert.ok(!missing.de.allowed && !canOverride(missing.de) && !selectable(missing.de, true))
  assert.deepEqual(missing.de.checks, [])
})

test('Übersteuern und Sprache hängen zusammen, keine Sprache fällt still weg', () => {
  const opts = approveOptions({}, biz('26.4901'), 'summaryEasy', data.labels, data.hard)
  let sel = approveSelection(opts, null)
  // Sprache mit hartem Befund lässt sich ohne Übersteuern nicht wählen
  assert.deepEqual(toggleLang(opts, sel, 'fr', true), sel)
  // Übersteuern an setzt auch die Sprache
  sel = toggleOverride(opts, sel, 'fr', true)
  assert.deepEqual(sel, pick(['de', 'fr', 'it'], ['fr']))
  assert.deepEqual(approveChoice(opts, sel, data.hard), { languages: ['de', 'fr', 'it'], override: { fr: ['sentence_without_fact'] } })
  // Sprache aus nimmt das Übersteuern weg
  assert.deepEqual(toggleLang(opts, sel, 'fr', false), pick(['de', 'it']))
  // Übersteuern aus nimmt die Sprache weg (ohne Übersteuern lässt sie sich nicht freigeben)
  assert.deepEqual(toggleOverride(opts, sel, 'fr', false), pick(['de', 'it']))
  // Sprache ohne harten Befund: Übersteuern gibt es nicht, ihr Häkchen bleibt frei wählbar
  assert.deepEqual(toggleOverride(opts, sel, 'de', true), sel)
  assert.deepEqual(toggleLang(opts, sel, 'de', false), pick(['fr', 'it'], ['fr']))
  // Der Hinweis bei der Sprache zeigt das Übersteuern, nicht mehr «lässt sich erst mit …»
  assert.equal(langNote(opts.fr, [], data.labels), 'harte Regel: Satz ohne Beleg · lässt sich erst mit «harte Regel übersteuern» freigeben')
  assert.equal(langNote(opts.fr, opts.fr.checks, data.labels), 'übersteuert: Satz ohne Beleg')
  assert.equal(langNote(opts.de, [], data.labels), null)
  // Was «Freigeben» in den Entwurf legt, steht im Feld
  assert.equal(choiceText(approveChoice(opts, sel, data.hard), data.labels), 'Freigeben legt in den Entwurf: de, fr, it; übersteuert fr Satz ohne Beleg.')
  assert.equal(choiceText(approveChoice(opts, pick([]), data.hard), data.labels, opts), 'Noch keine Sprache gewählt.')
  // Freigabe im Entwurf: dieselben Häkchen wieder
  const d = setAction({}, biz('26.4901'), { kind: 'summaryEasy', action: 'approve', ...approveChoice(opts, sel, data.hard) })
  assert.deepEqual(approveSelection(opts, payload(d)[20264901].actions[0]), sel)
})

test('Bearbeitung: gibt die Sprache frei; die Namensregel hat ein eigenes Häkchen', () => {
  const b = biz('26.4901')
  const edited = setEdit({}, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'La Confédération devrait payer pour cela.', facts: ['f2'] })
  const after = approveOptions(edited, b, 'summaryEasy', data.labels, data.hard)
  assert.ok(after.fr.allowed && after.fr.viaEdit && !after.fr.needsOverride)
  assert.equal(selectable(after.fr, true), false) // Häkchen gesetzt durch die Bearbeitung
  // «harte Regel übersteuern» nur mit Regeln, die hier einen harten Befund haben, ohne Namensregel
  assert.deepEqual(after.fr.checks, ['sentence_without_fact'])
  assert.ok(canOverride(after.fr) && after.fr.nameOverride)
  assert.deepEqual(approveDefault(after), ['de', 'it'])
  // Ohne Übersteuern bleibt die Bearbeitung allein (keine Freigabe nötig)
  assert.deepEqual(approveChoice(after, pick([]), data.hard), { languages: [], override: {} })
  // Häkchen der bearbeiteten Sprache zählen nur aus dem Entwurf, nicht aus der Auswahl
  assert.deepEqual(approveChoice(after, pick(['de'], ['fr']), data.hard), { languages: ['de'], override: {} })
  assert.deepEqual(toggleOverride(after, pick(['de']), 'fr', true), pick(['de']))
  // Beide Häkchen der bearbeiteten Sprache schreiben direkt in den Entwurf, ohne «Freigeben»;
  // override gilt nur für Sprachen der Freigabe, darum kommt fr hinein
  let d = setEditOverride(edited, b, 'summaryEasy', 'fr', after.fr.checks, true, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  d = setEditOverride(d, b, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['person_name', 'sentence_without_fact'] } }])
  assert.equal('held' in payload(d)[20264901], false) // nur im Editor
  assert.equal(draftSize(d).changes, 2)
  // «Freigeben» der übrigen Sprachen behält das Übersteuern der bearbeiteten Sprache; die
  // Statuszeile nennt nur die übrigen
  const opts = approveOptions(d, b, 'summaryEasy', data.labels, data.hard)
  const pend = actionsOf(d, b)[0]
  // Die Vorwahl der übrigen Sprachen bleibt (fr kam nur über das Übersteuern in die Freigabe)
  assert.deepEqual(approveSelection(opts, pend), pick(['de', 'it']))
  const choice = approveChoice(opts, pick(['de', 'it']), data.hard, pend)
  assert.deepEqual(choice, { languages: ['de', 'fr', 'it'], override: { fr: ['person_name', 'sentence_without_fact'] } })
  assert.deepEqual(ownChoice(opts, choice), { languages: ['de', 'it'], override: {} })
  assert.equal(choiceText(ownChoice(opts, choice), data.labels, opts), 'Freigeben legt in den Entwurf: de, it.')
  const both = setAction(d, b, { kind: 'summaryEasy', action: 'approve', ...choice })
  assert.deepEqual(actionsOf(both, b)[0].override, { fr: ['person_name', 'sentence_without_fact'] })
  // Direkt im Entwurf: gilt nicht als «nicht übernommen»
  assert.equal(unapplied(opts, approveSelection(opts, pend), pend, data.hard), false)
  // Hinweis der bearbeiteten Sprache: was im Entwurf übersteuert ist
  assert.equal(langNote(opts.fr, pend.override.fr, data.labels), 'übersteuert: Satz ohne Beleg')
  // Übersteuern aus: mit der letzten Regel geht die Sprache wieder aus der Freigabe
  const less = setEditOverride(d, b, 'summaryEasy', 'fr', after.fr.checks, false, data.hard)
  assert.deepEqual(actionsOf(less, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['person_name'] } }])
  assert.deepEqual(actionsOf(setEditOverride(less, b, 'summaryEasy', 'fr', [NAME_CHECK], false, data.hard), b), [])
  // Bearbeitung verwerfen: Übersteuern und Sprache fallen weg, nichts wird still freigegeben
  assert.deepEqual(clearEdit(d, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2 }), {})
  assert.deepEqual(actionsOf(clearEdit(both, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2 }), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'it'] }])
  // Bearbeitung gleich wie der Satz in der Datei: fällt weg, ebenso das Übersteuern
  const orig = b.texts.fr.summaryEasy[1]
  assert.deepEqual(setEdit(d, b, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: orig.text, facts: orig.facts ?? [] }), {})
  // Ohne Bearbeitung kein direktes Übersteuern
  assert.deepEqual(setEditOverride({}, b, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard), {})
  // Bearbeitung in einer Sprache ohne harten Befund: nur das Häkchen der Namensregel
  const de = approveOptions(setEdit({}, b, { kind: 'summaryEasy', lang: 'de', sentence: 1, text: 'Neuer Satz.', facts: ['f1'] }), b, 'summaryEasy', data.labels, data.hard)
  assert.deepEqual(de.de.checks, [])
  assert.ok(!canOverride(de.de) && de.de.nameOverride)
  assert.equal(de.de.note, null)
  // Harter Namensbefund in der bearbeiteten Sprache: auch er nur über das eigene Häkchen
  const named = approveOptions(setEdit({}, biz('26.4903'), { kind: 'teaser', lang: 'de', sentence: 1, text: 'Ein Postulat verlangt einen Bericht.', facts: ['f1'] }), biz('26.4903'), 'teaser', data.labels, data.hard)
  assert.deepEqual(named.de.checks, [])
  assert.ok(named.de.nameOverride && named.de.note === 'harte Regel: Name eines Ratsmitglieds')
  // Ohne Liste der harten Regeln in den Daten gilt jede Regel als hart, auch die Namensregel;
  // gilt die Namensregel nicht als hart, gibt es ihr Häkchen nicht
  assert.ok(approveOptions(edited, b, 'summaryEasy', data.labels).fr.nameOverride)
  assert.equal(approveOptions(edited, b, 'summaryEasy', data.labels, ['sentence_without_fact']).fr.nameOverride, false)
})

test('Übersteuert pro Textart und Sprache, aus kinds[K].overridden', () => {
  const b = biz('25.4902')
  const name = b.findings.find((f) => f.check === 'person_name')
  assert.equal(overriddenIn(b, name, 'summary', 'de'), true)
  assert.equal(name.hard, true) // hard bleibt
  assert.equal(overriddenIn(biz('26.4903'), biz('26.4903').findings.find((f) => f.check === 'person_name'), 'teaser', 'de'), false)
  assert.equal(overriddenIn(b, { check: 'ai_contradiction', level: 'fail', hard: false, overridden: true, kind: 'summary', lang: 'de' }, 'summary', 'de'), false) // nur harte
  assert.deepEqual(b.kinds.summary.overridden, { de: ['person_name'] })
  assert.deepEqual(biz('26.4901').kinds.summary.overridden, {})
  assert.deepEqual(biz('26.4905').kinds.summary.overridden, {}) // ohne Datei ergänzt
  assert.equal(b.kinds.summary.state, 'hand')
  // Befund ohne Textart: übersteuert in der Textart, die ihn in jeder Sprache übersteuert, nicht
  // aus findings[].overridden (das gilt nur überall)
  const loose = structuredClone(b)
  const fact = { check: 'person_name', label: 'Name eines Ratsmitglieds', level: 'fail', hard: true, overridden: false, source: 'regel', lang: 'de', kind: null, sentence: null, detail: '' }
  loose.kinds.summary.overridden = { de: ['person_name'], fr: ['person_name'], it: ['person_name'] }
  assert.equal(overriddenIn(loose, fact, 'summary', 'fr'), true)
  assert.equal(overriddenIn(loose, fact, 'teaser', 'fr'), false)
  assert.equal(overriddenIn(loose, { ...fact, overridden: true }, 'teaser', 'de'), false)
  loose.kinds.summary.overridden = { de: ['person_name'], fr: ['person_name'] }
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
  assert.deepEqual(approveChoice(again, pick(['de'], ['de']), data.hard), { languages: ['de'], override: { de: ['person_name'] } })
  assert.equal(overrideText({ fr: ['sentence_without_fact', 'person_name'], de: ['unknown_fact'] }, data.labels), 'de Beleg unbekannt; fr Satz ohne Beleg, Name eines Ratsmitglieds')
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
  assert.deepEqual(approveDefault(opts), [])
  // Auch mit gesetzten Häkchen kommt nichts in die Freigabe
  assert.deepEqual(approveChoice(opts, pick(LANGS, LANGS), data.hard), { languages: [], override: {} })
  assert.deepEqual(toggleOverride(opts, pick([]), 'de', true), pick([]))
  assert.equal(choiceText(approveChoice(opts, pick([]), data.hard), data.labels, opts), 'Hier lässt sich keine Sprache neu freigeben.')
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
  // Bearbeitet: die Sprache bleibt in der Freigabe der Bearbeitung, die Namensregel bleibt wählbar
  const ed = setEdit({}, mixed, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'Texte nouveau.', facts: ['f2'] })
  const e = approveOptions(ed, mixed, 'summaryEasy', data.labels, data.hard)
  assert.ok(e.fr.allowed && e.fr.viaEdit && e.fr.nameOverride && !canOverride(e.fr))
  assert.equal(e.fr.note, 'harte Regel: Satz ohne Beleg · harte Regel, nie übersteuerbar: Zitat steht nicht im amtlichen Text')
  assert.deepEqual(actionsOf(setEditOverride(ed, mixed, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard), mixed), [
    { kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['person_name'] } },
  ])
  // An einem Satz (falls die Regel einmal so meldet): bearbeiten oder neu schreiben lassen
  const atSentence = structuredClone(biz('26.4901'))
  atSentence.findings.push({ ...b.findings[0], kind: 'summaryEasy', lang: 'fr', sentence: 1 })
  assert.match(blockedHint(approveOptions({}, atSentence, 'summaryEasy', data.labels, data.hard), data.labels), /Den Satz mit einem anderen Beleg bearbeiten oder neu schreiben lassen/)
  // Kein Text: Grund wie bisher
  assert.equal(approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard).de.reason, 'kein Text in dieser Sprache')
})

test('Voller Name: nie übersteuerbar, auch nicht mit «Namensregel übersteuern»; nur Bearbeiten hilft', () => {
  // 26.4912: Satz 3 der deutschen Zusammenfassung nennt einen erfundenen vollen Namen (wie in
  // tests/test_texts_override.py), dazu ein Übersteuern von person_name aus der Zeit davor
  const b = biz('26.4912')
  assert.deepEqual(b.kinds.summary.fullName, ['de'])
  assert.deepEqual(b.kinds.teaser.fullName, [])
  assert.ok(fullNameIn(b, 'summary', 'de') && !fullNameIn(b, 'summary', 'fr') && !fullNameIn(b, 'teaser', 'de'))
  // Fehlt in älteren Daten oder ohne Rohdaten: leer; nur bekannte Sprachen
  assert.deepEqual(biz('26.4901').kinds.summary.fullName, [])
  assert.deepEqual(biz('26.4905').kinds.summary.fullName, [])
  const odd = normalize({ businesses: [{ id: 1, state: 'teil', kinds: { summary: { state: 'gesperrt', fullName: ['it', 'xx', 3, 'de'] } } }] })
  assert.deepEqual(odd.businesses[0].kinds.summary.fullName, ['de', 'it'])
  // Ohne Bearbeitung: nicht freizugeben, kein Übersteuern, auch nicht anderer Regeln
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  assert.equal(FULL_NAME_HINT, 'Satz oder Beleg nennt ein Ratsmitglied mit vollem Namen: nur Bearbeiten ohne Namen hilft')
  assert.equal(opts.de.reason, FULL_NAME_HINT)
  assert.ok(opts.de.fullName && !opts.de.allowed && !canOverride(opts.de) && !selectable(opts.de, true) && !opts.de.nameOverride)
  assert.deepEqual(opts.de.checks, [])
  assert.equal(opts.de.note, null)
  assert.ok(!opts.fr.fullName && opts.fr.allowed)
  assert.deepEqual(approveDefault(opts), ['fr', 'it'])
  assert.deepEqual(approveChoice(opts, pick(LANGS, ['de']), data.hard), { languages: ['fr', 'it'], override: {} })
  assert.deepEqual(toggleOverride(opts, pick([]), 'de', true), pick([]))
  assert.deepEqual(toggleLang(opts, pick([]), 'de', true), pick([]))
  const hint = fullNameHint(opts)
  assert.match(hint, /lässt sich nie übersteuern, auch nicht mit «Namensregel übersteuern» \(de\)/)
  assert.match(hint, /einen Beleg ohne Namen wählen/)
  assert.equal(fullNameHint(approveOptions({}, biz('26.4903'), 'teaser', data.labels, data.hard)), null)
  // Das gespeicherte Übersteuern hebt nichts auf (die Daten nennen es nicht unter overridden):
  // keine gültige Freigabe, der Befund ist hart, auch wenn overridden person_name nennt
  assert.deepEqual(b.review.kinds.summary.overrides, { de: ['person_name'] })
  assert.deepEqual(b.kinds.summary.overridden, {})
  assert.equal(opts.de.approved, false)
  const name = b.findings.find((f) => f.check === NAME_CHECK)
  const listed = structuredClone(b)
  listed.kinds.summary.overridden = { de: [NAME_CHECK] }
  assert.equal(overriddenIn(listed, name, 'summary', 'de'), false)
  const loose = { ...name, kind: null, sentence: null }
  listed.kinds.summary.overridden = { de: [NAME_CHECK], fr: [NAME_CHECK], it: [NAME_CHECK] }
  assert.equal(overriddenIn(listed, loose, 'summary', 'fr'), false)
  listed.kinds.summary.fullName = []
  assert.equal(overriddenIn(listed, loose, 'summary', 'fr'), true)
  // Nur der volle Name sperrt so: ohne fullName (Nachname) wie bisher mit Übersteuern
  const lastName = structuredClone(b)
  lastName.kinds.summary.fullName = []
  const ln = approveOptions({}, lastName, 'summary', data.labels, data.hard)
  assert.ok(ln.de.allowed && ln.de.needsOverride)
  assert.deepEqual(ln.de.checks, [NAME_CHECK])
  // Ohne gespeicherten Befund (Befunde aus älteren Rohdaten): fullName allein sperrt
  const old = structuredClone(b)
  old.findings = []
  assert.equal(approveOptions({}, old, 'summary', data.labels, data.hard).de.reason, FULL_NAME_HINT)
  // Zusammen mit einer nie übersteuerbaren Regel: beide Gründe
  const both = structuredClone(b)
  both.findings.push({ ...biz('26.4911').findings[0] })
  assert.equal(approveOptions({}, both, 'summary', data.labels, data.hard).de.reason, `nicht freizugeben, nie übersteuerbar: Zitat steht nicht im amtlichen Text · ${FULL_NAME_HINT}`)
  // Bearbeitet: gibt die Sprache frei, aber ohne «Namensregel übersteuern»; der Hinweis bleibt
  const slot = { kind: 'summary', lang: 'de', sentence: 3 }
  const d = setEdit({}, b, { ...slot, text: 'Eingereicht hat es ein Ratsmitglied.', facts: ['f1'] })
  const e = approveOptions(d, b, 'summary', data.labels, data.hard)
  assert.ok(e.de.allowed && e.de.viaEdit && !e.de.nameOverride && !canOverride(e.de))
  assert.equal(e.de.note, FULL_NAME_HINT)
  assert.equal(setEditOverride(d, b, 'summary', 'de', [NAME_CHECK], true, data.hard), d)
  // Steht person_name trotzdem in der Freigabe (von Hand), fällt es weg
  const forced = { kind: 'summary', action: 'approve', languages: ['de'], override: { de: [NAME_CHECK] } }
  assert.deepEqual(approveChoice(e, pick([]), data.hard, forced), { languages: ['de'], override: {} })
  // Andere harte Regeln der bearbeiteten Sprache lassen sich weiter übersteuern, ohne Namensregel
  const other = structuredClone(b)
  other.findings.push({ check: 'sentence_without_fact', label: 'Satz ohne Beleg', level: 'fail', hard: true, overridden: false, source: 'regel', lang: 'de', kind: 'summary', sentence: 2, detail: '' })
  const od = setEdit({}, other, { ...slot, text: 'Eingereicht hat es ein Ratsmitglied.', facts: ['f1'] })
  const oo = approveOptions(od, other, 'summary', data.labels, data.hard)
  assert.deepEqual(oo.de.checks, ['sentence_without_fact'])
  assert.equal(oo.de.note, `harte Regel: Satz ohne Beleg · ${FULL_NAME_HINT}`)
  const both2 = setEditOverride(od, other, 'summary', 'de', [NAME_CHECK, 'sentence_without_fact'], true, data.hard)
  assert.deepEqual(actionsOf(both2, other), [{ kind: 'summary', action: 'approve', languages: ['de'], override: { de: ['sentence_without_fact'] } }])
  // Ohne Bearbeitung nicht übersteuerbar: die Sprache wäre trotz anderer Regel gesperrt
  assert.deepEqual(approveOptions({}, other, 'summary', data.labels, data.hard).de.checks, [])
  // Bearbeitung einer anderen Sprache: dort wie bisher mit «Namensregel übersteuern»
  const fr = approveOptions(setEdit({}, b, { kind: 'summary', lang: 'fr', sentence: 1, text: 'Texte nouveau.', facts: ['f1'] }), b, 'summary', data.labels, data.hard)
  assert.ok(fr.fr.nameOverride && !fr.fr.fullName)
})

test('Bearbeitete Sprache, schon vorher freigegeben: Verwerfen stellt die Freigabe wieder her', () => {
  const b = biz('26.4901')
  const slot = { kind: 'summaryEasy', lang: 'fr', sentence: 2 }
  let d = setAction({}, b, { kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } })
  d = setEdit(d, b, { ...slot, text: 'Texte nouveau.', facts: ['f2'] })
  d = setEditOverride(d, b, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['person_name', 'sentence_without_fact'] } }])
  // Beide Häkchen aus: fr bleibt in der Freigabe, denn sie stand schon vorher darin
  d = setEditOverride(d, b, 'summaryEasy', 'fr', ['sentence_without_fact'], false, data.hard)
  d = setEditOverride(d, b, 'summaryEasy', 'fr', [NAME_CHECK], false, data.hard)
  assert.deepEqual(actionsOf(d, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'] }])
  // Bearbeitung verworfen: die Freigabe wie vor dem ersten Häkchen
  assert.deepEqual(actionsOf(clearEdit(d, b, slot), b), [{ kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } }])
  // «Rückgängig» nimmt auch das direkte Übersteuern weg; Verwerfen stellt danach nichts her
  const undone = clearAction(setEditOverride(d, b, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard), b, 'summaryEasy')
  assert.deepEqual(actionsOf(undone, b), [])
  assert.deepEqual(clearEdit(undone, b, slot), {})
  // Ablehnen nimmt Bearbeitungen und ihr Übersteuern weg
  const rejected = setAction(setEditOverride(d, b, 'summaryEasy', 'fr', [NAME_CHECK], true, data.hard), b, { kind: 'summaryEasy', action: 'reject' })
  assert.deepEqual(payload(rejected)[20264901], { base: b.fileHash, actions: [{ kind: 'summaryEasy', action: 'reject' }], edits: [] })
  assert.equal('held' in rejected[20264901], false)
})

test('Nicht übernommene Häkchen: Speichern warnt, keine geht still verloren', () => {
  const b = biz('26.4901')
  const opts = approveOptions({}, b, 'summaryEasy', data.labels, data.hard)
  // Vorwahl ohne Änderung: nichts zu melden
  assert.equal(unapplied(opts, approveSelection(opts, null), null, data.hard), false)
  // «harte Regel übersteuern» gesetzt, ohne «Freigeben»: nicht übernommen
  const sel = toggleOverride(opts, approveSelection(opts, null), 'fr', true)
  assert.equal(unapplied(opts, sel, null, data.hard), true)
  // Wieder wie vorgewählt: nichts zu melden
  assert.equal(unapplied(opts, toggleOverride(opts, sel, 'fr', false), null, data.hard), false)
  // Mit «Freigeben» übernommen; danach abgewählt, ohne «Freigabe ändern»: wieder nicht übernommen
  const d = setAction({}, b, { kind: 'summaryEasy', action: 'approve', ...approveChoice(opts, sel, data.hard) })
  const pend = actionsOf(d, b)[0]
  assert.equal(unapplied(opts, sel, pend, data.hard), false)
  assert.equal(unapplied(opts, toggleLang(opts, sel, 'it', false), pend, data.hard), true)
  // Abgelehnt im Entwurf: kein Feld, nichts zu melden
  assert.equal(unapplied(opts, sel, { kind: 'summaryEasy', action: 'reject' }, data.hard), false)
  // Liste für «Speichern»: Geschäft und Textart; ohne Datei, übernommen oder übersprungen nichts
  const picks = { [pickKey(b, 'summaryEasy')]: sel, [pickKey(biz('26.4905'), 'teaser')]: pick(['de']) }
  assert.deepEqual(
    unappliedPicks(data, {}, picks).map(({ b, kind }) => [b.number, kind]),
    [['26.4901', 'summaryEasy']],
  )
  assert.deepEqual(unappliedPicks(data, d, picks), [])
  assert.deepEqual(unappliedPicks(data, {}, picks, () => true), [])
  // Gesetzt, nicht übernommen, dann die Sprache bearbeitet: das Übersteuern kommt mit der
  // Bearbeitung in den Entwurf; verworfen, steht wieder nur das Häkchen da
  const e = { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'Texte nouveau.', facts: ['f2'] }
  const kept = setEditKeeping({}, b, e, sel, data.labels, data.hard)
  assert.deepEqual(actionsOf(kept, b), [{ kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact'] } }])
  assert.deepEqual(clearEdit(kept, b, e), {})
  assert.equal(unapplied(opts, sel, null, data.hard), true)
  // Ohne Häkchen oder bei einer anderen Sprache: nur die Bearbeitung
  assert.deepEqual(actionsOf(setEditKeeping({}, b, e, null, data.labels, data.hard), b), [])
  assert.deepEqual(actionsOf(setEditKeeping({}, b, { ...e, lang: 'de', sentence: 1 }, sel, data.labels, data.hard), b), [])
})

test('Freigabe von Hand nur aus langs (gültiger Hash), nicht aus review.kinds.languages', () => {
  const b = structuredClone(biz('25.4902'))
  assert.deepEqual(approveDefault(approveOptions({}, b, 'summary', data.labels, data.hard)), [])
  // Text in fr geändert: Freigabe verfallen, auch wenn review.kinds sie noch nennt
  b.kinds.summary.langs.fr = 'gesperrt'
  const opts = approveOptions({}, b, 'summary', data.labels, data.hard)
  assert.equal(opts.fr.approved, false)
  assert.ok(opts.de.approved && opts.it.approved)
  assert.deepEqual(approveDefault(opts), ['fr'])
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
  const over = setAction({}, b, { kind: 'summaryEasy', action: 'approve', languages: ['fr'], override: { fr: ['sentence_without_fact', 'sentence_without_fact'], de: ['person_name'], it: [] } })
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
})
