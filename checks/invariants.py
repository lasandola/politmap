"""Invarianten des Exports (P4). Brauchen keine Rohdaten, nur Export und Regeln."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .config import Rules, Tolerances
from .findings import Findings
from .raw import NO_GROUP
from .recompute import fixed_order

ZURICH = ZoneInfo("Europe/Zurich")
# Schlüssel, die auf Einzelpersonen hinweisen (Teilwort, ohne Gross-/Kleinschreibung), z. B.
# personIds, assemblyMember, lastName, ballots. Erlaubt sind sie nur mit reinen Anzahlen
# als Wert (excludedGroups[].members, group_position.min_members): Anzahlen nennen niemanden.
PERSON_KEY_PATTERN = re.compile(
    r"person|member|lastname|firstname|surname|canton|ballot|voting|councillor|parlamentarier",
    re.IGNORECASE,
)
# Amtliche Texte der Schnittstelle: Ein Name darin ist zitiert (z. B. «Antrag der Minderheit …»),
# nicht ausgewertet, und wird unverändert gezeigt (docs/methode.md, Entscheid vom 19.12.2026):
# kein Befund. draft deckt auch die Ratsbeschlüsse (drafts[].decisions[].name).
OFFICIAL_TEXT_KEYS = ("officialSummaryHtml", "meaningYes", "meaningNo", "subject", "title", "draft")
# KI-Texte eines Geschäfts (Sätze, Belege): Namen von Ratsmitgliedern dürfen dort stehen, wo sie
# zur Sache gehören (config/texts.yaml 0.22.0, docs/texte.md «Namen von Ratsmitgliedern»); den
# Hinweis person_name gibt der Export selbst (checks.warnings) und `checks texts`.
AI_TEXT_PATH = re.compile(r"businesses\.[^.\[]+\.texts(?:[.\[]|$)")
LANGS = {"de", "fr", "it"}


def min_businesses(rules: Rules) -> int:
    """Entscheid 6.12.2026 (DI-B2): Mindestzahl auch für Geschäfte."""
    value = rules.raw.get("filter", {}).get("min_businesses")
    return int(value) if value is not None else rules.min_counted_votes


def _walk(obj: object, path: str = ""):
    yield path, obj
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")


def check_report(
    rep: dict,
    rules: Rules,
    tol: Tolerances,
    seats_total: int,
    findings: Findings,
    allow_old_rules: bool = False,
    member_names: set[str] | None = None,
) -> None:
    rid = rep.get("id", "?")
    council = rep.get("council")

    def err(code: str, where: str, message: str, **kw) -> None:
        findings.error("P4", code, f"{rid}: {where}", message, **kw)

    votes = rep.get("votes", [])
    totals = rep.get("totals", {})
    counted_votes = [v for v in votes if not v.get("filtered")]

    # Summen
    if totals.get("counted", 0) + totals.get("filtered", 0) != totals.get("votes"):
        err(
            "totals_sum",
            "totals",
            "Gezählt + gefiltert ergibt nicht alle Abstimmungen",
            expected=totals.get("votes"),
            actual=totals,
        )
    if len(votes) != totals.get("votes"):
        err(
            "totals_votes",
            "totals.votes",
            "Anzahl Abstimmungen stimmt nicht mit der Liste",
            expected=len(votes),
            actual=totals.get("votes"),
        )
    if len(counted_votes) != totals.get("counted"):
        err(
            "totals_counted",
            "totals.counted",
            "Gezählte stimmen nicht mit der Liste",
            expected=len(counted_votes),
            actual=totals.get("counted"),
        )
    ct = {c["type"]: c for c in rep.get("coalitionTypes", [])}
    if sum(c["count"] for c in ct.values()) != totals.get("counted"):
        counts = {k: c["count"] for k, c in ct.items()}
        err(
            "coalition_types_sum",
            "coalitionTypes",
            "Lagerübergreifend + ein Lager ≠ gezählt",
            expected=totals.get("counted"),
            actual=counts,
        )
    cross_list = sum(v.get("coalitionType") == "cross_camp" for v in counted_votes)
    if "cross_camp" in ct and ct["cross_camp"]["count"] != cross_list:
        err(
            "cross_count",
            "coalitionTypes.cross_camp",
            "Anzahl passt nicht zu den Abstimmungen",
            expected=cross_list,
            actual=ct["cross_camp"]["count"],
        )

    # Mindestzahlen: kein Anteil unter der Mindestzahl, an keiner Stelle
    minimum = rules.min_counted_votes
    if rep.get("minVotes") != minimum:
        err(
            "min_votes",
            "minVotes",
            "Mindestzahl im Export weicht von rules.yaml ab",
            expected=minimum,
            actual=rep.get("minVotes"),
        )
    below = totals.get("counted", 0) < minimum
    if rep.get("belowMinimum") is not None and rep["belowMinimum"] != below:
        err(
            "below_minimum",
            "belowMinimum",
            "Kennzeichnung passt nicht zur Anzahl",
            expected=below,
            actual=rep["belowMinimum"],
        )
    for path, obj in _walk(rep):
        if not isinstance(obj, dict) or "share" not in obj or obj["share"] is None:
            continue
        if path.startswith(("votes", "sensitivity", "sideShareSensitivity")):
            continue  # Abstimmungen haben keine Anteile; Spannweiten prüft der Block unten
        if below:
            err(
                "share_below_minimum",
                path,
                "Anteil, obwohl die Bilanz unter der Mindestzahl liegt",
                expected=None,
                actual=obj["share"],
            )
            continue
        for key in ("votes", "of", "n"):
            if key in obj and obj[key] < minimum:
                err(
                    "share_below_minimum",
                    path,
                    f"Anteil bei {key} = {obj[key]} unter {minimum}",
                    expected=None,
                    actual=obj["share"],
                )
        if obj["share"] < -tol.share or obj["share"] > 1 + tol.share:
            err("share_range", path, "Anteil ausserhalb von 0 bis 1", actual=obj["share"])
    for name in ("sensitivity", "sideShareSensitivity"):
        for key, entry in (rep.get(name) or {}).items():
            n = entry.get("votes", 0)
            for sub, val in entry.items():
                if isinstance(val, dict) and val.get("share") is not None:
                    if below:
                        err(
                            "share_below_minimum",
                            f"{name}.{key}.{sub}",
                            "Anteil, obwohl die Bilanz unter der Mindestzahl liegt",
                            expected=None,
                            actual=val["share"],
                        )
                    elif n < minimum:
                        err(
                            "share_below_minimum",
                            f"{name}.{key}.{sub}",
                            f"Anteil bei {n} Abstimmungen unter {minimum}",
                            expected=None,
                            actual=val["share"],
                        )
                    elif abs(val["share"] - val["count"] / n) > tol.share:
                        err(
                            "share_ratio",
                            f"{name}.{key}.{sub}",
                            "Anteil ≠ Anzahl / Abstimmungen",
                            expected=val["count"] / n,
                            actual=val["share"],
                        )
    pbe = rep.get("perBusinessEqual")
    if pbe and pbe.get("share") is not None and pbe.get("businesses", 0) < min_businesses(rules):
        err(
            "share_below_min_businesses",
            "perBusinessEqual",
            f"Anteil bei {pbe['businesses']} Geschäften, Entscheid: unter "
            f"{min_businesses(rules)} nur Anzahl (DI-B2)",
            expected=None,
            actual=pbe["share"],
        )
    counted = totals.get("counted", 0)
    for path, entries in (
        ("coalitionTypes", rep.get("coalitionTypes", [])),
        ("coalitions", rep.get("coalitions", [])),
        ("alternativeDefinitions", list((rep.get("alternativeDefinitions") or {}).values())),
    ):
        for e in entries:
            if e.get("share") is not None and counted:
                if abs(e["share"] - e["count"] / counted) > tol.share:
                    err(
                        "share_ratio",
                        path,
                        "Anteil ≠ Anzahl / gezählt",
                        expected=e["count"] / counted,
                        actual=e["share"],
                    )
    for key, e in (rep.get("byVoteType") or {}).items():
        if e.get("share") is not None and abs(e["share"] - e["cross"] / e["votes"]) > tol.share:
            err(
                "share_ratio",
                f"byVoteType.{key}",
                "Anteil ≠ lagerübergreifend / Abstimmungen",
                expected=e["cross"] / e["votes"],
                actual=e["share"],
            )
    if sum(e["votes"] for e in (rep.get("byVoteType") or {}).values()) not in (0, counted):
        err("by_type_sum", "byVoteType", "Summe über die Typen ≠ gezählt", expected=counted)
    # Abstimmungstyp (methode.md «Keine Gewichte»): nur Werte der Regeln, und byVoteType zählt
    # genau die gezählten Abstimmungen jedes Typs (ein Typ steht nur, wenn er vorkommt).
    names = rules.vote_type_names
    unknown = sorted(
        {str(v.get("voteType")) for v in votes if v.get("voteType") not in names}
        | {str(k) for k in (rep.get("byVoteType") or {}) if k not in names}
    )
    if unknown:
        err("vote_type_value", "voteType", "Abstimmungstyp nicht in den Regeln",
            expected=sorted(names), actual=unknown)  # fmt: skip
    if votes and isinstance(rep.get("byVoteType"), dict):
        by_list: dict[str, dict[str, int]] = {}
        for v in counted_votes:
            e = by_list.setdefault(str(v.get("voteType")), {"votes": 0, "cross": 0})
            e["votes"] += 1
            e["cross"] += v.get("coalitionType") == "cross_camp"
        by_export = {
            k: {"votes": e.get("votes"), "cross": e.get("cross")}
            for k, e in rep["byVoteType"].items()
            if isinstance(e, dict)
        }
        if by_export != by_list:
            err("by_type_votes", "byVoteType", "Anzahlen passen nicht zu den Abstimmungen",
                expected=dict(sorted(by_list.items())),
                actual=dict(sorted(by_export.items())))  # fmt: skip

    # Fraktionen, Achse und Seiten
    groups = {g["code"]: g for g in rep.get("groups", [])}
    min_members = rules.min_members(council) if council else 1
    for g in rep.get("excludedGroups", []):
        if g["members"] >= min_members:
            err(
                "excluded_group_size",
                f"excludedGroups.{g['code']}",
                "Fraktion ausgeschlossen, obwohl gross genug",
                actual=g["members"],
            )
        if g["code"] in groups:
            err(
                "excluded_group_listed",
                f"groups.{g['code']}",
                "Ausgeschlossene Fraktion ausgewertet",
            )
    excluded = {g["code"] for g in rep.get("excludedGroups", [])}
    for code in groups:
        if code in (None, "", NO_GROUP):  # Fraktionslose nie als Fraktion (methode.md, Daten)
            err("no_group_listed", "groups", "Fraktionslose als Fraktion ausgewertet")
    if sum(g.get("seats", 0) for g in groups.values()) > seats_total:
        err("seats_sum", "groups", "Mehr Fraktionssitze als Ratssitze", expected=seats_total)
    if groups:
        _check_axis(rep, rules, err)
        _check_display_order(rep, groups, rules, rid, findings, err)

    # Einzelne Abstimmungen
    days = rep.get("sittingDays")
    qreq = rules.qualified_yes(council) if council else None
    for v in votes:
        w = f"votes[{v.get('id')}]"
        cb = v.get("crossCampBecause")
        if (v.get("coalitionType") == "cross_camp") != bool(cb):
            err("cross_because", w, "Lagerübergreifend ohne Begründung oder umgekehrt")
        if cb:
            if not cb.get("left") or not cb.get("right"):
                err("cross_sides", w, "Lagerübergreifend braucht links und rechts", actual=cb)
            for side in ("left", "right"):
                for c in cb.get(side, []):
                    if groups and groups.get(c, {}).get("side") != side:
                        err("cross_side_group", w, f"{c} steht nicht {side}", actual=cb)
            for c in cb.get("narrow", []):
                if c not in cb.get("left", []) + cb.get("right", []):
                    err("narrow_outside", w, f"{c} knapp, aber nicht auf der Siegerseite")
        if days is not None and "sittingDay" in v:
            i = v["sittingDay"]
            if not 1 <= i <= len(days) or days[i - 1] != str(v.get("start", ""))[:10]:
                err(
                    "sitting_day",
                    w,
                    "Sitzungstag passt nicht zum Datum",
                    expected=str(v.get("start", ""))[:10],
                    actual=i,
                )
        r = v.get("result")
        if r:
            yes, no = r["yes"], r["no"]
            total = yes + no + r["abstain"] + r["absent"] + r["president"]
            if total > seats_total:
                err("result_total", w, "Mehr Stimmen als Sitze", expected=seats_total, actual=total)
            if r.get("qualifiedMajority"):
                if r.get("required") != qreq:
                    err(
                        "qualified_required",
                        w,
                        "Schwelle des qualifizierten Mehrs",
                        expected=qreq,
                        actual=r.get("required"),
                    )
                want = "accepted" if yes >= (r.get("required") or 0) else "rejected"
            else:
                want = "accepted" if yes > no else ("rejected" if no > yes else "undetermined")
            if r.get("outcome") != want:
                err(
                    "outcome",
                    w,
                    "Ergebnis passt nicht zu den Stimmen",
                    expected=want,
                    actual=r.get("outcome"),
                )
            near = (min(yes, no) / (yes + no) if yes + no else 0.0) < rules.min_minority_share
            want_reason = "tie" if want == "undetermined" else ("near_unanimous" if near else None)
            if v.get("filterReason") != want_reason or v.get("filtered") != (
                want_reason is not None
            ):
                err(
                    "filter",
                    w,
                    "Filter passt nicht zu den Stimmen",
                    expected=want_reason,
                    actual=v.get("filterReason"),
                )
            sums = {k: 0 for k in ("yes", "no", "abstain", "absent")}
            winner = {"accepted": "yes", "rejected": "no"}.get(r.get("outcome"))
            for g in v.get("groups", []):
                if g["group"] in excluded or g["group"] not in groups:
                    err(
                        "group_not_analyzed",
                        w,
                        f"Stimmen einer nicht ausgewerteten Fraktion {g['group']}",
                    )
                for k in sums:
                    sums[k] += g[k]
                want_in = None
                if winner and g["position"] in ("yes", "no"):
                    want_in = g["position"] == winner
                if g.get("inMajority") != want_in:
                    err(
                        "in_majority",
                        f"{w}.{g['group']}",
                        "inMajority passt nicht zu Position",
                        expected=want_in,
                        actual=g.get("inMajority"),
                    )
                present = g["yes"] + g["no"] + g["abstain"]
                if g.get("narrow") and (g["position"] == "split" or present == 0):
                    err("narrow_split", f"{w}.{g['group']}", "Knapp ohne Position")
            for k, total_k in sums.items():
                if total_k > r[k]:
                    err(
                        "groups_exceed_result",
                        w,
                        f"Fraktionen haben mehr «{k}» als das Resultat",
                        expected=r[k],
                        actual=total_k,
                    )

    # Geschlossenheit und Kombinationen
    for u in rep.get("unity", []):
        s = u["unanimous"] + u["deviations"] + u["split"] + u["notPresent"]
        if s != u["of"] or u["of"] != counted:
            err(
                "unity_sum",
                f"unity.{u['group']}",
                "Klassen ergeben nicht die gezählten",
                expected=counted,
                actual=s,
            )
    for combo in rep.get("groupCombinations", []):
        want = sum(groups[c]["seats"] for c in combo["groups"] if c in groups)
        if combo["seats"] != want:
            name = "+".join(combo["groups"])
            err(
                "combination_seats",
                f"groupCombinations.{name}",
                "Sitze ≠ Summe der Fraktionssitze",
                expected=want,
                actual=combo["seats"],
            )
    ev = rep.get("exampleVote")
    if ev:
        match = next((v for v in votes if v["id"] == ev["voteId"]), None)
        if rep.get("kind") == "session" and match is None:
            err("example_vote_missing", "exampleVote", "Beispielabstimmung nicht in der Liste")
        if match is not None and match.get("filtered"):
            err("example_vote_filtered", "exampleVote", "Beispielabstimmung ist nicht gezählt")
    cs = rep.get("councilSeats")
    if cs and council:
        if cs.get("total") != seats_total:
            err(
                "council_seats",
                "councilSeats.total",
                "Sitze laut Gesetz",
                expected=seats_total,
                actual=cs.get("total"),
            )
        total = cs.get("total")
        if isinstance(total, int) and cs.get("absoluteMajority") != total // 2 + 1:
            err(
                "council_majority_total",
                "councilSeats.absoluteMajority",
                "Mehr als die Hälfte der Sitze",
                expected=total // 2 + 1,
                actual=cs.get("absoluteMajority"),
            )
        if cs.get("absoluteMajority") != qreq:
            err(
                "council_majority",
                "councilSeats.absoluteMajority",
                "Mehrheit aller Mitglieder",
                expected=qreq,
                actual=cs.get("absoluteMajority"),
            )

    # Quelle, Datum, Regeln, Status
    src = rep.get("source") or {}
    if "Parlamentsdienste" not in str(src.get("name", "")):
        err("source_name", "source.name", "Quelle fehlt", actual=src.get("name"))
    try:
        downloaded = datetime.fromisoformat(str(src.get("downloadedAt")))
    except ValueError:
        downloaded = None
        err("downloaded_at", "source.downloadedAt", "Downloadzeitpunkt fehlt oder ungültig")
    if not src.get("snapshot"):
        err("snapshot", "source.snapshot", "Snapshot fehlt")
    version = src.get("rulesVersion")
    if (src.get("rules") or {}).get("version") not in (None, version):
        err("rules_version_inner", "source.rules", "Regelversion doppelt und verschieden")
    if version != rules.version:
        sev = "warning" if allow_old_rules else "error"
        findings.add(
            "P4",
            sev,
            "rules_version",
            f"{rid}: source.rulesVersion",
            "Export rechnet mit anderem Regelstand als rules.yaml",
            expected=rules.version,
            actual=version,
        )
    if rep.get("status") == "final" and downloaded is not None and rep.get("end"):
        local = downloaded.astimezone(ZURICH).date() if downloaded.tzinfo else downloaded.date()
        if not local > date.fromisoformat(str(rep["end"])[:10]):
            err(
                "final_too_early",
                "status",
                "«endgültig», aber vor Sessionsende abgerufen",
                expected=f"nach {rep['end']}",
                actual=str(local),
            )

    _check_update_checks(rep.get("updates"), err)

    # Keine Personen: kein Feld mit Personenbezug (Fehler). Namen von Ratsmitgliedern dürfen seit
    # dem Entscheid vom 19.12.2026 in amtlichen Texten und KI-Texten stehen; an jeder anderen
    # Stelle bleibt ein voller Name ein Fehler, denn die Website zeigt keine Namen aus den
    # Stimmlisten (docs/methode.md), und ein Name in einem anderen Feld wäre ein Weg zur
    # Auswertung einzelner Ratsmitglieder.
    name_hits: set[str] = set()
    for path, obj in _walk(rep):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if PERSON_KEY_PATTERN.search(key) and not _only_counts(value):
                    err(
                        "person_key",
                        f"{path}.{key}" if path else key,
                        "Feld mit Personenbezug im Export",
                    )
        elif isinstance(obj, str) and member_names and any(n in obj for n in member_names):
            field = path.rsplit(".", 1)[0] if path.rsplit(".", 1)[-1] in LANGS else path
            if not (any(k in field for k in OFFICIAL_TEXT_KEYS) or AI_TEXT_PATH.match(field)):
                name_hits.add(field)
    for field in sorted(name_hits):
        err(
            "person_name",
            field,
            "Name eines Ratsmitglieds ausserhalb amtlicher Texte und KI-Texte",
            expected="amtlicher Text, KI-Text oder kein voller Name",
            actual="voller Name (nicht im Log)",
        )


CLOCK_TIME = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
UPDATE_CHECK_MINUTES = ("intervalMinutes", "nightGraceMinutes")
UPDATE_CHECK_TIMES = ("from", "until")


def _check_update_checks(updates: object, err: Callable[..., None]) -> None:
    """updates.checks (optional, config/schedule.yaml Block checks): Takt und Nachlauf ganze
    Minuten > 0, Fenster als Uhrzeit «HH:MM». Fehlende Schlüssel und Typen meldet das Schema."""
    block = updates.get("checks") if isinstance(updates, dict) else None
    if not isinstance(block, dict):
        return
    for key in UPDATE_CHECK_MINUTES:
        value = block.get(key)
        if key in block and (type(value) is not int or value <= 0):
            err("updates_checks", f"updates.checks.{key}", "Minuten keine ganze Zahl > 0",
                expected="ganze Zahl > 0", actual=value)  # fmt: skip
    for key in UPDATE_CHECK_TIMES:
        value = block.get(key)
        if key in block and not (isinstance(value, str) and CLOCK_TIME.fullmatch(value)):
            err("updates_checks", f"updates.checks.{key}", "Uhrzeit nicht im Format HH:MM",
                expected="HH:MM", actual=value)  # fmt: skip


def _check_axis(rep: dict, rules: Rules, err: Callable[..., None]) -> None:
    """Reihenfolge, Zentrum, Seiten und Schlüssel des Bootstraps (methode.md «Achse nachrechnen»),
    so weit sie ohne Rohdaten feststehen.

    axisPosition ist im Export auf 4 Stellen gerundet: Zwei Fraktionen können denselben Wert
    zeigen und auf verschiedenen Seiten stehen. Gleiche Werte lassen darum jede Seite zu,
    verschiedene nie dieselbe Koordinate. Die genaue Lage rechnet P2."""
    listed = rep.get("groups") or []
    axis = rep.get("axis") or {}
    center = axis.get("centerGroup")
    groups = {g["code"]: g for g in listed}
    pos = {c: g["axisPosition"] for c, g in groups.items()}

    # Reihenfolge: axisOrder 0, 1, … ist die Folge der Liste, die Koordinate fällt nie
    if [g["axisOrder"] for g in listed] != list(range(len(listed))):
        err("axis_order", "groups", "axisOrder ist nicht die Folge der Fraktionen",
            expected=list(range(len(listed))), actual=[g["axisOrder"] for g in listed])  # fmt: skip
    order = sorted(groups, key=lambda c: groups[c]["axisOrder"])
    for a, b in zip(order, order[1:], strict=False):
        if pos[a] > pos[b]:
            err("axis_order", f"groups.{b}", "axisOrder passt nicht zur Achsenposition",
                expected=f"mindestens {pos[a]} ({a})", actual=pos[b])  # fmt: skip

    # Zentrum: erste Fraktion, bei der die Sitze die Hälfte erreichen
    total = sum(groups[c].get("seats", 0) for c in order)
    acc, median = 0, None
    for c in order:
        acc += groups[c].get("seats", 0)
        if acc * 2 >= total:
            median = c
            break
    if center != median:
        err("center", "axis.centerGroup", "Nicht die sitzgewichtete Median-Fraktion",
            expected=median, actual=center)  # fmt: skip
    centers = [c for c in order if groups[c].get("side") == "center"]
    if center not in centers:
        err("center", "groups", "axis.centerGroup muss Zentrum sein",
            expected=center, actual=centers)  # fmt: skip
    if center in groups:
        cpos = pos[center]
        if axis.get("center") != cpos:
            err("center", "axis.center", "Nicht die Koordinate von axis.centerGroup",
                expected=cpos, actual=axis.get("center"))  # fmt: skip
        far = [c for c in centers if pos[c] != cpos]
        if far:
            err("center", "groups", "Zentrum sind nur Fraktionen an der Stelle von centerGroup",
                expected=[c for c in centers if c not in far], actual=centers)  # fmt: skip
        for c in order:
            side = groups[c].get("side")
            want = "left" if pos[c] < cpos else "right" if pos[c] > cpos else None
            if (want and side != want) or side not in SIDE_RANK:
                err("side", f"groups.{c}", "Seite passt nicht zur Achsenposition",
                    expected=want or sorted(SIDE_RANK), actual=side)  # fmt: skip
    ranks = [SIDE_RANK.get(groups[c].get("side"), 0) for c in order]
    if any(a > b for a, b in zip(ranks, ranks[1:], strict=False)):
        err("side", "groups", "Seiten laufen entlang der Achse nicht links, Zentrum, rechts",
            expected="links … Zentrum … rechts",
            actual=[f"{c} {groups[c].get('side')}" for c in order])  # fmt: skip
    fixed = fixed_order(centers, rules.group_order)
    if centers != fixed:
        err("axis_order", "groups", "Gleich liegende Fraktionen nicht in der festen Folge",
            expected=fixed, actual=centers)  # fmt: skip

    # Ausrichtung. Zeigt die Fraktion gerundet 0, entscheidet die Koordinate selbst (P2)
    pg = rules.positive_group
    if pg in groups:
        if pos[pg] < 0:
            err("axis_orientation", f"groups.{pg}", "Fraktion liegt nicht rechts (positiv)",
                expected="mindestens 0", actual=pos[pg])  # fmt: skip
    elif pos[first := fixed_order(groups, rules.group_order)[0]] > 0:
        err("axis_orientation", f"groups.{first}",
            f"Ohne {pg} liegt die erste Fraktion der festen Folge links (negativ)",
            expected="höchstens 0", actual=pos[first])  # fmt: skip

    # Bootstrap: beide leer (keine Stichprobe bestimmbar) oder alle Nachbarpaare und Anteile
    stability, center_bs = rep.get("orderStability"), axis.get("centerBootstrap")
    if not isinstance(stability, dict) or not isinstance(center_bs, dict):
        return  # älterer Export oder meldet das Schema
    pairs = [f"{a}<{b}" for a, b in zip(order, order[1:], strict=False)]
    if list(stability) != (pairs if center_bs else []):
        err("bootstrap", "orderStability", "Nicht die benachbarten Paare der Reihenfolge",
            expected=pairs if center_bs else {}, actual=list(stability))  # fmt: skip
    if list(center_bs) != sorted(center_bs) or set(center_bs) - set(groups):
        err("bootstrap", "axis.centerBootstrap", "Keine Fraktion oder nicht alphabetisch",
            expected=sorted(set(center_bs) & set(groups)), actual=list(center_bs))  # fmt: skip
    for path, values in (("orderStability", stability), ("axis.centerBootstrap", center_bs)):
        for k, x in values.items():
            if isinstance(x, bool) or not isinstance(x, int | float) or not 0 <= x <= 1:
                err("bootstrap", f"{path}.{k}", "Kein Anteil", expected="0 bis 1", actual=x)
    if center_bs and all(isinstance(x, int | float) for x in center_bs.values()):
        # Jeder Anteil ist höchstens um eine halbe letzte Stelle gerundet
        slack = len(center_bs) * 0.5 * 10 ** -(rules.bootstrap_decimals or 4) + 1e-9
        if abs(sum(center_bs.values()) - 1) > slack:
            err("bootstrap", "axis.centerBootstrap", "Anteile ergeben nicht 1",
                expected=1, actual=sum(center_bs.values()))  # fmt: skip


SIDE_RANK = {"left": 0, "center": 1, "right": 2}


def _check_display_order(
    rep: dict, groups: dict, rules: Rules, rid: str, findings: Findings, err
) -> None:
    """Feste Folge der Darstellung (E-A17) gegen die gerechneten Seiten (Supervision AC1).

    Die Seite zeigt die Fraktionen immer in derselben Folge. Laufen die gerechneten Seiten
    entlang dieser Folge nicht links, Zentrum, rechts, liest man aus der Grafik eine andere
    Lage als die Rechnung: Warnung, von Hand ansehen. Ohne Feld displayOrder keine Prüfung.
    """
    source = rep.get("source") or {}
    if source.get("rulesVersion") != rules.version and isinstance(source.get("rules"), dict):
        # displayOrder ist die Folge der Regeln, mit denen der Bericht gerechnet ist
        # (methode.md «Regelversion der Dateien»); den Regelstand selbst meldet rules_version
        rules = Rules(source["rules"], "source.rules")
    rule = (rules.raw.get("display") or {}).get("group_order")
    display = rep.get("displayOrder")
    if rule is not None:
        # Eine Quelle: rules.yaml display.group_order (ab Regeln 0.10.0) -> Export -> Seite
        if display is None:
            # Wie P2 (AB1): Pflicht nur, wenn der Export mit diesem Regelstand rechnet.
            # Ältere Exporte gegen die aktuellen Regeln: Hinweis (Supervision AF1).
            if (rep.get("source") or {}).get("rulesVersion") != rules.version:
                findings.info(
                    "P4",
                    "not_in_export",
                    f"{rid}: displayOrder",
                    "Feste Folge fehlt im Export (älterer Regelstand), nicht geprüft",
                )
                return
            err(
                "missing_field", "displayOrder", "Feste Folge fehlt im Export (display.group_order)"
            )
            return
        if list(display) != list(rule):
            err("display_order_rule", "displayOrder", "Folge weicht von rules.yaml ab",
                expected=rule, actual=display)  # fmt: skip
    if display is None:
        return
    missing = sorted(set(groups) - set(display))
    if missing:
        err("display_order_missing", "displayOrder", "Fraktion fehlt in der festen Folge",
            actual=missing)  # fmt: skip
    shown = [c for c in display if c in groups]
    sides = [groups[c].get("side") for c in shown]
    ranks = [SIDE_RANK.get(x, -1) for x in sides]
    if any(a > b for a, b in zip(ranks, ranks[1:], strict=False)):
        findings.warning(
            "P4",
            "display_order_sides",
            f"{rid}: displayOrder",
            "Gerechnete Seiten laufen entlang der festen Folge nicht links, Zentrum, rechts",
            expected="links … Zentrum … rechts",
            actual=", ".join(f"{c} {x}" for c, x in zip(shown, sides, strict=False)),
        )


def _only_counts(value: object) -> bool:
    """Zahl oder Zuordnung zu Zahlen (z. B. {"NR": 3}), keine Listen, Texte oder Objekte."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int | float):
        return True
    return isinstance(value, dict) and all(
        isinstance(v, int | float) and not isinstance(v, bool) for v in value.values()
    )


def check_scopes(reports: dict[str, dict], findings: Findings) -> None:
    """Legislatur = Summe ihrer Sessionen (nur mit gemeinsamer Legislaturachse)."""
    for rid, rep in reports.items():
        if rep.get("kind") != "legislature":
            continue
        sessions = [
            r for r in reports.values() if r.get("kind") == "session" and r.get("axisBasis") == rid
        ]
        listed = rep.get("sessions") or []
        if len(sessions) != len(listed):
            findings.warning(
                "P4",
                "scope_sessions_missing",
                rid,
                "Nicht alle Sessionen der Legislatur liegen vor, Summen nicht geprüft",
                expected=listed,
                actual=[r["id"] for r in sessions],
            )
            continue
        for key in ("votes", "counted", "filtered"):
            total = sum(r["totals"][key] for r in sessions)
            if total != rep["totals"][key]:
                findings.error(
                    "P4",
                    "scope_sum",
                    f"{rid}: totals.{key}",
                    "Legislatur ≠ Summe der Sessionen",
                    expected=total,
                    actual=rep["totals"][key],
                )
        cross = sum(
            c["count"] for r in sessions for c in r["coalitionTypes"] if c["type"] == "cross_camp"
        )
        own = sum(c["count"] for c in rep["coalitionTypes"] if c["type"] == "cross_camp")
        if cross != own:
            findings.error(
                "P4",
                "scope_sum",
                f"{rid}: coalitionTypes.cross_camp",
                "Legislatur ≠ Summe der Sessionen",
                expected=cross,
                actual=own,
            )
