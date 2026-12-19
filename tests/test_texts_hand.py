"""Freigabe von Hand pro Textart und Sprache (config/texts.yaml 0.17.0, docs/texte.md):
Hashes, Freigaberegel (release_state), KI-Prüfung pro Textart, Export und decide."""

import copy
import dataclasses
import hashlib
import json

from pipeline.export.texts import export_record
from pipeline.texts.checks import (
    ai_current,
    apply_rule_checks,
    hand_languages,
    intervened_kinds,
    kind_hash,
    kind_hashes,
    lang_hash,
    release_state,
    released_kinds,
    rule_findings,
    texts_hash,
)
from pipeline.texts.generate import decide
from pipeline.texts.settings import TextSettings, load_text_settings
from tests.test_export_texts import SOURCE, _record

SETTINGS = load_text_settings()
LANGS = ("de", "fr", "it")


def _settings(change) -> TextSettings:
    raw = json.loads(json.dumps(SETTINGS.raw))
    change(raw)
    return TextSettings(raw=raw, prompts=SETTINGS.prompts)


def _checked(findings=(), rules=(), kind_hashes_=True) -> dict:
    """Text mit KI-Prüfung (andere Familie, aktuell) und den gegebenen Befunden fail. Jeder
    Satz hat einen Beleg, damit die Regeln keinen eigenen Befund fail finden."""
    record = _record()
    for per_kind in record["texts"].values():
        for sentences in per_kind.values():
            for x in sentences:
                x["facts"] = ["f1"]
    record["checks"] = {
        "status": "fail" if findings or [r for r in rules if r["level"] == "fail"] else "warn",
        "rules": list(rules),
        "ai": {
            "model": {"key": "k", "family": "kimi"},
            "textsHash": texts_hash(record),
            "findings": [dict(x) for x in findings],
            "notes": [],
        },
    }
    record["generated"]["writer"]["family"] = "gemma"
    if kind_hashes_:
        record["checks"]["ai"]["kindHashes"] = kind_hashes(record, SETTINGS)
    return record


def _approve(record: dict, kind: str, langs=LANGS, status="approved") -> dict:
    kinds = record["review"].setdefault("kinds", {})
    kinds[kind] = {
        "status": status,
        "date": "2026-12-16",
        "languages": list(langs) if status == "approved" else [],
        "hashes": {lang: lang_hash(record, kind, lang) for lang in langs}
        if status == "approved"
        else {},
        "edited": [],
    }
    return record


def _soft(kind="summary", lang="de", sentence=1) -> dict:
    return {"check": "ai_new_fact", "lang": lang, "text": kind, "sentence": sentence}


def _hard(kind="summary", lang="de", sentence=1) -> dict:
    return {
        "check": "sentence_without_fact",
        "level": "fail",
        "lang": lang,
        "text": kind,
        "sentence": sentence,
    }


def test_hashes_follow_the_documented_formula():
    """docs/texte.md: SHA-256 über json.dumps der Sätze (nur text und facts), sort_keys,
    ensure_ascii=False, erste 12 Hex-Zeichen; pro Textart über {Sprache: Sätze}."""
    record = _record()
    record["texts"]["de"]["summary"][0]["extra"] = "zählt nicht"
    plain = [{"text": s["text"], "facts": s["facts"]} for s in _record()["texts"]["de"]["summary"]]
    want = hashlib.sha256(
        json.dumps(plain, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:12]
    assert lang_hash(record, "summary", "de") == want
    empty = hashlib.sha256(b"[]").hexdigest()[:12]
    assert lang_hash({"texts": {}}, "summary", "de") == empty
    payload = {
        lang: [{"text": s["text"], "facts": s["facts"]} for s in _record()["texts"][lang]["teaser"]]
        for lang in LANGS
    }
    want = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:12]
    assert kind_hash(record, "teaser", list(LANGS)) == want
    # Text oder Beleg ändern ändert den Hash
    changed = copy.deepcopy(record)
    changed["texts"]["de"]["summary"][0]["facts"] = ["f2"]
    assert lang_hash(changed, "summary", "de") != lang_hash(record, "summary", "de")


def test_hard_checks_come_from_config():
    # person_name seit 0.22.0 ein Hinweis (warn), keine harte Regel mehr
    assert SETTINGS.hard_checks == {
        "sentence_without_fact",
        "unknown_fact",
        "fact_marker",
        "quote_not_found",
        "missing_text",
        "wrong_language",
    }
    assert not SETTINGS.is_hard("ai_new_fact") and SETTINGS.is_hard("fact_marker")
    assert not SETTINGS.is_hard("person_name") and SETTINGS.level("person_name") == "warn"
    # Ohne Eintrag ist jede Regel hart (keine Freigabe von Hand hebt etwas auf)
    legacy = _settings(lambda r: r.pop("review"))
    assert legacy.is_hard("ai_new_fact")


def test_soft_finding_is_lifted_by_a_valid_hand_approval():
    record = _checked([_soft("summary", "de")])
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summaryEasy")
    state = release_state(record, SETTINGS)
    assert state.kinds["summary"].langs == {"de": "blocked", "fr": "released", "it": "released"}
    assert [x["check"] for x in state.kinds["summary"].findings] == ["ai_new_fact"]
    assert state.kinds["summary"].findings[0]["hard"] is False
    _approve(record, "summary", ["de"])
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert state.kinds["summary"].state == "released"  # nicht in allen Sprachen von Hand
    assert state.kinds["summary"].langs == {"de": "hand", "fr": "released", "it": "released"}
    assert state.kinds["summary"].hand == ["de"]
    # Freigabe nur in fr hebt den Befund in de nicht auf
    other = _approve(_checked([_soft("summary", "de")]), "summary", ["fr"])
    assert "summary" not in released_kinds(other, SETTINGS)[0]


def test_hand_approval_expires_when_the_text_changes():
    record = _approve(_checked([_soft("summary", "de")]), "summary", ["de"])
    assert hand_languages(record, "summary", SETTINGS) == ["de"]
    record["texts"]["de"]["summary"][0]["text"] = "Ein anderer Satz."
    assert hand_languages(record, "summary", SETTINGS) == []
    # andere Sprachen bleiben gültig
    record = _approve(_checked(), "summary", LANGS)
    record["texts"]["fr"]["summary"][1]["facts"] = ["f1", "f2"]
    assert hand_languages(record, "summary", SETTINGS) == ["de", "it"]


def test_hard_finding_blocks_even_after_approval():
    record = _approve(_checked(rules=[_hard("summary", "de")]), "summary", LANGS)
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summaryEasy")
    assert state.kinds["summary"].langs["de"] == "blocked"
    assert state.kinds["summary"].langs["fr"] == "hand"
    assert state.kinds["summary"].findings[0]["hard"] is True
    # Hart ohne Textart (Zitat nicht in der Quelle): nichts, auch mit voller Freigabe
    whole = {"check": "quote_not_found", "level": "fail", "lang": "de"}
    record = _checked(rules=[whole])
    for kind in ("teaser", "summary", "summaryEasy"):
        _approve(record, kind, LANGS)
    state = release_state(record, SETTINGS)
    assert state.released == () and state.reason == "Prüfung fail"
    assert all(v == "blocked" for v in state.kinds["teaser"].langs.values())


def test_soft_finding_without_kind_needs_approval_in_all_languages():
    """ai_check_outdated ohne Textart (ältere Prüfung ohne kindHashes): sperrt jede Textart,
    die nicht in allen Sprachen gültig von Hand freigegeben ist, seit 0.19.5 ausser einer, die
    keine KI-Prüfung braucht (de von Hand, test_texts_ai_needed.py)."""
    record = _checked(kind_hashes_=False)
    record["texts"]["de"]["summary"][0]["text"] = "Von Hand geändert."
    apply_rule_checks(record, SETTINGS)
    outdated = [x for x in record["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert outdated and "text" not in outdated[0]
    assert released_kinds(record, SETTINGS)[0] == ()
    _approve(record, "teaser", LANGS)
    _approve(record, "summary", ["fr", "it"])
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser",)
    assert state.kinds["summary"].langs["de"] == "blocked"
    assert state.kinds["summary"].langs["it"] == "blocked"
    assert state.kinds["teaser"].state == "hand"


def test_ai_check_is_current_per_kind():
    """kindHashes (neue Prüfungen): Eine Änderung in der Zusammenfassung macht nur sie
    veraltet; ältere Prüfungen fallen auf textsHash zurück."""
    record = _checked()
    assert all(ai_current(record, k, SETTINGS) for k in ("teaser", "summary", "summaryEasy"))
    record["texts"]["de"]["summary"][0]["text"] = "Von Hand geändert."
    assert not ai_current(record, "summary", SETTINGS)
    assert ai_current(record, "teaser", SETTINGS)
    found = [x for x in rule_findings(record, SETTINGS) if x["check"] == "ai_check_outdated"]
    assert [(x.get("text"), x.get("lang")) for x in found] == [("summary", None)]
    apply_rule_checks(record, SETTINGS)
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summaryEasy")
    # de bearbeitet und von Hand freigegeben: fr und it brauchen noch eine Freigabe oder eine
    # neue Übersetzung (seit 0.19.5 Grund translation_stale statt KI-Prüfung veraltet)
    record["review"]["history"] = [{"kind": "summary", "action": "edited", "languages": ["de"]}]
    _approve(record, "summary", ["de"])
    assert "summary" not in released_kinds(record, SETTINGS)[0]
    assert release_state(record, SETTINGS).kinds["summary"].reasons == ["translation_stale"]
    _approve(record, "summary", LANGS)
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summary", "summaryEasy")
    # ohne kindHashes: alles veraltet
    old = _checked(kind_hashes_=False)
    old["texts"]["de"]["summary"][0]["text"] = "Von Hand geändert."
    assert not ai_current(old, "teaser", SETTINGS)


def test_ai_condition_is_waived_only_with_full_approval():
    record = _checked([_soft("summaryEasy", "de")])
    record["checks"]["ai"]["model"]["family"] = "gemma"  # gleiche Familie wie der Schreiber
    state = release_state(record, SETTINGS)
    assert state.released == ()
    assert state.reason == "Prüfung fail, KI-Prüfung aus derselben oder unbekannter Modellfamilie"
    assert state.kinds["teaser"].reasons == ["ai_check_same_family"]
    for kind in ("teaser", "summaryEasy"):
        _approve(record, kind, LANGS)
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summaryEasy")
    assert "teaser_blocked" not in state.kinds["summaryEasy"].reasons
    assert state.kinds["summary"].reasons == ["ai_check_same_family"]
    # ok und warn wie bisher: ohne KI-Prüfung erscheint alles (Texte aus dem Chat)
    chat = _record()
    assert released_kinds(chat, SETTINGS)[0] == ("teaser", "summary", "summaryEasy")


def test_rejected_kind_never_appears():
    record = _approve(_record(), "summaryEasy", status="rejected")
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary")
    assert state.kinds["summaryEasy"].state == "rejected"
    assert intervened_kinds(record) == {"summaryEasy"}
    out, _ = export_record(record, SOURCE)
    assert out["checks"]["withheld"] == ["summaryEasy"] and out["checks"]["status"] == "warn"
    teaser = _approve(_record(), "teaser", status="rejected")
    assert export_record(teaser, SOURCE) == (None, "Teaser abgelehnt")
    rejected = _approve(_checked([_soft("summary")]), "summary", status="rejected")
    assert release_state(rejected, SETTINGS).kinds["summary"].langs["fr"] == "rejected"


def test_teaser_blocked_blocks_everything_and_review_status_still_counts():
    record = _approve(_checked([_soft("teaser", "fr")]), "summary", LANGS)
    state = release_state(record, SETTINGS)
    assert state.released == () and state.reason == "Prüfung fail im Teaser"
    assert state.kinds["summary"].reasons == ["teaser_blocked"]
    assert state.kinds["summary"].langs == dict.fromkeys(LANGS, "hand")
    for status in ("rejected", "source_changed"):
        r = _approve(_record(), "summary", LANGS)
        r["review"]["status"] = status
        assert release_state(r, SETTINGS).released == ()
    stale = release_state(_record(), SETTINGS, source_hash="sha256:neu")
    assert stale.released == () and stale.kinds["teaser"].reasons == ["source_changed"]


def test_position_rule_for_easy_language_stays():
    record = _checked([_soft("summary")])
    record["source"]["fields"].append("responseProposal")
    record["checks"]["ai"]["kindHashes"] = kind_hashes(record, SETTINGS)
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser",)
    assert state.kinds["summaryEasy"].reasons == ["position_missing"]


def test_without_per_kind_release_hand_approval_does_not_count():
    settings = _settings(lambda r: r["release"].update(per_kind=False))
    record = _approve(_checked([_soft("summary")]), "summary", LANGS)
    assert release_state(record, settings).released == ()


def test_export_lists_valid_hand_approvals_per_kind():
    record = _approve(_checked([_soft("summary", "de")]), "summary", ["de"])
    out, reason = export_record(record, SOURCE)
    assert reason == ""
    assert out["review"]["kinds"] == {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    assert "withheld" not in out["checks"]
    # trotz checks.status fail: Die erschienenen Textarten haben nur übersteuerte Befunde
    assert out["checks"]["status"] == "warn"
    assert out["summary"]["fr"]
    # ungültige Freigabe (Text geändert) und gesperrte Textart erscheinen nicht unter kinds
    stale = copy.deepcopy(record)
    stale["review"]["kinds"]["summary"]["hashes"]["de"] = "alt"
    out, _ = export_record(stale, SOURCE)
    assert "kinds" not in out["review"] and out["checks"]["withheld"] == ["summary"]
    blocked = _approve(_checked(rules=[_hard("summaryEasy")]), "summaryEasy", LANGS)
    out, _ = export_record(blocked, SOURCE)
    assert "kinds" not in out["review"]
    # ohne Eingriff unverändert (kein Feld kinds)
    assert "kinds" not in export_record(_record(), SOURCE)[0]["review"]


def test_decide_keeps_texts_with_intervention():
    from pipeline.texts.source import BusinessSource

    record = _approve(_record(), "summary", ["de"])
    writer = SETTINGS.model("gemma-4-31b")
    record["generated"]["writer"] = writer.describe()
    record["generated"]["promptVersion"] = "alt"  # sonst neu geschrieben
    assert decide(record, SOURCE, writer, SETTINGS, force=True) == "skip"
    other = BusinessSource(
        id=1,
        number="26.001",
        type_key="BRG",
        snapshot="x",
        downloaded_at="y",
        fields={"de": {"title": "neu"}},
    )
    assert decide(record, other, writer, SETTINGS, force=False) == "source_changed"
    assert decide(record, other, writer, SETTINGS, force=False, regenerate=True) == "generate"
    rejected = _approve(_record(), "teaser", status="rejected")
    rejected["review"]["status"] = "reviewed"
    assert decide(rejected, SOURCE, writer, SETTINGS, False, regenerate=True) == "generate"
    plain = copy.deepcopy(record)
    plain["review"].pop("kinds")
    # Ohne Eingriff: ältere Prompt-Version schreibt nur mit regenerate.on_prompt_change neu
    assert decide(plain, SOURCE, writer, SETTINGS, force=False) == "skip"
    renew = dataclasses.replace(
        SETTINGS, raw={**SETTINGS.raw, "regenerate": {"on_prompt_change": True}}
    )
    assert decide(plain, SOURCE, writer, renew, force=False) == "generate"
