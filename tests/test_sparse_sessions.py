"""Sessionen ohne oder mit wenigen gezählten Abstimmungen (M0.8), letzte Abstimmung (M4.5).

Vor einer neuen Session (z. B. Frühjahrssession 2027) holt der Zeitplan eine Session, die erst
wenige oder keine Abstimmungen hat. Pipeline und Export dürfen daran nicht scheitern, das
Schema des Exports bleibt gültig, und unter der Mindestzahl stehen nur Anzahlen, keine Anteile
(docs/methode.md, «Filter», «Muster», «Seite der Mehrheit», «Massstab»).
"""

import json
from datetime import date, datetime
from pathlib import Path

import polars as pl
import pytest
from test_build import NR, SESSIONS, _session_tables
from test_metrics import PATTERNS, RULES, SEATS, _ballots, _report_tables, _vote

from checks.config import load_rules as checks_rules
from checks.export_schema import check_export_schema
from checks.findings import Findings
from pipeline import build, cli
from pipeline.export.combine import write_combined
from pipeline.metrics.coalitions import analyze, last_vote_seats

NEW = SESSIONS[2]  # Frühjahrssession 2027, 5217
TODAY = date(2027, 3, 2)
MIN_VOTES = RULES.get("filter", "min_counted_votes")
# Alle Fraktionen dafür: fast einstimmig, wird gefiltert (near_unanimous)
UNANIMOUS = dict.fromkeys(SEATS, "yes")
# 100 Ja (G, GL, V) gegen 100 Nein (S, M-E, RL, fraktionslos): Gleichstand, gefiltert (tie)
TIE = {"G": "yes", "S": "no", "GL": "yes", "M-E": "no", "RL": "no", "V": "yes"}


def _new_session(patterns: list[dict]) -> dict[str, pl.DataFrame]:
    """Tabellen der neuen Session, Abstimmungen am ersten und zweiten Sessionstag."""
    tables = _session_tables(NEW, patterns, 200, 1)
    n = tables["votes"].height
    tables["votes"] = tables["votes"].with_columns(
        date=pl.Series([datetime(2027, 3, 1 + i % 2, 15, i) for i in range(n)]),
        downloaded_at=pl.lit("2027-03-02T12:00:00+00:00"),
    )
    return tables


def _build(tmp_path: Path, monkeypatch, patterns: list[dict] | None):
    """Legislatur mit den Sessionen 5215, 5216 und der neuen; None = neue ohne Abstimmungen."""
    raw = tmp_path / "raw"
    tables, folders = {}, {}
    specs = {5215: (PATTERNS, 0, 1), 5216: (PATTERNS[:4], 100, 2)}
    for s in SESSIONS:
        if s["id"] == NEW["id"] and patterns is None:
            continue
        folder = raw / "parl_ws" / "nr" / f"session_{s['id']}" / "20270302T120000Z"
        folder.mkdir(parents=True)
        folders[s["id"]] = folder
        tables[folder] = (
            _new_session(patterns) if s["id"] == NEW["id"] else _session_tables(s, *specs[s["id"]])
        )
    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(build, "today", lambda: TODAY)
    monkeypatch.setattr(build.parl_ws, "list_sessions", lambda leg: SESSIONS)
    # Ohne Abstimmungen gibt snapshot_for None (NoVotesError beim Abruf, siehe unten)
    monkeypatch.setattr(build, "snapshot_for", lambda c, s, **_: folders.get(s["id"]))
    monkeypatch.setattr(build.transform, "load_session", lambda folder, c: tables[folder])
    monkeypatch.setattr(build.transform, "write_clean", lambda *a: None)
    out = tmp_path / "web"
    meta = build.build_legislature(NR, 52, RULES, out)
    write_combined(out)
    reports = {
        f.stem: json.loads(f.read_text(encoding="utf-8"))
        for f in out.glob("nr-*.json")
        if not f.name.endswith(".head.json")
    }
    return meta, reports, out, tables


def _schema_errors(out: Path) -> list[tuple[str, str]]:
    """Alle Dateien des Ordners gegen checks/schema/export.json (wie checks verify)."""
    reports, heads, indexes, combined = {}, {}, {}, []
    for f in sorted(out.rglob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        if f.name.endswith(".head.json"):
            heads[f.name.removesuffix(".head.json")] = (f, doc)
        elif f.name.startswith(("nr-", "sr-")):
            reports[f.stem] = doc
        elif f.name.startswith("index-"):
            indexes[f.name] = doc
        elif f.name != "index.json":
            combined.append((str(f.relative_to(out)), doc, True))
    findings = Findings()
    check_export_schema(reports, heads, indexes, checks_rules().version, findings, None, combined)
    return [(x.code, x.where) for x in findings.errors()]


def _shares(value, path: str = "") -> list[tuple[str, object]]:
    """Alle Werte unter einem Schlüssel «share» (auch in Listen), mit Pfad."""
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "share":
                out.append((f"{path}.{k}", v))
            out += _shares(v, f"{path}.{k}")
    elif isinstance(value, list):
        for v in value:
            out += _shares(v, f"{path}[]")
    return out


def _assert_counts_only(report: dict) -> None:
    """Unter der Mindestzahl: kein Anteil, kein Band, nur Anzahlen."""
    assert report["belowMinimum"] is True and report["minVotes"] == MIN_VOTES
    assert [(p, v) for p, v in _shares(report) if v is not None] == []
    assert report["crossCampScale"] is None
    assert all(i["scale"] is None for i in report["patterns"]["items"])
    assert report["patterns"]["coverage"]["scale"] is None
    pbe = report["patterns"]["perBusinessEqual"]
    assert pbe["coverage"] is None and set(pbe["patterns"]) <= {None}
    counted = report["totals"]["counted"]
    patterns = report["patterns"]
    assert sum(i["count"] for i in patterns["items"]) + patterns["other"]["count"] == counted
    side = report["majoritySide"]
    assert side["counted"] == counted
    assert side["left"]["count"] + side["right"]["count"] + side["even"]["count"] == counted


def test_session_without_votes_is_skipped(tmp_path, monkeypatch):
    """Neue Session ohne Abstimmungen: kein Bericht, die Legislatur rechnet wie bisher."""
    meta, reports, out, _ = _build(tmp_path, monkeypatch, None)
    assert "nr-5217" not in reports and not (out / "session-5217.json").exists()
    assert reports["nr-leg52"]["sessions"] == ["nr-5215", "nr-5216"]
    assert reports["nr-leg52"]["axisSessions"] == ["nr-5215", "nr-5216"]
    index = json.loads((out / "index-nr.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in index["legislatures"][0]["sessions"]] == ["nr-5215", "nr-5216"]
    assert _schema_errors(out) == []
    assert meta["report_id"] == "nr-leg52"


def test_snapshot_without_votes_is_none(monkeypatch):
    """Abruf ohne Abstimmungen (erster Sessionstag, Sondersession des anderen Rats): None."""

    def no_votes(c, s):
        raise build.parl_ws.NoVotesError("NR: keine Abstimmungen")

    def no_snapshot(c, sid):
        raise RuntimeError("Keine Rohdaten")

    monkeypatch.setattr(build.parl_ws, "latest_snapshot", no_snapshot)
    monkeypatch.setattr(build.parl_ws, "fetch_session_record", no_votes)
    assert build.snapshot_for(NR, NEW) is None


@pytest.mark.parametrize(
    ("patterns", "counted"),
    [
        ([PATTERNS[0], UNANIMOUS], 1),  # eine gezählt, eine fast einstimmig
        ([PATTERNS[0], PATTERNS[1], PATTERNS[2]], 3),  # drei Muster gleichauf
        ([UNANIMOUS, UNANIMOUS, TIE], 0),  # Abstimmungen, aber alle gefiltert
        ([TIE], 0),  # nur ein Gleichstand: keine Mehrheit, keine Sieger
    ],
    ids=["1-gezählt", "3-gezählt", "0-gezählt", "nur-Gleichstand"],
)
def test_few_counted_votes_in_legislature_build(tmp_path, monkeypatch, patterns, counted):
    _, reports, out, _ = _build(tmp_path, monkeypatch, patterns)
    report = reports["nr-5217"]
    assert report["totals"] == {
        "votes": len(patterns),
        "counted": counted,
        "filtered": len(patterns) - counted,
    }
    _assert_counts_only(report)
    leg = reports["nr-leg52"]
    assert leg["axisSessions"] == ["nr-5215", "nr-5216", "nr-5217"]
    assert report["axisBasis"] == "nr-leg52"
    # Achse und Sitze der Legislatur: Sitze aus der letzten Abstimmung der neuen Session
    seats = {g["code"]: g["seats"] for g in leg["groups"]}
    assert seats == SEATS
    for rid in ("nr-5215", "nr-5216", "nr-5217", "nr-leg52-t1"):
        assert {g["code"]: g["seats"] for g in reports[rid]["groups"]} == seats
    # Schlagzeile nur aus Anzahlen; ohne gezählte Abstimmung keine (Methode: «das häufigste
    # Muster des Ausschnitts»), «knapp dahinter» und Anteil erst ab der Mindestzahl
    headline = report["headline"]
    if counted == 0:
        assert headline is None and report["topBusiness"] is None
        assert report["exampleVote"] is None
        assert all(i["count"] == 0 for i in report["patterns"]["items"])
    elif counted == 1:
        assert headline["second"] is None and headline["coverage"] is None
        assert headline["close"] is None and headline["tie"] is False
    else:
        assert headline["tie"] is True and headline["close"] is None
        assert headline["coverage"] == {"count": 2, "share": None}
    # Seite der Mehrheit: Seiten aus der Legislatur, Anzahlen stehen, Anteile null
    assert report["majoritySide"]["left"]["groups"] == leg["majoritySide"]["left"]["groups"]
    # Legislatur zählt die neue Session mit, ihr Verlauf ohne Anteile für sie
    assert leg["totals"]["counted"] == sum(
        reports[s]["totals"]["counted"] for s in ("nr-5215", "nr-5216", "nr-5217")
    )
    point = next(p for p in leg["perSession"] if p["sessionId"] == "nr-5217")
    assert point["belowMinimum"] and point["counted"] == counted
    assert [v for _, v in _shares(point)] == [None] * (2 + len(point["patterns"]))
    # Dateien beider Räte und Index entstehen, Schema gültig
    both = json.loads((out / "session-5217.json").read_text(encoding="utf-8"))
    assert both["councils"]["nr"]["belowMinimum"] is True
    assert both["councils"]["nr"]["totals"]["counted"] == counted
    assert (out / "stories-5217.json").exists()
    index = json.loads((out / "index-nr.json").read_text(encoding="utf-8"))
    entry = next(s for s in index["legislatures"][0]["sessions"] if s["id"] == "nr-5217")
    assert entry["counted"] == counted
    assert _schema_errors(out) == []


def _run(tmp_path, monkeypatch, patterns: list[dict]) -> dict:
    """monitor run für die Session allein (eigene Achse), wie test_cli_analyze_below_minimum."""
    ballots, votes = [], []
    for i, p in enumerate(patterns, start=1):
        b = _ballots(i, p)
        ballots += b
        votes.append(_vote(i, b))
    tables = _report_tables((pl.DataFrame(votes), pl.DataFrame(ballots)))
    tables["session_titles"] = pl.DataFrame(
        [{"lang": lang, "title": "Test"} for lang in ("de", "fr", "it")]
    )
    monkeypatch.setattr(cli, "WEB_DATA", tmp_path / "web")
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "RAW", tmp_path / "raw")
    folder = tmp_path / "raw" / "parl_ws" / "nr" / "session_5217" / "20270302T120000Z"
    return json.loads(cli._analyze(tables, folder).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("patterns", "counted"),
    [([PATTERNS[0], UNANIMOUS], 1), (PATTERNS[:3], 3)],
    ids=["1-gezählt", "3-gezählt"],
)
def test_few_counted_votes_in_single_run(tmp_path, monkeypatch, patterns, counted):
    """monitor run mit 1 bis 3 gezählten Abstimmungen: kein Absturz, nur Anzahlen. Die
    eigene Achse aus so wenigen Abstimmungen ist nicht aussagekräftig (siehe Bericht)."""
    report = _run(tmp_path, monkeypatch, patterns)
    assert report["totals"]["counted"] == counted and report["axisBasis"] == "nr-1"
    _assert_counts_only(report)
    assert _schema_errors(tmp_path / "web") == []


def test_run_allow_empty_without_votes(monkeypatch, capsys):
    """monitor run --allow-empty: Session ohne Abstimmungen endet ohne Fehler und ohne Export.

    Ohne Abstimmungen bricht schon der Abruf ab (NoVotesError aus sources), nicht erst die
    Umwandlung (NoVotes); früher fing --allow-empty nur Letzteres."""
    import sys

    def no_votes(c, name):
        raise cli.parl_ws.NoVotesError(f"{c.code}: keine Abstimmungen in «{name}»")

    monkeypatch.setattr(cli.parl_ws, "fetch_session", no_votes)
    monkeypatch.setattr(cli, "_analyze", lambda *a: pytest.fail("kein Export erwartet"))
    args = ["monitor", "run", "--council", "nr", "--session", "Frühjahrssession 2027"]
    monkeypatch.setattr(sys, "argv", [*args, "--allow-empty"])
    cli.main()
    assert "kein Export" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(cli.parl_ws.NoVotesError):
        cli.main()


def test_seats_from_last_vote_by_start_then_id():
    """M4.5: Letzte Abstimmung = grösstes start, bei gleichem start die grösste id (als Zahl).

    Abstimmung 10 und 9 beginnen gleichzeitig, 11 früher. In 10 ist ein SP-Sitz vakant, in 9
    und 11 nicht: Die Sitze kommen aus 10, nicht aus 11 (grösste id) und nicht aus 9 (Reihenfolge
    der Zeilen) und nicht als verschiedene Mitglieder über alle drei (das wären 41)."""
    same = datetime(2027, 3, 2, 10, 0)
    rows = []
    for vid, pattern, start in ((10, PATTERNS[0], same), (9, PATTERNS[1], same),
                                (11, PATTERNS[2], datetime(2027, 3, 2, 9, 0))):  # fmt: skip
        b = _ballots(vid, pattern)
        if vid == 10:
            b = [x for x in b if not (x["group_code"] == "S" and x["member_id"] == 30)]
        rows.append((_vote(vid, b) | {"date": start}, b))
    votes = pl.DataFrame([v for v, _ in rows])
    ballots = pl.DataFrame([x for _, b in rows for x in b])
    expected = SEATS | {"S": SEATS["S"] - 1}
    assert last_vote_seats(ballots, votes) == expected
    # dieselbe Regel in der Auswertung (Legislatur: seat_ballots = letzte Session)
    assert analyze(votes, ballots, RULES, seat_ballots=ballots).seats == expected
    assert analyze(votes, ballots, RULES).seats == expected
