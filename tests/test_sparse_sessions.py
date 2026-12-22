"""Sessionen ohne oder mit wenigen gezählten Abstimmungen (M0.8), letzte Abstimmung (M4.5).

Vor einer neuen Session (z. B. Frühjahrssession 2027) holt der Zeitplan eine Session, die erst
wenige oder keine Abstimmungen hat. Pipeline und Export dürfen daran nicht scheitern, das
Schema des Exports bleibt gültig, und unter der Mindestzahl stehen nur Anzahlen, keine Anteile
(docs/methode.md, «Filter», «Muster», «Seite der Mehrheit», «Massstab»).
"""

import json
from datetime import date, datetime
from pathlib import Path

import httpx
import numpy as np
import polars as pl
import pytest
from test_build import NR, SESSIONS, _session_tables
from test_metrics import PATTERNS, RULES, SEATS, _ballots, _report_tables, _vote

from checks.config import load_rules as checks_rules
from checks.export_schema import check_export_schema
from checks.findings import Findings
from pipeline import build, cli
from pipeline.export.combine import write_combined
from pipeline.export.patterns import _headline
from pipeline.metrics import axis
from pipeline.metrics.coalitions import analyze, last_vote_seats
from pipeline.transform.parl_ws import ValidationError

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
    if side is None:  # eine Seite ohne Fraktion, z. B. eigene Achse aus einer Abstimmung
        assert {g["side"] for g in report["groups"]} != {"left", "center", "right"}
        return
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


def _monitor(monkeypatch, *args: str) -> int:
    """monitor <args>, Exit-Code (Meldungen als Text: 1, wie Python)."""
    import sys

    monkeypatch.setattr(sys, "argv", ["monitor", *args])
    try:
        cli.main()
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    return 0


def test_run_without_votes_is_nothing_to_compute(monkeypatch, capsys):
    """Session ohne Abstimmungen: kein Export, Exit 4, mit --allow-empty Exit 0. Netz- und
    Datenfehler gehen durch, auch mit --allow-empty."""

    def fail(error):
        def fetch(c, name):
            raise error

        monkeypatch.setattr(cli.parl_ws, "fetch_session", fetch)

    fail(cli.parl_ws.NoVotesError("NR: keine Abstimmungen in «Frühjahrssession 2027»"))
    monkeypatch.setattr(cli, "_analyze", lambda *a: pytest.fail("kein Export erwartet"))
    args = ["run", "--council", "nr", "--session", "Frühjahrssession 2027"]
    assert _monitor(monkeypatch, *args, "--allow-empty") == 0
    assert "Nichts zu rechnen: NR: keine Abstimmungen" in capsys.readouterr().out
    assert _monitor(monkeypatch, *args) == cli.EXIT_NOTHING == 4
    for error in (httpx.ConnectError("Netz"), RuntimeError("totalElements"), ValidationError("x")):
        fail(error)
        with pytest.raises(type(error)):
            _monitor(monkeypatch, *args, "--allow-empty")


@pytest.mark.parametrize(
    "patterns",
    [
        [UNANIMOUS, TIE],
        # drei gleich weit voneinander entfernte Blöcke: erste Dimension beliebig
        [
            {"G": "yes", "S": "yes", "GL": "no", "M-E": "no", "RL": "no", "V": "no"},
            {"G": "no", "S": "no", "GL": "yes", "M-E": "yes", "RL": "no", "V": "no"},
            {"G": "no", "S": "no", "GL": "no", "M-E": "no", "RL": "yes", "V": "yes"},
        ],
    ],
    ids=["keine-umstrittene", "drei-gleiche-Abstände"],
)
def test_single_run_without_axis_exits_4(tmp_path, monkeypatch, capsys, patterns):
    """monitor analyze/run: eigene Achse nicht bestimmbar, kein Traceback, nichts geschrieben."""
    tables = _session_tables(SESSIONS[0], patterns, 0, 1)
    monkeypatch.setattr(cli, "WEB_DATA", tmp_path / "web")
    monkeypatch.setattr(cli, "DATA", tmp_path)
    folder = tmp_path / "session_5215" / "20261205T160000Z"
    monkeypatch.setattr(cli.parl_ws, "latest_snapshot", lambda c, sid: folder)
    monkeypatch.setattr(cli.transform_parl_ws, "load_session", lambda f, c: tables)
    assert _monitor(monkeypatch, "analyze", "--session-id", "5215") == 4
    assert "Achse nicht bestimmbar" in capsys.readouterr().out
    monkeypatch.setattr(cli, "_fetch", lambda c, name: (folder, tables))
    assert _monitor(monkeypatch, "run", "--session", "x") == 4
    assert _monitor(monkeypatch, "run", "--session", "x", "--allow-empty") == 0
    assert list(tmp_path.iterdir()) == []


def _axis(patterns: list[dict]):
    ballots = [b for i, p in enumerate(patterns, 1) for b in _ballots(i, p)]
    votes = [
        _vote(i, [b for b in ballots if b["vote_id"] == i]) for i in range(1, len(patterns) + 1)
    ]
    return analyze(pl.DataFrame(votes), pl.DataFrame(ballots), RULES)


def test_equal_coordinates_belong_to_center():
    """Eine Abstimmung, zwei Blöcke: Gleich liegende Fraktionen in der festen Folge; wer beim
    Zentrum liegt, steht auf keiner Seite (nie aus Rechenrauschen links oder rechts)."""
    a = _axis([PATTERNS[0]])  # G, S, GL, M-E gegen RL, V
    assert a.groups == ["G", "S", "GL", "M-E", "RL", "V"]
    assert a.coords["G"] == a.coords["S"] == a.coords["GL"] == a.coords["M-E"] < 0
    assert a.coords["RL"] == a.coords["V"] > 0
    # Sitze zusammen G, S, … bis zur Hälfte
    total, acc = sum(SEATS.values()), 0
    for g in a.groups:
        acc += SEATS[g]
        if acc * 2 >= total:
            break
    assert a.center == g
    row = a.votes.row(0, named=True)
    assert row["cross_main"] is False
    assert row["cross_center_counts_left"] is False and row["cross_center_both_sides"] is True
    assert a.order_stability["G<S"] == 0.0 and a.order_stability["M-E<RL"] == 1.0
    # Sieger in der Folge der Achse, auch gleich liegende (nie in der zufälligen eines Sets)
    assert row["winners"] in (["G", "S", "GL", "M-E"], ["RL", "V"])
    assert row["losers"] in (["G", "S", "GL", "M-E"], ["RL", "V"])


@pytest.mark.parametrize(
    "codes",
    [
        [[1, 1, 1]],  # alle gleich
        [[1, 2, 0]],  # dritte Fraktion immer gespalten: kein gemeinsames Paar
        [[1, 2, 2], [2, 1, 2], [2, 2, 1]],  # gleichseitig
    ],
    ids=["gleich", "kein-Paar", "gleichseitig"],
)
def test_axis_undetermined(codes):
    with pytest.raises(axis.AxisUndetermined):
        axis.fit_axis(np.array(codes), ["S", "M-E", "V"], "V")


def test_axis_orientation_without_positive_group():
    """V in der Mitte (Koordinate 0) oder nicht da: erste Fraktion der Folge liegt links."""
    codes = np.array([[1, 2, 1], [1, 2, 2]])  # G und S gegenüber, V dazwischen
    coords, _ = axis.fit_axis(codes, ["G", "S", "V"], "V")
    assert coords["V"] == 0 and coords["G"] < 0 < coords["S"]
    coords, _ = axis.fit_axis(codes[:, :2], ["G", "S"], "V")
    assert coords["G"] < 0 < coords["S"]


def _legislature(tmp_path, monkeypatch, specs: dict[int, list[dict] | None], number=52):
    """build für Sessionen {ID: Muster, None = ohne Abstimmungen}; list_sessions nennt nur sie."""
    raw = tmp_path / "raw"
    sessions = [s | {"legislature": number} for s in SESSIONS if s["id"] in specs]
    tables, folders = {}, {}
    for i, s in enumerate(sessions):
        if specs[s["id"]] is None:
            continue
        folder = raw / "parl_ws" / "nr" / f"session_{s['id']}" / "20270302T120000Z"
        folder.mkdir(parents=True, exist_ok=True)
        folders[s["id"]] = folder
        t = _session_tables(s, specs[s["id"]], 1000 * i, 1)
        t["session"] = t["session"].with_columns(legislature=pl.lit(number))
        tables[folder] = t
    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(build, "today", lambda: TODAY)
    monkeypatch.setattr(build.parl_ws, "list_sessions", lambda leg: sessions)
    monkeypatch.setattr(build, "snapshot_for", lambda c, s, **_: folders.get(s["id"]))
    monkeypatch.setattr(build.transform, "load_session", lambda folder, c: tables[folder])
    monkeypatch.setattr(build.transform, "write_clean", lambda *a: None)
    return tables


@pytest.mark.parametrize(
    ("specs", "reason"),
    [
        ({}, "noch keine Session begonnen"),
        ({5215: None}, "noch keine Abstimmungen"),
        ({5215: [UNANIMOUS, TIE]}, "keine umstrittene Abstimmung"),
    ],
    ids=["ohne-Session", "ohne-Abstimmungen", "nichts-umstritten"],
)
def test_legislature_with_nothing_to_compute(tmp_path, monkeypatch, capsys, specs, reason):
    """Beginn der Legislatur 53: Exit 4, Ausgabeordner Byte für Byte wie vorher. Gibt es schon
    einen veröffentlichten Bericht, fehlen Daten: Exit 1."""
    _legislature(tmp_path, monkeypatch, specs, 53)
    out, data = tmp_path / "web", tmp_path / "data"
    out.mkdir()
    data.mkdir()
    (out / "nr-leg52.json").write_text("{}", encoding="utf-8")
    (out / "index-nr.json").write_text("alt", encoding="utf-8")
    monkeypatch.setattr(cli, "WEB_DATA", out)
    monkeypatch.setattr(cli, "DATA", data)
    before = {f.name: f.read_bytes() for f in out.iterdir()}
    args = ("build", "--council", "nr", "--legislature", "53")
    assert _monitor(monkeypatch, *args) == 4
    text = capsys.readouterr().out
    assert "Nichts zu rechnen: NR, Legislatur 53" in text and reason in text
    assert {f.name: f.read_bytes() for f in out.iterdir()} == before
    assert list(data.iterdir()) == []
    (data / "previous" / "nr").mkdir(parents=True)
    (data / "previous" / "nr" / "nr-leg53.json").write_text("{}", encoding="utf-8")
    assert _monitor(monkeypatch, *args) == 1


def test_build_errors_are_never_nothing(tmp_path, monkeypatch):
    """Netz- und Datenfehler im build gehen durch."""
    _legislature(tmp_path, monkeypatch, {5215: PATTERNS})
    monkeypatch.setattr(cli, "WEB_DATA", tmp_path / "web")
    monkeypatch.setattr(cli, "DATA", tmp_path)
    args = ("build", "--council", "nr", "--legislature", "52")
    for name in ("list_sessions", "load_session"):
        for error in (httpx.ReadTimeout("Netz"), ValidationError("Resultat"), RuntimeError("x")):

            def fail(*a, error=error):
                raise error

            with monkeypatch.context() as m:
                m.setattr(build.parl_ws if name == "list_sessions" else build.transform, name, fail)
                with pytest.raises(type(error)):
                    _monitor(m, *args)
    assert not (tmp_path / "web").exists()


def test_empty_index_of_council_of_states_is_an_error(monkeypatch):
    """Leeres Verzeichnis aller SR-Abstimmungen: Störung, nicht «keine Abstimmungen»."""
    monkeypatch.setattr(cli.parl_ws, "store_raw", lambda *a: None)
    session = SESSIONS[0]

    def index(content):
        monkeypatch.setattr(
            cli.parl_ws, "paged", lambda c, *a: iter([(0, {"content": content}, "u")])
        )

    index([])
    with pytest.raises(RuntimeError, match="leer"):
        cli.parl_ws._store_votes_cs(None, "x", session)
    index([{"id": 1, "start": "2020-01-01T08:00:00"}])
    assert cli.parl_ws._store_votes_cs(None, "x", session) == []


def test_snapshot_without_vote_files_is_a_data_error(tmp_path):
    from pipeline.transform.parl_ws import NoVotes, load_session

    env = {"payload": {"id": 5215}, "downloaded_at": "2026-12-05T16:00:00+00:00"}
    (tmp_path / "session.json").write_text(json.dumps(env), encoding="utf-8")
    with pytest.raises(ValidationError) as e:
        load_session(tmp_path, NR)
    assert not isinstance(e.value, NoVotes)
    (tmp_path / "votes_de_p000.json").write_text('{"payload": {"content": []}}', encoding="utf-8")
    with pytest.raises(NoVotes):
        load_session(tmp_path, NR)


def test_seats_from_last_session_with_ballots(tmp_path, monkeypatch):
    """Letzte Session ohne Einzelstimmen: Sitze aus der letzten Session, die welche hat."""
    tables = _legislature(tmp_path, monkeypatch, {5215: PATTERNS, 5216: PATTERNS[:4], 5217: [TIE]})
    first, second, last = tables.values()
    vacant = (pl.col("group_code") == "S") & (pl.col("member_id") == 30)
    second["ballots"] = second["ballots"].filter(~vacant)
    last["ballots"] = last["ballots"].clear()
    out = tmp_path / "web"
    build.build_legislature(NR, 52, RULES, out)
    for name in ("nr-leg52", "nr-5215", "nr-5217"):
        report = json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        seats = {g["code"]: g["seats"] for g in report["groups"]}
        assert seats == SEATS | {"S": SEATS["S"] - 1}


def test_every_field_without_counted_votes(tmp_path, monkeypatch):
    """0 gezählte: jedes Feld nach der Tabelle in methode.md, «Leere Ausschnitte»."""
    _, reports, out, _ = _build(tmp_path, monkeypatch, [UNANIMOUS, UNANIMOUS, TIE])
    r, leg = reports["nr-5217"], reports["nr-leg52"]
    for key in ("groups", "axis", "displayOrder", "excludedGroups", "broadCenterBlocks",
                "orderStability", "axisBasis", "axisSessions"):  # fmt: skip
        assert r[key] == leg[key], key
    assert all(v["filtered"] and v["filterReason"] and v["pattern"] is None for v in r["votes"])
    assert r["coalitionTypes"] == [
        {"type": t, "count": 0, "share": None} for t in ("cross_camp", "one_camp")
    ]
    assert r["alternativeDefinitions"] == {} and r["byVoteType"] == {} and r["coalitions"] == []
    shares = [f"{s:.2f}" for s in RULES.get("filter", "sensitivity_shares")]
    assert r["sensitivity"] == {s: {"votes": 0} for s in shares}
    assert set(r["sideShareSensitivity"]) == {"0.50", "0.60", "0.67"}
    for item in r["sideShareSensitivity"].values():
        assert item == {"votes": 0, "main": {"count": 0, "share": None}}
    for key in ("perBusinessEqual", "exampleVote", "headline", "topBusiness", "crossCampScale"):
        assert r[key] is None, key
    assert all(p["n"] == 0 and p["share"] is None for p in r["agreementMatrix"])
    assert all(c["median"] is None and c["values"] == [] for c in r["cohesion"])
    assert all((m["count"], m["share"], m["of"]) == (0, None, 0) for m in r["majorityShare"])
    assert all(v == 0 for u in r["unity"] for k, v in u.items() if k != "group")
    assert all(c["together"] == 0 and c["seats"] > 0 for c in r["groupCombinations"])
    side = r["majoritySide"]
    assert side["counted"] == side["left"]["count"] == side["even"]["count"] == 0
    assert side["left"]["groups"] and side["right"]["share"] is None
    p = r["patterns"]
    assert [i["majority"] for i in p["items"]] == [i["majority"] for i in leg["patterns"]["items"]]
    assert p["other"] == {"count": 0, "combinations": 0, "maxCount": 0}
    assert p["coverage"] == {"count": 0, "share": None, "scale": None}
    assert p["perBusinessEqual"] == {
        "businesses": 0, "votesWithoutBusiness": 0,
        "patterns": [None] * len(p["items"]), "coverage": None,
    }  # fmt: skip
    for f in r["topicFieldStats"]:
        assert f["counted"] == 0 and all(b["counted"] == 0 for b in f["byBusiness"])
    assert r["businesses"] and r["lastVoteAt"] and r["sittingDays"]

    def load(name):
        return json.loads((out / name).read_text(encoding="utf-8"))

    assert load("nr-5217.head.json") == {
        k: v for k, v in r.items() if k not in ("votes", "businesses")
    }
    index = load("index-nr.json")
    assert all("nr-5217" not in t["counts"] for t in index["topics"])
    both = load("session-5217.json")["councils"]["nr"]
    assert both["headline"] is None and both["topBusiness"] is None and both["businesses"] == 1
    shard = load("businesses/1.json")["businesses"]["1"]
    station = next(s for s in shard["stations"] if s["sessionId"] == 5217)
    assert len(station["votes"]) == 3 and "1" in load("stand-5217.json")["businesses"]
    (row,) = [b for b in load("search-de.json")["businesses"] if b[0] == 1]
    assert row[5]["nr-5217"] == 3
    kinds = {c["type"] for s in load("stories-5217.json")["stacks"] for c in s["cards"]}
    assert "overview" in kinds and not kinds & {"pattern", "wholeDay"}


def test_topic_without_counted_votes(tmp_path, monkeypatch):
    """Sachbereich mit Abstimmungen, aber ohne gezählte: Bericht mit Anzahlen, ohne Anteile."""
    from test_build import _business_tables

    tables = _legislature(tmp_path, monkeypatch, {5215: PATTERNS, 5216: [UNANIMOUS, TIE]})
    second = list(tables.values())[1]
    second |= _business_tables(2)  # Geschäft 2 mit Sachbereich 2, nur in dieser Session
    second["votes"] = second["votes"].with_columns(business_id=pl.lit(2))
    out = tmp_path / "web"
    build.build_legislature(NR, 52, RULES, out)
    report = json.loads((out / "nr-leg52-t2.json").read_text(encoding="utf-8"))
    assert report["totals"] == {"votes": 2, "counted": 0, "filtered": 2}
    _assert_counts_only(report)
    assert report["headline"] is None and report["exampleVote"] is None
    assert all("values" not in c for c in report["cohesion"])
    index = json.loads((out / "index-nr.json").read_text(encoding="utf-8"))
    assert "2" not in {t["id"] for t in index["topics"]}


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ([0, 5, 0], (1, None)),
        ([0, 2, 3], (2, 1)),
        ([0, 0, 0], None),
    ],
)
def test_headline_never_names_pattern_with_zero(counts, expected):
    """Muster mit Anzahl 0: nie first, second oder tiedWith; other macht den Rest aus."""
    h = _headline(counts, 40, False, RULES)
    if expected is None:
        assert h is None
        return
    assert (h["first"], h["second"]) == expected
    assert 0 not in h["tiedWith"]
    if expected[1] is None:
        assert h["coverage"] is None and h["close"] is None and h["tie"] is False


def _previous_report(sid: int, legislature: int = 52) -> dict:
    return {
        "id": f"nr-{sid}", "kind": "session", "council": "NR", "legislature": legislature,
        "status": "final", "start": f"2026-0{sid % 10}-01", "end": f"2026-0{sid % 10}-20",
        "sessionType": "1", "belowMinimum": False,
        "totals": {"votes": 100, "counted": 100, "filtered": 0},
        "coalitionTypes": [{"type": "cross_camp", "count": 50 + sid % 10}],
        "coalitions": [], "votes": [], "title": {"de": "x"},
    }  # fmt: skip


def test_missing_band_of_previous_legislature_is_an_error(tmp_path, monkeypatch):
    """Legislatur 53, erste Session über der Mindestzahl: Ohne die Berichte der Legislatur 52 ist
    der Lauf ein Fehler, mit ihnen stammt das Band daraus. In 52 (erste) kein Band, kein Fehler."""
    many = [PATTERNS[i % len(PATTERNS)] for i in range(MIN_VOTES + 20)]
    out = tmp_path / "web"
    monkeypatch.setattr(cli, "WEB_DATA", out)
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")

    _legislature(tmp_path, monkeypatch, {5215: many}, 52)
    build.build_legislature(NR, 52, RULES, tmp_path / "erste")
    first = json.loads((tmp_path / "erste" / "nr-5215.json").read_text(encoding="utf-8"))
    assert first["belowMinimum"] is False and first["crossCampScale"] is None

    _legislature(tmp_path, monkeypatch, {5215: many}, 53)
    with pytest.raises(build.BuildError, match="keine Sessionsberichte der Legislatur 52"):
        build.build_legislature(NR, 53, RULES, out)
    assert not out.exists()
    assert _monitor(monkeypatch, "build", "--legislature", "53") == 1

    out.mkdir()
    for sid in (5201, 5202, 5203):
        (out / f"nr-{sid}.json").write_text(json.dumps(_previous_report(sid)), encoding="utf-8")
    listed = {"kind": "legislature", "legislature": 52, "council": "NR"}
    (out / "nr-leg52.json").write_text(
        json.dumps(listed | {"sessions": ["nr-5201", "nr-5202", "nr-5203", "nr-5204"]}),
        encoding="utf-8",
    )
    with pytest.raises(build.BuildError, match="es fehlen: nr-5204"):
        build.build_legislature(NR, 53, RULES, out)
    (out / "nr-5204.json").write_text("{", encoding="utf-8")
    with pytest.raises(build.BuildError, match="nicht lesbar: nr-5204.json"):
        build.build_legislature(NR, 53, RULES, out)
    assert not (out / "nr-5215.json").exists()
    (out / "nr-5204.json").write_text(json.dumps(_previous_report(5204)), encoding="utf-8")
    monkeypatch.setattr(build, "write_council_index", lambda *a: None)  # Platzhalter ohne Felder
    build.build_legislature(NR, 53, RULES, out)
    scale = json.loads((out / "nr-5215.json").read_text(encoding="utf-8"))["crossCampScale"]
    assert scale["basis"] == "previous_legislature"
    assert (scale["min"], scale["max"]) == (0.51, 0.54) and len(scale["sessions"]) == 4


def test_few_votes_need_no_previous_legislature(tmp_path, monkeypatch):
    """Unter der Mindestzahl gibt es nie ein Band: Berichte der Vorlegislatur fehlen ohne Fehler."""
    _legislature(tmp_path, monkeypatch, {5215: PATTERNS}, 53)
    build.build_legislature(NR, 53, RULES, tmp_path / "web")
    report = json.loads((tmp_path / "web" / "nr-5215.json").read_text(encoding="utf-8"))
    assert report["belowMinimum"] and report["crossCampScale"] is None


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
