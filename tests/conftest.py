"""Gemeinsame Vorgaben für alle Tests.

KI-Texte: `BusinessTexts.load` liest ohne Angabe content/businesses und content/vorlagen, rund
2000 Dateien pro Aufruf. Tests mit erfundenen Geschäften brauchen davon nichts und bekommen
leere Ordner. Die echten Texte prüfen weiterhin tests/test_texts_content.py,
tests/test_vorlagen_content.py und tests/test_texts_check_files.py (sie bestimmen den Ordner
beim Import, vor dieser Umstellung) und
tests/test_export_texts.py::test_load_reads_every_committed_file.
"""

from datetime import date

import pytest

from checks import codes, findings
from pipeline.texts import generate, review, run, store, vorlagen
from tests.texts_fixtures import TODAY


@pytest.fixture(scope="session", autouse=True)
def empty_content(tmp_path_factory):
    """Session-weit, damit auch Fixtures mit scope="module" (gebaute Legislaturen) es sehen."""
    root = tmp_path_factory.mktemp("content")
    with pytest.MonkeyPatch.context() as mp:
        for module, name in ((store, "businesses"), (vorlagen, "vorlagen")):
            (root / name).mkdir()
            mp.setattr(module, "CONTENT", root / name)
        yield root


class _FixedDate(date):
    @classmethod
    def today(cls) -> date:
        return date.fromisoformat(TODAY)


@pytest.fixture
def fixed_today(monkeypatch):
    """date.today() der KI-Texte ist TODAY. Sonst scheitert ein Lauf über Mitternacht: Der Test
    erwartet den Tag, an dem er geladen wurde, die Datei trägt den Tag, an dem er lief."""
    for module in (generate, review, run):
        monkeypatch.setattr(module, "date", _FixedDate)


@pytest.fixture(autouse=True)
def registered_codes(monkeypatch):
    """Jeder Befund, den checks/ während eines Tests im selben Prozess erzeugt, hat eine Kennung
    und einen Schweregrad aus dem Register (checks/codes.py). Nicht erfasst: Befunde aus Fixtures
    mit scope="module" oder "session" (sie laufen vorher) und aus Unterprozessen. Zur Laufzeit gilt
    das bewusst nicht."""
    problems: list[str] = []
    check = findings.Finding.__post_init__

    def wrapped(self) -> None:
        check(self)
        if text := codes.problem(self.code, self.severity):
            problems.append(text)

    monkeypatch.setattr(findings.Finding, "__post_init__", wrapped)
    yield problems
    assert sorted(set(problems)) == []
