import { useId, useMemo } from 'react'
import type { BusinessAcross, BusinessVorlagen, CouncilKey, GroupCode, Lang, VorlageSentence } from '../data/types'
import { formatDay, useI18n } from '../i18n'
import { AiIcon } from '../icons/ui'
import { Link } from '../layout/Link'
import { useKept } from '../lib/keep'
import { businessPath, sectionPath } from '../lib/route'
import { localizedUrl } from '../lib/votes'
import { type VlDraft, type VlGroup, openByDefault, sentenceIn, vorlagenView } from '../lib/vorlagen'
import { StationRow } from './StationRow'

// «Abstimmungen nach Vorlage» auf der Geschäftsseite und die Einordnung auf der Abstimmung (Tafeln
// DSVorlagenGeschaeft, DSVorlagenGeschaeftMobil, DSVorlagenAbstimmung, 20.12.2026). Die Sätze sind
// KI-Texte (docs/texte.md «Kurzbeschriebe zu Vorlagen»): immer mit Chip, getrennt von den amtlichen
// Angaben; Schlüssel, Sachüberschrift und Belege nur auf Deutsch (lang="de"). Gegenstand und Titel amtlich.

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }
type Msgs = ReturnType<typeof useI18n>['m']

const isReviewed = (v: BusinessVorlagen, lang: Lang) => v.review.status === 'reviewed' && v.review.languages.includes(lang)

// Kennzeichnung am Satz wie bei den KI-Texten (viz/AiText.tsx Chip), eigener Wortlaut für Leseprogramme
function VlChip({ reviewed }: { reviewed: boolean }) {
  const { m } = useI18n()
  const label = reviewed ? m.vorlagen.chipLabelReviewed : m.vorlagen.chipLabel
  return (
    <>
      <span className="ai-chip" aria-hidden="true" title={label}>
        {reviewed ? m.ai.chip : m.ai.chipUnreviewed}
      </span>
      <span className="visually-hidden">{`${label}${m.punct.colon}`}</span>
    </>
  )
}

// Ein Satz (Vorlage oder Artikel) mit Belegen zum Aufklappen
export function VlSentence({ s, bulletin = [], reviewed, keptId }: { s: VorlageSentence; bulletin?: string[]; reviewed: boolean; keptId: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useKept(`vl:ev:${keptId}`, false)
  const evId = useId()
  const shown = sentenceIn(s, lang)
  const quotes = s.quotes.filter((q) => q.text.trim())
  const links = bulletin.map((u) => localizedUrl(u, lang)).filter((u): u is string => !!u)
  const hasEvidence = quotes.length > 0 || links.length > 0
  return (
    <div className="vl-sent">
      <span className="rd-ai-icon vl-sent-icon" aria-hidden="true">
        <AiIcon size={16} />
      </span>
      <div className="vl-sent-main">
        <p className="vl-sent-text">
          <VlChip reviewed={reviewed} />
          <span lang={shown.lang !== lang ? shown.lang : undefined}>{shown.text}</span>
          {shown.lang !== lang && <span className="vl-only-de"> ({m.vorlagen.onlyGerman})</span>}
        </p>
        {hasEvidence && (
          <button type="button" className="link vl-ev-btn" aria-expanded={open} aria-controls={evId} onClick={() => setOpen((o) => !o)}>
            {open ? m.vorlagen.evidenceHide : quotes.length ? m.vorlagen.evidenceShow(quotes.length) : m.vorlagen.sources}
          </button>
        )}
        {hasEvidence && (
          <div className="vl-ev" id={evId} hidden={!open}>
            {quotes.length > 0 && (
              <>
                <p className="vl-ev-note">{m.vorlagen.evidenceNote}</p>
                <ul className="vl-quotes">
                  {quotes.map((q, i) => (
                    <li key={i}>
                      <blockquote lang="de">
                        <p>{m.guide.quote(q.text.trim())}</p>
                      </blockquote>
                      {q.source && m.vorlagen.quoteSource[q.source] && <span className="vl-q-src">{m.vorlagen.quoteSource[q.source]}</span>}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {links.length > 0 && (
              <p className="vl-ev-links">
                {links.map((u, i) => (
                  <a key={u} href={u} target="_blank" rel="noreferrer">
                    {links.length > 1 ? m.vorlagen.bulletinN(i + 1) : m.vorlagen.bulletin}
                  </a>
                ))}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

// Kennzeichnung des Abschnitts: Herkunft, Modell, Prüfstatus und Methode
function VlNote({ v }: { v: BusinessVorlagen }) {
  const { lang, m } = useI18n()
  const reviewed = isReviewed(v, lang)
  const g = v.generated
  const model = g.label ?? g.model
  const made = [
    g.date && model ? m.vorlagen.made(formatDay(g.date, m, true), model) : '',
    g.checker ? m.vorlagen.checked(g.checker) : '',
    reviewed && v.review.date ? m.vorlagen.reviewed(formatDay(v.review.date, m, true)) : reviewed ? '' : m.vorlagen.unreviewed,
  ].filter(Boolean)
  return (
    <div className="vl-note">
      <p className="rd-ai-note">
        <span className="rd-ai-icon" aria-hidden="true">
          <AiIcon size={18} />
        </span>
        <span className="rd-ai-text">
          <strong>{reviewed ? m.vorlagen.noteReviewed : m.vorlagen.noteUnreviewed}</strong>
          <span>{m.vorlagen.noteText}</span>
        </span>
      </p>
      <p className="ai-label vl-made">
        {made.join(' ')} <Link href={`${sectionPath(lang, 'method')}#ai-texts`}>{m.ai.method}</Link>
      </p>
    </div>
  )
}

// Quellen mit Downloaddatum (docs/texte.md, Export Punkt 7)
function VlSources({ v }: { v: BusinessVorlagen }) {
  const { lang, m } = useI18n()
  const s = v.source
  const items: { href: string; label: string; lang?: string }[] = []
  const biz = localizedUrl(s.business.url, lang)
  if (biz) items.push({ href: biz, label: m.vorlagen.sourceBusiness })
  s.bulletin.forEach((b, i) => {
    const u = localizedUrl(b.url, lang)
    if (u) items.push({ href: u, label: s.bulletin.length > 1 ? m.vorlagen.bulletinN(i + 1) : m.vorlagen.bulletin })
  })
  for (const f of s.fedlex) {
    const bbl = f.bbl ?? ''
    if (f.kind === 'botschaft') items.push({ href: f.url, label: bbl ? m.vorlagen.botschaft(bbl) : m.vorlagen.quoteSource.botschaft })
    else if (f.kind === 'entwurf') items.push({ href: f.url, label: m.vorlagen.entwurf(f.draft != null ? String(f.draft) : '', bbl).replace(' ()', '') })
  }
  return (
    <div className="vl-sources">
      <h3 className="vl-sources-h">{m.vorlagen.sources}</h3>
      {items.length > 0 && (
        <ul className="vl-sources-list">
          {items.map((it) => (
            <li key={it.href + it.label}>
              <a href={it.href} target="_blank" rel="noreferrer">
                {it.label}
              </a>
            </li>
          ))}
        </ul>
      )}
      <p className="vl-sources-note">
        {m.vorlagen.sourceLine} {s.downloadedAt ? m.vorlagen.downloaded(formatDay(s.downloadedAt.slice(0, 10), m, true)) : ''}
      </p>
    </div>
  )
}

interface Patterns {
  council: CouncilKey
  majority: GroupCode[][]
}

// Abschnitt der Geschäftsseite. differences: Nummern der Vorlagen, die gerade Differenzen haben (Reise)
export function VorlagenVotes({ item, vorlagen, patterns, differences }: { item: BusinessAcross; vorlagen: BusinessVorlagen; patterns: Patterns[]; differences: Set<number> }) {
  const { lang, m } = useI18n()
  const list = useMemo(() => vorlagenView(item.stations, vorlagen, item.business.drafts), [item, vorlagen])
  // Sprung von der Abstimmung (#vorlage-n) öffnet diese Vorlage, sonst die nach openByDefault
  const first = useMemo(() => {
    const hit = /^#vorlage-(\d+)$/.exec(typeof location === 'undefined' ? '' : location.hash)
    const n = hit ? Number(hit[1]) : null
    return n != null && list.some((d) => d.number === n) ? n : openByDefault(list, differences)
  }, [list, differences])
  const [open, setOpen] = useKept<Record<string, boolean>>('vl:open', {})
  const [groupsOpen, setGroupsOpen] = useKept<Record<string, boolean>>('vl:grp', {})
  const reviewed = isReviewed(vorlagen, lang)
  return (
    <div className="vl" id="all-votes">
      <VlNote v={vorlagen} />
      <div className="vl-list">
        {list.map((d) => {
          const key = d.number == null ? 'none' : String(d.number)
          const isOpen = open[key] ?? d.number === first
          return (
            <VlDraftCard
              key={key}
              d={d}
              item={item}
              patterns={patterns}
              reviewed={reviewed}
              open={isOpen}
              onToggle={() => setOpen((o) => ({ ...o, [key]: !isOpen }))}
              groupsOpen={groupsOpen}
              toggleGroup={(g) => setGroupsOpen((o) => ({ ...o, [g]: !o[g] }))}
              lang={lang}
              m={m}
            />
          )
        })}
      </div>
      <VlSources v={vorlagen} />
    </div>
  )
}

function VlDraftCard({
  d,
  item,
  patterns,
  reviewed,
  open,
  onToggle,
  groupsOpen,
  toggleGroup,
  lang,
  m,
}: {
  d: VlDraft
  item: BusinessAcross
  patterns: Patterns[]
  reviewed: boolean
  open: boolean
  onToggle: () => void
  groupsOpen: Record<string, boolean>
  toggleGroup: (key: string) => void
  lang: Lang
  m: Msgs
}) {
  const hId = useId()
  const bodyId = useId()
  const anchor = d.number == null ? 'vorlage-ohne' : `vorlage-${d.number}`
  const titleOwn = d.title ? (d.title[lang] ?? '').trim() : ''
  const title = titleOwn || (d.title?.de ?? '').trim() || (d.number == null ? m.rd.biz.loose : m.rd.biz.draft(String(d.number)))
  const titleLang = !titleOwn && d.title?.de ? 'de' : undefined
  const per = (['nr', 'sr'] as const)
    .map((c) => ({ c, n: d.votes.filter((p) => p.council === c).length }))
    .filter((x) => x.n > 0)
    .map((x) => m.vorlagen.perCouncil(m.council[COUNCIL[x.c]], x.n))
  // Letzter amtlicher Beschluss je Rat (Wortlaut der Parlamentsdienste)
  const decisions = (item.business.drafts ?? []).find((x) => x.number === d.number)?.decisions ?? []
  const lastPer = (['NR', 'SR'] as const).flatMap((c) => {
    const x = decisions.filter((y) => y.council === c && y.date).at(-1)
    const name = x ? (x.name[lang] ?? x.name.de ?? '').trim() : ''
    return x && name ? [m.vorlagen.lastDecision(m.council[c], name, formatDay(x.date!, m, true))] : []
  })
  return (
    <article className={`card vl-draft${open ? ' is-open' : ''}`} id={anchor} aria-labelledby={hId}>
      <div className="vl-draft-head">
        <div className="vl-draft-t">
          {d.number != null && <p className="vl-kicker">{m.rd.biz.draft(String(d.number))}</p>}
          <h3 id={hId} lang={titleLang}>
            {title}
          </h3>
          <p className="vl-meta">{[m.businessPage.votes(d.votes.length), per.join(', ')].filter(Boolean).join(' · ')}</p>
          {lastPer.length > 0 && <p className="vl-meta">{lastPer.join(' · ')}</p>}
        </div>
        {d.votes.length > 0 && (
          <button type="button" className="btn btn-secondary vl-toggle" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
            <span className="vl-toggle-t">{open ? m.vorlagen.hide : m.vorlagen.show(d.votes.length)}</span>
            <svg className="rd-chev" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        )}
      </div>
      {d.draft?.sentence && <VlSentence s={d.draft.sentence} reviewed={reviewed} keptId={`${anchor}`} />}
      <div className="vl-body" id={bodyId} hidden={!open}>
        {d.groups.map((g, i) => (
          <VlGroupRow key={g.key} g={g} gid={`${anchor}:${i}`} single={d.number == null} item={item} patterns={patterns} reviewed={reviewed} open={!!groupsOpen[`${anchor}:${g.key}`]} onToggle={() => toggleGroup(`${anchor}:${g.key}`)} m={m} />
        ))}
      </div>
    </article>
  )
}

function VlGroupRow({
  g,
  gid,
  single,
  item,
  patterns,
  reviewed,
  open,
  onToggle,
  m,
}: {
  g: VlGroup
  gid: string
  single: boolean
  item: BusinessAcross
  patterns: Patterns[]
  reviewed: boolean
  open: boolean
  onToggle: () => void
  m: Msgs
}) {
  const hId = useId()
  const rowsId = useId()
  const label = g.article ? g.article.key : g.kind === 'whole' ? m.vorlagen.whole : single ? m.rd.biz.allVotesRow : m.vorlagen.rest
  const isArticle = !!g.article
  return (
    <section className={`vl-group${open ? ' is-open' : ''}${g.votes.length ? '' : ' no-votes'}`} aria-labelledby={hId}>
      <div className="vl-group-head">
        <div className="vl-group-t">
          <h4 id={hId} lang={isArticle ? 'de' : undefined}>
            {label}
          </h4>
          {g.article?.heading && (
            <p className="vl-heading" lang="de">
              {g.article.heading}
            </p>
          )}
          {g.kind === 'rest' && !single && <p className="vl-group-n">{m.vorlagen.restNote}</p>}
          <p className="vl-group-n">{g.votes.length ? m.businessPage.votes(g.votes.length) : m.vorlagen.noVotes}</p>
        </div>
        {g.votes.length > 0 && (
          // Nur am Handy sichtbar (Tafel DSVorlagenGeschaeftMobil): klappt die Abstimmungen des Artikels auf
          <button type="button" className="vl-group-toggle" aria-expanded={open} aria-controls={rowsId} onClick={onToggle}>
            <span className="visually-hidden">{`${m.vorlagen.articleShow}${m.punct.colon}${label}`}</span>
            <svg className="rd-chev" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        )}
      </div>
      <div className="vl-group-main">
        {g.article && <VlSentence s={g.article.sentence} bulletin={g.article.bulletin} reviewed={reviewed} keptId={gid} />}
        {g.votes.length > 0 && (
          <ul className="rd-rows vl-rows" id={rowsId}>
            {g.votes.map((p) => (
              <StationRow
                key={`${p.council}-${p.vote.id}`}
                v={p.vote}
                lane={p.council}
                scope={String(p.sessionId)}
                groups={item.groups[p.council] ?? []}
                majorities={patterns.find((x) => x.council === p.council)?.majority ?? []}
                withCouncil
                withDraft={false}
              />
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}

// Einordnung auf der Abstimmung (Tafel DSVorlagenAbstimmung): Vorlage › Artikel · Sachüberschrift,
// darunter der Satz zum Artikel (sonst zur Vorlage) und der Link zurück zur Geschäftsseite
export function VorlagePlace({
  vorlagen,
  draft,
  article,
  businessId,
}: {
  vorlagen: BusinessVorlagen
  draft: BusinessVorlagen['drafts'][number]
  article: BusinessVorlagen['drafts'][number]['articles'][number] | null
  businessId: number
}) {
  const { lang, m } = useI18n()
  const reviewed = isReviewed(vorlagen, lang)
  const titleOwn = (draft.title[lang] ?? '').trim()
  const title = titleOwn || (draft.title.de ?? '').trim()
  const sentence = article ? article.sentence : draft.sentence
  const href = `${businessPath(lang, businessId)}#vorlage-${draft.number}`
  return (
    <div className="vl-place">
      <div className="vl-place-path">
        <span className="vl-place-part">
          <span className="vl-place-k">{m.rd.biz.draft(String(draft.number))}</span>
          <span className="vl-place-v" lang={titleOwn ? undefined : 'de'}>
            {title}
          </span>
        </span>
        {article && (
          <>
            <span className="vl-place-sep" aria-hidden="true">
              ›
            </span>
            <span className="vl-place-part">
              <span className="vl-place-k">{m.vorlagen.placeArticle}</span>
              <span className="vl-place-v">
                <strong lang="de">{article.key}</strong>
                {article.heading && (
                  <>
                    {' · '}
                    <span lang="de">{article.heading}</span>
                  </>
                )}
              </span>
            </span>
          </>
        )}
      </div>
      {sentence && <VlSentence s={sentence} bulletin={article?.bulletin ?? []} reviewed={reviewed} keptId={`place:${draft.number}:${article?.key ?? ''}`} />}
      <p className="vl-place-go">
        <Link href={href}>
          {m.vorlagen.toDraft} <span aria-hidden="true">→</span>
        </Link>
        {' · '}
        <span className="vl-place-note">{m.vorlagen.noteText}</span>
      </p>
    </div>
  )
}
