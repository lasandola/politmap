// Ansichten des Editors und ihre Adressen: Seitentexte unter /de/ (die Website), KI-Texte unter
// /de/ki-texte/ (Dashboard). Auf dem Hosting mit /redaktion/ davor.
export type View = 'seiten' | 'ki'

const BASE = import.meta.env.BASE_URL

export function viewPath(v: View): string {
  return v === 'ki' ? `${BASE}de/ki-texte/` : `${BASE}de/`
}

export function viewOf(pathname: string): View {
  return /^\/(de|fr|it)\/ki-texte\/?$/.test(`/${pathname.slice(BASE.length)}`) ? 'ki' : 'seiten'
}
