"""Daten für das Dashboard KI-Texte (`dashboard`, docs/texte.md «Dashboard-Daten»)."""

import json
from datetime import UTC, datetime

import pytest

from pipeline.texts import dashboard, review, store
from pipeline.texts.__main__ import main
from tests.test_texts_apply_draft import stored  # noqa: F401
from tests.test_texts_rewrite import SETTINGS
from tests.test_texts_run import api, raw  # noqa: F401
from tests.texts_fixtures import write_snapshot

TOP = {
    "generatedAt",
    "commit",
    "configVersion",
    "sessions",
    "labels",
    "hard",
    "notOverridable",
    "businesses",
}
ENTRY = {
    "id",
    "number",
    "title",
    "sessions",
    "url",
    "file",
    "fileHash",
    "state",
    "error",
    "kinds",
    "texts",
    "facts",
    "findings",
    "review",
    "history",
    "previous",
}
NOW = datetime(2026, 12, 16, 10, 58, tzinfo=UTC)


def _report(rid: str, session: int, businesses: dict) -> dict:
    return {
        "id": rid,
        "kind": "session",
        "legislature": session // 100,
        "title": {"de": f"Session {session}", "fr": "x", "it": "x"},
        "businesses": businesses,
    }


@pytest.fixture
def export(tmp_path):
    """Exporte: NR 5216 mit Text (Zusammenfassung gesperrt), NR 5215 ohne Text, ein Geschäft
    nur im Export, dazu eine ältere Legislatur."""
    folder = tmp_path / "export"
    folder.mkdir()
    texts = {"checks": {"status": "warn", "withheld": ["summary"]}}
    files = {
        "nr-5216.json": _report(
            "nr-5216",
            5216,
            {
                "20260001": {"number": "26.999", "title": {"de": "T"}, "texts": texts},
                "20269000": {
                    "number": "26.900",
                    "title": {"de": "Nur im Export"},
                    "urls": {"curiaVista": "https://www.parlament.ch/x?AffairId=20269000"},
                },
            },
        ),
        "nr-5215.json": _report("nr-5215", 5215, {"20260001": {"number": "26.999"}}),
        "nr-5101.json": _report("nr-5101", 5101, {"20110001": {"number": "11.001"}}),
        "session-5216.json": _report("session-5216", 5216, {"20260077": {}}),
    }
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data), encoding="utf-8")
    return folder


def _build(stored, export, **kw):  # noqa: F811
    root = stored["raw"][0].parents[3]
    return dashboard.build(
        SETTINGS, export, raw=root, content=stored["content"], commit="abc1234", now=NOW, **kw
    )


def _entry(data: dict, bid: int) -> dict:
    return next(b for b in data["businesses"] if b["id"] == bid)


def test_dashboard_shape(stored, export):  # noqa: F811
    data = _build(stored, export)
    assert set(data) == TOP
    assert data["generatedAt"] == "2026-12-16T10:58:00Z" and data["commit"] == "abc1234"
    assert data["configVersion"] == SETTINGS.version
    assert data["sessions"] == {"5215": "Session 5215", "5216": "Session 5216"}
    assert data["labels"]["number_not_in_quotes"] == "Zahl ohne Beleg"
    assert data["hard"] == SETTINGS.raw["review"]["hard_checks"]
    assert data["notOverridable"] == ["missing_text", "quote_not_found"]
    assert all(set(b) == ENTRY for b in data["businesses"])
    ids = [b["id"] for b in data["businesses"]]
    # Legislatur 52 aus Export und Rohdaten, ältere Legislatur und session-*.json nicht
    assert sorted(ids) == [20260001, 20260002, 20260003, 20269000]
    assert ids[-2:] == [20269000, 20260003]  # ohne Datei zuletzt (offen), nach Nummer


def test_dashboard_entry_with_file(stored, export):  # noqa: F811
    data = _build(stored, export)
    b = _entry(data, 20260001)
    path = store.path_for(20260001, stored["content"])
    assert b["file"] == "content/businesses/20260001.yaml"
    assert b["fileHash"] == store.file_hash(path)
    assert b["sessions"] == [5215, 5216] and b["number"] == "26.999"
    assert b["state"] == "teil" and b["error"] is None
    summary = b["kinds"]["summary"]
    assert summary["state"] == "gesperrt" and summary["online"] is False
    assert summary["langs"] == {"de": "gesperrt", "fr": "freigegeben", "it": "freigegeben"}
    assert summary["why"] and all(isinstance(x, str) for x in summary["why"])
    assert b["kinds"]["teaser"] == {
        "state": "freigegeben",
        "online": True,
        "why": [],
        "langs": dict.fromkeys(("de", "fr", "it"), "freigegeben"),
        "overridden": {},
        "handLanguages": [],
        "translateDue": [],
    }
    assert b["texts"]["de"]["summary"][0]["facts"] == ["f1"]
    assert set(b["facts"]["f1"]) == {"quote", "field", "lang"}
    ki = [f for f in b["findings"] if f["source"] == "ki"]
    assert ki and set(ki[0]) == {
        "check",
        "label",
        "level",
        "hard",
        "overridden",
        "source",
        "lang",
        "kind",
        "sentence",
        "detail",
    }
    assert ki[0]["kind"] == "summary" and ki[0]["hard"] is False and ki[0]["level"] == "fail"
    assert ki[0]["overridden"] is False
    assert [h["what"] for h in b["history"]][:2] == ["geschrieben", "KI-Prüfung"]
    assert b["review"]["status"] == "unreviewed"
    # Geschäft nur in den Rohdaten (SR 5216), ohne Datei: Nummer und Titel aus den Rohdaten
    raw_only = _entry(data, 20260003)
    assert raw_only["state"] == "offen" and raw_only["title"] == "Testgesetz. Änderung"
    assert raw_only["kinds"]["teaser"] == {
        "state": "offen",
        "online": False,
        "why": [],
        "langs": {},
        "overridden": {},
        "handLanguages": [],
        "translateDue": [],
    }
    export_only = _entry(data, 20269000)
    assert export_only["title"] == "Nur im Export" and export_only["sessions"] == [5216]
    assert export_only["url"].endswith("AffairId=20269000") and export_only["file"] is None


def test_dashboard_after_hand_approval(stored, export):  # noqa: F811
    content = stored["content"]
    base = store.file_hash(store.path_for(20260001, content))
    edit = {
        "kind": "summary",
        "lang": "de",
        "sentence": 1,
        "text": "Neu von Hand.",
        "facts": ["f1"],
    }
    approve = {"kind": "summary", "action": "approve", "languages": ["fr", "it"]}
    draft = {"businesses": {"20260001": {"base": base, "actions": [approve], "edits": [edit]}}}
    review.apply_draft(
        review.parse(draft, SETTINGS), SETTINGS, stored["sources"], stored["names"], content
    )
    b = _entry(_build(stored, export), 20260001)
    assert b["state"] == "ganz"
    assert b["kinds"]["summary"]["state"] == "hand"
    assert b["kinds"]["summary"]["langs"] == dict.fromkeys(("de", "fr", "it"), "hand")
    assert b["kinds"]["summary"]["online"] is False  # erst mit dem nächsten Export
    assert [h["what"] for h in b["history"]][-2:] == ["bearbeitet", "freigegeben"]
    assert b["history"][-2]["detail"] == "Zusammenfassung: de, Satz 1"
    assert b["review"]["kinds"]["summary"]["edited"] == ["de"]
    assert b["fileHash"] == store.file_hash(store.path_for(20260001, content))


def test_dashboard_states_for_error_source_and_rejection(stored, export):  # noqa: F811
    content = stored["content"]
    record = store.load(20260001, content)
    record["source"]["hash"] = "sha256:alt"
    store.write(record, content)
    other = store.load(20260002, content)
    other.update(error="nur 1 geprüfte Fakten", texts={})
    store.write(other, content)
    data = _build(stored, export)
    changed = _entry(data, 20260001)
    assert changed["state"] == "quelle"
    assert changed["kinds"]["teaser"]["why"] == ["Quelle geändert"]
    failed = _entry(data, 20260002)
    assert failed["state"] == "ohne"
    assert failed["error"] == "zu wenig amtlicher Text: 1 belegter Fakt, mindestens 3 nötig"
    assert failed["kinds"]["summary"] == {
        "state": "ohne",
        "online": False,
        "why": [],
        "langs": {},
        "overridden": {},
        "handLanguages": [],
        "translateDue": [],
    }
    record["review"]["status"] = "rejected"
    store.write(record, content)
    rejected = _entry(_build(stored, export), 20260001)
    assert rejected["state"] == "abgelehnt"
    assert {k["state"] for k in rejected["kinds"].values()} == {"abgelehnt"}


def test_dashboard_all_kinds_rejected_counts_as_rejected(stored, export):  # noqa: F811
    """«Ganzes Geschäft ablehnen» im Dashboard: drei Aktionen reject, review.status bleibt.
    Das Geschäft zählt als «abgelehnt», nicht als «nichts»; zwei abgelehnte Textarten nicht."""
    content = stored["content"]
    record = store.load(20260001, content)
    record["review"]["kinds"] = {
        kind: {"status": "rejected", "date": "2026-12-16", "languages": []}
        for kind in ("teaser", "summary")
    }
    store.write(record, content)
    two = _entry(_build(stored, export), 20260001)
    assert two["state"] == "nichts"
    record["review"]["kinds"]["summaryEasy"] = {"status": "rejected", "date": "2026-12-16"}
    store.write(record, content)
    entry = _entry(_build(stored, export), 20260001)
    assert entry["state"] == "abgelehnt"
    assert entry["review"]["status"] != "rejected"
    assert {k["state"] for k in entry["kinds"].values()} == {"abgelehnt"}
    assert all(set(k["langs"].values()) == {"abgelehnt"} for k in entry["kinds"].values())
    # Quelle geändert geht vor
    record["source"]["hash"] = "sha256:alt"
    store.write(record, content)
    assert _entry(_build(stored, export), 20260001)["state"] == "quelle"


def test_dashboard_is_deterministic(stored, export):  # noqa: F811
    assert _build(stored, export) == _build(stored, export)
    assert _build(stored, export, legislature=51)["businesses"][0]["id"] == 20110001


def test_cli_dashboard(stored, export, tmp_path, capsys):  # noqa: F811
    out = tmp_path / "dash" / "ki-texte.json"
    root = stored["raw"][0].parents[3]
    args = ["dashboard", "--export", str(export), "--out", str(out), "--raw", str(root)]
    main([*args, "--content", str(stored["content"]), "--commit", "abc1234"])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert set(data) == TOP and data["commit"] == "abc1234"
    assert "Dashboard KI-Texte: 4 Geschäfte in 2 Sessionen" in capsys.readouterr().out
    # ohne Rohdaten: Sessionen und Geschäfte nur aus dem Export
    main(
        [
            "dashboard",
            "--export",
            str(export),
            "--out",
            str(out),
            "--content",
            str(stored["content"]),
        ]
    )
    data = json.loads(out.read_text(encoding="utf-8"))
    assert sorted(b["id"] for b in data["businesses"]) == [20260001, 20269000]
    with pytest.raises(SystemExit, match="Ordner fehlt"):
        main(["dashboard", "--export", str(tmp_path / "fehlt"), "--out", str(out)])


def test_split_keeps_every_entry_once(stored, export):  # noqa: F811
    data = _build(stored, export)
    overview, files = dashboard.split(data)
    assert set(overview) == (TOP - {"businesses"}) | {"overview"}
    assert [b["id"] for b in overview["overview"]] == [b["id"] for b in data["businesses"]]
    full = {b["id"]: b for b in data["businesses"]}
    for b in overview["overview"]:
        entry = full[b["id"]]
        if entry["file"] is None:
            assert b == entry  # nichts nachzuladen
            continue
        assert b["details"] == max(entry["sessions"])
        assert not set(dashboard.DETAIL_FIELDS) & set(b)
        rest = {k: v for k, v in entry.items() if k not in dashboard.DETAIL_FIELDS}
        assert {k: v for k, v in b.items() if k != "details"} == rest
        assert entry in files[b["details"]]["businesses"]
    # Jedes Geschäft mit Datei genau einmal, ganz
    listed = [b["id"] for f in files.values() for b in f["businesses"]]
    assert sorted(listed) == sorted(i for i, b in full.items() if b["file"])
    assert {f["generatedAt"] for f in files.values()} == {data["generatedAt"]}


def test_cli_dashboard_details(stored, export, tmp_path, capsys):  # noqa: F811
    out, folder = tmp_path / "dash" / "ki-texte.json", tmp_path / "dash" / "quellen" / "ki-texte"
    root = stored["raw"][0].parents[3]
    args = ["dashboard", "--export", str(export), "--out", str(out), "--raw", str(root)]
    args += ["--content", str(stored["content"]), "--commit", "x"]
    main([*args, "--sources", str(folder.parent), "--details", str(folder)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert "businesses" not in data and len(data["overview"]) == 4
    assert "Dashboard KI-Texte: 4 Geschäfte" in capsys.readouterr().out
    sessions = {b["details"] for b in data["overview"] if "details" in b}
    assert {p.name for p in folder.iterdir()} == {f"{s}.json" for s in sessions}
    text = "".join(p.read_text(encoding="utf-8") for p in folder.iterdir())
    assert '"texts":' in text and '"texts":{"de"' not in out.read_text(encoding="utf-8")
    # Der amtliche Text liegt daneben, unberührt
    assert "fieldLabels" in json.loads((folder.parent / "5216.json").read_text(encoding="utf-8"))


@pytest.fixture
def legs(tmp_path):
    """Exporte zweier Legislaturen: NR 5216 (Geschäfte 1 und 2) und NR 5301 (2 weiter, dazu ein
    neues ohne Datei). Der Export der 51. ist kaputt: Wird er gelesen, scheitert der Test."""
    folder = tmp_path / "legs"
    folder.mkdir()
    files = {
        "nr-5216.json": _report("nr-5216", 5216, {"20260001": {}, "20260002": {}}),
        "nr-5301.json": _report("nr-5301", 5301, {"20260002": {}, "20270001": {}}),
    }
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data), encoding="utf-8")
    (folder / "nr-5101.json").write_text("kein JSON", encoding="utf-8")
    return folder


def _from_session(content, bid: int, session: int) -> None:
    """Datei, als wäre sie aus einem Abruf dieser Session geschrieben (source.snapshot)."""
    record = store.load(bid, content)
    record["source"]["snapshot"] = f"parl_ws/nr/session_{session}/20270301T120000Z"
    store.write(record, content)


def _ids(data: dict) -> list[int]:
    return sorted(b["id"] for b in data["businesses"])


def test_dashboard_files_only_in_older_legislature(stored, legs):  # noqa: F811
    root = stored["raw"][0].parents[3]
    write_snapshot(root, 20270002, "20270302T120000Z", council="sr", session=5301)
    write_snapshot(root, 20110002, "20110302T120000Z", council="nr", session=5101)
    data = _build(stored, legs)
    # 52. (Dateien) bis 53. (neuste), aus Export und Rohdaten; 51. ohne Datei nicht
    assert list(data["sessions"]) == ["5216", "5301"]
    assert _ids(data) == [20260001, 20260002, 20260003, 20270001, 20270002]
    assert _entry(data, 20260002)["sessions"] == [5216, 5301]
    assert _entry(data, 20260001)["sessions"] == [5215, 5216]
    assert _entry(data, 20260001)["file"] == "content/businesses/20260001.yaml"
    assert _entry(data, 20270002)["state"] == "offen"


def test_dashboard_files_in_both_legislatures(stored, legs):  # noqa: F811
    _from_session(stored["content"], 20260002, 5301)
    data = dashboard.build(SETTINGS, legs, content=stored["content"], commit="x", now=NOW)
    assert list(data["sessions"]) == ["5216", "5301"]
    assert _ids(data) == [20260001, 20260002, 20270001]
    assert _entry(data, 20260002)["sessions"] == [5216, 5301]


def test_dashboard_files_only_in_newest_legislature(stored, legs):  # noqa: F811
    for bid in (20260001, 20260002):
        _from_session(stored["content"], bid, 5301)
    data = dashboard.build(SETTINGS, legs, content=stored["content"], commit="x", now=NOW)
    assert list(data["sessions"]) == ["5301"]
    assert _ids(data) == [20260002, 20270001]
    assert _entry(data, 20260002)["sessions"] == [5301]


def test_dashboard_without_files_takes_newest_legislature(legs, tmp_path):
    empty = tmp_path / "leer"
    empty.mkdir()
    data = dashboard.build(SETTINGS, legs, content=empty, commit="x", now=NOW)
    assert list(data["sessions"]) == ["5301"]
    assert _ids(data) == [20260002, 20270001]
    assert {b["state"] for b in data["businesses"]} == {"offen"}


def test_dashboard_with_legislature_takes_only_it(stored, legs, tmp_path, capsys):  # noqa: F811
    _from_session(stored["content"], 20260002, 5301)
    data = dashboard.build(
        SETTINGS, legs, content=stored["content"], legislature=53, commit="x", now=NOW
    )
    assert list(data["sessions"]) == ["5301"] and _ids(data) == [20260002, 20270001]
    out = tmp_path / "ki-texte.json"
    args = ["dashboard", "--export", str(legs), "--out", str(out), "--legislature", "52"]
    main([*args, "--content", str(stored["content"]), "--commit", "x"])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert list(data["sessions"]) == ["5216"] and _ids(data) == [20260001, 20260002]
    assert "2 Geschäfte in 1 Sessionen" in capsys.readouterr().out


def test_legislatures_for():
    def rec(snapshot):
        return {"id": 1, "source": {"snapshot": snapshot}}

    older = [rec("parl_ws/sr/session_5108/20231001T120000Z"), {"id": 2}, rec(None)]
    newer = [rec("parl_ws/nr/session_5301/20270301T120000Z")]
    assert dashboard.legislatures_for(None, 53, older) == [51, 52, 53]  # lückenlos
    assert dashboard.legislatures_for(None, 53, newer) == [53]
    assert dashboard.legislatures_for(None, 52, newer) == [52]  # erste nach der neusten
    assert dashboard.legislatures_for(None, 53, []) == [53]
    assert dashboard.legislatures_for(51, 53, newer) == [51]
    assert dashboard.legislatures_for(None, None, older) is None
