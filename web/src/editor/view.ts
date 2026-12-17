// Ansichten des Editors und ihre Adressen: Seitentexte unter /de/ (die Website), KI-Texte unter
// /de/ki-texte/ (Dashboard), Status unter /de/status/ (Betrieb, M18). Auf dem Hosting mit
// /redaktion/ davor.
export type View = 'seiten' | 'ki' | 'status'

const BASE = import.meta.env.BASE_URL

export function viewPath(v: View): string {
  return v === 'ki' ? `${BASE}de/ki-texte/` : v === 'status' ? `${BASE}de/status/` : `${BASE}de/`
}

export function viewOf(pathname: string): View {
  const m = /^\/(de|fr|it)\/(ki-texte|status)\/?$/.exec(`/${pathname.slice(BASE.length)}`)
  return m?.[2] === 'ki-texte' ? 'ki' : m?.[2] === 'status' ? 'status' : 'seiten'
}
