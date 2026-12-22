"""Leere Ausschnitte: jedes Feld eines Berichts mit 0 gezählten Abstimmungen (P4).

Grundlage ist allein docs/methode.md, «Leere Ausschnitte»: Wo nichts gezählt ist, steht 0 oder
null, nie ein geschätzter Wert. Die Tabelle dort ist hier Zeile für Zeile nachgebaut, ohne
Rohdaten; mit Rohdaten vergleicht P2 dieselben Felder ein zweites Mal. Felder «aus der Legislatur»
und «wie üblich» prüfen P2 und die übrigen Invarianten. Was fehlt, meldet das Schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations

from .findings import Findings

LIMIT = 50
ZERO = {"count": 0, "share": None}
UNITY = ("unanimous", "deviations", "split", "notPresent", "of")
# Felder, die bei 0 gezählten als Ganzes null sind
NULL = ("perBusinessEqual", "exampleVote", "headline", "topBusiness", "crossCampScale")


def _exact(rep: dict) -> Iterator[tuple[str, object]]:
    """Felder, deren ganzer Wert feststeht (Feld -> Wert)."""
    codes = [g.get("code") for g in rep.get("groups") or []]
    votes = len(rep.get("votes") or [])
    yield "totals", {"votes": votes, "counted": 0, "filtered": votes}
    yield "belowMinimum", True
    yield "coalitionTypes", [{"type": t, **ZERO} for t in ("cross_camp", "one_camp")]
    yield "alternativeDefinitions", {}
    yield "byVoteType", {}
    yield "coalitions", []
    for name in NULL:
        yield name, None
    pairs = combinations(codes, 2)
    yield "agreementMatrix", [{"a": a, "b": b, "share": None, "n": 0} for a, b in pairs]
    values = {"values": []} if rep.get("kind", "session") == "session" else {}
    yield "cohesion", [{"group": g, "median": None, **values} for g in codes]
    yield "majorityShare", [{"group": g, **ZERO, "of": 0} for g in codes]
    yield "unity", [{"group": g, **dict.fromkeys(UNITY, 0)} for g in codes]


def _same(exp: object, act: object) -> bool:
    """Gleich, Typen streng (false ist nicht 0); Listen von Objekten ohne Folge."""
    if isinstance(exp, dict) and isinstance(act, dict):
        return exp.keys() == act.keys() and all(_same(v, act[k]) for k, v in exp.items())
    if isinstance(exp, list) and isinstance(act, list):
        if len(exp) != len(act):
            return False
        rest = list(act)
        for e in exp:
            i = next((i for i, a in enumerate(rest) if _same(e, a)), None)
            if i is None:
                return False
            del rest[i]
        return True
    return exp == act and isinstance(exp, bool) == isinstance(act, bool)


def _pair_key(item: dict) -> dict:
    """Paar der Matrix ohne Richtung."""
    if not isinstance(item, dict) or not {"a", "b"} <= item.keys():
        return item
    a, b = sorted((str(item["a"]), str(item["b"])))
    return {**item, "a": a, "b": b}


def _nested(rep: dict) -> Iterator[tuple[str, object, object]]:
    """(Pfad, erwartet, im Export) der Felder, die nur zum Teil feststehen."""
    for i, v in enumerate(rep.get("votes") or []):
        path = f"votes[{v.get('id', i)}]"
        yield f"{path}.filtered", True, v.get("filtered")
        # «filterReason» muss einen Grund nennen, «pattern» ist null (docs/methode.md,
        # «Leere Ausschnitte», Zeile «votes»)
        if v.get("filterReason") not in ("tie", "near_unanimous"):
            yield f"{path}.filterReason", "tie oder near_unanimous", v.get("filterReason")
        yield f"{path}.pattern", None, v.get("pattern")
    for key, entry in (rep.get("sensitivity") or {}).items():
        if isinstance(entry, dict) and entry.get("votes"):
            for name, item in entry.items():
                if isinstance(item, dict):
                    yield f"sensitivity.{key}.{name}.share", None, item.get("share")
    for key, entry in (rep.get("sideShareSensitivity") or {}).items():
        yield f"sideShareSensitivity.{key}", {"votes": 0, "main": ZERO}, entry
    for c in rep.get("groupCombinations") or []:
        name = "+".join(map(str, c.get("groups") or []))
        yield f"groupCombinations.{name}.together", 0, c.get("together")
    side = rep.get("majoritySide")
    if isinstance(side, dict):  # als Ganzes null nur ohne Sitze einer Seite: majority_side.py
        yield "majoritySide.counted", 0, side.get("counted")
        for part in ("left", "right", "even"):
            got = side.get(part) if isinstance(side.get(part), dict) else {}
            yield f"majoritySide.{part}", ZERO, {k: got.get(k) for k in ZERO}
    patterns = rep.get("patterns")
    if isinstance(patterns, dict):
        items = patterns.get("items") or []
        for i, item in enumerate(items):
            got = {k: item.get(k) for k in ("count", "share", "scale")}
            yield f"patterns.items[{i}]", {**ZERO, "scale": None}, got
        yield (
            "patterns.other",
            {"count": 0, "combinations": 0, "maxCount": 0},
            patterns.get("other"),
        )
        yield "patterns.coverage", {**ZERO, "scale": None}, patterns.get("coverage")
        equal = {
            "businesses": 0,
            "votesWithoutBusiness": 0,
            "patterns": [None] * len(items),
            "coverage": None,
        }
        yield "patterns.perBusinessEqual", equal, patterns.get("perBusinessEqual")
    for path, value in _counted_values(rep.get("topicFieldStats"), "topicFieldStats"):
        yield path, 0, value


def _counted_values(value: object, path: str) -> Iterator[tuple[str, object]]:
    """Jedes «counted» unter topicFieldStats, auch in byBusiness."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "counted":
                yield f"{path}.{k}", v
            else:
                yield from _counted_values(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _counted_values(v, f"{path}[{i}]")


def check_empty(rep: dict, findings: Findings) -> None:
    rid = rep.get("id", "?")
    votes = rep.get("votes") or []
    count = 0

    def err(path: str, message: str, expected: object, actual: object) -> None:
        nonlocal count
        count += 1
        if count <= LIMIT:
            findings.error("P4", "empty_scope", f"{rid}: {path}", message,
                           expected=expected, actual=actual)  # fmt: skip

    # Schwelle ohne Abstimmung: nur {votes: 0}, in jedem Ausschnitt
    for key, entry in (rep.get("sensitivity") or {}).items():
        if isinstance(entry, dict) and entry.get("votes") == 0 and entry != {"votes": 0}:
            err(
                f"sensitivity.{key}", "Schwelle, die keine Abstimmung erreicht", {"votes": 0}, entry
            )
    counted = (rep.get("totals") or {}).get("counted")
    if votes and counted != 0 and any(v.get("filtered") is False for v in votes):
        return
    if not votes:
        err("votes", "Bericht ohne Abstimmungen: Es darf keinen geben", "kein Bericht", 0)
    elif rep.get("kind", "session") == "legislature" or rep.get("axisBasis", rid) == rid:
        err("totals.counted", "Eigene Achse ohne gezählte Abstimmung ist nicht bestimmbar",
            "kein Bericht", 0)  # fmt: skip
    for name, exp in _exact(rep):
        if name not in rep:
            continue
        act = rep[name]
        if name == "agreementMatrix" and isinstance(act, list):
            exp, act = [_pair_key(x) for x in exp], [_pair_key(x) for x in act]
        if not _same(exp, act):
            err(name, "Ohne gezählte Abstimmung steht 0, null oder nichts", exp, rep[name])
    for path, exp, act in _nested(rep):
        if not _same(exp, act):
            err(path, "Ohne gezählte Abstimmung steht 0, null oder nichts", exp, act)
    if count > LIMIT:
        findings.error("P4", "empty_scope_more", rid, f"Weitere {count - LIMIT} Abweichungen")
