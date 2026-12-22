// Lädt die neusten Exporte aus den GitHub-Releases nach public/data/sessions/, für `npm run dev` und
// `npm run check:data`: pro Rat und Legislatur berichte.tar.gz des neusten Release, ohne die
// Sachbereichsberichte (rund 360 MB, keine Seite lädt sie).
// Zugriff über GITHUB_TOKEN oder die GitHub-CLI; wird der Token abgelehnt (Cloud), über `gh api`.
// Die Dateien bleiben unverändert und kommen nicht ins Git. Erst wenn alles geladen und gelesen ist,
// ersetzt das Skript den alten Stand; es löscht dabei nur Dateien, die es selbst anlegt.

import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { gunzipSync } from 'node:zlib'
import { isOwnFile, readReports, selectReleases } from './fetch-data-lib.mjs'

const REPO = process.env.MONITOR_REPO ?? 'lasandola/politmap'
const target = join(import.meta.dirname, '..', 'public', 'data', 'sessions')
const JSON_TYPE = 'application/vnd.github+json'

function fail(message) {
  console.error(message)
  process.exit(1)
}

function token() {
  const env = process.env.GITHUB_TOKEN?.trim()
  // Sonst nennt fetch in der Fehlermeldung den ganzen Header samt Token
  if (env && !/^[\x21-\x7e]+$/.test(env)) fail('GITHUB_TOKEN enthält Leerzeichen, Umbrüche oder Sonderzeichen.')
  if (env) return env
  try {
    return execFileSync('gh', ['auth', 'token'], { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] }).trim()
  } catch {
    return ''
  }
}

const viaToken = (secret) => async (path, accept) => {
  const res = await fetch(`https://api.github.com/${path}`, {
    headers: { Authorization: `Bearer ${secret}`, 'X-GitHub-Api-Version': '2022-11-28', Accept: accept },
  })
  if (!res.ok) throw new Error(`GitHub antwortet mit Status ${res.status}`)
  return Buffer.from(await res.arrayBuffer())
}

const viaGh = async (path, accept) =>
  execFileSync('gh', ['api', '-H', `Accept: ${accept}`, path], {
    maxBuffer: 2 ** 30,
    stdio: ['ignore', 'pipe', 'pipe'],
  })

/** Erster Zugang, der die Releases lesen darf. Der Token kommt in keiner Meldung vor. */
async function access() {
  const secret = token()
  const ways = [...(secret ? [['Token', viaToken(secret)]] : []), ['gh api', viaGh]]
  const errors = []
  for (const [label, get] of ways) {
    try {
      await get(`repos/${REPO}/releases?per_page=1`, JSON_TYPE)
      return get
    } catch (e) {
      const reason = e.code === 'ENOENT' ? 'GitHub-CLI nicht installiert' : e.stderr?.toString().trim() || e.message
      errors.push(`  ${label}: ${reason}`)
    }
  }
  return fail(
    `Kein Zugriff auf die Releases von ${REPO}.\n${errors.join('\n')}\n` +
      'Entweder die GitHub-CLI installieren und `gh auth login` ausführen\n' +
      'oder einen Token mit Lesezugriff auf das Repo als GITHUB_TOKEN setzen.',
  )
}

const get = await access()

const releases = new Map()
for (let page = 1; ; page++) {
  const batch = JSON.parse(await get(`repos/${REPO}/releases?per_page=100&page=${page}`, JSON_TYPE))
  for (const r of batch) if (!r.draft) releases.set(r.tag_name, r)
  if (batch.length < 100) break
}

const selected = selectReleases([...releases.keys()])
if (!selected.length) fail(`Keine Exporte (daten-<rat>-leg<n>-…) in den Releases von ${REPO} gefunden.`)

const files = new Map()
for (const release of selected) {
  const asset = releases.get(release.tag).assets.find((a) => a.name === 'berichte.tar.gz')
  if (!asset) fail(`${release.tag}: berichte.tar.gz fehlt. Der alte Stand bleibt.`)
  console.log(`${release.tag}: lade ${Math.round(asset.size / 1e6)} MB`)
  try {
    const archive = await get(`repos/${REPO}/releases/assets/${asset.id}`, 'application/octet-stream')
    const digest = `sha256:${createHash('sha256').update(archive).digest('hex')}`
    if (archive.length !== asset.size || (asset.digest && asset.digest !== digest)) {
      throw new Error('Download unvollständig oder verändert')
    }
    const reports = readReports(gunzipSync(archive), release)
    for (const [name, data] of reports.files) files.set(name, data)
    console.log(`  ${reports.files.size} Dateien, ${reports.topics} Sachbereichsberichte weggelassen`)
    if (reports.unknown.length) {
      console.warn(`  Unbekannte Einträge übergangen: ${JSON.stringify(reports.unknown.slice(0, 5))} (${reports.unknown.length})`)
    }
  } catch (e) {
    fail(`${release.tag}: ${e.message}. Der alte Stand bleibt.`)
  }
}

mkdirSync(target, { recursive: true })
for (const name of readdirSync(target)) if (isOwnFile(name)) rmSync(join(target, name))
const foreign = readdirSync(target).filter((n) => /^(nr|sr)-/.test(n))
for (const [name, data] of files) writeFileSync(join(target, name), data)
console.log(`${files.size} Dateien in web/public/data/sessions/.`)
if (foreign.length) {
  console.warn(
    `Hinweis: ${foreign.length} Dateien dort stammen nicht von diesem Skript und bleiben, z. B. ${foreign[0]}.\n` +
      'Gehören sie zu einem alten Stand, von Hand löschen, sonst prüft check:data sie mit.',
  )
}

// Abgeleitete Dateien beider Räte (session-<id>.json, legislature-<n>.json, businesses/ usw.) entstehen
// nicht hier, sondern in der Pipeline aus den geladenen Berichten; combine ersetzt auch die alten.
console.log(
  '\nNächster Schritt, im Repo-Wurzelordner (Sessionen, Legislaturen und Geschäfte beider Räte):\n' +
    '  uv run monitor combine --export web/public/data/sessions\n' +
    'Danach `npm run check:data` (Nachrechnung) oder `npm run dev` (http://localhost:5173/) in web/.',
)
