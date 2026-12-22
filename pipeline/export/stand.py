"""Stand heute je Entwurf: beschlossen, einig, offen, Auftrag, abgeschlossen, gescheitert …

Regeln: docs/methode.md, «Stand heute je Vorlage und Vorstoss». Schlüssellisten, Typen und
Titelmuster stehen in config/rules.yaml, Block `stand`. Grundlage sind nur amtliche
Ratsbeschlüsse (`drafts[].decisions[]`, der Schlüssel, nie der Text), der Geschäftstyp, Titel für
wenige Muster und ob der amtliche Status «Erledigt» lautet. Lässt sich nichts Sicheres sagen,
gibt es keinen Eintrag. Nur Standardbibliothek (combine).
"""

import re
from dataclasses import dataclass
from itertools import groupby

COUNCILS = ("NR", "SR")
OTHER = {"NR": "SR", "SR": "NR"}
# Zustände, die sich ohne neuen Beschluss nicht mehr ändern (Abruf offener Geschäfte)
TERMINAL = frozenset({"decided", "mandate", "closed", "failed", "recommendation"})
STATES = TERMINAL | {"agreed", "open"}
FINAL_VOTE = "finalVote"
COMMITTEE = "committee"
CONCILIATION = "conciliation"
# Beschlussklassen, mit denen ein Rat einen Entwurf (auch geändert) angenommen hat
_POSITIVE = frozenset({"accept", "difference", "insist", "conciliation"})
# Beschlussklassen, die sicher auf eine Detailberatung folgen (ParlG Art. 91)
_DELIBERATED = frozenset({"accept", "difference", "insist"})


@dataclass(frozen=True)
class _Decision:
    cls: str
    key: str
    council: str
    date: str | None


@dataclass(frozen=True)
class StandRules:
    """Block `stand` aus config/rules.yaml."""

    classes: dict[str, str]  # Schlüssel -> Klasse
    procedural: frozenset[str]
    entry: frozenset[str]  # Eintreten
    deliberations: int  # Beratungen pro Rat bis zur Einigungskonferenz
    amended: frozenset[str]
    settled: frozenset[str]
    bill_types: frozenset[str]
    single_council_types: frozenset[str]
    initiative_types: frozenset[str]
    one_council_ends: frozenset[str]
    motion_types: frozenset[str]
    postulate_types: frozenset[str]
    petition_types: frozenset[str]
    popular_initiative: re.Pattern
    popular_initiative_except: re.Pattern
    needs_final_vote: re.Pattern
    single_council_decree: re.Pattern
    budget: re.Pattern
    alternative: re.Pattern

    @classmethod
    def load(cls, rules) -> "StandRules":
        s = rules.get("stand")
        classes: dict[str, str] = {}
        for name, keys in s["decision_classes"].items():
            for key in keys:
                if key in classes:
                    raise ValueError(f"stand: Schlüssel {key} in zwei Klassen")
                classes[key] = name
        types, titles = s["business_types"], s["title_patterns"]

        def pattern(name: str) -> re.Pattern:
            return re.compile(titles[name], re.IGNORECASE)

        return cls(
            classes=classes,
            procedural=frozenset(s["procedural_keys"]),
            entry=frozenset(s["entry_keys"]),
            deliberations=int(s["conciliation_after_deliberations"]),
            amended=frozenset(s["amended_keys"]),
            settled=frozenset(s["settled_status"]),
            bill_types=frozenset(types["bill"]),
            single_council_types=frozenset(types["single_council"]),
            initiative_types=frozenset(types["initiative"]),
            one_council_ends=frozenset(types["one_council_ends"]),
            motion_types=frozenset(types["motion"]),
            postulate_types=frozenset(types["postulate"]),
            petition_types=frozenset(types["petition"]),
            popular_initiative=pattern("popular_initiative"),
            popular_initiative_except=pattern("popular_initiative_except"),
            needs_final_vote=pattern("needs_final_vote"),
            single_council_decree=pattern("single_council_decree"),
            budget=pattern("budget"),
            alternative=pattern("alternative"),
        )


def _title(value: dict | None) -> str:
    """Deutscher Titel, Leerraumfolgen zu einem Leerzeichen, ohne Rand."""
    return " ".join(str((value or {}).get("de") or "").split())


def is_settled(status: dict | None, rules: StandRules) -> bool:
    return _title(status) in rules.settled


def _decisions(draft: dict, rules: StandRules) -> list[_Decision]:
    """Beschlüsse mit Rat und Klasse. Verfahrensschlüssel fallen weg, unbekannte Schlüssel
    gelten als unklar (`unclear`), damit ein neuer Schlüssel nie still übergangen wird.
    Eintreten zählt nur nach einer Ablehnung des anderen Rats, dann als Differenz."""
    out: list[_Decision] = []
    for d in draft.get("decisions") or []:
        if d.get("council") not in COUNCILS or d.get("key") in rules.procedural:
            continue
        key = str(d.get("key"))
        if key in rules.entry:
            if _last_class(out, OTHER[d["council"]]) == "reject":
                out.append(_Decision("difference", key, d["council"], d.get("date")))
            continue
        cls = rules.classes.get(key, "unclear")
        if cls == "kept":  # «Keine Abschreibung» hebt frühere Abschreibungen auf
            out = [x for x in out if x.cls != "write_off"]
            continue
        out.append(_Decision(cls, key, d["council"], d.get("date")))
    return out


def _entry(state: str, reason: str, on: _Decision, next_: str | None = None, **extra) -> dict:
    return {"state": state, "reason": reason, "next": next_, "date": on.date} | extra


def _of(items: list[_Decision], council: str) -> list[_Decision]:
    return [d for d in items if d.council == council]


def _by_class(items: list[_Decision], *names: str) -> list[_Decision]:
    return [d for d in items if d.cls in names]


def _last_class(items: list[_Decision], council: str) -> str | None:
    own = _of(items, council)
    return own[-1].cls if own else None


def _councils(items: list[_Decision]) -> list[str]:
    return [c for c in COUNCILS if _of(items, c)]


def _mandate(items: list[_Decision], on: _Decision, settled: bool, councils: int) -> dict:
    """Überwiesen (massgebender Beschluss `on`). Erledigt oder danach von `councils` Räten
    abgeschrieben: abgeschlossen."""
    after = next(i for i, d in enumerate(items) if d is on) + 1
    written_off = _by_class(items[after:], "write_off")
    if written_off and (settled or len(_councils(written_off)) >= councils):
        return _entry("closed", "writtenOff", written_off[-1])
    if settled:
        return _entry("closed", "settled", on)
    return _entry("mandate", "accepted", on)


def _motion(items: list[_Decision], settled: bool, rules: StandRules) -> dict | None:
    if rejected := _by_class(items, "reject"):
        return _entry("failed", "rejected", rejected[-1])
    if final := _by_class(items, "definitive", "agree"):
        return _mandate(items, final[-1], settled, 2)
    accepted = _by_class(items, "accept")
    if len(_councils(accepted)) == 2 and accepted[-1].key not in rules.amended:
        return _mandate(items, accepted[-1], settled, 2)
    last = items[-1]
    if _by_class(items, "unclear") or last.cls not in ("accept", "insist"):
        return None
    other = OTHER[last.council]
    if last.cls == "insist":
        reason = "difference"
    else:
        reason = "amended" if _of(accepted, other) else "acceptedOnce"
    return _entry("open", reason, last, other)


def _postulate(items: list[_Decision], settled: bool) -> dict | None:
    accepted, rejected = _by_class(items, "accept"), _by_class(items, "reject")
    if accepted and not rejected:
        return _mandate(items, accepted[-1], settled, 1)
    if rejected and not accepted:
        return _entry("failed", "rejected", rejected[-1])
    return None


def _written_off(items: list[_Decision], settled: bool, one_council: bool) -> dict | None:
    """Letzter Beschluss ist eine Abschreibung."""
    last = items[-1]
    if one_council or settled or _last_class(items, OTHER[last.council]) == "write_off":
        return _entry("failed", "writtenOff", last)
    return None


def _preliminary(items: list[_Decision], settled: bool, one_council: bool) -> dict | None:
    """Vorprüfung einer Initiative (Folge geben) und Petition."""
    last = items[-1]
    other = OTHER[last.council]
    before = _last_class(items, other)
    if last.cls == "write_off":
        return _written_off(items, settled, one_council)
    if last.cls == "agree" and before == "follow_up":
        return _entry("open", "followUp", last, COMMITTEE)
    if last.cls == "follow_up":
        if before == "no_follow_up":
            return _entry("open", "followUpDisputed", last, other)
        if before in (None, "follow_up"):
            return _entry("open", "followUp", last, COMMITTEE)
        return None
    if last.cls == "no_follow_up":
        again = len(_by_class(_of(items, last.council), "no_follow_up")) > 1
        if settled or one_council or before == "no_follow_up":
            return _entry("failed", "noFollowUp", last)
        if before == "follow_up":
            return _entry("failed", "noFollowUp", last) if again else None
        return _entry("open", "noFollowUpOnce", last, other)
    return None


@dataclass(frozen=True)
class _Bill:
    settled: bool
    popular: bool  # Bundesbeschluss über eine Volksinitiative
    needs_final: bool  # braucht eine Schlussabstimmung
    budget: bool
    alternative: bool  # Entwurf einer Kommission oder Minderheit, Gegenentwurf
    initiative: bool  # Entwurf zu einer Initiative
    one_council: bool  # Abschreibung in einem Rat genügt
    single_decree: bool  # Erlass eines einzigen Rats (Geschäftsreglement)
    deliberations: int  # Beratungen pro Rat bis zur Einigungskonferenz


def _deliberations(items: list[_Decision], council: str, classes: frozenset[str]) -> int:
    """Beratungen eines Rats: Folgen aufeinanderfolgender Beschlüsse dieses Rats, die mindestens
    einen Beschluss der Klassen enthalten (zwei Beschlüsse nacheinander sind eine Beratung)."""
    runs = ([d.cls for d in run] for c, run in groupby(items, lambda d: d.council) if c == council)
    return sum(1 for run in runs if classes.intersection(run))


def _difference(items: list[_Decision], b: _Bill) -> dict | None:
    """Letzter Beschluss ist eine Abweichung oder ein Festhalten."""
    last = items[-1]
    other = OTHER[last.council]
    if last.cls == "difference" and not _of(items, other):
        return _entry("open", "acceptedOnce", last, other)  # Abweichung vom Entwurf

    def reached(classes: frozenset[str]) -> bool:
        return all(_deliberations(items, c, classes) >= b.deliberations for c in COUNCILS)

    if reached(_DELIBERATED):
        return _entry("open", "difference", last, CONCILIATION)
    if reached(_DELIBERATED | {"reject"}):
        return None  # unklar, ob die Ablehnung als Detailberatung zählt
    return _entry("open", "difference", last, other)


def _bill(items: list[_Decision], b: _Bill) -> dict | None:
    found = _bill_steps(items, b)
    if b.single_decree and found and found["next"] in COUNCILS:
        # Der andere Rat ist nie am Zug
        if items[-1].cls == "accept":
            return _entry("open", "awaitingFinalVote", items[-1], FINAL_VOTE)
        return None
    return found


def _bill_steps(items: list[_Decision], b: _Bill) -> dict | None:
    if final_no := _by_class(items, "final_no"):
        if b.popular:
            return None
        return _entry(
            "failed",
            "finalRejected",
            final_no[-1],
            rejectedBy=_councils(final_no),
            acceptedBy=_councils(_by_class(items, "final_yes")),
        )
    if final_yes := _by_class(items, "final_yes"):
        voted = _councils(final_yes)
        if len(voted) == 2:
            state = "recommendation" if b.popular else "decided"
            return _entry(state, "finalAccepted", final_yes[-1])
        if _councils(items) == voted:
            return _entry("decided", "oneCouncil", final_yes[-1])  # z. B. Geschäftsreglement
        return _entry("open", "finalVoteOnce", final_yes[-1], FINAL_VOTE)

    last = items[-1]
    other = OTHER[last.council]
    before = _last_class(items, other)
    if last.cls == "write_off":
        return _written_off(items, b.settled, b.one_council)
    if last.cls == "conciliation_no":
        if b.settled and not b.budget:
            return _entry("failed", "conciliationRejected", last)
        return None
    if last.cls == "agree":
        if before == "reject":  # Zustimmung zur Ablehnung des anderen Rats
            return None if b.popular else _entry("failed", "rejected", last)
        blocked = [i for i, d in enumerate(items) if d.cls == "blocked"]
        # Nach Rückweisung oder Sistierung zählt die Zustimmung nur mit neuer Annahme
        if blocked and not _by_class(items[blocked[-1] + 1 :], "accept", "conciliation"):
            return None
        return _agreed(last, b) if before in _POSITIVE else None
    if last.cls == "conciliation":
        if before == "conciliation":
            # Der Antrag der Einigungskonferenz kann auf Ablehnung lauten
            return None if _by_class(items, "reject") else _agreed(last, b)
        if before == "conciliation_no":
            return None
        return _entry("open", "conciliation", last, other)
    if last.cls in ("difference", "insist"):
        return _difference(items, b)
    if last.cls == "accept":
        if _by_class(_of(items, other), *_POSITIVE, "agree"):
            return None
        return _entry("open", "acceptedOnce", last, other)
    if last.cls == "reject":
        if b.popular:
            return None
        if b.settled or before == "reject":
            return _entry("failed", "rejected", last)
        if len(_by_class(_of(items, last.council), "reject")) > 1:
            return None  # zweite Ablehnung desselben Rats: meist, aber nicht immer das Ende
        if before is None and (b.alternative or b.initiative):
            return None
        return _entry("open", "rejectedOnce", last, other)
    return None


def _agreed(last: _Decision, b: _Bill) -> dict | None:
    if b.popular or b.needs_final:
        if b.settled:
            return None  # erledigt ohne Schlussabstimmung: unklar
        return _entry("open", "awaitingFinalVote", last, FINAL_VOTE)
    return _entry("decided" if b.settled else "agreed", "agreed", last)


def _single_council(items: list[_Decision], settled: bool) -> dict | None:
    """Geschäfte des Parlaments, die ein Rat allein beschliesst (Erklärungen)."""
    if settled and len(_councils(items)) == 1 and items[-1].cls == "accept":
        return _entry("decided", "oneCouncil", items[-1])
    return None


def business_stand(business: dict, rules: StandRules) -> tuple[list[dict], int]:
    """Stand je Entwurf eines Geschäfts (Eintrag `businesses[<id>]` eines Berichts mit `type`,
    `title`, `status`, `drafts`). Ergebnis: Einträge in der Folge von `drafts` und die Anzahl
    Entwürfe, deren Beschlüsse «offen» ergäben, obwohl der amtliche Status «Erledigt» lautet."""
    code = (business.get("type") or {}).get("code")
    settled = is_settled(business.get("status"), rules)
    drafts = business.get("drafts") or []
    one_council = code in rules.one_council_ends
    initiative = code in rules.initiative_types
    per_draft = [_decisions(d, rules) for d in drafts]
    # Vorprüfung nur, solange es zu keinem Entwurf (Nummer ab 1) einen Beschluss gibt
    has_bill = initiative and any(
        x for d, x in zip(drafts, per_draft, strict=True) if d.get("number")
    )
    out, conflicts = [], 0
    for draft, items in zip(drafts, per_draft, strict=True):
        if not items:
            continue
        found = None
        if code in rules.motion_types:
            found = _motion(items, settled, rules)
        elif code in rules.postulate_types:
            found = _postulate(items, settled)
        elif code in rules.petition_types or (initiative and not draft.get("number")):
            found = None if has_bill else _preliminary(items, settled, one_council)
        elif code in rules.single_council_types:
            found = _single_council(items, settled)
        elif code in rules.bill_types or initiative:
            title = _title(draft.get("title")) or _title(business.get("title"))
            both_titles = f"{title} {_title(business.get('title'))}"
            needs_final = bool(rules.needs_final_vote.search(title))
            found = _bill(
                items,
                _Bill(
                    settled=settled,
                    popular=bool(rules.popular_initiative.search(title))
                    and not needs_final
                    and not rules.popular_initiative_except.search(title),
                    needs_final=needs_final,
                    budget=bool(rules.budget.search(both_titles)),
                    alternative=bool(rules.alternative.search(title)),
                    initiative=initiative,
                    one_council=one_council,
                    single_decree=bool(rules.single_council_decree.search(title)),
                    deliberations=rules.deliberations,
                ),
            )
        if found is None:
            continue
        if settled and found["state"] == "open":
            conflicts += 1
            continue
        out.append({"number": draft.get("number")} | found)
    return out, conflicts


def needs_refresh(business: dict, rules: StandRules) -> bool:
    """Offenes Geschäft: amtlich nicht erledigt, und mindestens ein Entwurf ist offen, einig
    oder ohne Stand. Der Entwurf 0 zählt nur, wenn es keinen weiteren gibt (Paket)."""
    if is_settled(business.get("status"), rules):
        return False
    stand, _ = business_stand(business, rules)
    done = {e["number"] for e in stand if e["state"] in TERMINAL}
    if any(e["state"] not in TERMINAL for e in stand):
        return True
    numbers = {d.get("number") for d in business.get("drafts") or []}
    return not numbers or bool((({n for n in numbers if n}) or numbers) - done)
