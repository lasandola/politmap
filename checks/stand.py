"""Stand heute je Vorlage und Vorstoss: `stand`, `standAsOf` und `stand-<sessionId>.json` (P4).

Grundlage ist allein docs/methode.md, Abschnitt «Stand heute je Vorlage und Vorstoss» (Regeln ab
0.18.0), mit den Listen und Mustern aus config/rules.yaml, Block `stand`. Hier stehen die Regel
(`business_stand`) und die Prüfung der Session-Dateien. Welche Fassung eines Geschäfts gilt,
rechnet combined.py mit open_businesses.py; dort wird auch der Eintrag der Schale verglichen.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from itertools import groupby

COUNCILS = ("NR", "SR")
OTHER = {"NR": "SR", "SR": "NR"}
ENTRY_KEYS = ("number", "state", "reason", "next", "date")
AGREED_BEFORE = ("accept", "difference", "insist", "conciliation")
DELIBERATION = ("accept", "difference", "insist")


def norm(text: object) -> str:
    """Leerraumfolgen zu einem Leerzeichen, ohne Rand; kein Text gibt leer."""
    return " ".join(text.split()) if isinstance(text, str) else ""


class StandRules:
    """Block stand aus config/rules.yaml."""

    def __init__(self, raw: dict) -> None:
        self.settled = {str(x) for x in raw["settled_status"]}
        self.class_of: dict[str, str] = {}
        self.conflicts: list[str] = []  # Schlüssel in mehr als einer Liste
        for name, keys in raw["decision_classes"].items():
            for key in map(str, keys):
                if key in self.class_of:
                    self.conflicts.append(key)
                self.class_of[key] = str(name)
        self.procedural = {str(x) for x in raw["procedural_keys"]}
        self.conflicts += sorted(self.procedural & set(self.class_of))
        self.entry = {str(x) for x in raw["entry_keys"]}
        self.conflicts += sorted(self.entry & (set(self.class_of) | self.procedural))
        self.conciliation_after = int(raw["conciliation_after_deliberations"])
        self.amended = {str(x) for x in raw["amended_keys"]}
        self.types = {str(k): {str(x) for x in v} for k, v in raw["business_types"].items()}
        self.patterns = {
            str(k): re.compile(str(v), re.IGNORECASE) for k, v in raw["title_patterns"].items()
        }

    def matches(self, name: str, title: str) -> bool:
        return self.patterns[name].search(title) is not None


@dataclass
class Decision:
    cls: str
    council: str
    key: str
    date: object


def prepare(draft: dict, rules: StandRules) -> list[Decision]:
    """«Vorbereitung pro Entwurf», Schritte 1 bis 3."""
    steps: list[Decision] = []
    for x in draft.get("decisions") or []:
        key, council = str(x.get("key")), x.get("council")
        if council not in COUNCILS or key in rules.procedural:
            continue
        cls = rules.class_of.get(key, "unclear")
        if key in rules.entry:
            # Eintreten: nur nach der Ablehnung des anderen Rats eine Differenz
            before = next((d.cls for d in reversed(steps) if d.council == OTHER[council]), None)
            if before != "reject":
                continue
            cls = "difference"
        steps.append(Decision(cls, council, key, x.get("date")))
    # Keine Abschreibung: streicht alle Abschreibungen davor
    kept = max((i for i, d in enumerate(steps) if d.cls == "kept"), default=-1)
    return [d for i, d in enumerate(steps)
            if d.cls != "kept" and not (d.cls == "write_off" and i < kept)]  # fmt: skip


@dataclass
class Case:
    """Ein Entwurf mit den Begriffen der Methode (letzter, L, A, zuletzt A, Erledigt)."""

    rules: StandRules
    items: list[Decision]
    number: object
    code: str
    title: str
    business_title: str
    settled: bool
    last: Decision = field(init=False)

    def __post_init__(self) -> None:
        self.last = self.items[-1]

    @property
    def other(self) -> str:
        return OTHER[self.last.council]

    @property
    def last_other(self) -> str | None:
        return next((d.cls for d in reversed(self.items) if d.council == self.other), None)

    @property
    def initiative(self) -> bool:
        """Volksinitiative nach den Mustern im Titel (nicht das Gesetz zu ihrer Umsetzung)."""
        return self.rules.matches("popular_initiative", self.title) and not any(
            self.rules.matches(x, self.title)
            for x in ("popular_initiative_except", "needs_final_vote")
        )

    @property
    def one_council_ends(self) -> bool:
        return self.code in self.rules.types["one_council_ends"]

    def of(self, *classes: str) -> list[Decision]:
        return [d for d in self.items if d.cls in classes]

    def councils(self, *classes: str) -> list[str]:
        found = {d.council for d in self.of(*classes)}
        return [c for c in COUNCILS if c in found]

    def deliberated(self, *classes: str) -> bool:
        """Beide Räte haben genug «Beratungen»: Folgen von Beschlüssen desselben Rats ohne
        Unterbruch durch den anderen, mit mindestens einem Beschluss dieser Klassen."""
        runs = [
            council
            for council, group in groupby(self.items, key=lambda d: d.council)
            if any(d.cls in classes for d in group)
        ]
        return all(runs.count(c) >= self.rules.conciliation_after for c in COUNCILS)

    def entry(self, state: str, reason: str, step: str | None = None,
              by: Decision | None = None, **extra: object) -> dict:  # fmt: skip
        return {
            "number": self.number,
            "state": state,
            "reason": reason,
            "next": step,
            "date": (by or self.last).date,
            **extra,
        }


def _transferred(c: Case, by: Decision, councils_needed: int) -> dict:
    """«Überwiesen»: Auftrag, oder danach abgeschrieben oder erledigt."""
    after = c.items[next(i for i, d in enumerate(c.items) if d is by) + 1 :]
    offs = [d for d in after if d.cls == "write_off"]
    if offs and (c.settled or len({d.council for d in offs}) >= councils_needed):
        return c.entry("closed", "writtenOff", by=offs[-1])
    if c.settled:
        return c.entry("closed", "settled", by=by)
    return c.entry("mandate", "accepted", by=by)


def _motion(c: Case) -> dict | None:
    if rejected := c.of("reject"):
        return c.entry("failed", "rejected", by=rejected[-1])
    if done := c.of("definitive", "agree"):
        return _transferred(c, done[-1], 2)
    accepts = c.of("accept")
    if len(c.councils("accept")) == 2 and accepts[-1].key not in c.rules.amended:
        return _transferred(c, accepts[-1], 2)
    if c.of("unclear") or c.last.cls not in ("accept", "insist"):
        return None
    if c.last.cls == "insist":
        return c.entry("open", "difference", c.other)
    amended = c.other in c.councils("accept")
    return c.entry("open", "amended" if amended else "acceptedOnce", c.other)


def _postulate(c: Case) -> dict | None:
    accepts, rejects = c.of("accept"), c.of("reject")
    if accepts and not rejects:
        return _transferred(c, accepts[-1], 1)
    if rejects and not accepts:
        return c.entry("failed", "rejected", by=rejects[-1])
    return None


def _written_off(c: Case) -> dict | None:
    if c.one_council_ends or c.settled or c.last_other == "write_off":
        return c.entry("failed", "writtenOff")
    return None


def _preliminary(c: Case) -> dict | None:
    """Vorprüfung (Petition, Initiative mit Entwurf 0 oder ohne Nummer)."""
    last, before = c.last.cls, c.last_other
    if last == "write_off":
        return _written_off(c)
    if last == "agree" and before == "follow_up":
        return c.entry("open", "followUp", "committee")
    if last == "follow_up":
        if before == "no_follow_up":
            return c.entry("open", "followUpDisputed", c.other)
        if before in (None, "follow_up"):
            return c.entry("open", "followUp", "committee")
        return None
    if last == "no_follow_up":
        if c.settled or c.one_council_ends or before == "no_follow_up":
            return c.entry("failed", "noFollowUp")
        if before == "follow_up":
            twice = sum(d.council == c.last.council for d in c.of("no_follow_up")) >= 2
            return c.entry("failed", "noFollowUp") if twice else None
        return c.entry("open", "noFollowUpOnce", c.other)
    return None


def _single_council(c: Case) -> dict | None:
    if c.settled and len({d.council for d in c.items}) == 1 and c.last.cls == "accept":
        return c.entry("decided", "oneCouncil")
    return None


def _agreed(c: Case) -> dict | None:
    """«Einig»."""
    if c.initiative or c.rules.matches("needs_final_vote", c.title):
        return None if c.settled else c.entry("open", "awaitingFinalVote", "finalVote")
    return c.entry("decided" if c.settled else "agreed", "agreed")


def _bill_agree(c: Case) -> dict | None:
    if c.last_other == "reject":
        return None if c.initiative else c.entry("failed", "rejected")
    blocked = [i for i, d in enumerate(c.items) if d.cls == "blocked"]
    if blocked and not any(d.cls in ("accept", "conciliation") for d in c.items[blocked[-1] :]):
        return None
    return _agreed(c) if c.last_other in AGREED_BEFORE else None


def _bill_reject(c: Case) -> dict | None:
    if c.initiative:
        return None
    if c.settled or c.last_other == "reject":
        return c.entry("failed", "rejected")
    if sum(d.council == c.last.council for d in c.of("reject")) > 1:
        return None
    if c.last_other is None and (
        c.rules.matches("alternative", c.title) or c.code in c.rules.types["initiative"]
    ):
        return None
    return c.entry("open", "rejectedOnce", c.other)


def _bill_difference(c: Case) -> dict | None:
    """Schritt 7: Abweichung oder Festhalten."""
    if c.last.cls == "difference" and c.last_other is None:
        return c.entry("open", "acceptedOnce", c.other)
    if c.deliberated(*DELIBERATION):
        return c.entry("open", "difference", "conciliation")
    if c.deliberated(*DELIBERATION, "reject"):
        return None
    return c.entry("open", "difference", c.other)


def _bill(c: Case) -> dict | None:
    """«Vorlage»; beim Erlass eines einzigen Rats ist der andere Rat nie am Zug."""
    entry = _bill_steps(c)
    if (
        entry is None
        or entry["next"] not in COUNCILS
        or not c.rules.matches("single_council_decree", c.title)
    ):
        return entry
    if c.last.cls == "accept":
        return c.entry("open", "awaitingFinalVote", "finalVote")
    return None


def _bill_steps(c: Case) -> dict | None:
    """«Vorlage», Schritte 1 bis 10."""
    yes = c.of("final_yes")
    if no := c.of("final_no"):
        if c.initiative:
            return None
        return c.entry(
            "failed",
            "finalRejected",
            by=no[-1],
            rejectedBy=c.councils("final_no"),
            acceptedBy=c.councils("final_yes"),
        )
    if yes:
        councils = c.councils("final_yes")
        if len(councils) == 2:
            state = "recommendation" if c.initiative else "decided"
            return c.entry(state, "finalAccepted", by=yes[-1])
        if all(d.council == councils[0] for d in c.items):
            return c.entry("decided", "oneCouncil", by=yes[-1])
        return c.entry("open", "finalVoteOnce", "finalVote", by=yes[-1])
    last, before = c.last.cls, c.last_other
    if last == "write_off":
        return _written_off(c)
    if last == "conciliation_no":
        budget = any(c.rules.matches("budget", t) for t in (c.title, c.business_title))
        return c.entry("failed", "conciliationRejected") if c.settled and not budget else None
    if last == "agree":
        return _bill_agree(c)
    if last == "conciliation":
        if before == "conciliation":
            return None if c.of("reject") else _agreed(c)
        if before == "conciliation_no":
            return None
        return c.entry("open", "conciliation", c.other)
    if last in ("difference", "insist"):
        return _bill_difference(c)
    if last == "accept":
        if c.other in c.councils(*AGREED_BEFORE, "agree"):
            return None
        return c.entry("open", "acceptedOnce", c.other)
    return _bill_reject(c) if last == "reject" else None


def _is_numbered(draft: dict) -> bool:
    """Entwurf mit number ab 1 (0 oder null: Vorprüfung)."""
    number = draft.get("number")
    return number is not None and number >= 1


def business_stand(business: dict, rules: StandRules) -> tuple[list[dict], bool]:
    """stand eines Geschäfts (Eintrag business der Schale mit gültiger Fassung von status und
    drafts) und ob ein Entwurf wegen «Widerspruch» (offen, aber Erledigt) wegfiel."""
    kind = business.get("type")
    code = str(kind.get("code")) if isinstance(kind, dict) else ""
    is_a = {name: code in codes for name, codes in rules.types.items()}
    drafts = list(business.get("drafts") or [])
    prepared = [prepare(d, rules) for d in drafts]
    status = business.get("status")
    settled = norm(status.get("de") if isinstance(status, dict) else None) in rules.settled
    own_title = norm((business.get("title") or {}).get("de"))
    # Initiative: sobald ein Entwurf ab 1 einen Beschluss hat, zählt nur noch «Vorlage»
    past_preliminary = any(
        items and _is_numbered(d) for d, items in zip(drafts, prepared, strict=True)
    )
    out, contradiction = [], False
    for d, items in zip(drafts, prepared, strict=True):
        if not items:
            continue
        title = norm((d.get("title") or {}).get("de")) or own_title
        c = Case(rules, items, d.get("number"), code, title, own_title, settled)
        entry = None
        if is_a["motion"]:
            entry = _motion(c)
        elif is_a["postulate"]:
            entry = _postulate(c)
        elif is_a["petition"]:
            entry = _preliminary(c)
        elif is_a["single_council"]:
            entry = _single_council(c)
        elif is_a["bill"] or (is_a["initiative"] and _is_numbered(d)):
            entry = _bill(c)
        elif is_a["initiative"] and not past_preliminary:
            entry = _preliminary(c)
        if entry is None:
            continue
        if entry["state"] == "open" and settled:
            contradiction = True
            continue
        out.append(entry)
    return out, contradiction


def expected_stand_file(sid: int, bids: list[int], stands: dict[int, dict], version: str) -> dict:
    """stand-<sessionId>.json; stands: Geschäft -> {stand, standAsOf} (wie in der Schale)."""
    return {
        "id": f"stand-{sid}",
        "kind": "stand",
        "sessionId": sid,
        "rulesVersion": version,
        "businesses": {str(b): stands[b] for b in sorted(bids)},
    }


def compact(doc: object) -> str:
    """Format «kompakt wie der Suchindex»."""
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
