"""Begründung der KI-Prüfung auswerten (config/texts.yaml 0.20.4, docs/texte.md «Begründung der
KI-Prüfung»): Urteil ok im letzten Satz der Begründung (Befund nach checks.ai.dismissed),
Selbstkorrektur als ai_unclear (in de sperrend, in fr und it Hinweis), im Lauf und im Bestand
(`monitor texts ai-tidy`, ohne Sprachmodell)."""

import json
import re

import httpx
import pytest

from pipeline.texts import dashboard, store
from pipeline.texts import evaluate as ev
from pipeline.texts.__main__ import main
from pipeline.texts.checks import kind_hashes, release_state, status, texts_hash
from pipeline.texts.generate import (
    _confirm,
    ai_check,
    generate_record,
    review_record,
    rewrite_kinds,
)
from pipeline.texts.llm import ChatClient, Usage
from pipeline.texts.reasons import (
    ends_with_ok,
    ok_sentence,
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
WRITER = SETTINGS.model("apertus-8b")
UNCLEAR_TEXT = "KI-Begründung widersprüchlich, bitte von Hand prüfen"
DISMISSED_TEXT = "Letzter Satz der Begründung ist ein Urteil ok"

# Begründung aus dem Bestand (25.063, Prompts 11, de, summary Satz 1), ohne die Wörter
LOOP_OK = (
    "Das Zitat sagt 2,4 Milliarden, nicht 2,4 Milliarden – der Satz hat ein Komma statt Punkt "
    "als Dezimaltrennzeichen verwendet. Warte: Das ist nur Schreibweise. Tatsächlich: Der Satz "
    "sagt '2,4 Milliarden' mit Komma, das Zitat auch. Nein, beides gleich. Verdict: ok."
)


def settings_with(change) -> TextSettings:
    raw = json.loads(json.dumps(SETTINGS.raw))
    change(raw)
    return TextSettings(raw=raw, prompts=SETTINGS.prompts)


@pytest.mark.parametrize(
    ("reason", "sentence"),
    [
        (LOOP_OK, "Verdict: ok"),
        ("Beides gleich. Verdict: ok", "Verdict: ok"),
        ("Beides gleich. verdict ok.", "verdict ok"),
        ("Beides gleich. Urteil: OK.", "Urteil: OK"),
        ("Die Zahl steht so im Zitat. Also ok.", "Also ok"),
        ("Gleiche Bedeutung. Daher ok!", "Daher ok"),
        ("Gleiche Bedeutung. → ok", "→ ok"),
        ("Modusunterschied. (ok).", "(ok"),
        ("Gleiche Bedeutung. Kein Befund.", "Kein Befund"),
        ("Gleiche Bedeutung. **OK**", "**OK"),
        ("Gleiche Bedeutung. Also: «ok».", "Also: «ok"),
        ("Gleiche Bedeutung.\nVerdict: okay", "Verdict: okay"),
        ("  ok  ", "ok"),
    ],
)
def test_last_sentence_only_ok_is_ok(reason, sentence):
    assert ok_sentence(reason, SETTINGS) == sentence
    assert ends_with_ok(reason, SETTINGS)
    assert reason_outcome(reason, SETTINGS) == "ok"


@pytest.mark.parametrize(
    "reason",
    [
        # Befunde aus dem Review vom 17.12.2026: der letzte Satz ist mehr als ein Urteil ok
        "Der Betrag ist anders, der Rest ist ok.",
        "Die Zuschreibung fehlt. Das ist nicht ganz ok.",
        "La traduction dit 2028. Ce n'est pas ok.",
        "La traduzione dice 2028. Non è ok.",
        "Das Zitat sagt «nicht ok», der Satz «ok».",
        "Der Satz sagt «Die Prüfung ergab: ok».",
        "Das Zitat sagt: «Das Gesuch ist geprüft. Ok.»",
        "Der Satz ist ok.",
        "Nur Schreibweise → ok",
        "Ich entscheide 'ok'.",
        "Korrektur: ok.",
        "Ist das ok? Nein, der Satz nennt 2029 statt 2028.",
        "Also ok?",
        "Verdict: ok. Aber das Zitat sagt 2028, der Satz 2029.",
        "Das Zitat nennt 5 Millionen, der Satz 6 Millionen.",
        "Also, verdict: ok",
        # Nach-Review vom 17.12.2026 (R10): andere Anführungszeichen
        "Die Grundlage nennt „Kosten. Also ok“",
        'Die Grundlage: "Kosten. ok"',
        "The source says “costs. ok”",
        "",
        None,
    ],
)
def test_other_endings_stay_findings(reason):
    assert ok_sentence(reason, SETTINGS) is None
    assert reason_outcome(reason, SETTINGS) != "ok"


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        # Klare Zeichen einer Selbstkorrektur, mit Wortgrenzen
        ("Der Satz sagt X. Warte, das Zitat sagt Y.", "unclear"),
        ("Der Satz sagt X. Nein, warte: das Zitat sagt Y.", "unclear"),
        ("The quote says X. Wait, it says Y.", "unclear"),
        ("Actually the quote says Y.", "unclear"),
        ("Hmm, das Zitat sagt Y.", "unclear"),
        ("Der Satz sagt X. Aber Moment – das Zitat sagt Y.", "unclear"),
        ("Moment: das Zitat sagt Y.", "unclear"),
        ("Moment mal, das Zitat sagt Y.", "unclear"),
        ("Attends : la phrase allemande dit Y.", "unclear"),
        ("Aspetta, la frase tedesca dice Y.", "unclear"),
        ("Verdict: ok. Aber warte, das Zitat sagt 2028.", "unclear"),
        # Normale Begründungen (Review vom 17.12.2026), keine Marker
        ("Neubewertung: Das Zitat sagt Y.", None),
        ("Nach erneuter Prüfung: Das Zitat sagt Y.", None),
        ("Eine erneute Prüfung zeigt: Das Zitat sagt Y.", None),
        ("Korrektur: Das Zitat sagt Y, der Satz X.", None),
        ("Ich korrigiere die Zuordnung nicht, das Zitat sagt Y.", None),
        ("Der Satz sagt X. Prüfung: Das Zitat sagt Y.", None),
        ("Nein: Das Zitat sagt Y, der Satz X.", None),
        ("Das Zitat sagt nicht, dass die Ausgaben tatsächlich sinken.", None),
        ("Der Satz sagt X. Tatsächlich: das Zitat sagt Y.", None),
        # Gewöhnliche Wörter
        ("Der Bundesrat plant im Moment keine Änderung, der Satz sagt eine.", None),
        ("Der Satz nennt den Moment der Abstimmung nicht.", None),
        # Nach-Review vom 17.12.2026 (R9)
        ("Im Moment, so das Zitat, gilt Y; der Satz sagt X.", None),
        ("Au moment, la phrase dit X; la citation dit Y.", None),
        ("À partir du moment, la phrase dit X.", None),
        ("Le moment-là n'est pas dans la citation.", None),
        ("Der Satz sagt X. Moment - das Zitat sagt Y.", "unclear"),
        ("Die Wartezeit steht nicht im Zitat; der Bundesrat erwartet nichts.", None),
        ("Die Übersetzung sagt «il Consiglio federale aspetta la decisione».", None),
        ("La traduction dit «il attends», der deutsche Satz «er wartet».", None),
        ("Die Zitate sagen «Nein» zur Vorlage, der Satz «Ja».", None),
        ("", None),
        (None, None),
    ],
)
def test_reason_outcome(reason, expected):
    assert reason_outcome(reason, SETTINGS) == expected


def test_without_reason_rules_nothing_changes():
    plain = settings_with(lambda r: r["ai_check"].pop("reason"))
    assert reason_outcome(LOOP_OK, plain) is None
    assert ok_sentence("Verdict: ok", plain) is None
    assert plain.check_reason.markers == () and plain.check_reason.unclear_detail == ""


def test_word_end_and_sentence_rules_come_from_the_configuration():
    # Ohne «.» unter ignore_at_end endet «Verdict: ok.» nicht mit einem Wort
    strict = settings_with(
        lambda r: r["ai_check"]["reason"].update(
            ignore_at_end=r["ai_check"]["reason"]["ignore_at_end"].replace(".", "")
        )
    )
    assert ok_sentence("Gleich. Verdict: ok", strict) == "Verdict: ok"
    assert ok_sentence("Gleich. Verdict: ok.", strict) is None
    # Ohne Zeilenumbruch als Satzgrenze ist der letzte Satz länger
    lines = settings_with(lambda r: r["ai_check"]["reason"].update(sentence_break="[.!?](?=\\s)"))
    assert ok_sentence("Gleich\nVerdict: ok", SETTINGS) == "Verdict: ok"
    assert ok_sentence("Gleich\nVerdict: ok", lines) is None
    # Ein weiteres Wort am Anfang (ok_prefixes) und eine andere Wendung (ok_phrases)
    more = settings_with(
        lambda r: r["ai_check"]["reason"].update(ok_prefixes=["korrektur"], ok_phrases=["passt"])
    )
    assert ok_sentence("Gleich. Korrektur: passt.", more) == "Korrektur: passt"
    assert ok_sentence("Gleich. Verdict: ok.", more) is None


@pytest.mark.parametrize(
    ("reason", "message"),
    [
        ({"unclear_markers": ["(warte"], "unclear_detail": "x"}, "unclear_markers"),
        ({"unclear_markers": ["warte"]}, "unclear_detail"),
        ({"word": "[^\\W_]+", "ok_phrases": ["ok!"], "dismissed_detail": "x"}, "ok_phrases"),
        ({"word": "[^\\W_]+", "ok_phrases": [""], "dismissed_detail": "x"}, "ok_phrases"),
        ({"ok_phrases": ["ok"], "dismissed_detail": "x"}, "word"),
        ({"word": "[^\\W_]+", "ok_phrases": ["ok"]}, "dismissed_detail"),
        ({"word": "(", "ok_phrases": ["ok"], "dismissed_detail": "x"}, "word"),
        ({"quotes": ["«"]}, "quotes"),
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
    assert SETTINGS.version == "0.22.1" and SETTINGS.prompt_version == "15"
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
    rec = generate_record(
        src, SETTINGS, WRITER, ChatClient(WRITER.endpoint, transport=fake_server([]))
    )
    return src, rec


def check_server(verdicts: dict[str, dict], log: list | None = None):
    """Prüfmodell: für die Satz-IDs in verdicts dieses Urteil (verdict, reason, words; words
    None: erstes Wort des Satzes), sonst ok. Andere Aufträge als die Prüfung (Korrektur,
    zweite Meinung) lassen den Test scheitern."""

    def handler(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content)["messages"]
        user = messages[1]["content"]
        assert "[de." in user or "[fr." in user or "[it." in user, "kein Prüfauftrag"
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


def _check(record, verdicts, log=None, settings=SETTINGS):
    src, rec = record
    rec = json.loads(json.dumps(rec))
    client = ChatClient(RUN_CHECKER.endpoint, transport=check_server(verdicts, log))
    return ai_check(src, rec, settings, RUN_CHECKER, client)


def test_run_reason_with_final_ok_goes_to_dismissed(record):
    rec = _check(
        record,
        {
            "de.summary.2": {"verdict": "contradiction", "reason": LOOP_OK},
            "fr.summary.2": {"verdict": "new_fact", "reason": "Gleich. Kein Befund."},
        },
    )
    ai = rec["checks"]["ai"]
    assert ai["findings"] == [] and "notes" not in ai
    word = rec["texts"]["de"]["summary"][1]["text"].split()[0]
    fr_word = rec["texts"]["fr"]["summary"][1]["text"].split()[0]
    assert ai["dismissed"] == [
        {
            "check": "ai_contradiction",
            "lang": "de",
            "text": "summary",
            "sentence": 2,
            "detail": f"«{word}»: {LOOP_OK}",
            "dismissedBy": "reason_ok",
            "reason": f"{DISMISSED_TEXT}: «Verdict: ok»",
        },
        {
            "check": "ai_new_fact",
            "lang": "fr",
            "text": "summary",
            "sentence": 2,
            "detail": f"«{fr_word}»: Gleich. Kein Befund.",
            "kind": "subject",
            "dismissedBy": "reason_ok",
            "reason": f"{DISMISSED_TEXT}: «Kein Befund»",
        },
    ]
    assert rec["checks"]["status"] != "fail"
    assert release_state(rec, SETTINGS).released == ("teaser", "summary", "summaryEasy")


def test_run_ok_inside_the_reason_stays_a_finding(record):
    reason = "Das Zitat sagt 2028. Der Rest ist ok."
    rec = _check(record, {"de.summary.2": {"verdict": "contradiction", "reason": reason}})
    ai = rec["checks"]["ai"]
    assert [x["check"] for x in ai["findings"]] == ["ai_contradiction"]
    assert ai["findings"][0]["detail"].endswith(f": {reason}") and "dismissed" not in ai
    assert rec["checks"]["status"] == "fail"


def test_run_self_correction_blocks_in_german_and_is_a_note_in_fr_it(record):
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
    word = rec["texts"]["de"]["summary"][1]["text"].split()[0]
    it_word = rec["texts"]["it"]["teaser"][0]["text"].split()[0]
    assert ai["findings"] == [
        {
            "check": "ai_unclear",
            "lang": "de",
            "text": "summary",
            "sentence": 2,
            # Die Begründung bleibt unverändert, der kurze Text steht daneben
            "detail": f"«{word}»: Das Zitat sagt 1500. Warte: Das ist nur Schreibweise.",
            "originalCheck": "ai_contradiction",
            "shortDetail": f"«{word}»: {UNCLEAR_TEXT}",
        },
        {
            "check": "ai_unclear",
            "lang": "de",
            "text": "summaryEasy",
            "sentence": 2,
            # Zitat nicht im Satz: keine Nachfrage, der Vermerk steht vor der Begründung
            "detail": "«nicht im Satz»: Zitat steht nicht im Satz. Hmm, steht nicht im Zitat.",
            "originalCheck": "ai_new_fact",
            "shortDetail": f"«nicht im Satz»: Zitat steht nicht im Satz. {UNCLEAR_TEXT}",
        },
    ]
    assert ai["notes"] == [
        {
            "check": "ai_unclear",
            "lang": "it",
            "text": "teaser",
            "sentence": 1,
            "detail": f"«{it_word}»: Wait, anders.",
            "kind": "actor",
            "originalCheck": "ai_contradiction",
            "shortDetail": f"«{it_word}»: {UNCLEAR_TEXT}",
        }
    ]
    assert not any("Nachfrage" in u for u in log) and "followUp" not in ai
    assert rec["checks"]["status"] == "fail"
    assert release_state(rec, SETTINGS).released == ("teaser",)


def test_run_clean_reason_still_blocks_in_german(record):
    rec = _check(
        record,
        {"de.summary.2": {"verdict": "contradiction", "reason": "Das Zitat nennt 1500 Franken."}},
    )
    ai = rec["checks"]["ai"]
    assert [x["check"] for x in ai["findings"]] == ["ai_contradiction"]
    assert ai["findings"][0]["detail"].endswith(": Das Zitat nennt 1500 Franken.")
    assert "shortDetail" not in ai["findings"][0]
    assert rec["checks"]["status"] == "fail"
    assert "summary" not in release_state(rec, SETTINGS).released


def test_unclear_finding_gets_no_correction_second_opinion_or_rewrite(record):
    src, rec = record
    rec = json.loads(json.dumps(rec))
    verdicts = {"de.summary.2": {"verdict": "contradiction", "reason": "Warte, das Zitat sagt Y."}}
    checker = ChatClient(RUN_CHECKER.endpoint, transport=check_server(verdicts))

    def no_call(request):
        raise AssertionError("kein Auftrag an den Schreiber wegen ai_unclear")

    writer = ChatClient(WRITER.endpoint, transport=httpx.MockTransport(no_call))
    out = review_record(src, rec, SETTINGS, RUN_CHECKER, checker, None, WRITER, writer)
    assert [x["check"] for x in out["checks"]["ai"]["findings"]] == ["ai_unclear"]
    assert "aiCorrection" not in out["generated"] and out["checks"]["status"] == "fail"
    # Kein Neuschreiben, wenn nur ai_unclear sperrt; auf Klick (forced) schon
    assert rewrite_kinds(out, SETTINGS) == ()
    assert rewrite_kinds(out, SETTINGS, ("summary",)) == ("summary",)
    # Zweite Meinung: nicht gestellt, der Befund bleibt und sperrt
    finding = out["checks"]["ai"]["findings"][0]
    kept, dismissed, stats = _confirm(src, out, SETTINGS, RUN_CHECKER, writer, [finding], Usage())
    assert dismissed == [] and stats["asked"] == 0 and stats["notAsked"] == 1
    assert kept == [{**finding, "confirmation": "nicht gestellt (KI-Begründung widersprüchlich)"}]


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
    # Urteil ok im letzten Satz sperrt nicht, ai_unclear sperrt in de (wie im Lauf)
    assert missing == [] and set(flags) == {"de.teaser.1", "de.summary.2"}


def test_measurement_raw_findings_without_reason_dismissals(record):
    src, rec = record
    client = ChatClient(
        RUN_CHECKER.endpoint,
        transport=check_server(
            {
                "de.summary.1": {"verdict": "contradiction", "reason": "Gleich. Verdict: ok"},
                "de.teaser.1": {"verdict": "new_fact", "reason": "Steht nicht im Zitat."},
            }
        ),
    )
    raw, kept, _, missing = ev.production_check(src, rec, SETTINGS, RUN_CHECKER, client)
    assert missing == [] and list(raw) == list(kept) == ["de.teaser.1"]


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
    # Regel 2 in de: weiter ein Befund (sperrt), Begründung unverändert, kurzer Text daneben
    assert ai["findings"] == [
        {
            **UNCLEAR_FINDING,
            "check": "ai_unclear",
            "originalCheck": "ai_new_fact",
            "shortDetail": f"«bis 2029»: Zitat steht nicht im Satz. {UNCLEAR_TEXT}",
        },
        CLEAN_FINDING,
    ]
    assert ai["notes"] == [
        {
            **NOTES[1],
            "check": "ai_unclear",
            "originalCheck": "ai_contradiction",
            "shortDetail": f"«Ginevra»: {UNCLEAR_TEXT}",
        },
        NOTES[2],
    ]
    # Regel 1: unverändert nach dismissed, mit Grund
    assert ai["dismissed"] == [
        {**LOOP_FINDING, "dismissedBy": "reason_ok", "reason": f"{DISMISSED_TEXT}: «Verdict: ok»"},
        {**NOTES[0], "dismissedBy": "reason_ok", "reason": f"{DISMISSED_TEXT}: «Kein Befund»"},
    ]
    assert (ai["textsHash"], ai["kindHashes"]) == hashes
    assert rec["checks"]["rules"] == rules
    assert rec["checks"]["status"] == status(rec, SETTINGS) == "fail"
    assert release_state(rec, SETTINGS).released == ("teaser",)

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


def test_tidy_record_keeps_second_opinion_dismissals(record):
    second = {**CLEAN_FINDING, "reason": "Die Zitate nennen alle Ausgaben.", "evidence": "x y z"}
    rec = _stored(record, [LOOP_FINDING], [NOTES[0]])
    rec["checks"]["ai"]["dismissed"] = [second]
    assert rec["checks"]["status"] == "fail"
    tidy_record(rec, SETTINGS)
    ai = rec["checks"]["ai"]
    assert ai["findings"] == [] and "notes" not in ai
    assert [x.get("dismissedBy") for x in ai["dismissed"]] == ["reason_ok", None, "reason_ok"]
    assert ai["dismissed"][1] == second
    assert rec["checks"]["status"] == status(rec, SETTINGS) != "fail"


def test_dashboard_shows_unclear_finding_with_short_text(record):
    rec = _stored(record, [UNCLEAR_FINDING])
    tidy_record(rec, SETTINGS)
    found = [x for x in dashboard._findings(rec, SETTINGS) if x["source"] == "ki"]
    assert [(x["check"], x["level"], x["label"], x["hard"], x["detail"]) for x in found] == [
        (
            "ai_unclear",
            "fail",
            "KI: Begründung widersprüchlich",
            False,
            f"«bis 2029»: Zitat steht nicht im Satz. {UNCLEAR_TEXT}",
        )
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
    assert "würde ändern): 1 Geschäfte; Befunde: 1 verworfen" in out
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
    assert tidied["checks"]["ai"]["dismissed"][0]["detail"] == LOOP_FINDING["detail"]
    assert tidied["checks"]["ai"]["kindHashes"] == loop["checks"]["ai"]["kindHashes"]
    assert tidy_folder(folder, SETTINGS, write=False)["businesses"] == 0
