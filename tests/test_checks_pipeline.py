"""checks/ gegen echte Pipeline-Ausgabe: muss bestehen, und manipulierte Daten müssen auffallen.

Negativtests (Supervision): Jede Prüfung muss an absichtlich veränderten Daten nachweislich
fehlschlagen, sonst gilt sie nicht als Prüfung.
"""

import copy
import json
import os
import subprocess
import sys

import pytest
from checks_fixtures import COMMITTEES, LEAD_NR, committee_name, write_snapshot

from checks.verify import run
from pipeline.config import load_rules
from pipeline.councils import council
from pipeline.export.patterns import add_patterns, top_patterns
from pipeline.export.session import build_report
from pipeline.metrics.coalitions import analyze
from pipeline.transform.parl_ws import load_session


def _build(folder):
    """Wie ein Einzellauf (pipeline/cli.py): Muster der Session selbst, kein Band."""
    tables = load_session(folder, council("NR"))
    rules = load_rules()
    result = analyze(tables["votes"], tables["ballots"], rules)
    titles = dict(tables["session_titles"].iter_rows())
    report = build_report(tables, result, rules, titles, folder.name)
    return add_patterns(
        report, top_patterns(report, rules.get("patterns", "count")), report["id"], rules
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("checks")
    folder = write_snapshot(root / "raw")
    return root, _build(folder)


@pytest.fixture(scope="module")
def built_committees(tmp_path_factory):
    """Wie built, Geschäft 2 mit federführenden und mitberichtenden Kommissionen (AD1)."""
    root = tmp_path_factory.mktemp("checks_committees")
    folder = write_snapshot(root / "raw", committees=True)
    return root, _build(folder)


def _verify(tmp_path, root, report, raw=True):
    export = tmp_path / "export"
    export.mkdir(exist_ok=True)
    (export / f"{report['id']}.json").write_text(json.dumps(report), encoding="utf-8")
    findings, meta = run([export], root / "raw" if raw else None, tmp_path / "bericht")
    return findings, meta


def _errors(findings):
    return {(f.check, f.code) for f in findings.errors()}


def test_pipeline_output_passes(built, tmp_path):
    root, report = built
    findings, meta = _verify(tmp_path, root, report)
    assert findings.ok, [f for f in findings.errors()][:5]
    # Grenzfälle sind wirklich in den Daten: Gleichstand, fast einstimmig, gespalten, X, Vakanz
    reasons = {v.get("filterReason") for v in report["votes"]}
    assert {"tie", "near_unanimous"} <= reasons
    assert any(g["position"] == "split" for v in report["votes"] for g in v["groups"])
    assert any(g["position"] == "abstain" for v in report["votes"] for g in v["groups"])
    assert any(v["result"]["qualifiedMajority"] for v in report["votes"])
    assert (tmp_path / "bericht" / "pruefbericht.md").exists()
    assert meta["reports"][0]["largestBusiness"]["counted"] > 0
    # Prüfbericht nennt keine Namen
    text = (tmp_path / "bericht" / "pruefbericht.json").read_text(encoding="utf-8")
    assert "Muster" not in text


def _set_group(report, vote_index, group, **values):
    for g in report["votes"][vote_index]["groups"]:
        if g["group"] == group:
            g.update(values)


def _counted_index(report):
    return next(i for i, v in enumerate(report["votes"]) if not v["filtered"])


MANIPULATIONS = {
    # Nachrechnung (P2) und Invarianten (P4) müssen Abweichungen im Export finden
    "position": (lambda r: _set_group(r, _counted_index(r), "S", position="abstain"),
                 {("P2", "mismatch")}),
    "coalition_type": (
        lambda r: r["votes"][_counted_index(r)].update(
            coalitionType="one_camp"
            if r["votes"][_counted_index(r)]["coalitionType"] == "cross_camp" else "cross_camp"),
        {("P2", "mismatch"), ("P4", "cross_because")}),
    "share": (lambda r: r["coalitionTypes"][0].update(share=0.9), {("P2", "mismatch"),
                                                                   ("P4", "share_ratio")}),
    "count": (lambda r: r["coalitionTypes"][0].update(count=r["coalitionTypes"][0]["count"] + 1),
              {("P2", "mismatch"), ("P4", "coalition_types_sum")}),
    "outcome": (lambda r: r["votes"][_counted_index(r)]["result"].update(outcome="rejected"),
                {("P2", "mismatch"), ("P4", "outcome")}),
    "seats": (lambda r: r["groups"][0].update(seats=r["groups"][0]["seats"] + 1),
              {("P2", "mismatch"), ("P4", "combination_seats")}),
    "center_side": (lambda r: r["groups"][0].update(side="center"),
                    {("P2", "mismatch"), ("P4", "center")}),
    # Bootstrap und Folge genau nach der Methode («Achse nachrechnen», 22.12.2026)
    "order_stability": (lambda r: r["orderStability"].update(
        {k: abs(v - 0.02) for k, v in r["orderStability"].items()}), {("P2", "mismatch")}),
    "order_stability_pairs": (lambda r: r.update(
        orderStability=dict(reversed(r["orderStability"].items()))),
        {("P2", "mismatch"), ("P4", "bootstrap")}),
    "center_never_drawn": (lambda r: r["axis"]["centerBootstrap"].update(ZZ=0.0),
                           {("P2", "mismatch"), ("P4", "bootstrap")}),
    "groups_order": (lambda r: r["groups"].reverse(), {("P2", "mismatch"), ("P4", "axis_order")}),
    "broad_blocks_order": (lambda r: r["broadCenterBlocks"]["0.35"].reverse(),
                           {("P2", "mismatch")}),
    "without_business": (lambda r: r["perBusinessEqual"].update(votesWithoutBusiness=1),
                         {("P2", "mismatch")}),
    "axis_flip": (lambda r: [g.update(axisPosition=-g["axisPosition"]) for g in r["groups"]],
                  {("P2", "mismatch"), ("P4", "axis_orientation")}),
    "person_key": (lambda r: r["groups"][0].update(lastName="Muster"), {("P4", "person_key")}),
    # Frischer Export ohne Feld: Die Seite blendete den Abschnitt still aus (Supervision AB1)
    "missing_field": (lambda r: r.pop("exampleVote"), {("P2", "missing_field")}),
    # Nicht nachgerechnet, aber für Mehrheitsrechner und Einstieg nötig (Supervision AB2)
    "missing_council_seats": (lambda r: r.pop("councilSeats"), {("P2", "missing_field")}),
    "council_majority": (lambda r: r["councilSeats"].update(absoluteMajority=100),
                         {("P4", "council_majority"), ("P4", "council_majority_total")}),
    # Neues Feld mit anderem Namen (Supervision Y1): Teilwort, nicht exakter Name
    "person_ids": (lambda r: r["votes"][0].update(personIds=[101, 102]), {("P4", "person_key")}),
    "member_objects": (lambda r: r["groups"][0].update(Members=[{"id": 1}]),
                       {("P4", "person_key")}),
    "person_name": (lambda r: r["groups"][0]["name"].update(de="Fraktion Test Muster3"),
                    {("P4", "person_name")}),
    "rules_version": (lambda r: r["source"].update(rulesVersion="0.0.1"),
                      {("P4", "rules_version")}),
    "final_too_early": (lambda r: r.update(status="final"), {("P4", "final_too_early")}),
    "filtered": (lambda r: r["votes"][_counted_index(r)].update(filtered=True,
                                                                  filterReason="near_unanimous"),
                 {("P2", "mismatch"), ("P4", "filter")}),
    "unity": (lambda r: r["unity"][0].update(split=r["unity"][0]["split"] + 1),
              {("P2", "mismatch"), ("P4", "unity_sum")}),
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(MANIPULATIONS))
def test_manipulated_export_fails(built, tmp_path, name):
    root, report = built
    report = copy.deepcopy(report)
    change, expected = MANIPULATIONS[name]
    change(report)
    findings, _ = _verify(tmp_path, root, report)
    assert not findings.ok
    assert expected <= _errors(findings), _errors(findings)


def test_share_below_minimum_fails(built, tmp_path):
    """Entscheid: unter 30 gezählten Abstimmungen kein Anteil, an keiner Stelle."""
    root, report = built
    report = copy.deepcopy(report)
    for v in report["votes"][:12]:
        v["filtered"], v["filterReason"] = True, "near_unanimous"
    report["totals"]["counted"] -= 12
    report["totals"]["filtered"] += 12
    findings, _ = _verify(tmp_path, root, report, raw=False)
    assert ("P4", "share_below_minimum") in _errors(findings)


def test_per_business_share_below_minimum_fails(built, tmp_path):
    """Entscheid (DI-B2): unter 30 Geschäften nur die Anzahl."""
    root, report = built
    report = copy.deepcopy(report)
    report["perBusinessEqual"] = {"businesses": 2, "share": 0.5}
    findings, _ = _verify(tmp_path, root, report, raw=False)
    assert ("P4", "share_below_min_businesses") in _errors(findings)


def test_raw_data_tampering_fails(built, tmp_path):
    """P1: Einzelstimmen, die nicht zum Resultat passen, oder doppelte Mitglieder."""
    root, report = built
    folder = next((root / "raw").rglob("votings"))
    target = folder / "2_p000.json"
    original = target.read_text(encoding="utf-8")
    try:
        data = json.loads(original)
        ballots = data["payload"]["content"]
        ballots[10]["decision"]["token"] = "-" if ballots[10]["decision"]["token"] != "-" else "+"
        ballots.append(copy.deepcopy(ballots[0]))
        target.write_text(json.dumps(data), encoding="utf-8")
        findings, _ = _verify(tmp_path, root, report)
        assert {("P1", "tally_mismatch"), ("P1", "duplicate_member")} <= _errors(findings)
    finally:
        target.write_text(original, encoding="utf-8")


def test_old_release_with_rules_from_export(built, tmp_path):
    """Ältere Releases: mit ihren eigenen Regeln nachrechnen, alter Stand nur als Warnung."""
    root, report = built
    report = copy.deepcopy(report)
    report["source"]["rulesVersion"] = report["source"]["rules"]["version"] = "0.6.0"
    report.pop("unity")  # gab es damals noch nicht: nur Hinweis, kein Fehler
    export = tmp_path / "export"
    export.mkdir()
    (export / "alt.json").write_text(json.dumps(report), encoding="utf-8")
    findings, _ = run([export], root / "raw", None, rules_from_exports=True, allow_old_rules=True)
    assert findings.ok
    assert "rules_version_old" in findings.codes("warning")
    assert "not_in_export" in findings.codes("info")


def _build_legislature(root, autumn_votes: int, successor: bool = False):
    """Zwei Sessionen über build: Legislatur, Sessionen und Sachbereiche mit gemeinsamer Achse.

    successor: In der letzten Session stimmt in einer frühen Abstimmung ein anderes
    RL-Mitglied (Nachfolge innerhalb der Session).
    """
    from datetime import date

    from checks_fixtures import SESSION

    from pipeline import build

    raw = root / "raw" / "parl_ws"
    autumn = {**SESSION, "id": 9998, "name": "Herbst", "start": "2026-09-07", "end": "2026-09-25"}
    folders = {
        9998: write_snapshot(raw, autumn_votes, "20261205T160000Z", autumn, vid_offset=1000),
        9999: write_snapshot(raw, 40),
    }
    if successor:
        path = folders[9999] / "votings" / "5_p000.json"
        env = json.loads(path.read_text(encoding="utf-8"))
        rl = next(
            b for b in env["payload"]["content"]
            if b["assemblyMember"]["parliamentaryGroup"]["code"] == "RL"
        )  # fmt: skip
        rl["assemblyMember"]["id"] = 9001
        path.write_text(json.dumps(env), encoding="utf-8")
    mp = pytest.MonkeyPatch()
    mp.setattr(build, "RAW", raw.parent)
    mp.setattr(build, "today", lambda: date(2026, 12, 6))
    mp.setattr(build.parl_ws, "list_sessions", lambda leg: [autumn, SESSION])
    mp.setattr(build, "snapshot_for", lambda c, s, **_: folders[s["id"]])
    mp.setattr(build.transform, "write_clean", lambda *a: None)
    out = root / "web"
    try:
        build.build_legislature(council("NR"), 52, load_rules(), out)
    finally:
        mp.undo()
    reports = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in out.glob("nr-*.json")
        if not p.name.endswith(".head.json")  # Kopfdateien: eigener Abgleich in checks
    }
    return raw, reports


@pytest.fixture(scope="module")
def built_legislature(tmp_path_factory):
    return _build_legislature(tmp_path_factory.mktemp("legislatur"), 40)


def _verify_all(tmp_path, raw, reports):
    export = tmp_path / "export"
    export.mkdir(exist_ok=True)
    for rid, rep in reports.items():
        (export / f"{rid}.json").write_text(json.dumps(rep), encoding="utf-8")
    return run([export], raw, tmp_path / "bericht")


def test_legislature_build_passes(built_legislature, tmp_path):
    raw, reports = built_legislature
    assert {"nr-9998", "nr-9999", "nr-leg52", "nr-leg52-t1", "nr-leg52-t2"} <= set(reports)
    findings, meta = _verify_all(tmp_path, raw, reports)
    assert findings.ok, [f for f in findings.errors()][:5]
    # Jeder Ausschnitt wurde nachgerechnet, nicht nur auf Invarianten geprüft. Die neueren
    # Fassungen offener Geschäfte sind kein Bericht (eigene Prüfung, checks/open_businesses.py).
    assert {r["id"] for r in meta["reports"]} == set(reports) - {"nr-leg52-open"}


def test_successor_within_last_session(tmp_path):
    # Wechsel innerhalb der letzten Session: Sitze aus deren letzter Abstimmung, nicht aus
    # allen Mitgliedern der Session (sonst RL 28 statt 27, Zeitplan-Lauf 7.12.2026).
    raw, reports = _build_legislature(tmp_path, 40, successor=True)
    rl = next(g for g in reports["nr-leg52"]["groups"] if g["code"] == "RL")
    assert rl["seats"] == 27
    findings, _ = _verify_all(tmp_path, raw, reports)
    assert findings.ok, [f for f in findings.errors()][:5]


@pytest.mark.parametrize("rid", ["nr-leg52", "nr-leg52-t1", "nr-9998"])
def test_legislature_manipulation_fails(built_legislature, tmp_path, rid):
    raw, reports = built_legislature
    bad = copy.deepcopy(reports)
    vote = next(v for v in bad[rid]["votes"] if v["coalitionType"] == "cross_camp")
    vote["coalitionType"] = "one_camp"
    findings, _ = _verify_all(tmp_path, raw, bad)
    assert ("P2", "vote_coalition_type") in _errors(findings) or not findings.ok
    assert any(rid in f.where for f in findings.errors())


def test_agreement_pair_below_minimum(tmp_path):
    """30 gezählte Abstimmungen, RL einmal gespalten: Paare mit RL beruhen auf 29 Abstimmungen.

    Mindestzahl gilt für jeden Ausschnitt (Supervision U3). Ein Anteil der Matrix auf
    29 gemeinsamen Abstimmungen fehlt, wie bei Sensitivität (B1) und Typ (DI-B8, PR 24).
    """
    raw, reports = _build_legislature(tmp_path, 32)
    pair = next(p for p in reports["nr-9998"]["agreementMatrix"] if "RL" in (p["a"], p["b"]))
    assert pair["n"] < 30 and pair["share"] is None
    findings, _ = _verify_all(tmp_path, raw, reports)
    assert findings.ok, [f for f in findings.errors()][:5]
    # Negativtest: Anteil auf 29 Abstimmungen wieder eingesetzt
    bad = copy.deepcopy(reports)
    next(p for p in bad["nr-9998"]["agreementMatrix"] if p["n"] < 30).update(share=0.5)
    findings, _ = _verify_all(tmp_path, raw, bad)
    assert ("P4", "share_below_minimum") in _errors(findings)


def _check_codes(report, rules):
    from checks.config import load_tolerances
    from checks.findings import Findings
    from checks.invariants import check_report

    f = Findings()
    check_report(report, rules, load_tolerances(), 200, f, allow_old_rules=True)
    return {x.code for x in f.errors()}, f.codes("warning")


def _rules_with_display(order):
    """Regeln aus checks/ mit oder ohne display.group_order, unabhängig vom Stand in config/."""
    from checks.config import Rules
    from checks.config import load_rules as load_check_rules

    raw = {k: v for k, v in load_check_rules().raw.items() if k != "display"}
    if order is not None:
        raw["display"] = {"group_order": order}
    return Rules(raw, "test")


def test_display_order_against_sides(built):
    """Feste Folge (E-A17): Warnung, wenn die gerechneten Seiten ihr nicht folgen (AC1)."""
    _, report = built
    report = {k: v for k, v in report.items() if k != "displayOrder"}
    rules = _rules_with_display(None)
    groups = {g["code"]: g for g in report["groups"]}
    by_axis = sorted(groups, key=lambda c: groups[c]["axisPosition"])

    errors, warnings = _check_codes({**report, "displayOrder": by_axis}, rules)
    assert not errors and "display_order_sides" not in warnings

    # Zentrum an den Rand gestellt: Grafik und Rechnung widersprechen sich
    center = next(c for c in by_axis if groups[c]["side"] == "center")
    crossed = [center] + [c for c in by_axis if c != center]
    errors, warnings = _check_codes({**report, "displayOrder": crossed}, rules)
    assert not errors and "display_order_sides" in warnings

    errors, _ = _check_codes({**report, "displayOrder": by_axis[1:]}, rules)
    assert "display_order_missing" in errors


def test_display_order_from_rules(built):
    """Ab Regeln 0.10.0 steht die Folge in rules.yaml (display.group_order): Pflicht im Export."""
    _, report = built
    report = {k: v for k, v in report.items() if k != "displayOrder"}
    order = ["G", "S", "GL", "M-E", "RL", "V"]
    rules = _rules_with_display(order)

    assert "missing_field" in _check_codes(report, rules)[0]
    errors, _ = _check_codes({**report, "displayOrder": order}, rules)
    assert not {"missing_field", "display_order_rule"} & errors
    errors, _ = _check_codes({**report, "displayOrder": list(reversed(order))}, rules)
    assert "display_order_rule" in errors
    # Ohne Regel (ältere Releases) keine Pflicht
    assert "missing_field" not in _check_codes(report, _rules_with_display(None))[0]
    # Älterer Export gegen die aktuellen Regeln (ohne --rules-from-export): nur Hinweis (AF1)
    old = {**report, "source": {**report["source"], "rulesVersion": "0.9.2"}}
    assert "missing_field" not in _check_codes(old, rules)[0]


def _committee(organ_id):
    return {lang: committee_name(organ_id, lang) for lang in ("de", "fr", "it")}


# Kommission im Export -> erwartete Fehler und Warnungen (Supervision AD1)
COMMITTEE_CASES = {
    "lead": (_committee(LEAD_NR), set(), set()),
    "language": (
        {**_committee(LEAD_NR), "fr": committee_name(10002, "fr")},
        {"committee_languages_differ"},
        set(),
    ),
    "co_report": (_committee(10002), {"committee_not_lead"}, set()),
    "other_council": (_committee(10021), {"committee_not_lead"}, set()),
    "ended": (_committee(10030), {"committee_not_lead"}, set()),
    "unknown": (
        {**_committee(LEAD_NR), "it": "Commissione inventata"},
        {"committee_not_in_raw"},
        set(),
    ),
    "missing": (None, set(), {"committee_missing"}),
}


def _committee_codes(findings, severity):
    return {f.code for f in findings.items if f.severity == severity and "committee" in f.code}


@pytest.mark.parametrize("case", sorted(COMMITTEE_CASES))
def test_committee_against_raw(built_committees, tmp_path, case):
    """Kommission: federführend, eigener Rat, in allen Sprachen dieselbe (P1, AD1)."""
    root, report = built_committees
    value, errors, warnings = COMMITTEE_CASES[case]
    report = copy.deepcopy(report)
    business = report["businesses"]["2"]
    business.pop("committee", None)
    business.pop("committees", None)  # hier die einzelne Kommission (ältere Exporte)
    if value is not None:
        business["committee"] = value
    findings, _ = _verify(tmp_path, root, report)
    assert _committee_codes(findings, "error") == errors
    assert _committee_codes(findings, "warning") == warnings


def test_committee_from_pipeline(built_committees, tmp_path):
    """Die Pipeline wählt dieselbe Kommission wie die Prüfung, obwohl jede Sprache die
    Kommissionen in anderer Reihenfolge führt."""
    root, report = built_committees
    business = report["businesses"]["2"]
    if "committees" in business:  # seit AS1 alle federführenden
        assert business["committees"] == [_committee(LEAD_NR)]
    if "committee" in business:  # veraltet, in älteren Exporten
        assert business["committee"] == _committee(LEAD_NR)
    assert "committees" in business or "committee" in business
    assert len(COMMITTEES) > 2
    findings, _ = _verify(tmp_path, root, report)
    assert findings.ok, [f for f in findings.errors()][:5]


_EXPORT_SCRIPT = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from test_checks_pipeline import _build
print(json.dumps(_build(Path(sys.argv[1])), sort_keys=True, ensure_ascii=False))
"""


def test_export_deterministic(built_committees, tmp_path):
    """Zweimal rechnen ergibt denselben Export (Supervision AD1, hilft auch beim Vergleich
    gegen den letzten Release). Getrennte Prozesse mit anderem Hash-Seed und Threads."""
    root, _ = built_committees
    folder = next((root / "raw").rglob("session.json")).parent
    outputs = []
    for seed, threads in (("1", "1"), ("2", "4")):
        env = {**os.environ, "PYTHONHASHSEED": seed, "POLARS_MAX_THREADS": threads}
        done = subprocess.run(
            [sys.executable, "-c", _EXPORT_SCRIPT, str(folder), os.path.dirname(__file__)],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        outputs.append(done.stdout)
    assert outputs[0] == outputs[1]


@pytest.fixture(scope="module")
def built_many(tmp_path_factory):
    """Session mit 37 Geschäften, mehr als min_businesses: perBusinessEqual hat einen Anteil."""
    root = tmp_path_factory.mktemp("checks_many")
    folder = write_snapshot(root / "raw", n_votes=220, n_businesses=37)
    return root, folder


def test_many_businesses_pass(built_many, tmp_path):
    root, folder = built_many
    report = _build(folder)
    assert report["perBusinessEqual"]["businesses"] == 37
    assert report["perBusinessEqual"]["share"] is not None
    findings, _ = _verify(tmp_path, root, report)
    assert findings.ok, [f for f in findings.errors()][:5]


def test_export_deterministic_many_businesses(built_many):
    """Wie test_export_deterministic, aber mit 37 Geschäften. Mit zwei Geschäften hängt der
    Mittelwert nie von der Reihenfolge ab, darum fand der Test Befund BP nicht (Supervision
    BP2): perBusinessEqual wechselte in der letzten Stelle, der Zeitplan meldete changed=true
    ohne neue Daten. Behoben in PR 85 (feste Reihenfolge vor dem Mittelwert)."""
    _, folder = built_many
    outputs = set()
    # Die Reihenfolge nach group_by wechselt zufällig: mehrere Läufe, damit es auffällt.
    for i, threads in enumerate(("1", "4", "8", "2", "3", "4", "8", "16")):
        env = {**os.environ, "PYTHONHASHSEED": str(i + 1), "POLARS_MAX_THREADS": threads}
        done = subprocess.run(
            [sys.executable, "-c", _EXPORT_SCRIPT, str(folder), os.path.dirname(__file__)],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        outputs.add(done.stdout)
    assert len(outputs) == 1


def _texts(business):
    """KI-Texte in der Form des Exports (businesses[].texts), Zitate aus der Ausgangslage."""

    def sentence(text, quote="Der Bundesrat beantragt das Testgesetz."):
        fact = {"id": "f1", "field": "initialSituation", "lang": "de", "quote": quote}
        return [{"text": text, "facts": [fact]}]

    per_lang = {lang: sentence(f"Satz {lang}.") for lang in ("de", "fr", "it")}
    return {
        "teaser": copy.deepcopy(per_lang),
        "summary": copy.deepcopy(per_lang),
        "summaryEasy": copy.deepcopy(per_lang),
        "review": {"status": "unreviewed", "date": None, "languages": []},
        "checks": {"status": "warn", "aiCheck": False, "warnings": ["ai_check_missing"]},
        "generated": {
            "date": "2026-12-06",
            "model": "test",
            "label": "Test",
            "family": "t",
            "configVersion": "0",
            "promptVersion": "0",
        },  # fmt: skip
        "source": {
            "snapshot": "x",
            "downloadedAt": "x",
            "fields": ["initialSituation"],
            "url": business["urls"]["curiaVista"],
        },  # fmt: skip
    }


def _set_quote(t, quote, field="initialSituation"):
    t["summary"]["de"][0]["facts"][0].update(quote=quote, field=field)


# Manipulation der KI-Texte -> erwarteter Fehler (E-K10, E-K11: ohne zweite KI-Prüfung im MVP)
TEXT_CASES = {
    "ok": (lambda t: None, set()),
    "quote_across_paragraphs": (
        lambda t: _set_quote(t, "Testgesetz. Es gilt ab 2027."), set()),
    "quote_in_french": (
        lambda t: t["summary"]["fr"][0]["facts"][0].update(
            lang="fr", quote="Le Conseil fédéral propose la loi d'essai."), set()),
    "quote_changed": (lambda t: _set_quote(t, "Der Bundesrat beantragt das Testgesetz nicht."),
                      {"text_quote_not_found"}),
    "quote_other_field": (lambda t: _set_quote(t, "Der Bundesrat beantragt das Testgesetz.",
                                               "submittedText"), {"text_quote_not_found"}),
    "quote_unknown_field": (lambda t: _set_quote(t, "Es gilt ab 2027.", "erfunden"),
                            {"text_quote_field"}),
    "status_fail": (lambda t: t["checks"].update(status="fail"), {"text_check_failed"}),
    "unchecked_as_ok": (lambda t: t["checks"].update(status="ok", warnings=[]),
                        {"text_ai_check_label"}),
    "reviewed_without_languages": (
        lambda t: t["review"].update(status="reviewed", date="2026-12-07"),
        {"text_review_incomplete"}),
    "language_missing": (lambda t: t["teaser"].pop("it"), {"text_language_missing"}),
    "other_business": (lambda t: t["source"].update(url="https://www.parlament.ch/x"),
                       {"text_source_url"}),
    # Freigabe pro Textart (config/texts.yaml release.per_kind, docs/texte.md)
    "withheld_easy": (lambda t: _withhold(t, "summaryEasy"), set()),
    "withheld_teaser": (lambda t: _withhold(t, "teaser"), {"text_withheld"}),
    "withheld_with_sentences": (lambda t: t["checks"].update(withheld=["summary"]),
                                {"text_withheld"}),
    "withheld_but_ok": (lambda t: (_withhold(t, "summary"), t["checks"].update(
        status="ok", aiCheck=True, warnings=[])), {"text_withheld"}),
}  # fmt: skip


def _withhold(t, kind):
    t[kind] = {lang: [] for lang in ("de", "fr", "it")}
    t["checks"]["withheld"] = [kind]
    t["checks"].update(aiCheck=True, warnings=[])


def _stored_file(texts: dict, rules: list, findings: list) -> dict:
    """Gespeicherte Datei (content/businesses/<id>.yaml) mit denselben Sätzen wie der Export."""
    per_lang = {
        lang: {kind: [{"text": s["text"]} for s in texts[kind][lang]] for kind in texts_kinds()}
        for lang in ("de", "fr", "it")
    }
    return {"texts": per_lang, "checks": {"rules": rules, "ai": {"findings": findings}}}


def texts_kinds():
    return ("teaser", "summary", "summaryEasy")


@pytest.mark.parametrize(
    "rules, findings, withhold, expected",
    [
        # Befund fail in der einfachen Sprache, die gesperrt ist: in Ordnung
        ([], [{"lang": "de", "text": "summaryEasy"}], "summaryEasy", set()),
        # Befund fail in der Zusammenfassung, aber die einfache Sprache ist gesperrt
        ([], [{"lang": "de", "text": "summary"}], "summaryEasy", {"text_withheld"}),
        # Regel fail in einer erschienenen Textart (ganzer Text erschienen)
        ([{"check": "banned_term", "level": "fail", "lang": "fr", "text": "teaser"}], [], None,
         {"text_withheld"}),
        # Befund fail ohne Textart
        ([{"check": "quote_not_found", "level": "fail", "lang": "de"}], [], "summary",
         {"text_withheld"}),
        # Regel warn sperrt nichts
        ([{"check": "readability", "level": "warn", "lang": "de", "text": "summary"}], [], None,
         set()),
    ],
)  # fmt: skip
def test_texts_against_stored_file(
    built_committees, tmp_path, monkeypatch, rules, findings, withhold, expected
):
    """Freigabe pro Textart: Die Nachrechnung liest die gespeicherten Befunde selbst
    (content/businesses/<id>.yaml) und findet eine erschienene Textart mit Befund fail."""
    import yaml

    from checks import texts as check_texts_module

    root, report = built_committees
    report = copy.deepcopy(report)
    business = report["businesses"]["2"]
    business["texts"] = _texts(business)
    if withhold:
        _withhold(business["texts"], withhold)
    folder = tmp_path / "content"
    folder.mkdir()
    full = _texts(business)  # gespeicherte Datei hat alle Sätze
    (folder / f"{business['id']}.yaml").write_text(
        yaml.safe_dump(_stored_file(full, rules, findings), allow_unicode=True), encoding="utf-8"
    )
    monkeypatch.setattr(check_texts_module, "CONTENT", folder)
    check_texts_module._stored.cache_clear()
    try:
        found, _ = _verify(tmp_path, root, report)
    finally:
        check_texts_module._stored.cache_clear()
    assert {f.code for f in found.errors() if f.code.startswith("text_")} == expected


@pytest.mark.parametrize("case", sorted(TEXT_CASES))
def test_texts(built_committees, tmp_path, case):
    """KI-Texte: Kennzeichnung stimmt, jedes Zitat steht wörtlich im amtlichen Feld."""
    root, report = built_committees
    report = copy.deepcopy(report)
    business = report["businesses"]["2"]
    business["texts"] = _texts(business)
    manipulate, expected = TEXT_CASES[case]
    manipulate(business["texts"])
    findings, _ = _verify(tmp_path, root, report)
    assert {f.code for f in findings.errors() if f.code.startswith("text_")} == expected


# --- Kopfdateien <id>.head.json (Performance: Seiten laden nur den Kopf) ----------------------


def _with_head(tmp_path, root, report, head):
    export = tmp_path / "export"
    export.mkdir(exist_ok=True)
    (export / f"{report['id']}.json").write_text(json.dumps(report), encoding="utf-8")
    if head is not None:
        name = f"{head.pop('_name', report['id'])}.head.json"
        (export / name).write_text(json.dumps(head), encoding="utf-8")
    findings, _ = run([export], root / "raw", tmp_path / "bericht")
    return findings


def _head(report):
    return {k: v for k, v in report.items() if k not in ("votes", "businesses")}


def test_head_equal_to_report_passes(built, tmp_path):
    root, report = built
    findings = _with_head(tmp_path, root, report, _head(report))
    assert findings.ok, [f for f in findings.errors()][:5]
    assert not {c for c in findings.codes() if c.startswith("head_")}


def test_export_without_heads_passes(built, tmp_path):
    """Älterer Export ohne Kopfdateien: kein Fehler, die Website lädt den ganzen Bericht."""
    root, report = built
    findings = _with_head(tmp_path, root, report, None)
    assert not {c for c in findings.codes() if c.startswith("head_")}


HEAD_MANIPULATIONS = {
    "value": (lambda h: h["totals"].update(counted=h["totals"]["counted"] + 1), "head_mismatch"),
    "missing_key": (lambda h: h.pop("groups"), "head_mismatch"),
    "extra_votes": (lambda h: h.update(votes=[]), "head_mismatch"),
    "orphan": (lambda h: h.update(_name="nr-9998"), "head_orphan"),
}


@pytest.mark.parametrize("name", sorted(HEAD_MANIPULATIONS))
def test_manipulated_head_fails(built, tmp_path, name):
    root, report = built
    change, code = HEAD_MANIPULATIONS[name]
    head = copy.deepcopy(_head(report))
    change(head)
    findings = _with_head(tmp_path, root, report, head)
    assert code in findings.codes("error"), [(f.code, f.where) for f in findings.errors()][:5]
    if name == "orphan":  # Bericht ohne Kopf, obwohl der Export Köpfe hat
        assert "head_missing" in findings.codes("error")
