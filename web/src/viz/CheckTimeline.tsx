import { scaleLinear } from 'd3'
import { type CheckRules, checkMinutes, toMinute } from '../lib/checkState'
import { useWidth } from '../lib/useWidth'

interface Props {
  checks: CheckRules
  sessionTimes: string[]
  now: number | null // Minute des Zürcher Tags, null vor dem Laden im Browser
  sessionDay: boolean // heute Sessionstag: erledigte Prüfungen gefüllt
  graceEnd: number | null // Ende des Nachlaufs in Minuten (kann über Mitternacht liegen)
  label: string
  nowLabel: (t: string) => string
}

const H0 = 6 * 60
const H1 = 24 * 60

// Zeitleiste eines Sessionstags 06–24 Uhr (Tafel DSDaten, 16.12.2026): volle Läufe als Quadrate, Prüfungen
// im Takt als Punkte im Prüffenster, danach der Nachlauf gestrichelt, die Marke «jetzt». D3 nur für die
// Skala, React zeichnet. Farben als Klassen (styles.css, .ct-*), hell und dunkel.
export function CheckTimeline({ checks, sessionTimes, now, sessionDay, graceEnd, label, nowLabel }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>(1040)
  const W = Math.max(280, width)
  const narrow = W < 560
  const pad = narrow ? 14 : 30
  const x = scaleLinear().domain([H0, H1]).range([pad, W - pad])
  const from = toMinute(checks.from)
  const until = toMinute(checks.until)
  const dots = checkMinutes({ checks, sessionTimes })
  const pitch = x(from + checks.intervalMinutes) - x(from)
  const r = Math.max(1.6, Math.min(3.4, pitch * 0.34))
  const graceTo = Math.min(H1, graceEnd != null && graceEnd > until ? graceEnd : until + checks.nightGraceMinutes)
  const yLine = 54
  const fmt = (min: number) => `${String(Math.floor(min / 60)).padStart(2, '0')}:${String(min % 60).padStart(2, '0')}`
  const ticks = narrow ? [6, 12, 18, 24] : [6, 9, 12, 15, 18, 21, 24]
  const nowX = now != null && now >= H0 ? x(now) : null
  return (
    <div ref={ref} className="ct">
      <svg width={W} height={118} viewBox={`0 0 ${W} 118`} role="img" aria-label={label}>
        <rect className="ct-window" x={x(from)} y={40} width={x(until) - x(from)} height={28} rx={6} />
        <rect className="ct-grace" x={x(until)} y={40} width={Math.max(0, x(graceTo) - x(until))} height={28} rx={6} />
        <line className="ct-line" x1={pad} x2={W - pad} y1={yLine} y2={yLine} />
        {dots.map((t) => (
          <circle key={t} className={sessionDay && now != null && t <= now ? 'ct-dot is-done' : 'ct-dot'} cx={x(t)} cy={yLine} r={r} />
        ))}
        {sessionTimes.map((t) => {
          const cx = x(toMinute(t))
          return (
            <g key={t}>
              <rect className="ct-full" x={cx - 9} y={yLine - 9} width={18} height={18} rx={5} />
              <text className="ct-run" x={cx} y={30} textAnchor="middle">
                {t}
              </text>
            </g>
          )
        })}
        {nowX != null && (
          <g className="ct-now">
            <line x1={nowX} x2={nowX} y1={14} y2={90} />
            <text x={nowX > W - 120 ? nowX - 6 : nowX + 6} y={18} textAnchor={nowX > W - 120 ? 'end' : 'start'}>
              {nowLabel(fmt(now as number))}
            </text>
          </g>
        )}
        {ticks.map((h) => (
          <text key={h} className="ct-tick" x={x(h * 60)} y={108} textAnchor="middle">
            {String(h).padStart(2, '0')}
          </text>
        ))}
      </svg>
    </div>
  )
}
