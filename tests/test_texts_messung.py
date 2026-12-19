"""Messung der KI-Prüfung mit eingebauten Fehlern (pipeline/texts/evaluate.py), ohne Modell."""

import json
import re

import httpx
import pytest

from pipeline.texts import evaluate as ev
from pipeline.texts import store
from pipeline.texts.generate import generate_record
from pipeline.texts.llm import ChatClient
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import load_sources
from tests.test_texts_generate import fake_server
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()


@pytest.mark.parametrize(
    ("kind", "lang", "before", "after"),
    [
        (
            "proposal",
            "de",
            "Der Bundesrat beantragt die Ablehnung.",
            "Der Bundesrat beantragt die Annahme.",
        ),
        (
            "proposal",
            "fr",
            "Le Conseil fédéral propose le rejet.",
            "Le Conseil fédéral propose l'acceptation.",
        ),
        (
            "proposal",
            "it",
            "Propone di respingere la mozione.",
            "Propone di accogliere la mozione.",
        ),
        (
            "actor",
            "de",
            "Der Bundesrat will das Gesetz ändern.",
            "Der Ständerat will das Gesetz ändern.",
        ),
        ("actor", "it", "Il Consiglio federale propone.", "Il Consiglio degli Stati propone."),
        ("direction", "it", "Contro l'aumento dei prezzi.", "Contro la riduzione dei prezzi."),
        ("direction", "de", "Start-ups zu fördern.", "Start-ups einzuschränken."),
        ("negation", "de", "Er will das nicht ändern.", "Er will das ändern."),
        ("negation", "fr", "Il ne veut pas changer.", "Il veut changer."),
        ("number", "de", "Bis zu 1'500 Franken.", "Bis zu 1'501 Franken."),
        ("number", "fr", "En 2029.", "En 2028."),
        ("number", "de", "Von 2025 2026 an.", "Von 2026 2026 an."),
        ("number", "fr", "Avec 50 000 francs.", "Avec 50 001 francs."),
        ("proposal", "fr", "Le rejet de la motion.", "L'acceptation de la motion."),
        ("proposal", "fr", "Il renonce à l’acceptation.", "Il renonce au rejet."),
        ("proposal", "it", "Grazie all’accoglimento.", "Grazie al respingimento."),
        ("negation", "de", "Nicht alle zahlen.", "Alle zahlen."),
        (
            "addition",
            "de",
            "Gemeinden sollen Geld erhalten.",
            "Gemeinden sollen Geld erhalten, vor allem für Familien und kleine Unternehmen.",
        ),
    ],
)
def test_mutate(kind, lang, before, after):
    assert ev.mutate(before, kind, lang) == after


def test_mutate_returns_none_when_kind_does_not_fit():
    assert ev.mutate("Gemeinden sollen Geld erhalten.", "proposal", "de") is None
    assert ev.mutate("Ohne Ziffern.", "number", "de") is None


def test_changed_words():
    assert ev.changed_words("Der Bundesrat will.", "Der Ständerat will.") == ["ständerat"]
    assert ev.changed_words("Er will das nicht ändern.", "Er will das ändern.") == [
        "das",
        "ändern",
    ]


@pytest.fixture
def record(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    src = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]
    writer = SETTINGS.model("apertus-8b")
    rec = generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )
    return src, rec


def test_plan_is_fixed_and_keeps_fr_it_apart_from_german_changes(record):
    _, rec = record
    first = ev.plan(rec, SETTINGS, per_language=2)
    assert first == ev.plan(rec, SETTINGS, per_language=2)
    by_lang: dict[str, list[dict]] = {}
    for m in first:
        by_lang.setdefault(m["sid"].split(".")[0], []).append(m)
    for items in by_lang.values():
        assert len(items) <= 2
        assert len({m["type"] for m in items}) == len(items)
        assert len({m["sid"] for m in items}) == len(items)
    german = {m["sid"].split(".", 1)[1] for m in by_lang.get("de", [])}
    for lang in ("fr", "it"):
        assert not german & {m["sid"].split(".", 1)[1] for m in by_lang.get(lang, [])}
    assert ev.affected(first, SETTINGS) == {f"{la}.{x}" for x in german for la in ("fr", "it")}
    work = ev.apply(rec, first, SETTINGS)
    assert "checks" not in work and "checks" in rec  # Kopie, Original unverändert
    for m in first:
        lang, kind, n = m["sid"].split(".")
        assert work["texts"][lang][kind][int(n) - 1]["text"] == m["after"]
        assert rec["texts"][lang][kind][int(n) - 1]["text"] == m["before"]


def verify_server(log: list, drop_first: str | None = None):
    """Enge Prüfung: «contradiction» für Sätze mit einem Wort aus FLAG, sonst «ok». drop_first:
    diese ID fehlt in der ersten Antwort (Nachfrage)."""
    seen: set[str] = set()

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        log.append(user)
        out = []
        for sid, text in re.findall(r"^\[([\w.]+)\] (.*)$", user, flags=re.MULTILINE):
            if sid == drop_first and sid not in seen:
                seen.add(sid)
                continue
            word = next(
                (w for w in ("Ständerat", "Familien", "famiglie", "familles") if w in text), None
            )
            verdict = "contradiction" if word else "ok"
            out.append({"id": sid, "verdict": verdict, "words": word or "", "reason": ""})
        content = json.dumps({"sentences": out}, ensure_ascii=False)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    return httpx.MockTransport(handler)


def test_verify_check_asks_again_for_missing_verdicts(record):
    src, rec = record
    checker = SETTINGS.model("qwen-27b")
    log: list = []
    client = ChatClient(checker.endpoint, transport=verify_server(log, drop_first="de.summary.1"))
    flags, usage, missing = ev.verify_check(
        src, rec, SETTINGS, ev.load_prompts(SETTINGS), checker, client
    )
    assert missing == []
    assert usage.calls == 4  # de, Nachfrage de, fr, it
    assert "Zitat (" in log[0] and "Deutscher Satz:" in log[2]
    assert "Nachfrage" not in log[1] and log[1].count("[de.") == 1
    assert flags == {}  # Die Attrappe der Texte enthält keines der Wörter


def test_score_counts_hits_precise_and_clean(record):
    _, rec = record
    muts = [
        {"sid": "de.summary.1", "type": "actor", "after": "x", "words": ["ständerat"]},
        {"sid": "fr.summary.2", "type": "number", "after": "x", "words": ["1501"]},
    ]
    flags = {
        "de.summary.1": [{"words": "Der Ständerat"}],
        "fr.summary.1": [{"words": "veut"}],  # deutscher Satz verändert: zählt nicht
        "it.teaser.1": [{"words": "Comuni"}],
    }
    t = ev.score(rec, muts, flags, ["it.summary.2"], SETTINGS)
    assert (t.injected, t.hits, t.precise) == (2, 1, 1)
    total = len(ev.sentence_ids(rec, SETTINGS))
    assert t.unjudged == 1
    assert t.clean == total - 2 - 2 - 1  # ohne eingebaute, betroffene fr/it und ohne Urteil
    assert t.flagged_clean == 1
    assert t.by_type == {"actor": [1, 1], "number": [1, 0]}


def test_details_withhold_anything_from_changed_sentences(record):
    _, rec = record
    where = ev.sentence_ids(rec, SETTINGS)
    clean = next(s for s in where if s.startswith("de.") and s != "de.summary.1")
    lang, kind, n = where[clean]
    own = rec["texts"][lang][kind][n - 1]["text"].split()[0]
    before = rec["texts"]["de"]["summary"][0]["text"]
    muts = [
        {
            "sid": "de.summary.1",
            "type": "number",
            "before": before + " 2024",
            "after": "x",
            "words": ["4", "Zwölfjahresfrist"],
        }
    ]
    flags = {
        "de.summary.1": [{"issue": "contradiction", "words": "x", "reason": "geheim"}],
        clean: [
            {"issue": "new_fact", "words": own, "reason": "Steht nicht im Zitat."},
            {"issue": "new_fact", "words": own, "reason": "Die Zwölfjahresfrist fehlt."},
            {"issue": "new_fact", "words": own, "reason": "4 Jahre wie in de.summary.1."},
            {"issue": "new_fact", "words": "Zwölfjahresfrist", "reason": "fehlt"},
        ],
    }
    out = ev.details(rec, muts, flags, None, [], SETTINGS)
    injected = next(x for x in out if x["sid"] == "de.summary.1")
    assert set(injected) == {"business", "sid", "injected", "result", "precise"}
    got = next(x for x in out if x["sid"] == clean)["flags"]
    assert got[0]["reason"] == "Steht nicht im Zitat."
    assert got[1] == {"issue": "new_fact", "words": own, "withheld": True}
    assert got[2] == {"issue": "new_fact", "words": own, "withheld": True}
    assert got[3] == {"issue": "new_fact", "withheld": True}
    text = json.dumps(out, ensure_ascii=False)
    assert "Zwölfjahresfrist" not in text and "geheim" not in text


def test_run_end_to_end(record, tmp_path, monkeypatch):
    src, rec = record
    content = tmp_path / "content"
    store.write(rec, content)
    checker = SETTINGS.model("qwen-27b")

    def client_for(endpoint):
        return ChatClient(endpoint, transport=verify_server([]))

    monkeypatch.setattr(ev, "make_client", client_for)
    configs = ev.parse_configs(SETTINGS, "eng:qwen-27b")
    assert configs[0].model == checker
    out = tmp_path / "out"
    text = ev.run(SETTINGS, {src.id: src}, "Test", content, configs, 1.0, out_dir=out)
    assert "| eng:qwen-27b |" in text
    assert (out / "bericht.md").exists()
    faults = json.loads((out / "fehler.json").read_text(encoding="utf-8"))
    details = json.loads((out / "meldungen.json").read_text(encoding="utf-8"))["eng:qwen-27b"]
    words = ("Ständerat", "Familien", "famiglie", "familles")
    caught = {m["sid"] for m in faults if any(w in m["after"] for w in words)}
    result = {d["sid"]: d["result"] for d in details if "injected" in d}
    assert caught and all(result[sid] == "gemeldet" for sid in caught)
    assert {sid for sid, r in result.items() if r == "übersehen"} == {
        m["sid"] for m in faults
    } - caught
    # Nichts aus den veränderten Sätzen in meldungen.json (öffentliches Log)
    public = (out / "meldungen.json").read_text(encoding="utf-8")
    for m in faults:
        assert m["after"] not in public
        for w in ev.changed_words(m["before"], m["after"]):
            if len(w) >= 4 and w not in m["before"].casefold():
                assert w not in public.casefold(), w


def test_run_refuses_checker_of_writer_family(record, tmp_path):
    src, rec = record
    content = tmp_path / "content"
    store.write(rec, content)
    configs = ev.parse_configs(SETTINGS, "eng:apertus-70b")  # Schreiber: apertus-8b
    with pytest.raises(SystemExit, match="Modellfamilie"):
        ev.run(SETTINGS, {src.id: src}, "Test", content, configs, 1.0, out_dir=tmp_path / "o")


def test_failing_config_does_not_stop_the_others(record, tmp_path, monkeypatch):
    src, rec = record
    content = tmp_path / "content"
    store.write(rec, content)

    def client_for(endpoint):
        return ChatClient(endpoint, transport=verify_server([]))

    def broken(*args, **kwargs):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(ev, "make_client", client_for)
    monkeypatch.setattr(ev, "production_check", broken)
    configs = ev.parse_configs(SETTINGS, "eng:qwen-27b,produktion:qwen-27b")
    text = ev.run(SETTINGS, {src.id: src}, "Test", content, configs, 1.0, out_dir=tmp_path / "o")
    assert "Abbruch nach 0 Geschäften: RuntimeError" in text
    assert "| eng:qwen-27b | 1 |" in text


def test_parse_configs_rejects_unknown_mode():
    with pytest.raises(SystemExit):
        ev.parse_configs(SETTINGS, "streng:mistral-small-4")
    with pytest.raises(SystemExit):
        ev.parse_configs(SETTINGS, "eng:gibtsnicht")


def test_new_checker_models_have_price_and_no_thinking():
    for key in ("kimi-k2.6", "qwen-397b"):
        m = SETTINGS.model(key)
        assert m.price is not None
        assert "chat_template_kwargs" in (m.extra_body or {})


def test_production_check_counts_raw_and_kept_findings(record):
    src, rec = record
    checker = SETTINGS.model("qwen-27b")
    finding = {
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "issue": "translation",
        "words": "recevraient",
        "explanation": "anders als de",
    }
    # Mit zweiter Meinung (seit 0.12.0 im Lauf aus): verworfene Befunde zählen nur roh
    confirm_on = TextSettings(
        raw={
            **SETTINGS.raw,
            "ai_check": {
                **SETTINGS.raw["ai_check"],
                "confirm": True,
                "blocking_languages": ["de", "fr", "it"],
            },
        },
        prompts=SETTINGS.prompts,
    )
    for confirm, kept_expected in ((True, 1), (False, 0)):
        server = fake_server([], findings=[finding], confirm=confirm)
        client = ChatClient(checker.endpoint, transport=server)
        raw, kept, usage, missing = ev.production_check(src, rec, confirm_on, checker, client)
        assert missing == [] and usage.calls >= 3
        assert list(raw) == ["fr.summary.2"] and raw["fr.summary.2"][0]["words"] == "recevraient"
        assert len(kept.get("fr.summary.2", [])) == kept_expected
    assert not (rec.get("checks") or {}).get("ai")  # Original unverändert


# --- KI-Prüfung de seit 0.19.6 (Kandidat 2 übernommen) und Einstellung kandidat -------------

# Hash der Nachrichten der KI-Prüfung fr und it (System und Nutzer) zur Attrappe: Die Übernahme
# des Kandidaten in de (0.19.6) änderte fr und it nicht. Neu gerechnet mit Prompts 13 (0.20.3):
# check_translation.md mit Bundesstellen und Hinweis auf den heutigen Namen (K40, K41). Neu mit
# Prompts 14 (0.20.4): reason kurz, ohne Selbstkorrektur, Schreibweise einer Zahl kein Befund.
TRANSLATION_MESSAGES = {"fr": "85111e72df7e8482", "it": "252277dd45465fb8"}


def _with_proposal(src, proposal="Ablehnung"):
    import dataclasses

    fields = {la: dict(v) for la, v in src.fields.items()}
    fields["de"]["responseProposal"] = proposal
    return dataclasses.replace(src, fields=fields)


def test_check_de_has_field_labels_proposal_and_glossary(record):
    import hashlib

    from pipeline.texts.generate import check_messages

    src, rec = record
    system, user = check_messages(src, rec, SETTINGS)
    assert system == SETTINGS.prompts["check"]
    assert "Name, Kürzel und «Name (Kürzel)»" in system
    assert system.index('"reason"') < system.index('"verdict"')  # Beispiel im Auftrag
    assert "Zitat (Ausgangslage)" in user and "Zitat (initialSituation)" not in user
    assert "Antrag des Bundesrats (amtlich)" not in user  # ohne Antrag in den Rohdaten
    assert src.glossary and user.index("Begriffsliste") < user.index("Sätze:")

    with_proposal = _with_proposal(src)
    system, user = check_messages(with_proposal, rec, SETTINGS)
    assert user.startswith("Amtliche Angaben:\n")
    assert "\nAntrag des Bundesrats (amtlich): Ablehnung\n" in user
    assert user.index("Antrag des Bundesrats (amtlich)") < user.index("Begriffsliste")
    # Nachfrage: dieselbe Form, nur mit den gefragten Sätzen
    _, again = check_messages(with_proposal, rec, SETTINGS, only=["de.summary.1"])
    assert "Antrag des Bundesrats (amtlich): Ablehnung" in again and "Begriffsliste" in again
    assert again.count("\n[de.") == 1 and "Zitat (" in again

    # fr und it: wie vor 0.19.6, auch mit Antrag und mit einem Kandidaten
    for lang, expected in TRANSLATION_MESSAGES.items():
        for s in (src, with_proposal):
            messages = check_messages(s, rec, SETTINGS, lang=lang)
            text = json.dumps(messages, ensure_ascii=False)
            assert hashlib.sha256(text.encode()).hexdigest()[:16] == expected
            assert messages == check_messages(s, rec, SETTINGS, lang=lang, candidate="anders")


def test_check_schema_reason_first_in_german_only():
    from pipeline.texts.generate import check_schema

    def items(schema):
        return schema["properties"]["sentences"]["items"]

    de = items(check_schema(["de.teaser.1"]))
    assert list(de["properties"]) == de["required"] == ["id", "reason", "verdict", "words"]
    fr = items(check_schema(["fr.teaser.1"], kinds=True))
    assert list(fr["properties"]) == fr["required"] == ["id", "verdict", "kind", "words", "reason"]


def test_candidate_falls_back_to_production_without_file(record, tmp_path):
    from pipeline.texts.generate import check_messages

    src, rec = record
    assert "candidate" not in ev.load_prompts(SETTINGS)  # nur für die Einstellung kandidat
    folder = tmp_path / "messung"
    same = ev.load_prompts(SETTINGS, candidate=True, candidate_dir=folder)
    assert same["candidate"] == SETTINGS.prompts["check"]
    folder.mkdir()
    (folder / "check.md").write_text("Kandidat 3", encoding="utf-8")
    other = ev.load_prompts(SETTINGS, candidate=True, candidate_dir=folder)
    assert other["candidate"] == "Kandidat 3"
    # Der Kandidat ersetzt nur den Auftrag in de, die Nachricht bleibt die des Laufs
    system, user = check_messages(src, rec, SETTINGS, candidate=other["candidate"])
    assert (system, user) == ("Kandidat 3", check_messages(src, rec, SETTINGS)[1])


def test_restrict_keeps_base_language_first():
    only_de = ev.restrict(SETTINGS, ["de"])
    assert only_de.languages == ["de"] and only_de.base_language == "de"
    assert SETTINGS.languages == ["de", "fr", "it"]  # Original unverändert
    assert ev.restrict(SETTINGS, ["it", "de"]).languages == ["de", "it"]
    assert ev.restrict(SETTINGS, None) is SETTINGS
    with pytest.raises(SystemExit, match="Ausgangssprache"):
        ev.restrict(SETTINGS, ["fr"])
    with pytest.raises(SystemExit, match="Unbekannte"):
        ev.restrict(SETTINGS, ["de", "rm"])


def test_run_candidate_only_german_without_faults(record, tmp_path, monkeypatch):
    src, rec = record
    content = tmp_path / "content"
    store.write(rec, content)
    log: list = []

    def client_for(endpoint):
        return ChatClient(endpoint, transport=verify_server(log))

    monkeypatch.setattr(ev, "make_client", client_for)
    configs = ev.parse_configs(SETTINGS, "eng:qwen-27b,kandidat:qwen-27b")
    assert [c.mode for c in configs] == ["eng", "kandidat"]
    folder = tmp_path / "messung"
    production = ev.prompt_label(SETTINGS.prompts["check"])
    heads = (
        f"Kandidat wie im Lauf {production} (check.md)",  # ohne messung/check.md
        f"Kandidat {ev.prompt_label('Kandidat 3')} (config/prompts/messung/check.md)",
    )
    for head in heads:
        log.clear()
        out = tmp_path / "out"
        text = ev.run(
            SETTINGS,
            {src.id: src},
            "Test",
            content,
            configs,
            1.0,
            per_language=0,
            out_dir=out,
            prompts=ev.load_prompts(SETTINGS, candidate=True, candidate_dir=folder),
            languages=["de"],
        )
        assert f"0 eingebaute Fehler, Sprachen de, {head}" in text
        assert "| kandidat:qwen-27b |" in text and "| eng:qwen-27b |" in text
        assert json.loads((out / "fehler.json").read_text(encoding="utf-8")) == []
        assert len(log) == 2  # je ein Auftrag in de, keiner in fr und it
        assert all("Deutscher Satz:" not in u for u in log)
        assert all("Zitat (Ausgangslage)" in u for u in log)
        folder.mkdir(exist_ok=True)
        (folder / "check.md").write_text("Kandidat 3", encoding="utf-8")


def test_ai_check_de_reason_first_stores_findings_unchanged(record):
    """Lauf (generate.ai_check): de mit check.md und reason vor verdict, fr und it wie bisher;
    die Antwort wird nach Namen gelesen, gespeichert wird wie vor 0.19.6 (checks.ai.findings,
    detail ««Wörter»: Grund»). Ein Urteil ok mit Begründung ist kein Befund."""
    from pipeline.texts.generate import ai_check

    src, rec = record
    rec = json.loads(json.dumps(rec))
    checker = SETTINGS.model("qwen-27b")
    calls: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        system, user = (m["content"] for m in body["messages"][:2])
        calls.append((system, user, body.get("response_format")))
        out = []
        for sid, text in re.findall(r"^\[([\w.]+)\] (.*)$", user, flags=re.MULTILINE):
            if sid == "de.summary.2":
                word = text.split()[0]
                out.append(
                    {"id": sid, "reason": "Die Zitate sagen etwas anderes."}
                    | {"verdict": "contradiction", "words": word}
                )
            elif sid.startswith("de."):
                out.append({"id": sid, "reason": "passt zum Zitat", "verdict": "ok", "words": ""})
            else:
                out.append({"id": sid, "verdict": "ok", "kind": "none", "words": "", "reason": ""})
        content = json.dumps({"sentences": out}, ensure_ascii=False)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = ChatClient(checker.endpoint, transport=httpx.MockTransport(handler))
    ai_check(src, rec, SETTINGS, checker, client)
    assert len(calls) == 3  # de, fr, it, keine Nachfrage
    system, user, fmt = calls[0]
    assert system == SETTINGS.prompts["check"] and "Zitat (Ausgangslage)" in user
    schema = json.dumps(fmt)
    assert schema.index('"reason"') < schema.index('"verdict"')
    for system, user, fmt in calls[1:]:
        assert "Deutscher Satz:" in user and system != SETTINGS.prompts["check"]
        schema = json.dumps(fmt)
        assert schema.index('"verdict"') < schema.index('"kind"') < schema.index('"reason"')
    word = rec["texts"]["de"]["summary"][1]["text"].split()[0]
    assert rec["checks"]["ai"]["findings"] == [
        {
            "check": "ai_contradiction",
            "lang": "de",
            "text": "summary",
            "sentence": 2,
            "detail": f"«{word}»: Die Zitate sagen etwas anderes.",
        }
    ]
    assert rec["checks"]["ai"]["promptVersion"] == SETTINGS.prompt_version


def test_new_prompt_version_keeps_texts_and_ai_checks(record):
    """K30: Eine neue prompt_version schreibt keinen Bestand neu (regenerate.on_prompt_change
    false), und eine KI-Prüfung mit älterer Prompt-Version bleibt aktuell (kindHashes)."""
    from pipeline.texts.checks import ai_current, kind_hashes
    from pipeline.texts.generate import decide
    from pipeline.texts.settings import TEXT_KINDS

    src, rec = record
    assert not SETTINGS.regenerate_on_prompt_change and SETTINGS.prompt_version == "15"
    old = json.loads(json.dumps(rec))
    old["generated"]["promptVersion"] = "11"
    ai = {"promptVersion": "11", "kindHashes": kind_hashes(old, SETTINGS)}
    old.setdefault("checks", {})["ai"] = ai
    assert decide(old, src, SETTINGS.model("apertus-8b"), SETTINGS, force=False) == "skip"
    assert all(ai_current(old, k, SETTINGS) for k in TEXT_KINDS)
