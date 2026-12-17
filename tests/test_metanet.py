"""Statusseite von Metanet (M17, deploy/metanet.py): Abruf, Deutung, Bereinigung, Verschieben,
Einordnung, Hinweis auf Wartungen in festen Terminen.

Testdaten erfunden in plausibler Form von hund.io (Objekte wie die REST-API: _id, name, state
1/0/-1, Gruppen mit Kennungen der Komponenten, Meldungen mit began_at/ended_at bzw.
starts_at/ends_at, scheduled, components). Namen und Adressen sind erfunden (example.*).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from deploy import metanet as mn
from deploy import stoerung as st

ROOT = Path(__file__).resolve().parent.parent
CFG = st.load_config()
S = mn.settings(CFG)
NOW = datetime(2026, 12, 15, 19, 30, tzinfo=UTC)  # 20:30 in Zürich
SERVER = "testserver.example.net"
URL = "https://status.example.org"


def ts(dt: datetime) -> int:
    return int(dt.timestamp())


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def init_event(now: datetime = NOW) -> dict:
    """Ganzer Stand wie im ersten Ereignis (init_event), Zeiten als Unix-Sekunden und ISO."""
    return {
        "status_page": {"name": "Status", "state": 1},
        "groups": {
            "data": [
                {"_id": "g1", "name": "Webhosting", "components": ["c1", "c2"]},
                {"_id": "g2", "name": "Netzwerk", "components": ["c3", "c4"]},
                {"_id": "g3", "name": "DNS-Cloud", "components": [{"_id": "c5"}]},
            ]
        },
        "components": {
            "data": [
                {"_id": "c1", "name": SERVER, "state": 1, "group": "g1"},
                {"_id": "c2", "name": "andererserver.example.net", "state": -1, "group": "g1"},
                {"_id": "c3", "name": "Backbone Zürich", "state": 1, "group": "g2"},
                {"_id": "c4", "name": "Upstream", "state": 0, "group": "g2"},
                {"_id": "c5", "name": "Nameserver", "state": "operational"},
            ]
        },
        "issues": {
            "ongoing": [
                {
                    "_id": "i1",
                    "title": f"Kurzfristige Wartungsarbeiten auf {SERVER} und weiteren",
                    "scheduled": True,
                    "starts_at": iso(now - timedelta(minutes=30)),
                    "ends_at": iso(now + timedelta(hours=2)),
                    "components": ["c1", "c2"],
                },
                {
                    "_id": "i6",
                    "title": "Bekanntes Problem mit alten Mailclients",
                    "standing": True,
                    "began_at": ts(now - timedelta(days=90)),
                    "components": ["c1"],
                },
            ],
            "upcoming": [
                {
                    "_id": "i2",
                    "title": "Wartung Netzwerk Zürich, siehe https://example.org/x",
                    "scheduled": True,
                    "starts_at": ts(now + timedelta(days=3)),
                    "ends_at": ts(now + timedelta(days=3, hours=4)),
                    "components": [{"_id": "c3", "name": "Backbone Zürich"}],
                },
                {
                    "_id": "i3",
                    "title": "Wartung nur anderer Server",
                    "scheduled": True,
                    "starts_at": ts(now + timedelta(days=1)),
                    "ends_at": ts(now + timedelta(days=1, hours=2)),
                    "components": ["c2"],
                },
                {
                    "_id": "i7",
                    "title": "Wartung in drei Wochen",
                    "scheduled": True,
                    "starts_at": ts(now + timedelta(days=21)),
                    "ends_at": ts(now + timedelta(days=21, hours=2)),
                    "components": ["c1"],
                },
            ],
            "recent": [
                {
                    "_id": "i4",
                    "title": "Störung DNS-Auflösung, Kontakt support@example.org",
                    "began_at": ts(now - timedelta(days=2)),
                    "ended_at": ts(now - timedelta(days=2) + timedelta(hours=1)),
                    "resolved": True,
                    "components": ["c5"],
                },
                {
                    "_id": "i5",
                    "title": "Abgesagt",
                    "cancelled": True,
                    "began_at": ts(now - timedelta(days=1)),
                    "components": ["c1"],
                },
            ],
        },
    }


def sse(payload: dict) -> bytes:
    data = json.dumps(payload, indent=1).splitlines()
    return (
        b": verbunden\n\nevent: ping\ndata: {}\n\nevent: init_event\n"
        + b"".join(b"data: " + line.encode() + b"\n" for line in data)
        + b"\n"
    )


def read_text(text: str, now: datetime = NOW, server: str = SERVER, s=S) -> dict:
    return mn.read(URL, server, s, now, fetcher=lambda url, timeout: text)


# --- Ereignisstrom ---------------------------------------------------------------------------


def test_read_events_takes_init_event_after_comment_and_ping():
    text = mn.read_events(iter(sse({"a": 1}).splitlines(keepends=True)), time.monotonic() + 5)
    assert json.loads(text) == {"a": 1}


def test_read_events_accepts_plain_json_and_stops_at_deadline():
    lines = [b'{"components":\n', b"[]}\n"]
    assert json.loads(mn.read_events(iter(lines), time.monotonic() + 5)) == {"components": []}
    ticks = iter([0, 0, 100])
    assert (
        mn.read_events(iter(sse({"a": 1}).splitlines(True)), 50, clock=lambda: next(ticks)) is None
    )


def test_read_events_ignores_other_events_and_non_objects():
    stream = b'event: status_update\ndata: {"x":1}\n\ndata: [1,2]\n\n'
    assert mn.read_events(iter(stream.splitlines(True)), time.monotonic() + 5) is None


def test_stream_url_only_https_and_keeps_component_stream():
    assert mn.stream_url(URL) == URL + "/live/v2/status_page"
    assert mn.stream_url(URL + "/") == URL + "/live/v2/status_page"
    assert mn.stream_url(URL + "/live/v2/component/c1") == URL + "/live/v2/component/c1"
    with pytest.raises(mn.FetchError):
        mn.stream_url("http://status.example.org")


# --- Deutung ---------------------------------------------------------------------------------


def test_plausible_hund_form():
    out = read_text(json.dumps(init_event()))
    assert out["readable"] is True and out["problem"] is None and out["mode"] == "verschieben"
    # Server ok, Netzwerk: schlechtester Zustand der Gruppe, DNS über die Gruppe
    assert (out["server"], out["network"], out["dns"]) == ("ok", "eingeschraenkt", "ok")
    titles = [m["title"] for m in out["maintenance"]]
    # laufend zuerst, nur unsere Rollen, nur 14 Tage voraus, abgesagt und fremde fehlen
    assert titles == [
        "Kurzfristige Wartungsarbeiten auf unser Server und weiteren",
        "Wartung Netzwerk Zürich, siehe",
    ]
    assert out["maintenance"][0]["phase"] == "laufend"
    assert out["maintenance"][0]["affects"] == ["server"]
    assert out["maintenance"][1]["affects"] == ["network"]
    assert out["maintenance"][1]["start"] == iso(NOW + timedelta(days=3))
    msgs = out["messages"]
    assert len(msgs) <= S.messages
    assert [m["phase"] for m in msgs][0] == "laufend"
    assert any(
        m["title"] == "Störung DNS-Auflösung, Kontakt" and m["affects"] == ["dns"] for m in msgs
    )
    assert out["pause"] == {
        "kind": "wartung",
        "until": iso(NOW + timedelta(hours=2)),
        "affects": ["server"],
        "since": iso(NOW - timedelta(minutes=30)),
    }


def test_unknown_form_is_not_readable():
    for text in (
        "kein json",
        "[1, 2]",
        "{}",
        json.dumps({"components": [{"name": "x"}]}),
        json.dumps({"page": {"items": [1]}}),
    ):
        out = read_text(text)
        assert out["readable"] is False and out["problem"] == "nicht_lesbar", text
        assert out["pause"] is None and out["maintenance"] == []


def test_server_missing_is_reported_without_name():
    out = read_text(json.dumps(init_event()), server="fehlt.example.net")
    assert out["readable"] is False and out["problem"] == "komponente_fehlt"
    assert "fehlt.example" not in json.dumps(out)


def test_server_matches_short_name():
    data = init_event()
    data["components"]["data"][0]["name"] = "Testserver"
    assert read_text(json.dumps(data))["server"] == "ok"


def test_not_configured_and_unreachable():
    assert mn.read("", SERVER, S, NOW)["problem"] == "nicht_eingerichtet"
    assert mn.read(URL, "", S, NOW)["problem"] == "nicht_eingerichtet"

    def boom(url, timeout):
        raise mn.FetchError("HTTP 403")

    out = mn.read(URL, SERVER, S, NOW, fetcher=boom)
    assert out["readable"] is False and out["problem"] == "nicht_erreichbar"


def test_state_words_and_numbers():
    assert [mn.state_of(x) for x in (1, 0, -1, 7, None, True)] == [
        "ok",
        "eingeschraenkt",
        "ausfall",
        "unbekannt",
        "unbekannt",
        "unbekannt",
    ]
    assert mn.state_of("Under Maintenance") == "wartung"
    assert mn.state_of({"state": "major_outage"}) == "ausfall"


def test_times_seconds_milliseconds_iso():
    t = datetime(2026, 12, 15, 19, 0, tzinfo=UTC)
    assert mn._when(ts(t)) == mn._when(ts(t) * 1000) == mn._when("2026-12-15T20:00:00+01:00") == t
    assert mn._when("gestern") is None and mn._when(12) is None


def test_old_or_standing_incident_does_not_pause():
    data = init_event()
    data["issues"]["ongoing"] = [
        {"title": "Alte Störung", "began_at": ts(NOW - timedelta(hours=13)), "components": ["c1"]},
        {
            "title": "Vorbei",
            "began_at": ts(NOW - timedelta(hours=3)),
            "ended_at": ts(NOW - timedelta(hours=1)),
            "components": ["c1"],
        },
        {"title": "Ohne Zeit", "components": ["c3"]},
    ]
    out = read_text(json.dumps(data))
    # «Ohne Zeit» unter ongoing gilt als laufend: Störung am Netzwerk ohne Ende und ohne Beginn
    assert out["pause"] == {
        "kind": "stoerung",
        "until": None,
        "affects": ["network"],
        "since": None,
    }
    data["issues"]["ongoing"].pop()
    assert read_text(json.dumps(data))["pause"] is None


def test_component_in_maintenance_pauses_without_issue():
    data = init_event()
    data["issues"] = {}
    data["components"]["data"][0]["state"] = "maintenance"
    out = read_text(json.dumps(data))
    assert out["pause"] == {"kind": "wartung", "until": None, "affects": ["server"], "since": None}
    data["components"]["data"][0]["state"] = 0  # eingeschränkt allein hält nichts auf
    assert read_text(json.dumps(data))["pause"] is None


# --- Namen und Masken --------------------------------------------------------------------------


def test_clean_title_removes_names_hosts_addresses():
    raw = (
        f"Wartung TESTSERVER, {SERVER}, status.example.org, mx1.example.com: "
        "https://example.org/a?b <b>fett</b> admin@example.org\n" + "x" * 300
    )
    out = mn.clean_title(raw, URL, SERVER, 120)
    assert "testserver" not in out.lower() and "example" not in out and "@" not in out
    assert "<" not in out and "\n" not in out
    assert out.startswith("Wartung unser Server, unser Server, Statusseite, Server:")
    assert len(out) == 120 and out.endswith("…")


def test_summary_never_contains_secrets():
    data = init_event()
    data["issues"]["recent"][0]["title"] = f"Ausfall testserver ({URL}/incident/1)"
    out = json.dumps(read_text(json.dumps(data)))
    for secret in (SERVER, "testserver", "status.example.org", "c1", "g1", "Backbone"):
        assert secret.lower() not in out.lower(), secret


def test_mask_lines_cover_values_host_and_label():
    lines = mn.mask_lines(URL + "/", SERVER)
    masked = {x.removeprefix("::add-mask::") for x in lines}
    assert {SERVER, "testserver", "status.example.org", URL}.issubset(masked)
    assert "status" not in masked  # zu allgemein, wäre im ganzen Log maskiert
    assert mn.mask_lines("", "") == []
    assert mn.mask_lines("", "a\nzweite-zeile") == ["::add-mask::zweite-zeile"]


# --- Abruf mit Zeitlimit -------------------------------------------------------------------------


class Stream(BaseHTTPRequestHandler):
    body = b""
    hang = False
    paths: list[str] = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        Stream.paths.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(Stream.body)
        self.wfile.flush()
        if Stream.hang:
            time.sleep(3)


@pytest.fixture
def stream():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Stream.body, Stream.hang, Stream.paths = b"", False, []
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _plain_http(base):
    """fetch verlangt https; für den Test nur das Schema umgehen."""
    import urllib.request

    def opener(request, timeout):
        request.full_url = request.full_url.replace("https://status.example.org", base)
        return urllib.request.urlopen(request, timeout=timeout)

    return opener


def test_fetch_reads_stream_and_keeps_connection_short(stream):
    Stream.body, Stream.hang = sse(init_event()), True  # Strom bleibt offen
    started = time.monotonic()
    text = mn.fetch(URL, 2, opener=_plain_http(stream))
    assert time.monotonic() - started < 2
    assert Stream.paths == ["/live/v2/status_page"]
    assert json.loads(text)["components"]["data"][0]["name"] == SERVER


def test_fetch_timeout_without_state(stream):
    Stream.body, Stream.hang = b": nur ein Kommentar\n", True
    started = time.monotonic()
    with pytest.raises(mn.FetchError) as error:
        mn.fetch(URL, 0.5, opener=_plain_http(stream))
    assert time.monotonic() - started < 2.5
    assert "127.0.0.1" not in str(error.value) and "example" not in str(error.value)


def test_timeout_setting_at_most_ten_seconds():
    assert 0 < S.timeout <= 10
    bad = json.loads(json.dumps(CFG))
    bad["metanet"]["timeout_seconds"] = 30
    with pytest.raises(ValueError, match="höchstens 10"):
        mn.validate(bad, "x")


# --- Verschieben und Einordnen -------------------------------------------------------------------


def _status(pause, fetched=NOW, readable=True):
    return {
        "schema": 1,
        "fetchedAt": iso(fetched),
        "readable": readable,
        "pause": pause,
        "maintenance": [],
        "messages": [],
    }


def test_gate_waits_until_near_end_plus_buffer():
    until = NOW + timedelta(hours=2)
    befund, lines = mn.gate(
        _status({"kind": "wartung", "until": iso(until)}), S, "website-upload", 1, NOW
    )
    assert befund["state"] == "pause" and befund["reason"] == "metanet"
    assert befund["wait_until"] == iso(until + timedelta(minutes=S.after_end_minutes))
    assert befund["label"] == "Wartung bei Metanet bis 15.12. 22:30"
    assert lines[0].startswith("::warning title=Metanet::Wartung bei Metanet bis 15.12. 22:30")


def test_gate_far_end_no_end_second_attempt_and_display_only():
    far = _status({"kind": "wartung", "until": iso(NOW + timedelta(hours=10))})
    befund, _ = mn.gate(far, S, "ueberwachung", 1, NOW)
    assert befund["wait_until"] == "" and "nächste feste Termin" in befund["no_retry"]
    open_end = _status({"kind": "stoerung", "until": None})
    befund, _ = mn.gate(open_end, S, "ueberwachung", 1, NOW)
    assert befund["wait_until"] == iso(NOW + timedelta(minutes=S.retry_minutes))
    assert befund["label"] == "Störung bei Metanet"
    timed = _status({"kind": "stoerung", "until": None, "since": iso(NOW - timedelta(hours=1))})
    befund, _ = mn.gate(timed, S, "ueberwachung", 2, NOW)
    assert befund["wait_until"] == "" and "zweite Versuch" in befund["no_retry"]
    assert befund["since"] == iso(NOW - timedelta(hours=1))
    assert mn.gate(open_end, replace(S, mode="anzeigen"), "ueberwachung", 1, NOW) == (None, [])
    assert mn.gate(_status(None), S, "ueberwachung", 1, NOW) == (None, [])
    assert mn.gate(_status(open_end["pause"], readable=False), S, "x", 1, NOW) == (None, [])


def test_klasse_hosting_during_metanet_incident_is_metanet():
    until = NOW + timedelta(hours=1)
    pause = {"kind": "stoerung", "until": iso(until), "affects": ["server"]}
    befund, lines, code = st.klasse(
        CFG,
        "website-upload",
        "upload",
        1,
        "Connection timed out",
        None,
        [],
        {},
        metanet=pause,
        now=NOW,
    )
    assert (befund["reason"], befund["state"], code) == ("metanet", "retry", 0)
    assert befund["label"] == "Störung gemeldet"
    assert befund["wait_until"] == iso(until + timedelta(minutes=S.after_end_minutes))
    assert "nach dem gemeldeten Ende" in lines[0]
    # zweiter Versuch: rot, Grund bleibt Metanet
    befund, _, code = st.klasse(
        CFG,
        "website-upload",
        "upload",
        2,
        "Connection timed out",
        None,
        [],
        {},
        metanet=pause,
        now=NOW,
    )
    assert (befund["reason"], befund["state"], code) == ("metanet", "fail", 1)


def test_klasse_keeps_data_errors_and_other_areas():
    pause = {"kind": "wartung", "until": None, "affects": ["network"]}
    befund, _, code = st.klasse(
        CFG,
        "ueberwachung",
        "ueberwachung-browser",
        1,
        "::error title=Anzeige::CSP blockiert x",
        None,
        [],
        {},
        metanet=pause,
        now=NOW,
    )
    assert (befund["reason"], code) == ("anzeige", 1)
    befund, _, _ = st.klasse(CFG, "website-upload", "github", 1, "", None, [], {}, metanet=pause)
    assert befund["reason"] == "github"
    befund, _, _ = st.klasse(CFG, "website-upload", "upload", 1, "Timeout", None, [], {})
    assert befund["reason"] == "hosting" and "wait_until" not in befund


def test_active_now_only_from_fresh_readable_file():
    pause = {"kind": "wartung", "until": None, "affects": ["server"]}
    assert mn.active_now(_status(pause), S, NOW) == pause
    assert mn.active_now(_status(pause, NOW - timedelta(hours=2)), S, NOW) is None
    assert mn.active_now(_status(pause, readable=False), S, NOW) is None
    assert mn.active_now(None, S, NOW) is None


# --- Störungen: pause und hint ------------------------------------------------------------------


class Api:
    def __init__(self):
        self.issues, self.comments, self.dispatches, self.updates = {}, [], [], []
        self.next = 10

    def open_issues(self, label):
        return [dict(i) for i in self.issues.values() if i["state"] == "open"]

    def ensure_label(self, *a):
        pass

    def create_issue(self, title, body, labels):
        self.next += 1
        self.issues[self.next] = {
            "number": self.next,
            "title": title,
            "body": body,
            "state": "open",
        }
        return self.next

    def comment(self, number, body):
        self.comments.append((number, body))

    def update_issue(self, number, **fields):
        self.updates.append(number)
        self.issues[number].update(fields)

    def dispatch(self, workflow, ref, inputs):
        self.dispatches.append((workflow, inputs))


def _run(attempt=1, workflow="deploy.yml", now=NOW):
    return st.Run(workflow, 77, "https://github.com/o/r/actions/runs/77", attempt, now)


def _observe(befunde, workflow="deploy.yml", jobs=()):
    folder_items = st.read_befunde(None, CFG)
    assert folder_items == []
    return st.observe(CFG, workflow, list(jobs), befunde)


def _befunde(tmp_path, *items):
    for n, item in enumerate(items):
        st.write_befund(tmp_path, f"b{n}", item)
    return st.read_befunde(tmp_path, CFG)


def test_pause_plans_retry_until_end_and_touches_no_issue(tmp_path):
    befund, _ = mn.gate(
        _status({"kind": "wartung", "until": iso(NOW + timedelta(hours=1))}),
        S,
        "website-upload",
        1,
        NOW,
    )
    green = [{"name": "upload", "status": "completed", "conclusion": "success", "steps": []}]
    (obs,) = _observe(_befunde(tmp_path, befund), jobs=green)
    assert obs.state == "pause" and obs.wait_until == befund["wait_until"]
    api = Api()
    api.issues[5] = {
        "number": 5,
        "state": "open",
        "title": "Störung: Website, Upload",
        "body": '<!-- stoerung {"key": "website-upload:B", "count": 1} -->',
    }
    lines = st.schedule_retries(CFG, api, [obs], _run(), {"releases": "", "force": False})
    ((wf, inputs),) = api.dispatches
    assert wf == "nachversuch.yml" and inputs["workflow"] == "deploy.yml"
    assert inputs["warten_bis"] == befund["wait_until"]
    assert json.loads(inputs["eingaben"]) == {"force": "true", "upload": "true", "releases": ""}
    assert "nach 15.12.2026 21:45" in lines[0]
    lines = st.report(CFG, api, [obs], _run())
    assert api.issues[5]["state"] == "open" and api.comments == [] and api.updates == []
    assert "verschoben" in lines[0]


def test_pause_without_wait_or_in_second_attempt_plans_nothing(tmp_path):
    far = _status({"kind": "wartung", "until": iso(NOW + timedelta(hours=9))})
    befund, _ = mn.gate(far, S, "ueberwachung", 1, NOW)
    (obs,) = _observe(_befunde(tmp_path, befund), workflow="zeitplan.yml")
    api = Api()
    st.schedule_retries(CFG, api, [obs], _run(workflow="zeitplan.yml"), None)
    assert api.dispatches == []
    assert "nächste feste Termin" in st.report(CFG, api, [obs], _run())[0]
    near = _status(
        {
            "kind": "wartung",
            "until": iso(NOW + timedelta(hours=1)),
            "since": iso(NOW - timedelta(hours=1)),
        }
    )
    befund, _ = mn.gate(near, S, "ueberwachung", 2, NOW)
    (obs,) = _observe(_befunde(tmp_path / "2", befund), workflow="nachversuch.yml")
    st.schedule_retries(CFG, api, [obs], _run(2, "nachversuch.yml"), None)
    assert api.dispatches == []


def test_red_job_beats_pause(tmp_path):
    befund, _ = mn.gate(_status({"kind": "stoerung", "until": None}), S, "website-upload", 1, NOW)
    red = [{"name": "upload", "status": "completed", "conclusion": "failure", "steps": []}]
    (obs,) = _observe(_befunde(tmp_path, befund), jobs=red)
    assert obs.state == "fail"


def test_hint_opens_once_without_comments_and_closes(tmp_path):
    hint = {
        "scope": "metanet-termin",
        "state": "hint",
        "reason": "metanet_termin",
        "label": "am 15.12., 20:00–23:00 Uhr",
        "details": ["15.12., 20:30 Uhr (Nationalrat)"],
        "retry_inputs": {},
    }
    api = Api()
    (obs,) = _observe(_befunde(tmp_path, hint), workflow="zeitplan.yml")
    assert obs.state == "hint" and obs.klass(CFG) == "C"
    st.report(CFG, api, [obs], _run(workflow="zeitplan.yml"))
    ((number, issue),) = api.issues.items()
    assert issue["title"] == "Hinweis: Wartung bei Metanet am 15.12., 20:00–23:00 Uhr"
    assert "**Was:** Betroffene feste Termine: 15.12., 20:30 Uhr (Nationalrat)." in issue["body"]
    assert "Einzelheiten" not in issue["body"]
    assert "Klasse C (Hinweis, kein Fehler)" in issue["body"] and "Fehlläufe" not in issue["body"]
    assert '"key": "metanet-termin:C"' in issue["body"]
    # derselbe Hinweis: nichts; ein weiterer Termin: Text nachgeführt, nie ein Kommentar
    st.report(CFG, api, [obs], _run(workflow="zeitplan.yml", now=NOW + timedelta(hours=7)))
    hint["details"].append("16.12., 07:00 Uhr (Nationalrat)")
    hint["label"] = "vom 15.12., 20:00 bis 16.12., 08:00 Uhr"
    (obs,) = _observe(_befunde(tmp_path / "2", hint), workflow="zeitplan.yml")
    st.report(CFG, api, [obs], _run(workflow="zeitplan.yml", now=NOW + timedelta(hours=8)))
    assert len(api.issues) == 1 and api.comments == [] and api.updates == [number]
    assert "16.12., 07:00" in api.issues[number]["body"]
    assert api.issues[number]["title"].endswith("vom 15.12., 20:00 bis 16.12., 08:00 Uhr")
    ok = {**hint, "state": "ok", "details": []}
    (obs,) = _observe(_befunde(tmp_path / "3", ok), workflow="zeitplan.yml")
    st.report(CFG, api, [obs], _run(workflow="zeitplan.yml"))
    assert api.issues[number]["state"] == "closed"
    assert api.comments[0][1].startswith("Erledigt:")


def test_nachversuch_waits_until_with_cap():
    slept = []
    api = Api()
    code, msg = st.nachversuch(
        CFG,
        api,
        "deploy.yml",
        "{}",
        False,
        sleep=slept.append,
        until=iso(NOW + timedelta(hours=1)),
        now=NOW,
    )
    assert code == 0 and slept == [3600] and api.dispatches[0][1]["attempt"] == "2"
    st.nachversuch(
        CFG,
        api,
        "deploy.yml",
        "{}",
        False,
        sleep=slept.append,
        until=iso(NOW + timedelta(hours=9)),
        now=NOW,
    )
    assert slept[-1] == S.max_wait_hours * 3600
    st.nachversuch(
        CFG,
        api,
        "deploy.yml",
        "{}",
        False,
        sleep=slept.append,
        until=iso(NOW - timedelta(hours=1)),
        now=NOW,
    )
    assert slept[-1] == 60
    st.nachversuch(CFG, api, "deploy.yml", "{}", False, sleep=slept.append, now=NOW)
    assert slept[-1] == CFG["retry_minutes"] * 60
    code, msg = st.nachversuch(
        CFG, api, "deploy.yml", "{}", False, sleep=slept.append, until="morgen", now=NOW
    )
    assert code == 1 and "warten_bis" in msg


# --- Hinweis: Wartung in einem festen Termin --------------------------------------------------


ABRUF = {
    "sessionTimes": ["07:00", "13:30", "20:30"],
    "sessions": [
        {"council": "nr", "id": "5216", "start": "2026-11-30", "end": "2026-12-18"},
        {"council": "sr", "id": "5216", "start": "2026-11-30", "end": "2026-12-17"},
    ],
}


def _maint(start, end, affects=("server",)):
    return {
        "schema": 1,
        "fetchedAt": iso(NOW),
        "readable": True,
        "pause": None,
        "messages": [],
        "maintenance": [
            {
                "kind": "wartung",
                "title": "W",
                "start": iso(start),
                "end": iso(end),
                "phase": "angekuendigt",
                "affects": list(affects),
            }
        ],
    }


def test_termine_hits_fixed_slot_of_running_session():
    now = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)
    # 16.12. 19:00 bis 17.12. 05:00 UTC = 20:00 bis 06:00 Zürich: trifft 16.12. 20:30
    befund = mn.termine(
        _maint(datetime(2026, 12, 16, 19, 0, tzinfo=UTC), datetime(2026, 12, 17, 5, 0, tzinfo=UTC)),
        ABRUF,
        S,
        now,
    )
    assert befund["state"] == "hint" and befund["scope"] == "metanet-termin"
    assert befund["details"] == ["16.12., 20:30 Uhr (Nationalrat, Ständerat)"]
    assert befund["label"] == "vom 16.12., 20:00 bis 17.12., 06:00 Uhr"
    # Wartung kurz nach dem Termin trifft ihn noch (slot_minutes: Lauf und Upload brauchen Zeit)
    befund = mn.termine(
        _maint(
            datetime(2026, 12, 16, 12, 45, tzinfo=UTC), datetime(2026, 12, 16, 13, 0, tzinfo=UTC)
        ),
        ABRUF,
        S,
        now,
    )
    assert befund["details"] == ["16.12., 13:30 Uhr (Nationalrat, Ständerat)"]
    assert befund["label"] == "am 16.12., 13:45–14:00 Uhr"


def test_window_text_zurich_time():
    start = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)
    assert mn.window_text(start, start + timedelta(hours=3)) == "am 17.12., 20:00–23:00 Uhr"
    assert mn.window_text(start, None) == "am 17.12. ab 20:00 Uhr"
    assert (
        mn.window_text(start + timedelta(hours=3), start + timedelta(hours=6))
        == "vom 17.12., 23:00 bis 18.12., 02:00 Uhr"
    )


def test_termine_ok_outside_sessions_dns_only_and_unreadable():
    now = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)
    after = _maint(
        datetime(2026, 12, 21, 19, 0, tzinfo=UTC), datetime(2026, 12, 22, 5, 0, tzinfo=UTC)
    )
    assert mn.termine(after, ABRUF, S, now)["state"] == "ok"
    dns = _maint(
        datetime(2026, 12, 16, 19, 0, tzinfo=UTC),
        datetime(2026, 12, 17, 5, 0, tzinfo=UTC),
        ("dns",),
    )
    assert mn.termine(dns, ABRUF, S, now)["state"] == "ok"
    # Schlusslauf am Tag nach dem letzten Sessionstag (19.12. für den Nationalrat)
    last = _maint(
        datetime(2026, 12, 19, 5, 30, tzinfo=UTC), datetime(2026, 12, 19, 7, 0, tzinfo=UTC)
    )
    assert mn.termine(last, ABRUF, S, now)["details"] == ["19.12., 07:00 Uhr (Nationalrat)"]
    assert mn.termine(None, ABRUF, S, now) is None
    assert mn.termine({**after, "readable": False}, ABRUF, S, now) is None
    assert mn.termine(after, None, S, now) is None


# --- Kommandozeile ------------------------------------------------------------------------------


def _cli(args, env_extra, tmp_path):
    out = tmp_path / "github_output"
    env = (
        {k: v for k, v in os.environ.items() if not k.startswith(("METANET_", "GITHUB_"))}
        | {"GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary")}
        | env_extra
    )
    proc = subprocess.run(
        [sys.executable, "-m", "deploy", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return proc, out.read_text() if out.exists() else ""


def test_cli_not_configured_writes_nothing(tmp_path):
    proc, outputs = _cli(
        ["metanet", "abfragen", "--out", str(tmp_path / "m.json"), "--gate", "website-upload"],
        {},
        tmp_path,
    )
    assert proc.returncode == 0 and "configured=false" in outputs
    assert not (tmp_path / "m.json").exists() and "retry=true" not in outputs


def test_cli_unreachable_never_fails_and_masks(tmp_path):
    env = {"METANET_STATUS_URL": "https://127.0.0.1:9/", "METANET_SERVER": SERVER}
    proc, outputs = _cli(
        ["metanet", "abfragen", "--out", str(tmp_path / "m.json"), "--gate", "ueberwachung"],
        env,
        tmp_path,
    )
    assert proc.returncode == 0 and "configured=true" in outputs
    data = json.loads((tmp_path / "m.json").read_text())
    assert data["readable"] is False and data["problem"] == "nicht_erreichbar"
    lines = proc.stdout.splitlines()
    masks = [x for x in lines if x.startswith("::add-mask::")]
    assert f"::add-mask::{SERVER}" in masks and "::add-mask::testserver" in masks
    rest = "\n".join(x for x in lines if x not in masks) + proc.stderr
    rest += (tmp_path / "summary").read_text() + (tmp_path / "m.json").read_text()
    assert "testserver" not in rest and "127.0.0.1" not in rest


def test_cli_klasse_reads_metanet_file(tmp_path):
    status = _status(
        {"kind": "wartung", "until": None, "affects": ["server"]}, fetched=datetime.now(UTC)
    )
    (tmp_path / "m.json").write_text(json.dumps(status))
    (tmp_path / "upload.log").write_text("Connection timed out\n")
    proc, outputs = _cli(
        [
            "klasse",
            "--scope",
            "website-upload",
            "--area",
            "upload",
            "--attempt",
            "1",
            "--log",
            str(tmp_path / "upload.log"),
            "--out",
            str(tmp_path / "befunde"),
            "--metanet",
            str(tmp_path / "m.json"),
        ],
        {},
        tmp_path,
    )
    assert proc.returncode == 0 and "reason=metanet" in outputs and "retry=true" in outputs


def test_cli_termine(tmp_path):
    now = datetime.now(UTC)
    status = _maint(now + timedelta(days=1), now + timedelta(days=1, hours=1))
    (tmp_path / "m.json").write_text(json.dumps({**status, "fetchedAt": iso(now)}))
    (tmp_path / "abruf.json").write_text(json.dumps({"sessionTimes": [], "sessions": []}))
    proc, _ = _cli(
        [
            "metanet",
            "termine",
            "--metanet",
            str(tmp_path / "m.json"),
            "--abruf",
            str(tmp_path / "abruf.json"),
            "--befunde",
            str(tmp_path / "b"),
        ],
        {},
        tmp_path,
    )
    assert proc.returncode == 0
    (befund,) = st.read_befunde(tmp_path / "b", CFG)
    assert befund["state"] == "ok" and befund["scope"] == "metanet-termin"
    assert "termin=ok" in _  # Prüfen startet «Störungen» nur bei termin=hint (Review R9)


# --- Review M17 ----------------------------------------------------------------------------------


def _ongoing(*items, recent=()):
    data = init_event()
    data["issues"] = {"ongoing": list(items), "recent": list(recent)}
    return data


def test_r1_past_keys_are_always_over():
    """R1: Eine Wartung unter recent ohne Ende und ohne resolved hält nichts auf."""
    old = {
        "title": "Wartung ohne Ende",
        "scheduled": True,
        "starts_at": iso(NOW - timedelta(hours=2)),
        "components": ["c1"],
    }
    out = read_text(
        json.dumps(_ongoing(recent=[old, {"title": "Ohne Zeit", "components": ["c1"]}]))
    )
    assert out["pause"] is None and out["maintenance"] == []
    assert {m["phase"] for m in out["messages"]} == {"vorbei"}


def test_r1_pause_ends_after_max_pause_hours_from_start():
    """R1: Auch eine Wartung mit spätem Ende hält nur max_pause_hours ab Beginn auf."""
    long = {
        "title": "Lange Wartung",
        "scheduled": True,
        "starts_at": iso(NOW - timedelta(hours=S.max_pause_hours - 1)),
        "ends_at": iso(NOW + timedelta(hours=20)),
        "components": ["c1"],
    }
    out = read_text(json.dumps(_ongoing(long)))
    assert out["pause"]["since"] == long["starts_at"] and out["pause"]["kind"] == "wartung"
    long["starts_at"] = iso(NOW - timedelta(hours=S.max_pause_hours, minutes=1))
    assert read_text(json.dumps(_ongoing(long)))["pause"] is None
    # Störung ohne Ende genauso (früher 24 Stunden nur für Störungen)
    incident = {
        "title": "Störung",
        "began_at": ts(NOW - timedelta(hours=S.max_pause_hours + 1)),
        "components": ["c3"],
    }
    assert read_text(json.dumps(_ongoing(incident)))["pause"] is None


def test_r1_pause_without_start_only_delays_first_attempt():
    """R1: Zustand ohne Meldung oder Meldung ohne Zeit: der erste Versuch wartet retry_minutes,
    der Nachversuch läuft wie ohne Statusseite (sonst verschöbe ein hängender Zustand alles)."""
    data = _ongoing()
    data["components"]["data"][0]["state"] = "maintenance"
    status = read_text(json.dumps(data))
    assert status["pause"]["since"] is None
    befund, _ = mn.gate(status, S, "website-upload", 1, NOW)
    assert befund["wait_until"] == iso(NOW + timedelta(minutes=S.retry_minutes))
    assert befund["since"] == ""
    befund, lines = mn.gate(status, S, "website-upload", 2, NOW)
    assert befund is None and lines[0].startswith("::notice title=Metanet::")
    assert "wie ohne Statusseite" in lines[0]
    untimed = read_text(json.dumps(_ongoing({"title": "Ohne Zeit", "components": ["c1"]})))
    assert mn.gate(untimed, S, "ueberwachung", 2, NOW)[0] is None
    # mit Beginn: der zweite Versuch bleibt verschoben (innerhalb der Höchstdauer)
    timed = {
        "title": "Störung",
        "began_at": ts(NOW - timedelta(hours=1)),
        "components": ["c1"],
    }
    befund, _ = mn.gate(read_text(json.dumps(_ongoing(timed))), S, "ueberwachung", 2, NOW)
    assert befund["state"] == "pause" and befund["since"] == iso(NOW - timedelta(hours=1))


def _pause_befund(since: datetime | None, scope="website-upload"):
    pause = {"kind": "wartung", "until": None, "affects": ["server"], "since": since and iso(since)}
    befund, _ = mn.gate(_status(pause), S, scope, 1, NOW)
    return befund


def test_r1_long_pause_opens_issue_and_green_closes(tmp_path):
    """R1: Eine Pause länger als pause_issue_hours öffnet ein Issue (Klasse B, Ursache metanet),
    weitere Läufe kommentieren höchstens alle comment_min_hours, der erste grüne Lauf schliesst."""
    green = [{"name": "upload", "status": "completed", "conclusion": "success", "steps": []}]
    api = Api()
    short = _pause_befund(NOW - timedelta(hours=S.pause_issue_hours - 1))
    (obs,) = _observe(_befunde(tmp_path / "a", short), jobs=green)
    assert obs.state == "pause" and not st.long_pause(CFG, obs, NOW)
    st.report(CFG, api, [obs], _run())
    assert api.issues == {}
    since = NOW - timedelta(hours=S.pause_issue_hours, minutes=5)
    (obs,) = _observe(_befunde(tmp_path / "b", _pause_befund(since)), jobs=green)
    assert obs.since == iso(since) and st.long_pause(CFG, obs, NOW)
    lines = st.report(CFG, api, [obs], _run())
    ((number, issue),) = api.issues.items()
    assert issue["title"] == "Störung: Website, Upload (Störung oder Wartung bei Metanet gemeldet)"
    assert '"key": "website-upload:B"' in issue["body"] and "**Verschoben:**" in issue["body"]
    assert f"Ab {S.max_pause_hours:g} Stunden" in issue["body"]
    assert any("geöffnet" in x for x in lines) and api.comments == []
    # derselbe Lauf eine Stunde später: kein Kommentar (comment_min_hours)
    later = st.Run(
        "deploy.yml", 78, "https://github.com/o/r/actions/runs/78", 1, NOW + timedelta(hours=1)
    )
    st.report(CFG, api, [obs], later)
    assert api.comments == [] and len(api.issues) == 1
    ok = st.observe(CFG, "deploy.yml", green, [])
    st.report(CFG, api, ok, _run(now=NOW + timedelta(hours=2)))
    assert api.issues[number]["state"] == "closed" and api.comments[0][1].startswith("Behoben")


def test_r1_since_from_befund_is_validated(tmp_path):
    bad = {**_pause_befund(None), "since": "gestern"}
    (item,) = _befunde(tmp_path, bad)
    assert item["since"] == ""
    bad["since"] = "2026-02-30T10:00:00Z"
    (item,) = _befunde(tmp_path / "2", bad)
    assert item["since"] == ""


def test_r1_validate_pause_hours():
    bad = json.loads(json.dumps(CFG))
    bad["metanet"]["pause_issue_hours"] = bad["metanet"]["max_pause_hours"] + 1
    with pytest.raises(ValueError, match="pause_issue_hours"):
        mn.validate(bad, "x")
    del bad["metanet"]["max_pause_hours"]
    with pytest.raises(ValueError, match="max_pause_hours"):
        mn.validate(bad, "x")


def test_r2_unexpected_values_are_not_readable():
    """R2: Infinity, NaN und Jahr 0001 mit Offset werfen nicht, sondern ergeben «nicht lesbar»
    bzw. keine Zeit."""
    for text in (
        json.dumps({"components": [{"_id": "c1", "name": SERVER, "state": 1}]}).replace(
            '"state": 1', '"state": Infinity'
        ),
        json.dumps({"components": [{"_id": "c1", "name": SERVER, "state": 1}]}).replace(
            '"state": 1', '"state": NaN'
        ),
    ):
        out = read_text(text)
        assert out["readable"] is False and out["problem"] == "nicht_lesbar"
    assert mn._when("0001-01-01T00:00:00+01:00") is None
    assert mn._when("9999-12-31T23:59:59-01:00") is None
    assert mn._when(float("inf")) is None and mn._when(float("nan")) is None
    assert mn.state_of(float("inf")) == mn.state_of(0.5) == "unbekannt"
    data = _ongoing(
        {"title": "Uralt", "began_at": "0001-01-01T00:30:00+01:00", "components": ["c1"]}
    )
    out = read_text(json.dumps(data))
    assert out["readable"] is True  # Meldung ohne lesbare Zeit, kein Absturz


def test_r2_any_fetch_error_is_unreachable():
    import http.client

    for error in (http.client.IncompleteRead(b"x"), RuntimeError("x"), OverflowError("x")):

        def boom(url, timeout, error=error):
            raise error

        out = mn.read(URL, SERVER, S, NOW, fetcher=boom)
        assert out["readable"] is False and out["problem"] == "nicht_erreichbar"

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def readline(self, size=-1):
            raise http.client.IncompleteRead(b"{")

    with pytest.raises(mn.FetchError):
        mn.fetch(URL, 1, opener=lambda request, timeout: Response())


def test_r2_interpret_crash_is_not_readable(monkeypatch):
    def crash(*a):
        raise OverflowError("x")

    monkeypatch.setattr(mn, "interpret", crash)
    out = read_text(json.dumps(init_event()))
    assert out["readable"] is False and out["problem"] == "nicht_lesbar"


def test_r2_cli_survives_unexpected_errors(monkeypatch, tmp_path, capsys):
    """R2: `deploy klasse --metanet` und `deploy metanet abfragen` enden auch bei einem
    unerwarteten Fehler ohne Ausnahme: Einordnung wie ohne Statusseite, Exit 0."""
    from argparse import Namespace

    from deploy import __main__ as cli

    def crash(*a, **k):
        raise OverflowError("x")

    monkeypatch.setenv("METANET_STATUS_URL", URL)
    monkeypatch.setenv("METANET_SERVER", SERVER)
    monkeypatch.setattr(mn, "read", crash)
    assert cli._metanet_active(CFG, tmp_path / "m.json") is None
    args = Namespace(
        mode="abfragen", out=tmp_path / "m.json", gate="website-upload", attempt="1",
        manual="false", befunde=tmp_path / "b",
    )  # fmt: skip
    assert cli._metanet(args) == 0
    out = capsys.readouterr().out
    rest = "\n".join(x for x in out.splitlines() if not x.startswith("::add-mask::"))
    assert "OverflowError" in rest and "testserver" not in rest and "example" not in rest


def test_r4_secret_parts_replaced_inside_words_with_digits_or_hyphen():
    server = "knoten7.beispiel.test"
    out = mn.clean_title(
        "Wartung knoten7-ssd, KNOTEN71 und knoten7.beispiel.test", URL, server, 120
    )
    assert "knoten7" not in out.lower()
    assert out == "Wartung unser Server-ssd, unser Server1 und unser Server"
    # nur Buchstaben sind eine Wortgrenze: gewöhnliche Wörter bleiben
    out = mn.clean_title("Informationen zu info-2 und status-3", URL, "info.beispiel.test", 120)
    assert out == "Informationen zu unser Server-2 und status-3"


def test_r5_mode_override_and_manual_start():
    assert mn.mode_override({}) == (None, [])
    assert mn.mode_override({"METANET_MODE": " Anzeigen "})[0] == "anzeigen"
    mode, lines = mn.mode_override({"METANET_MODE": "aus"})
    assert mode is None and lines[0].startswith("::warning title=Metanet::")
    pause = _status({"kind": "wartung", "until": None, "since": iso(NOW)})
    befund, lines = mn.gate(pause, S, "website-upload", 1, NOW, manual=True)
    assert befund is None and "Von Hand gestartet" in lines[0]


def _cli_inproc(monkeypatch, tmp_path, status, **env):
    from argparse import Namespace

    from deploy import __main__ as cli

    out = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("METANET_STATUS_URL", URL)
    monkeypatch.setenv("METANET_SERVER", SERVER)
    monkeypatch.delenv("METANET_MODE", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    seen = {}

    def fake_read(url, server, s, now):
        seen["mode"] = s.mode
        return status

    monkeypatch.setattr(mn, "read", fake_read)
    manual = env.get("MANUAL", "false")
    args = Namespace(
        mode="abfragen", out=tmp_path / "m.json", gate="website-upload", attempt="1",
        manual=manual, befunde=tmp_path / "b",
    )  # fmt: skip
    assert cli._metanet(args) == 0
    return out.read_text(), seen["mode"]


def test_r5_cli_manual_or_switch_never_defers(monkeypatch, tmp_path):
    status = {
        **_status({"kind": "wartung", "until": None, "affects": ["server"], "since": iso(NOW)}),
        "problem": None,
        "server": "wartung",
        "network": "ok",
        "dns": "ok",
    }
    outputs, mode = _cli_inproc(monkeypatch, tmp_path / "a", status)
    assert "retry=true" in outputs and mode == "verschieben"
    outputs, _ = _cli_inproc(monkeypatch, tmp_path / "b", status, MANUAL="true")
    assert "retry=true" not in outputs and not (tmp_path / "b" / "b").exists()
    outputs, mode = _cli_inproc(monkeypatch, tmp_path / "c", status, METANET_MODE="anzeigen")
    assert "retry=true" not in outputs and mode == "anzeigen"


def test_r7_hard_time_limit_and_chunked_lines():
    """R7: Ein Abruf, der hängt (Gegenstelle tröpfelt), endet nach timeout plus 2 Sekunden;
    lange Zeilen kommen in Stücken (readline mit Grenze) und werden wieder zusammengesetzt."""
    started = time.monotonic()
    out = mn.read(URL, SERVER, replace(S, timeout=0.2), NOW, fetcher=lambda u, t: time.sleep(5))
    assert out["problem"] == "nicht_erreichbar" and time.monotonic() - started < 3.5
    line = b"data: " + json.dumps(init_event()).encode() + b"\n"
    pieces = [b"event: init_event\n"] + [line[i : i + 100] for i in range(0, len(line), 100)]
    pieces.append(b"\n")
    text = mn.read_events(iter(pieces), time.monotonic() + 5)
    assert json.loads(text)["components"]["data"][0]["name"] == SERVER
    # letzte Zeile ohne Zeilenende
    text = mn.read_events(iter([b"event: init_event\n", b'data: {"a": 1}']), time.monotonic() + 5)
    assert json.loads(text) == {"a": 1}
    assert mn.LINE_BYTES == 65_536


def test_r7_fetch_reads_in_bounded_lines(stream):
    big = {"components": [{"_id": "c1", "name": SERVER, "state": 1}], "pad": "x" * 200_000}
    Stream.body = b"event: init_event\ndata: " + json.dumps(big).encode() + b"\n\n"
    text = mn.fetch(URL, 2, opener=_plain_http(stream))
    assert json.loads(text)["pad"] == "x" * 200_000


def test_r8_times_without_zone_are_dropped():
    assert mn._when("2026-12-15T20:00:00") is None
    assert mn._when("2026-12-15") is None
    assert mn._when("2026-12-15T20:00:00Z") == datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    naive = {
        "title": "Wartung",
        "scheduled": True,
        "starts_at": "2026-12-16T02:00:00",
        "ends_at": "2026-12-16T04:00:00",
        "components": ["c1"],
    }
    data = _ongoing()
    data["issues"] = {"upcoming": [naive]}
    out = read_text(json.dumps(data))
    assert out["maintenance"][0]["start"] is None and out["maintenance"][0]["end"] is None
