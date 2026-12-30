// Probe der Satzvorlagen der Session-Stories in de, fr, it (Review R15, 15.12.2026): Initiativen amtlich
// «Folge geben» / «keine Folge geben» statt «angenommen/abgelehnt». Die Kataloge laden Inhalte (JSON), darum
// über Vite. Aufruf: npm test.
import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url))
let server
const cat = {}
const full = {}

before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  for (const l of ['de', 'fr', 'it']) {
    full[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default
    cat[l] = full[l].stories
  }
})
after(() => server?.close())

const WORDS = {
  de: { yes: /Folge/, no: /keine Folge/, avoid: /angenommen|abgelehnt|stimmt zu|lehnt ab|Ja\*? zu|Nein\*? zu/ },
  fr: { yes: /donn\S* suite|suite donnée/, no: /ne donne pas suite|n’a pas été donné suite|pas de suite/, avoid: /adopt|rejet|approuv|oui|non à/ },
  it: { yes: /seguito/, no: /non (dà|è stato dato|dato) seguito/, avoid: /accolt|respint|approv|sì|no a/ },
}

test('Initiativen: Folge geben in allen Satzformen und Sprachen', () => {
  for (const [l, w] of Object.entries(WORDS)) {
    const m = cat[l]
    for (const init of ['parlInit', 'cantonInit']) {
      const yes = [
        m.say.official('Nationalrat', 'adopted', false, init),
        m.say.vote('adopted', init, 'Label'),
        m.sessionList.status('yes', 'Nationalrat', null, false, init),
      ]
      const no = [
        m.say.official('Nationalrat', 'rejected', false, init),
        m.say.vote('rejected', init, 'Label'),
        m.sessionList.status('no', 'Nationalrat', null, false, init),
      ]
      for (const s of yes) {
        assert.match(s, w.yes, `${l} ${init}: ${s}`)
        assert.doesNotMatch(s, w.avoid, `${l} ${init}: ${s}`)
      }
      for (const s of no) {
        assert.match(s, w.no, `${l} ${init}: ${s}`)
        assert.doesNotMatch(s, w.avoid, `${l} ${init}: ${s}`)
      }
    }
    // andere Typen unverändert
    assert.doesNotMatch(m.say.official('Nationalrat', 'adopted'), /Folge|suite|seguito/)
    assert.doesNotMatch(m.sessionList.status('yes', 'Nationalrat', null, false), /Folge|suite|seguito/)
  }
})

test('Liste ohne Ja-Bedeutung: Stimmen mit Wort, ohne Doppelpunkt (Review R14)', () => {
  for (const l of ['de', 'fr', 'it']) {
    const m = cat[l]
    const s = `${m.scoreWords.yes(20)} ${m.scoreWords.no(13)}`
    assert.match(s, /^20 \S+ 13 \S+$/)
    assert.doesNotMatch(s, /:/)
  }
})

test('«Wer mit wem»: Gleichstand auf Platz 1 wie im Kopf der Session, Stand ohne Umbruch vor der Uhrzeit (Review R4, R7)', () => {
  const TIED = { de: /, gleichauf mit einem weiteren Muster\.$/, fr: /, à égalité avec un autre schéma\.$/, it: /, a pari merito con un altro schema\.$/ }
  for (const [l, re] of Object.entries(TIED)) {
    const g = cat[l].ig.matters
    const tied = full[l].sessionPage.majTied(1)
    assert.match(g.topLine('A, B', 3, 9, null, tied), re)
    assert.doesNotMatch(g.topLine('A, B', 3, 9, null, null), /,\s*\.$|égalité|gleichauf|pari/)
  }
  assert.match(full.de.status.standTime('15. Dezember', '13:15'), /13:15\u00a0Uhr$/)
  assert.match(full.it.status.standTime('15 dicembre', '13:15'), /ore\u00a013:15$/)
  assert.match(full.de.status.standRelative('today', '13:15'), /13:15\u00a0Uhr$/)
})

// --- Clip-Feed (30.12.2026) -----------------------------------------------------------------------

test('Clips: Ergebniswort nur aus der Klasse, nie «Ja» oder «Nein» als Ergebnis; Initiativen bleiben bei «Folge»', () => {
  const NO_VOTE = { de: /\bJa\b|\bNein\b/, fr: /\boui\b|\bnon\b/i, it: /\bsì\b|\bno\b/i }
  for (const l of ['de', 'fr', 'it']) {
    const c = cat[l].clip
    for (const k of ['adopted', 'rejected', 'agreed', 'difference']) {
      assert.ok(c.result[k].length > 0 && c.resultShort[k].length > 0)
      assert.doesNotMatch(c.result[k], NO_VOTE[l], `${l} ${k}`)
      assert.doesNotMatch(c.resultShort[k], NO_VOTE[l], `${l} ${k}`)
    }
    assert.match(cat[l].signWordInit.yes, new RegExp(WORDS[l].yes.source, 'i'))
    // Schlussentscheide: drei Ergebnisse mit eigenem Wort, Mehrzahl über die Anzahl
    const r = c.finals.result
    assert.equal(new Set([r.adopted(1), r.rejected(1), r.pending(1)]).size, 3)
    assert.match(c.finals.tilesAria(10, 2, 0), /10.*2.*0/)
  }
})

test('Clips: Ja hiess Ablehnung steht nie neben «angenommen»', () => {
  const ADOPT = { de: /angenommen/i, fr: /adopt|accept/i, it: /accolt|approv|adottat/i }
  for (const l of ['de', 'fr', 'it']) {
    const c = cat[l].clip
    for (const s of [c.yesReject, c.yesLabelReject, c.noLabelReject]) assert.doesNotMatch(s, ADOPT[l], `${l}: ${s}`)
  }
})

test('Feed und Einstieg: Zahlen nur als Parameter, Französisch mit schmalem Leerzeichen vor dem Doppelpunkt', () => {
  for (const l of ['de', 'fr', 'it']) {
    const m = cat[l]
    assert.match(m.feed.goTo(3, 7, 'Titel'), /3.*7.*Titel$/)
    assert.match(m.feed.count(3, 7), /^3 \S+ 7$/)
    assert.match(m.entry.length(7, 45), /^7 \S+ · 45 \S+$/)
    assert.match(m.entry.posterName('Name', 7, 45), /^Name.*7.*45/)
    assert.match(m.weekOf(2, 3), /2.*3$/)
    assert.match(m.clip.also.count(14), /^14 /)
    assert.match(m.clip.sittingDays(5), /^5 /)
    // Einzahl und Mehrzahl unterscheiden sich, wo die Sprache es verlangt
    assert.notEqual(m.clip.sittingDays(1).replace('1', ''), m.clip.sittingDays(5).replace('5', ''))
  }
  const fr = cat.fr
  for (const s of [fr.feed.dialog('x'), fr.feed.goTo(1, 2, 'x'), fr.entry.posterName('x', 2, 10), fr.page.title('x'), fr.clip.finals.councilOpen('CN')]) {
    assert.match(s, /\u202f:/, s)
    assert.doesNotMatch(s, /[^\u202f]:/, s)
  }
  assert.match(fr.clip.finals.title, /\u202f\?$/)
  // Deutsch und Italienisch ohne Leerzeichen vor dem Doppelpunkt
  assert.match(cat.de.feed.dialog('x'), /^Clips: x$/)
  assert.match(cat.it.feed.goTo(1, 2, 'x'), /\S: x$/)
})

test('Entfallene Schlüssel des Betrachters sind weg', () => {
  for (const l of ['de', 'fr', 'it']) {
    const m = cat[l]
    for (const k of ['headline', 'goTo', 'step', 'progress', 'play', 'showAll', 'tiles', 'tileOpen', 'inCards', 'signWord', 'sign', 'more', 'half']) assert.equal(k in m, false, `${l}.stories.${k}`)
    assert.equal('record' in m.pattern, false)
    assert.equal('pending' in m.also, false)
  }
})

// --- Ergebnis in Woche und Session (30.12.2026): die Bühne als HTML ---------------------------------

const L = (de, fr = de, it = de) => ({ de, fr, it })
const hall = (voteType = 'overall') => ({
  id: '1',
  start: '2026-12-14T10:00:00',
  businessId: 20260041,
  number: '26.041',
  title: L('T'),
  voteType,
  subject: null,
  draft: null,
  result: { yes: 3, no: 2, abstain: 0, absent: 0, president: 0, outcome: 'accepted', qualifiedMajority: false },
  groups: [
    { group: 'S', yes: 3, no: 0, abstain: 0, absent: 0, position: 'yes' },
    { group: 'V', yes: 0, no: 2, abstain: 0, absent: 0, position: 'no' },
  ],
  seatsWithoutGroup: 0,
  groupSumsMatch: true,
  against: ['V'],
})
const stageCard = (extra = {}) => ({
  type: 'decision',
  scope: 'week',
  council: 'nr',
  businessId: 20260041,
  number: '26.041',
  title: L('Voranschlag 2027 mit integriertem Aufgaben- und Finanzplan', 'Budget 2027 assorti du plan intégré des tâches et des finances', 'Preventivo 2027 con piano integrato dei compiti e delle finanze'),
  draft: { number: 1, title: L('Bundesbeschluss Ia', 'Arrêté fédéral Ia', 'Decreto federale Ia') },
  businessType: { code: 'GESCHAEFTDESBUNDESRA', label: L('Geschäft des Bundesrates') },
  basis: 'official',
  class: 'difference',
  nextStep: 'backToOther',
  yesMeans: 'adopt',
  effort: 10,
  debateDay: 2,
  topicFields: [],
  vote: hall(),
  date: '2026-12-14',
  status: { class: 'agreed', council: 'sr', date: '2026-12-15', nextStep: 'agreed' },
  ...extra,
})
const seats = { total: 5, groups: [{ code: 'S', abbr: L('SP', 'PS', 'PS'), seats: 3 }, { code: 'V', abbr: L('SVP', 'UDC', 'UDC'), seats: 2 }], other: 0 }
const council = (report) => ({ report, status: 'final', sittingDays: ['2026-12-14', '2026-12-18'], displayOrder: ['S', 'V'], minVotes: 20, seats })
const stageStories = (cards, day = false) => ({
  id: 'stories-5216',
  kind: 'stories',
  sessionId: 5216,
  title: L('Wintersession 2026'),
  legislature: 52,
  sessionType: null,
  start: '2026-11-30',
  end: '2026-12-18',
  status: 'final',
  reports: {},
  source: {},
  rulesVersion: '0.20.0',
  rules: { quietBelow: 5, scaleDigits: 2, maxDecisions: 3, maxWeekDecisions: 5, maxSessionDecisions: 5 },
  topicFieldsVersion: null,
  topicFields: [],
  sittingDays: ['2026-12-14', '2026-12-18'],
  councils: { nr: council('nr-5216'), sr: council('sr-5216') },
  stacks: [day ? { id: '2026-12-18', kind: 'day', date: '2026-12-18', cards } : { id: 'week-3', kind: 'week', week: 3, date: '2026-12-18', cards }],
})

// Endbild der Bühne eines Clips als HTML (ohne Bewegung, wie auf der Seite der Folge)
// day: Folge eines Tages (18.12.) statt der Woche; mode: 'page' wie auf der Seite der Folge
async function stage(lang, cards, i = 0, day = false) {
  const { createElement } = await import('react')
  const { renderToStaticMarkup } = await import('react-dom/server')
  const { Clip } = await server.ssrLoadModule('/src/viz/stories/Clip.tsx')
  const { I18nContext } = await server.ssrLoadModule('/src/i18n/index.ts')
  const { clipPlan } = await server.ssrLoadModule('/src/lib/clips.ts')
  const stories = stageStories(cards, day)
  const stack = stories.stacks[0]
  const ctx = { stories, stack, done: true, today: '2026-12-30', index: i, shells: new Map() }
  const clip = createElement(Clip, { card: cards[i], ctx, timing: clipPlan(stack).clips[i], mode: 'page', titleId: 't' })
  return renderToStaticMarkup(createElement(I18nContext.Provider, { value: { lang, m: full[lang] } }, clip))
}
const text = (html) => html.replace(/<svg[\s\S]*?<\/svg>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
const big = (html) => /class="clip-word">([^<]*)</.exec(html)?.[1]

test('Entscheid in der Woche: gross der Stand, die Abstimmung trägt Rat und Tag, kein Widerspruch im Bild', async () => {
  const DIFFERENT = { de: /noch nicht einig/i, fr: /pas encore d’accord/i, it: /non ancora d’accordo/i }
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const c = cat[l].clip
    // Nationalrat am 14.12. «noch nicht einig», Stand am Ende der Woche «Räte einig» (Ständerat am 15.12.)
    const html = await stage(l, [stageCard()])
    assert.equal(big(html), c.result.agreed, l)
    assert.match(html, /data-sign="agreed"/)
    assert.doesNotMatch(text(html), DIFFERENT[l], `${l}: Wort des Tages neben dem Stand`)
    // Kopf nennt den Stand, die Zeile über dem Halbrund Rat und Tag der Abstimmung
    assert.match(html, new RegExp(`class="clip-kick"><span>${c.statusTitle('[^<]*18[^<]*')}</span>`), l)
    assert.match(html, new RegExp(`class="clip-vote-of"[^>]*>${c.voteOf(m.council.NR, '[^<]*14\\.12\\.')}<`), l)
    // Fuss folgt dem Stand
    assert.ok(text(html).includes(c.next.agreed), l)
    // Stand ist der Entscheid des Kandidaten: wie am Tag, Rat und Tag im Kopf, keine Zeile
    const own = await stage(l, [stageCard({ status: { class: 'difference', council: 'nr', date: '2026-12-14', nextStep: 'backToOther' } })])
    assert.equal(big(own), c.result.difference, l)
    assert.match(own, new RegExp(`class="clip-kick"><span>${m.council.NR} · [^<]*14\\.12\\.</span>`), l)
    assert.doesNotMatch(own, /clip-vote-of/)
  }
})

test('Entscheid mit Schlussentscheid: grosses Wort der Schlussentscheide, Kopf ohne Rat, kein nächster Schritt', async () => {
  const vote = { yes: 3, no: 2, outcome: 'accepted', against: ['V'] }
  const fin = (councils, result) => ({ type: 'finals', scope: 'week', items: [{ ...stageCard(), councils, result }], summary: { adopted: 0, rejected: 0, pending: 0, [result]: 1 } })
  const nr = { date: '2026-12-18', basis: 'vote', class: 'rejected', vote: { ...vote, outcome: 'rejected' } }
  const sr = { date: '2026-12-18', basis: 'vote', class: 'adopted', vote }
  // 26.051: Stand «einig» vom 8.12., in der Schlussabstimmung vom Nationalrat abgelehnt
  const card = stageCard({ date: '2026-12-18', basis: 'vote', class: 'rejected', nextStep: null, vote: hall('final'), status: { class: 'agreed', council: 'nr', date: '2026-12-08', nextStep: 'agreed' } })
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const f = cat[l].clip.finals
    const html = await stage(l, [card, fin({ nr, sr }, 'rejected')])
    assert.equal(big(html), f.resultBig.rejected, l)
    assert.match(html, /clip-result final[\s\S]*?data-sign="no"/)
    assert.match(html, /class="clip-kick"><span><\/span>/, `${l}: Kopf ohne Rat und Tag`)
    assert.match(html, new RegExp(`class="clip-vote-of"[^>]*>${cat[l].clip.voteOf(m.council.NR, '[^<]*18\\.12\\.')}<`), l)
    // weder der Stand «einig» noch der Hinweis «amtlicher Beschluss folgt» noch ein nächster Schritt
    assert.ok(!text(html).includes(cat[l].clip.result.agreed) && !text(html).includes(cat[l].headlinePending) && !text(html).includes(cat[l].clip.next.agreed), l)
    assert.match(html, /class="clip-next-line"[^>]*><strong>[^<:]*<\/strong><\/p>/, `${l}: nur «Stand …»`)
    // bei den Räten steht, wer in der Schlussabstimmung annahm und wer ablehnte
    assert.match(html, new RegExp(`st-arc-no[\\s\\S]*?<strong>${m.council.NR}</strong><span>${cat[l].clip.arc.no}<[\\s\\S]*?st-arc-yes[\\s\\S]*?<strong>${m.council.SR}</strong><span>${cat[l].clip.arc.yes}<`), l)
    // offen: der Rat ohne Schlussabstimmung wird genannt
    const open = await stage(l, [card, fin({ nr: { ...nr, class: 'adopted' } }, 'pending')])
    assert.equal(big(open), f.resultBig.pending, l)
    assert.match(open, /data-sign="pending"/)
    assert.ok(text(open).includes(f.openIn(m.council.SR)), l)
    // Grossformen: drei Wörter, Anfang gross, gleicher Wortlaut wie in den Listen
    assert.equal(new Set(Object.values(f.resultBig)).size, 3)
    for (const k of ['adopted', 'rejected', 'pending']) assert.equal(f.resultBig[k].toLowerCase(), f.result[k](1).toLowerCase(), `${l} ${k}`)
    // Zeile eines Rats ohne bestimmbare Klasse: nur die Stimmen mit Wort, kein Ergebnis
    const rows = text(await stage(l, [card, fin({ nr: { ...nr, class: null }, sr }, 'pending')], 1))
    assert.ok(rows.includes(`${cat[l].councilShort.NR} ${cat[l].scoreWords.yes(3)} · ${cat[l].scoreWords.no(2)}`), `${l}: ${rows}`)
  }
})

test('Entscheid ohne Abstimmungsobjekt in der Woche: Ergebnis, Vorlage, Rat und Tag, beide Räte mit Stand', async () => {
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const c = cat[l].clip
    const html = await stage(l, [stageCard({ vote: null, yesMeans: null, effort: 1, date: '2026-12-16', status: { class: 'agreed', council: 'sr', date: '2026-12-16', nextStep: 'agreed' } })])
    assert.match(html, /clip-k-decision-novote/)
    assert.equal(big(html), c.result.agreed, l)
    const t = text(html)
    // Vorlage, Rat und Tag der Abstimmungen (ohne das Wort «Abstimmung im»), Anzahl, Satz zum Stand
    for (const part of [cat[l].ig.draft, `${m.council.NR} · `, c.effort(1), c.statusTitle(''), c.next.agreed]) assert.ok(t.includes(part), `${l}: ${part}`)
    assert.doesNotMatch(html, new RegExp(c.voteOf(m.council.NR, '')))
    // zwei kleine Halbrunde, beide mit Zustand und Wort
    assert.equal(html.match(/class="st-arc st-arc-done"/g)?.length, 2, l)
    assert.equal(t.split(c.arc.done).length - 1, 2, l)
  }
})

test('Kurztitel eines Entscheid-Clips: am Tag mit dem Rat, in Woche und Session nur die Vorlage', async () => {
  const { clipTitle } = await server.ssrLoadModule('/src/viz/stories/helpers.ts')
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const week = clipTitle(stageCard(), { done: true }, l, m)
    const day = clipTitle(stageCard({ scope: 'day' }), { done: true }, l, m)
    assert.ok(!week.includes(m.council.NR) && day.startsWith(m.council.NR), `${l}: ${week} / ${day}`)
    assert.ok(day.endsWith(week))
  }
})

test('Neue Texte: Rat und Tag als Parameter, ein Wort zur Zahl der Entscheide', () => {
  for (const l of ['de', 'fr', 'it']) {
    const c = cat[l].clip
    assert.match(c.voteOf('RAT', 'TAG'), /\S.* RAT · TAG$/)
    assert.match(c.finals.openIn('RAT'), /RAT.*\.$/)
    // «Entscheide», nicht «Entscheide mit Abstimmung»: nicht jede Zeile trägt eine eigene Abstimmung (Review R8)
    assert.notEqual(c.decided(1), c.decided(2))
    assert.doesNotMatch(c.decided(2), /\s/, `${l}: ${c.decided(2)}`)
    assert.equal('decidedShort' in c, false)
    for (const s of [c.voteOf('RAT', 'TAG'), c.finals.openIn('RAT'), ...Object.values(c.finals.resultBig)]) assert.doesNotMatch(s, /\d|[:;?!]/, `${l}: ${s}`)
  }
})

// --- Befunde des Reviews vom 30.12.2026 ---------------------------------------------------------------

const ADOPTED = { de: /angenommen/i, fr: /adopté(?!e)|accepté/i, it: /accolt|approvat/i }
const DECREE = { de: /Empfehlung/, fr: /Recommandation/, it: /Raccomandazione/ }
const initiative = (extra = {}) =>
  stageCard({
    businessId: 20260067,
    number: '26.067',
    council: 'sr',
    title: L('Asylmissbrauch stoppen! (Grenzschutzinitiative). Volksinitiative', 'Stop aux abus en matière d’asile\u202f! (Initiative pour la protection des frontières). Initiative populaire', 'Stop agli abusi in materia d’asilo! (Iniziativa per la protezione delle frontiere). Iniziativa popolare'),
    draft: { number: 1, title: L('Bundesbeschluss über die Volksinitiative', 'Arrêté fédéral concernant l’initiative populaire', 'Decreto federale concernente l’iniziativa popolare') },
    class: 'adopted',
    nextStep: 'otherCouncil',
    status: { class: 'adopted', council: 'sr', date: '2026-12-14', nextStep: 'otherCouncil' },
    initiativeDecree: true,
    ...extra,
  })

test('Volksinitiative: «Empfehlung beschlossen», Zeile und Satz zur Empfehlung, nie «angenommen» im Bild (Review R4)', async () => {
  const vote = { yes: 3, no: 2, outcome: 'accepted', against: ['V'] }
  const both = { nr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote }, sr: { date: '2026-12-18', basis: 'vote', class: 'adopted', vote } }
  const fin = (item, result) => ({ type: 'finals', scope: 'week', items: [{ ...item, councils: both, result }], summary: { adopted: 0, rejected: 0, pending: 0, [result]: 1 } })
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const d = cat[l].clip.decree
    // sichtbarer Text der Bühne ohne die Angaben zur Abstimmung (dort heisst das Ergebnis der Abstimmung weiter «angenommen»)
    const seen = (html) => text(html.replace(/<(p|span) class="visually-hidden">[\s\S]*?<\/\1>/g, ' '))
    // Entscheid des Rats: «Empfehlung beschlossen», Zeile statt «Vorlage: …», Satz unter dem Kopf
    const card = initiative()
    const html = await stage(l, [card])
    assert.equal(big(html), d.result.adopted, l)
    assert.match(html, /clip-result decree/)
    assert.ok(seen(html).includes(d.label) && seen(html).includes(d.note), l)
    assert.ok(!seen(html).includes(text(`${cat[l].ig.draft}${m.punct.colon}`)), `${l}: keine Zeile «Vorlage»`)
    assert.doesNotMatch(seen(html), ADOPTED[l], `${l}: ${seen(html)}`)
    assert.ok(!text(html).includes(cat[l].say.official(m.council.SR, 'adopted')), `${l}: kein «stimmt zu» für Vorleser`)
    // abgelehnt, und Schlussentscheid der Folge (angenommen und abgelehnt)
    assert.equal(big(await stage(l, [initiative({ class: 'rejected', nextStep: null, status: { class: 'rejected', council: 'sr', date: '2026-12-14', nextStep: null } })])), d.result.rejected, l)
    const closed = await stage(l, [card, fin(card, 'adopted')])
    assert.equal(big(closed), d.resultFinal.adopted, l)
    assert.doesNotMatch(seen(closed), ADOPTED[l], `${l}: ${seen(closed)}`)
    assert.equal(big(await stage(l, [card, fin(card, 'rejected')])), d.resultFinal.rejected, l)
    // «Räte einig», «noch nicht einig», «noch offen»: die gewöhnlichen Wörter, Zeile und Satz bleiben
    const agreed = await stage(l, [initiative({ status: { class: 'agreed', council: 'nr', date: '2026-12-16', nextStep: 'agreed' } })])
    assert.equal(big(agreed), cat[l].clip.result.agreed, l)
    assert.ok(seen(agreed).includes(d.label) && seen(agreed).includes(d.note), l)
    assert.equal(big(await stage(l, [card, fin(card, 'pending')])), cat[l].clip.finals.resultBig.pending, l)
    // Listen: eigene Kurzform sichtbar in der Zeile, Zeile zur Empfehlung statt «Vorlage: …»; ohne das Feld wie bisher
    const { vote: _v, effort: _e, debateDay: _d, topicFields: _t, nextStep: _n, type: _y, scope: _s, ...row } = card
    const also = (items) => ({ type: 'alsoDecided', scope: 'week', items })
    const list = await stage(l, [stageCard(), also([{ ...row, vote }])], 1)
    assert.match(list, new RegExp(`class="clip-row-word"[^>]*>${d.result.adopted}<`), l)
    assert.ok(seen(list).includes(d.label), l)
    const rowText = seen(/<li class="clip-row"[\s\S]*?<\/li>/.exec(list)[0])
    assert.doesNotMatch(rowText, ADOPTED[l], `${l}: ${rowText}`)
    const old = await stage(l, [stageCard(), also([{ ...row, vote, initiativeDecree: undefined }])], 1)
    assert.doesNotMatch(old, /clip-row-word/)
    assert.ok(text(old).includes(text(`${cat[l].clip.resultShort.adopted}${m.punct.colon}`)), l)
    // Schlussentscheide: «Empfehlung endgültig beschlossen» in der Zeile
    const finals = await stage(l, [card, fin(card, 'adopted')], 1)
    assert.match(finals, new RegExp(`class="clip-row-word"[^>]*>${d.resultFinal.adopted}<`), l)
    // Wortlaut: immer mit «Empfehlung», nie ein Ja oder Nein zur Initiative, keine festen Zahlen
    for (const s of [...Object.values(d.result), ...Object.values(d.resultFinal), d.label, d.other('x')]) {
      assert.match(s, DECREE[l], `${l}: ${s}`)
      assert.doesNotMatch(s, /\d/, `${l}: ${s}`)
    }
    assert.doesNotMatch([...Object.values(d.result), ...Object.values(d.resultFinal), d.label, d.note].join(' '), ADOPTED[l], l)
  }
  assert.match(cat.fr.clip.decree.note, /recommandation de vote/)
  assert.match(cat.it.clip.decree.note, /raccomandazione di voto/)
  assert.match(cat.fr.clip.decree.other('x'), /\u202f: x$/)
})

test('Vorlage zu einer parlamentarischen Initiative: «Angenommen» statt «Folge gegeben», die Initiative selbst bleibt (Review R5)', async () => {
  const pi = { code: 'PARLAMENTARISCHEINIT', label: L('Parlamentarische Initiative') }
  const own = { status: { class: 'adopted', council: 'nr', date: '2026-12-14', nextStep: 'otherCouncil' }, class: 'adopted', nextStep: 'otherCouncil' }
  for (const l of ['de', 'fr', 'it']) {
    // 22.405 Entwurf 1: Vorlage der Kommission
    assert.equal(big(await stage(l, [stageCard({ ...own, businessType: pi })])), cat[l].clip.result.adopted, l)
    // Entwurf 0: die Initiative selbst
    assert.equal(big(await stage(l, [stageCard({ ...own, businessType: pi, draft: { number: 0, title: null } })])), cat[l].signWordInit.yes, l)
  }
})

test('Tag der Schlussabstimmung: beide Räte tragen den Schlussentscheid, je mit «Abstimmung im ‹Rat›» (Review R7)', async () => {
  const vote = { yes: 3, no: 2, outcome: 'accepted', against: ['V'] }
  const nr = { date: '2026-12-18', basis: 'vote', class: 'rejected', vote: { ...vote, outcome: 'rejected' } }
  const sr = { date: '2026-12-18', basis: 'vote', class: 'adopted', vote }
  const day = (council, cls) => stageCard({ scope: 'day', council, basis: 'vote', class: cls, nextStep: null, vote: hall('final'), date: undefined, status: undefined })
  const cards = [
    { type: 'overview', scope: 'day', sittingDay: 12, week: 3, weeks: 3, councils: { nr: { sitting: true }, sr: { sitting: true } }, headlines: ['nr', 'sr'].map((council) => ({ council, businessId: 20260041, draft: 1, class: council === 'nr' ? 'rejected' : 'adopted' })) },
    day('nr', 'rejected'),
    day('sr', 'adopted'),
    { type: 'finals', scope: 'day', items: [{ ...stageCard(), councils: { nr, sr }, result: 'rejected' }], summary: { adopted: 0, rejected: 1, pending: 0 } },
  ]
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const c = cat[l].clip
    for (const [i, name] of [[1, m.council.NR], [2, m.council.SR]]) {
      const html = await stage(l, cards, i, true)
      // nie «Angenommen … amtlicher Beschluss folgt» am Tag der Schlussabstimmung
      assert.equal(big(html), c.finals.resultBig.rejected, `${l} ${name}`)
      assert.ok(!text(html).includes(cat[l].headlinePending), `${l} ${name}`)
      assert.match(html, new RegExp(`class="clip-vote-of"[^>]*>${c.voteOf(name, '[^<]*18\\.12\\.')}<`), `${l} ${name}`)
      assert.ok(text(html).includes(c.statusTitle('')) && text(html).includes(`${m.council.NR} ${c.arc.no}`) && text(html).includes(`${m.council.SR} ${c.arc.yes}`), `${l} ${name}`)
      assert.ok(!text(html).includes(c.nextTitle), `${l} ${name}`)
    }
    // Auftakt: der Schlussentscheid steht einmal, ohne Rat und ohne Stern
    const first = await stage(l, cards, 0, true)
    assert.equal(first.match(/class="clip-head( long)?"/g)?.length, 1, l)
    assert.match(first, new RegExp(`class="clip-head-small">${c.finals.resultBig.rejected}<`), l)
    assert.doesNotMatch(first, /clip-note/)
    // «Endgültig beschlossen?» am Tag: Kopf mit dem Tag
    assert.match(await stage(l, cards, 3, true), /class="clip-kick"><span>[^<]*18\.12\.<\/span>/, l)
  }
})

test('Kleine Befunde: Wortlaut der Listen, Quelle, Titel der Seite, Rückweg, Einstieg (Review R3, R8, R12 bis R17)', async () => {
  const { stackPageTitle, PAGE_TITLE_MAX } = await server.ssrLoadModule('/src/viz/stories/helpers.ts')
  const names = { de: ['Wintersession 2026', 'Sondersession Mai 2026'], fr: ['Session d’hiver 2026', 'Session spéciale mai 2026'], it: ['Sessione invernale 2026', 'Sessione speciale maggio 2026'] }
  for (const l of ['de', 'fr', 'it']) {
    const m = full[l]
    const s = cat[l]
    // R8: der Satz nennt Tag oder Zeitraum, ohne feste Zahl; «mit Abstimmung» stimmte nicht für jede Zeile
    assert.notEqual(s.clip.also.complete(true), s.clip.also.complete(false))
    for (const t of [s.clip.also.complete(true), s.clip.also.complete(false), s.clip.also.swipe, s.clip.countedNote]) assert.doesNotMatch(t, /\d/, `${l}: ${t}`)
    // R3: das Bild ist ein Halbrund mit Sitzen
    assert.doesNotMatch(s.groupsOnly(23, 18), /Säulen|Colonnes|Colonne/, l)
    assert.match(s.groupsOnly(23, 18), /23.*18/)
    // R12: Trennpunkt am Wort davor; R17: «Daten vom», nicht «Stand»
    assert.match(s.ig.source('TAG'), /\S\u00a0· \S.* TAG$/, `${l}: ${s.ig.source('TAG')}`)
    assert.ok(!s.ig.source('TAG').includes(m.status.stand('TAG')), l)
    // R16: Rückweg vom Geschäft heisst nach den Clips
    assert.doesNotMatch(s.back, /story/i, l)
    // R14: Untertitel des Einstiegs nur aus vorhandenen Folgen
    assert.match(s.entry.sub('X'), /^X \S/)
    assert.equal(new Set(Object.values(s.entry.subPart)).size, 3)
    // R13: Titel der Seite höchstens PAGE_TITLE_MAX Zeichen, Folge zuerst, Marke nur wenn Platz
    for (const name of names[l]) {
      const stories = stageStories([stageCard()])
      stories.title = L(name)
      for (const stack of [{ id: '2026-12-18', kind: 'day', date: '2026-12-18', cards: [] }, { id: 'week-3', kind: 'week', week: 3, date: '2026-12-18', cards: [] }, { id: 'sofar', kind: 'sofar', date: '2026-12-18', cards: [] }]) {
        for (const done of [true, false]) {
          const title = stackPageTitle(stories, stack, done, l, m)
          assert.ok([...title].length <= PAGE_TITLE_MAX, `${l}: ${title} (${[...title].length})`)
          assert.ok(title.startsWith(s.page.tab('')) && title.includes(name), `${l}: ${title}`)
        }
      }
    }
    assert.ok(stackPageTitle(stageStories([stageCard()]), { id: '2026-12-18', kind: 'day', date: '2026-12-18', cards: [] }, true, l, m).endsWith(` · ${m.brand}`), l)
  }
  // Französisch: schmales geschütztes Leerzeichen vor dem Doppelpunkt
  for (const t of [cat.fr.groupsOnly(23, 18), cat.fr.ig.source('x'), cat.fr.clip.countedNote, cat.fr.clip.also.swipe, cat.fr.page.tab('x')]) {
    assert.match(t, /\u202f:/, t)
    assert.doesNotMatch(t, /[^\u202f]:/, t)
  }
  // Italienisch: «dell’8 dicembre», «del 18 dicembre»
  assert.match(cat.it.ig.source('8 dicembre 2026'), /dati dell’8 dicembre 2026$/)
  assert.match(cat.it.ig.source('18 dicembre 2026'), /dati del 18 dicembre 2026$/)
})
