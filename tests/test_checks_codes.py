"""Register der Befund-Kennungen (checks/codes.py) gegen den Prüfcode."""

import subprocess
import sys
from pathlib import Path

import pytest

from checks.__main__ import CONSOLE_INFOS
from checks.codes import CODES, MORE, problem
from checks.config import text_finding_codes
from checks.findings import SEVERITIES, Findings
from checks.text_files import RULES, WARNINGS
from tests.checks_codes_scan import scan

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def used() -> dict[str, set[str]]:
    result = scan(warnings=frozenset(WARNINGS))
    assert result.unresolved == [], "Aufruf ohne feste Kennung, checks_codes_scan.py nachziehen"
    return result.used


def test_register_matches_the_code(used):
    """Jede gemeldete Kennung ist registriert, mit genau ihren Schweregraden, keine unbenutzt."""
    found: dict[str, set[str]] = {}
    for code, severities in used.items():
        found.setdefault(code.removesuffix(MORE), set()).update(severities)
    assert {c: set(v.severities) for c, v in CODES.items()} == found


def test_entries_are_well_formed():
    order = {s: i for i, s in enumerate(SEVERITIES)}
    for code, entry in CODES.items():
        assert not code.endswith(MORE), code
        assert entry.severities, code
        assert list(entry.severities) == sorted(set(entry.severities), key=order.get), code
        assert entry.meaning.strip() == entry.meaning, code
        assert entry.meaning.endswith("."), code
        assert "ß" not in entry.meaning, code


def test_other_lists_name_registered_codes():
    """Textbefunde sperren nur als Fehler, die Konsole zeigt diese Hinweise."""
    assert [p for c in text_finding_codes() if (p := problem(c, "error"))] == []
    assert [p for c in CONSOLE_INFOS if (p := problem(c, "info"))] == []
    assert set(RULES) <= set(CODES)


def test_problem():
    assert problem("mismatch", "error") is None
    assert problem("mismatch_more", "error") is None
    assert "nicht in checks/codes.py" in problem("erfunden", "error")
    assert "warning nicht erlaubt" in problem("mismatch", "warning")


def test_unknown_code_never_stops_a_run(registered_codes):
    """Zur Laufzeit gilt nur der Schweregrad: kein Absturz, kein zusätzlicher Fehler."""
    findings = Findings()
    findings.guard("P4", "x", "Prüfung", findings.info, "P4", "erfunden", "x", "neu")
    assert [f.code for f in findings.items] == ["erfunden"]
    assert findings.ok
    assert registered_codes == ["erfunden: nicht in checks/codes.py"]
    registered_codes.clear()  # hier gewollt


@pytest.mark.parametrize(
    ("source", "code", "severities"),
    [
        ('def f(findings):\n    findings.error("P4", "neu", "x", "y")', "neu", {"error"}),
        ('def f(c):\n    c.f.warning("P4", "neu", "x", "y")', "neu", {"warning"}),
        (
            'def f(findings, s):\n    sev = "error" if s else "info"\n'
            '    findings.add("P4", sev, "neu", "x", "y")',
            "neu",
            {"error", "info"},
        ),
        (
            'def f(findings):\n    def err(code, where):\n'
            '        findings.error("P4", code, where, "y")\n    err("neu", "x")',
            "neu",
            {"error"},
        ),
        ('print("info    P1 neu: nichts")', "neu", {"info"}),
    ],
)  # fmt: skip
def test_scan_finds_codes(tmp_path, source, code, severities):
    (tmp_path / "neu.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert result.unresolved == []
    assert result.used == {code: severities}


@pytest.mark.parametrize(
    "source",
    [
        'def f(findings, x):\n    findings.error("P4", x + "_neu", "x", "y")',
        'def f(findings, x):\n    findings.add("P4", x, "neu", "x", "y")',
        'def f(findings, code):\n    findings.info("P4", code, "x", "y")',
        # Ein Zweig fest, der andere nicht
        'def f(findings, x):\n    c = "neu"\n    if x:\n        c = x + "_neu"\n'
        '    findings.error("P4", c, "x", "y")',
        'def f(findings, x):\n    code = "neu"\n    if x:\n        code = x + "_neu"\n'
        '    findings.error("P4", code, "x", "y")',
        'def f(findings, x):\n    c = "neu"\n    c += x\n    findings.error("P4", c, "x", "y")',
        'def f(findings, x):\n    for c in x:\n        findings.error("P4", c, "x", "y")',
        'def f(findings, c, x):\n    if x:\n        c = "neu"\n    findings.error("P4", c, "x", 1)',
        # Findings mit anderem Namen, auch neben einer Hilfsfunktion error(code, ...)
        'def f(report):\n    report.error("P4", "neu", "x", "y")',
        'def f(report):\n    report.info(check="REF", code="neu", where="x", message="y")',
        'def error(code, where):\n    pass\ndef f(report):\n    report.error("P1", "neu", "x", 1)',
        'def f(findings):\n    e = findings.error\n    e("P2", "neu", "x", "y")',
        # Direkt gebauter Befund
        'def f(items):\n    items.append(Finding("P4", "error", "neu", "x", "y"))',
        'def f(items, p, code):\n    items.append(findings.Finding(p, "error", code, "x", "y"))',
    ],
)
def test_scan_reports_what_it_cannot_read(tmp_path, source):
    (tmp_path / "neu.py").write_text(source, encoding="utf-8")
    assert len(scan(tmp_path).unresolved) == 1


def test_command_without_a_match_fails():
    run = subprocess.run(
        [sys.executable, "-m", "checks", "codes", "xyz"], cwd=ROOT, capture_output=True, text=True
    )
    assert run.returncode == 1
    assert run.stdout == ""
    assert run.stderr == "Keine Kennung mit dem Anfang xyz\n"


def test_command_lists_codes():
    run = subprocess.run(
        [sys.executable, "-m", "checks", "codes", "tag_", "vacancy"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    lines = run.stdout.splitlines()
    assert "vacancy (info): Weniger Einzelstimmen als Sitze (Vakanz)." in lines
    assert len(lines) == 1 + sum(c.startswith("tag_") for c in CODES)
