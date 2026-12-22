import { createHash } from 'node:crypto'
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import { type Plugin, defineConfig } from 'vite'

// Editor für die redaktionellen Texte (docs/inhalte.md). Eigener Einstieg editor.html, eigener
// Build nach dist-editor/; die Website (vite.config.ts) bleibt davon unberührt.
//   npm run editor        lokal: http://localhost:5174/de/ , Speichern schreibt nach src/content/seiten/
//                         KI-Texte: http://localhost:5174/de/ki-texte/ (Daten siehe kiTexteFile)
//                         Status: http://localhost:5174/de/status/ (erfundene Testdaten, auf heute verschoben)
//   npm run build:editor  für den Zugang auf dem Hosting (deploy/redaktion/)
// Modus «editor»: content/index.ts liest die Texte live und markiert sie (nur hier).

const seiten = join(import.meta.dirname, 'src', 'content', 'seiten')

// Daten der Ansicht KI-Texte (Format wie `monitor texts dashboard`): Datei aus der Umgebung
// KI_TEXTE, sonst web/.ki-texte.json (nicht im Git), sonst die erfundenen Testdaten.
function kiTexteFile(): string {
  const env = process.env.KI_TEXTE
  if (env) return resolve(env)
  const local = join(import.meta.dirname, '.ki-texte.json')
  return existsSync(local) ? local : join(import.meta.dirname, 'scripts', 'fixtures', 'ki-texte.json')
}

// Ist diese Datei nur die Übersicht (`--details`), liegen Sätze und Befunde in ki-texte/<session>.json
// im Ordner sourcesDir.
// Amtlicher Text pro Session (Format wie `monitor texts dashboard --sources`): Ordner aus der
// Umgebung QUELLEN, sonst web/.quellen/ (nicht im Git), sonst die erfundenen Testdaten.
function sourcesDir(): string {
  const env = process.env.QUELLEN
  if (env) return resolve(env)
  const local = join(import.meta.dirname, '.quellen')
  return existsSync(local) ? local : join(import.meta.dirname, 'scripts', 'fixtures', 'quellen')
}

function sendJson(res: ServerResponse, status: number, body: unknown) {
  res.statusCode = status
  res.setHeader('Content-Type', 'application/json')
  res.end(JSON.stringify(body))
}

function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((ok, fail) => {
    let body = ''
    req.on('data', (c) => (body += c))
    req.on('end', () => ok(body))
    req.on('error', fail)
  })
}

// Seite Status lokal: die Testdaten scripts/fixtures/status.json (17.12.2026), alle Zeiten um so viele
// ganze Tage verschoben, dass sie heute spielen. Nichts kommt von GitHub.
function localStatus(): string {
  const text = readFileSync(join(import.meta.dirname, 'scripts', 'fixtures', 'status.json'), 'utf8')
  const days = Math.round((Date.parse(new Date().toISOString().slice(0, 10)) - Date.parse('2026-12-17')) / 86400000)
  return text.replace(/"(\d{4}-\d\d-\d\d)(T[\d:]+Z)?"/g, (_m, day: string, time?: string) => {
    const t = new Date(Date.parse(day) + days * 86400000).toISOString().slice(0, 10)
    return `"${t}${time ?? ''}"`
  })
}

// Läufe, die lokal «gestartet» wurden (nur Trockenlauf, nichts geht an GitHub)
const localRuns: { workflow: string; label: string; state: string; created: string }[] = []

// Lokal: dieselben Adressen wie der PHP-Teil, ohne Anmeldung, nur auf diesem Rechner
function localApi(): Plugin {
  return {
    name: 'editor-local-api',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = req.url ?? ''
        if (url === '/api/session') {
          res.setHeader('Content-Type', 'application/json')
          res.end(JSON.stringify({ mode: 'local', user: 'lokal' }))
          return
        }
        if (url === '/api/ki-texte' && req.method === 'GET') {
          try {
            res.setHeader('Content-Type', 'application/json')
            res.end(readFileSync(kiTexteFile()))
          } catch (e) {
            sendJson(res, 404, { error: `Datei für KI-Texte nicht lesbar (${String(e)})` })
          }
          return
        }
        const teil = /^\/api\/(quelle|ki-texte)\/([0-9]{4})$/.exec(url)
        if (teil && req.method === 'GET') {
          const file = join(sourcesDir(), teil[1] === 'quelle' ? '' : 'ki-texte', `${teil[2]}.json`)
          if (!existsSync(file)) {
            sendJson(res, 404, {
              error: teil[1] === 'quelle' ? `Noch kein amtlicher Text für Session ${teil[2]}: entsteht beim nächsten Website-Lauf.` : `Keine KI-Texte für Session ${teil[2]} (Ordner in QUELLEN).`,
            })
            return
          }
          res.setHeader('Content-Type', 'application/json')
          res.end(readFileSync(file))
          return
        }
        if (url === '/api/status' && req.method === 'GET') {
          res.setHeader('Content-Type', 'application/json')
          res.end(localStatus())
          return
        }
        if (url === '/api/laeufe' && req.method === 'GET') {
          sendJson(res, 200, { runs: [...localRuns].reverse(), errors: [], local: true })
          return
        }
        if ((url === '/api/publish' || url === '/api/lauf' || url === '/api/aktion') && req.method === 'POST') {
          // Nur der Editor selbst darf speichern (Supervision CG2): JSON und Herkunft localhost:5174,
          // sonst könnte eine andere offene Website per einfachem POST Inhaltsdateien überschreiben
          const origin = req.headers.origin ?? ''
          const okOrigin = /^http:\/\/(localhost|127\.0\.0\.1):5174$/.test(origin)
          const okHost = /^(localhost|127\.0\.0\.1):5174$/.test(req.headers.host ?? '')
          if (!okOrigin || !okHost || !(req.headers['content-type'] ?? '').startsWith('application/json')) {
            sendJson(res, 403, { error: 'Nur aus dem lokalen Editor' })
            return
          }
          readBody(req).then((body) => {
            try {
              const draft = JSON.parse(body) as {
                files?: Record<string, unknown>
                businesses?: Record<string, { actions?: unknown[]; edits?: unknown[]; translate?: { kinds?: string[] } }>
                type?: string
                ids?: string[]
                force?: string
                kinds?: string[]
              }
              if (url === '/api/aktion') {
                // Trockenlauf der Seite Status: nichts geht an GitHub
                sendJson(res, 200, { message: `Trockenlauf: ${draft.type ?? 'Aktion'} wäre jetzt gestartet. Lokal startet nichts.` })
                return
              }
              if (url === '/api/lauf') {
                // Trockenlauf: nichts geht an GitHub, keine Kosten
                const label = draft.type === 'veroeffentlichen' ? 'Datenlauf' : 'KI-Texte'
                localRuns.push({ workflow: draft.type === 'veroeffentlichen' ? 'datenlauf' : 'texte.yml', label, state: 'Trockenlauf', created: new Date().toISOString() })
                const what = draft.type === 'veroeffentlichen' ? 'Datenlauf' : `KI-Texte für ${(draft.ids ?? []).join(', ')}${draft.force ? ` (${draft.force}${draft.kinds?.length ? `: ${draft.kinds.join(', ')}` : ''})` : ''}`
                sendJson(res, 200, { message: `Trockenlauf: ${what} wäre jetzt gestartet. Lokal startet nichts.` })
                return
              }
              const messages: string[] = []
              const files = draft.files ?? {}
              const names = Object.keys(files).filter((n) => /^[a-z]+$/.test(n))
              for (const n of names) {
                readFileSync(join(seiten, `${n}.json`)) // nur bestehende Dateien
                writeFileSync(join(seiten, `${n}.json`), `${JSON.stringify(files[n], null, 2)}\n`)
              }
              if (names.length) messages.push(`Lokal gespeichert: ${names.join(', ')}. Prüfen mit npm run check-content.`)
              const biz = draft.businesses ?? {}
              const ids = Object.keys(biz)
              if (ids.length) {
                // KI-Texte lokal nur als Trockenlauf: Entwurf zum Nachprüfen ablegen (z. B. für
                // `python -m pipeline.texts apply-draft`), content/businesses/ bleibt unberührt
                const out = join(tmpdir(), 'politmap-ki-entwurf.json')
                writeFileSync(out, `${JSON.stringify({ created: Math.floor(Date.now() / 1000), files: {}, base: {}, businesses: biz }, null, 2)}\n`)
                const n = ids.reduce((sum, id) => sum + (biz[id].actions?.length ?? 0) + (biz[id].edits?.length ?? 0), 0)
                messages.push(`Trockenlauf: ${n} ${n === 1 ? 'Änderung' : 'Änderungen'} in ${ids.length} ${ids.length === 1 ? 'Geschäft' : 'Geschäften'} nicht übernommen, Entwurf in ${out}.`)
                // fr und it danach neu übersetzen: auf dem Hosting startete «Inhalte» danach «KI-Texte»
                const tr = ids.filter((id) => biz[id].translate?.kinds?.length).length
                if (tr) messages.push(`Keine Übersetzung: fr und it würden für ${tr} ${tr === 1 ? 'Geschäft' : 'Geschäfte'} nach der Übernahme neu übersetzt.`)
              }
              sendJson(res, 200, { message: messages.join(' ') || 'Keine Änderungen.' })
            } catch (e) {
              sendJson(res, 400, { error: String(e) })
            }
          })
          return
        }
        // Jede Seitenadresse bekommt den Editor
        if (req.method === 'GET' && /^\/(de|fr|it)\//.test(url) && !url.includes('.')) req.url = '/editor.html'
        next()
      })
    },
  }
}

// Stand der Seitentexte in diesem Build (SHA-256 pro Datei, wie fileHash in draft.ts): «Zurückholen»
// fragt damit, ob die Website inzwischen einen neueren Stand hat (loadPageHashes in api.ts)
function pageHashes(): Plugin {
  return {
    name: 'editor-page-hashes',
    transformIndexHtml() {
      const files = readdirSync(seiten).filter((f) => f.endsWith('.json')).sort()
      const content = files.map((f) => `${f.slice(0, -5)}:${createHash('sha256').update(readFileSync(join(seiten, f))).digest('hex')}`).join(' ')
      return [{ tag: 'meta', attrs: { name: 'politmap-seiten', content }, injectTo: 'head' }]
    },
  }
}

// Auf dem Hosting unter /redaktion/ (deploy/redaktion/), lokal an der Wurzel
export default defineConfig(({ command }) => ({
  base: command === 'build' ? '/redaktion/' : '/',
  plugins: [react(), localApi(), pageHashes()],
  server: {
    port: 5174,
    strictPort: true,
    watch: { ignored: [`${seiten}/**`] },
    // Vertragsdatei der KI-Texte liegt beim Zugang (kiModel.ts), sonst nichts ausserhalb von web/
    fs: { allow: ['.', '../deploy/redaktion/ki-vertrag.json'] },
  },
  build: {
    outDir: 'dist-editor',
    emptyOutDir: true,
    // Ein Skript und ein Stil: jede Datei kostet beim FTP-Upload rund eine Sekunde (Deploy-Thread).
    // Schriften sind byte-gleich mit denen der Website; /redaktion/.htaccess holt sie aus /assets/.
    chunkSizeWarningLimit: 1000,
    rollupOptions: { input: 'editor.html', output: { inlineDynamicImports: true } },
  },
  // Daten kommen auf dem Hosting aus /data/ der Website (redaktion/.htaccess leitet um); lokal public/data
  publicDir: process.env.EDITOR_PUBLIC === '0' ? false : 'public',
}))
