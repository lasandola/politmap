"""Nachkontrolle abgeschlossener Sessionen (M10): monitor recheck.

ws.parl.ch ist hier nicht erreichbar: Die Schnittstelle ist mit httpx.MockTransport
nachgebildet, in der Struktur echter Antworten. Der Vergleichsstand entsteht mit demselben
Abruf (parl_ws), danach ändert der Test die nachgebildete Schnittstelle wie eine Korrektur der
Parlamentsdienste. Namen in den Testdaten sind Platzhalter und dürfen nie im Bericht stehen.
"""

import copy
import hashlib
import json
import re
import shutil
from datetime import date
from pathlib import Path

import httpx
import pytest

from pipeline import cli, recheck
from pipeline.councils import council
from pipeline.schedule import load_schedule
from pipeline.sources import base, parl_ws

NR, SR = council("NR"), council("SR")
CFG = recheck.settings(load_schedule())
PLACEHOLDER = "Platzhalter"

AUTUMN = {
    "id": 5215,
    "name": "Herbstsession 2026",
    "legislature": 52,
    "start": "2026-09-14",
    "end": "2026-10-02",
}
SUMMER = {**AUTUMN, "id": 5214, "name": "Sommersession 2026", "start": "2026-06-01"}
SUMMER["end"] = "2026-06-19"
WINTER = {**AUTUMN, "id": 5216, "name": "Wintersession 2026", "start": "2026-11-30"}
WINTER["end"] = "2026-12-18"
OLD = {**AUTUMN, "id": 5112, "name": "Wintersession 2021", "legislature": 51}
OLD |= {"start": "2021-11-29", "end": "2021-12-17"}


# --- Einstellungen und Auswahl ----------------------------------------------------------------


def test_settings_from_schedule():
    sched = load_schedule()
    assert CFG.min_days_since_end >= 1
    assert CFG.max_days_since_end is None or CFG.max_days_since_end >= CFG.min_days_since_end
    assert set(CFG.exit_on) <= set(recheck.CATEGORIES)
    assert "metaData.lastUpdate" in CFG.ignored("votes")
    assert "vote" in CFG.ignored("ballots") and "vote" not in CFG.ignored("votes")
    bad = copy.deepcopy(sched)
    bad["recheck"]["min_days_since_end"] = 0
    with pytest.raises(ValueError, match="min_days_since_end"):
        recheck.settings(bad)
    bad = copy.deepcopy(sched)
    bad["recheck"]["exit_on"] = ["votes", "personen"]
    with pytest.raises(ValueError, match="exit_on"):
        recheck.settings(bad)
    bad = copy.deepcopy(sched)
    bad["recheck"]["ignore_fields"] = {"fremd": ["x"]}
    with pytest.raises(ValueError, match="ignore_fields"):
        recheck.settings(bad)
    with pytest.raises(ValueError, match="recheck"):
        recheck.settings({})


def _cfg(**kw) -> recheck.Settings:
    return recheck.Settings(
        **{
            "min_days_since_end": 1,
            "max_days_since_end": None,
            "ignore_fields": {"all": ("metaData.lastUpdate",), "ballots": ("vote",)},
            "exit_on": recheck.CATEGORIES,
            **kw,
        }
    )


def test_select_sessions():
    sessions = [WINTER, OLD, AUTUMN, SUMMER]
    ids = lambda xs: [s["id"] for s in xs]  # noqa: E731
    # Am letzten Sessionstag ist die Wintersession noch nicht abgeschlossen, am Tag danach schon
    assert ids(recheck.select_sessions(sessions, NR, 52, date(2026, 12, 18), _cfg())) == [
        5214,
        5215,
    ]
    assert ids(recheck.select_sessions(sessions, NR, 52, date(2026, 12, 19), _cfg())) == [
        5214,
        5215,
        5216,
    ]
    # Fenster: nur Sessionen, deren Ende höchstens 100 Tage zurückliegt
    cfg = _cfg(max_days_since_end=100)
    assert ids(recheck.select_sessions(sessions, NR, 52, date(2026, 12, 19), cfg)) == [5215, 5216]
    # --sessions ersetzt das Fenster, muss aber abgeschlossen und in der Legislatur sein
    picked = recheck.select_sessions(sessions, NR, 52, date(2026, 12, 19), cfg, [5214])
    assert ids(picked) == [5214]
    with pytest.raises(ValueError, match="5216"):
        recheck.select_sessions(sessions, NR, 52, date(2026, 12, 18), cfg, [5216])
    with pytest.raises(ValueError, match="5112"):
        recheck.select_sessions(sessions, NR, 52, date(2026, 12, 19), cfg, [5112])
    # Ständerat: erst ab der ersten Session mit vollständigen Namenslisten
    assert recheck.select_sessions(sessions, SR, 51, date(2026, 12, 19), _cfg()) == []


def test_diff_paths():
    a = {"id": 1, "subject": "A", "result": {"+": 1, "-": 2}, "metaData": {"lastUpdate": "x"}}
    b = {"id": 1, "subject": "B", "result": {"+": 1, "-": 3}, "metaData": {"lastUpdate": "y"}}
    ignore = ("metaData.lastUpdate",)
    assert recheck.diff_paths(a, a, ignore) == set()
    assert recheck.diff_paths(a, b, ignore) == {"subject", "result.-"}
    assert recheck.diff_paths(a, b) == {"subject", "result.-", "metaData.lastUpdate"}
    # Listen gleicher Länge elementweise, auch mit flüchtigen Feldern tiefer unten
    la = {"drafts": [{"n": 1, "metaData": {"lastUpdate": "x"}}]}
    lb = {"drafts": [{"n": 1, "metaData": {"lastUpdate": "y"}}]}
    assert recheck.diff_paths(la, lb, ignore) == set()
    assert recheck.diff_paths(la, {"drafts": []}, ignore) == {"drafts"}
    assert recheck.diff_paths({"x": 1}, {"x": 1, "y": None}) == {"y"}
    assert recheck.diff_paths(1, 2) == {"."}


# --- Nachgebildete Schnittstelle --------------------------------------------------------------


def _page(content: list) -> dict:
    return {
        "content": content,
        "page": {"size": 1000, "number": 0, "hasNext": False, "totalElements": len(content)},
    }


def _members(n: int) -> list[dict]:
    groups = ["S", "V", "RL", "M-E"]
    return [
        {
            "id": 7000000 + i,  # siebenstellig: kein Teil von Zeitstempeln
            "lastName": PLACEHOLDER,
            "firstName": PLACEHOLDER,
            "parliamentaryGroup": {"code": groups[i % 4], "name": f"Fraktion {groups[i % 4]}"},
            "party": {"shortName": groups[i % 4]},
            "canton": {"abbreviation": "BE"},
        }
        for i in range(n)
    ]


class FakeApi:
    """Zustand der Schnittstelle; Tests ändern ihn wie eine Korrektur der Parlamentsdienste."""

    def __init__(self, c, sessions: list[dict]):
        self.council = c
        self.sessions = sessions
        self.fail: str | None = None
        n = c.seats
        self.votes: dict[int, dict] = {}  # id -> Abstimmung (ohne Sprache)
        self.ballots: dict[int, list[str]] = {}  # id -> Stimmcodes pro Sitz
        self.members = _members(n)
        for k, s in enumerate(s for s in sessions if s["legislature"] == 52):
            for j in range(2):
                vid = 1000 + 10 * k + j
                self.votes[vid] = {
                    "id": vid,
                    "number": j + 1,
                    "subject": "Gesamtabstimmung",
                    "meaningYes": None,
                    "meaningNo": None,
                    "session": None if c.api == "cs" else {"id": s["id"]},
                    "start": f"{s['start']}T10:0{j}:00",
                    "draft": {"number": 1, "title": "Entwurf"},
                    "business": {"id": 700 + k, "number": "26.001", "title": "Geschäft"},
                    "metaData": {"modifiedDate": "2026-10-01", "lastUpdate": "2026-12-11"},
                }
                self.ballots[vid] = ["+"] * (n - 10) + ["-"] * 10
        self.business_title = "Geschäft"

    def result(self, vid: int) -> dict:
        counts = {t: 0 for t in "+-=0EP"}
        for t in self.ballots[vid]:
            counts[t] += 1
        return counts

    def vote(self, vid: int, lang: str) -> dict:
        v = copy.deepcopy(self.votes[vid])
        v["result"] = self.result(vid)
        if lang != "de":
            v["subject"] = f"{v['subject']} ({lang})"
        return v

    def session_votes(self, sid: int) -> list[int]:
        s = next(x for x in self.sessions if x["id"] == sid)
        return sorted(v for v, x in self.votes.items() if parl_ws.in_session(x["start"], s))

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, params = request.url.path, request.url.params
        if self.fail and self.fail in path:
            return httpx.Response(500)
        lang = params.get("lang", "de")
        if path == "/api/v1/sessions":
            q = params.get("q", "")
            if q.startswith("eq(id,"):
                sid = int(q[6:-1])
                return httpx.Response(200, json=_page([s for s in self.sessions if s["id"] == sid]))
            return httpx.Response(200, json=_page(self.sessions))
        if path.endswith("/votes-nc") and path.startswith("/api/v1/sessions/"):
            sid = int(path.split("/")[-2])
            return httpx.Response(
                200, json=_page([self.vote(v, lang) for v in self.session_votes(sid)])
            )
        if path == "/api/v1/votes-cs":
            if params.get("include") == "id,start":
                index = [{"id": v, "start": x["start"]} for v, x in sorted(self.votes.items())]
                return httpx.Response(200, json=_page(index))
            lo, hi = (int(x.split(",")[1].rstrip(")")) for x in params["q"][4:-1].split("),"))
            ids = [v for v in sorted(self.votes) if lo <= v <= hi]
            return httpx.Response(200, json=_page([self.vote(v, lang) for v in ids]))
        if path.endswith("/votings"):
            vid = int(path.split("/")[-2])
            content = [
                {
                    "id": 90000 + 1000 * (vid % 100) + i,
                    "decision": {"token": t, "text": t},
                    "assemblyMember": m,
                    "vote": self.vote(vid, "fr"),
                }
                for i, (t, m) in enumerate(zip(self.ballots[vid], self.members, strict=True))
            ]
            return httpx.Response(200, json=_page(content))
        if path.startswith("/api/v1/businesses/"):
            bid = int(path.split("/")[-1])
            payload = {
                "id": bid,
                "title": self.business_title if lang == "de" else f"{self.business_title} {lang}",
                "currentStatus": {"key": "1"},
                "metaData": {"lastUpdate": "2026-12-11"},
            }
            return httpx.Response(200, json=payload)
        if path == "/api/v1/topics":
            return httpx.Response(200, json=_page([{"key": "10", "name": f"Sachbereich {lang}"}]))
        return httpx.Response(404)

    def client(self, timeout: float = 120) -> httpx.Client:
        return httpx.Client(
            base_url="https://api.test", transport=httpx.MockTransport(self.handler)
        )


@pytest.fixture
def env(tmp_path, monkeypatch):
    """data/raw, Vergleichsstand und Ausgabe in tmp_path; Stand vom 15.1.2027."""
    raw = tmp_path / "data" / "raw"
    monkeypatch.setattr(parl_ws, "RAW", raw)
    monkeypatch.setattr(base, "RAW", raw)
    monkeypatch.setattr(cli, "RAW", raw)
    monkeypatch.setattr(recheck, "today", lambda: date(2027, 1, 15))
    return tmp_path


def _baseline(api: FakeApi, root: Path) -> Path:
    """Vergleichsstand wie aus rohdaten.tar.gz: <root>/parl_ws/<rat>/session_<id>/<stamp>."""
    with api.client() as c:
        for s in api.sessions:
            if s["legislature"] == 52:
                parl_ws.fetch_snapshot_into(c, api.council, s, root)
    return root / parl_ws.SOURCE


def _digest(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(folder)).encode() + p.read_bytes())
    return h.hexdigest()


def _run(monkeypatch, api: FakeApi, env: Path, baseline: Path, *extra: str) -> tuple[int, dict]:
    monkeypatch.setattr(parl_ws, "client", api.client)
    report = env / "bericht.json"
    argv = ["monitor", "recheck", "--council", api.council.slug, "--legislature", "52"]
    argv += ["--baseline", str(baseline), "--out", str(env / "recheck"), "--report", str(report)]
    monkeypatch.setattr("sys.argv", argv + list(extra))
    with pytest.raises(SystemExit) as e:
        cli.main()
    return e.value.code, json.loads(report.read_text(encoding="utf-8"))


@pytest.mark.parametrize("c", [NR, SR], ids=["nr", "sr"])
def test_recheck_without_differences(c, env, monkeypatch, capsys):
    api = FakeApi(c, [SUMMER, AUTUMN, OLD])
    baseline = _baseline(api, env / "release")
    before = _digest(baseline)
    code, report = _run(monkeypatch, api, env, baseline, "--summary", str(env / "summary.md"))
    out = capsys.readouterr().out
    assert code == 0 and report["differences"] is False and report["errors"] == 0
    assert [s["id"] for s in report["sessions"]] == [5214, 5215]
    assert all(s["validation"] == "ok" and s["baselineAfterEnd"] for s in report["sessions"])
    assert out.strip().splitlines()[-1] == "differences=false"
    assert "keine Unterschiede (2 Abstimmungen)" in out
    # Nichts in data/raw, Vergleichsstand unverändert, neue Rohdaten im eigenen Ordner
    assert not (env / "data" / "raw").exists()
    assert _digest(baseline) == before
    assert len(list((env / "recheck" / "parl_ws" / c.slug).glob("session_*/*"))) == 2
    assert "Keine Unterschiede." in (env / "summary.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("c", [NR, SR], ids=["nr", "sr"])
def test_recheck_reports_correction(c, env, monkeypatch, capsys):
    api = FakeApi(c, [SUMMER, AUTUMN, OLD])
    baseline = _baseline(api, env / "release")
    # Korrektur der Parlamentsdienste in der Herbstsession: zwei Einzelstimmen (Resultat
    # folgt), Gegenstand auf Französisch und Geschäftstitel; flüchtiges Feld ändert sich überall.
    vid = 1010
    api.ballots[vid][0] = "-"
    api.ballots[vid][1] = "="
    api.votes[vid]["subject"] = "Gesamtabstimmung"  # de bleibt
    for v in api.votes.values():
        v["metaData"]["lastUpdate"] = "2027-01-15"
    original = api.vote

    def vote(v, lang):
        out = original(v, lang)
        if v == vid and lang == "fr":
            out["subject"] = "Vote sur l'ensemble (corr.)"
        return out

    api.vote = vote
    api.business_title = "Geschäft (berichtigt)"
    summary = env / "summary.md"
    code, report = _run(monkeypatch, api, env, baseline, "--summary", str(summary))
    out = capsys.readouterr().out
    assert code == 1 and report["differences"] is True
    summer, autumn = report["sessions"]
    assert autumn["totals"] == {
        "votes": 1,
        "ballots": 2,
        "businesses": 1,
        "session": 0,
        "topics": 0,
    }
    (changed,) = autumn["votes"]["changed"]
    assert changed["id"] == vid
    assert changed["fields"] == {"result.+": ["de", "fr", "it"], "result.-": ["de", "fr", "it"]} | {
        "result.=": ["de", "fr", "it"],
        "subject": ["fr"],
    }
    assert changed["ballots"] == {
        "changed": 2,
        "added": 0,
        "removed": 0,
        "fields": ["decision.text", "decision.token"],
        "decisions": {"+>-": 1, "+>=": 1},
    }
    assert autumn["businesses"]["changed"] == [{"id": 701, "fields": {"title": ["de", "fr", "it"]}}]
    assert summer["totals"]["businesses"] == 1 and summer["totals"]["votes"] == 0
    assert out.strip().splitlines()[-1] == "differences=true"
    assert "2 Einzelstimmen anders in 1 Abstimmungen" in out
    # Keine Namen und keine Kennungen von Ratsmitgliedern in Bericht, Log und Zusammenfassung
    text = json.dumps(report) + out + summary.read_text(encoding="utf-8")
    assert PLACEHOLDER not in text
    ids = {str(m["id"]) for m in api.members}
    assert not ids & set(re.findall(r"(?<!\d)\d{7}(?!\d)", text))
    # Die neuen Rohdaten bestehen die Prüfung des Abrufs (Resultat folgt den Einzelstimmen)
    assert autumn["validation"] == "ok"


def test_recheck_added_and_removed_votes(env, monkeypatch):
    api = FakeApi(NR, [SUMMER, AUTUMN])
    baseline = _baseline(api, env / "release")
    new = copy.deepcopy(api.votes[1010]) | {"id": 1019, "start": "2026-09-15T09:00:00"}
    api.votes[1019] = new
    api.ballots[1019] = list(api.ballots[1010])
    del api.votes[1011]
    code, report = _run(monkeypatch, api, env, baseline, "--sessions", "5215")
    assert code == 1
    (autumn,) = report["sessions"]
    assert autumn["votes"]["added"] == [1019] and autumn["votes"]["removed"] == [1011]
    assert autumn["totals"]["votes"] == 2


def test_recheck_missing_baseline_session(env, monkeypatch):
    api = FakeApi(NR, [SUMMER, AUTUMN])
    baseline = _baseline(api, env / "release")
    shutil.rmtree(baseline / "nr" / "session_5214")
    code, report = _run(monkeypatch, api, env, baseline)
    summer = report["sessions"][0]
    assert code == 1 and summer["baseline"] is None
    assert summer["votes"]["added"] == [1000, 1001]


def test_recheck_exit_on_only_votes(env, monkeypatch):
    """Arten ausserhalb von exit_on stehen im Bericht, ergeben aber Exit 0."""
    api = FakeApi(NR, [SUMMER, AUTUMN])
    baseline = _baseline(api, env / "release")
    api.business_title = "Geschäft (neuer Stand)"
    monkeypatch.setattr(recheck, "settings", lambda s: _cfg(exit_on=("votes", "ballots")))
    code, report = _run(monkeypatch, api, env, baseline)
    assert code == 0 and report["totals"]["businesses"] == 2 and not report["differences"]


def test_recheck_fetch_error(env, monkeypatch, capsys):
    api = FakeApi(NR, [SUMMER, AUTUMN])
    baseline = _baseline(api, env / "release")
    api.fail = "/votings"
    code, report = _run(monkeypatch, api, env, baseline)
    assert code == 2 and report["errors"] == 2
    assert all("HTTPStatusError" in s["error"] for s in report["sessions"])
    assert "Fehler" in capsys.readouterr().out


def test_recheck_without_key(env, monkeypatch):
    api = FakeApi(NR, [SUMMER])
    baseline = _baseline(api, env / "release")
    monkeypatch.delenv("PARL_API_KEY", raising=False)
    report = env / "bericht.json"
    argv = ["monitor", "recheck", "--council", "nr", "--legislature", "52"]
    argv += ["--baseline", str(baseline), "--out", str(env / "recheck"), "--report", str(report)]
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit) as e:
        cli.main()
    data = json.loads(report.read_text(encoding="utf-8"))
    assert e.value.code == 2 and "PARL_API_KEY" in data["error"] and data["sessions"] == []


def test_recheck_refuses_raw_as_out(env, monkeypatch):
    api = FakeApi(NR, [SUMMER])
    baseline = _baseline(api, env / "release")
    monkeypatch.setattr(parl_ws, "client", api.client)
    argv = ["monitor", "recheck", "--council", "nr", "--legislature", "52", "--baseline"]
    argv += [str(baseline), "--report", str(env / "b.json")]
    for out in (env / "data" / "raw", env / "release"):
        monkeypatch.setattr("sys.argv", [*argv, "--out", str(out)])
        with pytest.raises(SystemExit, match="überschneidet"):
            cli.main()
    with pytest.raises(RuntimeError, match="data/raw"):
        parl_ws.fetch_snapshot_into(None, NR, SUMMER, env / "data" / "raw")
    with pytest.raises(RuntimeError, match="data/raw"):
        parl_ws.fetch_snapshot_into(None, NR, SUMMER, env / "data" / "raw" / "x")


def test_recheck_rejects_open_session(env, monkeypatch):
    api = FakeApi(NR, [AUTUMN, {**WINTER, "end": "2027-01-20"}])
    baseline = _baseline(api, env / "release")
    monkeypatch.setattr(parl_ws, "client", api.client)
    argv = ["monitor", "recheck", "--council", "nr", "--legislature", "52", "--baseline"]
    argv += [str(baseline), "--out", str(env / "recheck"), "--report", str(env / "b.json")]
    monkeypatch.setattr("sys.argv", [*argv, "--sessions", "5216"])
    with pytest.raises(SystemExit, match="5216"):
        cli.main()
