import { usePages } from '../../i18n/pages'

// Agreement-Index nach Hix, Noury und Roland (2005) als Formel, gesetzt in HTML
export function AgreementFormula() {
  const c = usePages().method.cohesion.more
  const { yes: J, no: N, abstain: E } = c.letters
  const max = `max(${J}, ${N}, ${E})`
  return (
    <div className="formula" role="img" aria-label={c.formulaLabel}>
      <span className="formula-lhs">AI =</span>
      <span className="frac" aria-hidden="true">
        <span className="frac-num">
          {max} − 0,5 · ({J} + {N} + {E} − {max})
        </span>
        <span className="frac-den">
          {J} + {N} + {E}
        </span>
      </span>
    </div>
  )
}
