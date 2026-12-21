// Probe für die Lage der Häppchen-Bilder (src/lib/nuggets.ts, src/lib/hall.ts).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { hallFit, hallSeats } from '../src/lib/hall.ts'
import { readFileSync } from 'node:fs'
import { decisionClasses, hasDifference } from '../src/lib/reise.ts'
import {
  diffSchema,
  ellipseAngles,
  finalSchema,
  hallsLayout,
  isMotionOrPostulate,
  isWithBill,
  KOM_MINORITY,
  KOM_SIZE,
  kommissionSchema,
  LEG_BOX,
  LEG_T,
  legBoxPx,
  legislatureAxis,
  majoritySchema,
  mergeSessions,
  motionSchema,
  onlyCouncil,
  seatCounts,
  sessionStrip,
  TERM_YEARS,
  tripSchema,
  UNI_SCHEMA,
  UNI_T,
  uniSchema,
} from '../src/lib/nuggets.ts'

// Erfundene Sitzverteilung, Folge wie nach dem Laden (Darstellungsfolge); nur für die Probe
const NR = { council: 'NR', total: 200, groups: [{ code: 'G', seats: 23 }, { code: 'S', seats: 41 }, { code: 'GL', seats: 10 }, { code: 'M-E', seats: 32 }, { code: 'RL', seats: 27 }, { code: 'V', seats: 66 }] }
const SR = { council: 'SR', total: 46, groups: [{ code: 'G', seats: 3 }, { code: 'S', seats: 9 }, { code: 'M-E', seats: 15 }, { code: 'RL', seats: 11 }, { code: 'V', seats: 7 }] }
const sum = (h) => h.groups.reduce((a, g) => a + g.seats, 0)

test('ein Punkt pro Sitz, Grau = Ratsgrösse minus Fraktionssitze', () => {
  const l = hallsLayout([NR, SR])
  for (const h of [NR, SR]) {
    const seats = l.seats.filter((s) => s.council === h.council)
    assert.equal(seats.length, h.total)
    const grey = seats.filter((s) => s.code === null).length
    assert.equal(grey, h.total - sum(h))
    assert.equal(l.halls.find((x) => x.council === h.council).rest, h.total - sum(h))
  }
})

test('Fraktionen in der Folge der Eingabe, nie umsortiert', () => {
  const l = hallsLayout([NR, SR])
  for (const h of [NR, SR]) {
    const runs = seatCounts(l.seats.filter((s) => s.council === h.council && s.code !== null))
    assert.deepEqual(runs.map(([c]) => c), h.groups.map((g) => g.code))
    assert.deepEqual(runs.map(([, n]) => n), h.groups.map((g) => g.seats))
  }
  // Umgekehrte Eingabe ergibt umgekehrte Folge: der Helfer sortiert nicht selbst
  const rev = { ...SR, groups: [...SR.groups].reverse() }
  const runs = seatCounts(hallsLayout([rev]).seats.filter((s) => s.code !== null))
  assert.deepEqual(runs.map(([c]) => c), rev.groups.map((g) => g.code))
})

test('Grau liegt vorne in der Mitte auf der innersten Reihe', () => {
  const placed = hallSeats(46, SR.groups, 100, 0, 0)
  const grey = placed.seats.filter((s) => s.code === null)
  assert.equal(grey.length, 1)
  const innermost = Math.min(...placed.seats.map((s) => Math.hypot(s.x, s.y)))
  assert.ok(Math.abs(Math.hypot(grey[0].x, grey[0].y) - innermost) < 1e-9)
  assert.ok(Math.abs(grey[0].a - Math.PI / 2) < 0.5)
})

test('Halbrund im Kopf der Bilanz: alle Sitze ganz in der Fläche, in jeder Ratsgrösse', () => {
  const [W, H] = [400, 214]
  for (const h of [NR, SR]) {
    const { R, cx, cy } = hallFit(h.total, W, H)
    const { seats, r } = hallSeats(h.total, h.groups, R, cx, cy)
    for (const s of seats) {
      assert.ok(s.x - r >= 0 && s.x + r <= W, `${h.council} waagrecht: ${s.x} ± ${r}`)
      assert.ok(s.y - r >= 0 && s.y + r <= H, `${h.council} senkrecht: ${s.y} ± ${r}`)
    }
  }
})

test('widersprüchliche Sitzdaten: Rat fällt weg, kein Absturz', () => {
  const bad = { council: 'SR', total: 10, groups: SR.groups }
  const l = hallsLayout([NR, bad])
  assert.equal(l.halls.length, 1)
  assert.equal(l.seats.length, NR.total)
  assert.equal(hallsLayout([bad]), null)
  assert.equal(hallsLayout([]), null)
})

test('Mehrheit: Schema mit einem Punkt pro Sitz, oben über, unten unter der Hälfte', () => {
  for (const total of [200, 46, 199]) {
    const s = majoritySchema(total)
    const [all, some] = s.rowsOf
    for (const row of s.rowsOf) {
      assert.equal(row.dots.length, total)
      assert.equal(row.yes + row.out + row.no, total)
      assert.ok(row.yes > row.no, 'mehr Ja als Nein')
    }
    assert.ok(all.yes > total / 2)
    assert.ok(some.yes < total / 2)
    // Linie der Hälfte liegt zwischen den Ja-Punkten oben und rechts der Ja-Punkte unten
    const lastYes = (row) => Math.max(...row.dots.filter((d) => d.kind === 'yes').map((d) => d.x))
    assert.ok(s.half < lastYes(all) + s.pitch)
    assert.ok(s.half > lastYes(some))
  }
  assert.equal(majoritySchema(0), null)
})

test('Reise: Bewegung einmal unter drei Sekunden, Kästchen erscheinen erst, wenn die Vorlage dort ist', () => {
  const t = tripSchema()
  assert.ok(t.end < 3, `Ende ${t.end}`)
  assert.ok(t.markerTotal < t.law, 'Marker ist weg, bevor «Gesetz» erscheint')
  for (let i = 1; i < t.route.length; i++) assert.ok(t.route[i].t > t.route[i - 1].t)
  // Jede Abstimmung liegt auf einer Spur und ploppt nicht vor der Ankunft des Markers auf ihrer Höhe
  for (const b of t.boxes) {
    const legs = t.route.slice(1).map((p, i) => [t.route[i], p]).filter(([a, p]) => a.x === b.side && p.x === b.side && Math.min(a.y, p.y) <= b.y && b.y <= Math.max(a.y, p.y))
    const arrive = legs.length ? Math.min(...legs.map(([a, p]) => (a.y === p.y ? p.t : a.t + ((p.t - a.t) * (b.y - a.y)) / (p.y - a.y)))) : Math.min(...t.route.filter((p) => p.x === b.side && p.y === b.y).map((p) => p.t))
    assert.ok(Number.isFinite(arrive), `Kästchen bei ${b.side}/${b.y} liegt nicht auf der Route`)
    assert.ok(b.d >= arrive - 1e-9, `Kästchen bei ${b.side}/${b.y} zu früh`)
  }
  // Beide Räte gleich behandelt: gleich viele Abstimmungen vor den Differenzen
  const before = (side) => t.boxes.filter((b) => b.side === side && b.y < t.y.d1).length
  assert.equal(before(0), before(100))
  // Alles liegt auf der Bühne
  for (const y of [...t.boxes.map((b) => b.y), ...t.labels.map((l) => l.y), t.y.final, t.y.law, t.y.ref]) assert.ok(y > 0 && y < t.H)
})

test('Reise: Keyframes des Markers in styles.css passen zur Route (statisch wegen CSP)', () => {
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  const dur = css.match(/animation:\s*nug-trip-move\s+([\d.]+)s/)
  assert.ok(dur, 'Animation des Markers fehlt')
  const t = tripSchema()
  assert.ok(Math.abs(Number(dur[1]) - t.markerTotal) < 0.01, `Dauer ${dur[1]} statt ${t.markerTotal.toFixed(2)}`)
  const body = css.match(/@keyframes nug-trip-move \{([\s\S]*?)\n\}/)
  assert.ok(body, 'Keyframes nug-trip-move fehlen')
  const frames = [...body[1].matchAll(/([\d.]+)% \{ left: ([\d.]+)%; top: ([\d.]+)px; opacity: ([\d.]+); \}/g)].map((f) => f.slice(1).map(Number))
  const shown = frames.filter((f) => f[3] === 1)
  assert.equal(shown.length, t.route.length)
  t.route.forEach((p, i) => {
    const [at, left, top] = shown[i]
    assert.ok(Math.abs(at - (p.t / t.markerTotal) * 100) < 0.01, `Bild ${i}: ${at}%`)
    assert.equal(left, p.x)
    assert.equal(top, p.y)
  })
  assert.equal(frames.at(-1)[0], 100)
  assert.equal(frames.at(-1)[3], 0, 'Marker endet unsichtbar')
})

test('Kommission: ein Punkt pro Sitz im Rat, am Tisch genau die Kommissionsgrösse, Minderheit kleiner', () => {
  const k = kommissionSchema(NR.total, SR.total)
  const [nr, sr] = k.columns
  assert.deepEqual([nr.council, sr.council], ['NR', 'SR'])
  assert.equal(nr.hall.seats.length, NR.total)
  assert.equal(sr.hall.seats.length, SR.total)
  for (const c of k.columns) {
    assert.equal(c.table.seats.length, KOM_SIZE[c.council])
    const min = c.table.seats.filter((p) => p.minority).length
    assert.equal(min, KOM_MINORITY[c.council])
    assert.ok(min > 0 && min < KOM_SIZE[c.council] / 2, 'Minderheit ist die kleinere Gruppe')
    // Minderheit sitzt unten am Tisch (zu den Anträgen hin), links und rechts gleich viele
    const low = c.table.seats.filter((p) => p.minority)
    const high = c.table.seats.filter((p) => !p.minority)
    assert.ok(Math.min(...low.map((p) => p.y)) >= Math.max(...high.filter((p) => p.y > k.y.table).map((p) => p.y)) - 1e-9)
    assert.equal(low.filter((p) => p.x < -1e-9).length, low.filter((p) => p.x > 1e-9).length)
    // Jeder fliegende Punkt startet im Band der Halbrunde
    for (const p of c.table.seats) assert.ok(p.y + p.dy <= k.y.hall + 1e-9 && p.y + p.dy >= 0)
  }
  // Gleicher viewBox in beiden Spalten = gleicher Massstab
  assert.equal(nr.hall.viewBox.split(' ').slice(2).join(' '), sr.hall.viewBox.split(' ').slice(2).join(' '))
  assert.equal(kommissionSchema(0, SR.total), null)
  assert.equal(kommissionSchema(NR.total, 0), null)
})

test('Kommission: beide Spalten gleich gestaltet, jede Rücklinie nur in den eigenen Rat', () => {
  const k = kommissionSchema(NR.total, SR.total)
  const [nr, sr] = k.columns
  // Linien als Menge vergleichen (Reihenfolge egal), -0 = 0
  const set = (ls, f) => ls.map(f).map((l) => JSON.stringify(Object.fromEntries(Object.entries(l).map(([key, v]) => [key, v + 0])))).sort()
  assert.deepEqual(set(sr.inner, (l) => l), set(nr.inner, (l) => ({ ...l, x1: -l.x1, x2: -l.x2 })))
  assert.deepEqual(set(sr.outer, (l) => l), set(nr.outer, (l) => ({ ...l, x1: 100 - l.x1, x2: 100 - l.x2 })))
  assert.equal(nr.x + sr.x, 100)
  assert.equal(nr.edge, 0)
  assert.equal(sr.edge, 100)
  // Keine Linie zwischen den Spalten: die Rücklinien bleiben je in ihrer Hälfte der Bühne
  for (const l of nr.outer) assert.ok(Math.max(l.x1, l.x2) <= 50)
  for (const l of sr.outer) assert.ok(Math.min(l.x1, l.x2) >= 50)
  // Pfeil zeigt nach innen in den eigenen Rat, Haken gespiegelt
  // Nationalrat links: Haken und Spitze zeigen nach rechts (+x), Ständerat gespiegelt nach links
  for (const key of ['hook', 'head']) {
    assert.ok(!nr[key].d.includes('-'), `${key} Nationalrat zeigt nach innen`)
    assert.equal(sr[key].d.replaceAll('-', ''), nr[key].d, `${key} gespiegelt`)
  }
  assert.equal(nr.head.dl, sr.head.dl)
  // Anträge in beiden Spalten gleich: ● Mehrheit links, ○ Minderheit rechts, gleich gross
  assert.deepEqual(nr.chips, sr.chips)
  assert.deepEqual(nr.chips.map((c) => c.minority), [false, true])
  assert.equal(nr.chips[0].dx, -nr.chips[1].dx)
})

test('Kommission: Bewegung einmal unter drei Sekunden, Reihenfolge wie im Entwurf', () => {
  const k = kommissionSchema(NR.total, SR.total)
  const T = k.t
  assert.ok(k.end < 3, `Ende ${k.end}`)
  const all = k.columns.flatMap((c) => [
    ...c.table.seats.map((p) => p.d + T.flyDur),
    ...c.table.seats.filter((p) => p.minority).map((p) => p.t + T.splitDur),
    ...[...c.inner, ...c.outer].map((l) => l.d + l.dur),
    c.hook.dl + c.hook.dur,
    c.head.dl + T.fade,
    ...c.chips.map((p) => p.d + T.pop),
  ])
  assert.ok(Math.max(...all) <= k.end + 1e-9, 'nichts läuft über das Ende hinaus')
  for (const c of k.columns) {
    const landed = Math.max(...c.table.seats.map((p) => p.d + T.flyDur))
    for (const p of c.table.seats.filter((x) => x.minority)) assert.ok(p.t >= landed - 0.01, 'hohl erst nach der Landung')
    assert.ok(Math.min(...c.inner.map((l) => l.d)) >= Math.max(...c.table.seats.map((p) => p.t)), 'Anträge nach der Teilung')
    assert.ok(c.hook.dl >= Math.max(...c.outer.map((l) => l.d + l.dur)) - 1e-9, 'Haken nach dem Weg hinauf')
  }
})

test('Kommission: Dauern in styles.css passen zum Zeitplan (statisch wegen CSP)', () => {
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  const { t } = kommissionSchema(NR.total, SR.total)
  const fly = [...css.matchAll(/nug-kom-fly ([\d.]+)s/g)].map((x) => Number(x[1]))
  assert.ok(fly.length >= 2)
  for (const v of fly) assert.equal(v, t.flyDur)
  assert.equal(Number(css.match(/nug-kom-hollow ([\d.]+)s/)[1]), t.splitDur)
  assert.equal(Number(css.match(/\.nug-kom-pop \{[^}]*nug-pop-in ([\d.]+)s/)[1]), t.pop)
  assert.equal(Number(css.match(/\.nug-kom-fade \{[^}]*nug-in ([\d.]+)s/)[1]), t.fade)
  assert.match(css, /@keyframes nug-kom-fly \{/)
  assert.match(css, /@keyframes nug-kom-hollow \{/)
})

test('Kommission: Plätze am Tisch in gleichen Abständen, an den Seiten nicht dichter (11.12.2026)', () => {
  const k = kommissionSchema(NR.total, SR.total)
  for (const col of k.columns) {
    const pts = col.table.seats.map((s) => [s.x, s.y]).sort((p, q) => Math.atan2(p[1] - k.y.table, p[0]) - Math.atan2(q[1] - k.y.table, q[0]))
    const gaps = pts.map((p, i) => Math.hypot(p[0] - pts[(i + 1) % pts.length][0], p[1] - pts[(i + 1) % pts.length][1]))
    assert.ok(Math.max(...gaps) / Math.min(...gaps) < 1.05, `${col.council}: ${Math.min(...gaps)}…${Math.max(...gaps)}`)
  }
  const a = ellipseAngles(30, 10, 4)
  assert.equal(a.length, 4)
})

// --- Session, Geschlossenheit, Legislatur (Welle 3) -------------------------------------------------
// Sessionen einer Legislatur wie im Rats-Index (Daten der Schnittstelle, nur Daten und Art); nur für die Probe
const O = '1861001' // ordentliche Session
const SP = '1861003' // Sondersession
const LEG = [
  ['nr-5201', '2023-12-04', '2023-12-22', O],
  ['nr-5202', '2024-02-26', '2024-03-15', O],
  ['nr-5203', '2024-04-15', '2024-04-17', SP],
  ['nr-5204', '2024-05-27', '2024-06-14', O],
  ['nr-5205', '2024-09-09', '2024-09-27', O],
  ['nr-5206', '2024-12-02', '2024-12-20', O],
  ['nr-5207', '2025-03-03', '2025-03-21', O],
  ['nr-5208', '2025-05-05', '2025-05-07', SP],
  ['nr-5209', '2025-06-02', '2025-06-20', O],
  ['nr-5210', '2025-09-08', '2025-09-26', O],
  ['nr-5211', '2025-12-01', '2025-12-19', O],
  ['nr-5212', '2026-03-02', '2026-03-20', O],
  ['nr-5213', '2026-04-27', '2026-04-30', SP],
  ['nr-5214', '2026-06-01', '2026-06-19', O],
  ['nr-5215', '2026-09-14', '2026-10-02', O],
  ['nr-5216', '2026-11-30', '2026-12-18', O],
].map(([id, start, end, sessionType]) => ({ id, start, end, sessionType }))
const utc = (y, m) => Date.UTC(y, m - 1, 1)

test('Session: Wintersession mit vier ordentlichen Sessionen und einer Sondersession im Fenster', () => {
  const st = sessionStrip('nr-5216', LEG)
  assert.equal(st.w0, utc(2026, 1))
  assert.equal(st.w1, utc(2027, 1))
  assert.equal(st.months.length, 12)
  assert.deepEqual(st.bars.map((b) => b.session.id), ['nr-5212', 'nr-5213', 'nr-5214', 'nr-5215', 'nr-5216'])
  assert.equal(st.bars.filter((b) => b.special).length, 1)
  assert.equal(st.bars.filter((b) => !b.special).length, 4)
  // Wintersession 2025 (Dezember 2025) liegt ausserhalb
  assert.ok(!st.bars.some((b) => b.session.id === 'nr-5211'))
  assert.equal(st.shown.session.id, 'nr-5216')
  for (const b of st.bars) assert.ok(b.x0 >= 0 && b.x1 <= 1 && b.x1 > b.x0)
  // Monate lückenlos von 0 bis 1
  assert.equal(st.months[0].x, 0)
  assert.ok(Math.abs(st.months.reduce((a, mo) => a + mo.w, 0) - 1) < 1e-9)
  // Echte Dauer, Ende inklusive: 19 Tage von 365
  const w = st.shown.x1 - st.shown.x0
  assert.ok(Math.abs(w - 19 / 365) < 1e-9)
  // Längste Pause zwischen Sommer und Herbst
  const sommer = st.bars.find((b) => b.session.id === 'nr-5214')
  const herbst = st.bars.find((b) => b.session.id === 'nr-5215')
  assert.deepEqual(st.gap, { x0: sommer.x1, x1: herbst.x0 })
})

test('Session: Bewegung nach Datum, die gezeigte zuletzt, unter drei Sekunden', () => {
  for (const id of ['nr-5216', 'nr-5213', 'nr-5201']) {
    const st = sessionStrip(id, LEG)
    const others = st.bars.filter((b) => !b.shown)
    for (let i = 1; i < others.length; i++) assert.ok(others[i].d > others[i - 1].d)
    assert.ok(others.every((b) => b.d < st.shown.d))
    assert.ok(st.tName > st.shown.d && st.tGap > st.tName)
    assert.ok(st.end < 3, `${id}: Ende ${st.end}`)
  }
})

test('Session: Fenster über den Jahreswechsel, erste Session im Index, nie über die jüngste hinaus', () => {
  const spring = sessionStrip('nr-5212', LEG)
  assert.equal(spring.w0, utc(2025, 4))
  assert.equal(spring.w1, utc(2026, 4))
  // Erste Session einer Legislatur, ohne ältere Daten: Fenster beginnt mit ihr (Dezember 2023 bis November 2024)
  const first = sessionStrip('nr-5201', LEG)
  assert.equal(first.w0, utc(2023, 12))
  assert.equal(first.w1, utc(2024, 12))
  assert.equal(first.bars[0].session.id, 'nr-5201')
  assert.equal(first.bars[0].x0, (Date.UTC(2023, 11, 4) - first.w0) / (first.w1 - first.w0))
  // Nur drei Sessionen im Index: das Fenster endet mit dem Monat der jüngsten, keine leere Zukunft
  const early = sessionStrip('nr-5201', LEG.slice(0, 3))
  assert.equal(early.w0, utc(2023, 12))
  assert.equal(early.w1, utc(2024, 5))
  assert.equal(early.months.length, 5)
  // Eine einzige Session: kein Balken daneben, keine Pause
  const one = sessionStrip('nr-5201', LEG.slice(0, 1))
  assert.equal(one.bars.length, 1)
  assert.equal(one.gap, null)
  // Gezeigte Session nicht im Index: kein Bild
  assert.equal(sessionStrip('nr-9999', LEG), null)
})

test('Geschlossenheit: Schema mit zwölf Punkten, Wörter in der Folge der Geschlossenheit', () => {
  const u = uniSchema()
  assert.deepEqual(u.fields.map((f) => f.key), ['unanimous', 'deviations', 'split'])
  assert.equal(u.members, UNI_SCHEMA.cols * UNI_SCHEMA.rows)
  assert.equal(u.W, 70)
  assert.equal(u.H, 22)
  const [all, dev, split] = u.fields
  for (const f of u.fields) {
    assert.equal(f.dots.length, u.members)
    assert.equal(f.yes + f.no, u.members)
    assert.equal(new Set(f.dots.map((d) => `${d.x},${d.y}`)).size, u.members)
    for (const d of f.dots) assert.ok(d.x > 0 && d.x < u.W && d.y > 0 && d.y < u.H)
  }
  assert.equal(all.no, 0)
  // Mit Abweichungen: Position steht (mehr Ja als Nein), einzelne anders
  assert.ok(dev.no > 0 && dev.yes > dev.no)
  // Gespalten: Gleichstand, keine Position (methode.md)
  assert.equal(split.yes, split.no)
  // Gespalten nicht als Flügel oder Lager: die Nein-Punkte verteilen sich über mehr als die Hälfte der Spalten
  const noCols = new Set(split.dots.filter((d) => d.no).map((d) => d.x))
  assert.ok(noCols.size > UNI_SCHEMA.cols / 2)
})

test('Geschlossenheit: Bewegung Feld für Feld, Dauer wie in styles.css', () => {
  const u = uniSchema()
  const ds = u.fields.flatMap((f) => f.dots.map((d) => d.d))
  for (let i = 1; i < ds.length; i++) assert.ok(ds[i] > ds[i - 1])
  assert.ok(u.end < 3, `Ende ${u.end}`)
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  assert.match(css, new RegExp(`\\.nug-uni-v \\{[^}]*animation: nug-uni-flip ${UNI_T.flip}s`))
  assert.match(css, /@keyframes nug-uni-flip \{ from \{ transform: scaleX\(0\); \} \}/)
})

test('Legislatur: Achse über die Amtsdauer, Jahre aus dem Datum, Marke an der jüngsten Session', () => {
  assert.equal(TERM_YEARS, 4)
  const ax = legislatureAxis('2023-12-04', LEG)
  assert.equal(ax.a, Date.UTC(2023, 11, 4))
  assert.equal(ax.b, Date.UTC(2027, 11, 4))
  assert.equal(ax.electionYear, 2023)
  assert.equal(ax.nextElectionYear, 2027)
  assert.equal(ax.boxes.length, LEG.length)
  assert.equal(ax.boxes.filter((b) => b.special).length, 3)
  // Jahreszahlen nur in breiten Stücken: das kurze Stück 2023 ohne Zahl, 2027 bis zur Wahl mit
  assert.deepEqual(ax.years.filter((y) => y.label).map((y) => y.year), [2024, 2025, 2026, 2027])
  assert.deepEqual(ax.years.filter((y) => y.tick != null).map((y) => y.year), [2024, 2025, 2026, 2027])
  for (const y of ax.years) if (y.tick != null) assert.ok(y.tick > 0 && y.tick < 1)
  assert.equal(ax.years.find((y) => y.year === 2024).tick, (Date.UTC(2024, 0, 1) - ax.a) / (ax.b - ax.a))
  // Marke «zuletzt ausgewertet» an der jüngsten Session, gestrichelte Strecke von dort bis zur nächsten Wahl
  assert.equal(ax.latest.session.id, 'nr-5216')
  assert.equal(ax.xEnd, ax.latest.x1)
  assert.ok(ax.xEnd > 0.7 && ax.xEnd < 1)
  for (const b of ax.boxes) assert.ok(b.x0 >= 0 && b.x1 <= ax.xEnd)
})

test('Legislatur: erste Session, neue Legislatur ohne Session, Bewegung unter drei Sekunden', () => {
  const first = legislatureAxis('2023-12-04', LEG.slice(0, 1))
  assert.equal(first.boxes.length, 1)
  assert.equal(first.latest.session.id, 'nr-5201')
  assert.equal(first.boxes[0].x0, 0)
  assert.ok(first.xEnd < 0.02)
  // Ohne ausgewertete Session: keine Marke, ganze Achse gestrichelt (ab 0)
  const none = legislatureAxis('2023-12-04', [])
  assert.equal(none.latest, null)
  assert.equal(none.xEnd, 0)
  assert.deepEqual(none.boxes, [])
  assert.equal(legislatureAxis('kein Datum', LEG), null)
  // Kästchen wachsen, wenn die Achse sie erreicht; Marke danach; gestrichelte Strecke nach der Achse
  const ax = legislatureAxis('2023-12-04', LEG)
  for (let i = 1; i < ax.boxes.length; i++) assert.ok(ax.boxes[i].d > ax.boxes[i - 1].d)
  assert.ok(ax.tLabel > ax.latest.d)
  assert.ok(ax.tOpen >= LEG_T.axis + LEG_T.axisDur)
  assert.ok(ax.tUrn > ax.tOpen)
  for (const a of [ax, first, none]) assert.ok(a.end < 3, `Ende ${a.end}`)
})

test('Legislatur: Keyframes in styles.css statisch, Wisch mit beiden Enden (CSP)', () => {
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  assert.match(css, /@keyframes nug-leg-wipe \{ from \{ clip-path: inset\(0 100% 0 0\); \} to \{ clip-path: inset\(0 0 0 0\); \} \}/)
  assert.match(css, new RegExp(`\\.nug-leg-box \\{ animation: nug-leg-rise ${LEG_T.box}s`))
  assert.match(css, /@keyframes nug-ses-grow \{ from \{ transform: scaleX\(0\); \} \}/)
})

test('Legislatur: Kästchen mindestens 5 px, aber immer 3 px frei bis zum nächsten (320 bis 1280 px)', () => {
  const ax = legislatureAxis('2023-12-04', LEG)
  for (let i = 0; i < ax.boxes.length; i++) {
    const b = ax.boxes[i]
    if (i + 1 < ax.boxes.length) assert.equal(b.gap, ax.boxes[i + 1].x0 - b.x0)
    else assert.equal(b.gap, null)
  }
  // Bühnenbreiten ab 210 px (bei 320 px Fenster misst die Bühne rund 219 px) bis 1000 px
  for (let stage = 210; stage <= 1000; stage += 1) {
    const px = ax.boxes.map((b) => legBoxPx(b, stage))
    for (let i = 0; i + 1 < px.length; i++) {
      const free = px[i + 1].left - (px[i].left + px[i].width)
      assert.ok(free >= LEG_BOX.gap - 1e-9, `${stage} px: ${ax.boxes[i].session.id} nur ${free.toFixed(2)} px vor ${ax.boxes[i + 1].session.id}`)
    }
    for (const [i, p] of px.entries()) {
      assert.ok(p.width >= LEG_BOX.floor)
      // Breite nie unter der echten Dauer, und mindestens 5 px, wo Platz ist
      const real = (ax.boxes[i].x1 - ax.boxes[i].x0) * stage
      assert.ok(p.width >= Math.min(real, LEG_BOX.min, (ax.boxes[i].gap ?? 1) * stage - LEG_BOX.gap) - 1e-9)
    }
  }
  // Sondersession Mai 2025 vor der Sommersession bei schmaler Bühne: schmaler als 5 px statt Überlapp
  const sp = ax.boxes.find((b) => b.session.id === 'nr-5208')
  assert.ok(legBoxPx(sp, 219).width < LEG_BOX.min)
  assert.equal(legBoxPx(sp, 800).width, LEG_BOX.min)
  // Dieselben Werte in styles.css
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  const bw = `--bw: max(${LEG_BOX.floor}px, min(max(${LEG_BOX.min}px, var(--w)), calc(var(--gap, 1000%) - ${LEG_BOX.gap}px)));`
  assert.ok(css.includes(`.nug-leg-box, .nug-leg-pin { ${bw} }`))
  assert.match(css, /\.nug-leg-box \{ left: var\(--x\); width: var\(--bw\);/)
  assert.match(css, /\.nug-leg-pin \{ left: calc\(var\(--x\) \+ var\(--bw\) \/ 2 - 1px\);/)
})

test('Legislatur: abgeschlossen, Achse durchgezogen bis zum Ende, keine Marke, nichts offen', () => {
  const LEG51 = LEG.map((s) => ({ ...s, start: s.start.replace(/^(\d{4})/, (y) => String(Number(y) - 4)), end: s.end.replace(/^(\d{4})/, (y) => String(Number(y) - 4)) }))
  const ax = legislatureAxis('2019-12-02', LEG51, true)
  assert.equal(ax.final, true)
  assert.equal(ax.latest, null)
  assert.equal(ax.xAxis, 1)
  assert.ok(ax.xEnd < 1)
  assert.equal(ax.boxes.length, LEG51.length)
  // Kästchen wachsen, wenn die durchgezogene Achse sie erreicht (Achse bis 1)
  for (let i = 1; i < ax.boxes.length; i++) assert.ok(ax.boxes[i].d > ax.boxes[i - 1].d)
  for (const b of ax.boxes) assert.ok(b.d <= LEG_T.axis + LEG_T.axisDur * ((b.x0 + b.x1) / 2) + 1e-9)
  // Urne der nächsten Wahl, wenn die Achse ankommt; keine gestrichelte Strecke danach
  assert.equal(ax.tUrn, LEG_T.axis + LEG_T.axisDur)
  assert.ok(ax.end < 3)
  // Laufende Legislatur: Achse nur bis zur jüngsten Session, Marke dort
  const open = legislatureAxis('2019-12-02', LEG51)
  assert.equal(open.final, false)
  assert.equal(open.xAxis, open.xEnd)
  assert.equal(open.latest.session.id, 'nr-5216')
  // Abgeschlossen ohne Session: Achse trotzdem durchgezogen, keine Marke
  const none = legislatureAxis('2019-12-02', [], true)
  assert.equal(none.xAxis, 1)
  assert.equal(none.latest, null)
})

test('Legislatur und Session: Schlüssel und Bildbeschreibung nur mit dem, was im Bild steht', () => {
  const src = readFileSync(new URL('../src/viz/Nugget.tsx', import.meta.url), 'utf8')
  // «ordentliche Session» nur mit Kästchen, «noch offen» nur bei laufender Legislatur
  assert.match(src, /ordinary=\{ax\.boxes\.length \? m\.nugget\.session\.ordinary : null\}/)
  assert.match(src, /open=\{ax\.final \? null : t\.open\}/)
  // Vorläufige Session unter «zuletzt ausgewertet» wie auf der Fraktionsseite benannt
  assert.match(src, /m\.group\.sessionLabel\(sessionTitle\(latest\.session, lang, m\), latest\.session\.status === 'provisional'\)/)
})

// --- Differenzen, Schlussabstimmung, Motion oder Postulat (21.12.2026) ------------------------------

test('Differenzen: drei Beratungen je Rat abwechselnd, dann die Einigungskonferenz und beide Räte', () => {
  const t = diffSchema()
  assert.deepEqual(t.boxes.map((b) => b.x), [0, 100, 0, 100, 0, 100])
  // Jeder Weg beginnt, wo der vorige endet; am Schluss führen zwei zu den Haken
  const [trip, fork] = [t.lines.slice(0, 6), t.lines.slice(6)]
  for (let i = 1; i < trip.length; i++) assert.deepEqual([trip[i].x1, trip[i].y1], [trip[i - 1].x2, trip[i - 1].y2])
  assert.deepEqual(fork.map((l) => [l.x2, l.y2]), [[0, t.final], [100, t.final]])
  for (const [i, b] of t.boxes.entries()) if (i) assert.ok(b.d >= trip[i - 1].d + trip[i - 1].dur - 1e-9, 'Kästchen erst bei der Ankunft')
  assert.ok(fork[0].d >= t.pill.d && t.ok >= fork[0].d + fork[0].dur - 1e-9)
  assert.ok(t.end < 3, `Ende ${t.end}`)
  for (const y of [...t.boxes, ...t.labels, t.pill].map((x) => x.y)) assert.ok(y > 0 && y < t.H)
})

test('Schlussabstimmung: zweimal Ja beschlossen, ein Nein nicht, unter drei Sekunden', () => {
  const t = finalSchema()
  assert.deepEqual(t.cases.map((c) => c.key), ['passed', 'failed'])
  for (const c of t.cases) {
    assert.equal(c.key === 'passed', c.marks.every((k) => k.yes), 'beschlossen nur mit zwei Ja')
    assert.ok(c.lines.every((l) => !!l.muted === (c.key === 'failed')))
    assert.ok(c.pill.d >= Math.max(...c.lines.map((l) => l.d + l.dur)) - 1e-9)
  }
  assert.equal(t.cases[1].marks.filter((k) => !k.yes).length, 1)
  assert.ok(t.end < 3, `Ende ${t.end}`)
})

test('Motion oder Postulat: zwei Haken führen zum Auftrag, einer zum Prüfauftrag', () => {
  const t = motionSchema()
  const to = (key) => t.lines.filter((l) => l.x2 === t.pills.find((p) => p.key === key).x)
  assert.equal(to('motion').length, 2)
  assert.equal(to('postulat').length, 1)
  for (const p of t.pills) for (const l of to(p.key)) assert.ok(p.d >= l.d + l.dur - 1e-9)
  assert.ok(t.end < 3, `Ende ${t.end}`)
})

test('Motion oder Postulat: am amtlichen Typ erkannt, nicht am übersetzten Text', () => {
  assert.ok(isMotionOrPostulate({ code: 'MOTION' }) && isMotionOrPostulate({ code: 'POSTULAT' }))
  for (const x of [{ code: 'PARLAMENTARISCHEINIT' }, { code: 'GESCHAEFTDESBUNDESRA' }, { code: 'Motion' }, {}, null, undefined]) assert.ok(!isMotionOrPostulate(x))
})

test('Differenzen nur mit einem Beschluss dieser Klasse aus den Regeln', () => {
  const classes = decisionClasses({ stories: { decision_classes: { adopted: ['a'], difference: ['x'] } } })
  const draft = (...keys) => ({ number: 1, title: null, decisions: keys.map((key) => ({ key, council: 'NR', date: '2026-12-01', name: {} })) })
  assert.ok(hasDifference([draft('a'), draft('a', 'x')], classes))
  assert.ok(!hasDifference([draft('a', null)], classes))
  assert.ok(!hasDifference([draft('x')], null))
  assert.ok(!hasDifference(undefined, classes))
})

test('Sessionen beider Räte: gleiche Session einmal, Sondersession eines Rats bleibt und ist so benannt', () => {
  const sr = LEG.filter((s) => s.sessionType === O).map((s) => ({ ...s, id: s.id.replace('nr-', 'sr-') }))
  const both = mergeSessions(LEG, sr)
  assert.deepEqual(both.map((s) => s.id), LEG.map((s) => s.id.slice(3)))
  for (const s of both) assert.deepEqual(s.councils, s.sessionType === SP ? ['NR'] : ['NR', 'SR'])
  assert.equal(onlyCouncil(both), 'NR')
  // Hat eine Sondersession beide Räte oder gibt es keine, kein Zusatz; ebenso ohne Angabe der Räte
  assert.equal(onlyCouncil(mergeSessions(LEG, LEG.map((s) => ({ ...s, id: s.id.replace('nr-', 'sr-') })))), null)
  assert.equal(onlyCouncil(mergeSessions(sr, sr)), null)
  assert.equal(onlyCouncil(LEG), null)
  // Zeitraum über beide Räte, vorläufig sobald ein Rat vorläufig ist; Reihenfolge der Räte egal
  const [x] = mergeSessions([{ ...LEG[0], status: 'final' }], [{ ...LEG[0], id: 'sr-5201', end: '2023-12-23', status: 'provisional' }])
  assert.deepEqual([x.start, x.end, x.status], ['2023-12-04', '2023-12-23', 'provisional'])
  // Nur ein Index: dessen Sessionen unverändert; Bilder nehmen die vereinte Liste
  assert.deepEqual(mergeSessions(sr, []).map((s) => s.start), sr.map((s) => s.start))
  assert.equal(sessionStrip('5216', both).bars.length, 5)
  assert.equal(legislatureAxis('2023-12-04', both).boxes.length, LEG.length)
})

test('Reise nur bei Geschäften mit einem Erlass, Motion und Postulat mit eigenem Häppchen', () => {
  assert.ok(isWithBill({ code: 'GESCHAEFTDESBUNDESRA' }) && isWithBill({ code: 'PARLAMENTARISCHEINIT' }))
  for (const code of ['MOTION', 'POSTULAT', 'PETITION', 'GESCHAEFTDESPARLAMEN']) assert.equal(isWithBill({ code }), false)
  assert.equal(isWithBill(undefined), false)
  assert.ok(isMotionOrPostulate({ code: 'POSTULAT' }) && !isMotionOrPostulate({ code: 'PETITION' }))
})
