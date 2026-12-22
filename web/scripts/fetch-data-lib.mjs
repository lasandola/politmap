// Bausteine von fetch-data.mjs ohne Netz und Dateisystem: Auswahl der Releases, Dateifilter,
// Lesen von berichte.tar.gz. Probe: fetch-data.test.mjs.

// Legislatur-Release der Pipeline, dieselbe Regel wie LEG_TAG in deploy/site.py
const LEG_TAG = /^daten-(nr|sr)-leg(\d+)-(\d{8}T\d{6}Z)$/

/**
 * Neuster Release pro Rat und Legislatur, wie select_releases in deploy/site.py: nach Rat, dann
 * Legislatur aufsteigend. Wer in dieser Folge auspackt, hat am Schluss den Index der neusten Legislatur.
 */
export function selectReleases(tags) {
  const latest = new Map()
  for (const tag of tags) {
    const m = LEG_TAG.exec(tag)
    if (!m) continue
    const pick = { tag, council: m[1], legislature: Number(m[2]), stamp: m[3] }
    const key = `${pick.council}-${pick.legislature}`
    if (!latest.has(key) || latest.get(key).stamp < pick.stamp) latest.set(key, pick)
  }
  return [...latest.values()].sort((a, b) => a.council.localeCompare(b.council) || a.legislature - b.legislature)
}

/**
 * Was mit einer Datei aus berichte.tar.gz geschieht: 'keep' (Session, Legislatur, Kopfdateien, offene
 * Geschäfte, Index), 'topic' (Sachbereichsbericht, lädt keine Seite, Entscheid D33) oder 'unknown'.
 * Nur flache Namen des Rats und der Legislatur im Tag; Pfade und fremde Namen sind 'unknown'.
 */
export function classify(name, { council, legislature }) {
  const leg = `${council}-leg${legislature}`
  if (name === `index-${council}.json`) return 'keep'
  if (new RegExp(`^${council}-\\d+(\\.head)?\\.json$`).test(name)) return 'keep'
  if ([`${leg}.json`, `${leg}.head.json`, `${leg}-open.json`].includes(name)) return 'keep'
  return new RegExp(`^${leg}-t[A-Za-z0-9_]+\\.json$`).test(name) ? 'topic' : 'unknown'
}

/** Dateien, die fetch-data anlegt und darum vor dem nächsten Stand löschen darf (jede Legislatur). */
export const isOwnFile = (name) =>
  /^(index-(nr|sr)|(nr|sr)-\d+(\.head)?|(nr|sr)-leg\d+(\.head|-open)?)\.json$/.test(name)

const BLOCK = 512
const text = (buf) => {
  const end = buf.indexOf(0)
  return buf.toString('utf8', 0, end < 0 ? buf.length : end)
}

/**
 * Einträge eines entpackten Tar-Archivs: { name, file, data }. Schreibt nichts, Links und Ordner haben
 * file = false. Ein beschädigtes oder abgeschnittenes Archiv ist ein Fehler.
 */
export function* tarEntries(tar) {
  for (let pos = 0; ; ) {
    if (pos + BLOCK > tar.length) throw new Error('Archiv abgeschnitten')
    const head = tar.subarray(pos, pos + BLOCK)
    if (head[0] === 0) return
    let sum = 8 * 32 // das Prüfsummenfeld selbst zählt als Leerzeichen
    for (let i = 0; i < BLOCK; i++) if (i < 148 || i >= 156) sum += head[i]
    const sizeField = text(head.subarray(124, 136)).trim()
    if (parseInt(text(head.subarray(148, 156)), 8) !== sum || !/^[0-7]+$/.test(sizeField)) {
      throw new Error('Archiv beschädigt')
    }
    const size = parseInt(sizeField, 8)
    const start = pos + BLOCK
    if (start + size > tar.length) throw new Error('Archiv abgeschnitten')
    const prefix = text(head.subarray(257, 263)) === 'ustar' ? text(head.subarray(345, 500)) : ''
    const name = text(head.subarray(0, 100))
    const type = head[156]
    yield {
      name: prefix ? `${prefix}/${name}` : name,
      file: type === 0 || type === 0x30,
      data: tar.subarray(start, start + size),
    }
    pos = start + Math.ceil(size / BLOCK) * BLOCK
  }
}

/**
 * Berichte eines Release aus dem entpackten Archiv: files (Name -> Inhalt), Anzahl übergangener
 * Sachbereichsberichte und unbekannte Einträge. Fehlen Index oder Sessionsberichte, bricht es ab.
 */
export function readReports(tar, release) {
  const files = new Map()
  const unknown = []
  let topics = 0
  for (const { name, file, data } of tarEntries(tar)) {
    const kind = file ? classify(name, release) : 'unknown'
    if (kind === 'keep') files.set(name, Buffer.from(data)) // Kopie, damit das grosse Archiv frei wird
    else if (kind === 'topic') topics++
    else unknown.push(name)
  }
  if (!files.has(`index-${release.council}.json`)) throw new Error(`index-${release.council}.json fehlt`)
  if (![...files.keys()].some((n) => /^[a-z]+-\d+\.json$/.test(n))) throw new Error('keine Sessionsberichte')
  return { files, topics, unknown }
}
