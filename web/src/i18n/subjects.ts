// Feste Formeln für den Gegenstand einer Abstimmung, in den drei Sprachen der Oberfläche.
//
// Die Schnittstelle liefert den Gegenstand nicht übersetzt: Er steht in der Sprache, in der ihn die
// Parlamentsdienste erfasst haben, und ist in der deutschen, französischen und italienischen Antwort
// gleich (z. B. «Vote sur le postulat» auch in der deutschen). Ist der Gegenstand genau eine dieser
// Formeln (gross/klein, Leerzeichen, Apostroph und Schlusspunkt egal), zeigt die Website die Formel in
// der Sprache der Seite. Jeder andere Gegenstand bleibt im Wortlaut der Quelle, nur das diktierte Wort
// «römisch» vor einer römischen Zahl fällt weg (plainNumeral). Ändert keine Zahl:
// Rohdaten, Export und Abstimmungstyp (rules.yaml vote_types) rechnen mit dem Wortlaut der Quelle.
//
// Motion, Postulat, Einigungskonferenz und Rückweisung kommen in den Rohdaten auf Deutsch und auf
// Französisch als Gegenstand vor, die übrigen nur auf Deutsch; `also` sind weitere Schreibweisen aus den
// Rohdaten. Die übrigen fr-Formeln und alle it-Formeln sind Wortlaut der Oberfläche mit den amtlichen
// Begriffen (Geschäftstypen der Schnittstelle), weil die Quelle sie nicht erfasst.

import type { Lang } from '../data/types'

export interface SubjectFormula {
  de: string
  fr: string
  it: string
  also?: string[]
}

export const SUBJECT_FORMULAS: SubjectFormula[] = [
  {
    de: 'Abstimmung über die Motion',
    fr: 'Vote sur la motion',
    it: 'Votazione sulla mozione',
  },
  {
    de: 'Abstimmung über das Postulat',
    fr: 'Vote sur le postulat',
    it: 'Votazione sul postulato',
  },
  {
    de: 'Abstimmung über das Eintreten',
    fr: 'Vote sur l’entrée en matière',
    it: 'Votazione sull’entrata in materia',
    also: ['Abstimmung über Eintreten', 'Abstimmung zum Eintreten'],
  },
  {
    de: 'Abstimmung über die Petition',
    fr: 'Vote sur la pétition',
    it: 'Votazione sulla petizione',
  },
  {
    de: 'Abstimmung über die Standesinitiative',
    fr: 'Vote sur l’initiative cantonale',
    it: 'Votazione sull’iniziativa cantonale',
    also: ['Abstimmung über die Kt. Iv.', 'Abstimmung über die Kt.Iv.'],
  },
  {
    de: 'Abstimmung über die parlamentarische Initiative',
    fr: 'Vote sur l’initiative parlementaire',
    it: 'Votazione sull’iniziativa parlamentare',
    also: ['Abstimmung über die pa. Iv.', 'Abstimmung über die Pa.Iv.'],
  },
  {
    de: 'Abstimmung über den Antrag der Einigungskonferenz',
    fr: 'Vote sur la proposition de la Conférence de conciliation',
    it: 'Votazione sulla proposta della Conferenza di conciliazione',
    also: ['Abstimmung über den Antrag der EK'],
  },
  {
    de: 'Abstimmung über die Dringlichkeitsklausel',
    fr: 'Vote sur la clause d’urgence',
    it: 'Votazione sulla clausola d’urgenza',
  },
  {
    de: 'Abstimmung über die Rückweisung an den Bundesrat',
    fr: 'Renvoi au Conseil fédéral',
    it: 'Rinvio al Consiglio federale',
    also: ['Abstimmung über Rückweisung an den BR', 'Renvoi au CF'],
  },
]

export const formulaKey = (s: string) =>
  s.toLowerCase().replace(/[’`]/g, "'").replace(/\s+/g, ' ').trim().replace(/[\s.]+$/, '')

const FORMULAS = new Map<string, SubjectFormula>()
for (const f of SUBJECT_FORMULAS) {
  for (const s of [f.de, f.fr, f.it, ...(f.also ?? [])]) FORMULAS.set(formulaKey(s), f)
}

// Die Quelle schreibt bei Ziffern teils das gesprochene Wort mit («Ziffer römisch IIa», «Chiff. rom. I»,
// «Chiffre romain II»). Amtliches Bulletin und Entwurf schreiben «Ziff. IIa»: Das Wort fällt weg, wenn
// direkt eine römische Zahl folgt, sonst bleibt der Wortlaut.
const NUMERAL_WORD = /(?<!\p{L})([Zz]iff(?:ern?|\.)?|[Cc]h(?:iff(?:res?|\.)?|\.))\s+(?:[Rr]ömisch|[Rr]omains?|[Rr]om\.?)\s+(?=[IVX]+(?:bis|ter|quater|[a-z]{1,2})?(?![\p{L}\d]))/gu
export function plainNumeral(s: string): string {
  return s.replace(NUMERAL_WORD, '$1 ')
}

// Gegenstand einer festen Formel in der Sprache der Seite, jeder andere nur ohne «römisch». Nach
// subjectText oder shownSubject anwenden: Ob ein Gegenstand nur den Typ nennt, prüfen die Typmuster
// (rules.yaml vote_types) am Wortlaut der Quelle.
export function localSubject(subject: string, lang: Lang): string {
  return FORMULAS.get(formulaKey(subject))?.[lang] ?? plainNumeral(subject)
}
