"""Vergleich der Nachrechnung mit dem Export (P2)."""

from __future__ import annotations

from .config import Tolerances
from .findings import Findings
from .majority_side import FIELD as MAJORITY_SIDE_FIELD
from .patterns import FIELDS as PATTERN_FIELDS
from .patterns import FIELDS_BY_KIND as PATTERN_FIELDS_BY_KIND

# Felder des Exports, die P2 bewusst nicht nachrechnet (Texte, Stammdaten, Metadaten).
# Sie prüfen P1 und P4 oder spätere Etappen.
NOT_RECOMPUTED = {
    "id",
    "kind",
    "council",
    "title",
    "legislature",
    "sessionType",
    "start",
    "end",
    "status",
    "lastSittingDay",
    "source",
    "axisBasis",
    "axisSessions",
    "businesses",
    "topics",
    "councilSeats",
    "topicId",
    "sessions",
    "minBusinesses",
    "displayOrder",
}
# Davon im aktuellen Regelstand Pflicht, weil die Seite sonst still einen Abschnitt ausblendet
# (Supervision AB1/AB2, z. B. councilSeats für Mehrheitsrechner und Einstieg). Nur je nach Art.
# displayOrder: feste Folge der Darstellung (E-A17), Pflicht sobald der Export sie führt.
OPTIONAL_NOT_RECOMPUTED = {"lastSittingDay", "sessions", "topicId", "displayOrder"}
REQUIRED_BY_KIND = {"legislature": {"sessions"}, "topic": {"topicId"}}

VOTE_FIELDS_NOT_RECOMPUTED = {
    "business",
    "subject",
    "draft",
    "meaningYes",
    "meaningNo",
    "start",
    "sessionId",
}


class Comparer:
    def __init__(
        self,
        findings: Findings,
        tol: Tolerances,
        where: str,
        limit: int = 200,
        strict: bool = False,
    ):
        self.f = findings
        self.tol = tol
        self.where = where
        # strict: Export mit dem aktuellen Regelstand. Ein fehlendes Feld ist dann ein Fehler,
        # weil die Seite den Abschnitt sonst still ausblendet (Supervision AB1).
        self.strict = strict
        self.limit = limit
        self.count = 0
        self.missing: set[str] = set()

    def _report(self, path: str, message: str, expected: object, actual: object) -> None:
        self.count += 1
        if self.count <= self.limit:
            self.f.error(
                "P2",
                "mismatch",
                f"{self.where}: {path}",
                message,
                expected=expected,
                actual=actual,
            )

    def value(self, path: str, exp: object, act: object, tol: float = 0.0) -> None:
        if isinstance(exp, float) or isinstance(act, float):
            if exp is None or act is None:
                if exp is not act:
                    self._report(path, "Anteil fehlt oder ist zu viel", exp, act)
                return
            if abs(float(exp) - float(act)) > tol:
                self._report(path, "Wert weicht ab", round(float(exp), 6), act)
            return
        if exp != act:
            self._report(path, "Wert weicht ab", exp, act)

    def has(self, path: str, container: dict, key: str) -> bool:
        if key in container:
            return True
        pattern = path.split("[")[0]
        if pattern not in self.missing:
            self.missing.add(pattern)
            if self.strict:
                self.f.error(
                    "P2",
                    "missing_field",
                    f"{self.where}: {pattern}",
                    "Feld fehlt im Export, obwohl er mit dem aktuellen Regelstand gerechnet ist",
                )
            else:
                self.f.info(
                    "P2",
                    "not_in_export",
                    f"{self.where}: {pattern}",
                    "Feld fehlt im Export (älterer Regelstand?), nicht verglichen",
                )
        return False

    def finish(self) -> None:
        if self.count > self.limit:
            self.f.error(
                "P2",
                "mismatch_more",
                self.where,
                f"Weitere {self.count - self.limit} Abweichungen nicht einzeln aufgeführt",
            )


def _by(items: list[dict], *keys: str) -> dict:
    out = {}
    for item in items:
        k = tuple(tuple(item[x]) if isinstance(item.get(x), list) else item.get(x) for x in keys)
        out[k if len(k) > 1 else k[0]] = item
    return out


def _keyed(c: Comparer, path: str, exp: dict, act: dict, fields: dict[str, float]) -> None:
    for k in sorted(set(exp) | set(act), key=str):
        p = f"{path}[{k}]"
        if k not in act:
            c._report(p, "Eintrag fehlt im Export", exp[k], None)
            continue
        if k not in exp:
            c._report(p, "Eintrag im Export, aber nicht nachgerechnet", None, act[k])
            continue
        for name, tol in fields.items():
            if name in exp[k] or name in act[k]:
                c.value(f"{p}.{name}", exp[k].get(name), act[k].get(name), tol)


def _bootstrap(
    c: Comparer, path: str, exp: dict, act: dict, tol: float, decimals: int | None
) -> None:
    """Anteile des Bootstraps (methode.md «Bootstrap»): dieselben Schlüssel in derselben Folge,
    auch ein seltener Eintrag mit gerundet 0; Werte wie im Export auf decimals Stellen."""
    c.value(f"{path} (Schlüssel)", list(exp), list(act))
    for k in exp:
        if k in act:
            want = float(exp[k]) if decimals is None else round(float(exp[k]), decimals)
            c.value(f"{path}.{k}", want, act[k], tol)


def compare_report(
    expected: dict,
    actual: dict,
    basis_info: dict,
    tol: Tolerances,
    findings: Findings,
    min_businesses: int,
    strict: bool = False,
    decimals: int | None = None,
) -> None:
    """Nachrechnung (expected) mit Export (actual) vergleichen."""
    c = Comparer(findings, tol, actual.get("id", "?"), strict=strict)
    s, ax, bs = tol.share, tol.axis, tol.bootstrap

    for key in ("totals",):
        for name in ("votes", "counted", "filtered"):
            c.value(f"totals.{name}", expected[key][name], actual[key][name])
    for key in ("minVotes", "belowMinimum"):
        if c.has(key, actual, key):
            c.value(key, expected[key], actual[key])

    if "groups" in actual:
        exp_groups = {
            g: {
                "seats": basis_info["seats"][g],
                "axisPosition": basis_info["coords"][g],
                "axisOrder": i,
                "side": basis_info["side"][g],
            }
            for i, g in enumerate(basis_info["groups"])
        }
        act_groups = {g["code"]: g for g in actual["groups"]}
        _keyed(
            c,
            "groups",
            exp_groups,
            act_groups,
            {"seats": 0, "axisPosition": ax, "axisOrder": 0, "side": 0},
        )
        # Folge der Liste = axisOrder, gleich liegende in der festen Folge (methode.md, Schritt 6)
        c.value("groups (Folge)", basis_info["groups"], [g["code"] for g in actual["groups"]])
    if c.has("excludedGroups", actual, "excludedGroups"):
        c.value(
            "excludedGroups",
            dict(sorted(basis_info["excluded"].items())),
            dict(sorted((g["code"], g["members"]) for g in actual["excludedGroups"])),
        )
    if "axis" in actual:
        a = actual["axis"]
        c.value("axis.centerGroup", basis_info["center"], a.get("centerGroup"))
        c.value("axis.center", basis_info["coords"][basis_info["center"]], a.get("center"), ax)
        c.value("axis.explainedVariance", basis_info["explained"], a.get("explainedVariance"), ax)
        if c.has("axis.centerBootstrap", a, "centerBootstrap"):
            _bootstrap(c, "axis.centerBootstrap", basis_info["center_bootstrap"],
                       a["centerBootstrap"], bs, decimals)  # fmt: skip
    if c.has("orderStability", actual, "orderStability"):
        _bootstrap(c, "orderStability", basis_info["order_stability"],
                   actual["orderStability"], bs, decimals)  # fmt: skip

    _keyed(
        c,
        "coalitionTypes",
        _by(expected["coalitionTypes"], "type"),
        _by(actual["coalitionTypes"], "type"),
        {"count": 0, "share": s},
    )
    if c.has("alternativeDefinitions", actual, "alternativeDefinitions"):
        _keyed(
            c,
            "alternativeDefinitions",
            expected["alternativeDefinitions"],
            actual["alternativeDefinitions"],
            {"count": 0, "share": s},
        )
    if c.has("broadCenterBlocks", actual, "broadCenterBlocks"):
        c.value(
            "broadCenterBlocks",
            expected["broadCenterBlocks"],  # Codes alphabetisch, Folge zählt
            actual["broadCenterBlocks"],
        )
    if c.has("byVoteType", actual, "byVoteType"):
        _keyed(
            c,
            "byVoteType",
            expected["byVoteType"],
            actual["byVoteType"],
            {"votes": 0, "cross": 0, "share": s},
        )
    if c.has("perBusinessEqual", actual, "perBusinessEqual"):
        e, a = expected["perBusinessEqual"], actual["perBusinessEqual"]
        if e is None or a is None:
            # null genau bei 0 gezählten («Leere Ausschnitte»)
            if (e is None) != (a is None):
                c._report("perBusinessEqual", "Angabe fehlt oder ist zu viel", e, a)
        else:
            c.value("perBusinessEqual.businesses", e["businesses"], a["businesses"])
            if "votesWithoutBusiness" in a:  # ältere Exporte ohne das Feld
                c.value("perBusinessEqual.votesWithoutBusiness", e["votesWithoutBusiness"],
                        a["votesWithoutBusiness"])  # fmt: skip
            # Entscheid (DI-B2): unter min_businesses Geschäften kein Anteil. Das prüft P4.
            if not (a["share"] is None and e["businesses"] < min_businesses):
                c.value("perBusinessEqual.share", e["share"], a["share"], s)
    if c.has("sensitivity", actual, "sensitivity"):
        for k in sorted(set(expected["sensitivity"]) | set(actual["sensitivity"])):
            e, a = expected["sensitivity"].get(k), actual["sensitivity"].get(k)
            if e is None or a is None:
                c._report(f"sensitivity[{k}]", "Schwelle fehlt", e is not None, a is not None)
                continue
            c.value(f"sensitivity[{k}].votes", e["votes"], a["votes"])
            subs = {x: y for x, y in e.items() if x != "votes"}
            _keyed(
                c,
                f"sensitivity[{k}]",
                subs,
                {x: y for x, y in a.items() if x != "votes"},
                {"count": 0, "share": s},
            )
    if c.has("sideShareSensitivity", actual, "sideShareSensitivity"):
        e_ss, a_ss = expected["sideShareSensitivity"], actual["sideShareSensitivity"]
        for k in sorted(set(e_ss) | set(a_ss)):
            if k not in e_ss or k not in a_ss:
                c._report(f"sideShareSensitivity[{k}]", "Schwelle fehlt", k in e_ss, k in a_ss)
                continue
            c.value(f"sideShareSensitivity[{k}].votes", e_ss[k]["votes"], a_ss[k]["votes"])
            c.value(
                f"sideShareSensitivity[{k}].count",
                e_ss[k]["main"]["count"],
                a_ss[k]["main"]["count"],
            )
            c.value(
                f"sideShareSensitivity[{k}].share",
                e_ss[k]["main"]["share"],
                a_ss[k]["main"]["share"],
                s,
            )

    exp_co = _by(expected["coalitions"], "majority", "minority", "split")
    act_co = _by(actual["coalitions"], "majority", "minority", "split")
    for k in exp_co:
        exp_co[k] = {**exp_co[k], "voteIds": sorted(exp_co[k]["voteIds"])}
    for k in act_co:
        act_co[k] = {**act_co[k], "voteIds": sorted(act_co[k].get("voteIds", []))}
    _keyed(c, "coalitions", exp_co, act_co, {"type": 0, "count": 0, "share": s, "voteIds": 0})

    if c.has("agreementMatrix", actual, "agreementMatrix"):
        exp_m = {frozenset((m["a"], m["b"])): m for m in expected["agreementMatrix"]}
        act_m = {frozenset((m["a"], m["b"])): m for m in actual["agreementMatrix"]}
        exp_named = {"-".join(sorted(k)): v for k, v in exp_m.items()}
        act_named = {"-".join(sorted(k)): v for k, v in act_m.items()}
        _keyed(c, "agreementMatrix", exp_named, act_named, {"share": s, "n": 0})
    if c.has("cohesion", actual, "cohesion"):
        exp_c, act_c = _by(expected["cohesion"], "group"), _by(actual["cohesion"], "group")
        _keyed(c, "cohesion", exp_c, act_c, {"median": s})
        for g in sorted(set(exp_c) & set(act_c)):
            if "values" in act_c[g] and "values" in exp_c[g]:
                ev, av = exp_c[g]["values"], act_c[g]["values"]
                if len(ev) != len(av):
                    c._report(f"cohesion[{g}].values", "Anzahl Werte", len(ev), len(av))
                else:
                    for i, (x, y) in enumerate(zip(ev, av, strict=True)):
                        c.value(f"cohesion[{g}].values[{i}]", x, y, s)
    for key, fields in (
        ("majorityShare", {"count": 0, "share": s, "of": 0}),
        ("unity", {"unanimous": 0, "deviations": 0, "split": 0, "notPresent": 0, "of": 0}),
    ):
        if c.has(key, actual, key):
            _keyed(c, key, _by(expected[key], "group"), _by(actual[key], "group"), fields)
    if c.has("exampleVote", actual, "exampleVote"):
        e, a = expected["exampleVote"], actual["exampleVote"]
        if e is not None and "ambiguous" in e:
            findings.warning(
                "P2",
                "example_vote_ambiguous",
                f"{c.where}: exampleVote",
                "Mehrere Mehrheiten gleich häufig; die Regel legt keine Reihenfolge fest",
                expected=e["ambiguous"],
                actual=a and a.get("majority"),
            )
        elif (e is None) != (a is None):
            c._report("exampleVote", "Beispielabstimmung fehlt oder ist zu viel", e, a)
        elif e is not None:
            for name in ("voteId", "majority", "count", "fallback"):
                c.value(f"exampleVote.{name}", e[name], a.get(name))
            if c.has("exampleVote.tiedWith", a, "tiedWith"):
                tied = a["tiedWith"]
                # bis 0.9.1 Liste von Mehrheiten (ohne Reihenfolge), ab 0.9.2 Konstellationen,
                # die jüngste zuerst (Reihenfolge zählt)
                if tied and all(isinstance(t, list) for t in tied):
                    tied = sorted(tied)
                c.value("exampleVote.tiedWith", e["tiedWith"], tied)
            # Konstellation (ab Regeln 0.9.2): Minderheit und Fraktionen ohne Seite
            for name in ("minority", "split"):
                if name in e or name in a:
                    c.value(f"exampleVote.{name}", e.get(name), a.get(name))
    if c.has("groupCombinations", actual, "groupCombinations"):
        _keyed(
            c,
            "groupCombinations",
            _by(expected["groupCombinations"], "groups"),
            _by(actual["groupCombinations"], "groups"),
            {"seats": 0, "together": 0},
        )
    if "sittingDays" in expected and c.has("sittingDays", actual, "sittingDays"):
        c.value("sittingDays", expected["sittingDays"], actual["sittingDays"])

    exp_v, act_v = _by(expected["votes"], "id"), _by(actual["votes"], "id")
    for vid in sorted(set(exp_v) | set(act_v)):
        p = f"votes[{vid}]"
        if vid not in act_v or vid not in exp_v:
            c._report(p, "Abstimmung fehlt", vid in exp_v, vid in act_v)
            continue
        e, a = exp_v[vid], act_v[vid]
        for name in (
            "businessId",
            "voteType",
            "filtered",
            "filterReason",
            "coalitionType",
            "crossCampBecause",
            "outcome",
            "majority",
            "sittingDay",
        ):
            if name in e or name in a:
                if name in e and name not in a and name in ("crossCampBecause",):
                    c._report(f"{p}.{name}", "Feld fehlt im Export", e[name], None)
                    continue
                if name == "crossCampBecause" and "narrow" not in a.get(name, {}):
                    # Ältere Exporte ohne Kennzeichnung «knapp»
                    e_cmp = {k: v for k, v in (e.get(name) or {}).items() if k != "narrow"}
                    c.value(f"{p}.{name}", e_cmp or None, a.get(name))
                    continue
                c.value(f"{p}.{name}", e.get(name), a.get(name))
        if "result" in e and "result" in a:
            for name, val in e["result"].items():
                c.value(f"{p}.result.{name}", val, a["result"].get(name))
            if "required" in a["result"] and "required" not in e["result"]:
                c._report(
                    f"{p}.result.required",
                    "Qualifiziertes Mehr zu viel",
                    None,
                    a["result"]["required"],
                )
        if "groups" in e and "groups" in a:
            eg, ag = _by(e["groups"], "group"), _by(a["groups"], "group")
            fields = {
                "yes": 0,
                "no": 0,
                "abstain": 0,
                "absent": 0,
                "position": 0,
                "agreementIndex": s,
                "inMajority": 0,
            }
            if any("narrow" in x for x in a["groups"]) or "narrow" in str(
                a.get("crossCampBecause")
            ):
                fields["narrow"] = 0
            _keyed(c, f"{p}.groups", eg, ag, fields)
    c.finish()

    if strict:
        kind = actual.get("kind", "session")
        required = (NOT_RECOMPUTED - OPTIONAL_NOT_RECOMPUTED) | REQUIRED_BY_KIND.get(kind, set())
        for key in sorted(required - set(actual)):
            findings.error(
                "P2",
                "missing_field",
                f"{c.where}: {key}",
                "Feld fehlt im Export, obwohl er mit dem aktuellen Regelstand gerechnet ist",
            )

    seen = set(expected) | {"groups", "axis", "orderStability", "excludedGroups"}
    # Muster und Massstab rechnet patterns.py nach
    seen |= set(PATTERN_FIELDS) | {f for fs in PATTERN_FIELDS_BY_KIND.values() for f in fs}
    # Seite der Mehrheit rechnet majority_side.py nach
    seen.add(MAJORITY_SIDE_FIELD)
    for key in sorted(set(actual) - seen - NOT_RECOMPUTED):
        findings.info(
            "P2",
            "not_recomputed",
            f"{c.where}: {key}",
            "Feld im Export, das die Nachrechnung nicht kennt",
        )
