// Probe für das Datenmodell der Ansicht KI-Texte (src/editor/kiModel.ts): Zählen, Filtern,
// Entwurf (Spec 6), harte Befunde und ihr Übersteuern, Läufe. Testdaten: scripts/fixtures/ki-texte.json
// (von Hand, erfundene Geschäfte und Sätze, Format wie `monitor texts dashboard`).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import {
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
  counts,
  draftSize,
  filterList,
  hardFindings,
  inSession,
  legislatureText,
  legislatures,
  normalize,
  overrideText,
  overriddenIn,
  payload,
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
  shownSentences,
  toggleLang,
  toggleName,
  toggleOverride,
} from '../src/editor/kiModel.ts'

const raw = JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures', 'ki-texte.json'), 'utf-8'))
const data = normalize(raw)
const biz = (n) => data.businesses.find((b) => b.number === n)
const all = { session: 'alle', sub: '', group: '', why: '', q: '' }
// Häkchen im Feld «… freigeben»: Sprachen, «harte Regel übersteuern», «Namensregel übersteuern»
const pick = (langs, over = [], names = []) => ({ langs, over, names })

test('Testdaten im Format der Spec, ohne Namen', () => {
  assert.equal(data.businesses.length, raw.businesses.length)
  assert.deepEqual(sessionIds(data), ['5301', '5216', '5215', '5214'])
  // Geschäfte ohne Datei: fehlende Teile ergänzt
  const open = biz('26.4905')
  assert.equal(open.fileHash, null)
  assert.equal(open.kinds.summary.state, 'offen')
  assert.equal(open.kinds.summary.langs.it, 'offen')
  assert.deepEqual(open.findings, [])
  // Der Befund «Name eines Ratsmitglieds» nennt nie einen Namen
  for (const b of data.businesses) for (const f of b.findings) if (f.check === 'person_name') assert.equal(f.detail, '')
})

test('Zählen, Filtern, Gründe', () => {
  const c = counts(filterList(data.businesses, { ...all, session: '5216' }))
  assert.deepEqual(c, { ganz: 1, teil: 1, nichts: 1, quelle: 0, abgelehnt: 0, ohne: 1, offen: 2 })
  assert.equal(filterList(data.businesses, all).length, data.businesses.length)
  assert.equal(filterList(data.businesses, { ...all, sub: '5214' }).length, 1)
  assert.equal(filterList(data.businesses, { ...all, group: 'teil' }).length, 2)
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
  // Mit Übersteuern kommt die bearbeitete Sprache in die Freigabe, denn override gilt nur dort
  assert.deepEqual(approveChoice(after, pick(['de'], ['fr']), data.hard), { languages: ['de', 'fr'], override: { fr: ['sentence_without_fact'] } })
  assert.deepEqual(approveChoice(after, pick(['de'], [], ['fr']), data.hard), { languages: ['de', 'fr'], override: { fr: [NAME_CHECK] } })
  const choice = approveChoice(after, pick(['de'], ['fr'], ['fr']), data.hard)
  assert.deepEqual(choice, { languages: ['de', 'fr'], override: { fr: ['person_name', 'sentence_without_fact'] } })
  const d = setAction(edited, b, { kind: 'summaryEasy', action: 'approve', ...choice })
  assert.deepEqual(payload(d)[20264901].actions, [
    { kind: 'summaryEasy', action: 'approve', languages: ['de', 'fr'], override: { fr: ['person_name', 'sentence_without_fact'] } },
  ])
  // Wieder geöffnet: beide Häkchen aus der Freigabe im Entwurf
  assert.deepEqual(approveSelection(after, payload(d)[20264901].actions[0]), pick(['de', 'fr'], ['fr'], ['fr']))
  // Bei der bearbeiteten Sprache ändern die Häkchen der Sprache nichts, Übersteuern aus behält sie
  const both = pick(['de'], ['fr'], ['fr'])
  assert.deepEqual(toggleOverride(after, both, 'fr', false), pick(['de'], [], ['fr']))
  assert.deepEqual(toggleName(after, both, 'fr', false), pick(['de'], ['fr']))
  assert.deepEqual(toggleName(after, both, 'de', true), both) // de nicht bearbeitet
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
  const e = approveOptions(setEdit({}, mixed, { kind: 'summaryEasy', lang: 'fr', sentence: 2, text: 'Texte nouveau.', facts: ['f2'] }), mixed, 'summaryEasy', data.labels, data.hard)
  assert.ok(e.fr.allowed && e.fr.viaEdit && e.fr.nameOverride && !canOverride(e.fr))
  assert.equal(e.fr.note, 'harte Regel: Satz ohne Beleg · harte Regel, nie übersteuerbar: Zitat steht nicht im amtlichen Text')
  assert.deepEqual(approveChoice(e, pick([], ['fr'], ['fr']), data.hard), { languages: ['fr'], override: { fr: ['person_name'] } })
  // An einem Satz (falls die Regel einmal so meldet): bearbeiten oder neu schreiben lassen
  const atSentence = structuredClone(biz('26.4901'))
  atSentence.findings.push({ ...b.findings[0], kind: 'summaryEasy', lang: 'fr', sentence: 1 })
  assert.match(blockedHint(approveOptions({}, atSentence, 'summaryEasy', data.labels, data.hard), data.labels), /Den Satz mit einem anderen Beleg bearbeiten oder neu schreiben lassen/)
  // Kein Text: Grund wie bisher
  assert.equal(approveOptions({}, biz('25.4908'), 'summaryEasy', data.labels, data.hard).de.reason, 'kein Text in dieser Sprache')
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
