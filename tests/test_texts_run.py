"""Auswahl nach Session, Kostendeckel, `monitor texts run` und Blindvergleich mit Prüfer."""

import json

import httpx
import pytest

from pipeline.texts import compare, store
from pipeline.texts import run as runner
from pipeline.texts.budget import Budget
from pipeline.texts.llm import ChatClient
from pipeline.texts.settings import TextSettings, load_text_settings
from tests.test_texts_generate import TEXTS, fake_server
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()


def settings_with(change) -> TextSettings:
    raw = json.loads(json.dumps(SETTINGS.raw))
    change(raw)
    return TextSettings(raw=raw, prompts=SETTINGS.prompts)


@pytest.fixture
def api(monkeypatch):
    """Infomaniak ohne Netz: jeder Client bekommt den nachgebauten Server."""
    monkeypatch.setenv("INFOMANIAK_PRODUCT_ID", "4711")
    monkeypatch.setenv("INFOMANIAK_API_KEY", "geheim-test")
    log: list = []
    state = {"transport": None}

    def make(endpoint):
        return ChatClient(endpoint, transport=state["transport"] or fake_server(log), retry_wait=0)

    monkeypatch.setattr(runner, "make_client", make)
    monkeypatch.setattr(compare, "make_client", make)
    return state


@pytest.fixture
def raw(tmp_path):
    """Drei Snapshots: NR 5215 (Geschäft 1), NR 5216 (1, 2), SR 5216 (2, 3)."""
    root = tmp_path / "raw"
    folders = [
        write_snapshot(root, 20260001, "20260920T120000Z", council="nr", session=5215),
        write_snapshot(root, 20260001, "20261206T120000Z", council="nr", session=5216),
        write_snapshot(root, 20260002, "20261206T120000Z", council="nr", session=5216),
        write_snapshot(root, 20260002, "20261207T120000Z", council="sr", session=5216),
        write_snapshot(root, 20260003, "20261207T120000Z", council="sr", session=5216),
    ]
    return sorted(set(folders))


def test_select_by_session_takes_both_councils_once(raw):
    sel = runner.select(SETTINGS, raw, session=5216)
    assert sorted(sel.sources) == [20260001, 20260002, 20260003]
    assert "Session 5216" in sel.label
    # Quelle aus dem neusten Abruf, wie im Export über mehrere Sessionen
    assert sel.sources[20260002].snapshot.startswith("parl_ws/sr/session_5216")
    assert sorted(runner.select(SETTINGS, raw, session=5215).sources) == [20260001]
    assert sorted(runner.select(SETTINGS, raw, session=5216, limit=2).sources) == [
        20260001,
        20260002,
    ]
    with pytest.raises(SystemExit, match="Session 5201"):
        runner.select(SETTINGS, raw, session=5201)


def test_budget_counts_and_stops():
    gemma = SETTINGS.model("gemma-4-31b")
    budget = Budget(max_chf=0.001)
    assert not budget.exhausted()
    budget.add(gemma, {"calls": 4, "inputTokens": 4000, "outputTokens": 1000})
    assert budget.spent == pytest.approx(0.0012)
    assert budget.exhausted() and budget.reached
    assert not Budget(None).exhausted()


def test_budget_keeps_reserve_for_next_business():
    gemma = SETTINGS.model("gemma-4-31b")  # 1000 Tokens ein = 0.0002 CHF
    budget = Budget(max_chf=0.001, min_reserve_share=0.1)
    assert budget.reserve() == pytest.approx(0.0001)  # Mindestanteil, noch kein Geschäft
    for _ in range(3):
        start = budget.start()
        budget.add(gemma, {"calls": 1, "inputTokens": 1000})
        budget.finish(start)
    # Mittel der Geschäfte über dem Mindestanteil: 0.0006 + 0.0002 < 0.001
    assert budget.reserve() == pytest.approx(0.0002)
    assert not budget.exhausted()
    start = budget.start()
    budget.add(gemma, {"calls": 1, "inputTokens": 1000})
    budget.finish(start)
    # 0.0008 + 0.0002 erreicht den Deckel: kein weiteres Geschäft
    assert budget.exhausted()
    # Geschäfte ohne Kosten zählen nicht ins Mittel
    free = Budget(max_chf=1.0, min_reserve_share=0.05)
    free.finish(free.start())
    assert free.item_costs == [] and free.reserve() == pytest.approx(0.05)
    assert SETTINGS.new_budget().min_reserve_share == SETTINGS.min_reserve_share > 0


def test_budget_stops_generate_and_next_run_continues(api, raw, tmp_path):
    # Ein Geschäft kostet hier 4 × (100 + 50) Tokens = 0.00016 CHF mit gemma-4-31b. Nach zwei
    # Geschäften reicht der Deckel nicht für ein drittes (Reserve = Mittel 0.00016).
    settings = settings_with(lambda r: r["budget"].update(max_chf_per_run=0.0004))
    writer = settings.model("gemma-4-31b")
    sel = runner.select(settings, raw, session=5216)
    content = tmp_path / "content"
    budget = settings.new_budget()
    out = runner.generate_many(sel, settings, writer, budget, content=content, no_lms=True)
    assert out == {20260001: "generated", 20260002: "generated", 20260003: "budget"}
    assert budget.reached
    assert [p.stem for p in sorted(content.glob("*.yaml"))] == ["20260001", "20260002"]
    record = store.load(20260001, content)
    assert record["generated"]["usage"]["chf"] == pytest.approx(0.00016)

    again = runner.generate_many(
        sel, settings, writer, settings.new_budget(), content=content, no_lms=True
    )
    assert again == {20260001: "skipped", 20260002: "skipped", 20260003: "generated"}


def test_run_writes_summary_and_keeps_other_writers(api, raw, tmp_path):
    content = tmp_path / "content"
    sel = runner.select(SETTINGS, raw, session=5216)
    writer = SETTINGS.model("gemma-4-31b")
    checker = SETTINGS.model("mistral-small-4")
    # Bestehender Text eines anderen Modells (wie die Texte aus dem Chat): bleibt stehen
    runner.generate_many(
        runner.select(SETTINGS, raw, ids="20260003"),
        SETTINGS,
        SETTINGS.model("apertus-70b"),
        Budget(None),
        content=content,
        no_lms=True,
    )
    before = store.load(20260003, content)

    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert result.error is None
    assert result.generated == {
        20260001: "generated",
        20260002: "generated",
        20260003: "skipped",
    }
    assert result.checked == {
        20260001: "checked",
        20260002: "checked",
        20260003: "other_writer",
    }
    after = store.load(20260003, content)
    assert after["generated"] == before["generated"] and after["texts"] == before["texts"]
    checked = store.load(20260001, content)
    assert checked["checks"]["ai"]["model"]["key"] == "mistral-small-4"
    assert checked["checks"]["status"] == "ok"
    assert "chf" in checked["checks"]["ai"]["usage"]

    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Session 5216 (Nationalrat und Ständerat), 3 Geschäfte" in md
    assert "`gemma-4-31b`" in md and "`mistral-small-4`" in md
    assert "erzeugt 2" in md and "übersprungen (schon vorhanden) 1" in md
    assert "geprüft 2" in md
    assert "Status der Texte in der Auswahl: ok 2, warn 1" in md
    # gemma 2 × 4 × (100, 50) Tokens, mistral 2 × (100, 50): 0.00032 + 0.000115 CHF
    assert "CHF 0.0004 von" in md and "von höchstens CHF 10.0000" in md
    assert "Kostendeckel erreicht" not in md and "Abbruch" not in md
    assert "geheim-test" not in md


def test_run_with_fail_texts_is_no_error(api, raw, tmp_path):
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"][0]["text"] = "Die Änderung ist wichtig."
    api["transport"] = fake_server([], texts=texts)
    content = tmp_path / "content"
    sel = runner.select(SETTINGS, raw, ids="20260001")
    result = runner.run(
        SETTINGS,
        sel,
        SETTINGS.model("gemma-4-31b"),
        SETTINGS.model("mistral-small-4"),
        no_lms=True,
        content=content,
    )
    assert result.error is None
    assert store.load(20260001, content)["checks"]["status"] == "fail"
    assert "banned_term" in runner.summary_markdown(result, SETTINGS, content)


def test_run_reports_budget_and_technical_errors(api, raw, tmp_path):
    settings = settings_with(lambda r: r["budget"].update(max_chf_per_run=0.0001))
    sel = runner.select(settings, raw, session=5216)
    writer, checker = settings.model("gemma-4-31b"), settings.model("mistral-small-4")
    result = runner.run(settings, sel, writer, checker, no_lms=True, content=tmp_path / "a")
    assert result.error is None and result.budget.reached
    md = runner.summary_markdown(result, settings, tmp_path / "a")
    assert "**Kostendeckel erreicht.**" in md

    # Text des Servers und Produkt-ID nie in Fehler oder Zusammenfassung
    api["transport"] = httpx.MockTransport(
        lambda r: httpx.Response(401, json={"error": "token invalid for product 4711"})
    )
    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=tmp_path / "b")
    assert "HTTP 401" in result.error
    md = runner.summary_markdown(result, SETTINGS, tmp_path / "b")
    assert "Abbruch wegen eines technischen Fehlers" in md
    assert "4711" not in md and "token invalid" not in md and "4711" not in result.error

    # Andere Ausnahmen: nur die Art des Fehlers, Einzelheiten ins Log
    url = "https://api.infomaniak.com/2/ai/4711/openai/v1/chat/completions"
    message = runner.error_message(RuntimeError(f"kaputt bei {url}"), [writer.endpoint])
    assert message == "RuntimeError (Einzelheiten im Log des Laufs)"

    with pytest.raises(SystemExit, match="verschiedene"):
        runner.run(SETTINGS, sel, writer, settings.model("gemma-4-31b"), content=tmp_path / "c")


def test_cli_run_exit_codes(api, raw, tmp_path, monkeypatch):
    from pipeline.texts.__main__ import main

    monkeypatch.setattr(store, "CONTENT", tmp_path / "content")
    summary = tmp_path / "pr.md"
    args = ["run", "--session", "5216", "--summary", str(summary), "--no-lms"]
    snaps = [x for f in raw for x in ("--snapshot", str(f))]
    main([*args, *snaps])
    assert "## KI-Texte: Lauf" in summary.read_text(encoding="utf-8")

    api["transport"] = httpx.MockTransport(lambda r: httpx.Response(403))
    monkeypatch.setattr(store, "CONTENT", tmp_path / "other")
    with pytest.raises(SystemExit) as e:
        main([*args, *snaps])
    assert e.value.code not in (0, None)
    assert "Abbruch" in summary.read_text(encoding="utf-8")


def test_cli_compare_fails_without_any_text(api, raw, tmp_path, monkeypatch):
    """Lehnt der Server jeden Aufruf ab (z. B. Modellname unbekannt), endet compare rot."""
    from pipeline.texts.__main__ import main

    new_run_dir = compare.new_run_dir
    monkeypatch.setattr(compare, "new_run_dir", lambda: new_run_dir(tmp_path / "compare"))
    api["transport"] = httpx.MockTransport(
        lambda r: httpx.Response(422, json={"error": "The selected model is invalid."})
    )
    snaps = [x for f in raw for x in ("--snapshot", str(f))]
    args = ["compare", "--session", "5216", "--models", "gemma-4-31b,qwen-27b-api", "--no-lms"]
    with pytest.raises(SystemExit, match="Kein Modell lieferte einen Text"):
        main([*args, *snaps])


def test_compare_pairs_need_other_family():
    pairs = compare.pairs(SETTINGS, ["gemma-4-31b", "qwen-27b-api:apertus-70b"], "mistral-small-4")
    assert [p.name for p in pairs] == [
        "gemma-4-31b+mistral-small-4",
        "qwen-27b-api+apertus-70b",
    ]
    with pytest.raises(SystemExit, match="beide mistral"):
        compare.pairs(SETTINGS, ["mistral-small-4", "gemma-4-31b"], "mistral-small-4")
    assert [p.checker for p in compare.pairs(SETTINGS, ["gemma-4-31b"], None)] == [None]


def test_compare_with_api_models_checks_each_pair(api, raw, tmp_path, monkeypatch):
    monkeypatch.setattr("pipeline.texts.generate.shutil.which", lambda _: None)
    sel = runner.select(SETTINGS, raw, session=5216)
    pairs = compare.pairs(SETTINGS, ["gemma-4-31b", "qwen-27b-api:apertus-70b"], "mistral-small-4")
    budget = Budget(SETTINGS.max_chf_per_run)
    run_dir = compare.new_run_dir(tmp_path / "compare")
    candidates = compare.run_pairs(pairs, sel.sources, SETTINGS, None, budget, run_dir)
    assert sorted(candidates) == ["gemma-4-31b+mistral-small-4", "qwen-27b-api+apertus-70b"]
    for name, records in candidates.items():
        writer_key, checker_key = name.split("+")
        assert len(records) == 3
        for r in records.values():
            assert r["generated"]["writer"]["key"] == writer_key
            assert r["checks"]["ai"]["model"]["key"] == checker_key
            assert r["generated"]["writer"]["family"] != r["checks"]["ai"]["model"]["family"]
    compare.write_run(run_dir, sel.sources, candidates, SETTINGS.languages, 1)
    report = compare.summarize(run_dir, {"ratings": {}})
    assert "| gemma-4-31b+mistral-small-4 |" in report and "KI-Befunde" in report
    assert set(budget.per_model) == {
        "gemma-4-31b",
        "mistral-small-4",
        "qwen-27b-api",
        "apertus-70b",
    }


def _systems(log: list) -> list[str]:
    """Art jedes Aufrufs an den nachgebauten Server: facts, texts, correct, translate,
    confirm oder check."""
    kinds = []
    for body in log:
        system = body["messages"][0]["content"]
        if "Belegliste an" in system:
            kinds.append("facts")
        elif "drei kurze Texte" in system:
            kinds.append("texts")
        elif "korrigierst nur" in system:
            kinds.append("correct")
        elif "Du übersetzt" in system:
            kinds.append("translate")
        elif "zweite Meinung" in system:
            kinds.append("confirm")
        else:
            kinds.append("check")
    return kinds


def test_run_checks_each_business_before_the_next(api, raw, tmp_path):
    """Kostendeckel mitten im Lauf: Jeder geschriebene Text hat seine KI-Prüfung (R1)."""
    log: list = []
    api["transport"] = fake_server(log)
    # Schreiben 0.00016 + Prüfen 0.0000575 CHF pro Geschäft: Platz für eines, nicht für zwei
    settings = settings_with(lambda r: r["budget"].update(max_chf_per_run=0.0003))
    sel = runner.select(settings, raw, session=5216)
    writer, checker = settings.model("gemma-4-31b"), settings.model("mistral-small-4")
    content = tmp_path / "content"
    result = runner.run(settings, sel, writer, checker, no_lms=True, content=content)
    assert result.error is None and result.budget.reached
    assert result.generated == {20260001: "generated", 20260002: "budget", 20260003: "budget"}
    assert result.checked == {20260001: "checked", 20260002: "budget", 20260003: "budget"}
    # Reihenfolge: erst Schreiben und Prüfen des ersten Geschäfts, dann Schluss
    assert _systems(log) == ["facts", "texts", "translate", "translate", "check"]
    assert [p.stem for p in content.glob("*.yaml")] == ["20260001"]
    assert store.load(20260001, content)["checks"]["ai"]["model"]["key"] == "mistral-small-4"
    md = runner.summary_markdown(result, settings, content)
    assert "**Kostendeckel erreicht.** 2 Geschäfte offen" in md
    assert "Direkt veröffentlichbar (K18): 1 von 3" in md

    # Der nächste Lauf macht weiter, ohne das erste Geschäft neu zu schreiben oder zu prüfen
    log.clear()
    again = runner.run(settings, sel, writer, checker, no_lms=True, content=content)
    assert again.generated[20260001] == "skipped" and again.checked[20260001] == "current"
    assert again.generated[20260002] == "generated" and again.checked[20260002] == "checked"
    assert _systems(log) == ["facts", "texts", "translate", "translate", "check"]


def test_written_but_unchecked_texts_are_only_checked(api, raw, tmp_path):
    """Abbruch nach dem Schreiben: Der nächste Lauf prüft nur, ohne neu zu schreiben."""
    log: list = []
    api["transport"] = fake_server(log)
    sel = runner.select(SETTINGS, raw, session=5216)
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    one = runner.select(SETTINGS, raw, ids="20260002")
    runner.generate_many(one, SETTINGS, writer, Budget(None), content=content, no_lms=True)
    written = store.load(20260002, content)
    assert written["checks"]["ai"] is None
    log.clear()

    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert result.generated[20260002] == "skipped" and result.checked[20260002] == "checked"
    after = store.load(20260002, content)
    assert after["texts"] == written["texts"] and after["generated"] == written["generated"]
    assert after["checks"]["ai"]["model"]["key"] == "mistral-small-4"
    # Zwei Geschäfte geschrieben und geprüft, das dritte nur geprüft
    assert _systems(log).count("facts") == 2 and _systems(log).count("check") == 3


def test_failed_check_counts_towards_budget(api, raw, tmp_path):
    def handler(request):
        body = json.loads(request.content)
        res = fake_server([]).handler(request)
        if "Belegliste an" in body["messages"][0]["content"]:
            return res
        if "drei kurze Texte" in body["messages"][0]["content"]:
            return res
        if "Du übersetzt" in body["messages"][0]["content"]:
            return res
        data = res.json()
        data["choices"][0]["message"]["content"] = "kein JSON"
        return httpx.Response(200, json=data)

    api["transport"] = httpx.MockTransport(handler)
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=tmp_path / "c")
    assert result.checked == {20260001: "failed"}
    cost = result.budget.per_model["mistral-small-4"]
    # Beide Versuche der Prüfung: 2 × (100, 50) Tokens
    assert cost.calls == 2 and cost.chf == pytest.approx(2 * (100 * 0.2 + 50 * 0.75) / 1e6)
    pub = runner.publishable(sel, SETTINGS, tmp_path / "c")
    assert pub["withheld"][0]["reasons"] == ["ai_check_missing"]


def test_publishable_rule(api, raw, tmp_path):
    content = tmp_path / "content"
    sel = runner.select(SETTINGS, raw, session=5216)
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    pub = runner.publishable(sel, SETTINGS, content)
    assert [x["id"] for x in pub["publishable"]] == [20260001, 20260002, 20260003]
    assert pub["withheld"] == [] and pub["configVersion"] == SETTINGS.version
    assert pub["publishable"][0]["path"].endswith("20260001.yaml")

    src = sel.sources[20260001]
    base = store.load(20260001, content)
    assert runner.publish_reasons(base, src, SETTINGS) == []

    def reasons(change) -> list[str]:
        record = json.loads(json.dumps(base))
        change(record)
        return runner.publish_reasons(record, src, SETTINGS)

    def attribution(r):
        r["checks"]["rules"].append({"check": "missing_attribution", "level": "warn"})
        r["checks"]["status"] = "warn"

    def finding(r):
        r["checks"]["ai"]["findings"] = [{"check": "ai_unsupported", "lang": "de"}]
        r["checks"]["status"] = "fail"

    def edited(r):
        r["texts"]["de"]["teaser"][0]["text"] += " Geändert."

    assert reasons(attribution) == ["missing_attribution"]
    assert reasons(finding) == ["status_fail", "ai_findings"]
    assert "ai_check_outdated" in reasons(edited)
    assert reasons(lambda r: r["checks"].update(ai=None)) == ["ai_check_missing"]
    assert reasons(lambda r: r["review"].update(status="rejected")) == ["review_status"]
    assert reasons(lambda r: r["source"].update(hash="anders")) == ["source_changed"]
    assert reasons(lambda r: r.update(texts={})) == ["no_text"]
    assert runner.publish_reasons(None, src, SETTINGS) == ["no_text"]
    # Gemeldeter Status reicht nicht: auch gleiche Familie beim Prüfen hält zurück
    same = reasons(lambda r: r["checks"]["ai"]["model"].update(family="gemma"))
    assert same == ["ai_check_same_family"]


def test_cli_writes_publishable_list(api, raw, tmp_path, monkeypatch):
    from pipeline.texts.__main__ import main

    monkeypatch.setattr(store, "CONTENT", tmp_path / "content")
    out = tmp_path / "lauf" / "direkt.json"
    snaps = [x for f in raw for x in ("--snapshot", str(f))]
    main(["run", "--session", "5216", "--no-lms", "--publishable", str(out), *snaps])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert [x["id"] for x in data["publishable"]] == [20260001, 20260002, 20260003]
    assert set(data["publishable"][0]) == {"id", "number", "path"}
    assert data["rule"].startswith("K18")
