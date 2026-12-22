"""KI-Texte im Export: Abbildung und Ausschlussgründe (pipeline/export/texts.py)."""

import copy
from types import SimpleNamespace

from pipeline.export import texts as export_texts
from pipeline.export.texts import BusinessTexts, export_record
from pipeline.paths import ROOT
from pipeline.texts import store
from pipeline.texts.source import BusinessSource

SOURCE = BusinessSource(
    id=1,
    number="26.001",
    type_key="BRG",
    snapshot="parl_ws/nr/session_5216/x",
    downloaded_at="2026-12-06T21:56:00+00:00",
    fields={
        lang: {"title": f"T {lang}", "initialSituation": f"A {lang}"} for lang in "de fr it".split()
    },
)


def _record(**over) -> dict:
    sentences = {
        kind: [{"text": f"{kind} eins.", "facts": ["f1"]}, {"text": f"{kind} zwei. ", "facts": []}]
        for kind in ("teaser", "summary", "summaryEasy")
    }
    record = {
        "id": 1,
        "review": {"status": "unreviewed", "date": None, "languages": [], "note": "intern"},
        "texts": {lang: copy.deepcopy(sentences) for lang in ("de", "fr", "it")},
        "facts": [
            {"id": "f1", "field": "initialSituation", "lang": "de", "statement": "s", "quote": "Q"}
        ],
        "checks": {
            "status": "warn",
            "rules": [{"check": "ai_check_missing", "level": "warn", "detail": "x"}],
            "ai": None,
        },
        "source": {
            "snapshot": SOURCE.snapshot,
            "downloadedAt": SOURCE.downloaded_at,
            "fields": ["title", "initialSituation"],
            "hash": SOURCE.hash(),
            "url": SOURCE.url,
        },
        "generated": {
            "date": "2026-12-06",
            "writer": {"key": "claude-chat", "model": "m", "family": "claude"},
            "configVersion": "0.3.2",
            "promptVersion": "2",
            "usage": {"calls": 4},
        },
    }
    record.update(over)
    return record


def test_export_record_shape():
    out, reason = export_record(_record(), SOURCE)
    assert reason == ""
    assert out["teaser"]["de"][0] == {
        "text": "teaser eins.",
        "facts": [{"id": "f1", "field": "initialSituation", "lang": "de", "quote": "Q"}],
    }
    assert out["teaser"]["de"][1] == {"text": "teaser zwei.", "facts": []}
    assert out["review"] == {"status": "unreviewed", "date": None, "languages": []}  # ohne note
    assert out["checks"] == {"status": "warn", "aiCheck": False, "warnings": ["ai_check_missing"]}
    # Hinweise der KI-Prüfung (fr, it: Art sperrt nicht) erscheinen als Warnung ai_note
    noted = _record()
    noted["checks"]["rules"] = []
    noted["checks"]["ai"] = {"findings": [], "notes": [{"check": "ai_contradiction"}]}
    assert export_record(noted, SOURCE)[0]["checks"]["warnings"] == ["ai_note"]
    assert out["generated"] == {
        "date": "2026-12-06",
        "model": "m",
        "label": "m",
        "family": "claude",
        "configVersion": "0.3.2",
        "promptVersion": "2",
    }
    assert "hash" not in out["source"] and out["source"]["url"] == SOURCE.url


def test_export_record_skips():
    fail = _record(checks={"status": "fail", "rules": [], "ai": None})
    assert export_record(fail, SOURCE) == (None, "Prüfung fail")
    changed = _record(review={"status": "source_changed"})
    assert export_record(changed, SOURCE)[0] is None
    rejected = _record(review={"status": "rejected"})
    assert export_record(rejected, SOURCE)[0] is None
    assert export_record(_record(), None) == (None, "nicht in den Rohdaten")
    stale = _record()
    stale["source"]["hash"] = "sha256:alt"
    assert export_record(stale, SOURCE) == (None, "Quelle geändert")
    no_it = _record()
    no_it["texts"].pop("it")
    assert export_record(no_it, SOURCE)[1] == "Sprache oder Textart fehlt"


def test_attach_compact(capsys):
    out, _ = export_record(_record(), SOURCE)
    texts = BusinessTexts(texts={1: out}, skipped={2: "Prüfung fail"})
    report = {"businesses": {"1": {"id": 1}, "2": {"id": 2}, "3": {"id": 3}}}
    texts.attach(report)
    assert report["businesses"]["1"]["texts"]["summary"]["fr"][0]["facts"]
    assert "texts" not in report["businesses"]["2"]
    texts.log(report)
    assert "KI-Texte: 1 von 3" in capsys.readouterr().out
    compact = {"businesses": {"1": {"id": 1}}}
    texts.attach(compact, compact=True)
    assert compact["businesses"]["1"]["texts"]["summary"]["fr"][0]["facts"] == []
    assert out["summary"]["fr"][0]["facts"]  # Original unverändert


def test_export_names_the_file(tmp_path):
    """texts.fileHash: die ersten 12 Hex-Zeichen (klein) des SHA-256 über die Bytes der Datei,
    aus der exportiert wurde; auch in Legislatur und Sachbereich (compact)."""
    import hashlib

    digest = "ABCDEF0123456789" + "0" * 48
    out, _ = export_record(_record(), SOURCE, file_hash=digest)
    assert out["fileHash"] == "abcdef012345"
    assert "fileHash" not in export_record(_record(), SOURCE)[0]
    compact = {"businesses": {"1": {"id": 1}}}
    BusinessTexts(texts={1: out}).attach(compact, compact=True)
    assert compact["businesses"]["1"]["texts"]["fileHash"] == "abcdef012345"
    # Gelesen und gehasht werden dieselben Bytes
    store.write(_record(), tmp_path)
    (record, full), *_ = store.all_records_hashed(tmp_path)
    data = (tmp_path / "1.yaml").read_bytes()
    assert full == hashlib.sha256(data).hexdigest() and record["id"] == 1


def test_export_record_label():
    out, _ = export_record(_record(), SOURCE, {"claude-chat": "Claude Opus 5.5 (Anthropic)"})
    assert out["generated"]["label"] == "Claude Opus 5.5 (Anthropic)"


def _checked(**over) -> dict:
    """Text mit KI-Prüfung aus einer anderen Familie, passend zu den heutigen Texten."""
    from pipeline.texts.checks import texts_hash

    record = _record(**over)
    record["checks"] = {
        "status": "fail",
        "rules": [{"check": "readability", "level": "warn", "lang": "de", "text": "summaryEasy"}],
        "ai": {
            "model": {"key": "k", "family": "kimi"},
            "textsHash": texts_hash(record),
            "findings": [
                {"check": "ai_new_fact", "lang": "de", "text": "summaryEasy", "sentence": 2}
            ],
            "notes": [],
        },
    }
    return record


def test_export_withholds_only_the_kind_with_a_finding(capsys):
    """Freigabe pro Textart (config/texts.yaml 0.15.0): Befund fail nur in der einfachen
    Sprache, Teaser und Zusammenfassung erscheinen, die einfache Sprache ist überall leer."""
    out, reason = export_record(_checked(), SOURCE)
    assert reason == ""
    assert out["summaryEasy"] == {"de": [], "fr": [], "it": []}
    assert out["teaser"]["fr"] and out["summary"]["it"]
    assert out["checks"]["status"] == "warn"
    assert out["checks"]["withheld"] == ["summaryEasy"]
    assert out["checks"]["aiCheck"] is True
    # ohne gesperrte Textart kein Feld withheld
    whole = _checked()
    whole["checks"].update(status="warn", rules=[])
    whole["checks"]["ai"]["findings"] = []
    assert "withheld" not in export_record(whole, SOURCE)[0]["checks"]
    texts = BusinessTexts(texts={1: out})
    texts.log({"businesses": {"1": {"id": 1}}})
    assert "davon 1 mit gesperrter Textart" in capsys.readouterr().out


def test_export_withholds_the_whole_business():
    """Teaser gesperrt, Befund ohne Textart, KI-Prüfung veraltet oder gleiche Familie:
    nichts erscheint (wie vor 0.15.0)."""
    teaser = _checked()
    teaser["checks"]["ai"]["findings"][0]["text"] = "teaser"
    assert export_record(teaser, SOURCE) == (None, "Prüfung fail im Teaser")
    quote = _checked()
    quote["checks"]["rules"].append({"check": "quote_not_found", "level": "fail", "lang": "de"})
    assert export_record(quote, SOURCE) == (None, "Prüfung fail")
    stale = _checked()
    stale["checks"]["ai"]["textsHash"] = "alt"
    assert export_record(stale, SOURCE)[0] is None
    unchecked = _checked()
    unchecked["checks"]["ai"] = None
    unchecked["checks"]["rules"].append(
        {"check": "banned_term", "level": "fail", "lang": "fr", "text": "summary"}
    )
    assert export_record(unchecked, SOURCE)[0] is None
    same = _checked()
    same["generated"]["writer"]["family"] = "kimi"
    assert export_record(same, SOURCE)[0] is None
    # Regel fail in einer Sprache sperrt die Textart in allen Sprachen
    rule = _checked()
    rule["checks"]["ai"]["findings"] = []
    rule["checks"]["rules"].append(
        {"check": "german_word", "level": "fail", "lang": "it", "text": "summary"}
    )
    out, _ = export_record(rule, SOURCE)
    assert out["checks"]["withheld"] == ["summary"]
    assert out["summary"] == {"de": [], "fr": [], "it": []} and out["summaryEasy"]["de"]


def test_export_without_per_kind_release(monkeypatch):
    from pipeline.texts.settings import load_text_settings

    settings = load_text_settings()
    monkeypatch.setitem(settings.raw, "release", {"per_kind": False})
    assert export_record(_checked(), SOURCE, settings=settings) == (None, "Prüfung fail")


def test_export_needs_federal_council_position_in_easy_language():
    """Vorstoss: Ist die Zusammenfassung gesperrt, erscheint die einfache Sprache nur, wenn sie
    den Antrag des Bundesrats in jeder Sprache nennt (wie federal_council_position_missing)."""
    from pipeline.texts.checks import texts_hash

    def record(easy_cites_position: bool) -> dict:
        r = _checked()
        r["source"]["fields"].append("responseProposal")
        r["facts"].append(
            {"id": "f2", "field": "responseProposal", "lang": "de", "statement": "s", "quote": "A"}
        )
        if easy_cites_position:
            for lang in ("de", "fr", "it"):
                r["texts"][lang]["summaryEasy"][1]["facts"] = ["f2"]
        r["checks"]["ai"]["findings"][0]["text"] = "summary"
        r["checks"]["ai"]["textsHash"] = texts_hash(r)
        return r

    out, _ = export_record(record(False), SOURCE)
    assert out["checks"]["withheld"] == ["summary", "summaryEasy"]
    assert out["teaser"]["de"]
    out, _ = export_record(record(True), SOURCE)
    assert out["checks"]["withheld"] == ["summary"]
    assert out["summaryEasy"]["it"][1]["facts"][0]["field"] == "responseProposal"


def test_load_reads_every_committed_file(monkeypatch):
    """Einmal die echten Ordner ganz (die übrigen Tests laden leere, tests/conftest.py): Jede
    Datei lässt sich exportieren oder hat einen Grund. Ohne Rohdaten gilt die gespeicherte
    Quelle als aktuell, damit die Abbildung über alle Texte läuft."""
    content, vorlagen = ROOT / "content" / "businesses", ROOT / "content" / "vorlagen"
    sources: dict = {}
    read = store.all_records_hashed

    def with_sources(folder):
        records = read(folder)
        if folder == content:
            for record, _ in records:
                digest = (record.get("source") or {}).get("hash")
                sources[int(record["id"])] = SimpleNamespace(hash=lambda digest=digest: digest)
        return records

    monkeypatch.setattr(export_texts, "load_sources", lambda *a, **k: sources)
    monkeypatch.setattr(store, "all_records_hashed", with_sources)
    texts = BusinessTexts.load([], content, vorlagen=vorlagen)
    for folder, exported, skipped in (
        (content, texts.texts, texts.skipped),
        (vorlagen, texts.vorlagen, texts.vorlagen_skipped),
    ):
        ids = {int(p.stem) for p in folder.glob("*.yaml")}
        assert ids and set(exported) | set(skipped) == ids
        assert not set(exported) & set(skipped)
    assert texts.texts
    assert not {"nicht in den Rohdaten", "Quelle geändert"} & set(texts.skipped.values())
