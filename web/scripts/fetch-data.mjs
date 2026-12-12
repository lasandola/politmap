// Lädt die neusten Exporte (bilanz.json, index-<rat>.json) aus den GitHub-Releases nach
// public/data/sessions/, damit `npm run dev` lokal echte Daten zeigt.
// Zugriff über GITHUB_TOKEN oder die GitHub-CLI (`gh auth login`).
// Die Dateien bleiben unverändert und kommen nicht ins Git.

import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO = process.env.MONITOR_REPO ?? 'lasandola/politmap'
const API = 'https://api.github.com'
const target = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'data', 'sessions')

function token() {
  if (process.env.GITHUB_TOKEN) return process.env.GITHUB_TOKEN
  try {
    return execFileSync('gh', ['auth', 'token'], { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] }).trim()
  } catch {
    console.error(
      'Kein Zugriff auf GitHub. Entweder die GitHub-CLI installieren und `gh auth login` ausführen\n' +
        'oder einen Token mit Lesezugriff auf das Repo als GITHUB_TOKEN setzen.',
    )
    process.exit(1)
  }
}

const auth = { Authorization: `Bearer ${token()}`, 'X-GitHub-Api-Version': '2022-11-28' }

function fail(status) {
  const reason =
    status === 401
      ? 'Der Token ist ungültig oder abgelaufen. `gh auth login` erneut ausführen oder GITHUB_TOKEN ersetzen.'
      : status === 403 || status === 404
        ? `Der Token hat keinen Lesezugriff auf ${REPO}.`
        : `GitHub antwortet mit Status ${status}.`
  console.error(reason)
  process.exit(1)
}

async function api(path) {
  const res = await fetch(`${API}${path}`, { headers: { ...auth, Accept: 'application/vnd.github+json' } })
  if (!res.ok) fail(res.status)
  return res.json()
}

async function asset(id) {
  const res = await fetch(`${API}/repos/${REPO}/releases/assets/${id}`, {
    headers: { ...auth, Accept: 'application/octet-stream' },
  })
  if (!res.ok) fail(res.status)
  return res.text()
}

// Tag-Schema der Pipeline: daten-<rat>-<session>-<Zeitstempel>
const TAG = /^daten-(nr|sr)-(\d{4})-(\d{8}T\d{6}Z)$/

const releases = []
for (let page = 1; ; page++) {
  const batch = await api(`/repos/${REPO}/releases?per_page=100&page=${page}`)
  releases.push(...batch)
  if (batch.length < 100) break
}

// Pro Session die neuste Bilanz, pro Rat der neuste Index
const latest = new Map()
const indexes = new Map()
for (const r of releases) {
  const m = TAG.exec(r.tag_name)
  if (!m) continue
  const [, council, session, stamp] = m
  const report = r.assets.find((a) => a.name === 'bilanz.json')
  const key = `${council}-${session}`
  if (report && (!latest.has(key) || latest.get(key).stamp < stamp)) latest.set(key, { stamp, report, tag: r.tag_name })
  const index = r.assets.find((a) => a.name === `index-${council}.json`)
  if (index && (!indexes.has(council) || indexes.get(council).stamp < stamp)) indexes.set(council, { stamp, index })
}

if (!latest.size) {
  console.error(`Keine Exporte in den Releases von ${REPO} gefunden.`)
  process.exit(1)
}

mkdirSync(target, { recursive: true })
for (const [key, { report, tag }] of [...latest].sort()) {
  writeFileSync(join(target, `${key}.json`), await asset(report.id))
  console.log(`${key}.json  aus ${tag}`)
}
for (const [council, { index, stamp }] of indexes) {
  writeFileSync(join(target, `index-${council}.json`), await asset(index.id))
  console.log(`index-${council}.json  Stand ${stamp}`)
}
// Abgeleitete Dateien beider Räte (session-<id>.json, legislature-<n>.json, businesses/) entstehen nicht hier,
// sondern in der Pipeline aus den geladenen Sessionsberichten.
console.log(
  'Hinweis: Sessionen und Legislaturen beider Räte und Geschäftsseiten erzeugt im Repo-Wurzelordner\n' +
    '  uv run monitor combine --export web/public/data/sessions',
)
console.log(`Fertig. Jetzt \`npm run dev\` starten und http://localhost:5173/ öffnen.`)
