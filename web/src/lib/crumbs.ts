import type { Lang, LocalizedText } from '../data/types'
import type { Messages } from '../i18n'
import type { Crumb } from '../layout/Breadcrumbs'
import { type CouncilSlug, reportPath, sessionPagePath } from './route'
import { sessionTitle } from './sessions'

// Übergeordnete Seiten eines Rats: bei einer Session die Session beider Räte und die Ratsseite,
// bei einer Legislatur deren Ratsseite. Ist die Ratsseite selbst die aktuelle, steht sie zuletzt.
export function councilCrumbs(
  lang: Lang,
  m: Messages,
  r: { council: 'NR' | 'SR'; title: LocalizedText; start: string; legislature?: number | null },
  council: CouncilSlug,
  scope: string,
): Crumb[] {
  const name = m.council[r.council]
  if (/^leg\d{2}$/.test(scope)) return [{ label: m.crumbs.report(name, m.scope.legislatureN(Number(scope.slice(3)))), href: reportPath(lang, council, scope) }]
  return [
    { label: sessionTitle(r, lang, m), href: sessionPagePath(lang, scope) },
    { label: name, href: reportPath(lang, council, scope) },
  ]
}
