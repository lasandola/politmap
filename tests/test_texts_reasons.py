"""Begründung der KI-Prüfung auswerten (config/texts.yaml 0.20.4, docs/texte.md «Begründung der
KI-Prüfung»): Urteil ok am Ende der Begründung, Selbstkorrektur als Hinweis ai_unclear, im Lauf
und im Bestand (`monitor texts ai-tidy`, ohne Sprachmodell)."""

import json
import re

import httpx
import pytest

from pipeline.texts import dashboard, store
from pipeline.texts import evaluate as ev
from pipeline.texts.__main__ import main
from pipeline.texts.checks import kind_hashes, release_state, status, texts_hash
from pipeline.texts.generate import ai_check, generate_record
from pipeline.texts.llm import ChatClient
from pipeline.texts.reasons import (
    ends_with_ok,
    reason_outcome,
    split_detail,
    tidy_folder,
    tidy_record,
)
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import load_sources
from tests.test_texts_generate import fake_server
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()
CHECKER = SETTINGS.model("kimi-k2.6")
# Prüfmodell der Attrappe ohne Schlüssel (LM Studio), andere Familie als der Schreiber
RUN_CHECKER = SETTINGS.model("qwen-27b")

# Begründung aus dem Bestand (25.063, Prompts 11, de, summary Satz 1), ohne die Wörter
LOOP_OK = (
    "Das Zitat sagt 2,4 Milliarden, nicht 2,4 Milliarden – der Satz hat ein Komma statt Punkt "
    "als Dezimaltrennzeichen verwendet. Warte: Das ist nur Schreibweise. Tatsächlich: Der Satz "
    "sagt '2,4 Milliarden' mit Komma, das Zitat auch. Nein, beides gleich. Verdict: ok."
)


@pytest.mark.parametrize(
    "reason",
    [
        LOOP_OK,
        "Beides gleich. Verdict: ok",
        "Beides gleich. verdict ok.",
        "Beides gleich. Urteil: OK.",
        "Nur Schreibweise → ok",
        "Nur Schreibweise -> ok!",
        "Die Zahl steht so im Zitat. Also ok.",
        "Das ist korrekt. Ich entscheide 'ok'.",
        "Modusunterschied (ok).",
        "Gleiche Bedeutung. Kein Befund.",
        "Gleiche Bedeutung. **OK**",
        "ok",
    ],
)
def test_reason_ending_with_ok_is_ok(reason):
    assert ends_with_ok(reason, SETTINGS)
    assert reason_outcome(reason, SETTINGS) == "ok"


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        # Verneint, als Frage oder nicht am Ende: kein Urteil ok
        ("Der Betrag ist anders, das ist nicht ok.", None),
        ("Die Zuschreibung ist keineswegs ok", None),
        ("Das Zitat nennt 5 Millionen, der Satz 6 Millionen.", None),
        ("Facebook statt Instagram: anderer Akteur. Book", None),
        ("Ist das ok? Nein, der Satz nennt 2029 statt 2028.", "unclear"),
        ("Verdict: ok. Aber das Zitat sagt 2028, der Satz 2029.", "unclear"),
        # Selbstkorrektur
        ("Der Satz sagt X. Warte, das Zitat sagt Y.", "unclear"),
        ("The quote says X. Wait, it says Y.", "unclear"),
        ("Der Satz sagt X. Aber Moment – das Zitat sagt Y.", "unclear"),
        ("Moment: das Zitat sagt Y.", "unclear"),
        ("Der Satz sagt X. Tatsächlich: das Zitat sagt Y.", "unclear"),
        ("Actually the quote says Y.", "unclear"),
        ("Der Satz sagt X. Nein, beides gleich. Doch, anders.", "unclear"),
        ("Der Satz sagt X. Korrektur: das Zitat sagt Y.", "unclear"),
        ("Hmm, das Zitat sagt Y.", "unclear"),
        ("Lass mich nochmals prüfen: das Zitat sagt Y.", "unclear"),
        ("Neubewertung: Das Zitat sagt Y.", "unclear"),
        ("Der Satz sagt X. Prüfung: Das Zitat sagt Y.", "unclear"),
        ("Der Satz sagt X, ich prüfe nochmals das Zitat.", "unclear"),
        # Gewöhnliche Wörter sind kein Zeichen einer Selbstkorrektur
        ("Das Zitat sagt nicht, dass die Ausgaben tatsächlich sinken.", None),
        ("Der Bundesrat plant im Moment keine Änderung, der Satz sagt eine.", None),
        ("Das Zitat stammt aus dem eigentlichen Motionstext, nicht aus der Begründung.", None),
        ("Das Zitat verlangt eine Prüfung der Massnahme, nicht ihre Einführung.", None),
        ("Die Zitate sagen «Nein» zur Vorlage, der Satz «Ja».", None),
        ("", None),
        (None, None),
    ],
)
def test_reason_outcome(reason, expected):
    assert reason_outcome(reason, SETTINGS) == expected


def test_without_reason_rules_nothing_changes():
    raw = {**SETTINGS.raw, "ai_check": {k: v for k, v in SETTINGS.raw["ai_check"].items()}}
    raw["ai_check"].pop("reason")
    plain = TextSettings(raw=raw, prompts=SETTINGS.prompts)
    assert reason_outcome(LOOP_OK, plain) is None
    assert plain.check_reason.unclear_detail == "KI-Begründung widersprüchlich"


@pytest.mark.parametrize(
    ("reason", "message"),
    [
        ({"unclear_markers": ["(warte"]}, "unclear_markers"),
        ({"ok_endings": ["ok!"]}, "ok_endings"),
        ({"ok_endings": [""]}, "ok_endings"),
    ],
)
def test_invalid_reason_rules_stop(reason, message):
    raw = {**SETTINGS.raw, "ai_check": {**SETTINGS.raw["ai_check"], "reason": reason}}
    with pytest.raises(SystemExit, match=message):
        _ = TextSettings(raw=raw, prompts=SETTINGS.prompts).check_reason


def test_split_detail():
    assert split_detail("«2,4 Milliarden»: Grund. Warte: x»: y") == (
        "2,4 Milliarden",
        "Grund. Warte: x»: y",
    )
    assert split_detail("«Initiative «Ja»»: Grund") == ("Initiative «Ja»", "Grund")
    assert split_detail("Urteil ohne Wörter") == ("", "Urteil ohne Wörter")
    assert split_detail(None) == ("", "")


def test_prompts_ask_for_short_reasons_and_ignore_number_formats():
    assert SETTINGS.version == "0.20.4" and SETTINGS.prompt_version == "14"
    for key in ("check", "check_translation"):
        prompt = SETTINGS.prompts[key]
        assert "höchstens zwei kurzen Sätzen" in prompt or "höchstens zwei kurze Sätze" in prompt
        assert "Das endgültige Urteil steht nur in verdict" in prompt
        assert "keine Selbstkorrekturen" in prompt
        assert "«5'613», «5 613» und «5613»" in prompt and "nie ein Befund" in prompt
    assert "«2,4» und «2.4»" in SETTINGS.prompts["check"]


# --- Lauf: Auswertung der Antwort (generate._as_findings) -------------------------------------


@pytest.fixture
def record(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    src = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]
    writer = SETTINGS.model("apertus-8b")
    rec = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    return src, rec


def check_server(verdicts: dict[str, dict], log: list | None = None):
    """Prüfmodell: für die Satz-IDs in verdicts dieses Urteil (verdict, reason, words; words
    None: erstes Wort des Satzes), sonst ok."""

    def handler(request: httpx.Request) -> httpx.Response:
        user = json.loads(request.content)["messages"][1]["content"]
        if log is not None:
            log.append(user)
        out = []
        for sid, text in re.findall(r"^\[([\w.]+)\] (.*)$", user, flags=re.MULTILINE):
            fr_it = not sid.startswith("de.")
            v = verdicts.get(sid)
            if v is None:
                item = {"id": sid, "reason": "", "verdict": "ok", "words": ""}
            else:
                words = v.get("words")
                item = {"id": sid, "reason": v["reason"], "verdict": v["verdict"]}
                item["words"] = text.split()[0] if words is None else words
                if fr_it:
                    item["kind"] = v.get("kind", "subject")
            if fr_it:
                item.setdefault("kind", "none")
            out.append(item)
        content = json.dumps({"sentences": out}, ensure_ascii=False)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    return httpx.MockTransport(handler)


def _check(record, verdicts, log=None):
    src, rec = record
    rec = json.loads(json.dumps(rec))
    client = ChatClient(RUN_CHECKER.endpoint, transport=check_server(verdicts, log))
    return ai_check(src, rec, SETTINGS, RUN_CHECKER, client)


def test_run_reason_with_final_ok_is_no_finding(record):
    rec = _check(
        record,
        {
            "de.summary.2": {"verdict": "contradiction", "reason": LOOP_OK},
            "fr.summary.2": {"verdict": "new_fact", "reason": "Gleich. Kein Befund."},
        },
    )
    ai = rec["checks"]["ai"]
    assert ai["findings"] == [] and "notes" not in ai
    assert rec["checks"]["status"] != "fail"


def test_run_self_correction_is_a_note_that_never_blocks(record):
    log: list = []
    rec = _check(
        record,
        {
            "de.summary.2": {
                "verdict": "contradiction",
                "reason": "Das Zitat sagt 1500. Warte: Das ist nur Schreibweise.",
            },
            "de.summaryEasy.2": {
                "verdict": "new_fact",
                "reason": "Hmm, steht nicht im Zitat.",
                "words": "nicht im Satz",
            },
            "it.teaser.1": {"verdict": "contradiction", "reason": "Wait, anders.", "kind": "actor"},
        },
        log,
    )
    ai = rec["checks"]["ai"]
    assert ai["findings"] == []
    word = rec["texts"]["de"]["summary"][1]["text"].split()[0]
    keys = ("check", "lang", "text", "sentence", "detail")
    notes = [{k: x[k] for k in keys} for x in ai["notes"]]
    assert notes == [
        {
            "check": "ai_unclear",
            "lang": "de",
            "text": "summary",
            "sentence": 2,
            "detail": f"«{word}»: KI-Begründung widersprüchlich",
        },
        {
            "check": "ai_unclear",
            "lang": "de",
            "text": "summaryEasy",
            "sentence": 2,
            # Zitat nicht im Satz: einmal nachgefragt, danach bleibt der Hinweis mit Vermerk
            "detail": "«nicht im Satz»: Zitat steht nicht im Satz. KI-Begründung widersprüchlich",
        },
        {
            "check": "ai_unclear",
            "lang": "it",
            "text": "teaser",
            "sentence": 1,
            "detail": f"«{rec['texts']['it']['teaser'][0]['text'].split()[0]}»: "
            "KI-Begründung widersprüchlich",
        },
    ]
    assert ai["notes"][2]["kind"] == "actor"
    assert sum("Nachfrage" in u for u in log) == 1
    assert not any("Warte" in x["detail"] or "Hmm" in x["detail"] for x in ai["notes"])
    assert rec["checks"]["status"] == "warn"
    assert release_state(rec, SETTINGS).released == ("teaser", "summary", "summaryEasy")


def test_run_clean_reason_still_blocks_in_german(record):
    rec = _check(
        record,
        {"de.summary.2": {"verdict": "contradiction", "reason": "Das Zitat nennt 1500 Franken."}},
    )
    ai = rec["checks"]["ai"]
    assert [x["check"] for x in ai["findings"]] == ["ai_contradiction"]
    assert ai["findings"][0]["detail"].endswith(": Das Zitat nennt 1500 Franken.")
    assert rec["checks"]["status"] == "fail"
    assert "summary" not in release_state(rec, SETTINGS).released


def test_measurement_counts_only_what_blocks_in_the_run(record):
    src, rec = record
    client = ChatClient(
        RUN_CHECKER.endpoint,
        transport=check_server(
            {
                "de.summary.1": {"verdict": "contradiction", "reason": "Gleich. Verdict: ok"},
                "de.summary.2": {"verdict": "contradiction", "reason": "Warte, gleich."},
                "de.teaser.1": {"verdict": "new_fact", "reason": "Steht nicht im Zitat."},
            }
        ),
    )
    flags, _, missing = ev.verify_check(
        src, rec, SETTINGS, ev.load_prompts(SETTINGS), RUN_CHECKER, client
    )
    assert missing == [] and list(flags) == ["de.teaser.1"]


# --- Bestand: tidy_record und monitor texts ai-tidy -------------------------------------------


def _stored(record, findings, notes=None):
    _, rec = record
    rec = json.loads(json.dumps(rec))
    ai = {
        "model": CHECKER.describe(),
        "date": "2026-12-16",
        "promptVersion": "11",
        "textsHash": texts_hash(rec),
        "kindHashes": kind_hashes(rec, SETTINGS),
        "sentences": 15,
        "findings": findings,
    }
    if notes is not None:
        ai["notes"] = notes
    rec["checks"]["ai"] = ai
    rec["checks"]["status"] = status(rec, SETTINGS)
    return rec


LOOP_FINDING = {
    "check": "ai_contradiction",
    "lang": "de",
    "text": "summary",
    "sentence": 1,
    "detail": f"«2,4 Milliarden»: {LOOP_OK}",
}
UNCLEAR_FINDING = {
    "check": "ai_new_fact",
    "lang": "de",
    "text": "summary",
    "sentence": 2,
    "detail": "«bis 2029»: Zitat steht nicht im Satz. Kein Widerspruch. Warte – doch anders.",
}
CLEAN_FINDING = {
    "check": "ai_contradiction",
    "lang": "de",
    "text": "summaryEasy",
    "sentence": 2,
    "detail": "«gekürzt»: Die Zitate nennen nur einen Teil der Ausgaben.",
}
NOTES = [
    {
        "check": "ai_new_fact",
        "lang": "fr",
        "text": "summaryEasy",
        "sentence": 1,
        "detail": "«d'ici 2028»: äquivalent. Kein Befund – doch: anders. Kein Befund.",
        "kind": "addition",
    },
    {
        "check": "ai_contradiction",
        "lang": "it",
        "text": "summary",
        "sentence": 1,
        "detail": "«Ginevra»: Nein, warte: Der deutsche Satz nennt Bern.",
        "kind": "subject",
        "unconfirmable": "Zitat steht nicht im Satz",
    },
    {
        "check": "ai_contradiction",
        "lang": "it",
        "text": "summary",
        "sentence": 2,
        "detail": "«annuo»: Der deutsche Satz nennt keine Frist.",
        "kind": "date",
    },
]


def test_tidy_record_applies_the_same_rules(record):
    rec = _stored(record, [LOOP_FINDING, UNCLEAR_FINDING, CLEAN_FINDING], NOTES)
    hashes = (rec["checks"]["ai"]["textsHash"], dict(rec["checks"]["ai"]["kindHashes"]))
    rules = json.loads(json.dumps(rec["checks"]["rules"]))
    assert rec["checks"]["status"] == "fail"
    assert "summary" not in release_state(rec, SETTINGS).released

    counts = tidy_record(rec, SETTINGS)
    assert counts == {"findingsOk": 1, "findingsUnclear": 1, "notesOk": 1, "notesUnclear": 1}
    ai = rec["checks"]["ai"]
    assert ai["findings"] == [CLEAN_FINDING]
    assert ai["notes"] == [
        {
            **UNCLEAR_FINDING,
            "check": "ai_unclear",
            "detail": "«bis 2029»: Zitat steht nicht im Satz. KI-Begründung widersprüchlich",
        },
        {**NOTES[1], "check": "ai_unclear", "detail": "«Ginevra»: KI-Begründung widersprüchlich"},
        NOTES[2],
    ]
    assert (ai["textsHash"], ai["kindHashes"]) == hashes
    assert rec["checks"]["rules"] == rules
    assert rec["checks"]["status"] == status(rec, SETTINGS) == "fail"  # summaryEasy bleibt
    assert release_state(rec, SETTINGS).released == ("teaser", "summary")

    # Zweimal angewendet: keine weitere Änderung
    again = json.loads(json.dumps(rec))
    assert not any(tidy_record(again, SETTINGS).values()) and again == rec


def test_tidy_record_without_changes_keeps_everything(record):
    rec = _stored(record, [CLEAN_FINDING], [NOTES[2]])
    before = json.loads(json.dumps(rec))
    assert not any(tidy_record(rec, SETTINGS).values())
    assert rec == before
    _, plain = record
    plain = json.loads(json.dumps(plain))
    assert not any(tidy_record(plain, SETTINGS).values())  # ohne KI-Prüfung


def test_tidy_record_last_notes_go_and_status_follows(record):
    rec = _stored(record, [LOOP_FINDING], [NOTES[0]])
    assert rec["checks"]["status"] == "fail"
    tidy_record(rec, SETTINGS)
    ai = rec["checks"]["ai"]
    assert ai["findings"] == [] and "notes" not in ai
    assert rec["checks"]["status"] == status(rec, SETTINGS) != "fail"


def test_dashboard_shows_unclear_note_as_warning(record):
    rec = _stored(record, [UNCLEAR_FINDING])
    tidy_record(rec, SETTINGS)
    found = [x for x in dashboard._findings(rec, SETTINGS) if x["source"] == "ki"]
    assert [(x["check"], x["level"], x["label"], x["hard"]) for x in found] == [
        ("ai_unclear", "warn", "KI: Begründung widersprüchlich (Hinweis)", False)
    ]


def test_cli_ai_tidy_dry_run_and_write(record, tmp_path, capsys):
    folder = tmp_path / "businesses"
    loop = _stored(record, [LOOP_FINDING])
    clean = _stored(record, [CLEAN_FINDING])
    clean["id"], clean["number"] = 20269998, "26.998"
    paths = [store.write(loop, folder), store.write(clean, folder)]
    before = [p.read_bytes() for p in paths]

    main(["ai-tidy", "--content", str(folder), "--dry-run", "--json", str(tmp_path / "r.json")])
    out = capsys.readouterr().out
    assert "würde ändern): 1 Geschäfte; Befunde: 1 entfernt" in out
    assert "- 26.999: erscheint teaser, summary, summaryEasy (vorher teaser, summaryEasy)" in out
    assert "ohne Befund der KI-Prüfung in de: 26.999" in out
    assert [p.read_bytes() for p in paths] == before
    result = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert result["changed"] == ["26.999"] and result["clearedBase"] == ["26.999"]

    main(["ai-tidy", "--content", str(folder)])
    assert "(geändert): 1 Geschäfte" in capsys.readouterr().out
    assert paths[1].read_bytes() == before[1]
    tidied = store.read(paths[0])
    assert tidied["checks"]["ai"]["findings"] == []
    assert tidied["checks"]["ai"]["kindHashes"] == loop["checks"]["ai"]["kindHashes"]
    assert tidy_folder(folder, SETTINGS, write=False)["businesses"] == 0
