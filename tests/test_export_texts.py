"""KI-Texte im Export: Abbildung und Ausschlussgründe (pipeline/export/texts.py)."""

import copy

from pipeline.export.texts import BusinessTexts, export_record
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


def test_export_record_label():
    out, _ = export_record(_record(), SOURCE, {"claude-chat": "Claude Opus 5.5 (Anthropic)"})
    assert out["generated"]["label"] == "Claude Opus 5.5 (Anthropic)"
