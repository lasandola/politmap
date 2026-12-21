import { type ReactNode, useMemo } from 'react'
import type { AggregateHead, BusinessStation, SessionHead } from '../data/types'
import { useI18n } from '../i18n'
import { displayOrderOf } from '../lib/groups'
import { introHall } from '../lib/intro'
import { mergeSessions } from '../lib/nuggets'
import { seatsSourceOf } from '../lib/seatsSource'
import { type IndexedSession, sessionAtSameTime, sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { FraktionFigure, KommissionFigure, LegislaturFigure, Nugget, RaeteFigure, SessionFigure } from './Nugget'

// Häppchen mit Daten aus den Rats-Indexen oder den Köpfen beider Räte. Eigene Bausteine, damit die
// Seiten nur eine Zeile brauchen. Die Pille steht sofort da und fällt erst weg, wenn die Daten sicher
// fehlen (kein Springen beim Laden). Dateien, die nur das Bild braucht, laden erst beim Öffnen: Die
// Hooks stehen dazu im Bild, nicht in der Seite. Nie ein erfundenes Bild.

// Platzhalter in der offenen Karte, bis die Daten da sind
const Wait = () => <div className="nug-wait" aria-busy="true" />

// «Was ist eine Session?» auf der Session beider Räte: Sessionen beider Indexe vereint. Fehlt der Index
// eines Rats, nur die des anderen; ohne die Session im Index kein Häppchen.
export function SessionNugget({ sessionId }: { sessionId: number | string }) {
  const nr = useCouncilIndex('nr')
  const sr = useCouncilIndex('sr')
  const loading = nr === undefined || sr === undefined
  const sessions = useMemo(() => mergeSessions(nr?.legislatures.flatMap((l) => l.sessions) ?? [], sr?.legislatures.flatMap((l) => l.sessions) ?? []), [nr, sr])
  const id = String(sessionId)
  if (!loading && !sessions.some((s) => s.id === id)) return null
  return <Nugget id="session" figure={() => (loading ? <Wait /> : <SessionFigure sessions={sessions} shownId={id} council={nr && sr ? 'both' : nr ? 'NR' : 'SR'} />)} />
}

// «Was ist eine Legislatur?» auf der Legislaturseite eines Rats: nur dessen Sessionen
export function LegislaturNugget({ council, legislature }: { council: 'NR' | 'SR'; legislature: number | null | undefined }) {
  const index = useCouncilIndex(council === 'SR' ? 'sr' : 'nr')
  const leg = index?.legislatures.find((l) => l.number === legislature)
  if (index !== undefined && !leg) return null
  return (
    <Nugget
      id="legislatur"
      figure={() => (leg ? <LegislaturFigure number={leg.number} from={leg.from} sessions={leg.sessions} council={council} final={leg.status === 'final'} /> : <Wait />)}
    />
  )
}

// Dasselbe auf der Legislatur beider Räte: Sessionen vereint; abgeschlossen erst, wenn es beide sind
export function LegislaturBothNugget({ legislature }: { legislature: number }) {
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const loading = nrIndex === undefined || srIndex === undefined
  const nr = nrIndex?.legislatures.find((l) => l.number === legislature)
  const sr = srIndex?.legislatures.find((l) => l.number === legislature)
  const sessions = useMemo(() => mergeSessions(nr?.sessions ?? [], sr?.sessions ?? []), [nr, sr])
  const legs = [nr, sr].filter((l) => l !== undefined)
  if (!loading && !legs.length) return null
  const from = legs.map((l) => l.from).sort()[0]
  return (
    <Nugget
      id="legislatur"
      figure={() =>
        loading ? (
          <Wait />
        ) : (
          <LegislaturFigure number={legislature} from={from} sessions={sessions} council={nr && sr ? 'both' : nr ? 'NR' : 'SR'} final={legs.every((l) => l.status === 'final')} />
        )
      }
    />
  )
}

// «Warum gibt es zwei Räte?» auf der Session beider Räte: Sitze aus den Köpfen der beiden Berichte
// dieser Session (councilSeats). Fehlt ein Bericht oder Kopf, kein Häppchen.
export function RaeteNugget({ nr, sr }: { nr: string | null | undefined; sr: string | null | undefined }) {
  const { lang, m } = useI18n()
  const a = useReportHead(nr ?? null)
  const b = useReportHead(sr ?? null)
  if (!a || !b || a.state === 'error' || b.state === 'error') return null
  const figure = (): ReactNode => {
    if (a.state !== 'ready' || b.state !== 'ready') return <Wait />
    const seatsNote = m.intro.seatsAsOf([...new Set([a.data, b.data].map((r) => sessionTitle(r, lang, m)))].join(', '))
    return <RaeteFigure nr={a.data.councilSeats.total} sr={b.data.councilSeats.total} seatsNote={seatsNote} />
  }
  return <Nugget id="raete" figure={figure} />
}

type At = Pick<IndexedSession, 'id' | 'start'>

// Kopf eines Rats: der Bericht id, sonst seine Session zur selben Zeit wie at. title: Session, aus der
// die Sitze stammen (seatsSourceOf), für «Sitze: Stand …». null: fehlt sicher; undefined: lädt.
function useCouncilHead(council: 'nr' | 'sr', id: string | null, at: At | null): { head: SessionHead; title: string } | null | undefined {
  const { lang, m } = useI18n()
  const index = useCouncilIndex(council)
  const load = useReportHead(id ?? (at ? (sessionAtSameTime(index, at)?.id ?? null) : null))
  if (index === undefined || load?.state === 'loading') return undefined
  if (load?.state !== 'ready') return null
  const from = seatsSourceOf(load.data)
  const source = from ? index?.legislatures.flatMap((l) => l.sessions).find((s) => s.id === from) : undefined
  return { head: load.data, title: sessionTitle(source ?? load.data, lang, m) }
}

// «Sitze: Stand …»: eine Session, wenn beide Räte denselben Stand haben, sonst je Rat
function useSeatsNote() {
  const { m } = useI18n()
  return (parts: { council: 'NR' | 'SR'; title: string }[]) =>
    m.intro.seatsAsOf(new Set(parts.map((p) => p.title)).size === 1 ? parts[0].title : parts.map((p) => `${m.council[p.council]} ${p.title}`).join(', '))
}

interface FraktionPlace {
  report: Pick<SessionHead | AggregateHead, 'council' | 'groups' | 'councilSeats' | 'displayOrder'>
  at: At | null // Session, zu deren Zeit die Sitze des anderen Rats gelten
  seatsTitle: string // Session, aus der die Sitze des Berichts stammen
}

// «Was ist eine Fraktion?» auf den Seiten eines Rats, mit den Halbrunden beider Räte wie auf der
// Startseite. Fehlen die Daten des anderen Rats, nur der eigene.
export function FraktionNugget(place: FraktionPlace) {
  const { lang } = useI18n()
  if (!introHall(place.report, lang)) return null
  return <Nugget id="fraktion" figure={() => <FraktionBoth {...place} />} />
}

function FraktionBoth({ report, at, seatsTitle }: FraktionPlace) {
  const { lang } = useI18n()
  const seatsNote = useSeatsNote()
  const other = useCouncilHead(report.council === 'NR' ? 'sr' : 'nr', null, at)
  const halls = useMemo(
    () => [introHall(report, lang), other ? introHall(other.head, lang) : null].filter((h) => h !== null).sort((a, b) => a.council.localeCompare(b.council)),
    [report, other?.head, lang], // eslint-disable-line react-hooks/exhaustive-deps
  )
  if (other === undefined) return <Wait />
  const note = seatsNote(halls.map((h) => ({ council: h.council, title: h.council === report.council || !other ? seatsTitle : other.title })))
  return <FraktionFigure halls={halls} order={displayOrderOf(report)} seatsNote={note} />
}

// «Was macht eine Kommission?» auf der Geschäftsseite: Ratsgrössen aus der jüngsten Station je Rat;
// hatte ein Rat noch keine, aus seiner Session zur selben Zeit. Fehlt ein Rat, nur der Text.
export function KommissionNugget({ stations }: { stations: readonly BusinessStation[] }) {
  if (!stations.length) return null
  return <Nugget id="kommission" figure={() => <KommissionBoth stations={stations} />} />
}

function KommissionBoth({ stations }: { stations: readonly BusinessStation[] }) {
  const seatsNote = useSeatsNote()
  const last = stations[stations.length - 1]
  const at = { id: last.report, start: last.start }
  const idOf = (c: 'nr' | 'sr') => stations.filter((s) => s.council === c).at(-1)?.report ?? null
  const nr = useCouncilHead('nr', idOf('nr'), at)
  const sr = useCouncilHead('sr', idOf('sr'), at)
  if (nr === undefined || sr === undefined) return <Wait />
  if (!nr || !sr) return null
  return (
    <KommissionFigure
      nr={nr.head.councilSeats.total}
      sr={sr.head.councilSeats.total}
      seatsNote={seatsNote([
        { council: 'NR', title: nr.title },
        { council: 'SR', title: sr.title },
      ])}
    />
  )
}
