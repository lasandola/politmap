// Teilen und Einbetten (M2.2): Anker der Abschnitte mit Teilen-Menü, Erkennung einer Einbettung an der
// Seitenadresse (?embed=<Anker>) und der Code zum Einbetten. Ohne React und ohne Kataloge, damit
// scripts/embed.test.mjs es direkt prüfen kann.
//
// ?embed=1 bleibt, was es war: nur ein Merkmal (keine Bewegung, keine Zählung, lib/motion.ts,
// lib/analytics.ts). Ein anderer, nicht leerer Wert zeichnet nur den Abschnitt mit diesem Anker.

// Seiten mit Teilen-Menü und ihre Abschnitte (Stufe 1). Schlüssel wie route.page in lib/route.ts.
export const EMBED_SECTIONS = {
  home: ['seiten'],
  session: ['stats', 'finals'],
  report: ['patterns'],
  legislatureBoth: ['patterns'],
  vote: ['wer-mit-wem'],
} as const

export type EmbedPage = keyof typeof EMBED_SECTIONS

// Frühere Anker (ids der Titel), die in geteilten Links stehen: gelten wie der neue Anker
const ALIASES: Record<string, string> = { 'sx-finals-h': 'finals', 'sx-stats-h': 'stats' }

// Wert von ?embed=, wenn er einen Abschnitt meint: null ohne Parameter, leer oder «1» (nur Merkmal).
// Frühere Anker werden auf den neuen umgeschrieben; unbekannte Anker kommen unverändert zurück (die
// Seite zeigt dann einen Hinweis statt einer leeren Fläche).
export function embedAnchor(search: string): string | null {
  const v = new URLSearchParams(search).get('embed')?.trim()
  if (!v || v === '1') return null
  return ALIASES[v] ?? v
}

// Trägt die Adresse überhaupt ?embed= mit Wert (auch «1»)? Dann noindex (lib/pageHead.ts)
export function embedFlag(search: string): boolean {
  return !!new URLSearchParams(search).get('embed')?.trim()
}

// Aufnahme-Ansicht der Session-Stories (?aufnahme=1 auf der Adresse einer Folge, pages/StoriesPage.tsx):
// nur die Bühnen der Clips, ohne Kopf und Fuss. Wie eine Einbettung nie im Index und nie gezählt.
export function recordFlag(search: string): boolean {
  return new URLSearchParams(search).has('aufnahme')
}

// Hat diese Art Seite den Abschnitt?
export function embedSupported(page: string, anchor: string): boolean {
  const list: readonly string[] | undefined = (EMBED_SECTIONS as Record<string, readonly string[]>)[page]
  return !!list?.includes(anchor)
}

// Höhe im Code zum Einbetten: fest je Abschnittsart, gemessen bei 360 px Breite (schmalste übliche
// Spalte) im Rahmen (Höhe des ganzen Dokuments wie layout/Embed.tsx) mit den Daten der Wintersession 2026
// und der 52. Legislatur, in der längsten der drei Sprachen, plus 40 px Reserve, auf 10 aufgerundet
// (Abstimmung: höchste gemessene). Bewusst keine Rechnung zur Laufzeit: Die Höhe der Seite im Fenster hängt von
// dessen Breite ab und sagt über die Spalte der fremden Seite nichts. Lieber etwas zu hoch als abgeschnitten; wer «Höhe automatisch
// anpassen» wählt, bekommt die genaue Höhe vom Rahmen gemeldet.
export const EMBED_HEIGHT: Record<string, number> = {
  'home:seiten': 1380,
  'session:stats': 1190,
  'session:finals': 2720,
  'report:patterns': 1750,
  'legislatureBoth:patterns': 2800,
  'vote:wer-mit-wem': 1120,
}
const FALLBACK_HEIGHT = 800

export function embedHeight(page: EmbedPage, anchor: string): number {
  return EMBED_HEIGHT[`${page}:${anchor}`] ?? FALLBACK_HEIGHT
}

export type EmbedTheme = 'light' | 'dark' | 'auto'

// Adresse der Einbettung: Seite ohne Suchparameter und Anker, dazu ?embed= und das Thema. «Wie das
// Gerät» setzt theme=auto (index.html): Sonst gälte im Rahmen eine früher gespeicherte eigene Wahl.
export function embedSrc(origin: string, pathname: string, anchor: string, theme: EmbedTheme): string {
  return `${origin}${pathname}?embed=${encodeURIComponent(anchor)}&theme=${theme}`
}

// Adresse eines Abschnitts zum Teilen und Zitieren (layout/ShareMenu.tsx): ohne Suchparameter
export function sectionUrl(origin: string, pathname: string, anchor: string): string {
  return `${origin}${pathname}#${anchor}`
}

// Adresse ohne Schema für die Unterzeile «Link kopieren»
export function shortUrl(url: string): string {
  return url.replace(/^https?:\/\//, '')
}

// Anführungszeichen und spitze Klammern maskieren; «&» in der Adresse bleibt lesbar (in HTML gültig)
const attr = (s: string) => s.replace(/"/g, '&quot;').replace(/</g, '&lt;')

// Code zum Einbetten (Entwurf «Teilen und Einbetten»): iframe, auf Wunsch fünf Zeilen Skript, das nur
// Meldungen dieser Website (origin) und nur ihres eigenen Rahmens (source) annimmt
export function embedCode({ src, title, height, auto, origin }: { src: string; title: string; height: number; auto: boolean; origin: string }): string {
  const frame = `<iframe src="${attr(src)}"\n  title="${attr(title)}"\n  style="width:100%;border:0" height="${height}" loading="lazy"></iframe>`
  if (!auto) return frame
  const o = origin.replace(/'/g, '')
  return (
    `${frame}\n<script>\n` +
    `addEventListener('message', (e) => {\n` +
    `  if (e.origin !== '${o}' || e.data?.type !== '${HEIGHT_MESSAGE}') return\n` +
    `  for (const f of document.querySelectorAll('iframe[src^="${o}/"]'))\n` +
    `    if (f.contentWindow === e.source) f.height = e.data.height\n` +
    `})\n</script>`
  )
}

// Meldung der Einbettung an die Seite, die sie zeigt (layout/Embed.tsx)
export const HEIGHT_MESSAGE = 'politmap:height'
