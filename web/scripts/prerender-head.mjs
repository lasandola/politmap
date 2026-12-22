// Kopf und Hülle der vorgerenderten Seiten (prerender.mjs). Reine Funktionen ohne Playwright, damit
// sie sich mit `node --test scripts/` prüfen lassen. Titel und Beschreibungen können aus den
// Inhaltsdateien des Texte-Editors stammen, die ohne Review live gehen: Alles wird hier maskiert
// (Supervision CF1).

export const LANGS = ['de', 'fr', 'it']
const LOCALE = { de: 'de_CH', fr: 'fr_CH', it: 'it_CH' }

// Woran prerender.mjs eine unfertige Seite erkennt: Lade-Platzhalter, Fehler beim Laden (.state) und
// Fehlerzustand der ganzen Seite (FAILED_ATTR in src/lib/startup.ts)
export const NOT_READY = '[aria-busy="true"], .state, [data-app-failed]'

// Was gegen das Speichern einer gezeichneten Seite spricht (r: Angaben aus dem Browser, prerender.mjs)
export function contentProblems({ kind, provisional }, r) {
  const out = []
  if (['home', 'session', 'sessionBoth', 'legislatureBoth'].includes(kind) && !/\d/.test(r.kpis)) out.push('Kennzahlen ohne Ziffer')
  if (!r.inner || r.busy) out.push(`kein fertiger Inhalt${r.stateText ? ` («${r.stateText}»)` : ''}`)
  if (provisional && !(r.badge && r.asOf)) out.push('Datenstand (Kapsel «Daten vorläufig · Stand …») nicht gefunden')
  return out
}

// Text für HTML-Inhalt und Attribute in doppelten Anführungszeichen
export const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

// Auf höchstens n Zeichen kürzen, möglichst an einer Wortgrenze, mit «…»
export function clip(s, n) {
  const t = String(s ?? '').replace(/\s+/g, ' ').trim()
  if (t.length <= n) return t
  const cut = t.slice(0, n - 1)
  const space = cut.lastIndexOf(' ')
  return `${space > n - 30 ? cut.slice(0, space) : cut}…`
}

// Nur ganze Sätze, solange sie in n Zeichen passen (Supervision CJ1): Eine Zahl soll nie ohne den
// Rest ihres Satzes im Suchergebnis stehen. Passt nicht einmal der erste Satz, wird er gekürzt.
// Satzende = . ! ? , dann Leerraum und ein Grossbuchstabe oder «.
// Kein Satzende vor Monat oder Wort nach einer Ordnungszahl («am 7. Dezember», «52. Legislatur»)
const NOT_AFTER_ORDINAL = '(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Legislatur|Session|Sondersession)\\b'
const SENTENCE_END = new RegExp(`(?<=\\S[.!?])(?<!(?:^|\\s)\\d{1,2}\\.)\\s+(?=[\\p{Lu}«])|(?<=(?:^|\\s)\\d{1,2}\\.)\\s+(?=[\\p{Lu}«])(?!${NOT_AFTER_ORDINAL})`, 'u')
const splitSentences = (t) => t.split(SENTENCE_END)

export function sentences(s, n) {
  const t = String(s ?? '').replace(/\s+/g, ' ').trim()
  if (t.length <= n) return t
  const parts = splitSentences(t)
  let out = ''
  for (const p of parts) {
    const next = out ? `${out} ${p}` : p
    if (next.length > n) break
    out = next
  }
  return out || clip(parts[0], n)
}

// JSON für <script type="application/ld+json">: «<» maskieren, damit kein </script> das Element beendet
export const ldJson = (obj) => JSON.stringify(obj).replace(/</g, '\\u003c')

// Strukturierte Daten (schema.org): Startseite WebSite + Organization, Daten-Seite Dataset.
// Organization nur mit Name und Adresse. CC BY 4.0 gilt nur für die eigenen Auswertungen, nicht für
// Daten und amtliche Texte der Parlamentsdienste (Supervision CF3, wie Daten-Seite und llms.txt).
// Seite der Quelle mit ihren Nutzungsbedingungen (Quelle nennen, Daten nicht verändern)
const SOURCE_URL = 'https://www.parlament.ch/de/über-das-parlament/fakten-und-zahlen/open-data-web-services'

// Google prüft auch das verschachtelte Dataset der Quelle: description ist Pflicht, creator und
// license werden empfohlen (Search Console, 14.12.2026).
export function jsonLd({ kind, lang, url, description, site, coverage, downloads, brand }) {
  if ((kind === 'home' || kind === 'data') && !brand) throw new Error('Markenname fehlt (og:site_name in index.html)')
  const org = { '@type': 'Organization', '@id': `${site}/#org`, name: brand, url: `${site}/` }
  if (kind === 'home') {
    return [
      org,
      { '@type': 'WebSite', '@id': `${site}/#website`, name: brand, url: `${site}/`, inLanguage: ['de-CH', 'fr-CH', 'it-CH'], description, publisher: { '@id': `${site}/#org` } },
    ]
  }
  if (kind === 'data') {
    return [
      org,
      {
        '@type': 'Dataset',
        name: `${brand}: Mehrheiten der Fraktionen im Nationalrat und im Ständerat`,
        description,
        url,
        inLanguage: lang,
        creator: { '@id': `${site}/#org` },
        license: 'https://creativecommons.org/licenses/by/4.0/',
        usageInfo: `${site}/${lang}/data/#license`,
        isBasedOn: {
          '@type': 'Dataset',
          name: 'Open Data Web Services der Parlamentsdienste der Bundesversammlung',
          description: 'Open-Data-Webservice ws.parl.ch der Parlamentsdienste der Bundesversammlung, Bern: Quelle der Einzelstimmen im Nationalrat und im Ständerat.',
          url: SOURCE_URL,
          creator: { '@type': 'Organization', name: 'Parlamentsdienste der Bundesversammlung', url: 'https://www.parlament.ch/' },
          // Keine benannte Lizenz: Es gelten die Nutzungsbedingungen auf der Seite der Quelle
          license: SOURCE_URL,
          conditionsOfAccess: 'Bedingungen der Parlamentsdienste; nicht unter CC BY 4.0',
        },
        spatialCoverage: 'Schweiz',
        ...(coverage ? { temporalCoverage: coverage } : {}),
        distribution: (downloads ?? []).map((u) => ({ '@type': 'DataDownload', encodingFormat: 'application/json', contentUrl: u })),
      },
    ]
  }
  return null
}

// JSON-LD, das die App selbst in den Kopf schreibt (lib/pageHead.ts), für das Vorrendern übernehmen: nur
// der Graph, Adressen des lokalen Servers auf die Website umgeschrieben. Ungültiges JSON: nichts.
export function pageGraph(text, origin, site) {
  if (!text) return null
  try {
    const graph = JSON.parse(String(text).split(origin).join(site))['@graph']
    return Array.isArray(graph) && graph.length ? graph : null
  } catch {
    return null
  }
}

export function headFor({ lang, path, kind, title, description, site, coverage, downloads, brand, pageLd }) {
  const url = `${site}/${lang}/${path}`
  const ld = jsonLd({ kind, lang, url, description, site, coverage, downloads, brand }) ?? pageLd ?? null
  return [
    `<title>${esc(title)}</title>`,
    `<meta name="description" content="${esc(description)}" />`,
    `<link rel="canonical" href="${esc(url)}" />`,
    ...LANGS.map((l) => `<link rel="alternate" hreflang="${l}" href="${esc(`${site}/${l}/${path}`)}" />`),
    `<link rel="alternate" hreflang="x-default" href="${esc(path ? `${site}/de/${path}` : `${site}/`)}" />`,
    `<meta property="og:url" content="${esc(url)}" />`,
    `<meta property="og:title" content="${esc(title)}" />`,
    `<meta property="og:description" content="${esc(description)}" />`,
    `<meta property="og:locale" content="${LOCALE[lang]}" />`,
    ...LANGS.filter((l) => l !== lang).map((l) => `<meta property="og:locale:alternate" content="${LOCALE[l]}" />`),
    ...(ld ? [`<script type="application/ld+json">${ldJson({ '@context': 'https://schema.org', '@graph': ld })}</script>`] : []),
  ].join('\n    ')
}

// Tags der Hülle, die pro Seite neu gesetzt werden
const PER_PAGE = [/\s*<title>[\s\S]*?<\/title>/, /\s*<meta name="description"[^>]*>/, /\s*<meta property="og:(url|title|description|locale)"[^>]*>/g, /\s*<meta property="og:locale:alternate"[^>]*>/g]

// Vorgerenderte Seite aus der Hülle (dist/index.html): Kopf ersetzen, #root mit Inhalt füllen
// Markenname aus der Hülle (og:site_name in web/index.html), damit eine Umbenennung nur dort nötig ist
// Ohne og:site_name bricht das Vorrendern ab, damit nie ein fester alter Name ins HTML kommt (Supervision CN2)
export function brandOf(shell) {
  const brand = shell.match(/<meta property="og:site_name" content="([^"]+)"/)?.[1]
  if (!brand) throw new Error('index.html: <meta property="og:site_name"> fehlt')
  return brand
}

export function pageHtml(shell, meta, rootInner) {
  let html = shell
  for (const re of PER_PAGE) html = html.replace(re, '')
  html = html.replace(/<html lang="[^"]*"/, `<html lang="${esc(meta.htmlLang || meta.lang)}"`)
  if (!html.includes('<div id="root"></div>')) throw new Error('index.html: <div id="root"></div> fehlt')
  html = html.replace('</head>', `  ${headFor({ ...meta, brand: brandOf(shell) })}\n  </head>`)
  return html.replace('<div id="root"></div>', () => `<div id="root" data-prerendered>${rootInner}</div>`)
}

// Beschreibung einer Bilanz: Kernsatz, bei vorläufigen Zahlen mit Status und Stand (Supervision CF2).
// Die Schlagzeile (headline) bleibt immer ganz, auch über 160 Zeichen: Bei Gleichstand ist ihr zweiter
// Satz («Ebenso …», «Fast gleich oft …») Pflicht (Supervision CJ3, BS2). Suchmaschinen kürzen selbst,
// KI-Dienste lesen alles. Gekürzt wird nur der Stand (ohne Uhrzeit, dann nur das Datum) und Text
// ausserhalb der Schlagzeile (headline: false), dort nur um ganze Sätze (CJ1).
// Stand aus der Kapsel im Kopf: «Stand 15. Dezember, 13:15 Uhr», fr «État au 15 décembre, 13:15»,
// it «Stato al 15 dicembre, ore 13:15»; ältere Formen mit Abrufzeit bleiben erkannt
const withoutTime = (asOf) => String(asOf ?? '').replace(/(,?\s+(um|à|alle ore|alle|ore)\s+|,\s+)\d{1,2}[:.]\d{2}\s*(Uhr)?$/, '')
const dateOnly = (asOf) => String(asOf ?? '').match(/\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\.?\s+\p{L}+\s+\d{4}/u)?.[0] ?? withoutTime(asOf)

export function bilanzDescription(lead, status, { headline = true } = {}) {
  const text = String(lead ?? '').replace(/\s+/g, ' ').trim()
  const fit = (s) => (headline ? text : sentences(text, 160 - s.length))
  if (!status?.provisional) return fit('')
  const suffix = (asOf) => ` (${[status.badge, asOf].filter(Boolean).join(', ')})`
  const suffixes = [suffix(status.asOf), suffix(withoutTime(status.asOf)), suffix(dateOnly(status.asOf))]
  for (const s of suffixes) if (text.length + s.length <= 160) return `${text}${s}`
  const short = suffixes.at(-1)
  const part = fit(short)
  return `${part.endsWith('…') ? text : part}${short}`
}

// Neuste Session über beide Räte aus den Indexdateien (grösster Beginn, bei Gleichstand höhere
// Session-ID), für die vorgerenderte Session-Seite (/de/5216/). Vorläufig, solange ein Rat sie nicht
// abgeschlossen hat. Gleiche Regel wie newestSession in web/seo.ts und «Bilanz» in der App.
export function newestSession(indexes) {
  const all = indexes.flatMap((i) => (i?.legislatures ?? []).flatMap((l) => l.sessions ?? []))
  const withScope = all.map((s) => ({ s, scope: String(s.id).split('-')[1] ?? '' })).filter((x) => /^\d{4}$/.test(x.scope))
  withScope.sort((a, b) => String(a.s.start ?? '').localeCompare(String(b.s.start ?? '')) || a.scope.localeCompare(b.scope))
  const last = withScope.at(-1)
  if (!last) return null
  const same = withScope.filter((x) => x.scope === last.scope)
  return { scope: last.scope, provisional: !same.every((x) => x.s.status === 'final') }
}
