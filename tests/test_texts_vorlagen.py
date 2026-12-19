"""Probelauf Kurzbeschrieb Vorlagen (`python -m pipeline.texts vorlagen-probe`, config/texts.yaml
0.21.0, docs/texte.md «Probelauf Kurzbeschrieb Vorlagen»). Ohne Netz: Bulletin und Fedlex über
httpx.MockTransport, Modelle gemockt. Erfundene Namen und Geschäfte."""

import json
import re
from pathlib import Path

import httpx
import pytest

from pipeline.texts import vorlagen as V
from pipeline.texts.budget import Budget
from pipeline.texts.llm import Usage
from pipeline.texts.settings import load_text_settings

SETTINGS = load_text_settings()
CFG = V.probe_config(SETTINGS)
NUMBER = "26.999"
SESSION = 5216
STAMP = "20261219T060000Z"


def vote(vid: int, number: int, draft: int, subject: str, yes: str, no: str, start: str) -> dict:
    return {
        "id": vid,
        "number": number,
        "subject": subject,
        "meaningYes": yes,
        "meaningNo": no,
        "start": start,
        "draft": {"number": draft, "title": ""},
        "business": {"id": 20269999, "number": NUMBER, "title": "Testgesetz. Änderung"},
        "result": {"+": 101, "-": 80, "0": 5, "E": 2},
    }


VOTES = [
    # id und number verschieden: VoteId im Bulletin ist number, nicht id
    vote(101, 5001, 1, "Eintreten", "Eintreten", "Nichteintreten", "2026-12-02T09:00:00"),
    vote(
        102,
        5002,
        1,
        "Art. 2a Abs. 1",
        "Antrag der Mehrheit",
        "Antrag der Minderheit I Musterli",
        "2026-12-02T10:00:00",
    ),
    vote(
        103,
        5003,
        1,
        "Art. 2a Abs. 2",
        "Antrag der Mehrheit",
        "Antrag Muster",
        "2026-12-02T10:01:00",
    ),
    vote(
        104,
        5004,
        1,
        "Anhang 1 - PRÜFG Art. 3",
        "Antrag der Mehrheit",
        "Antrag der Minderheit II",
        "2026-12-02T11:00:00",
    ),
    # Lockvogel: id 5002 (wie eine VoteId), aber number 9999
    vote(5002, 9999, 1, "Art. 9", "Ja", "Nein", "2026-12-03T10:00:00"),
]

BUSINESS = {
    "id": 20269999,
    "number": NUMBER,
    "title": "Testgesetz. Änderung",
    "businessSummary": {"proceedings": "<p>SDA: Nationalrätin Muster sagte etwas.</p>"},
    "drafts": [
        {
            "number": 1,
            "title": "Bundesgesetz über Prüfungen (Prüfgesetz, PRÜFG)",
            "texts": {
                "references": [
                    {"type": {"key": "1331001"}, "year": "2026", "number": "1234"},
                ]
            },
        }
    ],
}


def snapshot(tmp_path: Path) -> Path:
    folder = tmp_path / "raw" / "parl_ws" / "nr" / f"session_{SESSION}" / STAMP
    (folder / "businesses").mkdir(parents=True)
    (folder / "votings").mkdir()
    env = {"url": "https://ws.parl.ch/test", "downloaded_at": "2026-12-19T06:00:00+00:00"}
    (folder / "votes_de_p000.json").write_text(
        json.dumps({**env, "payload": {"content": VOTES}}), encoding="utf-8"
    )
    (folder / "businesses" / "20269999_de.json").write_text(
        json.dumps({**env, "payload": BUSINESS}), encoding="utf-8"
    )
    member = {"firstName": "Erika", "lastName": "Muster"}
    other = {"firstName": "Hans", "lastName": "Musterli"}
    (folder / "votings" / "5002_p000.json").write_text(
        json.dumps(
            {**env, "payload": {"content": [{"assemblyMember": member}, {"assemblyMember": other}]}}
        ),
        encoding="utf-8",
    )
    return folder


def row(
    i: int,
    kind: int,
    text: str = "",
    vote_id: int | None = None,
    session: str = "5216",
    council: str = "N",
    sort: int | None = None,
) -> dict:
    return {
        "ID": str(i),
        "IdSubject": "900",
        "IdSession": session,
        "Type": kind,
        "VoteId": str(vote_id) if vote_id else None,
        "Text": text,
        "MeetingDate": "20261202",
        "SortOrder": sort if sort is not None else i,
        "MeetingCouncilAbbreviation": council,
        "VoteBusinessShortNumber": NUMBER,
        # Sprecherfelder: gehen nie ans Modell
        "SpeakerFirstName": "Paula",
        "SpeakerLastName": "Beispielsprecherin",
        "SpeakerFullName": "Beispielsprecherin Paula",
    }


ROWS = [
    row(1, 1, "<pd_text><p>Frau Kollegin Muster will nicht eintreten.[NB]</p></pd_text>"),
    row(2, 2, "<p>Abstimmung 101 Stimmen</p>", 5001),
    row(3, 1, "<p>Zu Art. 2a: Die Mehrheit will die Prüfung auf 12 Monate befristen.</p>"),
    row(4, 1, "<p>Die Minderheit I will keine Befristung der Prüfung vorsehen.</p>"),
    row(5, 2, "", 5002),
    row(6, 2, "", 5003),  # direkt danach: dasselbe Segment
    row(7, 1, "<p>Zu Anhang 1: Die Minderheit II will die Gebühr streichen.</p>"),
    row(8, 2, "", 5004),
    row(11, 2, "", 5004, council=""),  # ohne Rat: keine Zuordnung (Nummern pro Rat)
    row(9, 1, "<p>Andere Session.</p>", session="5215"),
    row(10, 2, "", 7777),  # keine Abstimmung in den Rohdaten
]

PDF_TEXT = """Bundesgesetz über Prüfungen
Art. 1             Gegenstand
1 Dieses Gesetz regelt Prüfungen.
Art. 2a            Befristung
Die Prüfung dauert höchstens 12 Monate.
Anhang 1
Änderung des PRÜFG
Art. 3             Gebühren
Für Prüfungen wird eine Gebühr erhoben.
"""


def transport(log: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        log.append(str(request.url))
        url = str(request.url)
        skip = int(request.url.params.get("$skip", "0"))
        if "SubjectBusiness" in url:
            subjects = [{"IdSubject": "900"}] if skip == 0 else []
            return httpx.Response(200, json={"d": {"results": subjects}})
        if "Transcript" in url:
            return httpx.Response(200, json={"d": {"results": ROWS if skip == 0 else []}})
        if "fedlex" in url:
            return httpx.Response(404, text="nicht gefunden")
        return httpx.Response(500)

    return httpx.MockTransport(handler)


class FakeClient:
    """Gemocktes Modell: schreibt einen Satz mit Zitat aus dem Auszug, prüft alles als ok bis
    auf s2 (Hinweis)."""

    def __init__(self, tokens: tuple[int, int] = (1000, 100)):
        self.calls: list[tuple[str, str, str]] = []
        self.tokens = tokens

    def complete_json(self, model, system, user, schema, schema_name, validate, attempts=2):
        self.calls.append((model.key, schema_name, user))
        usage = Usage(input_tokens=self.tokens[0], output_tokens=self.tokens[1], calls=1)
        if schema_name == "probe_check":
            ids = re.findall(r"^Satz (s\d+)", user, flags=re.M)
            data = {
                "sentences": [
                    {
                        "id": i,
                        "reason": "passt",
                        "verdict": "new_fact" if i == "s2" else "ok",
                        "words": "befristen" if i == "s2" else "",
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
            data = {
                "sentence": "Eine Minderheit wollte 30 Franken Gebühr, der Antrag wurde "
                "angenommen.",
                "quotes": ["kein solches Zitat im Auszug"],
            }
        else:
            data = {"sentence": "Die Vorlage regelt Prüfungen.", "quotes": ["will nicht eintreten"]}
        validate(data)
        return data, usage

    def close(self):
        pass


@pytest.fixture
def raw(tmp_path):
    return snapshot(tmp_path)


def masker():
    return V.NameMask.build(
        {"Muster", "Musterli", "Beispielsprecherin"}, {"Erika Muster", "Muster Erika"}, CFG
    )


def test_segments_vote_number_and_shared_segment(raw):
    votes, _ = V.load_votes([raw], SESSION)
    segments, assigned, unmatched = V.build_segments(ROWS, SESSION, votes, NUMBER, CFG, masker())
    # VoteId = vote.number: 5002 trifft die Abstimmung mit number 5002, nicht die mit id 5002
    assert assigned[("nr", 5002)] == assigned[("nr", 5003)]  # direkt nacheinander
    assert ("nr", 9999) not in assigned
    assert assigned[("nr", 5001)] != assigned[("nr", 5002)] != assigned[("nr", 5004)]
    assert unmatched == 2  # VoteId 7777 und Zeile ohne Rat
    seg = segments[assigned[("nr", 5002)]]
    assert len(seg.speeches) == 2 and "12 Monate" in seg.speeches[0]
    first = segments[assigned[("nr", 5001)]].speeches[0]
    assert "Muster" not in first and "[Name]" in first and "[NB]" not in first
    assert not any("Andere Session" in s for x in segments for s in x.speeches)


def test_article_keys_and_grouping(raw):
    assert V.article_of("Anhang 1 - BHÜG Art. 1 Abs. 2", CFG) == (
        "Anhang 1 - BHÜG Art. 1",
        "Anhang 1 - BHÜG",
        "1",
    )
    assert V.article_of("Art. 8c  Abs. 2", CFG) == ("Art. 8c", "", "8c")
    assert V.article_of("Ersatz von Ausdrücken", CFG) == ("Ersatz von Ausdrücken", "", None)
    votes, _ = V.load_votes([raw], SESSION)
    _, assigned, _ = V.build_segments(ROWS, SESSION, votes, NUMBER, CFG, masker())
    positions, others = V.group_votes(votes, NUMBER, assigned, CFG)
    keys = [p.key for p in positions[1]]
    assert keys == ["Art. 2a", "Anhang 1 - PRÜFG Art. 3", "Art. 9"]
    assert len(positions[1][0].votes) == 2  # zwei Abstimmungen zum selben Artikel
    assert [v["subject"] for v in others[1]] == ["Eintreten"]


def test_draft_articles_with_law():
    articles, lines = V.parse_articles(PDF_TEXT, CFG)
    assert [(a.number, a.heading) for a in articles] == [
        ("1", "Gegenstand"),
        ("2a", "Befristung"),
        ("3", "Gebühren"),
    ]
    assert V.find_article(articles, lines, "", "2a", CFG).heading == "Befristung"
    assert V.find_article(articles, lines, "Anhang 1 - PRÜFG", "3", CFG).heading == "Gebühren"
    assert V.find_article(articles, lines, "Anhang 1 - FEHLTG", "3", CFG) is None


def test_pack_caps_and_prefers_mentions():
    cfg = {**CFG, "segment": {**CFG["segment"], "max_speech_chars": 50}}
    speeches = ["a " * 40, "Zu Art. 7 etwas.", "b " * 40, "c " * 10]
    p = V.pack(speeches, cfg, 80, "end", [re.compile(r"\bArt\.\s*7\b")])
    assert p.chars_sent <= 80 and "Art. 7" in p.text and p.speeches_sent < 4
    assert p.text.index("Art. 7") < p.text.index("c c")  # Folge der Beratung


def test_rule_findings_numbers_quotes_results():
    sources = {"beratung": "Die Mehrheit will 12 Monate.", "entwurf": ""}
    f, placed = V.rule_findings(
        "artikel",
        "Die Mehrheit wollte 12 Monate.",
        ["Die Mehrheit will 12 Monate."],
        sources,
        SETTINGS,
        CFG,
        masker(),
    )
    assert f == [] and placed[0]["source"] == "beratung"
    f, _ = V.rule_findings(
        "artikel",
        "Muster wollte 30 Monate, der Antrag wurde angenommen.",
        ["steht nirgends"],
        sources,
        SETTINGS,
        CFG,
        masker(),
    )
    checks = {x["check"] for x in f}
    assert {"number_not_in_source", "quote_not_found", "result_statement", "person_name"} <= checks
    assert all("Muster" not in x["detail"] for x in f)


def test_cost_cap_stops_before_exceeding():
    _, checker = V.probe_models(SETTINGS, CFG)
    writer, _ = V.probe_models(SETTINGS, CFG)
    client = FakeClient(tokens=(20000, 1000))  # je Aufruf CHF 0.0044 beim Schreiber
    budget = Budget(0.02, 0.0)
    runner = V.Runner(budget, {writer.endpoint.name: client})
    call = V.Call("write", "System", "Artikel: Art. 2a")
    done = 0
    with pytest.raises(V.Stop):
        for _ in range(100):
            runner.ask(writer, call, V.WRITE_SCHEMA, "probe_artikel", V._validate_write(2))
            done += 1
    assert 1 <= done < 100 and budget.spent < 0.02 and budget.reached


def test_run_offline_mocked_writes_only_out(raw, tmp_path):
    log: list[str] = []
    out = tmp_path / "probe"
    with httpx.Client(transport=transport(log)) as http:
        fetched = V.run_probe(
            SETTINGS, SESSION, [NUMBER], out, snapshots=[raw], http=http, fetch_only=True
        )
    assert fetched.estimate[NUMBER]["articles"] == 3
    assert any("SubjectBusiness" in u for u in log) and any(
        httpx.URL(u).params.get("$skip") == "0" for u in log
    )
    n_requests = len(log)
    # Modellschritt ohne Netz: Rohdaten aus <out>/raw
    client = FakeClient()
    writer, _ = V.probe_models(SETTINGS, CFG)
    result = V.run_probe(
        SETTINGS,
        SESSION,
        [NUMBER],
        out,
        snapshots=[raw],
        offline=True,
        clients={writer.endpoint.name: client},
    )
    assert len(log) == n_requests and result.error is None and not result.stopped
    data = json.loads((out / f"{NUMBER}.json").read_text(encoding="utf-8"))
    md = (out / f"{NUMBER}.md").read_text(encoding="utf-8")
    everything = json.dumps(data, ensure_ascii=False) + md
    for name in ("Muster", "Musterli", "Beispielsprecherin", "Paula", "SDA"):
        assert name not in everything, name
    # Nie an das Modell: Sprecherfelder, SDA-Meldungen, Ergebnis der Abstimmung
    prompts = " ".join(u for _, _, u in client.calls)
    assert "Beispielsprecherin" not in prompts and "SDA" not in prompts and "101" not in prompts
    (draft,) = data["drafts"]
    assert draft["pdf"]["found"] is False and draft["pdf"]["status"] == 404
    assert draft["sentence"]["status"] == "ok"
    art = {a["label"]: a for a in draft["articles"]}
    s = art["Art. 2a"]["sentence"]
    assert s["quotes"][0]["source"] == "beratung"
    assert s["ai"]["verdict"] in ("ok", "new_fact")
    assert art["Art. 2a"]["votes"][0]["result"] == {"+": 101, "-": 80, "0": 5}
    bad = art["Anhang 1 - PRÜFG Art. 3"]["sentence"]
    assert bad["status"] == "fail"
    assert {"number_not_in_source", "quote_not_found", "result_statement"} <= {
        f["check"] for f in bad["findings"]
    }
    # Ohne Beratung und ohne Entwurfstext kein Auftrag (keine Kosten)
    assert art["Art. 9"]["sentence"] == {"open": "ohne Beratung und ohne Text im Entwurf"}
    assert sum(1 for _, name, _ in client.calls if name == "probe_artikel") == 2
    assert "Ergebnis Ja 101, Nein 80, Enthaltung 5" in md
    assert data["cost"]["chf"] > 0 and data["configVersion"] == SETTINGS.version
    assert sorted(p.name for p in out.iterdir()) == [
        f"{NUMBER}.json",
        f"{NUMBER}.md",
        "raw",
        "zusammenfassung.md",
    ]
    raw_page = json.loads((out / "raw" / "bulletin" / "Transcript_900_p000.json").read_text())
    assert raw_page["payload"]["d"]["results"] == ROWS  # unverändert, mit URL und Datum
    assert raw_page["url"].startswith("https://ws.parlament.ch/odata.svc/Transcript")
    assert raw_page["downloaded_at"]


def test_offline_without_raw_fails(raw, tmp_path):
    with pytest.raises(V.ProbeError, match="offline"):
        V.run_probe(
            SETTINGS,
            SESSION,
            [NUMBER],
            tmp_path / "leer",
            snapshots=[raw],
            offline=True,
            dry_run=True,
        )


def test_config_and_prompts():
    assert SETTINGS.version == "0.21.0" and SETTINGS.prompt_version == "14"
    writer, checker = V.probe_models(SETTINGS, CFG)
    assert writer.key == "gemma-4-31b" and checker.key == "kimi-k2.6"
    assert float(CFG["max_chf"]) == 0.5
    prompts = V.load_prompts()
    assert all("proceedings" not in p for p in prompts.values())
    system = V.system_prompt("artikel", prompts, SETTINGS, CFG)
    assert "{{" not in system and "[Name]" in system


def test_workflow_dispatch_only_secrets_in_model_step():
    import yaml

    root = Path(__file__).resolve().parent.parent
    text = (root / ".github" / "workflows" / "vorlagen-probe.yml").read_text(encoding="utf-8")
    wf = yaml.safe_load(text)
    assert list(wf[True]) == ["workflow_dispatch"]
    assert set(wf[True]["workflow_dispatch"]["inputs"]) == {"session", "businesses"}
    assert wf["permissions"] == {"contents": "read"}
    for name, job in wf["jobs"].items():
        assert job["timeout-minutes"] <= 60 and "refs/heads/main" in job["if"], name
    steps = [s for job in wf["jobs"].values() for s in job["steps"]]
    with_secrets = [s["name"] for s in steps if "secrets." in json.dumps(s)]
    assert with_secrets == ["Sätze schreiben und prüfen (Infomaniak)"]
    model_step = next(s for s in steps if s.get("name") == with_secrets[0])
    assert "--offline" in model_step["run"]
    assert "content/businesses" not in json.dumps(wf["jobs"]["branch"])
    assert "texte/vorlagen-probe-$STAMP" in text and "gh pr" not in text
    assert "${{ inputs." not in json.dumps([s.get("run", "") for s in steps])
