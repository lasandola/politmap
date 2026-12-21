import { scaleLinear } from 'd3'
import { type CheckRules, type WeekDay, checkMinutes, toHhmm, toMinute } from '../lib/checkState'
import { useWidth } from '../lib/useWidth'

export interface DayPlan {
  kind: 'day'
  checks: CheckRules | null // null: nur volle Läufe, ohne Prüffenster, Punkte und Nachlauf
  sessionTimes: string[]
  sessionDay: boolean // heute Sessionstag: vergangene Prüftermine gefüllt
  graceEnd: number | null // Ende des Nachlaufs in Minuten (kann über Mitternacht liegen)
}

export interface WeekPlan {
  kind: 'week'
  days: (WeekDay & { weekday: string; date: string })[]
  today: string
  next: { day: string; time: string } | null
  nextLabel: (t: string) => string
}

interface Props {
  plan: DayPlan | WeekPlan
  now: number | null // Minute des Zürcher Tags, null vor dem Laden im Browser
  label: string
  nowLabel: (t: string) => string
}

// Zeilen der Grafik, in beiden Achsen gleich (kein Sprung beim Wechsel). «jetzt» steht allein zuoberst,
// die Uhrzeiten unter dem Band: so überdecken sie einander auch bei einem Lauf zur selben Zeit nicht.
const H = 118
const Y_NOW = 13
const Y_BAND = 34
const H_BAND = 28
const Y_LINE = Y_BAND + H_BAND / 2
const Y_TIME = 80
const Y_AXIS = 101

const H0 = 6 * 60
const H1 = 24 * 60

const textWidth = (s: string) => s.length * 8.4 // Schätzung für 14 px fett, eher zu breit
// Mitte eines Textes, so dass er in der Grafik bleibt
const fit = (x: number, s: string, W: number) => Math.max(textWidth(s) / 2, Math.min(W - textWidth(s) / 2, x))

// Abrufplan der Seite Daten (Tafel DSDaten, 16.12.2026; Ansichten nach Zustand 21.12.2026): Tagesachse
// 06–24 Uhr oder Wochenachse über acht Tage. D3 nur für die Skala, React zeichnet. Farben als Klassen
// (styles.css, .ct-*), hell und dunkel.
export function CheckTimeline({ plan, now, label, nowLabel }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>(1040)
  const W = Math.max(220, width)
  return (
    <div ref={ref} className="ct">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {plan.kind === 'week' ? <Week plan={plan} W={W} now={now} nowLabel={nowLabel} /> : <Day plan={plan} W={W} now={now} nowLabel={nowLabel} />}
      </svg>
    </div>
  )
}

function Now({ x, text, W }: { x: number; text: string; W: number }) {
  return (
    <g className="ct-now">
      <line x1={x} x2={x} y1={Y_NOW + 5} y2={Y_BAND + H_BAND + 4} />
      <text x={fit(x, text, W)} y={Y_NOW} textAnchor="middle">
        {text}
      </text>
    </g>
  )
}

function Run({ x, size, next = false }: { x: number; size: number; next?: boolean }) {
  const ring = size + 8
  return (
    <>
      {next && <rect className="ct-next" x={x - ring / 2} y={Y_LINE - ring / 2} width={ring} height={ring} rx={ring * 0.3} />}
      <rect className="ct-full" x={x - size / 2} y={Y_LINE - size / 2} width={size} height={size} rx={size * 0.28} />
    </>
  )
}

function Day({ plan, W, now, nowLabel }: { plan: DayPlan; W: number; now: number | null; nowLabel: Props['nowLabel'] }) {
  const { checks, sessionTimes, sessionDay, graceEnd } = plan
  const narrow = W < 560
  const pad = narrow ? 14 : 30
  const x = scaleLinear().domain([H0, H1]).range([pad, W - pad])
  const ticks = narrow ? [6, 12, 18, 24] : [6, 9, 12, 15, 18, 21, 24]
  const window = () => {
    if (!checks) return null
    const from = toMinute(checks.from)
    const until = toMinute(checks.until)
    const r = Math.max(1.6, Math.min(3.4, (x(from + checks.intervalMinutes) - x(from)) * 0.34))
    const graceTo = Math.min(H1, graceEnd != null && graceEnd > until ? graceEnd : until + checks.nightGraceMinutes)
    return {
      bands: (
        <>
          <rect className="ct-window" x={x(from)} y={Y_BAND} width={x(until) - x(from)} height={H_BAND} rx={6} />
          <rect className="ct-grace" x={x(until)} y={Y_BAND} width={Math.max(0, x(graceTo) - x(until))} height={H_BAND} rx={6} />
        </>
      ),
      dots: checkMinutes({ checks, sessionTimes }).map((t) => (
        <circle key={t} className={sessionDay && now != null && t <= now ? 'ct-dot is-done' : 'ct-dot'} cx={x(t)} cy={Y_LINE} r={r} />
      )),
    }
  }
  const win = window()
  return (
    <>
      {win?.bands}
      <line className="ct-line" x1={pad} x2={W - pad} y1={Y_LINE} y2={Y_LINE} />
      {win?.dots}
      {sessionTimes.map((t) => (
        <g key={t}>
          <Run x={x(toMinute(t))} size={18} />
          <text className="ct-run" x={x(toMinute(t))} y={Y_TIME} textAnchor="middle">
            {t}
          </text>
        </g>
      ))}
      {now != null && now >= H0 && <Now x={x(now)} text={nowLabel(toHhmm(now))} W={W} />}
      {ticks.map((h) => (
        <text key={h} className="ct-tick" x={x(h * 60)} y={Y_AXIS} textAnchor="middle">
          {String(h).padStart(2, '0')}
        </text>
      ))}
    </>
  )
}

// Woche: je Tag eine Spalte, darin die Zürcher Uhrzeit (jeder Tag gleich breit, auch bei der
// Zeitumstellung). Wöchentliche Läufe gross mit Uhrzeit, Läufe an und nach Sessionstagen klein.
function Week({ plan, W, now, nowLabel }: { plan: WeekPlan; W: number; now: number | null; nowLabel: Props['nowLabel'] }) {
  const { days, today, next, nextLabel } = plan
  const pad = 4
  const x = scaleLinear().domain([0, days.length]).range([pad, W - pad])
  const col = x(1) - x(0)
  const tight = col < 46
  const at = (i: number, minute: number) => x(i + minute / 1440)
  const ti = days.findIndex((d) => d.day === today)

  const runs = days.flatMap((d, i) =>
    d.runs.map((r, k) => {
      const before = d.runs[k - 1]
      const isNext = d.day === next?.day && r.time === next.time
      return { ...r, day: d.day, x: at(i, toMinute(r.time)), gap: before ? ((toMinute(r.time) - toMinute(before.time)) / 1440) * col : col, isNext }
    }),
  )
  // Kleine Quadrate alle gleich gross, so dass auch die nächstgelegenen Läufe getrennt bleiben
  const small = Math.max(4, Math.min(12, 0.78 * Math.min(col, ...runs.map((r) => r.gap))))
  const nextRun = runs.find((r) => r.isNext)
  // Mit Wort nur, wenn es in die eigene Spalte passt: sonst ragt es in den Vortag und liest sich als dessen Lauf
  const nextLong = nextRun ? nextLabel(nextRun.time) : ''
  const nextText = textWidth(nextLong) <= col ? nextLong : (nextRun?.time ?? '')
  const inCol = textWidth(nextText) <= col
  const nextCol = days.findIndex((d) => d.day === next?.day)
  const nextX = !nextRun ? 0 : inCol ? x(nextCol) + fit(nextRun.x - x(nextCol), nextText, col) : fit(nextRun.x, nextText, W)
  const labels = runs
    .filter((r) => r.isNext || r.kind === 'weekly')
    .map((r) => (r.isNext ? { r, text: nextText, x: nextX } : { r, text: r.time, x: fit(r.x, r.time, W) }))
    // Der nächste Lauf geht vor: eine Uhrzeit, die ihn berühren würde, fällt weg
    .filter((l) => l.r.isNext || !nextRun || Math.abs(l.x - nextX) > (textWidth(l.text) + textWidth(nextText)) / 2 + 6)

  // Aufeinanderfolgende Sessionstage als ein Band
  const bands: [number, number][] = []
  days.forEach((d, i) => {
    if (!d.sessionDay) return
    const last = bands.at(-1)
    if (last && last[1] === i) last[1] = i + 1
    else bands.push([i, i + 1])
  })

  return (
    <>
      {ti >= 0 && <rect className="ct-today" x={x(ti)} y={Y_BAND - 8} width={col} height={H - Y_BAND + 8} rx={8} />}
      {bands.map(([a, b]) => (
        <rect key={a} className="ct-window is-days" x={x(a)} y={Y_BAND} width={x(b) - x(a)} height={H_BAND} rx={6} />
      ))}
      <line className="ct-line" x1={pad} x2={W - pad} y1={Y_LINE} y2={Y_LINE} />
      {days.slice(1).map((d, i) => (
        <line key={d.day} className="ct-line ct-sep" x1={x(i + 1)} x2={x(i + 1)} y1={Y_LINE - 6} y2={Y_LINE + 6} />
      ))}
      {runs.map((r) => (
        <Run key={`${r.day} ${r.time}`} x={r.x} size={r.kind === 'weekly' ? 18 : small} next={r.isNext} />
      ))}
      {labels.map((l) => (
        <text key={l.r.day} className="ct-run" x={l.x} y={Y_TIME} textAnchor="middle">
          {l.text}
        </text>
      ))}
      {now != null && ti >= 0 && <Now x={at(ti, now)} text={nowLabel(toHhmm(now))} W={W} />}
      {days.map((d, i) => (
        <text key={d.day} className={`ct-tick${i === ti ? ' is-today' : ''}${tight ? ' is-tight' : ''}`} x={x(i + 0.5)} y={Y_AXIS - 3} textAnchor="middle">
          {d.weekday}
          {/* Schmal steht der Monat nur am Rand der Woche */}
          <tspan x={x(i + 0.5)} dy={15}>
            {tight && i > 0 && i < days.length - 1 ? (d.date.match(/^\d+\.?/)?.[0] ?? d.date) : d.date}
          </tspan>
        </text>
      ))}
    </>
  )
}
