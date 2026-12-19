"""KI-Texte ohne Export gegen die Rohdaten (`python -m checks texts`, checks/text_files.py).

Grundlage: docs/texte.md («Für den Export», «Regelbasierte Prüfungen», «Namen von
Ratsmitgliedern», «Freigabe pro Textart») und config/texts.yaml (source.fields). Die Rohdaten
sind von Hand gebaut, in der Form von ws.parl.ch ({url, downloaded_at, payload}); die
Ratsmitglieder sind erfunden. Jeder Fall mit Befund ist eine Mutationsprobe: eine absichtlich
falsche Datei, die rot werden muss, neben derselben Datei ohne Fehler, die grün bleibt.

Namen von Ratsmitgliedern (config/texts.yaml 0.22.0, Entscheid vom 19.12.2026): person_name und
person_name_fact sind nur Warnungen, nie Fehler, nicht in --json und ohne Einfluss auf den
Exit-Code.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from checks.text_files import run_texts

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
BID = 20260001
# Erfundene Ratsmitglieder, wie sie in den Einzelstimmen stehen
MEMBERS = ({"id": 1, "firstName": "Anna", "lastName": "Muster"},
           {"id": 2, "firstName": "Beat", "lastName": "Beispiel"})  # fmt: skip
FULL = "Anna Muster"
# Amtlicher Text mit Liste: ein öffnender Blocktag trennt (Fall vom 17.12.2026)
SUBMITTED = {
    "de": "<p>Der Bundesrat wird beauftragt, eine Abgabe einzuführen, die finanziert:"
    "<ol><li>Aufsicht</li><li>Kontrolle</li></ol></p>",
    "fr": "<p>Le Conseil fédéral est chargé d’introduire une taxe.</p>",
    "it": "<p>Il Consiglio federale è incaricato di introdurre una tassa.</p>",
}
QUOTE = "eine Abgabe einzuführen, die finanziert: Aufsicht Kontrolle"


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    env = {"url": "https://ws.parl.ch/test", "downloaded_at": "2026-12-16T19:31:00+00:00",
           "payload": payload}  # fmt: skip
    path.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")


def snapshot(root: Path, council: str = "sr", session: int = 5216, texts=SUBMITTED,
             bids=(BID,), stamp: str = "20261216T193102Z") -> Path:  # fmt: skip
    """Snapshot in der Pipeline-Ablage <rat>/session_<id>/<snapshot>."""
    folder = root / council / f"session_{session}" / stamp
    _write(folder / "session.json", {"id": session, "start": "2026-11-30", "end": "2026-12-18"})
    for bid in bids:
        for lang in LANGS:
            payload = {"id": bid, "number": "26.4001", "title": f"Titel {lang}",
                       "texts": {"submittedText": texts[lang]}}  # fmt: skip
            _write(folder / "businesses" / f"{bid}_{lang}.json", payload)
    ballots = [{"id": i, "assemblyMember": m, "decision": {"token": "+"}, "vote": {"id": 7}}
               for i, m in enumerate(MEMBERS)]  # fmt: skip
    _write(folder / "votings" / "7_p000.json", {"content": ballots})
    return folder


def stored() -> dict:
    """content/businesses/<id>.yaml ohne Befund: jede Textart in jeder Sprache, Status ok."""
    facts = [
        {"id": "f1", "field": "submittedText", "lang": "de", "statement": "Eine Abgabe.",
         "quote": QUOTE},
        {"id": "f2", "field": "title", "lang": "fr", "statement": "Titel.", "quote": "Titel fr"},
        {"id": "f3", "field": "submittedText", "lang": "de", "statement": "Nicht genannt.",
         "quote": "Der Bundesrat wird beauftragt"},
    ]  # fmt: skip
    texts = {
        lang: {kind: [{"text": f"Ein Satz {kind} {lang}.", "facts": ["f1"]},
                      {"text": f"Zweiter Satz {kind} {lang}.", "facts": ["f1", "f2"]}]
               for kind in KINDS}
        for lang in LANGS
    }  # fmt: skip
    return {
        "id": BID,
        "number": "26.4001",
        "review": {"status": "unreviewed", "languages": []},
        "texts": texts,
        "facts": facts,
        "checks": {"status": "ok", "rules": []},
        "generated": {"writer": {"family": "gemma"}},
    }


def save(folder: Path, doc: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{doc['id']}.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    return path


def check(tmp_path: Path, doc: dict, raws=None, warnings: bool = True) -> list[tuple]:
    """Befunde (Code, Textart, Sprache, Stelle); warnings False: nur die Fehler."""
    if raws is None:
        snapshot(tmp_path / "raw")
        raws = [tmp_path / "raw"]
    result, _ = run_texts([save(tmp_path / "content", doc)], raws)
    items = result.findings if warnings else result.errors
    return [(f.code, f.kind, f.lang, f.where) for f in items]


def names_are_warnings(tmp_path: Path, doc: dict, raws=None) -> None:
    """Jeder Namensbefund ist eine Warnung: kein Fehler, die Datei besteht."""
    if raws is None:
        raws = [tmp_path / "raw"]
    result, _ = run_texts([save(tmp_path / "content", doc)], raws)
    assert result.ok and result.errors == []
    assert {f.severity for f in result.findings} == {"warning"}


def test_clean_file_passes(tmp_path):
    assert check(tmp_path, stored()) == []


def test_quote_with_list_markup_is_found(tmp_path):
    """Öffnende Blocktags trennen wie im Datenlauf (plain, comparable)."""
    assert check(tmp_path, stored()) == []
    doc = stored()
    doc["facts"][0]["quote"] = "eine Abgabe einzuführen, die finanziert:Aufsicht Kontrolle"
    codes = {c for c, *_ in check(tmp_path, doc)}
    assert codes == {"text_quote_not_found"}


def test_quote_not_in_official_text_is_error_per_kind_and_language(tmp_path):
    doc = stored()
    doc["facts"][0]["quote"] = QUOTE.replace("Abgabe", "Steuer")
    got = check(tmp_path, doc)
    assert {(k, lang) for c, k, lang, _ in got} == {(k, lang) for k in KINDS for lang in LANGS}
    assert {c for c, *_ in got} == {"text_quote_not_found"}
    assert ("text_quote_not_found", "summary", "fr", "texts.fr.summary[1].facts[f1]") in got


def test_fact_not_cited_is_not_a_quote_finding(tmp_path):
    """Nur Belege, die ein Satz nennt, stehen im Export."""
    doc = stored()
    doc["facts"][2]["quote"] = "steht nirgends"
    assert check(tmp_path, doc) == []


def test_quote_must_be_in_every_snapshot_with_the_business(tmp_path):
    """Jeder Sessionsbericht mit dem Geschäft führt den Text und prüft gegen seinen Snapshot."""
    raw = tmp_path / "raw"
    snapshot(raw)
    old = dict(SUBMITTED, de="<p>Der Bundesrat wird beauftragt, etwas anderes zu tun.</p>")
    snapshot(raw, council="nr", session=5210, texts=old, stamp="20261211T153318Z")
    result, _ = run_texts([save(tmp_path / "content", stored())], [raw])
    assert {f.code for f in result.findings} == {"text_quote_not_found"}
    assert {tuple(f.snapshots) for f in result.findings} == {("nr/session_5210/20261211T153318Z",)}


def test_snapshot_without_business_language_is_error(tmp_path):
    raw = tmp_path / "raw"
    folder = snapshot(raw)
    (folder / "businesses" / f"{BID}_fr.json").unlink()
    got = check(tmp_path, stored(), [raw])
    assert {c for c, *_ in got} == {"text_quote_no_source"}


def test_unknown_field_is_error(tmp_path):
    doc = stored()
    doc["facts"][0]["field"] = "proceedings"
    assert {c for c, *_ in check(tmp_path, doc)} == {"text_quote_field"}


def test_business_not_in_raw_is_only_a_note(tmp_path):
    raw = tmp_path / "raw"
    snapshot(raw, bids=(BID + 1,))
    doc = stored()
    doc["facts"][0]["quote"] = "steht nirgends"
    result, _ = run_texts([save(tmp_path / "content", doc)], [raw])
    assert result.ok and result.unchecked == ["26.4001"]


@pytest.mark.parametrize("form", [FULL, "Muster Anna", "Anna\u00a0Muster"])
def test_full_name_in_sentence_is_a_warning(tmp_path, form):
    doc = stored()
    doc["texts"]["it"]["summaryEasy"][1]["text"] = f"Laut {form} gilt das."
    got = check(tmp_path, doc)
    assert got == [("person_name", "summaryEasy", "it", "texts.it.summaryEasy[1]")]
    names_are_warnings(tmp_path, doc)


def test_last_name_alone_is_not_a_full_name(tmp_path):
    """Nur die volle Form (b) meldet checks texts; Nachnamen meldet die Pipeline (Hinweis)."""
    doc = stored()
    doc["texts"]["de"]["summary"][0]["text"] = "Muster sagt etwas."
    assert check(tmp_path, doc) == []


def test_full_name_in_cited_quote_hits_every_citing_sentence(tmp_path):
    """Fall vom 12.12.2026: voller Name im Zitat eines Belegs."""
    raw = tmp_path / "raw"
    snapshot(raw, texts=dict(SUBMITTED, fr=f"<p>Selon {FULL}, la taxe.</p>"))
    doc = stored()
    doc["facts"][1] = {"id": "f2", "field": "submittedText", "lang": "fr",
                       "statement": "x", "quote": f"Selon {FULL}, la taxe."}  # fmt: skip
    got = check(tmp_path, doc, [raw])
    assert {c for c, *_ in got} == {"person_name"}
    assert {(k, lang) for _, k, lang, _ in got} == {(k, lang) for k in KINDS for lang in LANGS}
    assert ("person_name", "teaser", "de", "texts.de.teaser[1].facts[f2]") in got
    names_are_warnings(tmp_path, doc, [raw])


@pytest.mark.parametrize("key", ["facts", "rejectedFacts"])
def test_full_name_in_fact_without_sentence(tmp_path, key):
    doc = stored()
    fact = {"id": "f9", "field": "submittedText", "lang": "de", "statement": f"{FULL} will.",
            "quote": "Der Bundesrat wird beauftragt"}  # fmt: skip
    doc.setdefault(key, []).append(fact)
    assert check(tmp_path, doc) == [("person_name_fact", None, "de", f"{key}[f9]")]
    names_are_warnings(tmp_path, doc)


def test_empty_sentence_in_visible_kind_is_error(tmp_path):
    doc = stored()
    doc["texts"]["fr"]["summary"][0]["text"] = "  "
    assert check(tmp_path, doc) == [("text_empty", "summary", "fr", "texts.fr.summary[0]")]


def test_missing_language_in_visible_kind_is_error(tmp_path):
    doc = stored()
    del doc["texts"]["it"]["summaryEasy"]
    got = check(tmp_path, doc)
    assert got == [("text_language_missing", "summaryEasy", None, "texts.*.summaryEasy")]


def test_form_of_withheld_kind_is_not_checked(tmp_path):
    """Eine nach der Freigaberegel gesperrte Textart steht leer im Export."""
    doc = stored()
    del doc["texts"]["it"]["summaryEasy"]
    missing = {"check": "missing_text", "level": "fail", "lang": "it", "text": "summaryEasy"}
    doc["checks"] = {"status": "fail", "rules": [missing]}
    doc["checks"]["ai"] = {"model": {"family": "kimi"}, "findings": []}
    assert check(tmp_path, doc) == []


def test_quote_in_withheld_kind_is_still_reported(tmp_path):
    """quote_not_found ist nie übersteuerbar: auch eine heute gesperrte Textart melden."""
    doc = stored()
    doc["review"]["kinds"] = {"summary": {"status": "rejected", "date": "2026-12-16"}}
    doc["facts"][1] = {"id": "f2", "field": "submittedText", "lang": "de", "statement": "x",
                       "quote": "steht nirgends"}  # fmt: skip
    got = check(tmp_path, doc)
    assert {(c, k) for c, k, *_ in got} == {("text_quote_not_found", k) for k in KINDS}


def test_unreadable_file_is_error(tmp_path):
    snapshot(tmp_path / "raw")
    path = tmp_path / "content" / f"{BID}.yaml"
    path.parent.mkdir()
    path.write_text("texts: [\n", encoding="utf-8")
    result, _ = run_texts([path], [tmp_path / "raw"])
    assert [f.code for f in result.findings] == ["text_file_unreadable"]


def test_structure_error_is_a_finding(tmp_path):
    doc = stored()
    doc["texts"]["de"]["summary"][0]["facts"] = 5
    result, _ = run_texts(
        [save(tmp_path / "content", doc)], [snapshot(tmp_path / "raw").parents[2]]
    )
    assert [f.code for f in result.findings] == ["check_aborted"]


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "checks", "texts", *args],
        capture_output=True, text=True, cwd=ROOT,
    )  # fmt: skip


def test_cli_exit_codes_json_and_no_names(tmp_path):
    raw = tmp_path / "raw"
    snapshot(raw)
    good = save(tmp_path / "ok", stored())
    assert _cli("--raw", str(raw), "--files", str(good)).returncode == 0

    doc = copy.deepcopy(stored())
    doc["texts"]["de"]["teaser"][0]["text"] = f"{FULL} verlangt eine Abgabe."
    doc["facts"][0]["quote"] = f"{FULL} und eine Steuer"
    bad = save(tmp_path / "bad", doc)
    out = tmp_path / "befunde.json"
    r = _cli("--raw", str(raw), "--files", str(bad), "--json", str(out))
    assert r.returncode == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    assert ("summary", "it", "text_quote_not_found", "quote_not_found") in {
        (x["kind"], x["lang"], x["code"], x["rule"]) for x in data
    }
    # Namen nur als Warnung im Log, nie in --json (das hielte das Geschäft zurück)
    assert {x["code"] for x in data} == {"text_quote_not_found"}
    assert "warning P4 person_name" in r.stdout
    assert all(x["business"] == "26.4001" and x["id"] == BID for x in data)
    for text in (r.stdout, r.stderr, out.read_text(encoding="utf-8")):
        assert "Muster" not in text and "Anna" not in text
    assert "in der Datei" in r.stdout


def test_cli_name_alone_passes(tmp_path):
    """Seit config/texts.yaml 0.22.0: Eine Datei, die nur einen vollen Namen nennt, besteht
    (Exit 0, --json leer), mit einer Warnung im Log, ohne den Namen."""
    raw = tmp_path / "raw"
    snapshot(raw)
    doc = stored()
    doc["texts"]["de"]["teaser"][0]["text"] = f"{FULL} verlangt eine Abgabe."
    out = tmp_path / "befunde.json"
    r = _cli("--raw", str(raw), "--files", str(save(tmp_path / "c", doc)), "--json", str(out))
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(out.read_text(encoding="utf-8")) == []
    assert "warning P4 person_name" in r.stdout and "1 Warnungen" in r.stdout
    assert "Muster" not in r.stdout and "Anna" not in r.stdout


def test_cli_without_ballots_checks_quotes_and_hides_them(tmp_path):
    """Ohne Einzelstimmen unter --raw kein Abbruch mehr (die Namen sperren nichts): Zitate
    werden geprüft, aber nie ausgegeben, und ein Hinweis sagt, dass keine Namen gesucht wurden.
    Mutationsprobe: ein Zitat, das nicht im amtlichen Text steht, bleibt rot."""
    raw = tmp_path / "raw"
    (snapshot(raw) / "votings" / "7_p000.json").unlink()
    good = save(tmp_path / "ok", stored())
    r = _cli("--raw", str(raw), "--files", str(good))
    assert r.returncode == 0 and "text_names_unchecked" in r.stdout
    doc = stored()
    doc["facts"][0]["quote"] = "Anna Muster und eine Steuer"
    r = _cli("--raw", str(raw), "--files", str(save(tmp_path / "bad", doc)))
    assert r.returncode == 1 and "text_quote_not_found" in r.stdout
    assert "Muster" not in r.stdout and "Steuer" not in r.stdout


def test_cli_without_snapshots_is_usage_error(tmp_path):
    (tmp_path / "leer").mkdir()
    r = _cli("--raw", str(tmp_path / "leer"), "--files", str(save(tmp_path, stored())))
    assert r.returncode == 2 and "kein Snapshot" in r.stderr
