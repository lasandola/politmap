"""Gegenprobe Freigabe von Hand (config/texts.yaml 0.17.0, Übersteuern harter Regeln 0.19.0):
Pipeline gegen Nachrechnung.

Dateien aus einem Lauf mit Attrappen (die KI-Prüfung meldet die Zusammenfassung), ein Entwurf
aus dem Dashboard über `pipeline.texts apply-draft` (Freigabe ohne Bearbeitung, Ablehnung,
Bearbeitung mit Freigabe), der Export aus `pipeline/export/texts.py` und dann die Nachrechnung
`checks/texts.py` auf denselben Ordner content/businesses. Hier begegnen sich die Hashes beider
Seiten (review.kinds.hashes, checks.ai.kindHashes), beide nach docs/texte.md gerechnet. Der echte
Export muss bestehen, ein manipulierter auffallen.
"""

import copy
import hashlib

import pytest

from checks import texts as check_side
from checks.findings import Findings
from pipeline.export.texts import BusinessTexts
from pipeline.texts import review, store
from pipeline.texts import run as runner
from pipeline.texts.checks import hand_languages, kind_hash, lang_hash
from tests.test_checks_schema import _hits, example
from tests.test_texts_rewrite import NO_REWRITE, SETTINGS, _server, _summary_finding
from tests.test_texts_run import api, raw  # noqa: F401
from tests.texts_fixtures import TODAY

APPROVED, EDITED = 20260001, 20260002
IDS = (APPROVED, EDITED)
LANGS = SETTINGS.languages
KINDS = ("teaser", "summary", "summaryEasy")
pytestmark = pytest.mark.usefixtures("fixed_today")
# Bearbeitung mit Zeichen, bei denen sich zwei Hash-Rechnungen am ehesten trennen: schmale und
# feste Leerzeichen, Guillemets, typografischer Apostroph, Umlaut (ensure_ascii, UTF-8)
EDIT_DE = "Der Bundesrat will das Testgesetz für die Gemeinden ändern."
EDIT_FR = "Le Conseil fédéral veut modifier la « loi sur les tests » pour l’avenir."


@pytest.fixture
def files(api, raw, tmp_path):  # noqa: F811
    """content/businesses aus einem Lauf: beide Geschäfte mit Befund der KI-Prüfung in der
    Zusammenfassung (gesperrt), Teaser und einfache Sprache frei."""
    api["transport"] = _server([], lambda n: [_summary_finding()])
    content = tmp_path / "content"
    sel = runner.select(NO_REWRITE, raw, ids=",".join(str(b) for b in IDS))
    result = runner.run(
        NO_REWRITE,
        sel,
        SETTINGS.model("gemma-4-31b"),
        SETTINGS.model("mistral-small-4"),
        no_lms=True,
        content=content,
    )
    assert result.error is None
    yield {
        "content": content,
        "raw": raw,
        "sources": sel.sources,
        "names": runner.names_for(raw, SETTINGS),
    }
    check_side._stored.cache_clear()


def _export(files, compact: bool = False) -> dict:
    """Bericht mit den Geschäften und businesses[].texts aus dem Export der Pipeline."""
    kind = "legislature" if compact else "session"
    rep = {
        "id": "nr-leg52" if compact else "nr-5216",
        "kind": kind,
        "businesses": {
            str(b): {
                "id": b,
                "number": "26.999",
                "urls": {"curiaVista": files["sources"][b].url},
            }
            for b in IDS
        },
    }
    BusinessTexts.load(files["raw"], files["content"]).attach(rep, compact=compact)
    assert all("texts" in rep["businesses"][str(b)] for b in IDS)
    return rep


def _recount(rep: dict, files, hints: bool = False) -> set[tuple[str, str]]:
    """Fehler der Nachrechnung (Code, Stelle), mit hints auch die Hinweise. Der Speicher der
    Datei wird geleert, weil die Dateien sich zwischen den Schritten ändern. Seit
    config/texts.yaml 0.22.0 ohne Namen aus den Rohdaten (V(K) entfällt)."""
    check_side._stored.cache_clear()
    found = Findings()
    check_side.check_texts(rep, found, content=files["content"])
    check_side.check_quotes(rep, files["raw"], found)
    keep = ("error", "warning") if hints else ("error",)
    return {(x.code, x.where) for x in found.items if x.severity in keep}


def _apply(files, drafts: dict) -> review.Result:
    data = {"businesses": {str(b): d for b, d in drafts.items()}}
    parsed = review.parse(data, SETTINGS)
    return review.apply_draft(
        parsed, SETTINGS, files["sources"], files["names"], files["content"], TODAY
    )


def _draft(files, bid: int, actions=(), edits=()) -> dict:
    base = store.file_hash(store.path_for(bid, files["content"]))
    return {"base": base, "actions": list(actions), "edits": list(edits)}


def _hand_draft(files) -> dict:
    """Freigabe ohne Bearbeitung (APPROVED: Teaser frei, Zusammenfassung mit weichem Befund),
    Ablehnung und Bearbeitung mit Freigabe (EDITED)."""
    every = list(LANGS)
    return {
        APPROVED: _draft(
            files,
            APPROVED,
            actions=[
                {"kind": "teaser", "action": "approve", "languages": every},
                {"kind": "summary", "action": "approve", "languages": every},
            ],
        ),
        EDITED: _draft(
            files,
            EDITED,
            actions=[
                {"kind": "summaryEasy", "action": "reject"},
                {"kind": "summary", "action": "approve", "languages": ["it"]},
            ],
            edits=[
                {"kind": "summary", "lang": "de", "sentence": 1, "text": EDIT_DE, "facts": ["f1"]},
                {"kind": "summary", "lang": "fr", "sentence": 1, "text": EDIT_FR, "facts": ["f1"]},
            ],
        ),
    }


def _texts(rep: dict, bid: int) -> dict:
    return rep["businesses"][str(bid)]["texts"]


def _file_hash(files, bid: int) -> str:
    data = store.path_for(bid, files["content"]).read_bytes()
    return hashlib.sha256(data).hexdigest()[:12]


def _schema_ok(texts: dict) -> None:
    doc = example("session")
    doc["businesses"]["k1"]["texts"] = copy.deepcopy(texts)
    assert _hits(doc) == {}


def test_hand_release_passes_the_recount(files):
    before = _export(files)
    for b in IDS:
        t = _texts(before, b)
        assert t["checks"]["withheld"] == ["summary"] and t["checks"]["aiCheck"] is True
        assert t["fileHash"] == _file_hash(files, b)
        assert "kinds" not in t["review"]
        _schema_ok(t)
    assert _recount(before, files) == set()

    result = _apply(files, _hand_draft(files))
    assert sorted(p.name for p in result.written) == [f"{b}.yaml" for b in IDS]
    after = _export(files)
    every = {"date": TODAY, "languages": list(LANGS)}
    t = _texts(after, APPROVED)
    assert "withheld" not in t["checks"] and t["checks"]["status"] == "warn"
    assert t["review"]["kinds"] == {"teaser": every, "summary": every}
    t = _texts(after, EDITED)
    assert t["checks"]["withheld"] == ["summaryEasy"]
    assert t["review"]["kinds"] == {"summary": every}
    assert [s["text"] for s in t["summary"]["fr"]][0] == EDIT_FR
    for b in IDS:
        assert _texts(after, b)["fileHash"] == _file_hash(files, b)
        assert _texts(after, b)["fileHash"] != _texts(before, b)["fileHash"]
        _schema_ok(_texts(after, b))
    assert _recount(after, files) == set()
    # Legislatur und Sachbereich: Sätze ohne Belege, fileHash bleibt
    compact = _export(files, compact=True)
    assert _texts(compact, EDITED)["fileHash"] == _file_hash(files, EDITED)
    assert _recount(compact, files) == set()


def test_hashes_agree(files):
    """Dieselben Hashes auf beiden Seiten: Sätze pro Sprache (review.kinds.hashes), pro Textart
    (checks.ai.kindHashes) und daraus H(K). Weicht eine Seite ab, zeigt der Test, welche."""
    _apply(files, _hand_draft(files))
    for b in IDS:
        record = store.load(b, files["content"])
        for kind in KINDS:
            for lang in LANGS:
                assert lang_hash(record, kind, lang) == check_side.lang_hash(record, kind, lang)
            assert kind_hash(record, kind, LANGS) == check_side.kind_hash(record, kind, LANGS)
        mine = {kind: hand_languages(record, kind, SETTINGS) for kind in KINDS}
        assert mine == check_side.hand_released(record, LANGS)
        # Die KI-Prüfung bleibt für die nicht bearbeiteten Textarten aktuell (nachgerechnet)
        stored = record["checks"]["ai"]["kindHashes"]
        assert stored["teaser"] == check_side.kind_hash(record, "teaser", LANGS)
    record = store.load(EDITED, files["content"])
    assert record["checks"]["ai"]["kindHashes"]["summary"] != check_side.kind_hash(
        record, "summary", LANGS
    )
    assert check_side.hand_released(record, LANGS)["summary"] == list(LANGS)


def _drop_language(rep: dict) -> None:
    _texts(rep, APPROVED)["review"]["kinds"]["summary"]["languages"].remove("it")


def _drop_kinds(rep: dict) -> None:
    del _texts(rep, APPROVED)["review"]["kinds"]


def _extra_kind(rep: dict) -> None:
    _texts(rep, EDITED)["review"]["kinds"]["teaser"] = {"date": TODAY, "languages": list(LANGS)}


def _rejected_back(rep: dict, files) -> None:
    """Abgelehnte einfache Sprache wieder im Export (Sätze aus der Datei, wie der Export sie
    vor der Ablehnung zeigte)."""
    t = _texts(rep, EDITED)
    record = store.load(EDITED, files["content"])
    facts = {f["id"]: f for f in record["facts"]}
    t["summaryEasy"] = {
        lang: [
            {
                "text": s["text"].strip(),
                "facts": [
                    {k: facts[f][k] for k in ("id", "field", "lang", "quote")} for f in s["facts"]
                ],
            }
            for s in record["texts"][lang]["summaryEasy"]
        ]
        for lang in LANGS
    }
    del t["checks"]["withheld"]


MUTATIONS = {
    "review_kinds_language": (lambda rep, files: _drop_language(rep), "text_review_kinds"),
    "review_kinds_missing": (lambda rep, files: _drop_kinds(rep), "text_review_kinds"),
    "review_kinds_extra": (lambda rep, files: _extra_kind(rep), "text_review_kinds"),
    "rejected_kind_back": (_rejected_back, "text_withheld"),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_manipulated_export_fails(files, name):
    _apply(files, _hand_draft(files))
    rep = _export(files)
    assert _recount(rep, files) == set()
    mutate, code = MUTATIONS[name]
    mutate(rep, files)
    assert {c for c, _ in _recount(rep, files)} == {code}


def test_export_older_than_the_file_is_not_compared(files):
    """Review R1: Nach Freigabe oder Ablehnung baut deploy.yml die Website aus den alten
    Releases. Deren fileHash passt nicht mehr zur Datei; die Nachrechnung vergleicht dann nichts
    (heute meldet sie text_review_kinds und text_withheld)."""
    before = _export(files)
    _apply(files, _hand_draft(files))
    assert _texts(before, APPROVED)["fileHash"] != _file_hash(files, APPROVED)
    assert _recount(before, files) == set()


def test_overridden_hard_rules_pass_the_recount(files):
    """Harte Regeln von Hand übersteuert (override im Entwurf): an einer Textart (Satz ohne Beleg
    in de) erscheint die Zusammenfassung; daneben eine Bearbeitung mit Nachnamen (erfundener
    Name aus den Testdaten), die seit config/texts.yaml 0.22.0 ohne Übersteuern erscheint. Der
    Export behält die Form von review.kinds, die Nachrechnung muss ihn bestehen. Ein override
    person_name ist ungültig (keine harte Regel, docs/texte.md «person_name übersteuern»)."""
    every = list(LANGS)
    named = "Laut Muster soll das Gesetz gelten."
    drafts = {
        APPROVED: _draft(
            files,
            APPROVED,
            actions=[
                {
                    "kind": "summary",
                    "action": "approve",
                    "languages": every,
                    "override": {"de": ["sentence_without_fact"]},
                }
            ],
            edits=[{"kind": "summary", "lang": "de", "sentence": 1, "text": EDIT_DE, "facts": []}],
        ),
        EDITED: _draft(
            files,
            EDITED,
            actions=[
                {"kind": "summary", "action": "approve", "languages": every},
            ],
            edits=[
                {"kind": "summary", "lang": "de", "sentence": 1, "text": named, "facts": ["f1"]}
            ],
        ),
    }
    invalid = copy.deepcopy(drafts)
    invalid[EDITED]["actions"][0]["override"] = {"de": ["person_name"]}
    with pytest.raises(review.DraftError):
        _apply(files, invalid)
    _apply(files, drafts)
    rep = _export(files)
    for b in IDS:
        t = _texts(rep, b)
        assert "withheld" not in t["checks"] and t["checks"]["status"] == "warn"
        assert t["review"]["kinds"] == {"summary": {"date": TODAY, "languages": every}}
        _schema_ok(t)
    assert _recount(rep, files) == set()


def test_full_name_with_old_override_appears(files):
    """Datei mit gültiger Freigabe und einem früheren Übersteuern person_name (bis 0.21.0),
    deren Satz einen vollen Namen nennt (erfundener Name aus den Testdaten): Seit
    config/texts.yaml 0.22.0 erscheint die Zusammenfassung mit dem Namen, und die Nachrechnung
    besteht. Mutationsprobe: Gilt die Freigabe in de nicht mehr, ist derselbe Export rot."""
    record = store.load(APPROVED, files["content"])
    record["texts"]["de"]["summary"][0]["text"] = "Laut Anna Muster soll das Gesetz gelten."
    kinds = record["review"].setdefault("kinds", {})
    kinds["summary"] = {
        "status": "approved",
        "date": TODAY,
        "languages": list(LANGS),
        "hashes": {lang: lang_hash(record, "summary", lang) for lang in LANGS},
        "edited": [],
        "overrides": {"de": ["person_name"]},
    }
    store.write(record, files["content"])
    rep = _export(files)
    t = _texts(rep, APPROVED)
    assert "withheld" not in t["checks"] and t["checks"]["status"] == "warn"
    assert t["summary"]["de"][0]["text"] == "Laut Anna Muster soll das Gesetz gelten."
    _schema_ok(t)
    assert _recount(rep, files) == set()
    # Mutationsprobe: Freigabe de nicht mehr gültig (Hash), der Export zeigt sie trotzdem: rot
    kinds["summary"]["hashes"]["de"] = "000000000000"
    store.write(record, files["content"])
    _texts(rep, APPROVED)["fileHash"] = _file_hash(files, APPROVED)
    assert ("text_withheld", "nr-5216: businesses[26.999].texts.summary") in _recount(rep, files)


def test_full_name_without_ai_check_appears(files):
    """Datei ohne KI-Prüfung, Status warn, ohne gespeicherten Befund person_name; die
    Zusammenfassung nennt einen vollen Namen (erfundener Name aus den Testdaten). Bis 0.21.0
    sperrte der Export sie nach V(K); seit 0.22.0 erscheint sie, und die Nachrechnung besteht
    ohne Hinweis (text_withheld_unverified gibt es nicht mehr). Mutationsprobe: ein Export, der
    sie wie bis 0.21.0 sperrt, ist ohne KI-Prüfung rot, mit und ohne Rohdaten gleich."""
    record = store.load(APPROVED, files["content"])
    record["texts"]["de"]["summary"][0]["text"] = "Laut Anna Muster soll das Gesetz gelten."
    record["checks"].pop("ai", None)
    record["checks"]["status"] = "warn"
    record["checks"]["rules"] = [
        {"check": "ai_check_missing", "level": "warn", "detail": "ohne KI-Prüfung"}
    ]
    store.write(record, files["content"])
    rep = _export(files)
    t = _texts(rep, APPROVED)
    assert "withheld" not in t["checks"] and t["checks"]["aiCheck"] is not True
    assert t["fileHash"] == _file_hash(files, APPROVED)
    _schema_ok(t)
    assert _recount(rep, files, hints=True) == set()
    old = copy.deepcopy(rep)
    t = _texts(old, APPROVED)
    t["summary"] = {lang: [] for lang in LANGS}
    t["checks"]["withheld"] = ["summary"]
    where = "nr-5216: businesses[26.999].texts.checks.aiCheck"
    assert _recount(old, files, hints=True) == {("text_withheld", where)}
