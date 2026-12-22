"""Neuere Fassungen offener Geschäfte (checks/open_businesses.py): <rat>-leg<n>-open.json.

Von Hand nach docs/methode.md, «Stand heute je Vorlage und Vorstoss», Absatz «Jüngste Fassung
eines Geschäfts». Rohdaten unter <rat>/businesses_leg<n>/<Zeitstempel>/ sind erfunden, ohne Namen.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_checks_combined import _entry, _load, _mutate, _report, _set, _t, _vote, _write

from checks.config import load_rules
from checks.findings import Findings
from checks.open_businesses import find_open_snapshot
from checks.verify import latest_session_files, load_exports, run

SNAP = "20261222T060000Z"
OPEN = "nr-leg52-open.json"
NEW, NEWER = "2026-12-22T06:00:01+00:00", "2026-12-22T06:00:05+00:00"


def _raw_file(folder: Path, bid: int, lang: str, at: str, status: str | None, key: str) -> None:
    payload = {
        "id": bid,
        "currentStatus": None if status is None else {"name": f"{status} {lang}"},
        "drafts": [
            {
                "number": 1,
                "title": f"Entwurf {lang}",
                "firstCouncil": {"name": "n"},
                "decisions": [
                    {"type": "COUNCIL", "council": {"key": "1311000"}, "date": "2026-12-01",
                     "decision": {"key": key, "name": f"Beschluss {lang}"}},
                    {"type": "ORGAN", "council": None, "date": "2026-11-01",
                     "decision": {"key": "1", "name": "Kommission"}},
                ],
            }
        ],
    }  # fmt: skip
    doc = {"url": "u", "downloaded_at": at, "payload": payload}
    _write(folder / "businesses" / f"{bid}_{lang}.json", doc)


def _exported(at: str, status: dict | None, key: str) -> dict:
    out = {"downloadedAt": at}
    if status is not None:
        out["status"] = status
    names = {x: f"Beschluss {x}" for x in ("de", "fr", "it")}
    out["drafts"] = [
        {"number": 1, "title": {x: f"Entwurf {x}" for x in ("de", "fr", "it")},
         "firstCouncil": "NR",
         "decisions": [{"date": "2026-12-01", "council": "NR", "key": key, "name": names}]}
    ]  # fmt: skip
    return out


@pytest.fixture
def data(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """Export eines Rats und Rohdaten. 100 und 2000 neuer, 101 nicht neuer als sein jüngster
    Bericht, 102 in keinem Bericht des Rats und der Legislatur."""
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    export, raw = tmp_path / "export", tmp_path / "raw"
    old = _report("nr", 5215, [_vote(1, 100, "2026-09-10T09:00:00")],
                  {str(b): _entry(b, f"26.{b}", "x", []) for b in (100, 101, 2000)},
                  "2026-10-01T08:00:00+00:00")  # fmt: skip
    new = _report("nr", 5216, [_vote(2, 101, "2026-12-01T09:00:00")],
                  {"101": _entry(101, "26.101", "x", [])}, "2026-12-22T08:00:00+00:00")  # fmt: skip
    other = _report("sr", 5216, [_vote(3, 102, "2026-12-01T09:00:00")],
                    {"102": _entry(102, "26.102", "x", [])},
                    "2026-10-01T08:00:00+00:00")  # fmt: skip
    for rep in (old, new, other):
        _write(export / f"{rep['id']}.json", rep)
    folder = raw / "nr" / "businesses_leg52" / SNAP
    for lang in ("de", "fr", "it"):
        _raw_file(folder, 100, lang, NEW, "Erledigt", "1101015")
        _raw_file(folder, 101, lang, NEW, "Erledigt", "1101015")
        _raw_file(folder, 102, lang, NEW, "Erledigt", "1101015")
        # Status nur deutsch und italienisch: Französisch erhält den deutschen
        _raw_file(folder, 2000, lang, NEWER, None if lang == "fr" else "Offen", "1101002")
    _write(export / OPEN, {
        "id": "nr-leg52-open", "kind": "openBusinesses", "council": "NR", "legislature": 52,
        "source": {"name": "Quelle", "downloadedAt": NEWER, "snapshot": SNAP},
        "businesses": {
            "100": _exported(NEW, {x: f"Erledigt {x}" for x in ("de", "fr", "it")}, "1101015"),
            "2000": _exported(NEWER, {"de": "Offen de", "fr": "Offen de", "it": "Offen it"},
                              "1101002"),
        },
    })  # fmt: skip
    return export, raw


def _errors(export: Path, raw: Path | None) -> set[str]:
    findings, _ = run([export], raw, None)
    return {c for c in findings.codes("error") if not c.startswith("schema_")}


def test_clean_with_and_without_raw(data):
    export, raw = data
    assert "open_format" not in run([export], None, None)[0].codes()
    assert "nr-leg52-open" not in load_exports([export])  # kein Bericht
    assert _errors(export, None) == set()
    findings, meta = run([export], raw, None)
    assert not {c for c in findings.codes("error") if not c.startswith("schema_")}, findings.items
    assert not [x for x in findings.items if "open" in x.where and x.severity == "error"]
    assert f"nr/businesses_leg52/{SNAP}/businesses/100_de.json" in meta["raw_files"]


def _biz(d: dict, bid: str = "100") -> dict:
    return d["businesses"][bid]


# (Änderung, Kennung, auch ohne Rohdaten rot)
MUTATIONS = [
    (_set(["id"], "nr-leg51-open"), "open_input", True),
    (_set(["kind"], "session"), "open_input", True),
    (_set(["council"], "SR"), "open_input", True),
    (_set(["legislature"], 51), "open_input", True),
    (_set(["source", "downloadedAt"], NEW), "open_mismatch", True),
    (_set(["source", "snapshot"], None), "open_mismatch", True),
    (_set(["source", "snapshot"], None), "open_snapshot", False),
    (_set(["source", "snapshot"], "20260101T000000Z"), "open_snapshot", False),
    (lambda d: d["businesses"].pop("100"), "open_mismatch", False),
    # 101: nicht jünger als sein jüngster Bericht; 102: nur im anderen Rat
    (lambda d: d["businesses"].update({"101": _biz(d)}), "open_mismatch", True),
    (lambda d: d["businesses"].update({"102": _biz(d)}), "open_mismatch", True),
    (lambda d: _biz(d).update(downloadedAt="2026-12-22T06:00:02+00:00"), "open_mismatch", False),
    (lambda d: _biz(d)["status"].update(fr="anders"), "open_mismatch", False),
    (lambda d: _biz(d).pop("status"), "open_mismatch", False),
    (lambda d: _biz(d, "2000")["status"].update(fr=None), "open_mismatch", False),
    (lambda d: _biz(d)["drafts"][0]["decisions"][0].update(key="1101002"), "open_mismatch", False),
    (lambda d: _biz(d)["drafts"][0]["decisions"].insert(
        0, {"date": "2026-12-09", "council": "SR", "key": "1", "name": _t("x")}),
     "open_mismatch", True),
    (lambda d: d["businesses"].update({"100": d["businesses"].pop("100")}), "open_order", True),
    (lambda d: d.update(id=d.pop("id")), "open_order", True),
    (lambda d: _biz(d).update(downloadedAt=_biz(d).pop("downloadedAt")), "open_order", True),
]  # fmt: skip


@pytest.mark.parametrize(("fn", "code", "without_raw"), MUTATIONS)
def test_mutation_turns_red(data, fn, code, without_raw):
    export, raw = data
    _mutate(export, OPEN, fn)
    assert code in _errors(export, raw)
    assert (code in _errors(export, None)) == without_raw


@pytest.mark.parametrize("damage", ["missing", "broken", "no_payload"])
@pytest.mark.parametrize("lang", ["de", "fr", "it"])
def test_unreadable_business_is_left_out(data, lang, damage):
    """Eine der drei Dateien nicht lesbar: Das Geschäft fehlt im Export, kein Fehler."""
    export, raw = data
    path = raw / "nr" / "businesses_leg52" / SNAP / "businesses" / f"100_{lang}.json"
    if damage == "missing":
        path.unlink()
    else:
        path.write_text("{" if damage == "broken" else '{"url": "u"}', encoding="utf-8")
    assert _errors(export, raw) == {"open_mismatch"}  # steht noch im Export
    _mutate(export, OPEN, lambda d: d["businesses"].pop("100"))
    assert _errors(export, raw) == set()
    hint = next(x for x in run([export], raw, None)[0].items if x.code == "open_unreadable")
    assert hint.severity == "info" and hint.actual == [100]


def test_newest_folder_counts(data):
    export, raw = data
    group = raw / "nr" / "businesses_leg52"
    for name in (".20270101T000000Z", "20261221T060000Z"):  # im Aufbau, älter
        (group / name).mkdir()
    assert _errors(export, raw) == set()
    (group / "20261223T060000Z").mkdir()
    findings, _ = run([export], raw, None)
    hit = next(x for x in findings.items if x.code == "open_snapshot")
    assert (hit.expected, hit.actual) == ("20261223T060000Z", SNAP)


def test_format(data):
    export, _ = data
    text = json.dumps(_load(export, OPEN), ensure_ascii=False, indent=2)
    (export / OPEN).write_text(text, encoding="utf-8")
    assert _errors(export, None) == set()
    findings, _ = run([export], None, None)
    assert "open_format" in findings.codes("warning")


def test_empty_file(data):
    export, raw = data
    empty = {"id": "sr-leg52-open", "kind": "openBusinesses", "council": "SR", "legislature": 52,
             "source": {"name": "Quelle", "downloadedAt": None, "snapshot": None},
             "businesses": {}}  # fmt: skip
    _write(export / "sr-leg52-open.json", empty)
    assert _errors(export, raw) == set()  # Ordner des anderen Rats zählt nicht
    _mutate(export, "sr-leg52-open.json", _set(["source", "downloadedAt"], NEW))
    assert _errors(export, None) == {"open_mismatch"}


def test_missing_only_with_current_rules(data, monkeypatch):
    # Die Berichte sind minimal: ohne Schemaprüfung, damit der Legislaturbericht dabei bleibt
    monkeypatch.setattr("checks.verify.check_export_schema", lambda *a, **kw: "x")
    export, _ = data
    leg = _load(export, "nr-5216.json") | {"id": "nr-leg52", "kind": "legislature"}
    leg["source"]["rulesVersion"] = load_rules().version
    _write(export / "nr-leg52.json", leg)
    assert "open_missing" not in _errors(export, None)
    (export / OPEN).unlink()
    assert "open_missing" in _errors(export, None)
    _mutate(export, "nr-leg52.json", _set(["source", "rulesVersion"], "0.17.0"))
    assert "open_missing" not in _errors(export, None)


def test_find_snapshot_by_council(tmp_path):
    for council in ("nr", "sr"):
        (tmp_path / "parl_ws" / council / "businesses_leg52" / SNAP).mkdir(parents=True)
    for root in (tmp_path, tmp_path / "parl_ws", tmp_path / "parl_ws" / "sr"):
        found = find_open_snapshot(root, "sr", 52, SNAP)
        assert found is not None and found.parent.parent.name == "sr"
    assert find_open_snapshot(tmp_path, "sr", 51, SNAP) is None


def test_latest_session_and_single_file(data):
    export, _ = data
    f = Findings()
    assert OPEN not in [p.name for p in latest_session_files([export], f)]
    assert "1 Dateien offener Geschäfte" in f.items[0].message
    findings, _ = run([export / OPEN, export / "nr-5216.json"], None, None)
    assert "combined_not_checked" in findings.codes("info")
