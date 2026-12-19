"""KI-Texte im Export gegen content/businesses (checks/texts.py, docs/texte.md).

Freigabe pro Textart und Freigabe von Hand (config/texts.yaml 0.17.0, übersteuerte harte Regeln
seit 0.19.0): Die Testdaten sind von Hand gebaut, nach «Ablage und Status», «Für den Export»,
«Freigabe pro Textart», «Freigabe von Hand» und «KI-Prüfung pro Textart». Jeder Fall mit Fehler
ist eine Mutationsprobe: ein absichtlich falscher Export, der rot werden muss.

Vergleich mit der Datei nach texts.fileHash («Freigabe pro Textart», Nachrechnung): `run`
schreibt die Datei und setzt fileHash im Export auf den Hash ihrer Bytes (voller Vergleich),
ausser ein Fall gibt ihn vor (None: fehlt, eingeschränkter Vergleich; anderer Wert: Datei neuer
als der Export, kein Vergleich).

Namen von Ratsmitgliedern (config/texts.yaml 0.22.0, Entscheid vom 19.12.2026): V(K), die
Sperre mit vollem Namen (0.19.0 bis 0.21.0), entfällt, person_name ist ein Hinweis (warn) und
keine harte Regel. Die Namen in den Fällen gehören erfundenen Ratsmitgliedern, nie echten.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from checks.config import CONFIG
from checks.findings import Findings
from checks.raw import full_names
from checks.texts import (
    FullNames,
    check_texts,
    file_hash,
    full_name_places,
    hand_released,
    kind_hash,
    lang_hash,
    not_overridable,
    overridden_rules,
)

LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
BID = 20260001
CFG = yaml.safe_load((CONFIG / "texts.yaml").read_text(encoding="utf-8"))
URL = f"https://www.parlament.ch/de/ratsbetrieb/suche-curia-vista/geschaeft?AffairId={BID}"
# Erfundene Ratsmitglieder (assemblyMember der Einzelstimmen), Namen in der Form der Rohdaten
MEMBERS = (
    {"firstName": "Anna", "lastName": "Muster"},
    {"firstName": "Beat", "lastName": "Beispiel"},
)
NAMES = frozenset(n for m in MEMBERS for n in full_names(m))


def doc_hash(value: object) -> str:
    """Hash nach docs/texte.md, hier unabhängig von checks/texts.py ausgeschrieben."""
    data = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:12]


def sentences(kind: str, lang: str) -> list[dict]:
    return [
        {"text": f"Satz eins {kind} {lang}.", "facts": ["f1"]},
        {"text": f"Satz zwei {kind} {lang}.", "facts": ["f1", "f2"]},
    ]


def stored(status: str = "warn", rules=(), ai: dict | None = None, kinds=None) -> dict:
    """Gespeicherte Datei content/businesses/<id>.yaml. ai None: KI-Prüfung aus einer anderen
    Familie, mit aktuellen kindHashes; ai {}: ohne KI-Prüfung."""
    doc = {
        "id": BID,
        "number": "26.001",
        "review": {"status": "unreviewed", "date": None, "languages": [], "note": None},
        "texts": {lang: {kind: sentences(kind, lang) for kind in KINDS} for lang in LANGS},
        "checks": {"status": status, "rules": [dict(r) for r in rules]},
        "generated": {"writer": {"family": "gemma"}},
    }
    if ai is None:
        doc["checks"]["ai"] = {
            "model": {"family": "kimi"},
            "findings": [],
            "kindHashes": {
                kind: doc_hash({lang: sentences(kind, lang) for lang in LANGS}) for kind in KINDS
            },
        }
    elif ai:
        doc["checks"]["ai"] = ai
    if kinds is not None:
        doc["review"]["kinds"] = kinds
    return doc


def approved(
    kind: str,
    langs=LANGS,
    date: object = "2026-12-16",
    file: dict | None = None,
    overrides: object = None,
):
    """Eintrag review.kinds[kind] mit gültigen Hashes der Sätze (nach der Doku gerechnet).
    overrides: übersteuerte harte Regeln {Sprache: [Regeln]} (seit 0.19.0), None: ohne Feld."""
    texts = (file or {}).get("texts") or {
        lang: {k: sentences(k, lang) for k in KINDS} for lang in LANGS
    }
    out = {
        "status": "approved",
        "date": date,
        "languages": list(langs),
        "hashes": {lang: doc_hash(texts[lang][kind]) for lang in langs},
        "edited": [],
    }
    if overrides is not None:
        out["overrides"] = overrides
    return out


def rule(check: str, kind: str | None, lang: str | None = None, level: str = "fail") -> dict:
    out = {"check": check, "level": level, "detail": "Testbefund"}
    if kind is not None:
        out["text"] = kind
    if lang is not None:
        out["lang"] = lang
    return out


def export_texts(
    file: dict,
    withheld=(),
    status: str = "warn",
    ai: bool = True,
    warnings=(),
    review_kinds: dict | None = None,
    facts: bool = True,
) -> dict:
    """businesses[<id>].texts, wie der Export ihn aus der Datei baut (Sätze ohne Leerraum am
    Rand, Belege mit Feld, Sprache und Zitat; gesperrte Textarten leer)."""

    def sentence(s: dict, lang: str) -> dict:
        ids = s.get("facts") or [] if facts else []
        return {
            "text": s["text"].strip(),
            "facts": [
                {"id": f, "field": "submittedText", "lang": lang, "quote": "Zitat aus der Quelle"}
                for f in ids
            ],
        }

    out = {
        kind: {
            lang: []
            if kind in withheld
            else [sentence(s, lang) for s in file["texts"][lang].get(kind) or []]
            for lang in LANGS
        }
        for kind in KINDS
    }
    review = {"status": "unreviewed", "date": None, "languages": []}
    if review_kinds is not None:
        review["kinds"] = review_kinds
    checks = {"status": status, "aiCheck": ai, "warnings": list(warnings)}
    if not ai and "ai_check_missing" not in checks["warnings"]:
        checks["warnings"].append("ai_check_missing")
    if withheld:
        checks["withheld"] = list(withheld)
    out.update(
        review=review,
        checks=checks,
        generated={"date": "2026-12-15", "family": "gemma"},
        source={"url": URL},
    )
    return out


def report(texts: dict, kind: str = "session") -> dict:
    return {
        "id": "nr-5216" if kind == "session" else "nr-leg52",
        "kind": kind,
        "businesses": {
            str(BID): {"id": BID, "number": "26.001", "urls": {"curiaVista": URL}, "texts": texts}
        },
    }


MATCH = object()  # fileHash = Hash der geschriebenen Datei


def file_bytes(file: dict) -> bytes:
    return yaml.safe_dump(file, allow_unicode=True, sort_keys=False).encode("utf-8")


def doc_file_hash(file: dict) -> str:
    """fileHash nach docs/texte.md (Für den Export): SHA-256 der Bytes, 12 Hex-Zeichen klein."""
    return hashlib.sha256(file_bytes(file)).hexdigest()[:12]


def run(
    rep: dict,
    file: dict | None,
    folder: Path,
    cfg: dict | None = None,
    file_hash: object = MATCH,
) -> Findings:
    """Datei schreiben und den Export prüfen. file_hash MATCH: der Hash der geschriebenen Datei
    (ohne Datei: kein fileHash), None: kein fileHash, sonst dieser Wert."""
    folder.mkdir(parents=True, exist_ok=True)
    rep = copy.deepcopy(rep)
    texts = rep["businesses"][str(BID)]["texts"]
    texts.pop("fileHash", None)
    if file is not None:
        (folder / f"{BID}.yaml").write_bytes(file_bytes(file))
    if file_hash is MATCH:
        if file is not None:
            texts["fileHash"] = doc_file_hash(file)
    elif file_hash is not None:
        texts["fileHash"] = file_hash
    f = Findings()
    check_texts(rep, f, content=folder, cfg=CFG if cfg is None else cfg)
    return f


def errors(f: Findings) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for x in f.errors():
        out.setdefault(x.code, []).append(x.where)
    return out


# Hash der Sätze -----------------------------------------------------------------------------


def test_hash_follows_doc():
    """Werte nach der Formel der Doku: JSON mit sort_keys und ensure_ascii=False, SHA-256,
    die ersten 12 Zeichen."""
    file = {
        "texts": {
            "de": {
                "summary": [{"text": "Der Bundesrat beantragt «Ablehnung».", "facts": ["f1", "f2"]}]
            }
        }
    }
    assert lang_hash(file, "summary", "de") == "50f12a3b07aa"
    assert lang_hash(file, "summary", "fr") == "4f53cda18c2b"  # fehlt: leere Liste
    one = {"texts": {"de": {"teaser": [{"text": "Ein Satz.", "facts": ["f1"]}]}}}
    assert kind_hash(one, "teaser", LANGS) == "68b974d2fdb4"


def test_hash_ids_as_text_and_text_as_stored():
    """Belege als Text (eine Zahl als ID gibt denselben Hash), Text wie gespeichert (Leerraum am
    Rand zählt mit, nur der Export entfernt ihn)."""
    a = {"texts": {"de": {"summary": [{"text": "Satz.", "facts": [1]}]}}}
    b = {"texts": {"de": {"summary": [{"text": "Satz.", "facts": ["1"]}]}}}
    c = {"texts": {"de": {"summary": [{"text": "Satz. ", "facts": ["1"]}]}}}
    assert lang_hash(a, "summary", "de") == lang_hash(b, "summary", "de")
    assert lang_hash(b, "summary", "de") != lang_hash(c, "summary", "de")


def test_hand_released_only_valid_languages():
    file = stored()
    entry = approved("summary", ("de", "fr", "it"))
    entry["hashes"]["fr"] = "000000000000"  # Sätze nach der Freigabe geändert
    entry["languages"] = ["it", "de", "fr"]
    file["review"]["kinds"] = {
        "summary": entry,
        "teaser": {**approved("teaser"), "status": "rejected"},
        "summaryEasy": {**approved("summaryEasy", ("de",)), "languages": []},
    }
    assert hand_released(file, LANGS) == {"teaser": [], "summary": ["de", "it"], "summaryEasy": []}


# Ohne Eingriff (Stand vor 0.17.0) --------------------------------------------------------------


def test_plain_text_passes(tmp_path):
    file = stored()
    assert errors(run(report(export_texts(file)), file, tmp_path)) == {}


def test_soft_finding_without_release_must_be_withheld(tmp_path):
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")])
    assert "text_withheld" in errors(run(report(export_texts(file)), file, tmp_path))
    ok = report(export_texts(file, withheld=("summary",)))
    assert errors(run(ok, file, tmp_path / "b")) == {}


def test_finding_without_kind_blocks_everything(tmp_path):
    file = stored("fail", [rule("quote_not_found", None)])
    found = errors(run(report(export_texts(file)), file, tmp_path))
    assert len(found["text_withheld"]) == 3  # jede erschienene Textart


def test_fail_without_findings_shows_nothing(tmp_path):
    file = stored("fail")
    assert "text_withheld" in errors(run(report(export_texts(file)), file, tmp_path))


# Freigabe von Hand ---------------------------------------------------------------------------


def test_soft_finding_released_by_hand_is_allowed(tmp_path):
    """Weicher Befund in de, Zusammenfassung in de gültig freigegeben: erscheint, mit
    review.kinds im Export (Datum aus der Datei, Sprachen H(K))."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "de"), rule("ai_check_outdated", "teaser")],
        kinds={"summary": approved("summary", ("de",)), "teaser": approved("teaser")},
    )
    kinds = {
        "teaser": {"date": "2026-12-16", "languages": ["de", "fr", "it"]},
        "summary": {"date": "2026-12-16", "languages": ["de"]},
    }
    rep = report(export_texts(file, review_kinds=kinds))
    assert errors(run(rep, file, tmp_path)) == {}


def test_ai_finding_is_soft(tmp_path):
    ai = stored()["checks"]["ai"]
    ai["findings"] = [{"check": "ai_contradiction", "lang": "de", "text": "summaryEasy"}]
    file = stored("fail", ai=ai, kinds={"summaryEasy": approved("summaryEasy", ("de",))})
    kinds = {"summaryEasy": {"date": "2026-12-16", "languages": ["de"]}}
    assert errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path)) == {}
    # ohne Freigabe muss die einfache Sprache gesperrt sein
    bare = stored("fail", ai=ai)
    assert "text_withheld" in errors(run(report(export_texts(bare)), bare, tmp_path / "b"))


def test_soft_finding_released_in_other_language_only(tmp_path):
    """Befund in fr, freigegeben nur de: bleibt gesperrt."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "fr")],
        kinds={"summary": approved("summary", ("de",))},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert list(found) == ["text_withheld"]


def test_soft_finding_without_lang_needs_all_languages(tmp_path):
    """Seit 0.19.5 nicht mehr mit ai_check_outdated: Mit de in H(K) gilt A(K), dann zählt er
    nicht (tests/test_checks_texts_ai_needed.py)."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary")],  # ohne lang: gilt für jede Sprache
        kinds={"summary": approved("summary", ("de", "fr"))},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de", "fr"]}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert list(found) == ["text_withheld"]


def test_hard_finding_released_by_hand_is_error(tmp_path):
    file = stored(
        "fail",
        [rule("unknown_fact", "summary", "de")],
        kinds={"summary": approved("summary")},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de", "fr", "it"]}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summary"]}
    # Meldung ohne Satztext und ohne Detail, mit Regel, Sprache und «hart»
    f = run(report(export_texts(file, review_kinds=kinds)), file, tmp_path / "b")
    msg = f.errors()[0].message
    assert "unknown_fact (de, hart, nicht übersteuert)" in msg
    assert "Testbefund" not in msg and "Satz" not in msg


@pytest.mark.parametrize("kind", ["summary", None], ids=["an_k", "ohne_textart"])
def test_person_name_is_no_hard_rule(tmp_path, kind):
    """Seit config/texts.yaml 0.22.0: person_name ist warn und nicht unter review.hard_checks.
    Als Hinweis sperrt er nichts, auch ohne Freigabe. Ein Befund fail aus einer älteren Datei
    ist weich: Eine Freigabe von Hand hebt ihn ohne Übersteuern auf."""
    assert CFG["checks"]["levels"]["person_name"] == "warn"
    assert "person_name" not in CFG["review"]["hard_checks"]
    file = stored("warn", [rule("person_name", kind, "de", level="warn")])
    assert errors(run(report(export_texts(file)), file, tmp_path)) == {}
    full = {k: approved(k) for k in KINDS}
    file = stored("fail", [rule("person_name", kind, "de")], kinds=full)
    rep = report(export_texts(file, review_kinds={k: ALL for k in KINDS}))
    assert errors(run(rep, file, tmp_path / "frei")) == {}
    # Mutationsprobe: ohne Freigabe von Hand sperrt der alte Befund fail wie jeder weiche
    file["review"].pop("kinds")
    f = run(report(export_texts(file)), file, tmp_path / "ohne")
    shown = ["summary"] if kind else list(KINDS)
    assert errors(f) == {"text_withheld": [KIND_WHERE[k] for k in shown]}
    assert "person_name" in f.errors()[0].message and "weich" in f.errors()[0].message


def test_soft_finding_without_kind_needs_full_release(tmp_path):
    """Weicher Befund ohne Textart: erscheinen dürfen nur voll freigegebene Textarten."""
    rules = [rule("missing_attribution", None)]
    full = {kind: approved(kind) for kind in ("teaser", "summary")}
    file = stored("fail", rules, kinds=full)
    kinds = {kind: {"date": "2026-12-16", "languages": list(LANGS)} for kind in full}
    ok = report(export_texts(file, withheld=("summaryEasy",), review_kinds=kinds))
    assert errors(run(ok, file, tmp_path)) == {}
    shown = report(export_texts(file, review_kinds=kinds))
    found = errors(run(shown, file, tmp_path / "b"))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}


def test_hard_finding_without_kind_blocks_despite_release(tmp_path):
    full = {kind: approved(kind) for kind in KINDS}
    file = stored("fail", [rule("quote_not_found", None)], kinds=full)
    kinds = {kind: {"date": "2026-12-16", "languages": list(LANGS)} for kind in KINDS}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert len(found["text_withheld"]) == 3


def test_outdated_hash_is_error(tmp_path):
    """Sätze nach der Freigabe geändert: Die Freigabe verfällt, der weiche Befund sperrt."""
    entry = approved("summary", ("de",))
    entry["hashes"]["de"] = doc_hash([{"text": "Früherer Satz.", "facts": ["f1"]}])
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")], kinds={"summary": entry})
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert set(found) == {"text_withheld", "text_review_kinds"}
    # Auch ohne review.kinds im Export bleibt der Befund
    found = errors(run(report(export_texts(file)), file, tmp_path / "b"))
    assert set(found) == {"text_withheld"}


def test_hard_checks_missing_makes_every_finding_hard(tmp_path):
    cfg = copy.deepcopy(CFG)
    cfg["review"].pop("hard_checks")
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "de")],
        kinds={"summary": approved("summary")},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": list(LANGS)}}
    rep = report(export_texts(file, review_kinds=kinds))
    assert errors(run(rep, file, tmp_path)) == {}
    assert "text_withheld" in errors(run(rep, file, tmp_path / "b", cfg))


def test_without_per_kind_release_hand_release_does_not_count(tmp_path):
    cfg = copy.deepcopy(CFG)
    cfg["release"]["per_kind"] = False
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "de")],
        kinds={"summary": approved("summary")},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": list(LANGS)}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path, cfg))
    assert "text_withheld" in found


# Harte Regeln von Hand übersteuern (config/texts.yaml 0.19.0) -------------------------------

ALL = {"date": "2026-12-16", "languages": list(LANGS)}
SUMMARY = "nr-5216: businesses[26.001].texts.summary"


def test_not_overridable_follows_doc():
    """N (docs/texte.md, «Nie übersteuerbar»): review.not_overridable mit missing_text und
    quote_not_found; fehlt der Eintrag, nur missing_text."""
    assert set(CFG["review"]["not_overridable"]) == {"missing_text", "quote_not_found"}
    assert not_overridable(CFG) == {"missing_text", "quote_not_found"}
    cfg = copy.deepcopy(CFG)
    cfg["review"].pop("not_overridable")
    assert not_overridable(cfg) == {"missing_text"}
    assert not_overridable({}) == {"missing_text"}


def test_overridden_rules_follow_doc():
    """O(K, L): Einträge von overrides[L], die Text sind und nicht in N stehen, nur bei approved
    und L in H(K); sonst leer (overrides fehlt, kein Objekt, overrides[L] keine Liste)."""
    file = stored()
    given = {"de": ["person_name", 7, "quote_not_found", "missing_text"], "fr": ["fact_marker"]}
    entry = approved("summary", overrides=given)
    entry["hashes"]["fr"] = "000000000000"  # fr nicht mehr gültig freigegeben
    file["review"]["kinds"] = {
        "summary": entry,
        "teaser": approved("teaser", ("de",), overrides={"de": "person_name", "fr": ["x"]}),
        "summaryEasy": {**approved("summaryEasy", overrides={"de": ["x"]}), "status": "rejected"},
    }
    never = not_overridable(CFG)
    got = overridden_rules(file, hand_released(file, LANGS), LANGS, never)
    assert got == {
        "teaser": {"de": set(), "fr": set(), "it": set()},
        "summary": {"de": {"person_name"}, "fr": set(), "it": set()},
        "summaryEasy": {"de": set(), "fr": set(), "it": set()},
    }
    # N aus dem Aufruf: nur missing_text (Konfiguration ohne not_overridable)
    got = overridden_rules(file, hand_released(file, LANGS), LANGS, {"missing_text"})
    assert got["summary"]["de"] == {"person_name", "quote_not_found"}
    file["review"]["kinds"]["summary"]["overrides"] = ["de"]
    got = overridden_rules(file, hand_released(file, LANGS), LANGS, never)
    assert got["summary"] == {"de": set(), "fr": set(), "it": set()}


def test_overridden_hard_finding_is_allowed(tmp_path):
    """Beispiel der Doku: sentence_without_fact an summary in de, summary voll gültig freigegeben
    mit overrides {de: [sentence_without_fact]}: Die Zusammenfassung darf erscheinen, Export warn,
    review.kinds in der Form {date, languages}."""
    file = stored(
        "fail",
        [rule("sentence_without_fact", "summary", "de")],
        kinds={"summary": approved("summary", overrides={"de": ["sentence_without_fact"]})},
    )
    rep = report(export_texts(file, review_kinds={"summary": ALL}))
    assert errors(run(rep, file, tmp_path)) == {}
    # Ohne KI-Prüfung: voll von Hand freigegebene Textarten brauchen keine (Schritt 5)
    bare = copy.deepcopy(file)
    del bare["checks"]["ai"]
    bare["review"]["kinds"].update(teaser=approved("teaser"), summaryEasy=approved("summaryEasy"))
    rep = report(export_texts(bare, ai=False, review_kinds={kind: ALL for kind in KINDS}))
    assert errors(run(rep, bare, tmp_path / "ohne_ki")) == {}
    # Mutationsprobe: einfache Sprache nicht freigegeben, ohne KI-Prüfung nicht erlaubt
    del bare["review"]["kinds"]["summaryEasy"]
    rep = report(export_texts(bare, ai=False, review_kinds={k: ALL for k in KINDS[:2]}))
    found = errors(run(rep, bare, tmp_path / "ohne_ki_b"))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e.__setitem__("overrides", {"fr": ["sentence_without_fact"]}),
        lambda e: e.__setitem__("overrides", {"de": ["fact_marker"]}),
        lambda e: e.pop("overrides"),
        lambda e: e.__setitem__("overrides", {"de": "sentence_without_fact"}),
        lambda e: e.__setitem__("overrides", ["sentence_without_fact"]),
    ],
    ids=["andere_sprache", "andere_regel", "ohne_overrides", "keine_liste", "kein_objekt"],
)
def test_hard_finding_not_overridden_is_error(tmp_path, mutate):
    """Mutationsprobe (Doku): overrides einer anderen Sprache oder einer anderen Regel, ohne
    overrides oder in falscher Form: Die erschienene Zusammenfassung ist rot."""
    entry = approved("summary", overrides={"de": ["sentence_without_fact"]})
    mutate(entry)
    file = stored(
        "fail", [rule("sentence_without_fact", "summary", "de")], kinds={"summary": entry}
    )
    rep = report(export_texts(file, review_kinds={"summary": ALL}))
    f = run(rep, file, tmp_path)
    assert errors(f) == {"text_withheld": [SUMMARY]}
    msg = f.errors()[0].message
    assert "sentence_without_fact (de, hart, nicht übersteuert)" in msg and "Testbefund" not in msg
    # Gegenprobe: mit gesperrter Zusammenfassung ist derselbe Export richtig
    ok = report(export_texts(file, withheld=("summary",)))
    assert errors(run(ok, file, tmp_path / "gesperrt")) == {}


def test_override_without_valid_release_is_error(tmp_path):
    """Hash für de veraltet (Satz nach der Freigabe geändert): de nicht in H(K), also ist auch
    overrides[de] ungültig, der harte Befund sperrt. Export mit H(K) = fr, it."""
    entry = approved("summary", overrides={"de": ["sentence_without_fact"]})
    entry["hashes"]["de"] = doc_hash([{"text": "Früherer Satz.", "facts": ["f1"]}])
    file = stored(
        "fail", [rule("sentence_without_fact", "summary", "de")], kinds={"summary": entry}
    )
    partial = {"summary": {"date": "2026-12-16", "languages": ["fr", "it"]}}
    f = run(report(export_texts(file, review_kinds=partial)), file, tmp_path)
    assert errors(f) == {"text_withheld": [SUMMARY]}
    assert "sentence_without_fact (de, hart, nicht übersteuert)" in f.errors()[0].message
    # de nicht unter languages der Freigabe: ebenso ungültig
    entry = approved("summary", ("fr", "it"), overrides={"de": ["sentence_without_fact"]})
    file["review"]["kinds"] = {"summary": entry}
    found = errors(run(report(export_texts(file, review_kinds=partial)), file, tmp_path / "b"))
    assert found == {"text_withheld": [SUMMARY]}
    # Abgelehnt mit overrides: nie erschienen
    file["review"]["kinds"] = {"summary": {**REJECTED, "overrides": {"de": ["x"]}}}
    found = errors(run(report(export_texts(file)), file, tmp_path / "c"))
    assert found == {"text_withheld": [SUMMARY]}


def test_other_hard_rule_blocks_again(tmp_path):
    """Übersteuert ist nur die genannte Regel: ein harter Befund einer anderen Regel sperrt."""
    file = stored(
        "fail",
        [rule("sentence_without_fact", "summary", "de"), rule("fact_marker", "summary", "de")],
        kinds={"summary": approved("summary", overrides={"de": ["sentence_without_fact"]})},
    )
    f = run(report(export_texts(file, review_kinds={"summary": ALL})), file, tmp_path)
    assert errors(f) == {"text_withheld": [SUMMARY]}
    msg = f.errors()[0].message
    assert "fact_marker (de, hart, nicht übersteuert)" in msg and "sentence_without_fact" not in msg
    entry = file["review"]["kinds"]["summary"]
    entry["overrides"] = {"de": ["fact_marker", "sentence_without_fact"]}
    rep = report(export_texts(file, review_kinds={"summary": ALL}))
    assert errors(run(rep, file, tmp_path / "beide")) == {}


def test_hard_finding_without_lang_needs_override_in_every_language(tmp_path):
    """Befund an K ohne lang gilt für jede Sprache: übersteuert erst mit dem check in O(K, L)
    jeder Sprache."""
    every = {lang: ["fact_marker"] for lang in LANGS}
    file = stored(
        "fail",
        [rule("fact_marker", "summary")],
        kinds={"summary": approved("summary", overrides=every)},
    )
    rep = report(export_texts(file, review_kinds={"summary": ALL}))
    assert errors(run(rep, file, tmp_path)) == {}
    file["review"]["kinds"]["summary"]["overrides"] = {"de": ["fact_marker"], "fr": ["fact_marker"]}
    f = run(rep, file, tmp_path / "ohne_it")
    assert errors(f) == {"text_withheld": [SUMMARY]}
    assert "fact_marker (it, hart, nicht übersteuert)" in f.errors()[0].message


def test_hard_finding_without_kind_needs_full_release_and_every_language(tmp_path):
    """Harter Befund ohne Textart (Schritt 4, z. B. unknown_fact in einem Fakt): K muss voll von
    Hand freigegeben sein und den check in O(K, L) jeder Sprache haben; die Sprache des Befunds
    spielt dafür keine Rolle."""
    every = {lang: ["unknown_fact"] for lang in LANGS}
    full = {kind: approved(kind, overrides=every) for kind in KINDS}
    file = stored("fail", [rule("unknown_fact", None, "de")], kinds=full)
    rep = report(export_texts(file, review_kinds={kind: ALL for kind in KINDS}))
    assert errors(run(rep, file, tmp_path)) == {}
    # Mutationsprobe: summaryEasy übersteuert nur in de (der Sprache des Befunds)
    file["review"]["kinds"]["summaryEasy"]["overrides"] = {"de": ["unknown_fact"]}
    f = run(rep, file, tmp_path / "nur_de")
    assert errors(f) == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}
    assert "nicht übersteuert in fr, it" in f.errors()[0].message
    # Gegenprobe: dieselbe Datei mit gesperrter einfacher Sprache ist richtig
    two = {kind: ALL for kind in KINDS[:2]}
    ok = report(export_texts(file, withheld=("summaryEasy",), review_kinds=two))
    assert errors(run(ok, file, tmp_path / "gesperrt")) == {}
    # Mutationsprobe: Zusammenfassung übersteuert überall, aber nur in de und fr freigegeben
    file["review"]["kinds"]["summary"] = approved("summary", ("de", "fr"), overrides=every)
    two["summary"] = {"date": "2026-12-16", "languages": ["de", "fr"]}
    ok = report(export_texts(file, withheld=("summaryEasy",), review_kinds=two))
    f = run(ok, file, tmp_path / "nicht_voll")
    assert errors(f) == {"text_withheld": [SUMMARY]}
    assert "Textart nicht voll freigegeben" in f.errors()[0].message


@pytest.mark.parametrize(
    ("finding", "texts_de"),
    [
        (rule("missing_text", "summary", "de"), None),
        (rule("missing_text", "summary", "de"), []),
        (rule("missing_text", "summary"), None),
        (rule("missing_text", None), None),
    ],
    ids=["an_k", "ohne_satz", "ohne_lang", "ohne_textart"],
)
def test_missing_text_is_never_overridden(tmp_path, finding, texts_de):
    """missing_text lässt sich nie übersteuern, auch mit gültiger Freigabe und der Regel unter
    overrides in jeder Sprache (Freigabe von Hand, Schritt 3)."""
    file = stored("fail", [finding])
    if texts_de is not None:
        file["texts"]["de"]["summary"] = texts_de
    every = {lang: ["missing_text"] for lang in LANGS}
    file["review"]["kinds"] = {kind: approved(kind, file=file, overrides=every) for kind in KINDS}
    kinds = {kind: ALL for kind in KINDS}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert SUMMARY in found.pop("text_withheld")
    assert found == ({"text_language_missing": [SUMMARY]} if texts_de == [] else {})


def test_hard_checks_missing_every_rule_can_be_overridden(tmp_path):
    """Ohne review.hard_checks ist jede Regel hart und lässt sich übersteuern, ausser denen unter
    review.not_overridable."""
    cfg = copy.deepcopy(CFG)
    cfg["review"].pop("hard_checks")
    entry = approved("summary", overrides={"de": ["number_not_in_quotes"]})
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")], kinds={"summary": entry})
    rep = report(export_texts(file, review_kinds={"summary": ALL}))
    assert errors(run(rep, file, tmp_path, cfg)) == {}
    entry["overrides"] = {"fr": ["number_not_in_quotes"]}
    assert errors(run(rep, file, tmp_path / "b", cfg)) == {"text_withheld": [SUMMARY]}
    # Mutationsprobe: quote_not_found steht in N, auch ohne hard_checks nie übersteuert
    entry = approved("summary", overrides={"de": ["quote_not_found"]})
    file = stored("fail", [rule("quote_not_found", "summary", "de")], kinds={"summary": entry})
    assert errors(run(rep, file, tmp_path / "c", cfg)) == {"text_withheld": [SUMMARY]}


KIND_WHERE = {kind: f"nr-5216: businesses[26.001].texts.{kind}" for kind in KINDS}


@pytest.mark.parametrize("code", ["quote_not_found", "missing_text"])
@pytest.mark.parametrize("kind", ["summary", None], ids=["an_k", "ohne_textart"])
def test_not_overridable_rule_under_overrides_lifts_nothing(tmp_path, code, kind):
    """«Nie übersteuerbar»: Steht eine Regel aus N (review.not_overridable) in einer Datei unter
    overrides, hebt sie nichts auf, auch mit voller gültiger Freigabe und der Regel in jeder
    Sprache. Beispiel der Doku: quote_not_found ohne Textart, lang de, jede Textart voll
    freigegeben, overrides in jeder Sprache: keine Textart darf erscheinen."""
    every = {lang: [code] for lang in LANGS}
    file = stored("fail", [rule(code, kind, "de")])
    file["review"]["kinds"] = {k: approved(k, overrides=every) for k in KINDS}
    rep = report(export_texts(file, review_kinds={k: ALL for k in KINDS}))
    f = run(rep, file, tmp_path)
    shown = [kind] if kind else list(KINDS)
    assert errors(f) == {"text_withheld": [KIND_WHERE[k] for k in shown]}
    msg = f.errors()[0].message
    if kind:
        assert f"{code} (de, hart, nicht übersteuert)" in msg
    else:
        assert f"{code} (ohne Textart, hart, nicht übersteuert in de, fr, it)" in msg
    assert "Testbefund" not in msg
    # Gegenprobe der Doku: mit fact_marker statt der Regel aus N dürfen alle Textarten erscheinen
    file["checks"]["rules"] = [rule("fact_marker", kind, "de")]
    every = {lang: ["fact_marker"] for lang in LANGS}
    file["review"]["kinds"] = {k: approved(k, overrides=every) for k in KINDS}
    assert errors(run(rep, file, tmp_path / "fact_marker")) == {}


@pytest.mark.parametrize("kind", ["summary", None], ids=["an_k", "ohne_textart"])
def test_without_not_overridable_only_missing_text(tmp_path, kind):
    """Fehlt review.not_overridable, ist nur missing_text nie übersteuerbar: quote_not_found
    lässt sich dann übersteuern (mit der Konfiguration des Repos nicht), missing_text nie."""
    cfg = copy.deepcopy(CFG)
    cfg["review"].pop("not_overridable")
    for code, ok in (("quote_not_found", True), ("missing_text", False)):
        every = {lang: [code] for lang in LANGS}
        file = stored("fail", [rule(code, kind, "de")])
        file["review"]["kinds"] = {k: approved(k, overrides=every) for k in KINDS}
        rep = report(export_texts(file, review_kinds={k: ALL for k in KINDS}))
        shown = [kind] if kind else list(KINDS)
        red = {"text_withheld": [KIND_WHERE[k] for k in shown]}
        assert errors(run(rep, file, tmp_path / code, cfg)) == ({} if ok else red)
        # Mit review.not_overridable des Repos ist beides rot
        assert errors(run(rep, file, tmp_path / f"{code}_repo")) == red


def test_overrides_not_in_export(tmp_path):
    """review.kinds im Export behält die Form {date, languages}; overrides stehen nicht darin."""
    file = stored(
        "fail",
        [rule("sentence_without_fact", "summary", "de")],
        kinds={"summary": approved("summary", overrides={"de": ["sentence_without_fact"]})},
    )
    kinds = {"summary": {**ALL, "overrides": {"de": ["sentence_without_fact"]}}}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path))
    assert found == {"text_review_kinds": ["nr-5216: businesses[26.001].texts.review.kinds"]}


def test_without_file_hash_overrides_count(tmp_path):
    """fileHash fehlt, gleiche Sätze: Auch der eingeschränkte Vergleich hebt übersteuerte harte
    Befunde auf (erster Punkt der Nachrechnung), andere nicht."""
    entry = approved("summary", overrides={"de": ["sentence_without_fact"]})
    file = stored(
        "fail", [rule("sentence_without_fact", "summary", "de")], kinds={"summary": entry}
    )
    rep = report(export_texts(file))
    assert errors(run(rep, file, tmp_path, file_hash=None)) == {}
    entry["overrides"] = {"fr": ["sentence_without_fact"]}
    found = errors(run(rep, file, tmp_path / "b", file_hash=None))
    assert found == {"text_withheld": [SUMMARY]}


# Ablehnung ----------------------------------------------------------------------------------


def test_rejected_kind_shown_is_error(tmp_path):
    rejected = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}
    file = stored(kinds={"summaryEasy": rejected})
    found = errors(run(report(export_texts(file)), file, tmp_path))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}
    ok = report(export_texts(file, withheld=("summaryEasy",)))
    assert errors(run(ok, file, tmp_path / "b")) == {}


def test_rejected_teaser_shows_nothing(tmp_path):
    rejected = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}
    file = stored(kinds={"teaser": rejected})
    found = errors(run(report(export_texts(file)), file, tmp_path))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.teaser"]}


def test_withheld_by_rejection_without_ai_check_is_allowed(tmp_path):
    rejected = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}
    file = stored(
        "warn", [rule("ai_check_missing", None, level="warn")], ai={}, kinds={"summary": rejected}
    )
    rep = report(export_texts(file, withheld=("summary",), ai=False))
    assert errors(run(rep, file, tmp_path)) == {}


def test_withheld_without_ai_check_otherwise_is_error(tmp_path):
    """Ohne KI-Prüfung, nicht abgelehnt, erschienene nicht voll freigegeben: wie bisher rot."""
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")], ai={})
    rep = report(export_texts(file, withheld=("summary",), ai=False))
    found = errors(run(rep, file, tmp_path))
    assert "nr-5216: businesses[26.001].texts.checks.aiCheck" in found["text_withheld"]
    # Ohne Datei ist die Ausnahme nicht belegt
    found = errors(run(rep, None, tmp_path / "leer"))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.checks.aiCheck"]}


def test_withheld_without_ai_check_when_shown_fully_released(tmp_path):
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summaryEasy", "de")],
        ai={},
        kinds={"teaser": approved("teaser"), "summary": approved("summary")},
    )
    kinds = {kind: {"date": "2026-12-16", "languages": list(LANGS)} for kind in KINDS[:2]}
    rep = report(export_texts(file, withheld=("summaryEasy",), ai=False, review_kinds=kinds))
    assert errors(run(rep, file, tmp_path)) == {}


# KI-Prüfung (Schritt 5, nur bei checks.status fail) ---------------------------------------------


def test_partial_release_needs_ai_check(tmp_path):
    """Datei fail, weicher Befund in fr freigegeben, aber keine KI-Prüfung: Die Textart ist nicht
    voll freigegeben, de nicht von Hand (A(K) gilt nicht), und darf nicht erscheinen."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "fr")],
        ai={},
        kinds={"summary": approved("summary", ("fr",))},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["fr"]}}
    rep = report(export_texts(file, ai=False, review_kinds=kinds))
    found = errors(run(rep, file, tmp_path))
    assert set(found["text_withheld"]) == {
        f"nr-5216: businesses[26.001].texts.{kind}" for kind in KINDS
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda ai: ai["kindHashes"].__setitem__("summary", "000000000000"),
        lambda ai: ai["model"].__setitem__("family", "gemma"),
        lambda ai: ai["model"].pop("family"),
    ],
    ids=["veraltet", "gleiche_familie", "familie_unbekannt"],
)
def test_ai_check_must_be_current_and_independent(tmp_path, mutate):
    """Nur fr von Hand freigegeben (A(K) gilt nicht): Schritt 5 verlangt eine aktuelle
    KI-Prüfung aus einer anderen Familie. Mit de von Hand: tests/test_checks_texts_ai_needed.py."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "fr")],
        kinds={"summary": approved("summary", ("fr",))},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["fr"]}}
    rep = report(export_texts(file, review_kinds=kinds))
    assert errors(run(rep, file, tmp_path)) == {}
    mutate(file["checks"]["ai"])
    found = errors(run(rep, file, tmp_path / "b"))
    assert "nr-5216: businesses[26.001].texts.summary" in found["text_withheld"]


def test_ai_check_not_needed_without_fail(tmp_path):
    """Texte mit ok oder warn ohne KI-Prüfung (etwa aus dem Chat) erscheinen weiter."""
    file = stored("warn", [rule("ai_check_missing", None, level="warn")], ai={})
    assert errors(run(report(export_texts(file, ai=False)), file, tmp_path)) == {}


# review.kinds im Export ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "kinds",
    [
        None,  # fehlt, obwohl gültig freigegeben
        {"summary": {"date": "2026-12-16", "languages": ["de", "fr"]}},  # fr nicht gültig
        {"summary": {"date": "2026-12-15", "languages": ["de"]}},  # anderes Datum
        {
            "summary": {"date": "2026-12-16", "languages": ["de"]},
            "teaser": {"date": "2026-12-16", "languages": ["de"]},
        },
        {},
    ],
    ids=["fehlt", "sprache", "datum", "textart", "leer"],
)
def test_review_kinds_must_match_file(tmp_path, kinds):
    file = stored(kinds={"summary": approved("summary", ("de",))})
    good = {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    assert errors(run(report(export_texts(file, review_kinds=good)), file, tmp_path)) == {}
    found = errors(run(report(export_texts(file, review_kinds=kinds)), file, tmp_path / "b"))
    assert found == {"text_review_kinds": ["nr-5216: businesses[26.001].texts.review.kinds"]}


def test_review_kinds_only_for_shown_kinds(tmp_path):
    """Freigabe von Hand einer gesperrten Textart steht nicht im Export."""
    file = stored(
        "fail",
        [rule("unknown_fact", "summary", "de")],
        kinds={"summary": approved("summary")},
    )
    rep = report(export_texts(file, withheld=("summary",)))
    assert errors(run(rep, file, tmp_path)) == {}
    kinds = {"summary": {"date": "2026-12-16", "languages": list(LANGS)}}
    rep = report(export_texts(file, withheld=("summary",), review_kinds=kinds))
    assert set(errors(run(rep, file, tmp_path / "b"))) == {"text_review_kinds"}


def test_review_kinds_date_from_yaml_date(tmp_path):
    """date ohne Anführungszeichen ist in YAML ein Datum; im Export steht es als ISO-Text."""
    file = stored(kinds={"summary": approved("summary", ("de",), date=dt.date(2026, 12, 16))})
    assert "date: 2026-12-16" in yaml.safe_dump(file)
    good = {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    assert errors(run(report(export_texts(file, review_kinds=good)), file, tmp_path)) == {}


@pytest.mark.parametrize(
    ("kinds", "path"),
    [
        ({"summary": {"date": "2026-12-16", "languages": ["fr", "de"]}}, "summary.languages"),
        ({"summary": {"date": "2026-12-16", "languages": ["de", "de"]}}, "summary.languages"),
        ({"summary": {"date": "2026-12-16", "languages": ["rm"]}}, "summary.languages"),
        ({"summary": {"date": "2026-12-16", "languages": []}}, "summary.languages"),
        ({"summary": {"date": None, "languages": ["de"]}}, "summary.date"),
        ({"summaryEasy": {"date": "2026-12-16", "languages": ["de"]}}, "summaryEasy"),
        ({}, ""),
    ],
)
def test_review_kinds_form_without_file(tmp_path, kinds, path):
    """Ohne Datei (oder mit neueren Sätzen) nur die Form: erschienene Textarten, Sprachen in der
    Reihenfolge de, fr, it, je einmal, Datum als Text."""
    file = stored()
    rep = report(export_texts(file, withheld=("summaryEasy",), review_kinds=kinds))
    found = errors(run(rep, None, tmp_path))
    where = "nr-5216: businesses[26.001].texts.review.kinds" + (f".{path}" if path else "")
    assert found == {"text_review_kinds": [where]}


# Status im Export ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("file_status", "withheld", "exported", "bad"),
    [
        ("ok", (), "ok", False),
        ("ok", (), "warn", True),
        ("warn", (), "ok", True),
        ("fail", ("summary",), "warn", False),
    ],
)
def test_status_follows_file(tmp_path, file_status, withheld, exported, bad):
    rules = [rule("number_not_in_quotes", "summary", "de")] if file_status == "fail" else []
    file = stored(file_status, rules)
    found = errors(run(report(export_texts(file, withheld, status=exported)), file, tmp_path))
    assert ("text_status" in found) == bad


def test_file_fail_released_by_hand_is_warn(tmp_path):
    """Datei fail, alle Befunde von Hand aufgehoben: Export warn, nie ok."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "de")],
        kinds={"summary": approved("summary", ("de",))},
    )
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de"]}}
    found = errors(run(report(export_texts(file, status="ok", review_kinds=kinds)), file, tmp_path))
    assert found == {"text_status": ["nr-5216: businesses[26.001].texts.checks.status"]}


# Datei neuer als der Export -----------------------------------------------------------------


def test_without_file_hash_other_sentences_are_not_compared(tmp_path):
    """fileHash fehlt und die Sätze weichen ab: Die Prüfung vergleicht nichts (auch keine
    Ablehnung und keinen Befund)."""
    rejected = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}
    file = stored(kinds={"summaryEasy": rejected})
    file["checks"]["rules"] = [rule("number_not_in_quotes", "summary", "de")]
    file["checks"]["status"] = "fail"
    rep = report(export_texts(file))
    rep["businesses"][str(BID)]["texts"]["summary"]["de"][0]["text"] = "Älterer Satz."
    assert errors(run(rep, file, tmp_path, file_hash=None)) == {}
    # Mit fileHash der Datei ist es derselbe Export aus dieser Datei: rot
    found = errors(run(rep, file, tmp_path / "b"))
    assert sorted(found["text_withheld"]) == [
        "nr-5216: businesses[26.001].texts.summary",
        "nr-5216: businesses[26.001].texts.summaryEasy",
    ]
    assert found["text_file_mismatch"] == ["nr-5216: businesses[26.001].texts.summary.de"]


def test_file_without_status_still_checks_findings(tmp_path):
    """Datei ohne checks.status (unvollständig): Aus dem Status folgt nichts, die Befunde gelten."""
    file = stored()
    del file["checks"]["status"]
    assert errors(run(report(export_texts(file)), file, tmp_path)) == {}
    file["checks"]["rules"] = [rule("banned_term", "teaser", "fr")]
    found = errors(run(report(export_texts(file)), file, tmp_path / "b"))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.teaser"]}


def test_legislature_compares_without_facts(tmp_path):
    """Legislatur und Sachbereich führen keine Belege: Vergleich nur über den Text."""
    rejected = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}
    file = stored(kinds={"summaryEasy": rejected})
    rep = report(export_texts(file, facts=False), kind="legislature")
    found = errors(run(rep, file, tmp_path))
    assert found == {"text_withheld": ["nr-leg52: businesses[26.001].texts.summaryEasy"]}


# Vergleich nach texts.fileHash (Nachrechnung) ------------------------------------------------

REJECTED = {"status": "rejected", "date": "2026-12-16", "languages": [], "hashes": {}}


def infos(f: Findings) -> list[str]:
    return [x.code for x in f.items if x.severity == "info"]


def test_file_hash_follows_doc():
    """SHA-256 über die Bytes der Datei, die ersten 12 Hex-Zeichen klein."""
    assert file_hash(b"id: 20260001\n") == "22fc94db6ce2"
    assert file_hash("Zusammenfassung: «Ablehnung»\n".encode()) == "fc9b76635470"


def test_file_hash_must_be_twelve_lower_hex(tmp_path):
    file = stored()
    rep = report(export_texts(file))
    good = doc_file_hash(file)
    for i, bad in enumerate([good.upper(), hashlib.sha256(file_bytes(file)).hexdigest(), 12]):
        found = errors(run(rep, file, tmp_path / str(i), file_hash=bad))
        assert found == {"text_file_hash": ["nr-5216: businesses[26.001].texts.fileHash"]}


def test_old_export_after_approval_without_edit(tmp_path):
    """deploy.yml baut aus dem alten Release, die Datei hat seither eine Freigabe ohne
    Bearbeitung (Review R1): gleiche Sätze, anderer fileHash. Kein Fehler, nur ein Hinweis."""
    before = stored()
    old = report(export_texts(before))
    after = copy.deepcopy(before)
    after["review"]["kinds"] = {"summary": approved("summary")}
    f = run(old, after, tmp_path, file_hash=doc_file_hash(before))
    assert errors(f) == {} and infos(f) == ["text_file_not_compared"]
    # Mutationsprobe: derselbe Export mit dem fileHash der neuen Datei ist rot
    found = errors(run(old, after, tmp_path / "b"))
    assert found == {"text_review_kinds": ["nr-5216: businesses[26.001].texts.review.kinds"]}


def test_old_export_after_rejection(tmp_path):
    before = stored()
    old = report(export_texts(before))
    after = copy.deepcopy(before)
    after["review"]["kinds"] = {"summaryEasy": REJECTED}
    f = run(old, after, tmp_path, file_hash=doc_file_hash(before))
    assert errors(f) == {} and infos(f) == ["text_file_not_compared"]
    found = errors(run(old, after, tmp_path / "b"))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}


def test_other_file_hash_skips_withheld_without_ai_check(tmp_path):
    """Zusammenfassung ohne KI-Prüfung abgelehnt und exportiert, danach die Ablehnung
    aufgehoben: Mit abweichendem fileHash oder ohne Datei wird die gesperrte Textart nicht mit
    der Datei verglichen. Ohne fileHash ist sie ein Fehler, auch mit Ablehnung in der Datei."""
    before = stored(
        "warn", [rule("ai_check_missing", None, level="warn")], ai={}, kinds={"summary": REJECTED}
    )
    rep = report(export_texts(before, withheld=("summary",), ai=False))
    after = copy.deepcopy(before)
    after["review"]["kinds"] = {}
    f = run(rep, after, tmp_path / "a", file_hash=doc_file_hash(before))
    assert errors(f) == {} and infos(f) == ["text_file_not_compared"]
    f = run(rep, None, tmp_path / "leer", file_hash=doc_file_hash(before))
    assert errors(f) == {} and infos(f) == ["text_file_not_compared"]
    assert errors(run(rep, before, tmp_path / "vorher")) == {}  # voll: Ablehnung belegt
    where = "nr-5216: businesses[26.001].texts.checks.aiCheck"
    assert errors(run(rep, after, tmp_path / "voll")) == {"text_withheld": [where]}
    for i, file in enumerate([after, before, None]):
        found = errors(run(rep, file, tmp_path / f"ohne{i}", file_hash=None))
        assert found == {"text_withheld": [where]}


def _drop_second(sents: list) -> None:
    del sents[1]


def _swap(sents: list) -> None:
    sents.reverse()


def _add_sentence(sents: list) -> None:
    sents.append({"text": "Ein dritter Satz.", "facts": []})


def _edit_first(sents: list) -> None:
    sents[0]["text"] = sents[0]["text"].replace("eins", "drei")


def _pad_first(sents: list) -> None:
    sents[0]["text"] = " " + sents[0]["text"]


def _empty(sents: list) -> None:
    sents.clear()


@pytest.mark.parametrize(
    "mutate, first, counts",
    [
        (_edit_first, 0, (2, 2)),
        (_drop_second, 1, (2, 1)),
        (_add_sentence, 2, (2, 3)),
        (_swap, 0, (2, 2)),
        (_pad_first, 0, (2, 2)),
        (_empty, 0, (2, 0)),
    ],
    ids=["satz_anders", "satz_fehlt", "satz_mehr", "folge_anders", "leerraum_am_rand", "leer"],
)
def test_full_compare_sentences_must_match_file(tmp_path, mutate, first, counts):
    """Mutationsprobe (fileHash gleich der Datei): Gibt der Export die Sätze einer erschienenen
    Textart in einer Sprache nicht wieder, ist das rot, mit Ort, erstem abweichendem Satz und
    Anzahl der Sätze, nie mit Satztext."""
    file = stored()
    rep = report(export_texts(file))
    mutate(rep["businesses"][str(BID)]["texts"]["summaryEasy"]["fr"])
    f = run(rep, file, tmp_path)
    found = errors(f)
    where = "nr-5216: businesses[26.001].texts.summaryEasy"
    assert found.pop("text_file_mismatch") == [f"{where}.fr"]
    assert found == ({"text_language_missing": [where]} if mutate is _empty else {})
    (x,) = [x for x in f.errors() if x.code == "text_file_mismatch"]
    assert f"[{first}]" in x.message and "Satz eins" not in x.message
    assert (x.expected, x.actual) == (f"{counts[0]} Sätze", f"{counts[1]} Sätze")
    # Ohne fileHash vergleicht die Prüfung bei anderen Sätzen nichts, mit anderem nur Hinweis
    assert "text_file_mismatch" not in errors(run(rep, file, tmp_path / "ohne", file_hash=None))
    f = run(rep, file, tmp_path / "alt", file_hash="0" * 12)
    assert "text_file_mismatch" not in errors(f) and infos(f) == ["text_file_not_compared"]


def test_full_compare_sentences_match(tmp_path):
    """Nicht-Treffer: Leerraum am Rand der Datei fällt im Export weg, Belege zählen nicht (nur
    der Text), eine gesperrte Textart wird nicht verglichen."""
    file = stored()
    file["texts"]["it"]["teaser"][0]["text"] = "  Satz eins teaser it.\n"
    rep = report(export_texts(file))
    rep["businesses"][str(BID)]["texts"]["teaser"]["it"][0]["facts"] = []
    assert errors(run(rep, file, tmp_path)) == {}
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")])
    rep = report(export_texts(file, withheld=("summary",)))
    assert errors(run(rep, file, tmp_path / "gesperrt")) == {}
    # Mutationsprobe: Sätze einer Sprache in einer anderen
    texts = rep["businesses"][str(BID)]["texts"]
    texts["teaser"]["de"] = copy.deepcopy(texts["teaser"]["fr"])
    found = errors(run(rep, file, tmp_path / "sprache"))
    assert found == {"text_file_mismatch": ["nr-5216: businesses[26.001].texts.teaser.de"]}


def test_without_file_hash_only_findings(tmp_path):
    """fileHash fehlt, gleiche Sätze: review.kinds, Ablehnung und Status werden nicht
    verglichen (die Datei kann neuer sein), Befunde ohne gültige Freigabe schon."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "de")],
        kinds={"summary": approved("summary", ("de",)), "summaryEasy": REJECTED},
    )
    rep = report(export_texts(file, status="ok"))
    f = run(rep, file, tmp_path, file_hash=None)
    assert errors(f) == {} and infos(f) == []
    # Mit fileHash: review.kinds, Ablehnung und Status rot
    found = errors(run(rep, file, tmp_path / "voll"))
    assert set(found) == {"text_withheld", "text_review_kinds", "text_status"}
    # Mutationsprobe: Freigabe ungültig (Sätze nach der Freigabe geändert), Befund bleibt
    file["review"]["kinds"]["summary"]["hashes"]["de"] = "000000000000"
    found = errors(run(rep, file, tmp_path / "b", file_hash=None))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.summary"]}


def test_without_file_hash_ai_check_still_needed(tmp_path):
    """Erster Punkt der Nachrechnung samt Schritt 5: Datei fail, Textart nur teilweise von
    Hand freigegeben (nur fr, A(K) gilt nicht), ohne KI-Prüfung: auch ohne fileHash rot."""
    file = stored(
        "fail",
        [rule("number_not_in_quotes", "summary", "fr")],
        ai={},
        kinds={"summary": approved("summary", ("fr",))},
    )
    rep = report(export_texts(file, ai=False))
    found = errors(run(rep, file, tmp_path, file_hash=None))
    assert "nr-5216: businesses[26.001].texts.summary" in found["text_withheld"]


# Regel 8: Vorstoss mit Antrag des Bundesrats --------------------------------------------------


def motion(easy_cites=(), rejected=("summary",)) -> dict:
    """Vorstoss aus dem Chat (ohne KI-Prüfung): Belegliste mit dem Antrag des Bundesrats (f3),
    die einfache Sprache nennt ihn in den Sprachen easy_cites."""
    file = stored("warn", [rule("ai_check_missing", None, level="warn")], ai={})
    file["source"] = {"fields": ["title", "submittedText", "responseProposal", "response"]}
    file["facts"] = [
        {"id": "f1", "field": "submittedText", "lang": "de"},
        {"id": "f2", "field": "submittedText", "lang": "de"},
        {"id": "f3", "field": "responseProposal", "lang": "de"},
    ]
    for lang in easy_cites:
        file["texts"][lang]["summaryEasy"][1]["facts"] = ["f1", "f3"]
    file["review"]["kinds"] = {kind: REJECTED for kind in rejected}
    return file


def cite_everywhere(file: dict, field: str = "responseProposal") -> None:
    """Die einfache Sprache nennt f3 in jeder Sprache; f3 stammt aus field."""
    file["facts"][2]["field"] = field
    for lang in LANGS:
        file["texts"][lang]["summaryEasy"][0]["facts"] = ["f3"]


def test_rule8_withheld_easy_without_ai_check_is_allowed(tmp_path):
    """Zusammenfassung abgelehnt, einfache Sprache ohne Antrag des Bundesrats: Regel 8 sperrt
    sie, auch ohne KI-Prüfung erlaubt (Beispiel der Doku)."""
    file = motion()
    rep = report(export_texts(file, withheld=("summary", "summaryEasy"), ai=False))
    assert errors(run(rep, file, tmp_path)) == {}
    # Antrag nur in de und fr genannt: in it fehlt er, Regel 8 sperrt weiter
    file = motion(easy_cites=("de", "fr"))
    assert errors(run(rep, file, tmp_path / "b")) == {}
    # f3 in jeder Sprache, aber aus einem anderen Feld: kein Antrag, Regel 8 sperrt weiter
    file = motion()
    cite_everywhere(file, "submittedText")
    assert errors(run(rep, file, tmp_path / "c")) == {}


@pytest.mark.parametrize(
    "mutate",
    [
        lambda file: file["source"]["fields"].remove("responseProposal"),
        lambda file: cite_everywhere(file),
        lambda file: cite_everywhere(file, "response"),
    ],
    ids=["ohne_antrag_in_der_quelle", "antrag_in_jeder_sprache", "stellungnahme_in_jeder"],
)
def test_rule8_exception_needs_its_conditions(tmp_path, mutate):
    """Mutationsprobe: Ohne Antrag des Bundesrats in der Quelle oder mit einem Fakt aus
    responseProposal oder response in jeder Sprache sperrt Regel 8 nicht: rot."""
    file = motion()
    mutate(file)
    rep = report(export_texts(file, withheld=("summary", "summaryEasy"), ai=False))
    found = errors(run(rep, file, tmp_path))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.checks.aiCheck"]}


def test_rule8_needs_summary_withheld(tmp_path):
    """Nur die einfache Sprache gesperrt, Zusammenfassung erschienen: keine Ausnahme."""
    file = motion(rejected=())
    rep = report(export_texts(file, withheld=("summaryEasy",), ai=False))
    found = errors(run(rep, file, tmp_path))
    assert found == {"text_withheld": ["nr-5216: businesses[26.001].texts.checks.aiCheck"]}


def test_rule8_shown_easy_without_response_is_error(tmp_path):
    """Regel 8 für die erschienene einfache Sprache: Zusammenfassung abgelehnt (gesperrt),
    einfache Sprache ohne Antrag in einer Sprache, trotzdem erschienen: rot."""
    file = motion(easy_cites=LANGS)
    rep = report(export_texts(file, withheld=("summary",), ai=False))
    assert errors(run(rep, file, tmp_path)) == {}
    file = motion(easy_cites=("de", "fr"))
    f = run(rep, file, tmp_path / "b")
    assert errors(f) == {"text_withheld": ["nr-5216: businesses[26.001].texts.summaryEasy"]}
    msg = f.errors()[0].message
    assert "Regel 8" in msg and "(it)" in msg and "Satz" not in msg


# Namen von Ratsmitgliedern (seit 0.22.0 keine Sperre, V(K) entfällt) -----------------------

FULL_NAME = "Laut Anna Muster soll das Gesetz gelten."  # erfundenes Ratsmitglied
AI_WHERE = "nr-5216: businesses[26.001].texts.checks.aiCheck"


def chat_file() -> dict:
    """Text ohne KI-Prüfung mit Status warn (etwa aus dem Chat), ohne gespeicherten Befund
    person_name."""
    return stored("warn", [rule("ai_check_missing", None, level="warn")], ai={})


def put_name(file: dict, kind: str, where: str) -> None:
    """Einen vollen Namen in K setzen: im Satz (de), im Satz einer anderen Sprache (it, Folge
    Nachname Vorname), im Zitat oder in der Aussage eines Fakts, den ein Satz von K in fr nennt,
    oder in einem Fakt, den kein Satz nennt."""
    if where == "satz":
        file["texts"]["de"][kind][0]["text"] = FULL_NAME
    elif where == "andere_sprache":
        file["texts"]["it"][kind][1]["text"] = "Secondo Muster Anna la legge vale."
    else:
        key = "statement" if where == "aussage" else "quote"
        fact = {"id": "f7", "field": "submittedText", "lang": "de", "quote": "Ohne Namen."}
        file.setdefault("facts", []).append({**fact, key: FULL_NAME})
        if where != "ungenannt":
            file["texts"]["fr"][kind][0]["facts"] = ["f1", "f7"]


@pytest.mark.parametrize(
    "text, hit",
    [
        ("Laut Anna Muster soll", True),
        ("Muster Anna verlangt", True),
        ("Die XAnna MusterY-Regel", True),  # Teilstring, auch mitten in einem Wort
        ("Laut «Beat Beispiel»", True),
        ("Laut Anna\u00a0Muster soll", True),  # Vergleichsform: festes Leerzeichen
        ("Laut Anna  Muster soll", True),  # Vergleichsform: Leerraum
        ("laut anna muster soll", False),  # Gross/klein zählt
        ("Laut Muster soll", False),  # Nachname allein ist Form (a), kein voller Name
        ("Anna und Muster", False),
    ],
)
def test_full_name_forms(text, hit):
    """Form (b) unter «Namen von Ratsmitgliedern»: Vorname Nachname und Nachname Vorname als
    Teilstring oder in der Vergleichsform (für die Hinweise von `checks texts`)."""
    assert FullNames(NAMES).found(text) is hit
    assert FullNames([]).found(text) is False


def test_full_name_places_follow_doc():
    """Stellen mit vollem Namen (Hinweise von `checks texts`): Satz von K in L, oder Zitat oder
    Aussage eines Fakts, den ein Satz von K in L nennt; ein Fakt ohne Satz zählt hier nicht."""
    names = FullNames(NAMES)
    file = stored()
    assert all(full_name_places(file, k, lang, names) == [] for k in KINDS for lang in LANGS)
    put_name(file, "summary", "andere_sprache")
    assert full_name_places(file, "summary", "it", names) == ["[1]"]
    put_name(file, "summary", "satz")
    assert full_name_places(file, "summary", "de", names) == ["[0]"]
    file = stored()
    put_name(file, "summary", "ungenannt")
    assert all(full_name_places(file, k, lang, names) == [] for k in KINDS for lang in LANGS)
    file["texts"]["de"]["summaryEasy"][1]["facts"] = ["f7"]
    assert full_name_places(file, "summaryEasy", "de", names) == ["[1].facts[f7]"]
    assert full_name_places(file, "summary", "de", names) == []
    # Fakt mit Zahl als ID, der Satz nennt ihn als Text
    file = stored()
    file["facts"] = [{"id": 3, "field": "submittedText", "lang": "de", "statement": FULL_NAME}]
    file["texts"]["fr"]["teaser"][0]["facts"] = ["3"]
    assert full_name_places(file, "teaser", "fr", names) == ["[0].facts[3]"]


@pytest.mark.parametrize("where", ["satz", "andere_sprache", "zitat", "aussage", "ungenannt"])
def test_full_name_does_not_excuse_withheld_without_ai_check(tmp_path, where):
    """Mutationsprobe (seit 0.22.0): Datei ohne KI-Prüfung, kein Befund, ein voller Name in der
    Zusammenfassung. Bis 0.21.0 erklärte V(K) ihre Sperre; heute erklärt der Name nichts, und
    die Sperre ohne KI-Prüfung ist ein Fehler, ohne Hinweis text_withheld_unverified (es gibt
    keine Ausnahme mehr, die erst die Rohdaten entscheiden). Abgelehnt erklärt sie weiter."""
    file = chat_file()
    put_name(file, "summary", where)
    rep = report(export_texts(file, withheld=("summary",), ai=False))
    f = run(rep, file, tmp_path)
    assert errors(f) == {"text_withheld": [AI_WHERE]}
    assert [x.code for x in f.items if x.severity == "warning"] == []
    assert "Muster" not in str(f.items) and "V(K)" not in f.errors()[0].message
    file["review"]["kinds"] = {"summary": REJECTED}
    assert run(rep, file, tmp_path / "abgelehnt").items == []
    # Export ohne fileHash (vor 0.17.0): weiter ein Fehler
    found = errors(run(rep, chat_file(), tmp_path / "alt", file_hash=None))
    assert found == {"text_withheld": [AI_WHERE]}


@pytest.mark.parametrize("where", ["satz", "andere_sprache", "zitat", "aussage"])
@pytest.mark.parametrize("kind", ["teaser", "summary", "summaryEasy"])
def test_shown_kind_with_full_name_is_fine(tmp_path, kind, where):
    """Seit 0.22.0 darf eine erschienene Textart einen vollen Namen nennen, in Satz oder Beleg,
    auch der Teaser: kein Befund. Mutationsprobe: Dieselbe Datei mit einem harten Befund an K
    bleibt rot (die Freigaberegel prüft weiter)."""
    file = chat_file()
    put_name(file, kind, where)
    assert errors(run(report(export_texts(file, ai=False)), file, tmp_path)) == {}
    file["checks"] = {"status": "fail", "rules": [rule("unknown_fact", kind, "de")]}
    f = run(report(export_texts(file, ai=False)), file, tmp_path / "hart")
    assert f"nr-5216: businesses[26.001].texts.{kind}" in errors(f)["text_withheld"]


def test_person_name_override_with_full_name_is_harmless(tmp_path):
    """Ein früheres Übersteuern person_name (bis 0.21.0) mit vollem Namen im Satz: Die
    Zusammenfassung darf erscheinen; ohne release.per_kind ebenso, solange kein Befund fail."""
    every = {lang: ["person_name"] for lang in LANGS}
    file = stored("fail", [rule("person_name", "summary", "de")])
    file["texts"]["de"]["summary"][0]["text"] = FULL_NAME
    file["review"]["kinds"] = {"summary": approved("summary", file=file, overrides=every)}
    kinds = {"summary": {"date": "2026-12-16", "languages": list(LANGS)}}
    rep = report(export_texts(file, review_kinds=kinds))
    assert errors(run(rep, file, tmp_path)) == {}
    cfg = copy.deepcopy(CFG)
    cfg["release"]["per_kind"] = False
    file = chat_file()
    put_name(file, "summaryEasy", "zitat")
    assert errors(run(report(export_texts(file, ai=False)), file, tmp_path / "b", cfg=cfg)) == {}


def _invariants(rep: dict, names=NAMES) -> Findings:
    from checks.config import load_rules, load_tolerances
    from checks.invariants import check_report

    rules = load_rules()
    rep.update(
        council="NR", groups=[], votes=[], totals={"votes": 0, "counted": 0, "filtered": 0},
        minVotes=rules.min_counted_votes,
        source={"name": "Parlamentsdienste", "downloadedAt": "2026-12-14T19:00:00+00:00",
                "snapshot": "x", "rulesVersion": rules.version},
    )  # fmt: skip
    f = Findings()
    check_report(rep, rules, load_tolerances(), 200, f, member_names=set(names))
    return f


def test_full_name_in_ai_text_or_official_text_is_no_finding_in_invariants():
    """Im ganzen Export (invariants.py, dieselben Namen): Ein voller Name in einem KI-Text (Satz
    oder Beleg) oder in einem amtlichen Text (Gegenstand, Ratsbeschluss, officialSummaryHtml)
    ist seit dem Entscheid vom 19.12.2026 kein Befund, weder Fehler noch Warnung."""
    file = chat_file()
    put_name(file, "summary", "satz")
    rep = report(export_texts(file, ai=False))
    business = rep["businesses"][str(BID)]
    business["texts"]["teaser"]["fr"][0]["facts"][0]["quote"] = FULL_NAME
    business["officialSummaryHtml"] = {"de": f"<p>{FULL_NAME}</p>", "fr": "", "it": ""}
    business["drafts"] = [{"decisions": [{"name": {"de": FULL_NAME, "fr": None, "it": None}}]}]
    rep["votes_extra"] = [{"subject": {"de": "Ordnungsantrag Muster Anna", "fr": "", "it": ""}}]
    f = _invariants(rep)
    assert [x for x in f.items if x.code.startswith("person_name")] == []


def test_full_name_elsewhere_is_an_error_in_invariants():
    """Ausserhalb amtlicher Texte und KI-Texte bleibt ein voller Name ein Fehler person_name
    (die Website zeigt keine Namen aus den Stimmlisten), ohne Ziel und ohne den Namen.
    Mutationsprobe: ein Name in einem Feld ohne amtlichen Text."""
    rep = report(export_texts(chat_file(), ai=False))
    rep["businesses"][str(BID)]["label"] = {"de": FULL_NAME, "fr": "x", "it": "y"}
    f = _invariants(rep)
    hits = [x for x in f.items if x.code == "person_name"]
    assert [(x.severity, x.where) for x in hits] == [("error", f"nr-5216: businesses.{BID}.label")]
    assert hits[0].target is None and "Muster" not in str(hits[0])
    assert "erwartet" not in hits[0].message  # Soll und Ist stehen in expected und actual
    assert hits[0].expected and hits[0].actual == "voller Name (nicht im Log)"
    # Gegenprobe: ohne Namen aus den Rohdaten kein Befund
    assert not [x for x in _invariants(rep, names=()).items if x.code == "person_name"]


# Bestehende Prüfungen bleiben --------------------------------------------------------------


def test_teaser_never_withheld_alone_and_withheld_empty(tmp_path):
    file = stored("fail", [rule("number_not_in_quotes", "teaser", "de")])
    rep = report(export_texts(file, withheld=("teaser",)))
    assert "text_withheld" in errors(run(rep, file, tmp_path))
    rep = report(export_texts(file, withheld=("summary",)))
    rep["businesses"][str(BID)]["texts"]["summary"]["it"] = [{"text": "x", "facts": []}]
    found = errors(run(rep, file, tmp_path / "b"))
    assert "nr-5216: businesses[26.001].texts.summary" in found["text_withheld"]


def test_fail_never_in_export(tmp_path):
    file = stored()
    found = errors(run(report(export_texts(file, status="fail")), file, tmp_path))
    assert "text_check_failed" in found
