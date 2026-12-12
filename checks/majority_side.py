"""Seite der Mehrheit (majoritySide, Regeln ab 0.13.0) unabhängig nachrechnen.

Grundlage sind allein docs/methode.md (Abschnitt «Seite der Mehrheit») und config/rules.yaml
(majority_side, display.group_order), nicht pipeline/.

- Gezählt: Abstimmungen mit filtered = false (dieselbe Menge wie totals.counted).
- Seiten aus groups[].side und Sitze aus groups[].seats des Berichts; das Zentrum und
  ausgeschlossene Fraktionen (nicht in groups) zählen zu keiner Seite.
- Mehrheit: groups[].inMajority (Session), sonst majority (kompakte Abstimmungen).
- Pro Abstimmung l / L gegen r / R, exakt verglichen als l × R gegen r × L; gleich ist
  «ausgeglichen» (tie even).
- share = count / counted auf 4 Stellen kaufmännisch, unter der Mindestzahl null.
- Ohne Fraktion oder ohne Sitze auf einer Seite (L = 0 oder R = 0) ist majoritySide null.

Drei Wege:
- P4 ohne Rohdaten: aus Abstimmungen und Fraktionen des Exports (majority_side_mismatch),
  dazu die innere Summe left + right + even = counted = totals.counted (majority_side_sum)
  und Legislatur gleich Summe der Sessionen (scope_sum).
- P2 mit Rohdaten: aus der eigenen Nachrechnung (Achse, Seiten, Sitze, Mehrheit).
- Index: legislatures[].majoritySide gleich dem Legislaturbericht (majority_side_index).
"""

from __future__ import annotations

from fractions import Fraction

from .config import Rules
from .findings import Findings
from .patterns import _placer, _share

FIELD = "majoritySide"
FIRST_VERSION = (0, 13, 0)
# Regeln, die diese Prüfung kennt (config/rules.yaml majority_side)
KNOWN_RULE = {"basis": "seat_share", "tie": "even"}
SIDES = ("left", "right")
LIMIT = 20


def version_tuple(version: object) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(version).split("."))
    except ValueError:
        return ()


def required_for(rep: dict) -> bool:
    """Pflicht ab Regeln 0.13.0 (source.rulesVersion des Exports)."""
    return version_tuple((rep.get("source") or {}).get("rulesVersion")) >= FIRST_VERSION


def rule_problem(rules: Rules | None) -> str | None:
    """Text, wenn majority_side in den Regeln anders steht, als die Methode es beschreibt."""
    spec = (rules.raw.get("majority_side") if rules is not None else None) or {}
    for key, value in KNOWN_RULE.items():
        if spec and key not in spec:
            return f"majority_side.{key} fehlt, nachrechenbar ist nur {value!r}"
        if key in spec and spec[key] != value:
            return f"majority_side.{key} = {spec[key]!r}, nachrechenbar ist nur {value!r}"
    return None


def _majority(vote: dict) -> set[str] | None:
    groups = vote.get("groups")
    if isinstance(groups, list):
        return {g.get("group") for g in groups if isinstance(g, dict) and g.get("inMajority")}
    majority = vote.get("majority")
    if isinstance(majority, list):
        return set(majority)
    return None


def expected_majority_side(
    groups: list[dict], votes: list[dict], order: list[str] | tuple[str, ...], below: bool
) -> dict | None:
    """majoritySide nach methode.md aus Fraktionen (code, seats, side) und Abstimmungen.

    Eine gezählte Abstimmung ohne lesbare Mehrheit ergibt ValueError: Das meldet das Schema
    bzw. der Vergleich der Abstimmungen, hier wird dann nichts verglichen."""
    place = _placer(tuple(order))
    seats = {s: {} for s in SIDES}
    for g in groups:
        side = g.get("side")
        if side in seats:
            seats[side][g["code"]] = int(g.get("seats") or 0)
    total = {s: sum(seats[s].values()) for s in SIDES}
    if not seats["left"] or not seats["right"] or not total["left"] or not total["right"]:
        return None
    counts = {"left": 0, "right": 0, "even": 0}
    counted = 0
    for v in votes:
        if v.get("filtered"):
            continue
        majority = _majority(v)
        if majority is None:
            raise ValueError(f"Abstimmung {v.get('id')} ohne Mehrheit")
        counted += 1
        lhs = sum(n for g, n in seats["left"].items() if g in majority) * total["right"]
        rhs = sum(n for g, n in seats["right"].items() if g in majority) * total["left"]
        counts["left" if lhs > rhs else "right" if rhs > lhs else "even"] += 1
    out: dict = {"counted": counted}
    for s in SIDES:
        out[s] = {
            "groups": sorted(seats[s], key=place),
            "count": counts[s],
            "share": _share(counts[s], counted, below),
        }
    out["even"] = {"count": counts["even"], "share": _share(counts["even"], counted, below)}
    return out


def _plain(value: object) -> object:
    """Brüche für Meldungen und den Prüfbericht als Zahl."""
    if isinstance(value, Fraction):
        return float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _is_int(x: object) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


class _Cmp:
    def __init__(self, findings: Findings, check: str, rid: str, share_tol: float) -> None:
        self.f = findings
        self.check = check
        self.rid = rid
        self.tol = share_tol
        self.count = 0

    def error(self, code: str, path: str, message: str, expected: object, actual: object) -> None:
        self.count += 1
        if self.count <= LIMIT:
            self.f.error(
                self.check,
                code,
                f"{self.rid}: {path}",
                message,
                expected=_plain(expected),
                actual=actual,
            )

    def finish(self, code: str) -> None:
        if self.count > LIMIT:
            self.f.error(self.check, code, self.rid, f"Weitere {self.count - LIMIT} Abweichungen")

    def compare(self, code: str, exp: dict | None, act: object) -> None:
        """Feld für Feld, Anzahlen genau, Anteile mit der Toleranz für Anteile."""
        if exp is None or act is None:
            if exp is not None or act is not None:
                why = "null erwartet" if exp is None else "Seite der Mehrheit fehlt (null)"
                self.error(code, FIELD, why, exp, act)
            return
        if not isinstance(act, dict):
            self.error(code, FIELD, "Angabe hat keine Felder", exp, act)
            return
        self.same(code, f"{FIELD}.counted", exp["counted"], act.get("counted"))
        for part in (*SIDES, "even"):
            e = exp[part]
            a = act.get(part)
            if not isinstance(a, dict):
                self.error(code, f"{FIELD}.{part}", "Angabe hat keine Felder", e, a)
                continue
            if "groups" in e:
                self.same(code, f"{FIELD}.{part}.groups", e["groups"], a.get("groups"))
            self.same(code, f"{FIELD}.{part}.count", e["count"], a.get("count"))
            self.share(code, f"{FIELD}.{part}.share", e["share"], a.get("share"))

    def same(self, code: str, path: str, exp: object, act: object) -> None:
        if exp != act or (isinstance(act, bool) and not isinstance(exp, bool)):
            self.error(code, path, "Wert weicht von der Nachrechnung ab", exp, act)

    def share(self, code: str, path: str, exp: Fraction | None, act: object) -> None:
        if exp is None or act is None:
            if exp is not None or act is not None:
                self.error(code, path, "Anteil fehlt oder ist zu viel", exp, act)
        elif isinstance(act, bool) or not isinstance(act, int | float):
            self.error(code, path, "Kein Zahlenwert", exp, act)
        elif abs(float(exp) - float(act)) > self.tol:
            self.error(code, path, "Anteil weicht von Anzahl durch gezählte ab", exp, act)


def _order(rep: dict, rules: Rules | None) -> list[str]:
    order = rep.get("displayOrder")
    if isinstance(order, list):
        return order
    return list(((rules.raw.get("display") or {}).get("group_order") or []) if rules else [])


def _report_groups(rep: dict) -> list[dict] | None:
    groups = rep.get("groups")
    if not isinstance(groups, list) or not all(
        isinstance(g, dict) and isinstance(g.get("code"), str) for g in groups
    ):
        return None
    return groups


def check_majority_side(
    rep: dict,
    rules: Rules | None,
    findings: Findings,
    share_tol: float,
) -> None:
    """P4 ohne Rohdaten: majoritySide gegen Abstimmungen und Fraktionen des Exports.

    Fehlt das Feld bei Regeln ab 0.13.0, ist das ein Fehler (missing_field), bei älterem
    Regelstand ein Hinweis (not_in_export). Ob Seiten, Sitze und Mehrheiten selbst stimmen,
    rechnet P2 aus den Rohdaten nach."""
    rid = str(rep.get("id", "?"))
    if FIELD not in rep:
        if required_for(rep):
            findings.error(
                "P4",
                "missing_field",
                f"{rid}: {FIELD}",
                "Feld fehlt im Export, obwohl er mit Regeln ab 0.13.0 gerechnet ist",
            )
        else:
            findings.info(
                "P4",
                "not_in_export",
                f"{rid}: {FIELD}",
                "Feld fehlt im Export (Regelstand vor 0.13.0), nicht geprüft",
            )
        return
    problem = rule_problem(rules)
    if problem is not None:
        findings.error("P4", "majority_side_rule", f"{rid}: {FIELD}", problem)
        return
    act = rep[FIELD]
    c = _Cmp(findings, "P4", rid, share_tol)
    _check_sum(c, rep, act)
    groups = _report_groups(rep)
    votes = rep.get("votes")
    if groups is None or not isinstance(votes, list):
        return  # meldet das Schema
    try:
        exp = expected_majority_side(
            groups, votes, _order(rep, rules), bool(rep.get("belowMinimum"))
        )
    except ValueError:
        return  # Abstimmung ohne Mehrheit: meldet das Schema
    c.compare("majority_side_mismatch", exp, act)
    c.finish("majority_side_mismatch")


def _check_sum(c: _Cmp, rep: dict, act: object) -> None:
    """Innere Stimmigkeit: left + right + even = counted = totals.counted."""
    if not isinstance(act, dict):
        return
    counted = act.get("counted")
    total = (rep.get("totals") or {}).get("counted")
    if _is_int(total) and counted != total:
        c.error(
            "majority_side_sum",
            f"{FIELD}.counted",
            "Nicht gleich totals.counted",
            total,
            counted,
        )
    parts = [(act.get(p) or {}).get("count") if isinstance(act.get(p), dict) else None
             for p in (*SIDES, "even")]  # fmt: skip
    if all(_is_int(x) for x in parts) and _is_int(counted) and sum(parts) != counted:
        c.error(
            "majority_side_sum",
            f"{FIELD}.counted",
            "Summe left.count + right.count + even.count weicht von counted ab",
            counted,
            sum(parts),
        )


def check_majority_side_recomputed(
    rep: dict,
    expected: dict,
    basis_info: dict,
    rules: Rules | None,
    findings: Findings,
    share_tol: float,
) -> None:
    """P2 mit Rohdaten: majoritySide aus der eigenen Nachrechnung (Seiten und Sitze der Achse,
    Mehrheit jeder Abstimmung). Fehlt das Feld, meldet das check_majority_side."""
    if FIELD not in rep or rule_problem(rules) is not None:
        return
    groups = [
        {"code": g, "seats": basis_info["seats"][g], "side": basis_info["side"][g]}
        for g in basis_info["groups"]
    ]
    exp = expected_majority_side(
        groups, expected["votes"], _order(rep, rules), bool(expected["belowMinimum"])
    )
    c = _Cmp(findings, "P2", str(rep.get("id", "?")), share_tol)
    c.compare("majority_side_mismatch", exp, rep[FIELD])
    c.finish("majority_side_mismatch")


def check_majority_side_scopes(reports: dict[str, dict], findings: Findings) -> None:
    """Legislatur = Summe ihrer Sessionen (gemeinsame Achse, alle Sessionen da)."""
    for rid, rep in sorted(reports.items()):
        if rep.get("kind") != "legislature" or not isinstance(rep.get(FIELD), dict):
            continue
        sessions = [
            r for r in reports.values() if r.get("kind") == "session" and r.get("axisBasis") == rid
        ]
        if len(sessions) != len(rep.get("sessions") or []):
            continue  # meldet check_scopes (scope_sessions_missing)
        own = rep[FIELD]
        for part in (*SIDES, "even"):
            values = [((r.get(FIELD) or {}).get(part) or {}).get("count") for r in sessions]
            if not all(_is_int(x) for x in values):
                continue
            actual = (own.get(part) or {}).get("count") if isinstance(own.get(part), dict) else None
            if sum(values) != actual:
                findings.error(
                    "P4",
                    "scope_sum",
                    f"{rid}: {FIELD}.{part}.count",
                    "Legislatur ≠ Summe der Sessionen",
                    expected=sum(values),
                    actual=actual,
                )


def check_index_majority_side(name: str, leg: dict, rep: dict | None, findings: Findings) -> None:
    """legislatures[].majoritySide: Kopie des Legislaturberichts, nur im Eintrag mit Bericht."""
    p = f"{name}: legislatures[{leg.get('number')}].{FIELD}"
    if "id" not in leg:
        if FIELD in leg:
            findings.error(
                "P4",
                "majority_side_index",
                p,
                "Seite der Mehrheit im Eintrag ohne Legislaturbericht",
                expected=None,
                actual=leg[FIELD],
            )
        return
    if rep is None:
        return  # Bericht nicht mitgeprüft: meldet index_not_checked
    if FIELD not in rep and FIELD not in leg:
        return  # älterer Stand ohne Feld
    if FIELD not in leg:
        findings.error(
            "P4", "majority_side_index", p, "Fehlt im Index", expected=rep[FIELD], actual=None
        )
    elif FIELD not in rep:
        findings.error(
            "P4",
            "majority_side_index",
            p,
            "Im Index, aber nicht im Bericht",
            expected=None,
            actual=leg[FIELD],
        )
    else:
        # Pro abweichendem Wert eine Meldung mit Pfad, damit das Log den Wert zeigt
        for path, exp, act in _diff(rep[FIELD], leg[FIELD], "")[:LIMIT]:
            findings.error(
                "P4",
                "majority_side_index",
                p + path,
                "Angabe im Index weicht vom Bericht ab",
                expected=exp,
                actual=act,
            )


_ABSENT = "(fehlt)"


def _diff(exp: object, act: object, path: str) -> list[tuple[str, object, object]]:
    """Abweichende Werte zweier Angaben (Objekte Schlüssel für Schlüssel, sonst als Ganzes;
    true ist nicht 1)."""
    if isinstance(exp, dict) and isinstance(act, dict):
        out = []
        for key in [*exp, *(k for k in act if k not in exp)]:
            out += _diff(exp.get(key, _ABSENT), act.get(key, _ABSENT), f"{path}.{key}")
        return out
    same = exp == act and isinstance(exp, bool) == isinstance(act, bool)
    return [] if same else [(path, exp, act)]
