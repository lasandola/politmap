"""Textbefunde von checks in den Workflows (deploy/textbefunde.py, M1, M2)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from deploy import textbefunde as tb

ROOT = Path(__file__).resolve().parent.parent


def finding(bid=20264413, number="26.4413", kind="summary", lang="de", code="text_quote_not_found"):
    return {"business": number, "id": bid, "kind": kind, "lang": lang, "code": code,
            "message": "Zitat nicht im amtlichen Text: «geheimer Satz»"}  # fmt: skip


def test_new_findings_counts_per_key():
    old = [finding(), finding(lang="fr")]
    new = [finding(), finding(lang="fr"), finding(lang="fr"), finding(bid=1, number="26.1")]
    got = tb.new_findings(old, new)
    assert [(x["id"], x["lang"]) for x in got] == [(20264413, "fr"), (1, "de")]
    assert tb.held_ids(got) == [1, 20264413]
    assert tb.new_findings(new, old) == []


def test_lines_without_sentence_text_and_grouped():
    items = [finding(), finding(lang="it"), finding(kind=None, lang=None, code="person_name_fact")]
    out = tb.lines(items)
    assert out == [
        "- 26.4413 Geschäft: person_name_fact",
        "- 26.4413 summary (de, it): text_quote_not_found",
    ]
    assert "geheim" not in "\n".join(out)


def test_numbers_from_content(tmp_path):
    (tmp_path / "20264413.yaml").write_text("id: 20264413\nnumber: '26.4413'\n", "utf-8")
    assert tb.numbers_from_content([20264413, 5], tmp_path) == {20264413: "26.4413", 5: "5"}
    entries = tb.withheld_entries([{"business": 20264413, "kind": "summary", "lang": None,
                                    "code": "text_quote_not_found"}])  # fmt: skip
    assert tb.lines(entries, {20264413: "26.4413"}) == ["- 26.4413 summary: text_quote_not_found"]


def _cli(args, tmp_path):
    summary = tmp_path / "summary.md"
    env = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}
    result = subprocess.run([sys.executable, "-m", "deploy", "textbefunde", *args], cwd=ROOT,
                            env=env, capture_output=True, text=True)  # fmt: skip
    return result, summary.read_text("utf-8") if summary.exists() else ""


def test_cli_neu_holds_only_new_and_fails_for_drafts(tmp_path):
    before, after = tmp_path / "vorher.json", tmp_path / "nachher.json"
    before.write_text(json.dumps([finding()]), "utf-8")
    after.write_text(json.dumps([finding(), finding(bid=7, number="26.7")]), "utf-8")
    hold, md = tmp_path / "hold.txt", tmp_path / "md.md"
    args = ["neu", "--nachher", str(after), "--vorher", str(before), "--hold", str(hold),
            "--markdown", str(md)]  # fmt: skip
    result, summary = _cli(args, tmp_path)
    assert result.returncode == 0 and hold.read_text() == "7\n"
    assert "::warning" in result.stdout and "26.7" in result.stdout
    assert "schon auf main" in md.read_text() and "geheim" not in summary
    result, _ = _cli([*args, "--fail"], tmp_path)
    assert result.returncode == 1 and "::error" in result.stdout
    # Ohne Datei auf main (neue Geschäfte): alles neu
    result, _ = _cli(["neu", "--nachher", str(after), "--hold", str(hold)], tmp_path)
    assert hold.read_text() == "7\n20264413\n"


def test_cli_zurueckgehalten_writes_befund(tmp_path):
    liste, befunde = tmp_path / "liste.json", tmp_path / "befunde"
    liste.write_text(json.dumps([{"business": 9, "kind": "teaser", "lang": "de",
                                  "code": "text_quote_not_found"}]), "utf-8")  # fmt: skip
    args = ["zurueckgehalten", str(liste), "--content", str(tmp_path), "--scope",
            "texte-zurueckgehalten-nr", "--befund", str(befunde)]  # fmt: skip
    result, summary = _cli(args, tmp_path)
    assert result.returncode == 0 and "1 Texte von checks zurückgehalten" in summary
    data = json.loads((befunde / "texte-zurueckgehalten-nr.json").read_text())
    assert data["state"] == "fail" and data["details"] == ["- 9 teaser (de): text_quote_not_found"]
    liste.write_text("[]", "utf-8")
    _cli(args, tmp_path)
    assert json.loads((befunde / "texte-zurueckgehalten-nr.json").read_text())["state"] == "ok"
