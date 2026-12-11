// Ziffernprüfung der Oberflächentexte (src/i18n/**/*.ts).
// Zahlen aus Regeln oder Daten (Schwellen, Sitzzahlen, Mindestzahlen) dürfen nie fest im Text
// stehen: Die Nachrechnung in checks/ sieht die Texte der Website nicht, eine geänderte Regel
// liesse den Text sonst still falsch. Die Texte setzen solche Zahlen nur als Parameter ein.
//
// Gelesen werden mit der TypeScript-API (Scanner) alle String- und Template-Literale, ohne die
// Ausdrücke in ${…}. Gemeldet wird jede Zahl ab 2 und jede Prozentangabe, die nicht in der
// Allowlist src/i18n/digits-allow.json steht. Einzahl-Formen mit «1» und die 0 bleiben frei.
// Entspricht eine gemeldete Zahl einem Wert aus config/rules.yaml, nennt die Meldung den
// Regelschlüssel. Einträge der Allowlist, die nichts mehr treffen, sind ebenfalls ein Fehler.
//
// Aufruf: node scripts/check-texts.mjs [Ordner] [--allow Datei] [--rules Datei]
//   Standard: src/i18n, src/i18n/digits-allow.json, ../config/rules.yaml

import { readFileSync, readdirSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { SyntaxKind as K } from 'typescript/unstable/ast'
import { createScanner } from 'typescript/unstable/ast/scanner'

const web = join(import.meta.dirname, '..')

// --- Literale aus einer TypeScript-Datei ---------------------------------------------------

const LITERALS = new Set([K.StringLiteral, K.NoSubstitutionTemplateLiteral, K.TemplateHead, K.TemplateMiddle, K.TemplateTail])
// Nach diesen Tokens beginnt ein Ausdruck: Ein «/» ist dort ein regulärer Ausdruck, keine Division
const EXPRESSION_START = new Set([
  K.Unknown,
  K.OpenParenToken,
  K.OpenBracketToken,
  K.OpenBraceToken,
  K.CommaToken,
  K.SemicolonToken,
  K.ColonToken,
  K.QuestionToken,
  K.EqualsToken,
  K.EqualsGreaterThanToken,
  K.ExclamationToken,
  K.AmpersandAmpersandToken,
  K.BarBarToken,
  K.QuestionQuestionToken,
  K.TemplateHead,
  K.TemplateMiddle,
  K.ReturnKeyword,
])

// Liefert { value, line } für jedes Literal; value ist der Text ohne Anführungszeichen und
// ohne ${…}. Der Scanner kennt keine Klammerebenen: Ein «}» schliesst einen Template-Ausdruck
// nur, wenn auf dem Stapel kein offenes «{» darüber liegt.
export function literals(text) {
  const scanner = createScanner(true, undefined, text)
  const lineStarts = [0]
  for (let i = 0; i < text.length; i++) if (text[i] === '\n') lineStarts.push(i + 1)
  const lineOf = (pos) => {
    let lo = 0
    let hi = lineStarts.length - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (lineStarts[mid] <= pos) lo = mid
      else hi = mid - 1
    }
    return lo + 1
  }
  const out = []
  const stack = []
  let prev = K.Unknown
  for (let t = scanner.scan(); t !== K.EndOfFile; t = scanner.scan()) {
    if ((t === K.SlashToken || t === K.SlashEqualsToken) && EXPRESSION_START.has(prev)) t = scanner.reScanSlashToken()
    if (t === K.OpenBraceToken) stack.push('{')
    else if (t === K.TemplateHead) stack.push('${')
    else if (t === K.CloseBraceToken && stack.pop() === '${') {
      t = scanner.reScanTemplateToken(false)
      if (t === K.TemplateMiddle) stack.push('${')
    }
    if (LITERALS.has(t)) out.push({ value: scanner.getTokenValue(), line: lineOf(scanner.getTokenStart()) })
    prev = t
  }
  return out
}

// --- Zahlen in einem Text --------------------------------------------------------------------

// Ganze Zahl, wahlweise mit Tausendertrennzeichen (’ ' oder geschützte Leerzeichen) und
// Dezimalstellen. Nicht direkt nach Buchstaben (CO2, h2), damit Kennungen nicht zählen.
const NUMBER = /(?<![\p{L}\p{N}_])\d+(?:[’'  ]\d{3})*(?:[.,]\d+)?/gu
const PERCENT = /^[\s  ]*(?:%|prozent|percent|pour\s?cent|per\s?cento|points? de pourcentage|punti percentuali)/iu

export function numbers(value) {
  const out = []
  for (const m of value.matchAll(NUMBER)) {
    const n = Number(m[0].replace(/[’'  ]/g, '').replace(',', '.'))
    const percent = PERCENT.test(value.slice(m.index + m[0].length))
    if (n >= 2 || percent) out.push({ raw: m[0], n, percent, index: m.index })
  }
  return out
}

// --- Werte aus config/rules.yaml -------------------------------------------------------------

// Kleiner Leser für die Form von rules.yaml (Abschnitte mit Einzug, Skalare, Listen in [ ] und
// mit «- »). Nur Zahlen werden gebraucht; Texte und Muster werden übersprungen.
export function ruleNumbers(yaml) {
  const out = []
  const stack = [] // { indent, key }
  const listIndex = new Map()
  const stripComment = (s) => {
    let quote = null
    for (let i = 0; i < s.length; i++) {
      const c = s[i]
      if (quote) {
        if (c === quote) quote = null
      } else if (c === '"' || c === "'") quote = c
      else if (c === '#' && (i === 0 || /\s/.test(s[i - 1]))) return s.slice(0, i)
    }
    return s
  }
  const add = (key, raw) => {
    const v = raw.trim()
    if (/^-?\d+(?:\.\d+)?$/.test(v)) out.push({ key, value: Number(v) })
  }
  const addValue = (key, raw) => {
    const v = raw.trim()
    if (v.startsWith('[') && v.endsWith(']')) {
      v.slice(1, -1)
        .split(',')
        .forEach((x, i) => add(`${key}[${i}]`, x))
    } else add(key, v)
  }
  for (const rawLine of yaml.split('\n')) {
    const line = stripComment(rawLine).replace(/\s+$/, '')
    if (!line.trim()) continue
    const indent = line.length - line.trimStart().length
    const body = line.trim()
    while (stack.length && stack.at(-1).indent >= indent) stack.pop()
    const path = stack.map((s) => s.key).join('.')
    if (body.startsWith('- ')) {
      const i = listIndex.get(path) ?? 0
      listIndex.set(path, i + 1)
      add(`${path}[${i}]`, body.slice(2))
      continue
    }
    const m = /^([\w-]+):(.*)$/.exec(body)
    if (!m) continue
    const key = path ? `${path}.${m[1]}` : m[1]
    if (m[2].trim()) addValue(key, m[2])
    else stack.push({ indent, key: m[1] })
  }
  return out
}

function ruleKeys(hit, rules) {
  const eq = (a, b) => Math.abs(a - b) < 1e-9
  return rules.filter((r) => (hit.percent ? eq(hit.n / 100, r.value) || eq(hit.n, r.value) : eq(hit.n, r.value))).map((r) => r.key)
}

// --- Prüfung ---------------------------------------------------------------------------------

function tsFiles(dir) {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((e) => e.isFile() && e.name.endsWith('.ts') && !e.name.endsWith('.d.ts'))
    .map((e) => join(e.parentPath, e.name))
    .sort()
}

const plain = (s) => s.replace(/[\u00a0\u202f]/g, ' ')

function excerpt(value, index, length) {
  const from = Math.max(0, index - 30)
  const to = Math.min(value.length, index + length + 30)
  return `${from > 0 ? '…' : ''}${value.slice(from, to).replace(/\s+/g, ' ')}${to < value.length ? '…' : ''}`
}

export function check(dir, allow, rules) {
  const errors = []
  const used = new Set()
  allow.forEach((a, i) => {
    if (!a || typeof a.file !== 'string' || typeof a.text !== 'string' || typeof a.reason !== 'string' || !a.reason.trim()) {
      errors.push(`Allowlist Eintrag ${i + 1}: braucht file, text und reason (nicht leer)`)
    } else if (!/\d/.test(a.text)) {
      errors.push(`Allowlist Eintrag ${i + 1} (${a.file}): Textausschnitt «${a.text}» enthält keine Zahl`)
    }
  })
  let count = 0
  for (const path of tsFiles(dir)) {
    const file = relative(dir, path).split(sep).join('/')
    const entries = allow.map((a, i) => ({ ...a, i })).filter((a) => a.file === file && typeof a.text === 'string')
    for (const lit of literals(readFileSync(path, 'utf-8'))) {
      count++
      const value = plain(lit.value)
      for (const hit of numbers(lit.value)) {
        // Erlaubt, wenn ein Ausschnitt der Allowlist im Literal steht und die Zahl umfasst.
        // Geschützte Leerzeichen gelten als Leerzeichen (gleiche Länge, Stellen bleiben gleich).
        const ok = entries.find((a) => {
          const text = plain(a.text)
          for (let j = value.indexOf(text); j !== -1; j = value.indexOf(text, j + 1)) {
            if (j <= hit.index && hit.index + hit.raw.length <= j + text.length) return true
          }
          return false
        })
        if (ok) {
          used.add(ok.i)
          continue
        }
        const line = lit.line + (lit.value.slice(0, hit.index).match(/\n/g)?.length ?? 0)
        const keys = ruleKeys(hit, rules)
        const what = hit.percent ? `Prozentangabe ${hit.raw}` : `Zahl ${hit.raw}`
        const rule = keys.length ? `; entspricht config/rules.yaml ${keys.join(', ')}` : ''
        errors.push(`${file}:${line}: ${what} fest im Text «${excerpt(lit.value, hit.index, hit.raw.length)}»${rule}`)
      }
    }
  }
  allow.forEach((a, i) => {
    if (a && typeof a.text === 'string' && /\d/.test(a.text) && !used.has(i)) {
      errors.push(`Allowlist Eintrag ${i + 1} (${a.file}): «${a.text}» trifft keinen Text mehr, Eintrag entfernen`)
    }
  })
  return { errors, count }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const args = process.argv.slice(2)
  const opt = (name, fallback) => {
    const i = args.indexOf(name)
    if (i === -1) return fallback
    const v = args[i + 1]
    args.splice(i, 2)
    return v
  }
  const dir = join(web, 'src', 'i18n')
  const allowFile = opt('--allow', join(dir, 'digits-allow.json'))
  const rulesFile = opt('--rules', join(web, '..', 'config', 'rules.yaml'))
  const root = args[0] ?? dir
  const allow = JSON.parse(readFileSync(allowFile, 'utf-8'))
  const rules = ruleNumbers(readFileSync(rulesFile, 'utf-8'))
  const { errors, count } = check(root, allow, rules)
  if (errors.length) {
    console.error(
      `Texte: ${errors.length} Fehler\n${errors.map((e) => `- ${e}`).join('\n')}\n` +
        'Zahlen aus Regeln oder Daten als Parameter einsetzen; echte Ausnahmen mit Begründung in src/i18n/digits-allow.json.',
    )
    process.exit(1)
  }
  console.log(`Texte: ${count} Literale geprüft, keine festen Zahlen ausserhalb der Allowlist`)
}
