"""Probelauf Kurzbeschrieb Vorlagen (`python -m pipeline.texts vorlagen-probe`, config/texts.yaml
0.21.0, Anträge, Botschaft und Prüfung mit Quelle seit 0.22.1, mehrere Sessionen seit 0.23.0,
docs/texte.md «Probelauf Kurzbeschrieb Vorlagen»). Ohne Netz: Bulletin und Fedlex über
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
            "number": 0,
            "title": "Testgesetz. Änderung",
            "texts": {
                "references": [
                    {
                        "type": {"key": "1331001"},
                        "year": "2026",
                        "number": "1233",
                        "title": "Botschaft vom 1. Mai 2026 zur Änderung des Testgesetzes",
                    },
                ]
            },
        },
        {
            "number": 1,
            "title": "Bundesgesetz über Prüfungen (Prüfgesetz, PRÜFG)",
            "texts": {
                "references": [
                    {"type": {"key": "1331001"}, "year": "2026", "number": "1234"},
                ]
            },
        },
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


# Fahne wie im Bulletin: Artikel-Kopf fett, Bezeichnung kursiv, Mitgliederliste in Klammern,
# Wortlaut, Trenner [VS], dann dasselbe auf Französisch (wird übersprungen)
FAHNE = (
    "<pd_text><p><b>Präsidentin</b>[GZ]</p>"
    "<p><b>Art. 2a </b>[GZ]</p>"
    "<p><i>Antrag der Mehrheit </i>[GZ]</p>"
    "<p>Die Prüfung dauert höchstens 12 Monate.</p>"
    "<p>[VS]</p>"
    "<p><i>Antrag der Minderheit I </i>[GZ]</p>"
    "<p>(Musterli, Muster Erika, Beispiel)[GZ]</p>"
    "<p><i>Abs. 1 </i>[GZ]</p>"
    "<p>Die Prüfung ist unbefristet.</p>"
    "<p>a.[NB]Sie endet mit dem Bericht.</p>"
    "<p>[VS]</p>"
    "<p><b>Art. 2a </b>[GZ]</p>"
    "<p><i>Proposition de la minorité I </i>[GZ]</p>"
    "<p>(Musterli, Muster Erika, Beispiel)[GZ]</p>"
    "<p>L'examen n'est pas limité.</p>"
    "<p>[VS]</p></pd_text>"
)
# Abstimmungszeile mit Einzelantrag: Wortlaut ja, Begründung als Beratung, Ergebnis nie
EINZEL = (
    "<pd_text><p><i>Antrag Muster</i>[GZ]</p>"
    "<p>Die Prüfung kann einmal um 6 Monate verlängert werden.</p>"
    "<p><i>Schriftliche Begründung </i>[GZ]</p>"
    "<p>Eine Verlängerung hilft kleinen Betrieben.</p>"
    "<p>[VS]</p>"
    "<p><i>Proposition Muster</i>[GZ]</p>"
    "<p>L'examen peut être prolongé.</p>"
    "<p>[VS]</p>"
    "<p><i>Abstimmung - Vote </i>[GZ]</p>"
    "<p>[NAM][GZ]</p>"
    "<p>Für den Antrag der Mehrheit ... 117 Stimmen[GZ]</p>"
    "<p>Für den Antrag Muster ... 64 Stimmen[GZ]</p>"
    "<p>(3 Enthaltungen)</p></pd_text>"
)

ROWS = [
    row(1, 1, "<pd_text><p>Frau Kollegin Muster will nicht eintreten.[NB]</p></pd_text>"),
    row(2, 2, "<p>Abstimmung 101 Stimmen</p>", 5001),
    row(3, 1, "<p>Zu Art. 2a: Die Mehrheit will die Prüfung auf 12 Monate befristen.</p>"),
    row(4, 1, "<p>Die Minderheit I will keine Befristung der Prüfung vorsehen.</p>"),
    row(12, 1, FAHNE, sort=4),  # nach Zeile 4 (gleiche SortOrder, höhere ID)
    row(5, 2, "", 5002),
    row(6, 2, EINZEL, 5003),  # direkt danach: dasselbe Segment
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
        if "fedlex" in url and "1233" in url:
            return httpx.Response(200, content=b"%PDF-1.7 Botschaft")  # Text: pdf_text gemockt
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


BOTSCHAFT_TEXT = """2026-0001                                              BBl 2026 1233
                                                       BBl 2026 1233
Übersicht

Mit dieser Vorlage sollen Prüfungen befristet wer-
den und eine Gebühr erhalten. Arbeits-
und Ruhezeiten bleiben.

Ausgangslage
Heute gibt es keine Frist.

2 / 40
                                                       BBl 2026 1233
Inhalt der Vorlage
Der Bundesrat schlägt eine Frist von 12 Monaten vor.

Inhaltsverzeichnis

Übersicht                                                       2
1 Ausgangslage                                                  4
"""


@pytest.fixture
def raw(tmp_path, monkeypatch):
    # pdftotext gemockt: Botschaft mit Übersicht, Entwürfe kommen nicht an (404)
    monkeypatch.setattr(V, "pdf_text", lambda path, timeout, last_page=None: BOTSCHAFT_TEXT)
    return snapshot(tmp_path)


def masker():
    return V.NameMask.build(
        {"Muster", "Musterli", "Beispielsprecherin"}, {"Erika Muster", "Muster Erika"}, CFG
    )


def test_segments_vote_number_and_shared_segment(raw):
    votes, _ = V.load_votes([raw], SESSION)
    segments, assigned, unmatched = V.build_segments(ROWS, SESSION, votes, NUMBER, CFG, masker())
    # VoteId = vote.number: 5002 trifft die Abstimmung mit number 5002, nicht die mit id 5002
    assert assigned[("nr", SESSION, 5002)] == assigned[("nr", SESSION, 5003)]  # direkt nacheinander
    assert ("nr", SESSION, 9999) not in assigned
    assert (
        assigned[("nr", SESSION, 5001)]
        != assigned[("nr", SESSION, 5002)]
        != assigned[("nr", SESSION, 5004)]
    )
    assert unmatched == 2  # VoteId 7777 und Zeile ohne Rat
    seg = segments[assigned[("nr", SESSION, 5002)]]
    assert len(seg.speeches) == 3 and "12 Monate" in seg.speeches[0]
    # Anträge aus der Fahne (Type 1) und aus der Abstimmungszeile (Type 2)
    assert [(m.kind, m.label, m.roman) for m in seg.motions] == [
        ("majority", "Antrag der Mehrheit", None),
        ("minority", "Antrag der Minderheit I", "I"),
        ("individual", "Einzelantrag", None),
    ]
    assert not any("Stimmen" in m.text or "Proposition" in m.text for m in seg.motions)
    first = segments[assigned[("nr", SESSION, 5001)]].speeches[0]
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
    draft = V.parse_draft(PDF_TEXT, CFG)
    assert [(a.number, a.heading) for a in draft.articles] == [
        ("1", "Gegenstand"),
        ("2a", "Befristung"),
        ("3", "Gebühren"),
    ]
    main, annex = V.Place(V.MAIN), V.Place("1")
    assert V.find_article(draft, "", "2a", [main], CFG).heading == "Befristung"
    assert V.find_article(draft, "Anhang 1 - PRÜFG", "3", [], CFG).heading == "Gebühren"
    assert V.find_article(draft, "Anhang 1 - FEHLTG", "3", [], CFG) is None
    # Ohne Erlass im Gegenstand entscheidet die Stelle im Bulletin, ohne Stelle keiner
    assert V.find_article(draft, "", "3", [annex], CFG).heading == "Gebühren"
    assert V.find_article(draft, "", "3", [main], CFG) is None
    assert V.find_article(draft, "", "3", [], CFG) is None


# Mantelerlass: derselbe Artikel in mehreren Erlassen, Änderungen ohne Sachüberschrift
MANTEL = """Bundesbeschluss über Prüfungen und Gebühren
Art. 1
Die Änderungen im Anhang werden angenommen.

2026-0001                                              BBl 2026 1234
Prüfungen und Gebühren. BB                             BBl 2026 1234
nach dem Abkommen

                                                              Anhang 1
                                                               (Art. 1)
Bundesgesetz
über die Aufsicht über Prüfungen
(Prüfungsaufsichtsgesetz, PAG)

vom …

Art. 2          Aufgaben der Aufsichts-
                behörde
1 Die Behörde prüft gestützt auf das Gesetz vom 3. März 200512 die Prüfungsorga-
nisationen.

2 / 9
Art. 47         Fortlaufende Prüfung
Die Behörde prüft laufend.

                                                              Anhang
Änderung anderer Erlasse

Die nachstehenden Erlasse werden wie folgt geändert:

1. Musterrechtsgesetz vom 3. März 20054

Art. 2 Abs. 3
3 Muster ist frei.

2. Hochschulgesetz vom 4. April 20066

Art. 47 Abs. 1bis
1bis Die Gebühr beträgt höchstens 30 Franken.

                                                              Anhang 2
Änderung des Gebührengesetzes (GebG)
I
Das Gebührengesetz vom 5. Mai 2007 wird wie folgt geändert:

Art. 2 Abs. 2ter
2ter Der Bundesrat regelt die Gebühr.
"""


def test_draft_article_only_from_the_right_act():
    draft = V.parse_draft(MANTEL, CFG)
    assert [(a.place.annex, a.place.ziffer) for a in draft.acts] == [
        (V.MAIN, None),
        ("1", None),
        ("1", None),
        ("1", "1"),
        ("1", "2"),
        ("2", None),
    ]

    def find(law, number, *places):
        a = V.find_article(draft, law, number, places, CFG)
        return a and (a.heading, a.text.split("\n")[-1])

    # Falsche Überschrift vor 0.24.0: «Fortlaufende Prüfung» beim Hochschulgesetz
    assert find("Anhang 1, Ziffer 2 Hochschulgesetz", "47") == (
        "",
        "1bis Die Gebühr beträgt höchstens 30 Franken.",
    )
    assert find("PAG", "47")[0] == "Fortlaufende Prüfung"
    assert find("Änderung des Gebührengesetzes", "2") == (
        "",
        "2ter Der Bundesrat regelt die Gebühr.",
    )
    # Überschrift über zwei Zeilen, Trennstriche und Fussnote an der Jahreszahl weg
    heading, text = find("Anhang 1 - PAG", "2")
    assert heading == "Aufgaben der Aufsichtsbehörde"
    assert text.endswith("vom 3. März 2005 die Prüfungsorganisationen.")
    assert "Abkommen" not in " ".join(a.text for a in draft.articles)
    # Ohne Erlass: nach der Stelle im Bulletin, sonst keiner
    assert find("", "2", V.Place("1", "1"))[1] == "3 Muster ist frei."
    assert find("", "2", V.Place("2"))[1] == "2ter Der Bundesrat regelt die Gebühr."
    assert find("", "2") is None
    assert find("", "2", V.Place(V.MAIN)) is None  # neuer Artikel des Hauptbeschlusses
    assert find("Unbekanntes Gesetz", "2") is None


def test_place_follows_heads():
    t = V.PlaceTracker(CFG)
    seen = []
    for head in (
        "Art. 1",
        "Anhang 5 - Annexe 5",
        "Art. 2",
        "Änderung anderer Erlasse",
        "Modification d'autres actes",
        "Ziff. 3 Art. 2a",
        "Ch. 3 art. 2a",
        "Art. 1 Abs. 1 Bst. c",
        "Anhang 6 - Annexe 6",
        "Ziff. II",
        "Titel",
    ):
        t.head(head)
        seen.append((t.place.annex, t.place.ziffer))
    assert seen == [
        (None, None),
        ("5", None),
        ("5", None),
        ("5", None),
        ("5", None),
        ("5", "3"),
        ("5", "3"),
        (V.MAIN, None),  # Artikel ohne Ziffer nach den Ziffern
        ("6", None),
        ("6", None),
        (V.MAIN, None),
    ]


def test_head_names():
    assert V.head_names("Art. 8a-8i; 8. Abschnitt Titel; Art. 8j, 8k", "8c")
    assert V.head_names("Art. 5a; 6 Titel, Abs. 1 Einleitung, 1bis; 7", "6")
    assert V.head_names("Ziff. 6 Art. 40ater Abs. 2bis", "40ater")
    assert not V.head_names("Ziff. 6 Art. 40ater Abs. 2bis", "40")
    assert not V.head_names("Ziff. 6 Art. 9b", "6")
    assert not V.head_names("Art. 1 Abs. 2, 3", "3")
    assert not V.head_names("7. Abschnitt Titel; Art. 8a", "7")


def test_article_number_with_space():
    assert V.article_of("Anhang 4 PAG Art. 41 d Abs. 1 und 2", CFG)[2] == "41d"
    assert V.article_of("Art. 41 Abs. 1", CFG)[2] == "41"
    assert V.article_of("Art. 40ater Abs. 1", CFG)[2] == "40ater"


def test_pack_caps_and_prefers_mentions():
    cfg = {**CFG, "segment": {**CFG["segment"], "max_speech_chars": 50}}
    speeches = ["a " * 40, "Zu Art. 7 etwas.", "b " * 40, "c " * 10]
    p = V.pack(speeches, cfg, 80, "end", [re.compile(r"\bArt\.\s*7\b")])
    assert p.chars_sent <= 80 and "Art. 7" in p.text and p.speeches_sent < 4
    assert p.text.index("Art. 7") < p.text.index("c c")  # Folge der Beratung


def test_rule_findings_numbers_quotes_results():
    sources = {"antrag": "", "beratung": "Die Mehrheit will 12 Monate.", "entwurf": ""}
    f, placed = V.rule_findings(
        "artikel",
        "Die Mehrheit wollte 12 Monate.",
        ["Die Mehrheit will 12 Monate."],
        sources,
        SETTINGS,
        CFG,
        masker(),
        {"majority"},
    )
    assert f == [] and placed[0]["source"] == "beratung"
    # Haltung ohne Antrag dieser Art im Auftrag: Hinweis
    f, _ = V.rule_findings(
        "artikel",
        "Die Mehrheit wollte 12 Monate, eine Minderheit nicht.",
        ["Die Mehrheit will 12 Monate."],
        sources,
        SETTINGS,
        CFG,
        masker(),
        {"majority"},
    )
    stance = [x for x in f if x["check"] == "stance_without_motion"]
    assert len(stance) == 1 and stance[0]["level"] == "warn" and "Minderheit" in stance[0]["detail"]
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
    assert "Muster" not in prompts and "Stimmen" not in prompts and "Proposition" not in prompts
    (draft,) = data["drafts"]
    assert draft["pdf"]["found"] is False and draft["pdf"]["status"] == 404
    assert draft["sentence"]["status"] == "ok"
    assert data["botschaft"]["bbl"] == "BBl 2026 1233" and data["botschaft"]["found"] is True
    # Auftrag pro Vorlage: Übersicht der Botschaft und Titel aller Vorlagen
    vorlage_call = next(u for _, name, u in client.calls if name == "probe_vorlage")
    assert "Übersicht der Botschaft (BBl 2026 1233)" in vorlage_call
    assert "befristet werden und eine Gebühr" in vorlage_call
    assert "- Vorlage 1: Bundesgesetz über Prüfungen" in vorlage_call
    art = {a["label"]: a for a in draft["articles"]}
    s = art["Art. 2a"]["sentence"]
    assert s["quotes"][0]["source"] == "beratung"
    assert s["ai"]["verdict"] in ("ok", "new_fact")
    # Anträge zuerst im Auftrag, mit Bezeichnung, ohne Mitgliederliste und Namen
    assert art["Art. 2a"]["motions"]["labels"] == [
        "Antrag der Mehrheit",
        "Antrag der Minderheit I",
        "Einzelantrag",
    ]
    art_call = next(u for _, name, u in client.calls if "Artikel: Art. 2a" in u)
    assert art_call.index(
        "[Antrag der Minderheit I] (Nationalrat, 2026-12-02, zu Art. 2a)"
    ) < art_call.index("Beratung im Rat")
    assert "Die Prüfung ist unbefristet." in art_call and "(Musterli" not in art_call
    # Einzelantrag aus der Abstimmungszeile: Wortlaut ja; Begründung und Ergebnis nicht
    assert "einmal um 6 Monate verlängert" in art_call
    assert "Eine Verlängerung hilft" not in art_call
    assert not any(f["check"] == "stance_without_motion" for f in s["findings"])
    # Die KI-Prüfung sieht dieselbe Quelle wie der Schreiber, nicht nur die Zitate
    check_user = next(u for _, name, u in client.calls if name == "probe_check")
    assert "(Anträge):" in check_user and "Die Prüfung ist unbefristet." in check_user
    assert "Frau Kollegin [Name] will nicht eintreten." in check_user  # Beratung der Vorlage
    assert "befristet werden und eine Gebühr" in check_user  # Übersicht der Botschaft
    assert re.search(r"^  Quellen: q\d", check_user, flags=re.M)
    assert "Antrag im Auftrag: Antrag der Mehrheit" not in md
    assert "- Anträge im Auftrag: Antrag der Mehrheit, Antrag der Minderheit I, Einzelantrag" in md
    assert re.search(r"- Zeichen im Auftrag: Antrag \d+, Beratung \d+", md)
    assert art["Art. 2a"]["votes"][0]["result"] == {"+": 101, "-": 80, "0": 5}
    bad = art["Anhang 1 - PRÜFG Art. 3"]["sentence"]
    assert bad["status"] == "fail"
    assert {"number_not_in_source", "quote_not_found", "result_statement"} <= {
        f["check"] for f in bad["findings"]
    }
    # Ohne Beratung und ohne Entwurfstext kein Auftrag (keine Kosten)
    assert art["Art. 9"]["sentence"] == {"open": "ohne Antrag, Beratung und Text im Entwurf"}
    assert sum(1 for _, name, _ in client.calls if name == "probe_artikel") == 2
    assert "Ergebnis Ja 101, Nein 80, Enthaltung 5" in md
    assert data["cost"]["chf"] > 0 and data["configVersion"] == SETTINGS.version
    summary = (out / "zusammenfassung.md").read_text(encoding="utf-8")
    assert re.search(r"\| 26\.999 \| 1 \| 3 \| 3 \| \d \| \d \| \d \| 1 \| 0 \|", summary)
    assert "Sätze: " in summary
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
    assert SETTINGS.version == "0.24.1" and SETTINGS.prompt_version == "15"
    assert CFG["prompt_version"] == "4"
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
    assert set(wf[True]["workflow_dispatch"]["inputs"]) == {"session", "businesses", "mode"}
    assert wf[True]["workflow_dispatch"]["inputs"]["mode"]["options"] == ["probe", "inhalte"]
    assert wf["permissions"] == {"contents": "read"}
    for name, job in wf["jobs"].items():
        assert job["timeout-minutes"] <= 120 and "refs/heads/main" in job["if"], name
    assert wf["jobs"]["erzeugen"]["permissions"] == {"contents": "read", "pull-requests": "read"}
    # Inhalte: nur content/vorlagen, Prüfung vor dem Patch, Pull Request auf vorlagen/…
    pr = wf["jobs"]["pull-request"]
    assert pr["permissions"] == {"contents": "write", "pull-requests": "write"}
    assert "inhalte" in pr["if"] and "changed" in pr["if"]
    pr_run = pr["steps"][-1]["run"]
    assert "^content/vorlagen/[0-9]+\\.yaml$" in pr_run and 'branch="vorlagen/$STAMP"' in pr_run
    patch = next(s for s in wf["jobs"]["erzeugen"]["steps"] if s.get("id") == "patch")
    assert "tests/test_vorlagen_content.py" in patch["run"] and "secrets." not in json.dumps(patch)
    assert "mode == 'probe'" in wf["jobs"]["branch"]["if"]
    steps = [s for job in wf["jobs"].values() for s in job["steps"]]
    with_secrets = [s["name"] for s in steps if "secrets." in json.dumps(s)]
    assert with_secrets == ["Sätze schreiben und prüfen (Infomaniak)"]
    model_step = next(s for s in steps if s.get("name") == with_secrets[0])
    assert "--offline" in model_step["run"]
    assert "content/businesses" not in json.dumps(wf["jobs"]["branch"])
    assert "texte/vorlagen-probe-$STAMP" in text and "gh pr" not in text
    assert "${{ inputs." not in json.dumps([s.get("run", "") for s in steps])


def test_parse_motions_heads_members_and_rest():
    motions, rest = V.parse_motions(FAHNE, CFG, masker())
    assert [(m.label, m.head) for m in motions] == [
        ("Antrag der Mehrheit", "Art. 2a"),
        ("Antrag der Minderheit I", "Art. 2a"),
    ]
    # Mitgliederliste weg, Unterüberschriften und Buchstaben bleiben, Steuerzeichen weg
    assert motions[1].text == "Abs. 1\nDie Prüfung ist unbefristet.\na. Sie endet mit dem Bericht."
    assert "Musterli" not in rest and "minorité" not in rest and "Präsidentin" in rest
    motions, rest = V.parse_motions(EINZEL, CFG, masker())
    assert [(m.kind, m.label) for m in motions] == [("individual", "Einzelantrag")]
    assert "Stimmen" not in rest and "Eine Verlängerung hilft" in rest
    # Ohne Antrag: kein Ergebnis, der Text gilt wie bisher als Votum
    assert V.parse_motions("<p>Ich bitte Sie, einzutreten.</p>", CFG, masker()) is None
    kinds = [
        V.motion_kind(h, CFG)[0]
        for h in (
            "Antrag des Bundesrates",
            "Antrag der Kommission",
            "Antrag WAK-S/APK-S",
            "Antrag Mehrheit APK-N/WBK-N",
            "Antrag der Minderheit APK-N",
            "Antrag der Einigungskonferenz",
        )
    ]
    assert kinds == [
        "federal_council",
        "commission",
        "commission",
        "majority",
        "minority",
        "conference",
    ]


def _motion(label: str, kind: str, roman: str | None, head: str, text: str) -> "V.Motion":
    return V.Motion(kind, label, roman, head, text)


def test_select_motions_article_options_and_fallback():
    seg0 = V.Segment(0, 900, draft=1)
    seg0.motions = [
        _motion("Antrag der Minderheit III", "minority", "III", "Art. 9", "Art. 4 Abs. 3 neu"),
        _motion("Antrag der Minderheit IV", "minority", "IV", "Art. 9", "Art. 4 Abs. 3 anders"),
    ]
    seg1 = V.Segment(1, 900, draft=1)
    seg1.motions = [
        _motion("Antrag der Mehrheit", "majority", None, "Art. 2", "Wortlaut zu Art. 2"),
        _motion("Antrag der Minderheit I", "minority", "I", "Art. 2", "Minderheit zu Art. 2"),
        _motion("Antrag der Minderheit II", "minority", "II", "Art. 2", "nicht abgestimmt"),
        _motion("Antrag der Mehrheit", "majority", None, "Art. 2b", "zu Art. 2b"),
        _motion("Antrag der Mehrheit", "majority", None, "Art. 2", "Wortlaut zu Art. 2"),
    ]
    seg2 = V.Segment(2, 900, draft=1)
    v = {"_council": "nr", "_session": SESSION, "number": 1, "meaningYes": "Antrag der Mehrheit"}
    pos = V.Position(1, "Art. 2", "", "2", [{**v, "meaningNo": "Antrag der Minderheit I"}], [1])
    got = V.select_motions(pos, [seg0, seg1, seg2], CFG)
    # Artikel 2 (nicht 2b), nur Mehrheit und Minderheit I, Doppeltes einmal
    assert [(m.label, m.text) for m in got] == [
        ("Antrag der Mehrheit", "Wortlaut zu Art. 2"),
        ("Antrag der Minderheit I", "Minderheit zu Art. 2"),
    ]
    # Kein Antrag im eigenen Segment: Minderheit mit Nummer und Artikel aus demselben IdSubject
    pos4 = V.Position(1, "Art. 4", "", "4", [{**v, "meaningNo": "Antrag der Minderheit III"}], [2])
    assert [m.label for m in V.select_motions(pos4, [seg0, seg1, seg2], CFG)] == [
        "Antrag der Minderheit III"
    ]
    pos5 = V.Position(1, "Art. 5", "", "5", [{**v, "meaningNo": "Antrag der Minderheit III"}], [2])
    assert V.select_motions(pos5, [seg0, seg1, seg2], CFG) == []


def test_cut_keeps_motions_and_shortens_speeches_first(raw, tmp_path):
    cfg = {
        **CFG,
        "segment": {**CFG["segment"], "max_segment_chars": 300},
        "motions": {**CFG["motions"], "max_chars": 220},
    }
    motions = [
        _motion("Antrag der Mehrheit", "majority", None, "Art. 2a", "A" * 60),
        _motion("Antrag der Minderheit I", "minority", "I", "Art. 2a", "B " * 30),
        _motion("Antrag der Minderheit II", "minority", "II", "Art. 2a", "C" * 60),
    ]
    packed = V.pack_motions(motions, cfg)
    # passt der dritte nicht mehr, fällt er weg; die übrigen bleiben ganz
    assert packed.labels == ["Antrag der Mehrheit", "Antrag der Minderheit I"]
    assert "A" * 60 in packed.text and packed.chars <= 220
    votes, sources = V.load_votes([raw], SESSION)
    store = V.RawStore(tmp_path / "raw-cut", httpx.Client(transport=transport([])))
    prepared = V.prepare_business(
        NUMBER,
        SESSION,
        [raw],
        votes,
        sources,
        store,
        SETTINGS,
        cfg,
        V.load_prompts(),
        (set(), set()),
        {},
    )
    art = next(a for a in prepared.record["drafts"][0]["articles"] if a["label"] == "Art. 2a")
    # Anträge stehen, die Voten bekommen nur den Rest
    assert art["motions"]["chars"] > 0
    assert art["motions"]["chars"] + art["segment"]["charsSent"] <= 300
    assert art["segment"]["charsSent"] < art["segment"]["chars"]


def test_overview_cut_from_botschaft():
    text = V.overview_text(BOTSCHAFT_TEXT, CFG)
    assert text.startswith("Mit dieser Vorlage sollen Prüfungen befristet werden und")
    assert "Arbeits- und Ruhezeiten" in text  # Trennstrich vor «und» bleibt
    assert "BBl" not in text and "2 / 40" not in text and "Inhaltsverzeichnis" not in text
    assert "Ausgangslage\nHeute gibt es keine Frist." in text
    # gekürzt: Vorspann, dann «Inhalt der Vorlage» vor «Ausgangslage»
    cfg = {**CFG, "botschaft": {**CFG["botschaft"], "max_chars": 170}}
    short = V.overview_text(BOTSCHAFT_TEXT, cfg)
    assert len(short) <= 170 and "Inhalt der Vorlage" in short and "Heute gibt" not in short
    assert V.overview_text("Kein solcher Abschnitt", CFG) == ""


def test_botschaft_reference_and_no_source(raw, tmp_path):
    assert V.botschaft_reference(BUSINESS["drafts"], CFG) == ("2026", "1233")
    assert V.botschaft_reference(BUSINESS["drafts"][1:], CFG) is None  # Entwurf ist keine
    # Ohne Botschaft und ohne Sachüberschriften: kein Auftrag für die Vorlage
    business = {**BUSINESS, "drafts": BUSINESS["drafts"][1:]}
    path = raw / "businesses" / "20269999_de.json"
    env = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**env, "payload": business}), encoding="utf-8")
    votes, sources = V.load_votes([raw], SESSION)
    store = V.RawStore(tmp_path / "raw-ohne", httpx.Client(transport=transport([])))
    prepared = V.prepare_business(
        NUMBER,
        SESSION,
        [raw],
        votes,
        sources,
        store,
        SETTINGS,
        CFG,
        V.load_prompts(),
        (set(), set()),
        {},
    )
    (draft,) = prepared.record["drafts"]
    assert draft["sentence"] == {"open": V.NO_SOURCE}
    assert prepared.record["botschaft"]["found"] is False
    assert not any(t["kind"] == "vorlage" for t in prepared.tasks)
    assert V.sentence_counts(prepared.record)["noSource"] == 1
    md = V.markdown(
        prepared.record
        | {
            "configVersion": "x",
            "promptVersion": "2",
            "promptHash": "h",
            "models": {"writer": {"key": "w"}, "checker": {"key": "c"}},
        },
        CFG,
    )
    assert "_Kein Satz: keine Quelle._" in md


def test_select_motions_never_from_another_article():
    v = {"_council": "nr", "_session": SESSION, "number": 1}
    place = V.Place("4")

    def motion(head, text, label="Antrag der Mehrheit", kind="majority", where=place):
        return V.Motion(kind, label, None, head, text, place=where)

    before = V.Segment(0, 900, council="nr", draft=1)
    before.motions = [
        motion("Art. 21c", "Beschränkung einführen"),
        motion("Art. 21c", "anderer Erlass", where=V.Place("5")),
        motion("Art. 21b", "zu 21b, verweist auf Artikel 21c im Text"),
    ]
    seg = V.Segment(1, 900, council="nr", draft=1, places={("nr", SESSION, 1): place})
    seg.motions = [motion("Art. 27", "zu Art. 27")]
    other_draft = V.Segment(2, 900, council="nr", draft=2)
    other_draft.motions = [motion("Art. 21c", "andere Vorlage")]
    segments = [before, seg, other_draft]

    def texts(subject, number):
        pos = V.Position(1, subject, "", number, [{**v, "subject": subject}], [1])
        return [m.text for m in V.select_motions(pos, segments, CFG)]

    # Antrag in einem früheren Segment desselben Erlasses und derselben Vorlage
    assert texts("Art. 21c", "21c") == ["Beschränkung einführen"]
    # Kein Antrag zum Artikel: keiner (vor 0.24.0 der Antrag zu Art. 27)
    assert texts("Art. 30", "30") == []
    # Tippfehler im Gegenstand: genau ein Artikel mit derselben Zahl
    assert texts("Art. 27b", "27b") == ["zu Art. 27"]
    # Zwei Artikel im Gegenstand: beide, auch mit verschiedenen Arten
    seg.motions = [
        motion("Art. 18", "zu 18", "Antrag der Kommission", "commission"),
        motion("Art. 19", "zu 19"),
    ]
    votes = [{**v, "subject": "Art. 18 und Art. 19", "meaningYes": "Antrag der Mehrheit"}]
    pos = V.Position(1, "Art. 18", "", "18", votes, [1])
    assert [m.text for m in V.select_motions(pos, segments, CFG)] == ["zu 18", "zu 19"]


def test_referenced_motions_from_the_other_council():
    place = V.Place("4")
    key = ("nr", SESSION, 1)
    first = V.Segment(0, 800, council="sr", draft=1)
    first.motions = [
        V.Motion("majority", "Antrag der Mehrheit", None, "Art. 5", "Frist 12 Monate", place=place),
        V.Motion("majority", "Antrag der Mehrheit", None, "Art. 6", "anderes", place=place),
    ]
    same = V.Segment(1, 801, council="sr", draft=2)
    same.motions = [V.Motion("majority", "M", None, "Art. 5", "andere Vorlage", place=place)]
    second = V.Segment(2, 900, council="nr", draft=1, places={key: place})
    second.motions = [
        V.Motion(
            "majority",
            "Antrag der Mehrheit",
            None,
            "Art. 5",
            "Zustimmung zum Beschluss des Ständerates",
            place=place,
        )
    ]
    vote = {"_council": "nr", "_session": SESSION, "number": 1, "subject": "Art. 5"}
    pos = V.Position(1, "Art. 5", "", "5", [vote], [2])
    segments = [first, same, second]
    chosen = V.select_motions(pos, segments, CFG)
    assert [m.text for m in V.referenced_motions(pos, segments, chosen, CFG)] == ["Frist 12 Monate"]
    second.motions[0].text = "Frist 6 Monate"
    assert V.referenced_motions(pos, segments, second.motions, CFG) == []


def test_speech_type_3_counts_and_segment_drafts():
    def vote(n, draft, subject):
        return {
            "number": n,
            "_council": "nr",
            "_session": SESSION,
            "business": {"number": NUMBER},
            "draft": {"number": draft},
            "subject": subject,
        }

    votes = {
        ("nr", SESSION, n): vote(n, d, s) for n, d, s in ((1, 1, "Art. 5"), (2, 2, "Eintreten"))
    }
    fahne = "<p><b>Art. {}</b></p><p><i>Antrag der Mehrheit</i></p><p>Wortlaut {}</p>"

    def row(i, kind, **kw):
        return {
            "ID": i,
            "IdSubject": 900,
            "IdSession": SESSION,
            "Type": kind,
            "MeetingDate": "20261202",
            "SortOrder": i,
            "MeetingCouncilAbbreviation": "N",
            **kw,
        }

    rows = [
        row(1, 3, Text=fahne.format(5, 5)),
        row(2, 2, VoteId=1, Text=""),
        row(3, 1, Text=fahne.format(6, 6)),
        row(4, 2, VoteId=2, Text=""),
    ]
    segments, _, _ = V.build_segments(rows, SESSION, votes, NUMBER, CFG, masker())
    assert [[m.text for m in s.motions] for s in segments] == [["Wortlaut 5"], ["Wortlaut 6"]]
    # Vor dem Eintreten auf Vorlage 2 geht es noch um Vorlage 1
    assert [s.draft for s in segments] == [1, 1]


def _rules(text, kind="artikel", **kw):
    names = V.NameMask.build(set(), set(), CFG)
    quote = "Die Behörde prüft laufend."
    found, placed = V.rule_findings(
        kind, text, [quote], {"abstimmung": quote}, SETTINGS, CFG, names, ("majority",), **kw
    )
    assert placed[0]["source"] == "abstimmung"
    return {f["check"]: f["level"] for f in found}


def test_rules_after_review_of_26023():
    assert _rules("Die Mehrheit stimmte einer Frist für die Prüfung zu.") == {}
    assert "result_statement" in _rules("Der Nationalrat stimmte einer Frist zu.")
    assert "result_statement" in _rules("Die Mehrheit stimmte für eine Frist.")
    assert _rules("Die Mehrheit wollte eine 기본 Frist.") == {"foreign_script": "fail"}
    assert _rules("Die Mehrheit wollte beim geltenden Recht bleiben.") == {"no_content": "warn"}
    text = "Der Bundesrat schlägt eine Frist vor."
    assert _rules(text, "vorlage") == {}
    assert _rules(text, "vorlage", by_commission=True) == {"wrong_author": "fail"}
    assert _rules("Der Bundesrat regelt die Frist.", "vorlage", by_commission=True) == {}
    title = "Bundesgesetz über Prüfungen (Entwurf der SPK-S vom 29.06.2026)"
    assert V.commission_author(title, CFG) == "eine Kommission des Ständerats"
    assert V.commission_author("Bundesgesetz über Prüfungen", CFG) is None
    assert V.guillemets('Die "Frist" und „Dauer“') == "Die «Frist» und «Dauer»"


def test_translation_terms():
    names = V.NameMask.build(set(), set(), CFG)

    def checks(de, text, lang="fr"):
        found = V.translation_findings(de, text, lang, SETTINGS, CFG, names)
        return {f["check"]: f["level"] for f in found}

    wrong = "La majorité voulait respecter le frein aux dépenses."
    assert checks("Die Mehrheit wollte die Schuldenbremse einhalten.", wrong) == {
        "wrong_term": "fail"
    }
    assert checks("Die Mehrheit wollte die Ausgabenbremse einhalten.", wrong) == {}
    assert checks("Ein Einzelantrag wollte das.", "Un sous-amendement le voulait.") == {
        "term_hint": "warn"
    }
    assert checks("Die Grundversorgung.", "L’approvisionnement 기본.") == {"foreign_script": "fail"}
    task = {"kind": "artikel", "label": "Art. 1", "target": {"text": "Ein Einzelantrag."}}
    call = V.translation_call([("fr.artikel.1", task)], "fr", SETTINGS, CFG, None, {})
    assert "«Einzelantrag»: «proposition individuelle»" in call.user
    assert "Schuldenbremse" not in call.user


def test_listed_articles_in_subjects():
    v = {"_council": "nr", "_session": SESSION, "number": 1}

    def numbers(subject):
        _, law, number = V.article_of(subject, CFG)
        return V.position_articles(V.Position(1, subject, law, number, [{**v, "subject": subject}]))

    assert numbers("Titel, Art. 2 und 3 sowie Entwurf 12") == ["2", "3"]
    assert numbers("Art. 61a Abs. 1 und Art. 61b und 61c") == ["61a", "61b", "61c"]
    assert numbers("Art. 85 Abs. 2 und 3") == ["85"]
    assert numbers("Art. 8a-8i") == ["8a", "8i"]
    assert V.head_names("Art. 18 und 19", "19")


def test_select_motions_same_act_and_same_draft():
    here, there = V.Place("5"), V.Place("4")
    key = ("nr", SESSION, 1)

    def motion(text, place, kind="majority", label="Antrag der Mehrheit", roman=None):
        return V.Motion(kind, label, roman, "Art. 2", text, place=place)

    seg = V.Segment(0, 900, draft=1, places={key: here})
    seg.motions = [motion("Anhang 4", there), motion("Anhang 5", here)]
    vote = {"_council": "nr", "_session": SESSION, "number": 1, "subject": "Art. 2"}
    pos = V.Position(1, "Art. 2", "", "2", [vote], [0])
    assert [m.text for m in V.select_motions(pos, [seg], CFG)] == ["Anhang 5"]
    # Nummerierte Minderheit einer anderen Vorlage im selben IdSubject
    seg.motions = [motion("Vorlage 1", V.Place(), "minority", "Antrag der Minderheit I", "I")]
    empty = V.Segment(1, 900, draft=2)
    vote2 = {**vote, "number": 2, "meaningNo": "Antrag der Minderheit I"}
    pos2 = V.Position(2, "Art. 2", "", "2", [vote2], [1])
    assert V.select_motions(pos2, [seg, empty], CFG) == []


def test_referenced_motions_without_place():
    ref = "Zustimmung zum Beschluss des Ständerates"
    sr = V.Segment(0, 800, council="sr", draft=1)
    sr.motions = [V.Motion("commission", "Antrag der Kommission", None, "Art. 5", "12 Monate")]
    nr = V.Segment(1, 900, council="nr", draft=1)
    nr.motions = [V.Motion("majority", "Antrag der Mehrheit", None, "Art. 5", ref)]
    vote = {"_council": "nr", "_session": SESSION, "number": 1, "subject": "Art. 5"}
    pos = V.Position(1, "Art. 5", "", "5", [vote], [1])
    assert V.referenced_motions(pos, [sr, nr], nr.motions, CFG) == []
    got = V.referenced_motions(pos, [sr, nr], nr.motions, CFG, single_act=True)
    assert [m.text for m in got] == ["12 Monate"]


def test_draft_ignores_article_in_running_text():
    text = (
        "Gesetz\nArt. 5          Frist\nDie Frist richtet sich nach\n"
        "Art. 12 Absatz 2 und kostet 20000 Franken.\nArt. 6 Abs. 2\n2 Text\n"
    )
    draft = V.parse_draft(text, CFG)
    assert [a.number for a in draft.articles] == ["5", "6"]
    assert "20000 Franken" in draft.articles[0].text


def test_result_statement_word_order():
    assert "result_statement" in _rules("Einer Frist von zwölf Monaten stimmte der Ständerat zu.")
    assert "result_statement" in _rules("Die Mehrheit stimmte gegen die Pflicht, Daten zu melden.")
    assert _rules("Der Bundesrat stimmte einer Frist zu.") == {}
    text = "Laut Botschaft regelt das Gesetz die Frist."
    assert _rules(text, "vorlage", by_commission=True) == {"wrong_author": "fail"}
