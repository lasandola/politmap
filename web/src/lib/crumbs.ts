import type { Lang, LocalizedText } from '../data/types'
import type { Messages } from '../i18n'
import type { Crumb } from '../layout/Breadcrumbs'
import { type CouncilSlug, legislaturePagePath, reportPath, sessionPagePath } from './route.ts'
import { sessionTitle } from './sessions.ts'

// Übergeordnete Seiten eines Rats: die Session oder Legislatur beider Räte, dann die Ratsseite. Ist die
// Ratsseite selbst die aktuelle, steht sie zuletzt (Breadcrumbs zeigt sie dann ohne Link).
export function councilCrumbs(
  lang: Lang,
  m: Messages,
  r: { council: 'NR' | 'SR'; title: LocalizedText; start: string; legislature?: number | null },
  council: CouncilSlug,
  scope: string,
): Crumb[] {
  const name = m.council[r.council]
  if (/^leg\d{2}$/.test(scope)) {
    return [
      { label: m.scope.legislatureN(Number(scope.slice(3))), href: legislaturePagePath(lang, scope.slice(3)) },
      { label: name, href: reportPath(lang, council, scope) },
    ]
  }
  return [
    { label: sessionTitle(r, lang, m), href: sessionPagePath(lang, scope) },
    { label: name, href: reportPath(lang, council, scope) },
  ]
}
