"""Tests mit synthetischen Daten in der Struktur echter Antworten von ws.parl.ch."""

import json

import polars as pl
import pytest

from pipeline.councils import council
from pipeline.transform.parl_ws import ValidationError
from pipeline.transform.parl_ws import load_session as _load

NR = council("NR")
SR = council("SR")


def load_session(folder, c=NR):
    return _load(folder, c)


SESSION = {
    "id": 9999,
    "number": 1,
    "legislature": 52,
    "name": "Testsession",
    "start": "2026-11-30",
    "end": "2026-12-18",
}


def _vote(vid, result):
    return {
        "id": vid,
        "number": 1,
        "subject": "Gesamtabstimmung",
        "meaningYes": None,
        "meaningNo": None,
        "session": SESSION,
        "start": "2026-12-01T10:00:00",
        "end": "2026-12-01T10:00:20",
        "draft": {"number": 1, "title": "Entwurf"},
        "business": {
            "id": 1,
            "number": "26.001",
            "title": "Testgeschäft",
            "type": {"abbreviation": "BRG"},
        },
        "result": result,
    }


def _voting(i, vid, token, group):
    texts = {"+": "Ja", "-": "Nein", "=": "Enthaltung", "0": "Hat nicht teilgenommen"}
    return {
        "id": i,
        "decision": {"text": texts.get(token, "?"), "token": token},
        "assemblyMember": {
            "id": 100 + i,
            "lastName": "Muster",
            "firstName": "Test",
            "parliamentaryGroup": {"code": group, "name": f"Fraktion {group}"},
            "party": {"shortName": group},
            "canton": {"abbreviation": "BE"},
            "council": {"abbreviation": "NR"},
        },
        "vote": {"id": vid},
    }


def _write(folder, name, payload):
    env = {"url": "x", "downloaded_at": "2026-12-06T16:00:00+00:00", "payload": payload}
    target = folder / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(env), encoding="utf-8")


def _votings(vid, tokens):
    """tokens: Liste von (Token, Fraktion, Anzahl). Summe muss 200 ergeben."""
    out, i = [], 0
    for token, group, n in tokens:
        for _ in range(n):
            i += 1
            out.append(_voting(i, vid, token, group))
    return out


BASE = [("+", "S", 120), ("-", "V", 70), ("0", "V", 9), ("P", "M-E", 1)]
RESULT = {"+": 120, "-": 70, "=": 0, "0": 9, "E": 0, "P": 1}


def _page(content):
    return {"content": content, "page": {"hasNext": False, "number": 0, "size": 1000}}


@pytest.fixture
def folder(tmp_path):
    f = tmp_path / "session_9999"
    f.mkdir()
    _write(f, "session", SESSION)
    for lang in ("fr", "it"):
        _write(f, f"session_{lang}", {**SESSION, "name": f"Testsession {lang}"})
    for lang in ("de", "fr", "it"):
        _write(f, f"votes_{lang}_p000", _page([_vote(1, RESULT)]))
    _write(f, "votings/1_p000", _page(_votings(1, BASE)))
    for lang in ("fr", "it"):
        _write(f, f"groupnames_{lang}_p000", _page(_votings(1, BASE)))
    return f


def test_load_session(folder):
    tables = load_session(folder)
    ballots = tables["ballots"]
    assert ballots.height == 200
    counts = dict(ballots.group_by("decision").len().iter_rows())
    assert counts == {"yes": 120, "no": 70, "absent": 9, "president": 1}
    assert set(ballots["group_code"]) == {"S", "V", "M-E"}
    assert "lastName" not in ballots.columns and "last_name" not in ballots.columns
    assert tables["votes"]["downloaded_at"][0] == "2026-12-06T16:00:00+00:00"
    assert set(tables["vote_texts"]["lang"]) == {"de", "fr", "it"}
    assert set(tables["group_names"]["group_code"]) == {"S", "V", "M-E"}


def test_language_mismatch_fails(folder):
    _write(folder, "votes_fr_p000", _page([_vote(2, RESULT)]))
    with pytest.raises(ValidationError, match="fr"):
        load_session(folder)


def test_result_mismatch_fails(folder):
    _write(folder, "votes_de_p000", _page([_vote(1, {**RESULT, "+": 119, "-": 71})]))
    with pytest.raises(ValidationError, match="Resultat"):
        load_session(folder)


def test_unknown_token_fails(folder):
    _write(folder, "votings/1_p000", _page(_votings(1, [*BASE[:-1], ("Q", "S", 1)])))
    with pytest.raises(ValidationError, match="Unbekannte"):
        load_session(folder)


def test_duplicate_ballot_fails(folder):
    votings = _votings(1, BASE)
    _write(folder, "votings/1_p000", _page([*votings, votings[0]]))
    with pytest.raises(ValidationError, match="Doppelte"):
        load_session(folder)


def test_missing_ballots_fail(folder):
    _write(folder, "votings/1_p000", _page(_votings(1, BASE)[:-1]))
    with pytest.raises(ValidationError, match="Resultat"):
        load_session(folder)


def test_vacant_seat_passes(folder):
    """199 Einzelstimmen sind gültig, wenn die Zählung der Schnittstelle 199 nennt."""
    tokens = [("+", "S", 120), ("-", "V", 70), ("0", "V", 8), ("P", "M-E", 1)]
    _write(folder, "votes_de_p000", _page([_vote(1, {**RESULT, "0": 8})]))
    _write(folder, "votings/1_p000", _page(_votings(1, tokens)))
    assert load_session(folder)["ballots"].height == 199


def test_present_without_vote(folder):
    """Token X («Anwesend», Ständerat): keine Stimme, zählt nicht für Fraktionspositionen."""
    from pipeline.config import load_rules
    from pipeline.metrics.groups import group_positions

    tokens = [("+", "S", 120), ("-", "V", 70), ("0", "V", 7), ("X", "V", 2), ("P", "M-E", 1)]
    _write(folder, "votes_de_p000", _page([_vote(1, {**RESULT, "0": 7, "X": 2})]))
    _write(folder, "votings/1_p000", _page(_votings(1, tokens)))
    ballots = load_session(folder)["ballots"]
    assert ballots.filter(pl.col("token") == "X")["decision"].unique().to_list() == ["present"]
    v = (
        group_positions(ballots, load_rules().get("group_position", "min_share_for_side"))
        .filter(pl.col("group_code") == "V")
        .row(0, named=True)
    )
    assert (v["yes"], v["no"], v["abstain"]) == (0, 70, 0)


def test_more_ballots_than_seats_fail(folder):
    tokens = [*BASE, ("+", "S", 1)]
    _write(folder, "votes_de_p000", _page([_vote(1, {**RESULT, "+": 121})]))
    _write(folder, "votings/1_p000", _page(_votings(1, tokens)))
    with pytest.raises(ValidationError, match="mehr als 200"):
        load_session(folder)


def test_vote_from_other_session_fails(folder):
    other = {**_vote(1, RESULT), "session": {**SESSION, "id": 1234}}
    _write(folder, "votes_de_p000", _page([other]))
    with pytest.raises(ValidationError, match="nicht zur Session"):
        load_session(folder)


def test_missing_group_fails(folder):
    votings = _votings(1, BASE)
    votings[0]["assemblyMember"]["parliamentaryGroup"] = None
    _write(folder, "votings/1_p000", _page(votings))
    with pytest.raises(ValidationError, match="ohne Fraktion"):
        load_session(folder)


def test_write_clean_into_duckdb(folder, tmp_path):
    import duckdb

    from pipeline.transform.parl_ws import write_clean

    tables = load_session(folder)
    db = tmp_path / "monitor.duckdb"
    write_clean(tables, tmp_path / "clean", db)
    write_clean(tables, tmp_path / "clean", db)  # zweiter Lauf ersetzt, verdoppelt nicht
    with duckdb.connect(str(db)) as con:
        assert con.execute("SELECT count(*) FROM ballot").fetchone()[0] == 200
        assert con.execute("SELECT count(*) FROM vote").fetchone()[0] == 1
        assert con.execute("SELECT DISTINCT council FROM ballot").fetchall() == [("NR",)]


def test_old_schema_is_rejected(folder, tmp_path):
    import duckdb

    from pipeline.transform.parl_ws import write_clean

    db = tmp_path / "alt.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE TABLE vote (vote_id INTEGER PRIMARY KEY)")
    with pytest.raises(RuntimeError, match="löschen"):
        write_clean(load_session(folder), tmp_path / "clean", db)


def test_no_group_is_flagged(folder):
    tokens = [("+", "S", 120), ("-", "V", 69), ("-", "FRAKTIONSLOS", 1), ("0", "V", 9)]
    tokens.append(("P", "M-E", 1))
    _write(folder, "votings/1_p000", _page(_votings(1, tokens)))
    ballots = load_session(folder)["ballots"]
    no_group = ballots.filter(ballots["group_code"] == "FRAKTIONSLOS")
    assert no_group.height == 1
    assert not no_group["in_group"][0]
    assert ballots.filter(ballots["group_code"] != "FRAKTIONSLOS")["in_group"].all()


def test_latest_snapshot(tmp_path, monkeypatch):
    from pipeline.sources import parl_ws

    monkeypatch.setattr(parl_ws, "RAW", tmp_path)
    base = tmp_path / parl_ws.SOURCE / "nr" / "session_5216"
    for stamp in ("20261206T160000Z", "20261219T060000Z", "20261210T120000Z"):
        (base / stamp).mkdir(parents=True)
    (tmp_path / parl_ws.SOURCE / "sr" / "session_5216" / "20261220T000000Z").mkdir(parents=True)
    assert parl_ws.latest_snapshot(NR, 5216).name == "20261219T060000Z"
    assert parl_ws.latest_snapshot(SR, 5216).name == "20261220T000000Z"


# Ständerat: Abstimmungen ohne Sessionsbezug, Zuordnung über das Verzeichnis und das Datum.

SR_BASE = [("+", "M-E", 20), ("-", "RL", 11), ("-", "S", 9), ("0", "V", 5), ("P", "G", 1)]
SR_RESULT = {"+": 20, "-": 20, "=": 0, "0": 5, "E": 0, "P": 1}


def _sr_vote(vid, start):
    return {**_vote(vid, SR_RESULT), "session": None, "start": start}


@pytest.fixture
def sr_folder(tmp_path):
    f = tmp_path / "sr" / "session_9999"
    f.mkdir(parents=True)
    _write(f, "session", SESSION)
    for lang in ("fr", "it"):
        _write(f, f"session_{lang}", {**SESSION, "name": f"Testsession {lang}"})
    # Verzeichnis: 11 und 13 in der Session, 12 liegt im ID-Bereich, aber davor.
    index = [
        {"id": 11, "start": "2026-11-30T15:00:00"},
        {"id": 12, "start": "2026-09-20T09:00:00"},
        {"id": 13, "start": "2026-12-18T08:30:00"},
        {"id": 14, "start": "2027-03-02T09:00:00"},
    ]
    _write(f, "index_p000", _page(index))
    for lang in ("de", "fr", "it"):
        votes = [_sr_vote(v["id"], v["start"]) for v in index[:3]]
        _write(f, f"votes_{lang}_p000", _page(votes))
    for vid in (11, 13):
        _write(f, f"votings/{vid}_p000", _page(_votings(vid, SR_BASE)))
    for lang in ("fr", "it"):
        _write(f, f"groupnames_{lang}_p000", _page(_votings(11, SR_BASE)))
    return f


def test_load_session_sr(sr_folder):
    tables = load_session(sr_folder, SR)
    assert sorted(tables["votes"]["vote_id"]) == [11, 13]
    assert set(tables["votes"]["council"]) == {"SR"}
    assert set(tables["votes"]["session_id"]) == {9999}
    assert set(tables["ballots"]["council"]) == {"SR"}
    assert tables["ballots"].height == 46 * 2
    assert sorted(set(tables["vote_texts"]["vote_id"])) == [11, 13]


def test_sr_missing_vote_in_range_fails(sr_folder):
    _write(sr_folder, "votes_it_p000", _page([_sr_vote(11, "2026-11-30T15:00:00")]))
    with pytest.raises(ValidationError, match="it"):
        load_session(sr_folder, SR)


def test_sr_more_than_46_fails(sr_folder):
    tokens = [*SR_BASE, ("+", "M-E", 1)]
    _write(sr_folder, "votings/11_p000", _page(_votings(11, tokens)))
    votes = [
        {**_sr_vote(11, "2026-11-30T15:00:00"), "result": {**SR_RESULT, "+": 21}},
        _sr_vote(13, "2026-12-18T08:30:00"),
    ]
    _write(sr_folder, "votes_de_p000", _page(votes))
    with pytest.raises(ValidationError, match="mehr als 46"):
        load_session(sr_folder, SR)


def test_session_vote_ids_by_date():
    from pipeline.sources.parl_ws import session_vote_ids

    index = [
        {"id": 5, "start": "2026-11-29T23:59:00"},
        {"id": 3, "start": "2026-11-30T08:00:00"},
        {"id": 9, "start": "2026-12-18T12:00:00"},
        {"id": 1, "start": "2026-12-19T08:00:00"},
    ]
    session = {"start": "2026-11-30T00:00:00", "end": "2026-12-18T00:00:00"}
    assert session_vote_ids(index, session) == [3, 9]


# Geschäfte: amtliche Angaben, Urheber ohne Namen.


def _council(code, lang):
    """Rat wie in der Schnittstelle: Schlüssel fest, Abkürzung je Sprache (fr: CN, CE)."""
    abbr = {"NR": {"de": "NR", "fr": "CN", "it": "CN"}, "SR": {"de": "SR", "fr": "CE", "it": "CS"}}
    return {"key": {"NR": "1311000", "SR": "1311001"}[code], "abbreviation": abbr[code][lang]}


def _business(bid, lang, **extra):
    return {
        "id": bid,
        "number": "26.001",
        "title": f"Testgeschäft {lang}",
        "type": {
            "key": "GESCHAEFTDESBUNDESRA",
            "name": f"Geschäft BR {lang}",
            "abbreviation": "BRG",
        },
        "authors": {"assemblyMembers": [], "organ": [], "canton": None, "petitioner": None},
        "currentStatus": {"key": "ERLEDIGT", "name": f"Erledigt {lang}"},
        "businessSummary": {"initialSituation": f"<p>Zusammenfassung {lang}</p>"},
        "drafts": [
            {
                "competentAuthorities": [{"authority": {"name": f"EDI {lang}"}}],
                "competentOrgans": [
                    {"organ": {"name": f"SGK-S {lang}", "council": _council("SR", lang)}},
                    {"organ": {"name": f"SGK-N {lang}", "council": _council("NR", lang)}},
                ],
                "texts": {
                    "references": [
                        {"type": {"key": "1331001"}, "link": f"https://www.admin.ch/x/{lang}.pdf"}
                    ]
                },
            }
        ],
        "indexing": {"topics": [{"topic": {"key": "1231019", "name": f"Sozialer Schutz {lang}"}}]},
        **extra,
    }


def _with_businesses(folder, **extra):
    for lang in ("de", "fr", "it"):
        _write(folder, f"businesses/1_{lang}", _business(1, lang, **extra))
    return folder


def test_load_businesses(folder):
    tables = load_session(_with_businesses(folder))
    b = tables["businesses"].row(0, named=True)
    assert b["business_id"] == 1 and b["author_kind"] == "federal_council"
    assert set(tables["business_texts"]["lang"]) == {"de", "fr", "it"}
    assert tables["business_topics"]["topic_key"].to_list() == ["1231019"]
    assert tables["business_committees"].height == 6


def test_business_missing_language_fails(folder):
    _with_businesses(folder)
    (folder / "businesses" / "1_it.json").unlink()
    with pytest.raises(ValidationError, match="Geschäft 1 fehlt in it"):
        load_session(folder)


def test_old_snapshot_without_businesses(folder):
    assert load_session(folder)["businesses"].is_empty()


def test_member_author_without_name(folder):
    member = {
        "id": 4193,
        "lastName": "Muster",
        "firstName": "Test",
        "parliamentaryGroup": {"code": "RL"},
        "council": _council("NR", "de"),
    }
    authors = {"assemblyMembers": [member], "organ": [], "canton": None}
    tables = load_session(
        _with_businesses(folder, type={"key": "MOTION", "name": "Motion"}, authors=authors)
    )
    b = tables["businesses"].row(0, named=True)
    assert (b["author_kind"], b["author_council"], b["author_group"]) == ("member", "NR", "RL")
    for df in tables.values():
        assert not {"lastName", "firstName", "last_name"} & set(df.columns)
        assert "Muster" not in str(df.to_dicts())


def test_topic_field_stats():
    from pipeline.export.session import topic_field_stats

    businesses = {"1": {"topicFields": ["social", "health"]}, "2": {"topicFields": ["health"]}}
    votes = [
        {"businessId": 1, "filtered": False},
        {"businessId": 1, "filtered": True},
        {"businessId": 2, "filtered": False},
        {"businessId": 2, "filtered": False},
        {"businessId": None, "filtered": False},
    ]
    stats = topic_field_stats(votes, businesses, ["social", "health", "economy"])
    # feste Reihenfolge wie topics.yaml, keine Rangfolge (Konzeptprüfung T1)
    assert stats == [
        {
            "id": "social",
            "businesses": 1,
            "counted": 1,
            "byBusiness": [{"businessId": 1, "counted": 1}],
        },
        {
            "id": "health",
            "businesses": 2,
            "counted": 3,
            "byBusiness": [{"businessId": 1, "counted": 1}, {"businessId": 2, "counted": 2}],
        },
        {"id": "economy", "businesses": 0, "counted": 0, "byBusiness": []},
    ]


def test_export_businesses(folder):
    from pipeline.export.session import build_businesses
    from pipeline.texts.topics import load_topic_fields

    tables = load_session(_with_businesses(folder))
    out = build_businesses(tables, "NR", {"S", "V", "RL"})
    b = out["businesses"]["1"]
    # Kommission des eigenen Rats, in allen Sprachen (fr kürzt den Rat anders ab)
    assert b["committees"] == [{"de": "SGK-N de", "fr": "SGK-N fr", "it": "SGK-N it"}]
    assert b["authority"]["fr"] == "EDI fr"
    assert b["urls"]["message"] == "https://www.admin.ch/x/de.pdf"
    assert b["officialTopics"] == ["1231019"]
    assert out["topics"]["1231019"]["it"] == "Sozialer Schutz it"
    # Themenfelder aus config/topics.yaml: pro Geschäft die IDs, oben Version und Bezeichnungen
    assert b["topicFields"] == ["social"]
    info = out["topicFields"]
    assert info["version"] == load_topic_fields().version
    assert [f["id"] for f in info["fields"]] == list(load_topic_fields().labels)
    assert set(info["fields"][0]["label"]) == {"de", "fr", "it"}
    assert b["author"] == {"kind": "federal_council"}
    assert out["businesses"]["1"]["officialSummaryHtml"]["de"] == "<p>Zusammenfassung de</p>"


@pytest.mark.parametrize(("group", "shown"), [("RL", True), ("GL", False)])
def test_export_author_group_only_if_analyzed(folder, group, shown):
    """Urheber aus einer kleinen Fraktion: nur Rat, keine Fraktion (sonst bestimmbar)."""
    from pipeline.export.session import build_businesses

    member = {"id": 1, "parliamentaryGroup": {"code": group}, "council": _council("SR", "de")}
    authors = {"assemblyMembers": [member], "organ": [], "canton": None}
    tables = load_session(_with_businesses(folder, authors=authors))
    author = build_businesses(tables, "SR", {"S", "V", "RL"})["businesses"]["1"]["author"]
    assert author["kind"] == "member" and author["council"] == "sr"
    assert ("group" in author) is shown


def test_council_index(tmp_path):
    import json

    from pipeline.config import load_rules
    from pipeline.export.session import council_index

    def report(sid, leg, start, end, topics_per_vote):
        votes = [
            {"id": str(i), "filtered": False, "businessId": i}
            for i in range(1, len(topics_per_vote) + 1)
        ]
        votes.append({"id": "x", "filtered": True, "businessId": 0})
        businesses = {str(i): {"officialTopics": t} for i, t in enumerate(topics_per_vote, 1)}
        businesses["0"] = {"officialTopics": ["A"]}
        return {
            "id": f"nr-{sid}",
            "council": "NR",
            "title": {"de": "T", "fr": "T", "it": "T"},
            "legislature": leg,
            "sessionType": "x",
            "start": start,
            "end": end,
            "status": "final",
            "votes": votes,
            "businesses": businesses,
            "topics": {"A": {"de": "A"}, "B": {"de": "B"}},
        }

    for r in (
        report(5215, 52, "2026-09-14", "2026-10-02", [["A"], ["A", "B"]]),
        report(5216, 52, "2026-11-30", "2026-12-18", [["B"]]),
    ):
        (tmp_path / f"{r['id']}.json").write_text(json.dumps(r), encoding="utf-8")
    index = council_index(tmp_path, "NR", load_rules())
    (leg,) = index["legislatures"]
    assert leg["number"] == 52 and leg["from"] == "2026-09-14" and leg["to"] == "2026-12-18"
    assert [s["id"] for s in leg["sessions"]] == ["nr-5215", "nr-5216"]
    assert [s["counted"] for s in leg["sessions"]] == [2, 1]
    counts = {t["id"]: t["counts"] for t in index["topics"]}
    assert counts == {"A": {"nr-5215": 2}, "B": {"nr-5215": 1, "nr-5216": 1}}
    assert index["minGroupSize"] == 3


def test_summary_html_is_cleaned(folder):
    """Nur erlaubte Elemente, kein Skript, keine Event-Attribute (Supervision G1)."""
    from pipeline.export.session import build_businesses

    html = (
        '<h2><strong>Medienmitteilung</strong></h2><p onclick="x()">Text '
        '<a href="javascript:alert(1)">a</a> <a href="https://www.admin.ch/x">b</a></p>'
        '<script>alert(1)</script><img src=x onerror="alert(1)"><style>p{}</style>'
    )
    tables = load_session(_with_businesses(folder, businessSummary={"initialSituation": html}))
    out = build_businesses(tables, "NR", set())["businesses"]["1"]["officialSummaryHtml"]["de"]
    assert "<strong>Medienmitteilung</strong>" in out and "Text" in out
    for bad in ("script", "alert", "onerror", "onclick", "<img", "<h2", "style", "javascript"):
        assert bad not in out
    assert 'href="https://www.admin.ch/x"' in out


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("https://www.admin.ch/opc/de/federal-gazette/2026/2424.pdf", True),
        ("https://www.fedlex.admin.ch/eli/fga/2026/1", True),
        ("https://www.parlament.ch/x", True),
        ("http://www.admin.ch/x", False),
        ("https://admin.ch.example.org/x", False),
        ("javascript:alert(1)", False),
    ],
)
def test_message_url_only_official(url, kept):
    from pipeline.export.session import official_url

    assert (official_url(url) == url) is kept


def test_store_businesses_skips_missing_id(monkeypatch):
    """Abstimmungen mit Geschäft ohne ID (Wintersession 2023) dürfen den Abruf nicht stoppen."""
    from pipeline.sources import parl_ws as source

    calls = []

    def get_json(c, path, params):
        calls.append(path)
        return {"content": [], "page": {"hasNext": False}}, path

    monkeypatch.setattr(source, "get_json", get_json)
    monkeypatch.setattr(source, "store_raw", lambda *a: None)
    votes = [{"business": {"id": None}}, {"business": None}, {"business": {"id": 7}}, {}]
    assert source._store_businesses(None, "f", votes) == 1
    assert calls.count(f"{source.API_PREFIX}/businesses/7") == 3


def test_draft_in_export(folder):
    """Entwurf (Vorlage) pro Abstimmung in allen Sprachen, für gleichlautende Gegenstände."""
    from pipeline.config import load_rules
    from pipeline.export.session import build_report
    from pipeline.metrics.coalitions import analyze

    tables = load_session(folder)
    assert tables["votes"]["draft_number"].to_list() == ["1"]
    assert set(tables["vote_texts"]["draft_title"]) == {"Entwurf"}
    rules = load_rules()
    result = analyze(tables["votes"], tables["ballots"], rules)
    report = build_report(tables, result, rules, {"de": "T", "fr": "T", "it": "T"}, "x")
    (vote,) = report["votes"]
    assert vote["draft"] == {
        "number": "1",
        "title": {"de": "Entwurf", "fr": "Entwurf", "it": "Entwurf"},
    }


def test_draft_without_title(folder):
    """Manche Entwürfe haben nur eine Nummer (z. B. 26.041): Nummer ohne Titel exportieren."""
    from pipeline.config import load_rules
    from pipeline.export.session import build_report
    from pipeline.metrics.coalitions import analyze

    vote = {**_vote(1, RESULT), "draft": {"number": 4, "title": ""}}
    for lang in ("de", "fr", "it"):
        _write(folder, f"votes_{lang}_p000", _page([vote]))
    tables = load_session(folder)
    rules = load_rules()
    result = analyze(tables["votes"], tables["ballots"], rules)
    report = build_report(tables, result, rules, {"de": "T", "fr": "T", "it": "T"}, "x")
    assert report["votes"][0]["draft"] == {"number": "4", "title": None}


def test_export_committee_lead_same_in_all_languages(folder):
    """Federführend vor Mitbericht, über organ.id in allen Sprachen gleich (Supervision AD1)."""
    from pipeline.export.session import build_businesses

    def organ(oid, name, role, lang, end=None, council="NR"):
        return {
            "start": "2026-09-02",
            "end": end,
            "type": {"key": role},
            "organ": {"id": oid, "name": f"{name} {lang}", "council": _council(council, lang)},
        }

    for lang in ("de", "fr", "it"):
        organs = [
            organ(10002, "FK-N", "1281002", lang),  # Mitbericht
            organ(10008, "SiK-N", "1281001", lang),  # federführend
            organ(10001, "APK-N", "1281001", lang, end="2026-06-01"),  # beendet
        ]
        if lang == "fr":
            organs.reverse()  # andere Reihenfolge je Sprache
        drafts = [{"competentOrgans": organs}]
        _write(folder, f"businesses/1_{lang}", _business(1, lang, drafts=drafts))
    tables = load_session(folder)
    b = build_businesses(tables, "NR", {"S"})["businesses"]["1"]
    assert b["committees"] == [{"de": "SiK-N de", "fr": "SiK-N fr", "it": "SiK-N it"}]
    assert "committee" not in b  # nur noch die Liste

    # Mehrere federführende Kommissionen, eine pro Entwurf (Supervision AS1): alle, nach organ_id
    for lang in ("de", "fr", "it"):
        drafts = [
            {"competentOrgans": [organ(10012, "RK-N", "1281001", lang)]},
            {"competentOrgans": [organ(10002, "FK-N", "1281001", lang)]},
            {"competentOrgans": [organ(10025, "RK-S", "1281001", lang, council="SR")]},
        ]
        _write(folder, f"businesses/1_{lang}", _business(1, lang, drafts=drafts))
    b = build_businesses(load_session(folder), "NR", {"S"})["businesses"]["1"]
    assert [c["fr"] for c in b["committees"]] == ["FK-N fr", "RK-N fr"]

    for lang in ("de", "fr", "it"):
        drafts = [{"competentOrgans": [organ(10002, "FK-N", "1281002", lang)]}]
        _write(folder, f"businesses/1_{lang}", _business(1, lang, drafts=drafts))
    b = build_businesses(load_session(folder), "NR", {"S"})["businesses"]["1"]
    assert "committee" not in b  # nur Mitbericht: keine zuständige Kommission
    assert "committees" not in b


def test_export_drafts_with_council_decisions(folder):
    """Entwürfe in der Folge der Rohdaten, nur Ratsbeschlüsse, nach Datum, Texte unverändert je
    Sprache (Rat über den Schlüssel, fr kürzt CN und CE ab), Erstrat aus de."""
    from pipeline.export.session import build_businesses

    first = {"de": "s", "fr": "é", "it": "s"}
    names = {"de": "Ablehnung in der Gesamtabstimmung ", "fr": "Rejet ", "it": "Respinto "}

    def decision(date, council, key, name, kind="COUNCIL"):
        return {
            "type": kind,
            "council": _council(council, lang),
            "date": date,
            "decision": {"key": key, "name": name},
            "category": {"key": "1111005"},
        }

    for lang in ("de", "fr", "it"):
        drafts = [
            {"number": 0, "title": f"Paket {lang}", "firstCouncil": {"name": first[lang]}},
            {
                "number": 2,
                "title": f"Entwurf {lang}",
                "firstCouncil": {"name": first[lang]},
                "decisions": [
                    decision("2026-12-07", "SR", "1101007", names[lang]),
                    decision("2026-12-01", "NR", "1091014", "Kommission", kind="ORGAN"),
                    decision("2026-09-30", "SR", "1101022", f"Beginn {lang}"),
                ]
                + ([decision("2026-12-07", "NR", "1101065", "Zustimmung")] if lang == "de" else []),
            },
        ]
        _write(folder, f"businesses/1_{lang}", _business(1, lang, drafts=drafts))
    drafts = build_businesses(load_session(folder), "NR", {"S"})["businesses"]["1"]["drafts"]
    assert [d["number"] for d in drafts] == [0, 2]
    assert drafts[0] == {
        "number": 0,
        "title": {"de": "Paket de", "fr": "Paket fr", "it": "Paket it"},
        "firstCouncil": "SR",
        "decisions": [],
    }
    assert drafts[1]["decisions"] == [
        {"date": "2026-09-30", "council": "SR", "key": "1101022",
         "name": {"de": "Beginn de", "fr": "Beginn fr", "it": "Beginn it"}},
        {"date": "2026-12-07", "council": "SR", "key": "1101007", "name": names},
        # nur in de geliefert: fr und it null, kein Ersatz
        {"date": "2026-12-07", "council": "NR", "key": "1101065",
         "name": {"de": "Zustimmung", "fr": None, "it": None}},
    ]  # fmt: skip
