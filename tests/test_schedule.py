"""Zeitplan: Zürcher Uhrzeiten, fällige Sessionen, Vergleich mit dem letzten Release."""

from datetime import UTC, date, datetime

from pipeline.schedule import (
    build_jobs,
    changed,
    changed_reports,
    due_sessions,
    export_info,
    load_schedule,
    local_slot,
    plan,
    scheduled_time,
)

WINTER = datetime(2026, 12, 7, 5, 20, tzinfo=UTC)  # 06:20 in Zürich
SUMMER = datetime(2027, 6, 7, 4, 20, tzinfo=UTC)  # 06:20 in Zürich


def test_local_slot_winter_and_summer():
    assert local_slot("0 6 * * *", WINTER.replace(hour=6, minute=20)) == "07:00"
    assert local_slot("0 5 * * *", SUMMER.replace(hour=5, minute=10)) == "07:00"
    assert local_slot("30 19 * * *", datetime(2026, 12, 7, 19, 50, tzinfo=UTC)) == "20:30"
    assert local_slot("30 18 * * *", datetime(2027, 6, 7, 18, 40, tzinfo=UTC)) == "20:30"


def test_delay_counts_planned_time():
    # Lauf für 06:00 UTC startet erst 07:10 UTC: zählt trotzdem als 7 Uhr Zürich
    late = datetime(2026, 12, 7, 7, 10, tzinfo=UTC)
    assert scheduled_time("0 6 * * *", late) == datetime(2026, 12, 7, 6, 0, tzinfo=UTC)
    assert local_slot("0 6 * * *", late) == "07:00"
    assert local_slot("0 5 * * *", late) == "06:00"  # Sommerzeit-Lauf, im Winter falsch


SESSIONS = [
    {"id": 5215, "name": "Herbstsession 2026", "start": "2026-09-07", "end": "2026-09-25"},
    {"id": 5216, "name": "Wintersession 2026", "start": "2026-11-30", "end": "2026-12-18"},
]
TIMES = ["07:00", "13:30", "20:30"]


def test_plan():
    monday_session = datetime(2026, 12, 7, 6, 5, tzinfo=UTC)
    names = lambda r: [s["name"] for s in r[0]]  # noqa: E731
    assert names(plan(SESSIONS, monday_session, "0 6 * * *", TIMES, "07:00", 1)) == [
        "Wintersession 2026"
    ]
    assert names(plan(SESSIONS, monday_session, "0 5 * * *", TIMES, "07:00")) == []
    # ausserhalb: nur Montag zur Wochenzeit, dann die zuletzt beendete Session
    monday_after = datetime(2027, 1, 11, 6, 5, tzinfo=UTC)
    assert names(plan(SESSIONS, monday_after, "0 6 * * *", TIMES, "07:00")) == [
        "Wintersession 2026"
    ]
    tuesday_after = datetime(2027, 1, 12, 6, 5, tzinfo=UTC)
    assert names(plan(SESSIONS, tuesday_after, "0 6 * * *", TIMES, "07:00")) == []
    midday_after = datetime(2027, 1, 11, 11, 35, tzinfo=UTC)
    assert names(plan(SESSIONS, midday_after, "30 11 * * *", TIMES, "07:00")) == []
    # manuell: laufende Session, sonst die letzte
    assert names(plan(SESSIONS, monday_session, None, TIMES, "07:00")) == ["Wintersession 2026"]
    # Schlusslauf 19.12., 20:30, über Mitternacht verspätet: zählt zum 19.12. (Supervision AM2)
    late = datetime(2026, 12, 20, 0, 10, tzinfo=UTC)
    assert names(plan(SESSIONS, late, "30 19 * * *", TIMES, "07:00")) == ["Wintersession 2026"]


def test_due_sessions():
    sessions = [
        {"name": "Herbstsession 2026", "start": "2026-09-07", "end": "2026-09-25"},
        {"name": "Wintersession 2026", "start": "2026-11-30", "end": "2026-12-18"},
    ]
    names = lambda d: [s["name"] for s in due_sessions(sessions, d)]  # noqa: E731
    assert names(date(2026, 11, 29)) == []
    assert names(date(2026, 11, 30)) == ["Wintersession 2026"]
    assert names(date(2026, 12, 18)) == ["Wintersession 2026"]
    assert names(date(2026, 12, 19)) == ["Wintersession 2026"]  # Schlusslauf
    assert names(date(2026, 12, 20)) == []


def test_changed():
    report = {"status": "provisional", "votes": [{"id": 1}, {"id": 2}]}
    assert changed(None, report) == (True, "kein früherer Release")
    assert changed(report, report)[0] is False
    more = {**report, "votes": [*report["votes"], {"id": 3}]}
    assert changed(report, more) == (True, "1 neue, 0 entfallene Abstimmungen")
    final = {**report, "status": "final"}
    assert changed(report, final)[0] is True
    texts = {**report, "businesses": {"1": {"status": "a", "texts": {"teaser": {}}}}}
    plain = {**report, "businesses": {"1": {"status": "a"}}}
    assert changed(plain, texts) == (True, "Geschäftsangaben oder KI-Texte geändert")
    assert changed(texts, texts)[0] is False


def test_changed_compares_whole_export():
    """Korrekturen an bestehenden Abstimmungen und neue Regeln zählen (Supervision AM1)."""
    base = {
        "status": "provisional",
        "votes": [{"id": 1, "coalition": "cross_camp"}],
        "coalitionTypes": [{"type": "cross_camp", "count": 1}],
        "source": {"downloadedAt": "a", "snapshot": "s1", "codeVersion": "c1", "rulesVersion": "1"},
        "businesses": {"9": {"status": "a", "texts": {"source": {"downloadedAt": "a"}}}},
        "updates": {"duringSession": ["07:00"]},
    }
    fresh = {
        **base,
        "source": {"downloadedAt": "b", "snapshot": "s2", "codeVersion": "c2", "rulesVersion": "1"},
        "businesses": {"9": {"status": "a", "texts": {"source": {"downloadedAt": "b"}}}},
        "updates": {"duringSession": ["07:00", "13:30"]},
    }
    assert changed(base, fresh) == (False, "keine neuen Abstimmungen, Inhalte unverändert")
    corrected = {**fresh, "votes": [{"id": 1, "coalition": "center"}]}
    assert changed(base, corrected) == (True, "andere Inhalte bei gleichen Abstimmungen: votes")
    rules = {**fresh, "source": {**fresh["source"], "rulesVersion": "2"}}
    assert changed(base, rules) == (True, "andere Inhalte bei gleichen Abstimmungen: source")


def test_changed_reports(tmp_path):
    """build: jeder Bericht der Legislatur gegen den gleichnamigen im letzten Release."""
    import json

    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    session = {"status": "final", "votes": [{"id": 1, "coalition": "center"}]}
    leg = {"status": "provisional", "votes": [{"id": 1}]}
    for folder in (old, new):
        (folder / "nr-5215.json").write_text(json.dumps(session))
        (folder / "nr-leg52.json").write_text(json.dumps(leg))
    names = ["nr-5215.json", "nr-leg52.json"]
    assert changed_reports(old, new, names)[0] is False
    assert changed_reports(None, new, names) == (True, "kein früherer Release")
    fixed = {**session, "votes": [{"id": 1, "coalition": "cross_camp"}]}
    (new / "nr-5215.json").write_text(json.dumps(fixed))
    assert changed_reports(old, new, names) == (
        True,
        "nr-5215: andere Inhalte bei gleichen Abstimmungen: votes",
    )
    (new / "nr-t1.json").write_text(json.dumps(leg))  # neuer Sachbereich
    assert changed_reports(old, new, [*names, "nr-t1.json"])[1].startswith("nr-5215")
    (new / "nr-5215.json").write_text(json.dumps(session))
    assert changed_reports(old, new, [*names, "nr-t1.json"]) == (
        True,
        "nr-t1: kein früherer Release",
    )
    # weggefallener Bericht (Supervision AN2); der Index zählt nicht
    (old / "nr-t2.json").write_text(json.dumps(leg))
    (old / "index-nr.json").write_text("{}")
    assert changed_reports(old, new, names) == (True, "entfallene Berichte: nr-t2")


def test_build_jobs():
    """Ein build pro Rat und Legislatur, fällige Sessionen neu laden (Supervision AN3)."""
    sessions = [
        {"id": 5216, "legislature": 52},
        {"id": 5217, "legislature": 52},
        {"id": 5301, "legislature": 53},
    ]
    jobs = build_jobs(sessions, {"nr": 5113, "sr": 5217})
    assert jobs == [
        {"council": "nr", "legislature": "52", "refresh": "5216 5217"},
        {"council": "nr", "legislature": "53", "refresh": "5301"},
        {"council": "sr", "legislature": "52", "refresh": "5217"},
        {"council": "sr", "legislature": "53", "refresh": "5301"},
    ]


def test_plan_slot_from_outside():
    """Start von aussen (Auslöser auf dem Hosting) mit Uhrzeit wie ein geplanter Lauf."""
    names = lambda r: [s["name"] for s in r[0]]  # noqa: E731
    session_day = datetime(2026, 12, 7, 12, 31, tzinfo=UTC)
    assert names(plan(SESSIONS, session_day, None, TIMES, "07:00", 1, "13:30")) == [
        "Wintersession 2026"
    ]
    assert names(plan(SESSIONS, session_day, None, TIMES, "07:00", 1, "14:00")) == []
    # ausserhalb der Session: 07:00 nur montags (Wochenlauf), sonst nichts
    monday_after = datetime(2027, 1, 11, 6, 1, tzinfo=UTC)
    tuesday_after = datetime(2027, 1, 12, 6, 1, tzinfo=UTC)
    assert names(plan(SESSIONS, monday_after, None, TIMES, "07:00", 1, "07:00")) == [
        "Wintersession 2026"
    ]
    assert names(plan(SESSIONS, tuesday_after, None, TIMES, "07:00", 1, "07:00")) == []
    assert names(plan(SESSIONS, monday_after, None, TIMES, "07:00", 1, "13:30")) == []


def test_planned_time():
    """Termin eines Laufs in UTC, für das Überspringen doppelter Läufe (BM2)."""
    from pipeline.schedule import planned_time

    winter = datetime(2026, 12, 7, 12, 41, tzinfo=UTC)
    summer = datetime(2027, 7, 5, 11, 41, tzinfo=UTC)
    assert planned_time("30 12 * * *", None, winter) == datetime(2026, 12, 7, 12, 30, tzinfo=UTC)
    assert planned_time(None, "13:30", winter) == datetime(2026, 12, 7, 12, 30, tzinfo=UTC)
    assert planned_time(None, "13:30", summer) == datetime(2027, 7, 5, 11, 30, tzinfo=UTC)
    assert planned_time(None, None, winter) is None


def test_hosting_trigger_slots_match_schedule():
    """Die Uhrzeiten im Auslöser auf dem Hosting passen zu config/schedule.yaml."""
    import re
    from pathlib import Path

    php = Path("deploy/zeitplan-ausloeser.php").read_text(encoding="utf-8")
    slots = re.search(r"const SLOTS = \[(.*?)\];", php).group(1)
    sched = load_schedule()
    expected = set(sched["session_times"]) | {sched["weekly"]["time"]}
    assert set(re.findall(r"'(\d\d:\d\d)'", slots)) == expected


def test_due_rejects_bad_slot():
    import argparse

    import pytest

    from pipeline.cli import _slot

    assert _slot("07:00") == "07:00"
    for bad in ("7:00", "24:00", "13:30; rm", ""):
        with pytest.raises(argparse.ArgumentTypeError):
            _slot(bad)


def test_workflow_has_no_github_schedule():
    """Nur der Auslöser auf dem Hosting startet den Zeitplan (Entscheid 8.12.2026)."""
    from pathlib import Path

    import yaml

    wf = yaml.safe_load(Path(".github/workflows/zeitplan.yml").read_text(encoding="utf-8"))
    triggers = wf[True]  # «on» liest YAML als True
    assert "schedule" not in triggers
    assert "slot" in triggers["workflow_dispatch"]["inputs"]


def test_texts_job_does_not_hold_or_count_as_data_run():
    """Der Job «texte» im Zeitplan startet KI-Texte als eigenen Lauf (Entscheid 11.12.2026).

    deploy.yml und plan zählen Jobs «… / run» als Datenlauf; ein Fehler bei den Texten darf den
    Zeitplan nicht rot färben, und der Upload (workflow_run) hängt nicht von den Texten ab.
    """
    from pathlib import Path

    import yaml

    wf = yaml.safe_load(Path(".github/workflows/zeitplan.yml").read_text(encoding="utf-8"))
    job = wf["jobs"]["texte"]
    assert not job["name"].endswith("run")
    assert job["continue-on-error"] is True
    assert "uses" not in job  # kein workflow_call: sonst wartete der Upload auf die Texte
    assert "texte.yml" in job["steps"][-1]["run"]
    texte = yaml.safe_load(Path(".github/workflows/texte.yml").read_text(encoding="utf-8"))
    assert all(not name.endswith("run") for name in texte["jobs"])
    triggers = texte[True]  # «on» liest YAML als True
    assert set(triggers) == {"workflow_dispatch"}  # kein workflow_call: es gibt keinen Aufrufer
    # Ein Start für alle Sessionen: concurrency hält nur einen wartenden Lauf (R3).
    start = job["steps"][-1]["run"]
    assert start.count("gh workflow run") == 1
    assert "for session" not in start


def test_texts_direct_uses_publishable_list():
    """publish direct übernimmt nur, was pipeline.texts run unter publishable listet (K18)."""
    from pathlib import Path

    import yaml

    texte = yaml.safe_load(Path(".github/workflows/texte.yml").read_text(encoding="utf-8"))
    steps = {s.get("name", ""): s for s in texte["jobs"]["erzeugen"]["steps"]}
    run = steps["Texte schreiben und prüfen (Infomaniak)"]["run"]
    assert "--publishable" in run
    direct = steps["Direkt nur Geschäfte der Freigabeliste (K18)"]
    assert "direct" in direct["if"]
    assert "direkt.json" in direct["run"]
    # Keine eigene Ersatzregel mehr neben der Liste.
    assert 'checks.get("ai")' not in direct["run"]
    # Keine Log-Auszüge in die Zusammenfassung (Antworten von Servern).
    text = Path(".github/workflows/texte.yml").read_text(encoding="utf-8")
    assert "Log (Ende)" not in text
    assert "tail -n 40" not in text


def test_export_info():
    info = export_info(load_schedule())
    assert info["timezone"] == "Europe/Zurich"
    assert info["duringSession"] == ["07:00", "13:30", "20:30"]
    assert info["outsideSession"] == {"isoWeekday": 1, "time": "07:00"}


def test_changed_open_businesses(tmp_path):
    """Datei offener Geschäfte: neuer Status oder Beschluss zählt, nur neuer Abruf nicht."""
    import json

    def write(folder, downloaded, status, key):
        folder.mkdir(exist_ok=True)
        entry = {
            "downloadedAt": downloaded,
            "status": {"de": status},
            "drafts": [{"number": 1, "decisions": [{"key": key}]}],
        }
        data = {"source": {"downloadedAt": downloaded, "snapshot": downloaded}}
        text = json.dumps(data | {"businesses": {"1": entry}})
        (folder / "nr-leg52-open.json").write_text(text)

    names = ["nr-leg52-open.json"]
    old, new = tmp_path / "old", tmp_path / "new"
    write(old, "a", "In Kommission", "1101015")
    write(new, "b", "In Kommission", "1101015")
    assert changed_reports(old, new, names)[0] is False
    write(new, "b", "In Kommission", "1101002")
    assert changed_reports(old, new, names)[0] is True
    write(new, "b", "Erledigt", "1101015")
    assert changed_reports(old, new, names)[0] is True
