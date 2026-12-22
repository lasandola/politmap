"""checks/ zu den Themenfeldern (Etappe 1 der Themen, Entscheid 7.12.2026).

Die Prüfung liest config/topics.yaml selbst und zählt die Anzahlen pro Themenfeld aus den
Rohdaten nach. Gegen die echte Pipeline-Ausgabe muss sie bestehen, veränderte Daten müssen
auffallen (Negativtests).
"""

import copy
import json

import pytest
from checks_fixtures import write_snapshot
from test_checks_pipeline import _build, _build_legislature, _verify, _verify_all

from checks.config import topic_fields
from checks.findings import Findings
from checks.topics import check_topic_fields_export, expected_stats

# Fixture-Sachbereiche «1» und «2» (checks_fixtures.BUSINESS_TOPICS), dazu ein leeres Feld
TOPICS_YAML = """
version: "9.9.9"
fields:
  alpha:
    label: {de: "Alpha", fr: "Alpha f", it: "Alpha i"}
    official: ["1"]
  beta:
    label: {de: "Beta", fr: "Bêta", it: "Beta i"}
    official: ["2"]
  empty:
    label: {de: "Leer", fr: "Vide", it: "Vuoto"}
    official: ["99"]
"""

TOPIC_CODES = {
    "official_topics_raw",
    "topic_fields_business",
    "topic_field_stats",
    "topic_fields_missing",
    "topic_fields_list",
    "topic_fields_label",
    "topic_fields_unknown",
    "topic_field_stats_order",
    "topic_field_stats_sum",
    "topic_field_stats_business",
}


def _topic_errors(findings):
    return {
        (f.check, f.code) for f in findings.errors() if f.code.removesuffix("_more") in TOPIC_CODES
    }


@pytest.fixture
def topic_config(tmp_path, monkeypatch):
    """Pipeline und Prüfung lesen dieselbe Test-Zuordnung, jede mit eigenem Code."""
    from pipeline.export import session

    if not hasattr(session, "load_topic_fields"):
        pytest.skip("Pipeline schreibt noch keine Themenfelder (kommt mit PR 57)")
    from checks import verify
    from pipeline.texts.topics import load_topic_fields

    path = tmp_path / "topics.yaml"
    path.write_text(TOPICS_YAML, encoding="utf-8")
    monkeypatch.setattr(session, "load_topic_fields", lambda: load_topic_fields(path))
    monkeypatch.setattr(verify, "topic_fields", lambda: topic_fields(path))
    return path


def test_topic_fields_from_pipeline(topic_config, tmp_path):
    report = _build(write_snapshot(tmp_path / "raw"))
    assert report["topicFields"]["version"] == "9.9.9"
    assert report["businesses"]["2"]["topicFields"] == ["alpha", "beta"]
    stats = {s["id"]: s for s in report["topicFieldStats"]}
    assert [s["id"] for s in report["topicFieldStats"]] == ["alpha", "beta", "empty"]
    assert stats["empty"] == {"id": "empty", "businesses": 0, "counted": 0, "byBusiness": []}
    # Geschäft 2 zählt in beiden Feldern, darum ist die Summe grösser als die Gesamtzahl
    counted = sum(1 for v in report["votes"] if not v["filtered"])
    assert stats["alpha"]["counted"] == counted
    assert 0 < stats["beta"]["counted"] < counted
    findings, _ = _verify(tmp_path, tmp_path, report)
    assert findings.ok, [f for f in findings.errors()][:5]
    assert not _topic_errors(findings)


def _bump_counted(r):
    r["topicFieldStats"][1]["counted"] += 1
    r["topicFieldStats"][1]["byBusiness"][0]["counted"] += 1


def _wrong_field(r):
    r["businesses"]["1"]["topicFields"] = ["beta"]


def _wrong_official(r):
    r["businesses"]["2"]["officialTopics"] = ["1"]


def _drop_stats(r):
    del r["topicFieldStats"]


def _swap_fields(r):
    r["topicFields"]["fields"].reverse()


def _reverse_business(r):
    r["topicFieldStats"][0]["byBusiness"].reverse()


def _drop_business(r):
    s = r["topicFieldStats"][0]
    s["byBusiness"] = s["byBusiness"][1:]
    s["businesses"] -= 1
    s["counted"] = sum(x["counted"] for x in s["byBusiness"])


TOPIC_MUTATIONS = [
    (_bump_counted, ("P2", "topic_field_stats")),
    (_wrong_field, ("P2", "topic_fields_business")),
    (_wrong_official, ("P1", "official_topics_raw")),
    (_drop_stats, ("P4", "topic_fields_missing")),
    (_swap_fields, ("P4", "topic_fields_list")),
    (_reverse_business, ("P4", "topic_field_stats_order")),
    (_drop_business, ("P2", "topic_field_stats")),
]
# Feste Namen: Funktionsadressen im Namen wären in jedem Prozess anders (pytest -n)
TOPIC_IDS = [fn.__name__.strip("_") for fn, _ in TOPIC_MUTATIONS]


@pytest.mark.parametrize(("mutate", "expected"), TOPIC_MUTATIONS, ids=TOPIC_IDS)
def test_topic_mutations_detected(topic_config, tmp_path, mutate, expected):
    report = _build(write_snapshot(tmp_path / "raw"))
    bad = copy.deepcopy(report)
    mutate(bad)
    findings, _ = _verify(tmp_path, tmp_path, bad)
    assert expected in _topic_errors(findings)


def test_topic_fields_legislature(topic_config, tmp_path):
    """Legislatur, Sessionen und Sachbereiche: Anzahlen aus allen Sessionen nachgezählt."""
    raw, reports = _build_legislature(tmp_path, 40)
    assert {"nr-leg52", "nr-leg52-t1", "nr-leg52-t2"} <= set(reports)
    findings, _ = _verify_all(tmp_path, raw, reports)
    assert not _topic_errors(findings), [f for f in findings.errors()][:5]
    leg = {s["id"]: s for s in reports["nr-leg52"]["topicFieldStats"]}
    sessions = [reports["nr-9998"], reports["nr-9999"]]
    assert leg["alpha"]["counted"] == sum(
        {s["id"]: s for s in r["topicFieldStats"]}["alpha"]["counted"] for r in sessions
    )
    bad = copy.deepcopy(reports)
    bad["nr-leg52-t2"]["topicFieldStats"][1]["byBusiness"][0]["counted"] += 1
    bad["nr-leg52-t2"]["topicFieldStats"][1]["counted"] += 1
    (tmp_path / "bad").mkdir()
    findings, _ = _verify_all(tmp_path / "bad", raw, bad)
    assert ("P2", "topic_field_stats") in _topic_errors(findings)


def test_expected_stats_rules():
    """Regeln der Zählung: ohne Geschäft nirgends, nur gefilterte Abstimmungen zählen als
    Geschäft mit 0, ein Geschäft in jedem seiner Felder, Felder mit 0 bleiben stehen."""
    votes = [(2, True), (1, True), (1, False), (3, False), (None, True), (4, True)]
    fields_of = {1: ["a"], 2: ["a", "b"], 3: ["b"], 4: []}
    got = expected_stats(votes, fields_of, ["a", "b", "c"])
    assert got == [
        {
            "id": "a",
            "businesses": 2,
            "counted": 2,
            "byBusiness": [{"businessId": 1, "counted": 1}, {"businessId": 2, "counted": 1}],
        },
        {
            "id": "b",
            "businesses": 2,
            "counted": 1,
            "byBusiness": [{"businessId": 2, "counted": 1}, {"businessId": 3, "counted": 0}],
        },
        {"id": "c", "businesses": 0, "counted": 0, "byBusiness": []},
    ]


def test_old_export_without_topic_fields_is_info():
    f = Findings()
    assert not check_topic_fields_export({"id": "nr-1", "businesses": {"1": {}}}, topic_fields(), f)
    assert f.ok and "not_in_export" in f.codes("info")


def test_other_topics_version_checks_only_consistency():
    cfg = topic_fields()
    rep = {
        "id": "nr-1",
        "votes": [{"businessId": 1, "filtered": False}],
        "businesses": {"1": {"topicFields": ["x"]}},
        "topicFields": {
            "version": "0.0.1",
            "fields": [{"id": "x", "label": {"de": "X", "fr": "X", "it": "X"}}],
        },
        "topicFieldStats": [
            {
                "id": "x",
                "businesses": 1,
                "counted": 1,
                "byBusiness": [{"businessId": 1, "counted": 1}],
            }
        ],
    }
    f = Findings()
    assert not check_topic_fields_export(rep, cfg, f)
    assert f.ok and "topic_fields_version" in f.codes("info")
    rep["topicFieldStats"][0]["counted"] = 2
    f = Findings()
    check_topic_fields_export(rep, cfg, f)
    assert "topic_field_stats_sum" in f.codes("error")


def test_real_topics_config():
    """checks/ liest die echte Zuordnung selbst: jeder Sachbereich in genau einem Feld."""
    cfg = topic_fields()
    keys = [k for f in cfg.order for k in cfg.official[f]]
    assert cfg.version and len(cfg.order) == 12
    assert len(keys) == len(set(keys))
    assert all(set(cfg.labels[f]) >= {"de", "fr", "it"} for f in cfg.order)
    first = cfg.order[0]
    assert cfg.fields_for([cfg.official[first][0], "unbekannt"]) == [first]
    assert json.dumps(cfg.order)  # IDs sind Zeichenketten
