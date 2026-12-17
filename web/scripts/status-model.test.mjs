// Probe für das Datenmodell der Seite «Status» (src/editor/statusModel.ts, M18): Räte, Kopf,
// Störungen, Zeitleiste, Kennzahlen. Testdaten: scripts/fixtures/status.json (von Hand, erfundene
// Läufe und Issues im Format von GET api/status, 17.12.2026 09:10 Zürcher Zeit).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import {
  actionsView,
  asStatus,
  councilView,
  countText,
  dataMetrics,
  headView,
  hostingRows,
  hostingView,
  rangeText,
  incidents,
  nextAttempt,
  nextFixed,
  onlineStamp,
  plannedTimes,
  runTone,
  securityMetrics,
  shortWhen,
  smokeMetric,
  timeline,
  when,
} from '../src/editor/statusModel.ts'

const fixture = () => asStatus(JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures', 'status.json'), 'utf8')))
const NOW = new Date('2026-12-17T08:10:00Z') // 09:10 in Zürich

test('Antwort unbekannter Form gibt null, fehlende Teile werden null', () => {
  assert.equal(asStatus(null), null)
  assert.equal(asStatus({ error: 'x' }), null)
  const d = asStatus({ fetchedAt: '2026-12-17T08:10:00Z', site: {}, jobs: [], errors: [], stoerungen: { version: 'x' } })
  assert.deepEqual([d.runs, d.recent, d.issues, d.rollback, d.rerun, d.stoerungen, d.online], [null, null, null, null, null, null, null])
  assert.deepEqual(d.jobs, {})
  assert.deepEqual(d.errors, {})
})

test('Zeiten in Zürcher Zeit, heute nur mit Uhrzeit', () => {
  assert.equal(when('2026-12-17T06:28:00Z', NOW), 'heute, 07:28')
  assert.equal(when('2026-12-16T19:31:00Z', NOW), 'gestern, 20:31')
  assert.equal(when('2026-12-14T19:31:00Z', NOW), '14.12., 20:31')
  assert.equal(when('2025-12-14T19:31:00Z', NOW), '14.12.2025, 20:31')
  assert.equal(shortWhen('2026-12-17T06:00:00Z', NOW), '07:00')
  assert.equal(shortWhen(null, NOW), 'unbekannt')
  // Sommerzeit
  assert.equal(shortWhen('2026-06-01T05:00:00Z', new Date('2026-06-01T08:00:00Z')), '07:00')
})

test('Zustand eines Laufs in Worten', () => {
  assert.equal(runTone({ status: 'in_progress', conclusion: null }), 'running')
  assert.equal(runTone({ status: 'queued', conclusion: null }), 'running')
  assert.equal(runTone({ status: 'completed', conclusion: 'success' }), 'ok')
  assert.equal(runTone({ status: 'completed', conclusion: 'timed_out' }), 'fail')
  assert.equal(runTone({ status: 'completed', conclusion: 'cancelled' }), 'cancelled')
  assert.equal(runTone({ status: 'completed', conclusion: 'skipped' }), 'cancelled')
})

test('Räte: Stand online aus status.json, Rückstand aus Issue und rotem Job', () => {
  const d = fixture()
  assert.equal(onlineStamp(d.site, 'nr'), '2026-12-17T06:28:00Z')
  assert.equal(onlineStamp(d.site, 'sr'), '2026-12-16T19:31:00Z')
  const nr = councilView(d, 'nr', NOW)
  // Der neuste Zeitplan-Lauf hat für den Nationalrat nur einen übersprungenen Job: es gilt 07:00
  assert.equal(nr.state, 'ok')
  assert.equal(nr.chip, 'Aktuell')
  assert.equal(nr.online.text, 'Stand heute, 07:28')
  assert.equal(nr.lastRun.text, '07:00 · Prüfbericht grün')
  assert.equal(nr.bar.value, 'Heute, 07:28')
  assert.equal(nr.bar.sub, 'letzter Lauf 07:00 · grün')
  assert.equal(nr.next, '13:30')
  assert.equal(nr.lastCheck.text, '09:00 · kein neuer Abruf')
  const sr = councilView(d, 'sr', NOW)
  assert.equal(sr.state, 'behind')
  assert.equal(sr.chip, 'Im Rückstand')
  assert.equal(sr.online.text, 'Stand gestern, 20:31')
  assert.equal(sr.online.tone, 'fail')
  assert.equal(sr.lastRun.text, '08:00 · Prüfbericht rot')
  assert.equal(sr.bar.sub, '2 Läufe rot · nächster 13:30')
})

test('Räte: offene Störung «Zeitplan, Planung» hält beide Räte im Rückstand', () => {
  const d = fixture()
  d.issues = [{ ...d.issues[1], number: 82, title: 'Störung: Zeitplan, Planung (Lauf fehlgeschlagen)', scope: 'zeitplan-plan', count: 1 }]
  for (const c of ['nr', 'sr']) {
    const v = councilView(d, c, NOW)
    assert.equal(v.state, 'behind', c)
    assert.equal(v.chip, 'Im Rückstand')
    assert.equal(v.bar.sub, '1 Lauf rot · nächster 13:30')
  }
  assert.equal(headView(d, NOW).title, 'Beide Räte warten auf den nächsten Lauf')
})

test('Räte: laufender Zeitplan und Prüfung, die einen Abruf startet', () => {
  const d = fixture()
  d.recent['zeitplan.yml'] = [{ ...d.recent['zeitplan.yml'][0], id: 1003, status: 'in_progress', conclusion: null, created: '2026-12-17T08:05:00Z', title: 'Zeitplan (Prüfen)' }, ...d.recent['zeitplan.yml']]
  d.runs.push(d.recent['zeitplan.yml'][0])
  d.recent['pruefen.yml'][0] = { ...d.recent['pruefen.yml'][0], created: '2026-12-17T08:04:00Z', updated: '2026-12-17T08:05:30Z' }
  const nr = councilView(d, 'nr', NOW)
  assert.equal(nr.lastRun.text, '09:05 · läuft')
  assert.equal(nr.lastRun.tone, 'running')
  assert.equal(nr.lastCheck.text, '09:04 · neue Abstimmungen, Abruf gestartet')
})

test('Nächster fester Termin: in der Session, am Abend, ausserhalb (Wochenlauf)', () => {
  const d = fixture()
  assert.equal(nextFixed(d, 'nr', new Date('2026-12-17T20:00:00Z')), 'morgen, 07:00')
  // 18.12. letzter Sessionstag, 19.12. Schlusslauf, danach Montag
  assert.equal(nextFixed(d, 'nr', new Date('2026-12-19T20:00:00Z')), 'Montag, 07:00 (wöchentlich)')
  assert.equal(nextFixed(d, 'nr', new Date('2026-12-20T20:00:00Z')), 'morgen, 07:00')
  assert.equal(nextFixed(d, 'nr', new Date('2026-12-21T05:00:00Z')), 'heute, 07:00')
  d.site.abruf = null
  assert.equal(nextFixed(d, 'nr', NOW), 'unbekannt')
})

test('Kopf: Satz, Leiste, Hauptknopf', () => {
  const d = fixture()
  const head = headView(d, NOW)
  assert.equal(head.title, 'Ständerat wartet auf den nächsten Lauf')
  assert.match(head.lead, /^Offen: Zeitplan, Ständerat \(Prüfbericht rot, nichts veröffentlicht\); Website, Upload \(Hosting nicht erreichbar\)\. Online bleibt der letzte gute Stand\.$/)
  assert.deepEqual(head.total, { value: '2 Störungen offen', sub: '1 Daten, 1 Betrieb', tone: 'fail' })
  assert.equal(head.primary, 'upload')
  // Nur eine Störung der Klasse A: kein Hauptknopf, obwohl ein Lauf rot ist (Neustart hilft nicht)
  const onlyA = { ...d, issues: d.issues.filter((i) => i.klass === 'A') }
  assert.ok(onlyA.rerun)
  assert.equal(headView(onlyA, NOW).primary, null)
  // Klasse B mit Nachversuch und passendem rotem Lauf: Neustart als Hauptknopf
  const texte = { ...d, issues: [{ ...d.issues[0], scope: 'ki-texte', lastRun: 3005 }], rerun: { ...d.rerun, id: 3005, workflow: 'texte.yml', name: 'KI-Texte' } }
  assert.equal(headView(texte, NOW).primary, 'rerun')
  // Alles grün
  d.issues = []
  d.jobs['1001'] = d.jobs['1001'].map((j) => (j.name.startsWith('sr ') ? { ...j, conclusion: 'success' } : j))
  d.jobs['1002'] = d.jobs['1002'].map((j) => (j.name.startsWith('sr ') ? { ...j, conclusion: 'success' } : j))
  d.rerun = null
  const ok = headView(d, NOW)
  assert.equal(ok.title, 'Alles läuft wie geplant')
  assert.equal(ok.lead, 'Beide Räte sind auf dem Stand ihres letzten Laufs. Nächster fester Termin: 13:30.')
  assert.equal(ok.total.value, 'Keine Störung')
  assert.equal(ok.primary, null)
  // Issues nicht abrufbar
  d.issues = null
  d.errors = { issues: 'GitHub nicht erreichbar oder Zeitlimit.' }
  const none = headView(d, NOW)
  assert.equal(none.title, 'Störungen nicht abrufbar')
  assert.equal(none.total.value, 'nicht abrufbar')
  assert.match(none.lead, /nicht abrufbar/)
})

test('Störungen: Klasse A zuerst, passende Aktion und Links', () => {
  const d = fixture()
  const list = incidents(d, NOW)
  assert.deepEqual(list.map((i) => i.number), [80, 81])
  const [a, b] = list
  assert.equal(a.chip, 'Klasse A · Daten')
  assert.equal(a.title, 'Zeitplan, Ständerat (Prüfbericht rot, nichts veröffentlicht)')
  assert.equal(a.since, 'seit 07:24')
  // Klasse A: kein Neustart, auch wenn der letzte rote Lauf dieser Zeitplan ist
  assert.equal(d.rerun.id, 1002)
  assert.deepEqual(a.actions, [])
  assert.deepEqual(a.links.map((l) => l.label), ['Prüfbericht ansehen', 'Störung auf GitHub'])
  assert.equal(a.links[0].href, 'https://github.com/lasandola/politmap/actions/runs/1002')
  // Zuletzt: Zeit des letzten Fehlversuchs (Lauf 1002), nicht die letzte Änderung des Issues
  assert.deepEqual(a.facts, [
    { label: 'Fehlversuche', value: '2' },
    { label: 'Zuletzt', value: '08:00' },
    { label: 'Nächster Versuch', value: '13:30 oder früher' },
    { label: 'Kommentare', value: '1' },
  ])
  assert.equal(a.what, null) // wiederholt nur den Titel
  assert.equal(a.fixed, null)
  assert.equal(b.what, 'Hosting nicht erreichbar (keine Verbindung zum Hosting).')
  assert.equal(b.chip, 'Klasse B · Betrieb')
  assert.deepEqual(b.actions, ['upload']) // roter Lauf 1002 gehört nicht zur Website
  assert.deepEqual(b.facts.map((f) => f.label), ['Fehlversuche', 'Zuletzt', 'Kommentare'])
  assert.equal(b.toKi, false)
  d.issues = [{ ...d.issues[0], scope: 'texte-zurueckgehalten-sr', klass: 'A', lastRun: null, url: null }]
  const [t] = incidents(d, NOW)
  assert.equal(t.toKi, true)
  assert.deepEqual(t.links, [])
  d.issues = null
  assert.equal(incidents(d, NOW), null)
})

test('Störungen: Aktionen nur für Klasse B mit Nachversuch (config/stoerungen.yaml)', () => {
  const d = fixture()
  const upload = d.issues.find((i) => i.scope === 'website-upload')
  // Roter Lauf ist der letzte Fehlversuch dieser Störung: auch Neustart
  d.rerun = { ...d.rerun, id: 2010, workflow: 'deploy.yml', name: 'Website' }
  assert.deepEqual(incidents({ ...d, issues: [upload] }, NOW)[0].actions, ['upload', 'rerun'])
  // Überwachung: Nachversuch über ueberwachung.yml, roter Lauf derselbe
  const watch = { ...upload, number: 83, scope: 'ueberwachung', lastRun: 2010 }
  assert.deepEqual(incidents({ ...d, issues: [watch] }, NOW)[0].actions, ['rerun'])
  // Gleicher Bereich in Klasse A (Zugang abgelehnt): nichts neu starten, nichts hochladen
  assert.deepEqual(incidents({ ...d, issues: [{ ...upload, klass: 'A' }] }, NOW)[0].actions, [])
  // Bereich ohne retry (Inhalte) und Konfiguration nicht abrufbar
  assert.deepEqual(incidents({ ...d, issues: [{ ...upload, scope: 'inhalte' }] }, NOW)[0].actions, [])
  assert.deepEqual(incidents({ ...d, issues: [upload], stoerungen: null }, NOW)[0].actions, [])
})

test('Störungen: Nächster Versuch aus wartendem Nachversuch, sonst Termin oder nichts', () => {
  const d = fixture()
  const upload = d.issues.find((i) => i.scope === 'website-upload')
  assert.equal(nextAttempt(d, upload, NOW), null)
  d.runs.push({ ...d.runs[0], id: 7001, workflow: 'nachversuch.yml', name: 'Nachversuch', title: 'Nachversuch deploy.yml', status: 'in_progress', conclusion: null, created: '2026-12-17T07:50:00Z' })
  assert.equal(nextAttempt(d, upload, NOW), '09:20 (Nachversuch)') // 08:50 plus retry_minutes
  assert.equal(nextAttempt(d, { ...upload, scope: 'ki-texte' }, NOW), null) // anderes Ziel
  const sr = d.issues.find((i) => i.scope === 'zeitplan-sr')
  assert.equal(nextAttempt(d, sr, NOW), '13:30 oder früher')
  assert.equal(nextAttempt(d, sr, new Date('2026-12-21T05:00:00Z')), 'heute, 07:00') // ausserhalb der Session
  assert.equal(nextAttempt(d, { ...sr, scope: 'nachkontrolle-sr' }, NOW), null)
})

test('Störungen: «Behoben, Bestätigung offen» nur mit Pull Request nach dem letzten Fehlversuch', () => {
  const d = fixture()
  const sr = d.issues.find((i) => i.scope === 'zeitplan-sr')
  sr.fix = { number: 76, merged: '2026-12-17T07:40:00Z', url: 'https://github.com/lasandola/politmap/pull/76' }
  let a = incidents(d, NOW).find((i) => i.number === sr.number)
  assert.equal(a.fixed, 'Behoben mit Pull Request 76; der nächste Lauf bestätigt es.')
  assert.deepEqual(a.links.map((l) => l.label), ['Prüfbericht ansehen', 'Pull Request 76', 'Störung auf GitHub'])
  // Gemergt vor dem letzten Fehlversuch (07:00:40Z): nicht behoben
  sr.fix.merged = '2026-12-17T06:59:00Z'
  a = incidents(d, NOW).find((i) => i.number === sr.number)
  assert.equal(a.fixed, null)
})

test('Zeitleiste: Zeilen in fester Folge, geplante Termine, rot zuletzt gezeichnet', () => {
  const d = fixture()
  const tl = timeline(d, NOW)
  assert.equal(tl.nowMinute, 9 * 60 + 10)
  assert.deepEqual(tl.rows.map((r) => r.name), ['Zeitplan', 'Prüfen', 'Website', 'KI-Texte', 'Inhalte', 'CI'])
  const plan = tl.rows[0]
  assert.deepEqual(plan.points.map((p) => [p.time, p.tone]), [
    ['13:30', 'planned'],
    ['20:30', 'planned'],
    ['07:00', 'fail'],
    ['08:00', 'fail'],
  ])
  assert.equal(plan.points[2].label, 'Zeitplan, 07:00, rot')
  assert.equal(plan.points[0].url, null)
  const site = tl.rows[2]
  assert.deepEqual(site.counts, { ok: 3, fail: 2, cancelled: 1, running: 1 })
  assert.equal(site.points.at(-1).tone, 'fail')
  assert.equal(countText(site.counts), '2 rot, 1 läuft, 3 grün, 1 abgelöst')
  assert.equal(countText({}), 'kein Lauf')
  // Ausserhalb der Session nur der Wochenlauf am Montag
  assert.deepEqual(plannedTimes(d, new Date('2026-12-21T05:00:00Z')), ['07:00'])
  assert.deepEqual(plannedTimes(d, new Date('2026-12-22T05:00:00Z')), [])
  // Läufe nicht abrufbar
  d.runs = null
  assert.equal(timeline(d, NOW).rows, null)
})

test('Läufe von gestern zählen nicht für heute', () => {
  const d = fixture()
  d.runs.push({ ...d.runs[0], id: 9, workflow: 'nachversuch.yml', name: 'Nachversuch', created: '2026-12-16T22:59:00Z' })
  assert.ok(!timeline(d, NOW).rows.some((r) => r.name === 'Nachversuch'))
  d.runs.push({ ...d.runs[0], id: 10, workflow: 'nachversuch.yml', name: 'Nachversuch', created: '2026-12-16T23:01:00Z' })
  assert.ok(timeline(d, NOW).rows.some((r) => r.name === 'Nachversuch' && r.points[0].time === '00:01'))
})

test('Korrekte Daten: Nachrechnung pro Rat, Rauchtest, Referenzfälle, Nachkontrolle, KI-Texte', () => {
  const d = fixture()
  const m = Object.fromEntries(dataMetrics(d, NOW).map((x) => [x.key, x]))
  assert.deepEqual([m['check-nr'].value, m['check-nr'].sub], ['Grün', 'Lauf 07:00, Legislatur 52'])
  assert.deepEqual([m['check-sr'].value, m['check-sr'].tone], ['Rot', 'fail'])
  assert.deepEqual([m.smoke.value, m.smoke.sub], ['Rot', '08:30 · Upload oder Rauchtest'])
  assert.deepEqual([m.reference.value, m.reference.tone], ['0 von 11', 'warn'])
  assert.deepEqual([m.recheck.value, m.recheck.sub], ['Noch nie', 'abgeschlossene Sessionen, monatlich geplant'])
  assert.deepEqual([m.texts.value, m.texts.sub], ['Grün', 'letzter Lauf 07:08 · keine zurückgehalten'])
  d.issues.push({ ...d.issues[0], number: 90, scope: 'texte-zurueckgehalten-sr' })
  const t = dataMetrics(d, NOW).find((x) => x.key === 'texts')
  assert.deepEqual([t.value, t.tone, t.sub], ['Zurückgehalten', 'warn', 'Texte zurückgehalten: Ständerat · Daten online'])
})

test('Rauchtest: grün, Nachversuch (Klasse B), ohne Upload', () => {
  const d = fixture()
  d.jobs['2010'] = []
  assert.deepEqual([smokeMetric(d, NOW).value, smokeMetric(d, NOW).sub], ['Grün', '08:22 · alle Daten Byte für Byte'])
  d.jobs['2009'][2].steps = [
    { name: 'Hochladen', conclusion: 'success' },
    { name: 'Rauchtest', conclusion: 'success' },
    { name: 'Rauchtest einordnen', conclusion: 'success' },
  ]
  assert.equal(smokeMetric(d, NOW).value, 'Nachversuch')
  // Wegen Metanet verschoben (Schritt «Verschoben wegen Metanet»)
  const up = Object.values(d.jobs).flat().find((j) => j.name === 'upload' && j.steps)
  up.steps = [{ name: 'Verschoben wegen Metanet', conclusion: 'success' }, { name: 'Hochladen', conclusion: 'skipped' }]
  assert.equal(smokeMetric(d, NOW).value, 'Verschoben')
  d.jobs = {}
  assert.equal(smokeMetric(d, NOW).value, 'Kein Upload')
  d.recent['deploy.yml'] = null
  assert.equal(smokeMetric(d, NOW).value, 'Nicht abrufbar')
})

test('Hosting: Platzhalter ohne Servernamen, letzte Überwachung', () => {
  const rows = hostingRows(fixture(), NOW)
  assert.deepEqual(rows[0], { label: 'Statusseite von Metanet', line: { text: 'noch nicht verbunden', tone: 'none' } })
  assert.equal(rows[1].line.text, 'grün, Überwachung 08:35')
})

// Stand der Statusseite von Metanet wie im Artefakt metanet-status (erfundene Werte)
const metanet = (over = {}) => ({
  fetchedAt: '2026-12-17T08:05:00Z',
  readable: true,
  problem: null,
  mode: 'verschieben',
  server: 'ok',
  network: 'ok',
  dns: 'eingeschraenkt',
  maintenance: [
    { kind: 'wartung', title: 'Kurzfristige Wartungsarbeiten', start: '2026-12-18T19:00:00Z', end: '2026-12-19T05:00:00Z', phase: 'angekuendigt', affects: ['server'] },
    { kind: 'wartung', title: 'Netz', start: '2026-12-22T21:00:00Z', end: '2026-12-22T23:00:00Z', phase: 'angekuendigt', affects: ['network'] },
  ],
  messages: [
    { kind: 'wartung', title: 'Kurzfristige Wartungsarbeiten', start: '2026-12-14T19:00:00Z', end: '2026-12-15T05:00:00Z', phase: 'vorbei', affects: ['server'] },
    { kind: 'stoerung', title: 'DNS langsam', start: '2026-12-17T07:40:00Z', end: null, phase: 'laufend', affects: ['dns'] },
  ],
  pause: null,
  ...over,
})
const withMetanet = (over, page = null) => asStatus({ ...JSON.parse(readFileSync(join(import.meta.dirname, 'fixtures', 'status.json'), 'utf8')), metanet: metanet(over), metanetPage: page })

test('Hosting: Zeitspannen in Zürcher Zeit', () => {
  assert.equal(rangeText('2026-12-18T19:00:00Z', '2026-12-19T05:00:00Z', NOW), '18.12., 20:00 bis 19.12., 06:00')
  assert.equal(rangeText('2026-12-17T09:00:00Z', '2026-12-17T11:00:00Z', NOW), 'heute, 10:00 bis 12:00')
  assert.equal(rangeText('2026-12-17T07:40:00Z', null, NOW), 'ab heute, 08:40')
  assert.equal(rangeText('2026-12-15T19:00:00Z', '2026-12-16T05:00:00Z', NOW), '15.12., 20:00 bis 16.12., 06:00')
})

test('Hosting: Stand von Metanet in Leiste, Zeilen und Meldungen', () => {
  const v = hostingView(withMetanet({}, 'https://status.example.org/'), NOW)
  assert.equal(v.connected, true)
  assert.deepEqual(v.bar, { value: 'Funktionsbereit', sub: 'Wartung 18.12., 20:00 bis 19.12., 06:00', tone: 'ok' })
  const rows = Object.fromEntries(v.rows.map((r) => [r.label, r.line]))
  assert.deepEqual(rows['Unser Server'], { text: 'Funktionsbereit', tone: 'ok' })
  assert.deepEqual(rows.DNS, { text: 'Eingeschränkt', tone: 'warn' })
  assert.equal(rows['Nächste Wartung'].text, '18.12., 20:00 bis 19.12., 06:00 (und 1 weitere)')
  assert.equal(rows['Website erreichbar, Zertifikat'].text, 'grün, Überwachung 08:35')
  assert.deepEqual(rows.Statusseite, { text: 'gelesen 09:05', tone: 'ok' })
  assert.deepEqual(v.messages.map((m) => [m.chip, m.when, m.title]), [
    ['Wartung', '14.12., 20:00 bis 15.12., 06:00', 'Kurzfristige Wartungsarbeiten'],
    ['Störung', 'läuft · ab heute, 08:40', 'DNS langsam'],
  ])
  assert.equal(v.page, 'https://status.example.org/')
  assert.match(v.policy, /wartet bis zum gemeldeten Ende/)
  assert.match(v.lead, /Zuletzt heute, 09:05/)
  // die Seite nennt den Server nur «Unser Server» (der Name ist ein Secret und steht nirgends)
  assert.equal(v.rows[0].label, 'Unser Server')
})

test('Hosting: Wartung läuft, Läufe warten; nur anzeigen', () => {
  const pause = { kind: 'wartung', until: '2026-12-17T10:00:00Z', affects: ['server'] }
  const v = hostingView(withMetanet({ server: 'wartung', pause }), NOW)
  assert.deepEqual(v.bar, { value: 'Wartung', sub: 'bis 11:00, Läufe warten', tone: 'warn' })
  assert.deepEqual(v.rows.find((r) => r.label === 'Läufe').line, { text: 'warten bis heute, 11:00', tone: 'warn' })
  const show = hostingView(withMetanet({ pause, mode: 'anzeigen' }), NOW)
  assert.equal(show.bar.sub, 'bis 11:00')
  assert.match(show.policy, /nur angezeigt/)
  assert.equal(show.rows.find((r) => r.label === 'Läufe').line.text, 'laufen weiter (nur anzeigen)')
})

test('Hosting: nicht lesbar, veraltet, nicht abrufbar', () => {
  const unread = hostingView(withMetanet({ readable: false, problem: 'nicht_erreichbar', server: null, maintenance: [], messages: [] }), NOW)
  assert.deepEqual(unread.bar, { value: 'Nicht lesbar', sub: 'Statusseite nicht erreichbar', tone: 'none' })
  assert.equal(unread.messages, null)
  assert.match(unread.empty, /laufen wie ohne sie/)
  const old = hostingView(withMetanet({ fetchedAt: '2026-12-15T08:00:00Z' }), NOW)
  assert.equal(old.stale, true)
  assert.deepEqual(old.bar, { value: 'Veraltet', sub: 'Stand 15.12., 09:00', tone: 'none' })
  assert.equal(old.rows[0].line.tone, 'none')
  const d = fixture()
  d.errors = { metanet: 'GitHub antwortet nicht wie erwartet (500).' }
  const missing = hostingView(d, NOW)
  assert.equal(missing.bar.value, 'Nicht abrufbar')
  assert.match(missing.rows[0].line.text, /^nicht abrufbar: GitHub/)
  assert.match(missing.empty, /nicht abrufbar/)
  assert.match(hostingView(fixture(), NOW).empty, /noch nicht verbunden/)
  // ohne Artefakt: Platzhalter wie vor M17
  assert.equal(hostingView(fixture(), NOW).bar.value, 'Nicht verbunden')
  assert.equal(asStatus({ fetchedAt: 'x', site: {}, metanet: { readable: 'ja' }, metanetPage: 'javascript:x' }).metanet, null)
  assert.equal(asStatus({ fetchedAt: 'x', site: {}, metanetPage: 'javascript:x' }).metanetPage, null)
})

test('Hinweis (Klasse C) ist keine Störung', () => {
  const d = fixture()
  d.issues = [...d.issues, { number: 90, title: 'Hinweis: Wartung bei Metanet in einem festen Termin (Metanet kündigt eine Wartung in einem festen Termin an)',
    url: null, created: '2026-12-17T06:00:00Z', updated: null, comments: 0, scope: 'metanet-termin', klass: 'C', since: '2026-12-17T06:00:00Z',
    count: 1, lastRun: null, what: null, action: 'Meist nichts.' }]
  const before = headView(fixture(), NOW)
  const head = headView(d, NOW)
  assert.equal(head.title, before.title)
  assert.equal(head.total.value, before.total.value)
  assert.match(head.lead, /Hinweis: Wartung bei Metanet in einem festen Termin/)
  const card = incidents(d, NOW).find((i) => i.number === 90)
  assert.deepEqual([card.chip, card.klass, card.facts, card.actions], ['Hinweis', 'C', [], []])
})

test('Sicherheit: ohne Leserecht nur «Von Hand prüfen» mit Link, Sicherheits-Scan aus dem Lauf', () => {
  const list = securityMetrics(fixture(), NOW)
  const m = Object.fromEntries(list.map((x) => [x.key, x]))
  for (const k of ['secrets', 'deps', 'codeql', 'main']) {
    assert.equal(m[k].value, 'Von Hand prüfen')
    assert.match(m[k].href, /^https:\/\/github\.com\/lasandola\/politmap\/settings\//)
  }
  assert.deepEqual([m.audit.value, m.audit.sub], ['Grün', 'pip-audit, npm audit, zizmor · heute, 08:27'])
  // Tokens: keine feste Zahl, neutral nach der Einrichtung
  assert.deepEqual([m.tokens.value, m.tokens.tone], ['Laut Einrichtung', 'none'])
  assert.equal(m.main.label, 'Schutz des Hauptstands')
})

test('Aktionen: letzter roter Lauf und frühere Stände', () => {
  const a = actionsView(fixture(), NOW)
  assert.deepEqual(a.rerun, { id: 1002, text: 'Zeitplan, 08:00', url: 'https://github.com/lasandola/politmap/actions/runs/1002', dataError: true })
  assert.deepEqual(a.rollback.map((r) => [r.id, r.text]), [
    [2007, 'Stand von heute, 07:12'],
    [2001, 'Stand von heute, 01:56'],
  ])
  assert.equal(a.online, 'Online ist der Stand aus Lauf 2009 (heute, 08:09).')
  const d = fixture()
  d.online = null
  assert.match(actionsView(d, NOW).online, /nicht bestimmen/)
  d.site.status = null
  assert.match(actionsView(d, NOW).online, /status\.json/)
})
