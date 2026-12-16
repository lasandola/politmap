"""Zeitdeckel pro Lauf (budget.max_minutes_per_run, `run --deadline`): Frist, Reserve aus
der Dauer der bisherigen Geschäfte, Meldung «Zeitdeckel erreicht» statt «Kostendeckel
erreicht». Die Zeit ist eine Attrappe, es gibt keine echten Wartezeiten."""

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from pipeline.texts import budget as budget_module
from pipeline.texts import run as runner
from pipeline.texts.budget import Budget
from tests.test_texts_run import SETTINGS, api, raw, settings_with  # noqa: F401


class Clock:
    """Uhr in Sekunden, die nur weiterläuft, wenn ein Test es sagt."""

    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_budget_without_deadline_has_no_time_cap():
    clock = Clock()
    budget = Budget(None, clock=clock)
    clock.now += 10**9
    assert not budget.exhausted() and budget.reason is None
    assert budget.remaining_seconds() is None
    assert SETTINGS.new_budget().deadline is None


def test_budget_deadline_keeps_mean_duration_as_reserve():
    clock = Clock()
    budget = Budget(None, deadline=clock.now + 1000, clock=clock)
    # Vor dem ersten Geschäft keine Reserve: Es beginnt, solange die Frist nicht vorbei ist
    assert budget.time_reserve() == 0.0 and not budget.exhausted()
    for seconds in (300, 100):
        start = budget.start()
        clock.now += seconds
        budget.finish(start)
    assert budget.item_seconds == [300, 100]
    assert budget.time_reserve() == pytest.approx(200)
    # jetzt + 400 s, Reserve 200 s: 600 < 1000, das nächste Geschäft beginnt
    assert not budget.exhausted()
    clock.now += 400  # jetzt 800 s, + 200 erreicht die Frist genau
    assert budget.exhausted() and budget.reached and budget.reason == "time"
    assert budget.stop_label == "Zeitdeckel"
    assert budget.remaining_seconds() == pytest.approx(200)
    # Einmal erreicht, bleibt der Lauf gestoppt, auch wenn die Uhr zurückginge
    clock.now -= 10_000
    assert budget.exhausted() and budget.reason == "time"


def test_budget_first_business_starts_until_deadline_passes():
    clock = Clock()
    budget = Budget(None, deadline=clock.now + 1, clock=clock)
    assert not budget.exhausted()
    clock.now += 1
    assert budget.exhausted() and budget.reason == "time"


def test_budget_cost_cap_wins_when_both_are_reached():
    gemma = SETTINGS.model("gemma-4-31b")
    clock = Clock()
    budget = Budget(max_chf=0.001, deadline=clock.now, clock=clock)
    budget.add(gemma, {"calls": 4, "inputTokens": 4000, "outputTokens": 1000})
    assert budget.exhausted() and budget.reason == "cost"
    assert budget.stop_label == "Kostendeckel"


def test_settings_read_minutes_and_pass_deadline():
    assert SETTINGS.max_minutes_per_run == 300
    assert SETTINGS.new_budget(deadline=123.0).deadline == 123.0
    none = settings_with(lambda r: r["budget"].pop("max_minutes_per_run"))
    assert none.max_minutes_per_run is None


def test_run_stops_at_deadline_and_says_so(api, raw, tmp_path, monkeypatch, capsys):  # noqa: F811
    """Das erste Geschäft dauert 100 s; danach reicht die Zeit nicht für ein zweites."""
    clock = Clock()

    def slow_finish(self, start, _orig=Budget.finish):
        clock.now += 100
        _orig(self, start)

    monkeypatch.setattr(Budget, "finish", slow_finish)
    monkeypatch.setattr(budget_module, "time", SimpleNamespace(time=clock))
    sel = runner.select(SETTINGS, raw, session=5216)
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    result = runner.run(
        SETTINGS, sel, writer, checker, no_lms=True, content=content, deadline=clock.now + 150
    )
    assert result.error is None and result.budget.reason == "time"
    assert result.generated == {20260001: "generated", 20260002: "budget", 20260003: "budget"}
    assert result.checked[20260001] == "checked"
    assert [p.stem for p in content.glob("*.yaml")] == ["20260001"]
    out = capsys.readouterr().out
    assert "Zeitdeckel erreicht (bis zur Frist 0.8 Min., Reserve 1.7 Min.): 2 offen" in out
    assert "Kostendeckel erreicht" not in out
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "**Zeitdeckel erreicht.** 2 Geschäfte offen." in md
    assert "offen (Zeitdeckel) 2" in md
    assert "Kostendeckel" not in md
    assert "- Zeitdeckel: Frist " in md and "Mittel 1.7 Min. aus 1 Geschäft(en)" in md

    # Der nächste Lauf ohne Frist macht mit den offenen Geschäften weiter
    again = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert again.generated[20260001] == "skipped"
    assert again.generated[20260002] == again.generated[20260003] == "generated"
    assert not again.budget.reached
    assert "Zeitdeckel" not in runner.summary_markdown(again, SETTINGS, content)


def test_cli_run_takes_deadline():
    import argparse

    from pipeline.texts import cli

    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["texts", "run", "--session", "5216", "--deadline", "1797000000"])
    assert args.deadline == 1797000000.0
    assert parser.parse_args(["texts", "run", "--session", "5216"]).deadline is None


def test_workflow_passes_deadline_to_every_run():
    texte = yaml.safe_load(Path(".github/workflows/texte.yml").read_text(encoding="utf-8"))
    job = texte["jobs"]["erzeugen"]
    steps = {s.get("name", ""): s for s in job["steps"]}
    script = steps["Texte schreiben und prüfen (Infomaniak)"]["run"]
    assert "max_minutes_per_run" in script
    # Frist einmal vor der Schleife, dann bei jedem Aufruf von run (Prüfsatz und Session)
    assert script.index("deadline=$(") < script.index("for session in")
    runs = [line for line in script.splitlines() if "args=(run " in line]
    assert len(runs) == 2
    assert script.count('args+=(--deadline "$deadline")') == len(runs)
    assert "grep -q 'Zeitdeckel erreicht'" in script
    # Abstand zum Zeitlimit des Jobs für das letzte Geschäft, Prüfungen, Patch und Upload
    assert job["timeout-minutes"] - SETTINGS.max_minutes_per_run >= 45


def test_max_minutes_must_be_positive():
    from pipeline.texts.settings import load_text_settings

    settings = load_text_settings()
    settings.raw.setdefault("budget", {})["max_minutes_per_run"] = 0
    with pytest.raises(SystemExit):
        _ = settings.max_minutes_per_run
