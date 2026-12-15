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

before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  for (const l of ['de', 'fr', 'it']) cat[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default.stories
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
        m.headline('NR', 'yes', 'X', false, '', init),
        m.say.official('Nationalrat', 'adopted', 'Ständerat', false, init),
        m.say.vote('adopted', init, 'Label'),
        m.sessionList.status('yes', 'Nationalrat', null, false, init),
      ]
      const no = [
        m.headline('NR', 'no', 'X', false, '', init),
        m.say.official('Nationalrat', 'rejected', 'Ständerat', false, init),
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
    assert.doesNotMatch(m.say.official('Nationalrat', 'adopted', 'Ständerat'), /Folge|suite|seguito/)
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
