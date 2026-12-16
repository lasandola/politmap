// Probe für src/lib/voteFilter.ts: Filter, mit denen eine gezählte Zahl auf ihre Abstimmungen führt.
// Zuerst erfundene Zahlen, dann mit den lokalen Exporten (falls vorhanden): Jede verlinkte Zahl ist
// gleich der Länge der Liste, die der Link zeigt. Aufruf: npm test.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { test } from 'node:test'
import { businessList } from '../src/lib/businessList.ts'
import { councilMajority } from '../src/lib/sessionView.ts'
import { filterSearch, hasVoteFilter, knownGroups, majorityOf, matchesVoteFilter, parseVoteFilter, sessionCount, unanimousIn } from '../src/lib/voteFilter.ts'

const g = (group, yes, no, abstain, inMajority) => ({ group, yes, no, abstain, absent: 0, position: yes >= no ? 'yes' : 'no', agreementIndex: null, inMajority })
const vote = (id, groups, extra = {}) => ({ id, businessId: 1, filtered: false, groups, ...extra })

test('Adresse lesen und schreiben', () => {
  assert.equal(filterSearch({ majority: ['S', 'G', 'M-E'] }), '?mehrheit=g.m-e.s')
  assert.equal(filterSearch({ business: 20260023, counted: true }), '?geschaeft=20260023&gezaehlt=1')
  assert.equal(filterSearch({ unanimous: 'M-E' }), '?geschlossen=m-e')
  assert.equal(filterSearch({}), '')
  const f = parseVoteFilter('?mehrheit=s.g.m-e&gezaehlt=1&geschaeft=12&geschlossen=V')
  assert.deepEqual(f, { majority: ['g', 'm-e', 's'], business: 12, counted: true, unanimous: 'v', cross: false })
  assert.equal(filterSearch({ cross: true }), '?lager=uebergreifend')
  assert.equal(parseVoteFilter('?lager=uebergreifend').cross, true)
  assert.equal(parseVoteFilter('?lager=ja').cross, false)
  assert.equal(hasVoteFilter(parseVoteFilter('?q=armee')), false)
  // Ungültige Werte gelten als kein Filter
  assert.deepEqual(parseVoteFilter('?geschaeft=abc&gezaehlt=ja&mehrheit=..'), { majority: null, business: null, counted: false, unanimous: null, cross: false })
})

test('Unbekannte Fraktionen: Mehrheit passt auf nichts, geschlossen entfällt', () => {
  const codes = ['S', 'G', 'V', 'M-E']
  const a = knownGroups(parseVoteFilter('?mehrheit=g.xx'), codes)
  assert.equal(a.majority, null)
  assert.equal(a.unknown, true)
  assert.equal(hasVoteFilter(a), true)
  assert.equal(matchesVoteFilter({ groups: [g('G', 1, 0, 0, true)], filtered: false, businessId: 1 }, a), false)
  assert.equal(sessionCount(a, { counted: 5 }), 0)
  const b = knownGroups(parseVoteFilter('?geschlossen=zz'), codes)
  assert.equal(b.unanimous, null)
  assert.equal(hasVoteFilter(b), false)
  const c = knownGroups(parseVoteFilter('?mehrheit=g.m-e&geschlossen=v'), codes)
  assert.deepEqual(c.majority, ['g', 'm-e'])
  assert.equal(c.unanimous, 'v')
  assert.equal(c.unknown, undefined)
})

test('Mehrheit, gezählt, geschlossen', () => {
  const a = vote('1', [g('S', 40, 0, 0, true), g('G', 20, 1, 0, true), g('V', 0, 60, 2, false)])
  const b = vote('2', [g('S', 40, 0, 0, true), g('G', 20, 1, 0, null), g('V', 0, 60, 0, false)])
  const c = vote('3', [g('S', 40, 0, 0, true), g('G', 21, 0, 0, true), g('V', 0, 60, 0, false)], { filtered: true })
  assert.deepEqual(majorityOf(a), ['g', 's'])
  assert.deepEqual(majorityOf(b), ['s']) // Fraktion ohne Seite (null) gehört nicht zur Mehrheit
  const maj = parseVoteFilter(filterSearch({ majority: ['G', 'S'] }))
  assert.deepEqual([a, b, c].filter((v) => matchesVoteFilter(v, maj)).map((v) => v.id), ['1']) // nicht gezählt fällt weg
  assert.equal(unanimousIn(a, 'V'), false)
  assert.equal(unanimousIn(b, 'v'), true)
  assert.equal(unanimousIn(a, 'GL'), false) // Fraktion ohne Eintrag
  const un = parseVoteFilter('?geschlossen=s')
  assert.deepEqual([a, b, c].filter((v) => matchesVoteFilter(v, un)).map((v) => v.id), ['1', '2'])
  assert.deepEqual([a, b, c].filter((v) => matchesVoteFilter(v, parseVoteFilter('?gezaehlt=1'))).map((v) => v.id), ['1', '2'])
})

test('Anzahl je Session ohne Bericht nur für einen einzelnen Filter', () => {
  const x = { counted: 30, unity: [{ group: 'S', unanimous: 12 }], legPatterns: [{ majority: ['S', 'G'], count: 7 }] }
  assert.equal(sessionCount(parseVoteFilter('?gezaehlt=1'), x), 30)
  assert.equal(sessionCount(parseVoteFilter('?geschlossen=s'), x), 12)
  assert.equal(sessionCount(parseVoteFilter('?mehrheit=g.s'), x), 7)
  assert.equal(sessionCount(parseVoteFilter('?mehrheit=g'), x), null) // kein Muster der Legislatur
  assert.equal(sessionCount(parseVoteFilter('?mehrheit=g.s&gezaehlt=1'), x), null)
  assert.equal(sessionCount(parseVoteFilter('?geschaeft=12'), { ...x, business: 4 }), 4)
  assert.equal(sessionCount(parseVoteFilter('?geschaeft=12'), x), null) // Suchindex fehlt noch
  assert.equal(sessionCount(parseVoteFilter('?lager=uebergreifend'), { ...x, cross: 9 }), 9)
})

// --- Echte Exporte: verlinkte Zahl gleich Länge der gefilterten Liste ----------------------------------
const dir = new URL('../public/data/sessions/', import.meta.url)
const has = existsSync(new URL('index-nr.json', dir))
const read = (f) => JSON.parse(readFileSync(new URL(f, dir), 'utf-8'))
const reportIds = has ? readdirSync(dir).filter((f) => /^(nr|sr)-\d{4}\.json$/.test(f)).map((f) => f.slice(0, -5)).sort() : []
const count = (report, search) => report.votes.filter((v) => matchesVoteFilter(v, parseVoteFilter(search))).length
const skip = !has && 'keine lokalen Exporte'

test('Echte Sessionen: Muster, gezählte, Geschäft mit den meisten Abstimmungen, Geschlossenheit', { skip }, () => {
  assert.ok(reportIds.length > 0)
  for (const id of reportIds) {
    const r = read(`${id}.json`)
    assert.equal(count(r, '?gezaehlt=1'), r.totals.counted, `${id} gezählt`)
    for (const it of r.patterns?.items ?? []) {
      // ?muster=k der Liste (Stelle im Export) und ?mehrheit= aus den Fraktionen zeigen dieselbe Anzahl
      const byIndex = r.votes.filter((v) => !v.filtered && v.pattern === it.index).length
      assert.equal(byIndex, it.count, `${id} Muster ${it.index + 1}`)
      assert.equal(count(r, filterSearch({ majority: it.majority })), it.count, `${id} Mehrheit ${it.majority}`)
    }
    const tb = r.topBusiness
    if (tb && !tb.tiedWith.length) assert.equal(count(r, filterSearch({ business: tb.businessId, counted: true })), tb.counted, `${id} Geschäft`)
    for (const u of r.unity) assert.equal(count(r, filterSearch({ unanimous: u.group })), u.unanimous, `${id} geschlossen ${u.group}`)
    // Ratsseite «folgen den Mustern» (?muster=alle) und «die übrigen …» (?muster=rest&gezaehlt=1)
    if (r.patterns?.coverage) {
      const inPattern = r.votes.filter((v) => !v.filtered && v.pattern != null).length
      assert.equal(inPattern, r.patterns.coverage.count, `${id} Abdeckung`)
      const rest = r.votes.filter((v) => !v.filtered && v.pattern == null).length
      assert.equal(rest, r.patterns.other.count, `${id} übrige`)
    }
    const cross = r.coalitionTypes?.find((c) => c.type === 'cross_camp')
    if (cross) assert.equal(count(r, filterSearch({ cross: true })), cross.count, `${id} lagerübergreifend`)
  }
})

test('Echte Exporte: Geschäft je Session aus dem Suchindex gleich der Liste', { skip: (!has || !existsSync(new URL('search-de.json', dir))) && 'kein Suchindex' }, () => {
  const index = read('search-de.json')
  for (const id of reportIds) {
    const r = read(`${id}.json`)
    const counts = new Map()
    for (const v of r.votes) if (v.businessId != null) counts.set(v.businessId, (counts.get(v.businessId) ?? 0) + 1)
    for (const row of index.businesses) {
      if (!(id in row[5])) continue
      assert.equal(sessionCount(parseVoteFilter(`?geschaeft=${row[0]}`), { counted: 0, business: row[5][id] }), counts.get(row[0]) ?? 0, `${id} Geschäft ${row[0]}`)
    }
  }
})

test('Echte Legislatur: Anzahl je Session aus Index und Kopf gleich der Liste, Summe gleich der Legislatur', { skip }, () => {
  for (const c of ['nr', 'sr']) {
    const index = read(`index-${c}.json`)
    for (const leg of index.legislatures) {
      if (!leg.patterns || !leg.perSession) continue
      const own = reportIds.filter((id) => id.startsWith(`${c}-`) && leg.sessions.some((s) => s.id === id))
      const sums = leg.patterns.items.map(() => 0)
      let counted = 0
      let cross = 0
      const unity = new Map()
      for (const id of own) {
        const r = read(`${id}.json`)
        const point = leg.perSession.find((p) => p.sessionId === id)
        const legPatterns = leg.patterns.items.map((it, j) => ({ majority: it.majority, count: point ? (point.patterns[j]?.count ?? 0) : null }))
        const x = { counted: r.totals.counted, unity: r.unity, legPatterns }
        leg.patterns.items.forEach((it, j) => {
          const search = filterSearch({ majority: it.majority })
          const n = count(r, search)
          assert.equal(sessionCount(parseVoteFilter(search), x), n, `${id} Muster der Legislatur ${j + 1}`)
          sums[j] += n
        })
        assert.equal(sessionCount(parseVoteFilter('?gezaehlt=1'), x), count(r, '?gezaehlt=1'))
        if (point) assert.equal(sessionCount(parseVoteFilter('?lager=uebergreifend'), { ...x, cross: point.crossCamp.count }), count(r, '?lager=uebergreifend'), `${id} lagerübergreifend`)
        counted += r.totals.counted
        cross += count(r, '?lager=uebergreifend')
        for (const u of r.unity) {
          assert.equal(sessionCount(parseVoteFilter(filterSearch({ unanimous: u.group })), x), count(r, filterSearch({ unanimous: u.group })))
          unity.set(u.group, (unity.get(u.group) ?? 0) + u.unanimous)
        }
      }
      if (own.length !== leg.sessions.length) continue // nicht alle Berichte lokal
      assert.deepEqual(sums, leg.patterns.items.map((it) => it.count), `${c}-leg${leg.number} Muster`)
      assert.equal(counted, leg.counted, `${c}-leg${leg.number} gezählt`)
      // Startseite «n gezählte Abstimmungen seit …» (Seite der Mehrheit) führt auf ?gezaehlt=1 der Legislatur
      if (leg.majoritySide) assert.equal(leg.majoritySide.counted, leg.counted, `${c}-leg${leg.number} Seite der Mehrheit gezählt`)
      const head = existsSync(new URL(`${leg.id}.head.json`, dir)) ? read(`${leg.id}.head.json`) : null
      for (const u of head?.unity ?? []) assert.equal(unity.get(u.group) ?? 0, u.unanimous, `${leg.id} geschlossen ${u.group}`)
      // Legislatur eines Rats: «n von N» lagerübergreifend führt auf ?lager=uebergreifend der Legislaturliste
      const headCross = head?.coalitionTypes?.find((x) => x.type === 'cross_camp')
      if (headCross) assert.equal(cross, headCross.count, `${leg.id} lagerübergreifend`)
    }
  }
})

test('Echte Session beider Räte: häufigste Mehrheit, Geschäfte, Themen', { skip }, () => {
  const files = readdirSync(dir).filter((f) => /^session-\d{4}\.json$/.test(f))
  assert.ok(files.length > 0)
  for (const f of files) {
    const s = read(f)
    const reps = []
    for (const c of ['nr', 'sr']) {
      const id = s.reports[c]
      if (!id || !reportIds.includes(id)) continue
      const r = read(`${id}.json`)
      reps.push({ council: c, report: r })
      const maj = councilMajority(s.councils[c])
      if (maj && !maj.tied) assert.equal(count(r, filterSearch({ majority: maj.majority })), maj.count, `${f} ${c} häufigste Mehrheit`)
    }
    if (reps.length !== Object.keys(s.reports).length) continue
    const list = businessList(reps)
    assert.equal(list.length, s.businesses.total, `${f} Geschäfte`)
    for (const c of ['nr', 'sr']) if (s.councils[c]) assert.equal(list.filter((x) => x.councils.some((y) => y.council === c)).length, s.councils[c].businesses, `${f} Geschäfte ${c}`)
    // ?thema= der Geschäftsliste zeigt so viele Karten, wie der Aufklapper nennt
    for (const t of s.topicFields) assert.equal(list.filter((x) => t.items.includes(x.businessId)).length, t.businesses, `${f} Thema ${t.id}`)
  }
  // Geschäfte der Legislatur: Anzahl je Session gleich der Liste dieser Session
  const legs = readdirSync(dir).filter((x) => /^legislature-\d+\.json$/.test(x))
  for (const f of legs) {
    for (const s of read(f).sessions) {
      const ids = s.councils.map((c) => `${c}-${s.sessionId}`)
      if (!ids.every((id) => reportIds.includes(id))) continue
      const list = businessList(ids.map((id) => ({ council: id.slice(0, 2), report: read(`${id}.json`) })))
      assert.equal(list.length, s.businesses, `${f} Session ${s.sessionId}`)
    }
  }
})
