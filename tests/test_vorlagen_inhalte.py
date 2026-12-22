"""Kurzbeschriebe zu Vorlagen als Inhalte (config/texts.yaml 0.23.0, docs/texte.md
«Kurzbeschriebe zu Vorlagen»): Fedlex mit Wiederholung, ein Geschäft über mehrere Sessionen,
Übersetzung und Prüfung pro Sprache, Ablage content/vorlagen/<id>.yaml, Freigabe und Export.
Ohne Netz und ohne Modell; erfundene Namen und Geschäfte."""

import json
import re
from datetime import date
from pathlib import Path

import httpx
import pytest
import yaml
from test_texts_vorlagen import (
    BOTSCHAFT_TEXT,
    BUSINESS,
    FAHNE,
    NUMBER,
    ROWS,
    SESSION,
    masker,
    row,
    snapshot,
    vote,
)

from checks.export_schema import ExportSchema
from pipeline.export import texts as export_texts
from pipeline.texts import vorlagen as V
from pipeline.texts.llm import Usage
from pipeline.texts.settings import load_text_settings

SETTINGS = load_text_settings()
CFG = V.probe_config(SETTINGS)
BID = 20269999
SR_SESSION = 5215
SR_STAMP = "20260930T060000Z"

# Ständerat, Herbstsession: dieselbe Nummer 5002 wie im Nationalrat, aber andere Abstimmung
SR_VOTES = [
    {
        **vote(
            201,
            5002,
            1,
            "Art. 2a",
            "Antrag der Kommission",
            "Antrag des Bundesrates",
            "2026-09-15T09:00:00",
        ),  # fmt: skip
        "result": {"+": 30, "-": 14, "0": 0},
    },
]
SR_FAHNE = (
    "<pd_text><p><b>Art. 2a </b>[GZ]</p>"
    "<p><i>Antrag der Kommission </i>[GZ]</p>"
    "<p>Die Prüfung dauert höchstens 12 Monate und ist gebührenfrei.</p>"
    "<p>[VS]</p>"
    "<p><i>Antrag des Bundesrates </i>[GZ]</p>"
    "<p>Die Prüfung dauert höchstens 18 Monate.</p>"
    "<p>[VS]</p></pd_text>"
)


def sr_row(i: int, kind: int, text: str = "", vote_id: int | None = None) -> dict:
    r = row(i, kind, text, vote_id, session=str(SR_SESSION), council="S")
    return r | {"IdSubject": "800", "MeetingDate": "20260915"}


SR_ROWS = [
    sr_row(101, 1, "<p>Die Kommission will die Prüfung gebührenfrei machen.</p>"),
    sr_row(102, 1, SR_FAHNE),
    sr_row(103, 2, "", 5002),
]

TITLES = {
    "fr": ("Loi sur les examens. Modification", "Loi fédérale sur les examens (LEx)"),
    "it": ("Legge sugli esami. Modifica", "Legge federale sugli esami (LEs)"),
}


def _business(lang: str) -> dict:
    if lang == "de":
        return BUSINESS
    title, draft = TITLES[lang]
    drafts = [dict(d) for d in BUSINESS["drafts"]]
    drafts[1] = {**drafts[1], "title": draft}
    return {**BUSINESS, "title": title, "drafts": drafts}


def _with_languages(folder: Path) -> Path:
    env = {"url": "https://ws.parl.ch/test", "downloaded_at": "2026-12-19T06:00:00+00:00"}
    for lang in ("de", "fr", "it"):
        path = folder / "businesses" / f"{BID}_{lang}.json"
        path.write_text(json.dumps({**env, "payload": _business(lang)}), encoding="utf-8")
    return folder


def sr_snapshot(tmp_path: Path) -> Path:
    folder = tmp_path / "raw" / "parl_ws" / "sr" / f"session_{SR_SESSION}" / SR_STAMP
    (folder / "businesses").mkdir(parents=True)
    env = {"url": "https://ws.parl.ch/test-sr", "downloaded_at": "2026-09-30T06:00:00+00:00"}
    (folder / "votes_de_p000.json").write_text(
        json.dumps({**env, "payload": {"content": SR_VOTES}}), encoding="utf-8"
    )
    return _with_languages(folder)


def transport(log: list[str], fail_pdf: int = 0) -> httpx.MockTransport:
    """Bulletin mit zwei IdSubject (900 Nationalrat, 800 Ständerat), Botschaft erst nach
    fail_pdf Netzfehlern, Entwurf 404."""
    state = {"pdf": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        log.append(url)
        skip = int(request.url.params.get("$skip", "0"))
        if "SubjectBusiness" in url:
            subjects = [{"IdSubject": "800"}, {"IdSubject": "900"}] if skip == 0 else []
            return httpx.Response(200, json={"d": {"results": subjects}})
        if "Transcript" in url:
            flt = request.url.params.get("$filter", "")
            rows = SR_ROWS if "800" in flt else ROWS
            return httpx.Response(200, json={"d": {"results": rows if skip == 0 else []}})
        if "fedlex" in url and "1233" in url:
            state["pdf"] += 1
            if state["pdf"] <= fail_pdf:
                raise httpx.ConnectTimeout("zu langsam", request=request)
            return httpx.Response(200, content=b"%PDF-1.7 Botschaft")
        if "fedlex" in url:
            return httpx.Response(404, text="nicht gefunden")
        return httpx.Response(500)

    return httpx.MockTransport(handler)


class FakeClient:
    """Gemocktes Modell: schreibt, übersetzt und prüft. verdicts: (Sprache, Bezeichnung) ->
    Urteil, sonst ok."""

    def __init__(self, verdicts: dict[tuple[str, str], str] | None = None):
        self.calls: list[tuple[str, str, str, str]] = []
        self.verdicts = verdicts or {}

    def complete_json(self, model, system, user, schema, schema_name, validate, attempts=2):
        self.calls.append((model.key, schema_name, system, user))
        usage = Usage(input_tokens=1000, output_tokens=100, calls=1)
        if schema_name in ("probe_check", "probe_check_translation"):
            lang = "de"
            if schema_name == "probe_check_translation":
                lang = "fr" if "Französisch" in system else "it"
            items = re.findall(r"^Satz (s\d+) \((.*?)\):", user, flags=re.M)
            data = {
                "sentences": [
                    {
                        "id": i,
                        "reason": "kurz",
                        "verdict": self.verdicts.get((lang, label), "ok"),
                        "words": "" if self.verdicts.get((lang, label), "ok") == "ok" else "mois",
                    }
                    for i, label in items
                ]
            }
        elif schema_name == "probe_translation":
            ids = re.search(r"^Zu übersetzen: (.*)$", user, flags=re.M).group(1).split(", ")
            texts = {
                "fr": "La majorité voulait limiter l'examen à 12 mois : une minorité non !",
                "it": "La maggioranza voleva limitare l'esame a 12 mesi.",
            }
            data = {
                "sentences": [
                    {
                        "id": i,
                        "text": texts[i[:2]] if ".artikel." in i else f"Testo {i[:2]}.",
                    }
                    for i in ids
                ]
            }
        elif "Artikel: Art. 2a" in user:
            data = {
                "sentence": "Die Mehrheit wollte die Prüfung auf 12 Monate befristen, eine "
                "Minderheit nicht.",
                "quotes": ["Die Mehrheit will die Prüfung auf 12 Monate"],
            }
        elif "Artikel:" in user:
            data = {"sentence": "Ein Antrag wollte 30 Franken.", "quotes": ["steht nirgends"]}
        else:
            data = {"sentence": "Die Vorlage regelt Prüfungen.", "quotes": ["will nicht eintreten"]}
        validate(data)
        return data, usage

    def close(self):
        pass


SLEEPS: list[float] = []


@pytest.fixture
def snaps(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "pdf_text", lambda path, timeout, last_page=None: BOTSCHAFT_TEXT)
    SLEEPS.clear()
    monkeypatch.setattr(V.time, "sleep", SLEEPS.append)  # Pausen zwischen Versuchen
    return [_with_languages(snapshot(tmp_path)), sr_snapshot(tmp_path)]


def _run(snaps, tmp_path, client, content=None, sessions=None):
    out = tmp_path / "probe"
    content = content or tmp_path / "content" / "vorlagen"
    if not (out / "raw").exists():
        with httpx.Client(transport=transport([], fail_pdf=1)) as http:
            V.run_probe(
                SETTINGS, sessions, [NUMBER], out, content=content, snapshots=snaps, http=http,
                fetch_only=True,
            )  # fmt: skip
    writer, _ = V.probe_models(SETTINGS, CFG)
    result = V.run_probe(
        SETTINGS, sessions, [NUMBER], out, content=content, snapshots=snaps, offline=True,
        clients={writer.endpoint.name: client}, today="2026-12-20",
    )  # fmt: skip
    return result, content


def test_raw_store_retries_and_refetches_failed(tmp_path):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            raise httpx.ConnectTimeout("zu langsam", request=request)
        if calls["n"] == 3:
            return httpx.Response(503)
        return httpx.Response(200, content=b"%PDF-1.7 x")

    sleeps: list[float] = []
    cfg = {**CFG, "fedlex": {**CFG["fedlex"], "attempts": 3}}
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        store = V.RawStore.from_config(tmp_path, http, cfg)
        store.sleep = sleeps.append
        path, meta = store.get_file("a.pdf", "https://fedlex.test/a.pdf")
        assert path is None and meta["status"] == 503 and meta["attempts"] == 3
        assert sleeps == [10.0, 30.0]
        # Gescheiterte Angaben gelten nicht als Ergebnis: neuer Abruf, jetzt mit PDF
        path, meta = store.get_file("a.pdf", "https://fedlex.test/a.pdf")
        assert path is not None and meta["status"] == 200 and meta["attempts"] == 1
        # Danach aus der Ablage, ohne Abruf
        store.get_file("a.pdf", "https://fedlex.test/a.pdf")
        assert calls["n"] == 4
    # 404 ist ein Ergebnis: kein zweiter Versuch, auch nicht beim nächsten Aufruf
    hits = {"n": 0}

    def missing(request: httpx.Request) -> httpx.Response:
        hits["n"] += 1
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(missing)) as http:
        store = V.RawStore.from_config(tmp_path / "b", http, CFG)
        store.sleep = sleeps.append
        assert store.get_file("b.pdf", "https://fedlex.test/b.pdf")[0] is None
        assert store.get_file("b.pdf", "https://fedlex.test/b.pdf")[1]["status"] == 404
        assert hits["n"] == 1


def test_sessions_merge_articles_across_councils(snaps, tmp_path):
    votes, _ = V.load_votes(snaps)
    # Gleiche Nummer in zwei Räten und Sessionen: zwei Abstimmungen
    assert ("sr", SR_SESSION, 5002) in votes and ("nr", SESSION, 5002) in votes
    rows = SR_ROWS + ROWS
    segments, assigned, _ = V.build_segments(rows, None, votes, NUMBER, CFG, masker())
    assert segments[assigned[("sr", SR_SESSION, 5002)]].council == "sr"
    assert assigned[("sr", SR_SESSION, 5002)] != assigned[("nr", SESSION, 5002)]
    positions, _ = V.group_votes(votes, NUMBER, assigned, CFG)
    art = next(p for p in positions[1] if p.key == "Art. 2a")
    assert [V.vote_key(v) for v in art.votes] == [
        ("sr", SR_SESSION, 5002),
        ("nr", SESSION, 5002),
        ("nr", SESSION, 5003),
    ]
    motions = V.select_motions(art, segments, CFG)
    labels = [(m.label, m.where) for m in motions]
    assert ("Antrag der Kommission", "Ständerat, 2026-09-15") in labels
    assert ("Antrag der Mehrheit", "Nationalrat, 2026-12-02") in labels
    # Nur eine Session: der Ständerat fehlt
    only, _ = V.load_votes(snaps, SESSION)
    assert {k[0] for k in only} == {"nr"}
    # Erlass vor dem Artikel einheitlich
    assert V.article_of("Anhang 1 – PRÜFG Art. 3", CFG)[0] == "Anhang 1 - PRÜFG Art. 3"
    assert V.article_of("Anhang 1 -PRÜFG Art. 3", CFG)[0] == "Anhang 1 - PRÜFG Art. 3"


def test_translation_rules_and_typography():
    de = "Die Mehrheit wollte 12 Monate und acht Tage."
    ok = V.translation_findings(de, "La majorité voulait 12 mois et huit jours.", "fr",
                                SETTINGS, CFG, masker())  # fmt: skip
    assert ok == []
    bad = V.translation_findings(de, "La majorité voulait 18 mois [Name].", "fr", SETTINGS, CFG,
                                 masker())  # fmt: skip
    assert {f["check"]: f["level"] for f in bad} == {
        "numbers_differ_between_languages": "fail",
        "name_mask": "fail",
    }
    assert all(f["lang"] == "fr" for f in bad)
    assert V.translation_findings(de, " ", "it", SETTINGS, CFG, masker())[0]["check"] == (
        "missing_translation"
    )
    assert V.french_spacing("Il dit : «oui» ? Puis ; fin! 14:30 :") == (
        "Il dit\u202f: «\u202foui\u202f»\u202f? Puis\u202f; fin\u202f! 14:30\u202f:"
    )
    # Stufe der KI-Prüfung nach release
    assert V.ai_level("contradiction", "de", CFG) == "fail"
    assert V.ai_level("contradiction", "fr", CFG) == "warn"
    switched = {**CFG, "release": {**CFG["release"], "blocking_languages": ["de", "fr"]}}
    assert V.ai_level("new_fact", "fr", switched) == "fail"


def test_content_written_released_and_exported(snaps, tmp_path):
    client = FakeClient({("fr", "Art. 2a"): "contradiction"})
    result, content = _run(snaps, tmp_path, client)
    assert result.error is None and not result.stopped
    assert SLEEPS == [10.0]  # Botschaft: ein Netzfehler, dann geladen
    path = content / f"{BID}.yaml"
    assert result.content == [path]
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Kurzbeschriebe zu Vorlagen")
    for name in ("Muster", "Musterli", "Beispielsprecherin", "Paula", "SDA"):
        assert name not in text, name
    record = yaml.safe_load(text)
    assert V.content_problems(record, CFG, path.name) == []
    assert list(record) == list(V.CONTENT_ORDER)
    assert record["title"] == {
        "de": "Testgesetz. Änderung",
        "fr": TITLES["fr"][0],
        "it": TITLES["it"][0],
    }
    assert record["review"] == V.new_review()
    gen = record["generated"]
    assert gen["configVersion"] == "0.24.0" and gen["promptVersion"] == "4"
    assert gen["date"] == "2026-12-20" and gen["writer"]["key"] == "gemma-4-31b"
    assert [(s["council"], s["session"]) for s in gen["sessions"]] == [
        ("sr", SR_SESSION),
        ("nr", SESSION),
    ]
    src = record["sources"]
    assert src["botschaft"]["bbl"] == "BBl 2026 1233" and src["botschaft"]["found"]
    assert {x["subjectId"] for x in src["bulletin"]} == {800, 900}
    assert all(x["url"].startswith("https://www.parlament.ch/") for x in src["bulletin"])
    # 800: alle Zeilen im Ständerat am selben Tag; 900: eine Zeile ohne Rat, darum keine Felder
    debates = {x["subjectId"]: x for x in src["bulletin"]}
    assert (debates[800]["council"], debates[800]["date"]) == ("sr", "2026-09-15")
    assert set(debates[900]) == {"subjectId", "url", "downloadedAt"}
    assert src["business"]["url"].startswith("https://www.parlament.ch/")
    (draft,) = record["drafts"]
    assert draft["title"]["fr"] == TITLES["fr"][1]
    assert draft["sentence"]["status"] == "ok"
    arts = {a["key"]: a for a in draft["articles"]}
    art = arts["Art. 2a"]
    assert art["votes"][0] == {"council": "sr", "session": SR_SESSION, "voteNumber": 5002,
                               "voteId": "201"}  # fmt: skip
    s = art["sentence"]
    assert s["texts"]["fr"] == (
        "La majorité voulait limiter l'examen à 12 mois\u202f: une minorité non\u202f!"
    )
    assert s["texts"]["it"].startswith("La maggioranza")
    # KI-Befund in fr: nur Hinweis
    assert s["status"] == "warn" and s["ai"]["fr"]["verdict"] == "contradiction"
    assert {(f["check"], f["lang"], f["level"]) for f in s["findings"]} == {
        ("ai_contradiction", "fr", "warn")
    }
    # Regel-fail in de: nicht übersetzt, gesperrt, bleibt in der Datei
    bad = arts["Anhang 1 - PRÜFG Art. 3"]["sentence"]
    assert bad["status"] == "fail" and bad["texts"]["fr"] == ""
    assert ("missing_translation", "fr") in {(f["check"], f["lang"]) for f in bad["findings"]}
    assert arts["Art. 9"]["sentence"] is None and arts["Art. 9"]["open"]
    # Aufträge: Anträge beider Räte, Übersetzung mit translate.md, Prüfung pro Sprache
    art_call = next(u for _, n, _, u in client.calls if n == "probe_artikel" and "Art. 2a" in u)
    assert "[Antrag der Kommission] (Ständerat, 2026-09-15, zu Art. 2a)" in art_call
    assert "(Nationalrat, 2026-12-02, zu Art. 2a)" in art_call
    tr = [(s_, u) for _, n, s_, u in client.calls if n == "probe_translation"]
    assert len(tr) == 2 and "Zielsprache: Französisch" in tr[0][0]
    assert "Vorlage 1: Loi fédérale sur les examens (LEx)" in tr[0][1]
    assert "Anhang 1" not in tr[0][1].split("Deutsche Sätze:")[1]  # fail in de: nicht übersetzt
    assert {n for _, n, _, _ in client.calls} >= {"probe_check", "probe_check_translation"}
    assert len(json.loads((tmp_path / "probe" / f"{NUMBER}.json").read_text())["drafts"]) == 1

    # Export: nur freigegebene Sätze, mit Quelle und Kennzeichnung KI
    exported, reason = export_texts.export_vorlagen(
        record, CFG, {"gemma-4-31b": "Gemma"}, "ab" * 32
    )
    assert reason == "" and exported["ai"] is True and exported["fileHash"] == "ab" * 6
    (d,) = exported["drafts"]
    assert d["sentence"]["de"] == "Die Vorlage regelt Prüfungen." and d["title"]["it"]
    assert [a["key"] for a in d["articles"]] == ["Art. 2a"]
    assert d["articles"][0]["sentence"]["status"] == "warn"
    assert d["articles"][0]["votes"][0]["voteId"] == "201"
    assert exported["generated"]["label"] == "Gemma"
    kinds = [(x["kind"], x["draft"]) for x in exported["source"]["fedlex"]]
    assert kinds == [("botschaft", None), ("entwurf", 1)]
    assert exported["source"]["downloadedAt"]
    hits = ExportSchema().validate(exported, ExportSchema().objects["BusinessVorlagen"])
    assert hits.items == {}
    # Umschalten ohne Code: fr sperrt jetzt auch
    switched = {**CFG, "release": {**CFG["release"], "blocking_languages": ["de", "fr"]}}
    again, _ = export_texts.export_vorlagen(record, switched)
    assert again["drafts"][0]["articles"] == []
    # Abgelehnt: nichts
    rejected = {**record, "review": {**record["review"], "status": "rejected"}}
    assert export_texts.export_vorlagen(rejected, CFG) == (None, "Review rejected")
    # Marke im Text sperrt immer
    marked = json.loads(json.dumps(record))
    marked["drafts"][0]["sentence"]["texts"]["it"] = "Testo [Name]."
    assert V.sentence_release(marked["drafts"][0]["sentence"], CFG) is None


def _debate_row(council="N", day="20261202", session=SESSION, kind=1) -> dict:
    return {
        "IdSubject": "900",
        "IdSession": str(session),
        "Type": kind,
        "MeetingCouncilAbbreviation": council,
        "MeetingDate": day,
    }


@pytest.mark.parametrize(
    ("other", "sessions", "expected"),
    [
        (_debate_row(kind=2), None, {900: {"council": "nr", "date": "2026-12-02"}}),
        (_debate_row(council="S"), None, {}),
        (_debate_row(day="20261203"), None, {}),
        (_debate_row(kind=9, day="20261203"), None, {}),  # jeder Type zählt
        (_debate_row(council=""), None, {}),
        (_debate_row(council="V"), None, {}),
        (_debate_row(day=""), None, {}),
        # Zeilen aus einer Session ausserhalb des Laufs zählen nicht
        (
            _debate_row("S", "20260915", SR_SESSION),
            [SESSION],
            {900: {"council": "nr", "date": "2026-12-02"}},
        ),
        (_debate_row("S", "20260915", SR_SESSION), [SR_SESSION, SESSION], {}),
    ],
)
def test_subject_meetings(other, sessions, expected):
    assert V.subject_meetings([_debate_row(), other], sessions, CFG) == expected


def test_subject_meetings_invalid_everywhere():
    for bad in (_debate_row(council="V"), _debate_row(day="20261399"), _debate_row(day="")):
        assert V.subject_meetings([bad, bad], None, CFG) == {}


def _export_debate(**extra) -> dict:
    sentence = {"status": "ok", "texts": {"de": "a", "fr": "b", "it": "c"}, "findings": []}
    record = {
        "review": V.new_review(),
        "drafts": [{"number": 1, "sentence": sentence, "articles": []}],
        "sources": {"bulletin": [{"subjectId": 900, "url": "u", "downloadedAt": "t", **extra}]},
    }
    exported, reason = export_texts.export_vorlagen(record, CFG)
    assert reason == ""
    (debate,) = exported["source"]["bulletin"]
    return debate


def test_export_debate_council_and_date():
    old = {"url": "u", "downloadedAt": "t"}
    assert _export_debate() == old  # ältere Datei: Schlüssel fehlen, nicht null
    both = {"council": "nr", "date": "2026-12-02"}
    assert _export_debate(**both) == old | both
    # YAML liest ein Datum ohne Anführungszeichen als date
    assert _export_debate(council="nr", date=date(2026, 12, 2)) == old | both
    for bad in (
        {"council": "nr"},
        {"date": "2026-12-02"},
        {"council": None, "date": None},
        {"council": "vbv", "date": "2026-12-02"},
        {"council": "nr", "date": "2026-02-30"},
        {"council": "nr", "date": "20261202"},
    ):
        assert _export_debate(**bad) == old, bad


def test_content_with_hand_review_is_kept(snaps, tmp_path):
    _, content = _run(snaps, tmp_path, FakeClient())
    path = content / f"{BID}.yaml"
    record = yaml.safe_load(path.read_text(encoding="utf-8"))
    record["review"]["languages"] = ["de"]
    path.write_text(V.dump_content(record), encoding="utf-8")
    before = path.read_bytes()
    result, _ = _run(snaps, tmp_path, FakeClient(), content=content)
    assert result.kept == [path] and result.content == [] and path.read_bytes() == before


def test_attach_only_in_session_reports(snaps, tmp_path):
    _, content = _run(snaps, tmp_path, FakeClient())
    empty = tmp_path / "businesses"
    empty.mkdir()
    texts = export_texts.BusinessTexts.load([], content=empty, vorlagen=content)
    assert set(texts.vorlagen) == {BID}
    report = {"businesses": {str(BID): {"id": BID}, "1": {"id": 1}}}
    texts.attach(report)
    assert report["businesses"][str(BID)]["vorlagen"]["drafts"]
    assert "vorlagen" not in report["businesses"]["1"]
    compact = {"businesses": {str(BID): {"id": BID}}}
    texts.attach(compact, compact=True)
    assert "vorlagen" not in compact["businesses"][str(BID)]


def test_estimate_with_translation(snaps, tmp_path):
    out = tmp_path / "probe-schaetzung"
    with httpx.Client(transport=transport([])) as http:
        plain = V.run_probe(SETTINGS, None, [NUMBER], out, snapshots=snaps, http=http,
                            dry_run=True)  # fmt: skip
        full = V.run_probe(SETTINGS, None, [NUMBER], out, snapshots=snaps, http=http,
                           dry_run=True, content=tmp_path / "c")  # fmt: skip
    a, b = plain.estimate[NUMBER], full.estimate[NUMBER]
    assert b["expectedChf"] > a["expectedChf"] and b["worstCaseChf"] > a["worstCaseChf"]
    assert not (tmp_path / "c").exists()  # Schätzung schreibt keine Inhalte
    summary = (out / "zusammenfassung.md").read_text(encoding="utf-8")
    assert "Sessionen 5215, 5216" in summary and "Deckel CHF 1.00" in summary


def test_config_content_cap_and_release():
    assert float(CFG["content"]["max_chf"]) == 1.0
    assert CFG["content"]["folder"] == "content/vorlagen"
    assert CFG["release"]["blocking_kinds"] == ["contradiction", "new_fact"]
    assert CFG["release"]["blocking_languages"] == ["de"]
    assert CFG["levels"]["name_mask"] == "fail" and CFG["levels"]["person_name"] == "warn"
    assert "check_vorlage_translation" in V.load_prompts()
    assert FAHNE  # Fixture aus dem Probelauf, hier über ROWS genutzt


def test_sentence_without_ai_check_is_blocked():
    """Deutscher Satz ohne Urteil der KI-Prüfung (Fehler oder Kostendeckel): sperrt."""
    s = {
        "text": "Die Vorlage regelt Prüfungen.",
        "quotes": [{"text": "regelt Prüfungen", "source": "botschaft"}],
        "findings": [],
        "translations": {"fr": "Le projet règle les examens.", "it": "Il progetto regola."},
    }
    out = V.content_sentence(s, CFG)
    assert ("missing_ai_check", "de", "fail") in {
        (f["check"], f["lang"], f["level"]) for f in out["findings"]
    }
    assert out["status"] == "fail" and V.sentence_release(out, CFG) is None
    checked = V.content_sentence(s | {"ai": {"verdict": "ok", "reason": "", "words": ""}}, CFG)
    assert checked["status"] == "ok" and V.sentence_release(checked, CFG) == "ok"
    # Ohne Satz (kein Auftrag oder offen): nichts
    assert V.content_sentence({"open": "keine Quelle"}, CFG) is None
