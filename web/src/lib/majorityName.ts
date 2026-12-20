import type { Group, GroupCode, Lang } from '../data/types'

// Sichtbarer Name einer Mehrheit, der mit dem Unterschied beginnt (Tafel MehrheitLesen, 20.12.2026):
// Fehlen weniger Fraktionen, als dabei sind, heisst es «Alle ausser SVP», sonst wie bisher die
// Fraktionen der Mehrheit. «Alle» sind die Fraktionen von groups im Ausschnitt (ohne Fraktionslose
// und ausgeschlossene Fraktionen; im Ständerat ohne GLP). Gleichstand, keine fehlende Fraktion, eine
// leere Mehrheit oder ein Kürzel ausserhalb von groups: die Fraktionen der Mehrheit. Reine Darstellung,
// keine Rechnung. Texte für Leseprogramme nennen weiter die ganze Zusammensetzung (usePatternText).
// Ohne Laufzeit-Abhängigkeiten, für die Node-Tests (scripts/majorityName.test.mjs).

export type MajorityNaming = { kind: 'members'; codes: GroupCode[] } | { kind: 'except'; missing: GroupCode[] }

export function majorityNaming(groups: readonly Pick<Group, 'code'>[], majority: readonly GroupCode[]): MajorityNaming {
  const all = groups.map((g) => g.code)
  const inScope = majority.length > 0 && majority.every((c) => all.includes(c))
  if (!inScope) return { kind: 'members', codes: [...majority] }
  const present = all.filter((c) => majority.includes(c))
  const missing = all.filter((c) => !majority.includes(c))
  return missing.length > 0 && missing.length < present.length ? { kind: 'except', missing } : { kind: 'members', codes: [...majority] }
}

// Ausschnitt des Katalogs, den der Name braucht (i18n/de.ts, majorityName)
export interface MajorityNameMessages {
  locale: string
  majorityName: {
    except: (names: string[], join: (xs: string[]) => string) => string
    exceptInline: (names: string[], join: (xs: string[]) => string) => string
  }
}

function abbrIn(groups: readonly Pick<Group, 'code' | 'abbr'>[], code: GroupCode, lang: Lang): string {
  const g = groups.find((x) => x.code === code)
  return g ? (g.abbr[lang] ?? g.abbr.de) : code
}

// Name als Text. inline: für die Mitte eines Satzes («… bildeten alle ausser SVP die Mehrheit»).
// Kürzel in der Folge von groups (beim Laden in Darstellungsfolge gebracht), unbekannte hinten.
export function majorityName(
  groups: readonly Pick<Group, 'code' | 'abbr'>[],
  majority: readonly GroupCode[],
  lang: Lang,
  m: MajorityNameMessages,
  inline = false,
): string {
  return nameOf(groups, majority, majorityNaming(groups, majority), lang, m, inline)
}

// Name der Mehrheit einer einzelnen Abstimmung. Dort heisst «Alle ausser SVP», dass die SVP dagegen
// stimmte: Nur wenn jede fehlende Fraktion in against steht (Seite «out», gegen die Mehrheit), gilt der
// Name, der mit dem Unterschied beginnt. Ist eine fehlende Fraktion gespalten, enthalten, abwesend oder
// ohne Angabe (against null), die Fraktionen der Mehrheit. Für Musterlisten (Mengen über viele
// Abstimmungen) gilt majorityName: Dort heisst fehlen nur «nicht in der Mehrheit» (docs/methode.md).
export function voteMajorityName(
  groups: readonly Pick<Group, 'code' | 'abbr'>[],
  majority: readonly GroupCode[],
  against: readonly GroupCode[] | null,
  lang: Lang,
  m: MajorityNameMessages,
  inline = false,
): string {
  const naming = majorityNaming(groups, majority)
  const allAgainst = naming.kind === 'except' && against != null && naming.missing.every((c) => against.includes(c))
  return nameOf(groups, majority, allAgainst ? naming : { kind: 'members', codes: [...majority] }, lang, m, inline)
}

function nameOf(
  groups: readonly Pick<Group, 'code' | 'abbr'>[],
  majority: readonly GroupCode[],
  naming: MajorityNaming,
  lang: Lang,
  m: MajorityNameMessages,
  inline: boolean,
): string {
  const join = (xs: string[]) => new Intl.ListFormat(m.locale, { type: 'conjunction' }).format(xs)
  if (naming.kind === 'except') {
    const names = naming.missing.map((c) => abbrIn(groups, c, lang))
    return (inline ? m.majorityName.exceptInline : m.majorityName.except)(names, join)
  }
  const index = new Map(groups.map((g, i) => [g.code, i]))
  const rank = (c: GroupCode) => index.get(c) ?? groups.length
  return join([...majority].sort((a, b) => rank(a) - rank(b)).map((c) => abbrIn(groups, c, lang)))
}
