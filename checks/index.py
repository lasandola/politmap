"""Index pro Rat (index-<rat>.json) gegen die Berichte (P4).

Auswahl und Startseite lesen Zahlen aus dem Index statt aus den Berichten: Sessionen mit
Status und gezählten Abstimmungen, die Legislatur mit Mustern und Verlauf (Vision), Zählungen
pro Sachbereich. Jede dieser Angaben muss dieselbe sein wie im Bericht, aus dem sie stammt.
Die Berichte selbst prüft die Nachrechnung (P2); hier geht es nur um die Abschrift.

Berichte, die nicht mitgeprüft werden (z. B. ein Session-Release mit nur bilanz.json), werden
übersprungen und als Hinweis gezählt.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .config import Rules
from .files import JsonFiles
from .findings import Findings
from .majority_side import check_index_majority_side

NAME = re.compile(r"^index-(?P<council>[a-z]+)\.json$")
SESSION_KEYS = ("council", "title", "start", "end", "status", "legislature", "sessionType")
LIMIT = 50


def load_indexes(paths: list[Path], loader: JsonFiles | None = None) -> dict[str, dict]:
    """index-<rat>.json aus Ordnern oder als Datei, nach Dateiname (gleicher Name einmal)."""
    loader = loader or JsonFiles()
    out: dict[str, dict] = {}
    for p in paths:
        files = sorted(p.glob("index-*.json")) if p.is_dir() else [p]
        for f in files:
            if NAME.match(f.name) and f.name not in out and (got := loader.read(f)):
                out[f.name] = got[0]
    return out


def _counted(rep: dict) -> list[dict]:
    return [v for v in rep.get("votes") or [] if not v.get("filtered")]


def _without_scale(items: list) -> list:
    return [{k: v for k, v in i.items() if k != "scale"} for i in items or []]


class _Index:
    def __init__(self, findings: Findings, name: str) -> None:
        self.f = findings
        self.name = name
        self.count = 0
        self.skipped: list[str] = []

    def error(self, path: str, message: str, expected: object, actual: object) -> None:
        self.count += 1
        if self.count <= LIMIT:
            self.f.error(
                "P4",
                "index_mismatch",
                f"{self.name}: {path}",
                message,
                expected=expected,
                actual=actual,
            )

    def same(self, path: str, expected: object, actual: object) -> None:
        if expected != actual:
            self.error(path, "Angabe im Index weicht vom Bericht ab", expected, actual)


def check_index(
    name: str, index: dict, reports: dict[str, dict], rules: Rules | None, findings: Findings
) -> None:
    c = _Index(findings, name)
    m = NAME.match(name)
    council = m.group("council") if m else None
    c.same("council", council, index.get("council"))
    if rules is not None:
        c.same("minVotes", rules.min_counted_votes, index.get("minVotes"))
        if council and council.upper() in (rules.raw["group_position"].get("min_members") or {}):
            c.same("minGroupSize", rules.min_members(council.upper()), index.get("minGroupSize"))

    for leg in index.get("legislatures") or []:
        number = leg.get("number")
        for ref in leg.get("sessions") or []:
            rid = ref.get("id")
            rep = reports.get(rid)
            if rep is None:
                c.skipped.append(str(rid))
                continue
            p = f"legislatures[{number}].sessions[{rid}]"
            # Ältere Indexe ohne einzelne Angaben: nur vergleichen, was dasteht
            for key in SESSION_KEYS:
                if key in ref:
                    c.same(f"{p}.{key}", rep.get(key), ref.get(key))
            c.same(f"{p}.status", rep.get("status"), ref.get("status"))
            c.same(f"{p}.counted", len(_counted(rep)), ref.get("counted"))
            if "axisBasis" in ref:
                c.same(f"{p}.axisBasis", rep.get("axisBasis", rep["id"]), ref.get("axisBasis"))
        check_index_majority_side(name, leg, reports.get(leg.get("id")), findings)
        if "id" in leg:
            _legislature(c, leg, reports.get(leg["id"]), number)

    listed = {ref.get("id") for leg in index.get("legislatures") or []
              for ref in leg.get("sessions") or []}  # fmt: skip
    for rid, rep in sorted(reports.items()):
        # Auch eine Session mit 0 gezählten steht im Index (methode.md «Leere Ausschnitte»)
        if (
            rep.get("kind", "session") == "session"
            and str(rep.get("council", "")).lower() == council
            and rid not in listed
        ):
            c.error(f"legislatures[{rep.get('legislature')}].sessions[{rid}]",
                    "Sessionsbericht fehlt im Index", rid, None)  # fmt: skip
    _topics(c, index, reports)
    if c.count > LIMIT:
        findings.error(
            "P4", "index_mismatch_more", name, f"Weitere {c.count - LIMIT} Abweichungen im Index"
        )
    if c.skipped:
        findings.info(
            "P4",
            "index_not_checked",
            f"{name}: {len(c.skipped)} Berichte",
            "Im Index genannt, aber nicht mitgeprüft: Angaben dazu nicht abgeglichen",
            actual=c.skipped[:5],
        )


def _legislature(c: _Index, leg: dict, rep: dict | None, number: object) -> None:
    p = f"legislatures[{number}]"
    if rep is None:
        c.skipped.append(str(leg["id"]))
        return
    c.same(f"{p}.status", rep.get("status"), leg.get("status"))
    c.same(f"{p}.counted", len(_counted(rep)), leg.get("counted"))
    patterns = rep.get("patterns")
    if patterns is None:
        if "patterns" in leg:
            c.error(f"{p}.patterns", "Muster im Index, aber nicht im Bericht", None, "patterns")
        return
    if "patterns" not in leg:
        # Die Startseite blendet den Abschnitt dann aus: keine Falschangabe, aber auffällig
        c.f.warning(
            "P4",
            "index_patterns_missing",
            f"{c.name}: {p}.patterns",
            "Bericht hat Muster, der Index nicht",
        )
        return
    act = leg["patterns"] or {}
    c.same(f"{p}.patterns.items", _without_scale(patterns.get("items")), act.get("items"))
    cov = patterns.get("coverage") or {}
    act_cov = act.get("coverage") or {}
    for key in act_cov:
        c.same(f"{p}.patterns.coverage.{key}", cov.get(key), act_cov.get(key))
    for key in ("count", "share"):
        if key not in act_cov:
            c.error(f"{p}.patterns.coverage.{key}", "Fehlt im Index", cov.get(key), None)
    other = patterns.get("other") or {}
    act_other = act.get("other") or {}
    for key in sorted(set(act_other) | {"count", "combinations", "maxCount"}):
        c.same(f"{p}.patterns.other.{key}", other.get(key), act_other.get(key))
    # Schlagzeile: ohne tie und maxCount sagte die Startseite womöglich «am häufigsten»,
    # obwohl ein anderes gleich häufig ist (Supervision BS2, Konzeptprüfung K2)
    if "headline" not in leg:
        c.error(f"{p}.headline", "Fehlt im Index", rep.get("headline"), None)
    else:
        c.same(f"{p}.headline", rep.get("headline"), leg.get("headline"))
    if "topBusiness" in leg:
        c.same(f"{p}.topBusiness", rep.get("topBusiness"), leg.get("topBusiness"))
    if "perSession" in leg or "perSession" in rep:
        c.same(f"{p}.perSession", rep.get("perSession"), leg.get("perSession"))


def _topics(c: _Index, index: dict, reports: dict[str, dict]) -> None:
    """Zählung pro amtlichem Sachbereich: gezählte Abstimmungen jedes Session- und
    Legislaturberichts, deren Geschäft den Sachbereich trägt (officialTopics, aus den
    Rohdaten geprüft in topics.py)."""
    listed = {t.get("id"): t.get("counts") or {} for t in index.get("topics") or []}
    for key, counts in sorted(listed.items(), key=str):
        # Weder eine 0 noch ein Sachbereich ohne gezählte Abstimmung steht im Index
        if not counts:
            c.error(f"topics[{key}]", "Sachbereich ohne gezählte Abstimmung im Index",
                    "kein Eintrag", counts)  # fmt: skip
        for rid in sorted(r for r, n in counts.items() if n == 0):
            c.error(f"topics[{key}].counts[{rid}]", "Ausschnitt ohne gezählte Abstimmung im Index",
                    "kein Eintrag", 0)  # fmt: skip
    for rid, rep in sorted(reports.items()):
        if rep.get("kind", "session") == "topic" or rep.get("council", "").lower() != (
            index.get("council") or ""
        ):
            continue
        businesses = rep.get("businesses") or {}
        counts: Counter[str] = Counter()
        for v in _counted(rep):
            b = businesses.get(str(v.get("businessId"))) or {}
            counts.update(b.get("officialTopics") or [])
        for key in sorted(set(counts) | {k for k, cs in listed.items() if rid in cs}):
            c.same(f"topics[{key}].counts[{rid}]", counts.get(key), listed.get(key, {}).get(rid))
