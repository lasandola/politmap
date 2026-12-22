import type { BusinessAcross, CouncilKey, StandEntry, VoteSummary } from '../data/types'
import { formatDay, useI18n } from '../i18n'
import { PageSection } from '../components/PageSection'
import { standEntries, vorlagenOf } from '../lib/compat'
import { decisionClasses, draftsOf, inCouncils, stepOfVote, stepsOf } from '../lib/reise'
import { zurichDay } from '../lib/schedule'
import { type Sides, type StandHeadline, type StandSign, mandateStatus, sidesOfDraft, standClasses, standCounts, standLine, standOf, standSentence, standSign, standSubject, standWord } from '../lib/stand'
import { DraftSteps } from './Reise'

// Stand heute je Vorlage und Vorstoss (Entwurf «Stand heute», 22.12.2026): Zeichen mit Wort auf der Karte der
// Vorlage, Kopfkarte des Geschäfts, Abschnitt der Abstimmung und Zeile der Abstimmungsliste. Wortlaut und
// Zuordnung nur aus lib/stand.ts. Das Zeichen ist Schmuck, das Wort steht immer daneben.

const PATHS: Record<StandSign, React.ReactNode> = {
  ok: <path d="M3.5 8.5l3 3 6-7" />,
  open: (
    <>
      <circle cx="8" cy="8" r="6.2" strokeWidth="1.6" />
      <path d="M8 4.8V8l2.2 1.5" strokeWidth="1.6" />
    </>
  ),
  no: <path d="M4.8 4.8l6.4 6.4M11.2 4.8l-6.4 6.4" />,
  end: <path d="M4 8h8" />,
}

function StandIcon({ sign }: { sign: StandSign }) {
  return (
    <svg className="sh-i" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[sign]}
    </svg>
  )
}

export function StandChip({ entry, small = false }: { entry: StandEntry; small?: boolean }) {
  const { m } = useI18n()
  const sign = standSign(entry)
  return (
    <span className={`sh sh-${sign}${small ? ' sh-s' : ''}`}>
      <StandIcon sign={sign} />
      {standWord(entry, m, !small)}
    </span>
  )
}

// «Heute: …» unter der Mehrheitszeile der Abstimmungsliste
export function StandToday({ entry, sides }: { entry: StandEntry; sides: Sides }) {
  const { m } = useI18n()
  return (
    <span className="sh-now">
      <StandIcon sign={standSign(entry)} />
      <span>
        <strong>
          {m.standNow.today}
          {m.punct.colon}
        </strong>
        {standLine(entry, m, sides)}
      </span>
    </span>
  )
}

// Kopfkarte des Geschäfts anstelle des amtlichen Status. rules: source.rules eines Berichts; bis sie geladen sind (busy),
// bleibt ein Satz, der erst mit ihnen vollständig ist, unsichtbar an seinem Platz
export function StandHero({ item, headline, rules, busy }: { item: BusinessAcross; headline: StandHeadline; rules: unknown; busy: boolean }) {
  const { lang, m } = useI18n()
  if (headline.kind === 'many') {
    const { title, rest } = standCounts(headline.drafts, m)
    return (
      <div className="card rd-hero-card rd-biz-status sh-hero">
        <span className="rd-biz-status-t">
          <strong>{title}</strong>
          <span className="sh-bar" aria-hidden="true">
            {headline.drafts.map((d, i) => (
              <i key={i} className={`is-${d}`} />
            ))}
          </span>
          {rest && <span>{rest}</span>}
        </span>
      </div>
    )
  }
  const { entry } = headline
  const sign = standSign(entry)
  const draft = item.business.drafts?.find((d) => d.number === entry.number)
  const wait = busy && !rules && (entry.state === 'failed' || (entry.state === 'open' && !!draft?.decisions.some((d) => d.council === entry.next)))
  const official = mandateStatus(entry, item.business.status, lang)
  return (
    <div className={`card rd-hero-card rd-biz-status sh-${sign}-card`}>
      <span className="rd-biz-status-ico" aria-hidden="true">
        <StandIcon sign={sign} />
      </span>
      <span className="rd-biz-status-t">
        <strong>{standWord(entry, m, true)}</strong>
        <span className={wait ? 'sh-wait' : undefined} aria-busy={wait || undefined}>
          {standSentence(entry, m, sidesOfDraft(entry, draft, standClasses(rules)), item.business.type?.code)}
        </span>
        {official && (
          <span className="sh-official">
            {m.businessPage.status}
            {m.punct.colon}
            {official}
          </span>
        )}
      </span>
    </div>
  )
}

// Abschnitt «Stand heute» der Abstimmung: Zeichen, Satz und Weg der Vorlage mit «Diese Abstimmung». Ohne Eintrag nichts
export function StandSection({ item, council, vote, rules }: { item: BusinessAcross; council: CouncilKey; vote: Pick<VoteSummary, 'id' | 'start' | 'voteType' | 'draft'>; rules: unknown }) {
  const { m } = useI18n()
  const entry = standOf(standEntries(item.stand), vote.draft?.number)
  if (!entry || !item.standAsOf) return null
  const b = item.business
  const type = b.type?.code
  // Weg der Karte, unter der die Abstimmung steht; ohne Angabe der Vorlage hat sie keinen, dann der Weg des Eintrags
  const cards = draftsOf(item, vorlagenOf(b.vorlagen), decisionClasses(rules)).map((x) => ({ d: x.d, steps: stepsOf(x.journey, inCouncils(b)) }))
  const mine = cards.find((x) => x.d.votes.some((p) => p.council === council && p.vote.id === vote.id))
  const steps = mine?.steps.length ? mine.steps : (cards.find((x) => x.d.number === entry.number)?.steps ?? [])
  const draft = b.drafts?.find((d) => d.number === entry.number)
  return (
    <PageSection id="stand-heute" title={m.standNow.title} sub={m.standNow.sub(standSubject(entry, type), formatDay(zurichDay(new Date(item.standAsOf)), m, true))} share={false}>
      <div className="card sh-card">
        <div className="sh-card-t">
          <StandChip entry={entry} />
          <p>{standSentence(entry, m, sidesOfDraft(entry, draft, standClasses(rules)), type)}</p>
        </div>
        <DraftSteps steps={steps} current={stepOfVote(steps, council, vote)} />
      </div>
    </PageSection>
  )
}
