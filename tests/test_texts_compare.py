import json

from pipeline.texts import compare, store
from pipeline.texts.settings import load_text_settings
from pipeline.texts.source import BusinessSource

SETTINGS = load_text_settings()


def src(i, brg=True):
    return BusinessSource(
        id=i,
        number=f"26.{i:03d}",
        type_key="GESCHAEFTDESBUNDESRA" if brg else "MOTION",
        snapshot="x",
        downloaded_at="2026-12-06",
        title={"de": f"Titel <{i}>"},
        fields={"de": {"title": f"Titel {i}", "initialSituation": "Text & mehr"}},
    )


def rec(i, text):
    return {
        "id": i,
        "texts": {
            lang: {
                k: [{"text": text, "facts": ["f1"]}] for k in ("teaser", "summary", "summaryEasy")
            }
            for lang in ("de", "fr", "it")
        },
        "checks": {"status": "ok"},
        "generated": {"usage": {"outputTokens": 10, "seconds": 2}},
    }


def test_sample_keeps_mix_and_is_reproducible():
    sources = {i: src(i, brg=i < 30) for i in range(40)}
    a = compare.sample_ids(sources, 20, 2026)
    assert a == compare.sample_ids(sources, 20, 2026)
    assert len(a) == 20
    assert sum(1 for i in a if i < 30) == 15
    assert compare.sample_ids({1: src(1)}, 20, 1) == [1]


def test_blind_page_hides_models_and_key_resolves(tmp_path):
    sources = {1: src(1), 2: src(2)}
    candidates = {
        "model-a": {1: rec(1, "Text von A"), 2: rec(2, "Text von A")},
        "model-b": {1: rec(1, "Text von B"), 2: rec(2, "Text von B")},
    }
    run_dir = tmp_path / "20261206T120000Z"
    for model, records in candidates.items():
        for r in records.values():
            store.write({**r, "number": "x"}, run_dir / "candidates" / model)
    page_path, key_path = compare.write_run(run_dir, sources, candidates, SETTINGS.languages, 7)
    page = page_path.read_text(encoding="utf-8")
    assert "model-a" not in page and "model-b" not in page
    assert "Titel &lt;1&gt;" in page  # Inhalte escapen
    key = json.loads(key_path.read_text(encoding="utf-8"))
    assert sorted(key["1"].values()) == ["model-a", "model-b"]

    letter_a = next(k for k, v in key["1"].items() if v == "model-a")
    ratings = {
        "ratings": {
            "1": {"variants": {letter_a: {"korrekt": "5", "neutral": "4"}}, "best": letter_a}
        }
    }
    report = compare.summarize(run_dir, ratings)
    row = next(line for line in report.splitlines() if line.startswith("| model-a"))
    assert "| 5.00 | 4.00 |" in row
    assert "| 1 | 0/2 |" in row
