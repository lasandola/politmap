"""KI-Texte ohne Export gegen die Rohdaten prüfen (`python -m checks texts`, Massnahme M1).

Die Workflows «KI-Texte» und «Inhalte» schreiben content/businesses/<id>.yaml nach main. Bisher
sah checks/ eine Datei erst im nächsten Datenlauf, im Export: Ein Zitat, das nicht im amtlichen
Text steht, machte dann den Prüfbericht des ganzen Rats rot. Dieser Befehl wendet vorher
dieselben Prüfungen auf die Dateien an, ohne Export und ohne zweite Fassung der Regeln
(Funktionen aus texts.py und raw.py):

- Zitate (P1, check_fact wie check_quotes): Jeder Fakt, den ein Satz einer Textart nennt, ist
  ein Beleg im Export (docs/texte.md, Für den Export). Der Datenlauf prüft ihn in jedem
  Sessionsbericht gegen den Snapshot dieser Session, und jeder Sessionsbericht mit dem Geschäft
  führt seinen Text (auch ältere Sessionen im Legislatur-Release). Darum hier gegen jeden
  Snapshot unter --raw, der das Geschäft führt (businesses/<id>_<lang>.json). Führt keiner das
  Geschäft, erscheint der Text mit diesen Rohdaten in keinem Bericht: nur ein Hinweis.
- Voller Name (P4, nur Warnung seit config/texts.yaml 0.22.0, Entscheid vom 19.12.2026): in
  Satz, Zitat oder Aussage eines genannten Fakts (person_name, full_name_places) oder in einem
  Fakt, den kein Satz nennt, und in rejectedFacts (person_name_fact, ohne Textart), mit den
  Namen aller Einzelstimmen unter --raw. Ein Name darf stehen, wo er zur Sache gehört
  (docs/texte.md, Namen von Ratsmitgliedern); die Warnung ist ein Hinweis für die Redaktion,
  nie ein Fehler, ändert den Exit-Code nicht und steht nicht in --json (das hielte in den
  Workflows das Geschäft zurück). Ohne Einzelstimmen entfällt sie.
- Form (P4, wie check_texts): Textart ohne Sätze in einer Sprache (text_language_missing) oder
  leerer Satz (text_empty), nur für Textarten, die nach der Freigaberegel der Datei erscheinen
  (release_blocks); eine gesperrte Textart steht leer im Export.

Ausgegeben werden Code, Stelle und Meldung, nie ein Satz und nie ein Name; ein nicht gefundenes
Zitat nur, wenn es keinen vollen Namen enthält (ohne Einzelstimmen unter --raw nie).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .files import Unreadable, parse_yaml
from .findings import STRUCTURE_ERRORS, Finding, Findings, console_line
from .raw import member_names, snapshot_folders
from .texts import (
    CONTENT,
    KINDS,
    FullNames,
    _languages,
    _text_config,
    check_fact,
    facts_by_id,
    full_name_places,
    hand_released,
    payload_reader,
    release_blocks,
    source_fields,
)

# Code -> Regel aus docs/texte.md (Regelbasierte Prüfungen, config/texts.yaml checks.levels)
RULES = {
    "text_quote_not_found": "quote_not_found",
    "text_quote_field": "quote_not_found",
    "text_quote_no_source": "quote_not_found",
    "person_name": "person_name",
    "person_name_fact": "person_name",
    "text_language_missing": "missing_text",
    "text_empty": "missing_text",
    "text_file_unreadable": "file",
    "check_aborted": "file",
}
NAME_HIDDEN = "(nennt einen vollen Namen, nicht ausgegeben)"
QUOTE_HIDDEN = "(ohne Einzelstimmen unter --raw nicht ausgegeben)"
# Nur Hinweise (seit config/texts.yaml 0.22.0): Name eines Ratsmitglieds
WARNINGS = {"person_name", "person_name_fact"}


@dataclass
class TextFinding:
    """Ein Befund an einer Datei. kind None: das ganze Geschäft (Datei, Fakt ohne Textart)."""

    business: str  # Geschäftsnummer, sonst die ID als Text
    id: int | None
    kind: str | None
    lang: str | None
    check: str
    code: str
    where: str  # Stelle in der Datei, ohne Satztext und Namen
    message: str
    expected: object = None
    actual: object = None
    snapshots: list[str] = field(default_factory=list)

    @property
    def severity(self) -> str:
        """error oder warning (nur die Codes unter WARNINGS)."""
        return "warning" if self.code in WARNINGS else "error"

    @property
    def rule(self) -> str:
        return RULES.get(self.code, self.code)

    def record(self) -> dict:
        """Eintrag für --json: ohne Soll und Ist (Zitate bleiben im Log)."""
        out = {
            "business": self.business,
            "id": self.id,
            "kind": self.kind,
            "lang": self.lang,
            "code": self.code,
            "rule": self.rule,
            "check": self.check,
            "where": self.where,
            "message": self.message,
        }
        if self.snapshots:
            out["snapshots"] = self.snapshots
        return out

    def line(self) -> str:
        place = f"{self.business} {self.kind or '-'} {self.lang or '-'}: {self.where}"
        message = self.message
        if self.snapshots:
            message += f" (Snapshot {', '.join(self.snapshots)})"
        f = Finding(
            self.check, self.severity, self.code, place, message, self.expected, self.actual
        )
        return console_line(f, "in der Datei")


@dataclass
class Result:
    findings: list[TextFinding] = field(default_factory=list)
    files: int = 0
    unchecked: list[str] = field(default_factory=list)  # Geschäfte ohne Snapshot (Zitate)

    @property
    def errors(self) -> list[TextFinding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[TextFinding]:
        return [f for f in self.findings if f.severity == "warning"]

    @property
    def ok(self) -> bool:
        """Ohne Fehler; Warnungen (Namen) zählen nicht."""
        return not self.errors


def text_files(paths: list[Path] | None) -> list[Path]:
    """Dateien oder Ordner (darin *.yaml); ohne Angabe alle unter content/businesses/."""
    out: list[Path] = []
    for p in paths or [CONTENT]:
        out += sorted(p.glob("*.yaml")) if p.is_dir() else [p]
    return out


class RawIndex:
    """Snapshots unter den Rohdaten-Ordnern: welche ein Geschäft führen, und die vollen Namen
    aller Einzelstimmen (nur im Speicher)."""

    def __init__(self, roots: list[Path]) -> None:
        self.roots = roots
        self.folders = [f for root in roots for f in snapshot_folders(root)]
        self.by_business: dict[int, list[Path]] = {}
        for folder in self.folders:
            for f in (folder / "businesses").glob("*_*.json"):
                key = f.stem.rsplit("_", 1)[0]
                if key.isdigit():
                    found = self.by_business.setdefault(int(key), [])
                    if folder not in found:
                        found.append(folder)
        names: set[str] = set()
        for folder in self.folders:
            names |= member_names(folder)
        self.names = FullNames(names)
        self.has_names = bool(names)

    def label(self, folder: Path) -> str:
        """Snapshot relativ zu seinem Rohdaten-Ordner (z. B. sr/session_5216/<zeit>)."""
        for root in self.roots:
            if folder.is_relative_to(root):
                return str(folder.relative_to(root))
        return str(folder)


def _sentences(stored: dict, lang: str, kind: str) -> list:
    return ((stored.get("texts") or {}).get(lang) or {}).get(kind) or []


def _visible(stored: dict, cfg: dict) -> list[str]:
    """Textarten, die nach der Freigaberegel der Datei erscheinen (release_blocks).
    Ist der Teaser gesperrt, erscheint nichts vom Geschäft."""
    langs = _languages(cfg)
    released = hand_released(stored, langs)
    if release_blocks(stored, "teaser", released, cfg):
        return []
    withheld = [k for k in ("summary",) if release_blocks(stored, k, released, cfg)]
    if release_blocks(stored, "summaryEasy", released, cfg, withheld):
        withheld.append("summaryEasy")
    return [k for k in KINDS if k not in withheld]


def check_file(stored: dict, raw: RawIndex, cfg: dict, fields: dict[str, str]) -> list[TextFinding]:
    """Alle Prüfungen an einer Datei (Inhalt von content/businesses/<id>.yaml)."""
    bid = int(stored["id"])
    number = str(stored.get("number") or bid)
    out: list[TextFinding] = []
    langs = _languages(cfg)
    texts = stored.get("texts") or {}
    text_langs = [lang for lang in langs if lang in texts] + sorted(
        str(x) for x in texts if x not in langs
    )
    facts = facts_by_id(stored)

    def add(kind, lang, check, code, where, message, **kw) -> None:
        out.append(TextFinding(number, bid, kind, lang, check, code, where, message, **kw))

    # Zitate: pro Snapshot, der das Geschäft führt, wie check_quotes im Sessionsbericht
    for folder in raw.by_business.get(bid, []):
        payloads = payload_reader([folder])
        for lang in text_langs:
            for kind in KINDS:
                for i, s in enumerate(_sentences(stored, lang, kind)):
                    if not isinstance(s, dict):
                        continue
                    for fid in s.get("facts") or []:
                        for fact in facts.get(str(fid), []):
                            got = Findings()
                            where = f"texts.{lang}.{kind}[{i}].facts[{fid}]"
                            check_fact(fact, bid, payloads, fields, got, where)
                            for f in got.items:
                                actual = f.actual
                                if not raw.has_names:
                                    actual = QUOTE_HIDDEN
                                elif raw.names.found(actual):
                                    actual = NAME_HIDDEN
                                add(
                                    kind,
                                    lang,
                                    f.check,
                                    f.code,
                                    f.where,
                                    f.message,
                                    expected=f.expected or f"wörtlich in {fact.get('field')}",
                                    actual=actual,
                                    snapshots=[raw.label(folder)],
                                )

    # Volle Namen in Satz oder genanntem Fakt: nur Warnung (seit config/texts.yaml 0.22.0)
    cited: set[str] = set()
    for lang in text_langs:
        for kind in KINDS:
            for s in _sentences(stored, lang, kind):
                if isinstance(s, dict):
                    cited |= {str(x) for x in s.get("facts") or []}
            for place in full_name_places(stored, kind, lang, raw.names):
                add(
                    kind,
                    lang,
                    "P4",
                    "person_name",
                    f"texts.{lang}.{kind}{place}",
                    "Voller Name eines Ratsmitglieds in Satz oder Beleg (Hinweis: gehört er "
                    "zur Sache?)",
                    expected="Name nur, wo er zur Sache gehört",
                    actual=NAME_HIDDEN,
                )

    # Fakten ohne Satz und verworfene Fakten: nicht im Export, aber öffentlich auf main (Warnung)
    for key in ("facts", "rejectedFacts"):
        for f in stored.get(key) or []:
            if not isinstance(f, dict) or (key == "facts" and str(f.get("id")) in cited):
                continue
            if raw.names.found(f.get("quote")) or raw.names.found(f.get("statement")):
                lang = f.get("lang")
                add(
                    None,
                    lang if isinstance(lang, str) else None,
                    "P4",
                    "person_name_fact",
                    f"{key}[{f.get('id')}]",
                    "Voller Name eines Ratsmitglieds in Zitat oder Aussage eines Fakts ohne Satz "
                    "(Hinweis: gehört er zur Sache?)",
                    expected="Name nur, wo er zur Sache gehört",
                    actual=NAME_HIDDEN,
                )

    # Form der Textarten, die erscheinen (wie check_texts am Export)
    for kind in _visible(stored, cfg):
        missing = [lang for lang in langs if not _sentences(stored, lang, kind)]
        if missing:
            add(
                kind,
                None,
                "P4",
                "text_language_missing",
                f"texts.*.{kind}",
                "Textart fehlt in einer Sprache, erscheint aber nach der Freigaberegel",
                expected=list(langs),
                actual=missing,
            )
        for lang in langs:
            for i, s in enumerate(_sentences(stored, lang, kind)):
                text = s.get("text") if isinstance(s, dict) else None
                if not str(text or "").strip():
                    add(
                        kind,
                        lang,
                        "P4",
                        "text_empty",
                        f"texts.{lang}.{kind}[{i}]",
                        "Leerer Satz in einer Textart, die erscheint",
                        expected="Satz mit Text",
                        actual=text,
                    )
    return _merge(out)


def _merge(items: list[TextFinding]) -> list[TextFinding]:
    """Derselbe Befund aus mehreren Snapshots einmal, mit allen Snapshots."""
    out: dict[tuple, TextFinding] = {}
    for f in items:
        key = (f.kind, f.lang, f.code, f.where, f.message, repr(f.actual))
        if key in out:
            out[key].snapshots += [s for s in f.snapshots if s not in out[key].snapshots]
        else:
            out[key] = f
    return list(out.values())


def run_texts(
    files: list[Path] | None, raw_roots: list[Path], cfg: dict | None = None
) -> tuple[Result, RawIndex]:
    """Die Dateien gegen die Rohdaten prüfen (cfg: Inhalt von config/texts.yaml, für Tests).
    Unreadable, wenn eine benötigte Rohdatei nicht lesbar ist."""
    cfg = _text_config() if cfg is None else cfg
    fields = source_fields()
    raw = RawIndex(raw_roots)
    result = Result()
    for path in text_files(files):
        result.files += 1
        stem = path.stem
        try:
            stored = parse_yaml(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
            result.findings.append(
                TextFinding(
                    stem,
                    None,
                    None,
                    None,
                    "P4",
                    "text_file_unreadable",
                    str(path),
                    f"Datei nicht lesbar ({type(e).__name__})",
                )
            )
            continue
        if not isinstance(stored, dict) or not str(stored.get("id", "")).isdigit():
            result.findings.append(
                TextFinding(
                    stem,
                    None,
                    None,
                    None,
                    "P4",
                    "text_file_unreadable",
                    str(path),
                    "Kein Objekt mit numerischer id",
                    expected="{id, texts, facts, ...}",
                    actual=type(stored).__name__,
                )
            )
            continue
        bid = int(stored["id"])
        if bid not in raw.by_business:
            result.unchecked.append(str(stored.get("number") or bid))
        try:
            result.findings += check_file(stored, raw, cfg, fields)
        except Unreadable:
            raise  # Rohdaten kaputt: kein Befund am Text, sondern nicht prüfbar (Exit 2)
        except STRUCTURE_ERRORS as e:
            result.findings.append(
                TextFinding(
                    str(stored.get("number") or bid),
                    bid,
                    None,
                    None,
                    "P4",
                    "check_aborted",
                    str(path),
                    f"Prüfung abgebrochen ({type(e).__name__}): unerwartete Struktur",
                )
            )
    return result, raw


def write_json(result: Result, out: Path) -> None:
    """Nur Fehler: Jeder Eintrag hält in den Workflows das Geschäft zurück (deploy textbefunde),
    eine Warnung (Name eines Ratsmitglieds) darf das nie (seit config/texts.yaml 0.22.0)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    data = [f.record() for f in result.errors]
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
