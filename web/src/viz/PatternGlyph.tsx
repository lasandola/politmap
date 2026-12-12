import type { Group, GroupCode } from '../data/types'
import { pick, useI18n } from '../i18n'
import { groupColor } from '../lib/groups'

// Musterzeichen (neue Vision): eine Spalte pro Fraktion in der festen Folge. Oben gefüllt, wer zur
// Mehrheit gehörte, unten gefüllt alle übrigen (dagegen, gespalten oder abwesend). Leere Plätze
// tragen nur einen feinen Rand. Die Farbe trägt nur die Fraktion, nie eine Wertung; ein Zentrum
// ist nicht markiert. Der Text daneben nennt die Fraktionen, darum ist das Zeichen dekorativ.

// intro: Tafel 6 des Intros (Kürzel immer dabei, Grösse je Bildschirmform in styles.css)
type Size = 'head' | 'row' | 'mini' | 'intro'

interface Props {
  groups: readonly Pick<Group, 'code' | 'abbr'>[] // in Darstellungsfolge
  majority: GroupCode[]
  size?: Size
  // Kürzel unter den Spalten (Kopf der Bilanz), weil FDP und SVP nur über die Farbe kaum zu trennen sind
  labels?: boolean
  // Nur die obere Zeile (Seite der Mehrheit auf der Startseite): gefüllt die Fraktionen einer Seite,
  // ohne untere Zeile, weil die übrigen dort nicht «nicht in der Mehrheit» bedeuten. Leere Zellen mit
  // kräftigerem Rand (--cell-line), weil ohne zweite Zeile nur der Rand die Fraktion als Platz zeigt
  oneRow?: boolean
}

export function PatternGlyph({ groups, majority, size = 'row', labels = false, oneRow = false }: Props) {
  const { lang } = useI18n()
  const cols = { gridTemplateColumns: `repeat(${groups.length}, auto)` }
  const cell = (code: GroupCode, on: boolean) => (
    <span key={code} className={on ? 'pg-cell on' : 'pg-cell'} style={on ? { background: groupColor(code) } : undefined} />
  )
  return (
    <span className={`pglyph pg-${size}${oneRow ? ' pg-one' : ''}`} aria-hidden="true" style={cols}>
      {groups.map((g) => cell(g.code, majority.includes(g.code)))}
      {!oneRow && <span className="pg-line" style={{ gridColumn: `1 / span ${groups.length}` }} />}
      {!oneRow && groups.map((g) => cell(g.code, !majority.includes(g.code)))}
      {labels &&
        groups.map((g) => (
          <span key={`l-${g.code}`} className="pg-label">
            {pick(g.abbr, lang)}
          </span>
        ))}
    </span>
  )
}
