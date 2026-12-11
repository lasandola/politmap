import { useI18n } from '../i18n'

// Legende des Sessionsteppichs: Mehrheitstyp, Schlüsselabstimmung, gefiltert
export function CarpetLegend() {
  const { m } = useI18n()
  const items = [
    ['cross', m.carpet.legendCross],
    ['one', m.carpet.legendOne],
    ['undetermined', m.carpet.legendUndetermined],
    ['key', m.carpet.legendKey],
    ['filtered', m.carpet.legendFiltered],
  ] as const
  return (
    <div className="legend">
      {items.map(([k, label]) => (
        <div key={k} className="legend-item">
          <span className={`swatch ${k}`} aria-hidden="true" />
          <span>{label}</span>
        </div>
      ))}
    </div>
  )
}
