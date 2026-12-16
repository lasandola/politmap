"""Generator mit einem nachgebauten OpenAI-kompatiblen Server (kein echtes Modell)."""

import json
import re
from dataclasses import replace

import httpx
import pytest

from pipeline.texts import store
from pipeline.texts.checks import name_pattern, rule_findings, texts_hash
from pipeline.texts.generate import (
    _check_validator,
    ai_check,
    check_schema,
    decide,
    generate_record,
    lms_key,
    verify_facts,
)
from pipeline.texts.llm import ChatClient, parse_json
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import load_sources, member_names
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()
# fr und it sperren wie vor 0.14.0 (ai_check.blocking_languages), für die Regeln dahinter
ALL_LANGS = TextSettings(
    raw={**SETTINGS.raw, "ai_check": {**SETTINGS.raw["ai_check"], "blocking_languages": None}},
    prompts=SETTINGS.prompts,
)

FACTS = [
    {
        "id": "f1",
        "field": "initialSituation",
        "statement": "Der Bundesrat hat die Botschaft am 5. Juni 2026 verabschiedet.",
        "quote": "Der Bundesrat hat am 5. Juni 2026 die Botschaft zur Änderung des Testgesetzes "
        "verabschiedet.",
    },
    {
        "id": "f2",
        "field": "initialSituation",
        "statement": "Gemeinden sollen bis zu 1'500 Franken pro Jahr erhalten.",
        "quote": "Künftig sollen Gemeinden für Prüfungen bis zu 1'500 Franken pro Jahr erhalten.",
    },
    {
        "id": "f3",
        "field": "initialSituation",
        "statement": "Zuständig ist das Bundesamt für Tests.",
        # Leerzeichen statt geschütztem Leerzeichen: gilt trotzdem als wörtlich.
        "quote": "Für die Bewilligung ist das Bundesamt für Tests zuständig.",
    },
    {
        "id": "f4",
        "field": "initialSituation",
        "statement": "Erfunden.",
        "quote": "Dieser Satz steht nirgends in der Quelle des Geschäfts.",
    },
]

TEXTS = {
    "de": {
        "teaser": [{"text": "Gemeinden sollen Geld für Prüfungen erhalten.", "facts": ["f2"]}],
        "summary": [
            {"text": "Der Bundesrat will das Testgesetz ändern.", "facts": ["f1"]},
            {"text": "Gemeinden sollen bis zu 1'500 Franken pro Jahr erhalten.", "facts": ["f2"]},
        ],
        "summaryEasy": [
            {"text": "Der Bundesrat will ein Gesetz ändern.", "facts": ["f1"]},
            {"text": "Gemeinden bekommen bis zu 1'500 Franken im Jahr.", "facts": ["f2"]},
        ],
    },
    "fr": {
        "teaser": [{"text": "Les communes recevraient de l'argent.", "facts": ["f2"]}],
        "summary": [
            {"text": "Le Conseil fédéral veut modifier la loi sur les tests.", "facts": ["f1"]},
            {"text": "Les communes recevraient jusqu'à 1500 francs par an.", "facts": ["f2"]},
        ],
        "summaryEasy": [
            {"text": "Le Conseil fédéral veut changer une loi.", "facts": ["f1"]},
            {"text": "Les communes reçoivent jusqu'à 1500 francs par an.", "facts": ["f2"]},
        ],
    },
    "it": {
        "teaser": [{"text": "I Comuni riceverebbero denaro.", "facts": ["f2"]}],
        "summary": [
            {"text": "Il Consiglio federale vuole modificare la legge.", "facts": ["f1"]},
            {"text": "I Comuni riceverebbero fino a 1500 franchi all'anno.", "facts": ["f2"]},
        ],
        "summaryEasy": [
            {"text": "Il Consiglio federale vuole cambiare una legge.", "facts": ["f1"]},
            {"text": "I Comuni ricevono fino a 1500 franchi all'anno.", "facts": ["f2"]},
        ],
    },
}


def check_answer(user: str, findings: list[dict] | None = None) -> dict:
    """Antwort der KI-Prüfung in der inneren Form der Tests: ein Urteil pro Satz-ID aus dem
    Auftrag (verdict ok/problem, findings). findings in der gespeicherten Form (lang, text,
    sentence, issue, explanation, optional words) werden «problem». Auf die Leitung geht sie
    über wire()."""
    out = []
    for sid in re.findall(r"^\[(\w+\.\w+\.\d+)\]", user, flags=re.MULTILINE):
        lang, kind, n = sid.split(".")
        hits = [
            {"issue": x["issue"], "explanation": x["explanation"]}
            | ({"words": x["words"]} if "words" in x else {})
            | ({"kind": x["kind"]} if "kind" in x else {})
            for x in findings or []
            if (x["lang"], x["text"], x["sentence"]) == (lang, kind, int(n))
        ]
        out.append({"id": sid, "verdict": "problem" if hits else "ok", "findings": hits})
    return {"sentences": out}


# Urteil der engen Prüfung aus einem Befund der inneren Form: unsupported wird new_fact,
# jede andere Angabe contradiction (gespeichert als ai_new_fact, ai_contradiction)
WIRE_VERDICT = {"unsupported": "new_fact", "new_fact": "new_fact"}
# fr und it: Art der Abweichung (seit 0.13.0); alle hier gewählten Arten sperren
WIRE_KIND = {"number": "number", "unsupported": "addition", "new_fact": "addition"}


def wire(content):
    """Antwort einer Prüfung in der inneren Form (verdict problem, findings) im Schema der
    engen Prüfung (verdict contradiction/new_fact, words, reason). Andere Antworten bleiben."""
    items = content.get("sentences") if isinstance(content, dict) else None
    if not isinstance(items, list) or not any(
        isinstance(x, dict) and "findings" in x for x in items
    ):
        return content
    out = []
    for x in items:
        if not isinstance(x, dict) or "findings" not in x:
            out.append(x)
            continue
        f = (x["findings"] or [{}])[0]
        translated = not str(x["id"]).startswith("de.")
        if x["verdict"] == "ok" and not x["findings"]:
            item = {"id": x["id"], "verdict": "ok", "words": "", "reason": ""}
            out.append(item | ({"kind": "none"} if translated else {}))
            continue
        verdict = WIRE_VERDICT.get(f.get("issue"), "contradiction")
        item = {
            "id": x["id"],
            "verdict": x["verdict"] if x["verdict"] not in ("ok", "problem") else verdict,
            "words": f.get("words", ""),
            "reason": f.get("explanation", ""),
        }
        if translated:
            item["kind"] = f.get("kind") or WIRE_KIND.get(f.get("issue"), "subject")
        out.append(item)
    return {**content, "sentences": out}


def correction_answer(user: str, fix=None) -> dict:
    """Antwort auf einen Korrekturauftrag: für jeden freigegebenen Satz fix(id, Satz) oder,
    ohne fix oder wenn fix None liefert, der Satz unverändert."""
    allowed = re.search(r"^Ändern darfst du nur diese Sätze: (.+)$", user, flags=re.MULTILINE)
    ids = allowed.group(1).split(", ")
    current = {}
    for m in re.finditer(r"^\[([\w.]+)\] (.*)\n    Fakten: (.*)$", user, flags=re.MULTILINE):
        current[m.group(1)] = {"text": m.group(2), "facts": m.group(3).split(", ")}
    out = []
    for sid in ids:
        replacement = fix(sid, current[sid]) if fix else None
        out.append({"id": sid, "replacement": replacement or [current[sid]]})
    return {"sentences": out}


LANG_CODES = {"Deutsch": "de", "Französisch": "fr", "Italienisch": "it"}


def translation_answer(system: str, user: str, texts=TEXTS) -> dict:
    """Antwort auf einen Übersetzungsauftrag: für jede ID der Text an derselben Stelle in
    texts (bei mehr Sätzen als dort der letzte)."""
    lang = LANG_CODES[re.search(r"Zielsprache: (\w+)", system).group(1)]
    ids = re.search(r"^Zu übersetzen: (.+)$", user, flags=re.MULTILINE).group(1).split(", ")
    out = []
    for sid in ids:
        _, kind, n = sid.split(".")
        items = texts[lang][kind]
        out.append({"id": sid, "text": items[min(int(n), len(items)) - 1]["text"]})
    return {"sentences": out}


def confirm_answer(user: str, confirmed: bool = True) -> dict:
    """Zweite Meinung: bestätigt mit dem ersten Wort des Satzes oder verworfen, mit der Zeile
    des amtlichen Titels als Stelle aus der Grundlage."""
    text = re.search(r"^Zu beurteilender Satz [\w.]+: (.*)$", user, flags=re.MULTILINE).group(1)
    words = text.split()[0] if confirmed else ""
    title = re.search(r"^Amtlicher Titel: .*$", user, flags=re.MULTILINE).group(0)
    evidence = "" if confirmed else title
    return {"confirmed": confirmed, "words": words, "evidence": evidence, "reason": "Attrappe"}


def answer(system: str, user: str, texts=TEXTS, findings=None, fix=None, confirm=True) -> dict:
    """Antwort der Attrappe je nach Auftrag (Systemprompt)."""
    if "Belegliste an" in system:
        return {"facts": FACTS}
    if "drei kurze Texte" in system:
        return texts[LANG_CODES[re.search(r"Sprache: (\w+)", system).group(1)]]
    if "korrigierst nur" in system:
        return correction_answer(user, fix)
    if "Du übersetzt" in system:
        return translation_answer(system, user, texts)
    if "zweite Meinung" in system:
        return confirm_answer(user, confirm)
    return check_answer(user, findings)


def fake_server(
    log: list,
    texts=TEXTS,
    findings=None,
    reject_schema=False,
    in_reasoning=False,
    fix=None,
    confirm=True,
):
    """Antwortet je nach verlangtem Schema wie ein OpenAI-kompatibler Server."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        log.append(body)
        if reject_schema and "response_format" in body:
            return httpx.Response(400, json={"error": "response_format not supported"})
        system = body["messages"][0]["content"]
        content = wire(
            answer(system, body["messages"][1]["content"], texts, findings, fix, confirm)
        )
        # Denkspur vor der Antwort, wie bei Qwen
        text = "<think>überlegen</think>" + json.dumps(content, ensure_ascii=False)
        message = {"role": "assistant", "content": text}
        if in_reasoning:
            # LM Studio mit Qwen 3.6 und JSON-Schema: Antwort im Feld reasoning_content
            message = {"role": "assistant", "content": "", "reasoning_content": text}
        return httpx.Response(
            200,
            json={
                "choices": [{"message": message}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    return httpx.MockTransport(handler)


@pytest.fixture
def source(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    sources = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)
    return folder, sources[20269999]


def test_generate_record(source):
    folder, src = source
    writer = SETTINGS.model("apertus-8b")
    log: list = []
    client = ChatClient(writer.endpoint, transport=fake_server(log))
    names = name_pattern(member_names([folder]))
    record = generate_record(src, SETTINGS, writer, client, names)

    assert "error" not in record
    assert [f["id"] for f in record["facts"]] == ["f1", "f2", "f3"]
    assert record["rejectedFacts"][0]["id"] == "f4"
    assert set(record["texts"]) == {"de", "fr", "it"}
    # Ohne KI-Prüfung nie ok (Supervision T5), sonst keine Befunde
    assert [x["check"] for x in record["checks"]["rules"]] == ["ai_check_missing"]
    # Stufe aus config/texts.yaml (im MVP warn, Entscheid 6.12.2026)
    assert record["checks"]["status"] == SETTINGS.level("ai_check_missing")
    assert record["source"]["hash"] == src.hash()
    assert record["source"]["fields"] == ["title", "initialSituation"]
    assert record["generated"]["writer"]["key"] == "apertus-8b"
    assert record["generated"]["usage"]["calls"] == 4  # Belegliste + 3 Sprachen
    # SDA-Meldungen (proceedings) gehen nie an das Modell
    assert all("Muster sagte" not in m["content"] for b in log for m in b["messages"])
    # Strukturierte Ausgabe wird verlangt
    assert log[0]["response_format"]["type"] == "json_schema"
    assert log[0]["model"] == writer.model


def test_answer_in_reasoning_content_is_used(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    client = ChatClient(writer.endpoint, transport=fake_server([], in_reasoning=True))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert set(record["texts"]) == {"de", "fr", "it"}


def test_server_without_structured_output_falls_back(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    log: list = []
    client = ChatClient(writer.endpoint, transport=fake_server(log, reject_schema=True))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert "response_format" not in log[-1]


def test_invalid_answer_is_retried_then_recorded(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json={"choices": [{"message": {"content": "kein JSON"}}]})

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, writer, client)
    assert len(calls) == 2
    assert "keine gültige Antwort" in record["error"]
    assert record["checks"]["status"] == "fail"


def test_names_and_banned_terms_are_findings(source):
    folder, src = source
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"][0]["text"] = "Laut Muster ist die Änderung wichtig."
    writer = SETTINGS.model("apertus-8b")
    client = ChatClient(writer.endpoint, transport=fake_server([], texts=texts))
    record = generate_record(src, SETTINGS, writer, client, name_pattern(member_names([folder])))
    checks = {(x["check"], x.get("lang")) for x in record["checks"]["rules"]}
    assert ("person_name", "de") in checks
    assert ("banned_term", "de") in checks
    assert record["checks"]["status"] == "fail"


def test_ai_check_needs_other_family_and_records_findings(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    same = SETTINGS.model("apertus-70b")
    with pytest.raises(ValueError):
        ai_check(src, record, SETTINGS, same, ChatClient(same.endpoint))

    checker = SETTINGS.model("qwen-27b")
    finding = {
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "issue": "translation",
        "explanation": "fr sagt «recevraient», de «sollen erhalten».",
    }
    client = ChatClient(checker.endpoint, transport=fake_server([], findings=[finding]))
    record = ai_check(src, record, ALL_LANGS, checker, client)
    ai = record["checks"]["ai"]
    assert ai["model"]["key"] == "qwen-27b"
    assert ai["findings"][0]["check"] == "ai_contradiction"
    assert ai["textsHash"] == texts_hash(record)
    assert record["checks"]["status"] == "fail"  # Befunde der KI-Prüfung sperren den Text
    assert not any(x["check"] == "ai_check_missing" for x in record["checks"]["rules"])

    clean = ChatClient(checker.endpoint, transport=fake_server([], findings=[]))
    record = ai_check(src, record, ALL_LANGS, checker, clean)
    assert record["checks"]["status"] == "ok", record["checks"]["rules"]


def test_fact_naming_a_council_member_is_rejected_and_blocks(source):
    _, src = source
    names = re.compile(r"\bGemeinden\b")  # steht im Zitat von f2, hier als Name
    facts, rejected = verify_facts(FACTS, src, SETTINGS, names)
    assert [x["id"] for x in facts] == ["f1", "f3"]
    named = next(x for x in rejected if x["id"] == "f2")
    assert named["quote"] == "" and named["statement"] == ""  # öffentlich: ohne Namen
    assert "Ratsmitglied" in named["reason"]
    # Name mit anderem Grund (nicht wörtlich) und Name nur in der Aussage: ohne Text gespeichert
    other = [
        {**FACTS[3], "quote": FACTS[3]["quote"] + " Gemeinden"},
        {**FACTS[0], "statement": "Die Gemeinden sagen es."},
    ]
    facts, rejected = verify_facts(other, src, SETTINGS, names)
    assert facts == []
    assert [(x["quote"], x["statement"]) for x in rejected] == [("", ""), ("", "")]
    assert rejected[0]["reason"] == "Zitat steht nicht wörtlich im Feld"
    # Genitiv-s zählt mit; person_name_ignore gibt den Namen frei
    assert name_pattern({"Gemeinde"}).search("des Gemeindes")
    assert name_pattern({"Gemeinde"}, ignore=["Gemeinde"]) is None
    # Steht ein solcher Fakt in einer Datei (älterer Lauf), sperrt die Regel person_name
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    found = [
        (x["level"], x["detail"])
        for x in rule_findings(record, SETTINGS, src, names)
        if x["check"] == "person_name" and x["detail"].startswith("Fakt")
    ]
    assert found == [("fail", "Fakt f2 nennt ein Ratsmitglied")]


def test_translation_findings_block_only_factual_kinds(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    checker = SETTINGS.model("qwen-27b")
    wording = {
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "issue": "translation",
        "kind": "wording",
        "words": "recevraient",
        "explanation": "Konditional statt «sollen».",
    }
    client = ChatClient(checker.endpoint, transport=fake_server([], findings=[wording]))
    record = ai_check(src, record, ALL_LANGS, checker, client)
    ai = record["checks"]["ai"]
    assert ai["findings"] == []
    assert [(x["check"], x["kind"]) for x in ai["notes"]] == [("ai_contradiction", "wording")]
    assert record["checks"]["status"] == "warn"  # Hinweis, sperrt nicht

    # Immer sperren: neue Tatsache, Zitat nicht im Satz, Deutsch
    for blocked in (
        wording | {"issue": "new_fact"},
        wording | {"words": "steht nicht im Satz"},
        wording | {"lang": "de", "words": "sollen"},
    ):
        client = ChatClient(checker.endpoint, transport=fake_server([], findings=[blocked]))
        record = ai_check(src, record, ALL_LANGS, checker, client)
        assert len(record["checks"]["ai"]["findings"]) == 1, blocked
        assert "notes" not in record["checks"]["ai"]

    actor = wording | {"kind": "actor", "explanation": "Ständerat statt Bundesrat."}
    client = ChatClient(checker.endpoint, transport=fake_server([], findings=[actor]))
    record = ai_check(src, record, ALL_LANGS, checker, client)
    ai = record["checks"]["ai"]
    assert [x["kind"] for x in ai["findings"]] == ["actor"]
    assert "notes" not in ai
    assert record["checks"]["status"] == "fail"


def test_translation_findings_are_only_notes_since_0_14(source):
    """Seit 0.14.0 sperrt in fr und it kein Befund der KI-Prüfung, auch kein Sachfehler,
    keine neue Tatsache und kein falsches Zitat; in de sperrt jeder Befund."""
    assert SETTINGS.check_blocking_languages == {"de"}
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    checker = SETTINGS.model("qwen-27b")
    actor = {
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "issue": "translation",
        "kind": "actor",
        "words": "recevraient",
        "explanation": "Ständerat statt Bundesrat.",
    }
    for finding in (
        actor,
        actor | {"issue": "new_fact", "kind": "addition"},
        actor | {"words": "steht nicht im Satz"},
        actor | {"lang": "it", "words": "riceverebbero"},
    ):
        client = ChatClient(checker.endpoint, transport=fake_server([], findings=[finding]))
        record = ai_check(src, record, SETTINGS, checker, client)
        ai = record["checks"]["ai"]
        assert ai["findings"] == [], finding
        assert len(ai["notes"]) == 1
        assert record["checks"]["status"] == "warn"

    german = actor | {"lang": "de", "words": "sollen"}
    client = ChatClient(checker.endpoint, transport=fake_server([], findings=[german]))
    record = ai_check(src, record, SETTINGS, checker, client)
    assert len(record["checks"]["ai"]["findings"]) == 1
    assert record["checks"]["status"] == "fail"


def test_translation_check_needs_a_kind():
    validate = _check_validator(["fr.teaser.1"], kinds=True)
    with pytest.raises(ValueError, match="kind"):
        validate({"sentences": [{"id": "fr.teaser.1", "verdict": "contradiction", "kind": "none"}]})
    validate({"sentences": [{"id": "fr.teaser.1", "verdict": "ok", "kind": "none"}]})
    item = check_schema(["fr.teaser.1"], kinds=True)["properties"]["sentences"]["items"]
    assert "kind" in item["required"]
    assert (
        "kind" not in check_schema(["de.teaser.1"])["properties"]["sentences"]["items"]["required"]
    )


def test_decide_never_overwrites_reviewed_texts(source, tmp_path):
    folder, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    assert decide(None, src, writer, SETTINGS, force=False) == "generate"
    assert decide(record, src, writer, SETTINGS, force=False) == "skip"
    assert decide(record, src, writer, SETTINGS, force=True) == "generate"
    other = SETTINGS.model("qwen-27b")
    assert decide(record, src, other, SETTINGS, force=False) == "generate"

    record["review"]["status"] = "reviewed"
    assert decide(record, src, writer, SETTINGS, force=True) == "skip"
    changed_folder = write_snapshot(
        tmp_path / "raw2", stamp="20261207T120000Z", initial_de="<p>Neuer Text.</p>"
    )
    changed = load_sources([changed_folder], SETTINGS.languages, SETTINGS.source_fields)
    new_src = changed[20269999]
    assert new_src.hash() != src.hash()
    assert decide(record, new_src, writer, SETTINGS, force=True) == "source_changed"


def test_decide_older_prompt_version(source):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    record["generated"]["promptVersion"] = "1"
    keep = replace(SETTINGS, raw={**SETTINGS.raw, "regenerate": {"on_prompt_change": False}})
    assert decide(record, src, writer, keep, force=False) == "skip"
    assert decide(record, src, writer, keep, force=True) == "generate"
    renew = replace(SETTINGS, raw={**SETTINGS.raw, "regenerate": {"on_prompt_change": True}})
    assert decide(record, src, writer, renew, force=False) == "generate"


def test_store_roundtrip(source, tmp_path):
    _, src = source
    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    path = store.write(record, tmp_path / "content")
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# KI-Texte zu Geschäft 26.999")
    assert text.index("review:") < text.index("texts:") < text.index("facts:")
    assert store.read(path) == record


def test_verify_facts_checks_length_and_duplicates(source):
    _, src = source
    facts = [
        {"id": "f1", "field": "initialSituation", "statement": "x", "quote": "Der Bundesrat"},
        {"id": "f2", "field": "nope", "statement": "x", "quote": "Der Bundesrat hat am"},
        {**FACTS[1]},
        {**FACTS[1]},
    ]
    ok, rejected = verify_facts(facts, src, SETTINGS)
    assert [x["id"] for x in ok] == ["f2"]
    assert [x["reason"] for x in rejected] == [
        "Zitat hat 13 Zeichen",
        "Feld nope gibt es nicht",
        "ID doppelt",
    ]


def test_parse_json_variants():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('<|inner_prefix|>denken<|inner_suffix|>{"a": 2}') == {"a": 2}
    with pytest.raises(ValueError):
        parse_json("[1, 2]")


def test_api_key_comes_from_environment(monkeypatch):
    endpoint = SETTINGS.endpoint("infomaniak")
    monkeypatch.delenv("INFOMANIAK_API_KEY", raising=False)
    monkeypatch.setenv("INFOMANIAK_PRODUCT_ID", "123")
    assert endpoint.resolved_url() == "https://api.infomaniak.com/2/ai/123/openai/v1"
    with pytest.raises(RuntimeError, match="INFOMANIAK_API_KEY fehlt"):
        endpoint.api_key()
    monkeypatch.delenv("INFOMANIAK_PRODUCT_ID")
    with pytest.raises(RuntimeError, match="INFOMANIAK_PRODUCT_ID"):
        endpoint.resolved_url()


def motion_snapshot(root):
    """Vorstoss mit Antrag des Bundesrats (Felder wie bei einer echten Motion)."""
    folder = write_snapshot(root)
    for lang in ("de", "fr", "it"):
        path = folder / "businesses" / f"20269999_{lang}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        b = envelope["payload"]
        b["type"] = {"key": "MOTION", "name": "Motion", "abbreviation": "Mo."}
        b["businessSummary"] = None
        b["texts"] = {"submittedText": INITIAL_DE_MOTION}
        b["response"] = {
            "proposal": {"name": {"de": "Ablehnung", "fr": "Rejet", "it": "Respingere"}[lang]},
            "text": "<p>Der Bundesrat lehnt die Motion ab.</p>",
        }
        path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
    return folder


INITIAL_DE_MOTION = (
    "<p>Der Bundesrat wird beauftragt, ein Register für Testgeräte einzuführen.</p>"
    "<p>Das Register soll den Behörden und den Spitälern offenstehen.</p>"
)


def test_facts_retry_when_federal_council_position_missing(tmp_path):
    """Supervision T4: Fehlt in der Belegliste der Antrag des Bundesrats, zweiter Versuch."""
    folder = motion_snapshot(tmp_path / "raw")
    src = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]
    assert src.fields["de"]["responseProposal"] == "Ablehnung"
    first = [
        {
            "id": "f1",
            "field": "submittedText",
            "statement": "Register verlangt.",
            "quote": "Der Bundesrat wird beauftragt, ein Register für Testgeräte einzuführen.",
        },
        {
            "id": "f2",
            "field": "submittedText",
            "statement": "Zugang für Behörden.",
            "quote": "Das Register soll den Behörden und den Spitälern offenstehen.",
        },
        {
            "id": "f3",
            "field": "response",
            "statement": "Bundesrat lehnt ab.",
            "quote": "Der Bundesrat lehnt die Motion ab.",
        },
    ]
    prompts = []

    def handler(request):
        body = json.loads(request.content)
        prompts.append(body["messages"][-1]["content"])
        system = body["messages"][0]["content"]
        if "Belegliste an" in system:
            facts = first[:2] if len(prompts) == 1 else first
            content = {"facts": facts}
        elif "drei kurze Texte" in system:
            assert "nennt den Antrag des Bundesrats" in system
            content = {
                "teaser": [{"text": "Ein Register.", "facts": ["f1"]}],
                "summary": [
                    {"text": "Eine Motion verlangt ein Register.", "facts": ["f1"]},
                    {"text": "Der Bundesrat beantragt die Ablehnung.", "facts": ["f3"]},
                ],
                "summaryEasy": [
                    {"text": "Ein Register.", "facts": ["f1"]},
                    {"text": "Der Bundesrat ist dagegen.", "facts": ["f3"]},
                ],
            }
        else:
            content = check_answer(body["messages"][1]["content"])
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
        )

    writer = SETTINGS.model("apertus-8b")
    record = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    )
    assert "Antrag des Bundesrats" in prompts[1]
    assert [f["id"] for f in record["facts"]] == ["f1", "f2", "f3"]
    checks = {x["check"] for x in record["checks"]["rules"]}
    assert "federal_council_position_missing" not in checks


def test_weights_fingerprint(tmp_path, monkeypatch):
    from pipeline.texts import generate as gen

    monkeypatch.setattr(gen, "FINGERPRINTS", tmp_path / "fp.json")
    model = SETTINGS.model("apertus-8b")
    folder = tmp_path / "models" / model.download
    folder.mkdir(parents=True)
    (folder / "model.safetensors").write_bytes(b"gewichte")
    (folder / "config.json").write_text("{}")
    fp = gen.weights_fingerprint(model, [tmp_path / "models"])
    assert fp and fp.startswith("sha256:")
    assert gen.weights_fingerprint(model, [tmp_path / "models"]) == fp  # aus dem Cache
    assert gen.weights_fingerprint(model, [tmp_path / "leer"]) is None
    assert gen.weights_fingerprint(SETTINGS.model("apertus-70b")) is None  # kein lokales Modell


def test_lms_key_maps_folder_to_model_key():
    listing = json.dumps(
        [
            {"modelKey": "apertus-v1.5-8b-mlx", "path": "tokimoa/apertus-v1.5-8b-mlx-4bit"},
            {"modelKey": "other", "path": "x/y"},
        ]
    )
    assert lms_key("tokimoa/apertus-v1.5-8b-mlx-4bit", listing) == "apertus-v1.5-8b-mlx"
    assert lms_key("missing/model", listing) == "missing/model"
    assert lms_key("missing/model", "kein json") == "missing/model"
