// Schnelle Datenprüfung vor dem Commit (npm run check:data, Pre-commit-Hook .githooks/pre-commit).
// Nacheinander, Abbruch beim ersten Fehler:
//   1. check-content: redaktionelle Inhalte gegen das Schema
//   2. check-texts: keine festen Zahlen aus Regeln oder Daten in den Oberflächentexten
//   3. checks verify: alle Berichte, Köpfe und Indexe aus public/data/sessions/ ohne Rohdaten
//      (Schema, Summen, Legislatur, Index, Massstab; in der Cloud rund 50 s für beide Räte).
//      Liegen dort keine Exporte, laufen stattdessen die schnellen Schema-Tests von checks/.
//      Tragen die Exporte eine andere Regelversion als config/rules.yaml (Regeländerung im
//      Commit), ist der Hook kein Nachweis: Er meldet das, prüft nur das Schema und verweist auf
//      den Offline-Bau mit voller Prüfung (docs/pruefen.md).
//
// Aufruf: npm run check:data

import { spawnSync } from 'node:child_process'
import { readFileSync, readdirSync } from 'node:fs'
import { join, relative } from 'node:path'

const web = join(import.meta.dirname, '..')
const root = join(web, '..')
const sessions = join(web, 'public', 'data', 'sessions')

function step(label, cmd, args, cwd) {
  const start = performance.now()
  const r = spawnSync(cmd, args, { cwd, stdio: 'inherit' })
  const secs = ((performance.now() - start) / 1000).toFixed(1)
  if (r.error) {
    console.error(`check:data: ${label} nicht ausführbar (${r.error.code ?? r.error.message}).`)
    if (cmd === 'uv') console.error('uv installieren: https://docs.astral.sh/uv/ und im Repo-Wurzelordner `uv sync` ausführen.')
    process.exit(1)
  }
  if (r.status !== 0) {
    console.error(`check:data: ${label} fehlgeschlagen (${secs} s).`)
    process.exit(r.status ?? 1)
  }
  console.log(`check:data: ${label} in ${secs} s bestanden`)
}

const node = process.execPath
step('check-content', node, ['--experimental-strip-types', '--no-warnings', join(web, 'scripts', 'check-content.mjs')], web)
step('check-texts', node, [join(web, 'scripts', 'check-texts.mjs')], web)

// Sessionsberichte heissen <rat>-<id>.json (index.json ist der leere Platzhalter im Git)
const reports = readdirSync(sessions).filter((f) => /^[a-z]+-\d+\.json$/.test(f))
const schemaTests = () =>
  step('Schema-Tests von checks/', 'uv', ['run', 'pytest', '-q', 'tests/test_checks_schema.py', 'tests/test_checks_latest.py'], root)

if (!reports.length) {
  console.warn(
    '\ncheck:data: HINWEIS: keine Exporte in web/public/data/sessions/, die Nachrechnung der Berichte entfällt.\n' +
      'Stattdessen laufen nur die Schema-Tests von checks/. Daten holen:\n' +
      '  cd web && npm run fetch-data   (braucht `gh auth login` oder GITHUB_TOKEN mit Lesezugriff)\n' +
      'oder ein entpacktes Release-Archiv mit <rat>-<id>.json und index-<rat>.json dorthin kopieren.\n',
  )
  schemaTests()
  process.exit(0)
}

// Regelversion im Repo gegen die Exporte (Köpfe sind klein; sonst der Bericht selbst)
const repoRules = /^version:\s*["']?([^"'\s]+)/m.exec(readFileSync(join(root, 'config', 'rules.yaml'), 'utf8'))?.[1]
const headFile = readdirSync(sessions).find((f) => /^[a-z]+-\d+\.head\.json$/.test(f)) ?? reports[0]
const exportRules = JSON.parse(readFileSync(join(sessions, headFile), 'utf8'))?.source?.rules?.version

if (repoRules && exportRules && repoRules !== exportRules) {
  console.warn(
    `\ncheck:data: REGELÄNDERUNG: config/rules.yaml hat ${repoRules}, die Exporte in web/public/data/sessions/ ${exportRules}.\n` +
      'Diese Exporte stammen aus dem alten Code und beweisen für den Commit nichts. Der Hook prüft deshalb nur das Schema.\n' +
      'Nachweis für den PR (docs/pruefen.md, «Vor jedem Commit»): Exporte offline neu bauen\n' +
      '  uv run python tools/testdaten/offline-build.py build --council nr --legislature 52 (ebenso sr)\n' +
      'und danach voll mit Rohdaten prüfen: uv run python -m checks verify --export <ordner> --raw <rohdaten>\n',
  )
  schemaTests()
  process.exit(0)
}

const exportDir = relative(root, sessions)
step(`checks verify (${exportDir}, ohne Rohdaten)`, 'uv', ['run', 'python', '-m', 'checks', 'verify', '--export', exportDir], root)
