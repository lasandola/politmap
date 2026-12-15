import type { Group, GroupCode, Lang, SessionReport } from '../data/types'
import { pick } from '../i18n'

// Feste Folge der Fraktionen in allen Darstellungen und in beiden Räten (6.12.2026):
// Grüne, SP, GLP, Mitte, FDP, SVP. Reine Darstellung: Achse, Zentrum und Seiten rechnet die
// Pipeline weiter aus den Daten (axisOrder, axisPosition), die Achsengrafik unter «Für
// Fachleute» zeigt die gerechneten Positionen. Die Folge kommt aus dem Export (displayOrder,
// rules.yaml display.group_order ab Regeln 0.10.0); DISPLAY_ORDER ist nur der Rückfall für
// ältere Exporte und muss mit der Konfiguration übereinstimmen.
export const DISPLAY_ORDER: readonly GroupCode[] = ['G', 'S', 'GL', 'BD', 'C', 'CE', 'M-CEB', 'M-E', 'RL', 'V']

type WithDisplayOrder = Pick<SessionReport, 'groups'> & { displayOrder?: GroupCode[] }

export function displayOrderOf(report: WithDisplayOrder): readonly GroupCode[] {
  return report.displayOrder?.length ? report.displayOrder : DISPLAY_ORDER
}

// Fraktionen in der Darstellungsfolge. Fehlt eine Fraktion im Ausschnitt (GLP im Ständerat),
// fällt sie weg; Fraktionen ohne Platz in der Folge stehen dahinter, untereinander nach axisOrder.
export function sortForDisplay(groups: Group[], order: readonly GroupCode[]): Group[] {
  const rank = (code: GroupCode) => {
    const i = order.indexOf(code)
    return i < 0 ? order.length : i
  }
  return [...groups].sort((a, b) => rank(a.code) - rank(b.code) || a.axisOrder - b.axisOrder)
}

// Sortiert wird nur an einer Stelle: beim Laden (lib/compat.ts, inDisplayOrder). Danach liegen
// die Fraktionen eines Berichts in der Darstellungsfolge, und alle Helfer übernehmen die Folge
// von groups, ohne selbst nach DISPLAY_ORDER zu sortieren (Supervision AC1, AE1).
export function orderedGroups(report: Pick<SessionReport, 'groups'>): Group[] {
  return [...report.groups]
}

export function groupColor(code: GroupCode | string): string {
  return `var(--g-${code}, var(--g-other))`
}

export function abbrOf(groups: readonly Pick<Group, 'code' | 'abbr'>[], code: GroupCode, lang: Lang): string {
  const g = groups.find((x) => x.code === code)
  return g ? pick(g.abbr, lang) : code
}

export function abbrs(groups: readonly Pick<Group, 'code' | 'abbr'>[], codes: GroupCode[], lang: Lang): string[] {
  // Folge von groups (beim Laden in Darstellungsfolge gebracht), unbekannte Kürzel hinten
  const index = new Map(groups.map((g, i) => [g.code, i]))
  const rank = (code: GroupCode) => index.get(code) ?? groups.length
  return [...codes].sort((a, b) => rank(a) - rank(b)).map((c) => abbrOf(groups, c, lang))
}
