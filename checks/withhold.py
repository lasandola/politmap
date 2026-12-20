"""Textbefunde und von checks zurückgehaltene KI-Texte (Entscheid E1 vom 17.12.2026).

Grundlage: docs/texte.md, Abschnitt «Zurückgehalten von checks», docs/methode.md «KI-Texte,
die checks zurückhält», und config/checks.yaml text_findings. Ein Befund in einem einzigen
KI-Text sperrt nur diesen Text, ein Fehler in den Zahlen bleibt eine harte Sperre.

- Textbefund: ein Fehler, dessen Code unter text_findings steht und den checks einem Geschäft
  (ID) und einer Textart zuordnet (Finding.target). Jeder andere Fehler ist hart, auch einer
  dieser Codes ohne Ziel.
- `checks verify --text-findings <datei>` schreibt die Textbefunde als JSON-Liste genau im
  Eingabeformat von `--withhold-texts` der Pipeline. Exit 3 (ONLY_TEXTS_EXIT) heisst: Der Lauf
  ist rot, und jeder Fehler ist ein Textbefund; dann lohnt der zweite Export mit dieser Liste.
- `checks verify --withhold-texts <datei>` (zweiter Lauf): Keine Textart der Liste darf im
  Export Sätze haben, beim Teaser hat das Geschäft kein texts. Umgekehrt muss jeder Vermerk
  withheldByChecks bzw. textsWithheldByChecks durch die Liste gedeckt sein (Geschäft als ID,
  Textart, Codes zusammengefasst). Ohne Liste ist ein Vermerk ohne Befund kein Fehler.
- Kurzbeschriebe zu Vorlagen (config/checks.yaml 1.3.0): Ziel mit kind "vorlagen", Eintrag
  {business, kind: "vorlagen", code} ohne lang. Im zweiten Lauf hat ein genanntes Geschäft kein
  vorlagen, und jeder Vermerk vorlagenWithheldByChecks ist durch die Liste gedeckt (Codes der
  Einträge zum Geschäft, alphabetisch ohne Wiederholung). Die Schalen businesses/<k>.json
  übernehmen den Eintrag des jüngsten Berichts (combined.py, Feld für Feld).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .findings import Finding, Findings, TextTarget
from .texts import FINDING_CODE, KINDS, LANGS, business_id
from .vorlagen import TARGET_KIND as VORLAGEN
from .vorlagen import WITHHELD_FIELD as VORLAGEN_FIELD

# Exit-Code von checks verify --text-findings: rot, aber nur Textbefunde (1 bleibt: hart rot)
ONLY_TEXTS_EXIT = 3
# Schlüssel eines Eintrags der Liste (docs/texte.md, Eingabe von --withhold-texts)
ENTRY_REQUIRED = ("business", "kind", "code")
ENTRY_OPTIONAL = ("lang",)
# Ziele eines Textbefunds: die Textarten der KI-Texte und die Kurzbeschriebe zu Vorlagen
TARGET_KINDS = (*KINDS, VORLAGEN)


@dataclass(frozen=True)
class TextFindings:
    """Textbefunde eines Laufs: items im Format von --withhold-texts, only_texts wahr, wenn der
    Lauf Fehler hat und jeder davon ein Textbefund ist, hard = Anzahl der übrigen Fehler."""

    items: list[dict]
    only_texts: bool
    hard: int

    @property
    def businesses(self) -> int:
        return len({x["business"] for x in self.items})


def _valid_target(t: object) -> bool:
    return (
        isinstance(t, TextTarget)
        and isinstance(t.business, int)
        and not isinstance(t.business, bool)
        and t.business > 0
        and t.kind in TARGET_KINDS
        and (t.lang is None or t.lang in LANGS)
        and (t.kind != VORLAGEN or t.lang is None)
    )


def is_text_finding(f: Finding, codes: frozenset[str] | set[str]) -> bool:
    """Fehler mit Code aus text_findings und eindeutigem Ziel (Geschäft als ID, Textart)."""
    return (
        f.severity == "error"
        and f.code in codes
        and bool(FINDING_CODE.fullmatch(f.code))
        and _valid_target(f.target)
    )


def _order(item: dict) -> tuple:
    lang = item.get("lang")
    return (
        item["business"],
        TARGET_KINDS.index(item["kind"]),
        -1 if lang is None else LANGS.index(lang),
        item["code"],
    )


def collect_text_findings(findings: Findings, codes: frozenset[str] | set[str]) -> TextFindings:
    """Einträge {business, kind, lang, code} je Textbefund, ohne Wiederholung (derselbe Text
    steht in mehreren Berichten), geordnet nach Geschäft, Textart, Sprache und Code. Bei den
    Kurzbeschrieben (kind vorlagen) ohne lang, wie im Vertrag mit der Pipeline."""
    items: dict[tuple, dict] = {}
    hard = 0
    errors = findings.errors()
    for f in errors:
        if not is_text_finding(f, codes):
            hard += 1
            continue
        t = f.target
        item = {"business": t.business, "kind": t.kind, "lang": t.lang, "code": f.code}
        if t.kind == VORLAGEN:
            del item["lang"]
        items[(t.business, t.kind, t.lang, f.code)] = item
    ordered = sorted(items.values(), key=_order)
    return TextFindings(ordered, bool(errors) and hard == 0, hard)


def write_text_findings(result: TextFindings, path: Path) -> None:
    """Die Liste für --withhold-texts (UTF-8, JSON-Liste, leer ohne Textbefund)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result.items, ensure_ascii=False, indent=1) + "\n", "utf-8")


def text_findings_line(result: TextFindings, errors: int) -> str:
    """Eine Zeile fürs Log: wie viele Textbefunde, ob nur Texte betroffen sind."""
    if not errors:
        return "Textbefunde: keine (bestanden)"
    verdict = (
        f"nur Textbefunde, zweiter Export mit --withhold-texts möglich (Exit {ONLY_TEXTS_EXIT})"
        if result.only_texts
        else f"{result.hard} Fehler ausserhalb der Texte, harte Sperre (Exit 1)"
    )
    return f"Textbefunde: {len(result.items)} Einträge in {result.businesses} Geschäften; {verdict}"


def read_withhold_list(path: Path) -> tuple[list[dict], list[str]]:
    """Liste für --withhold-texts lesen, Form wie in docs/texte.md (Eingabe): JSON-Liste von
    Objekten mit genau business (ganze Zahl > 0), kind (Textart oder vorlagen), code
    (FINDING_CODE) und freiwillig lang (de, fr, it oder null; bei vorlagen nur null).
    Ergebnis: gültige Einträge (vorlagen ohne lang) und Befunde zur Form."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        return [], [f"nicht lesbar ({type(e).__name__})"]
    if not isinstance(data, list):
        return [], [f"keine Liste, sondern {type(data).__name__}"]
    items, problems = [], []
    for i, x in enumerate(data):
        if not isinstance(x, dict):
            problems.append(f"[{i}] kein Objekt")
            continue
        keys = set(x)
        missing = [k for k in ENTRY_REQUIRED if k not in keys]
        unknown = sorted(keys - set(ENTRY_REQUIRED) - set(ENTRY_OPTIONAL))
        business, kind, code = x.get("business"), x.get("kind"), x.get("code")
        lang = x.get("lang")
        bad = []
        if missing:
            bad.append(f"fehlt {', '.join(missing)}")
        if unknown:
            bad.append(f"unbekannt {', '.join(unknown)}")
        if "business" in keys and not (
            isinstance(business, int) and not isinstance(business, bool) and business > 0
        ):
            bad.append("business keine ganze Zahl > 0")
        if "kind" in keys and kind not in TARGET_KINDS:
            bad.append("kind keine Textart und nicht vorlagen")
        if lang is not None and lang not in LANGS:
            bad.append("lang nicht de, fr, it oder null")
        elif lang is not None and kind == VORLAGEN:
            bad.append("lang bei vorlagen nur null")
        if "code" in keys and not (isinstance(code, str) and FINDING_CODE.fullmatch(code)):
            bad.append("code ungültig")
        if bad:
            problems.append(f"[{i}] {'; '.join(bad)}")
        elif kind == VORLAGEN:
            items.append({"business": business, "kind": kind, "code": code})
        else:
            items.append({"business": business, "kind": kind, "lang": lang, "code": code})
    return items, problems


def check_withheld_list(
    reports: dict[str, dict], items: list[dict], findings: Findings, label: str
) -> None:
    """Zweiter Lauf: Keine Textart der Liste hat in einem Bericht Sätze (docs/texte.md,
    Nachrechnung), beim Teaser hat das Geschäft kein texts. Ein Geschäft, das kein Bericht
    führt, oder eine Textart, die die Pipeline schon selbst sperrte, ist kein Befund."""
    wanted: dict[int, set[str]] = {}
    for x in items:
        wanted.setdefault(x["business"], set()).add(x["kind"])
    for rid, rep in sorted(reports.items()):
        for bid, kinds in sorted(wanted.items()):
            b = (rep.get("businesses") or {}).get(str(bid))
            if not isinstance(b, dict):
                continue
            where = f"{rid}: businesses[{b.get('number') or bid}]"
            if VORLAGEN in kinds and "vorlagen" in b:
                value = b.get("vorlagen")
                drafts = value.get("drafts") if isinstance(value, dict) else None
                findings.error(
                    "P4",
                    "vorlagen_withheld_listed",
                    f"{where}.vorlagen",
                    f"Kurzbeschriebe stehen in der Liste {label}, das Geschäft hat trotzdem "
                    "vorlagen",
                    expected="kein vorlagen",
                    actual=f"{len(drafts) if isinstance(drafts, list) else 0} Vorlagen",
                )
            t = b.get("texts")
            if "teaser" in kinds:
                if "texts" in b:
                    findings.error(
                        "P4",
                        "text_withheld_listed",
                        f"{where}.texts",
                        f"Teaser steht in der Liste {label}, das Geschäft hat trotzdem texts",
                        expected="kein texts",
                        actual=[k for k in KINDS if isinstance(t, dict) and _filled(t, k)]
                        or "texts ohne Sätze",
                    )
                continue
            if not isinstance(t, dict):
                continue
            for kind in KINDS:
                filled = _filled(t, kind) if kind in kinds else []
                if filled:
                    findings.error(
                        "P4",
                        "text_withheld_listed",
                        f"{where}.texts.{kind}",
                        f"Textart steht in der Liste {label}, hat im Export trotzdem Sätze",
                        expected=[],
                        actual=filled,
                    )


def _filled(t: dict, kind: str) -> list[str]:
    per_lang = t.get(kind)
    return [lang for lang in LANGS if isinstance(per_lang, dict) and per_lang.get(lang)]


def _vermerke(b: dict) -> list[tuple[str, dict]]:
    """Vermerke eines Geschäfts: (Feld, Objekt Textart -> Codes) für textsWithheldByChecks und
    texts.checks.withheldByChecks. Die Form prüft texts.py (text_withheld_by_checks)."""
    out = []
    value = b.get("textsWithheldByChecks")
    if isinstance(value, dict):
        out.append(("textsWithheldByChecks", value))
    t = b.get("texts")
    checks = t.get("checks") if isinstance(t, dict) else None
    value = checks.get("withheldByChecks") if isinstance(checks, dict) else None
    if isinstance(value, dict):
        out.append(("texts.checks.withheldByChecks", value))
    return out


def check_withheld_covered(
    reports: dict[str, dict], items: list[dict], findings: Findings, label: str
) -> None:
    """Zweiter Lauf: Jeder Vermerk ist durch die Liste gedeckt (docs/texte.md, Zurückgehalten
    von checks, Regel). Die Pipeline vermerkt nur Textarten aus C(B), einer Teilmenge von W(B),
    der Textarten der Liste zum Geschäft B, mit den Codes der Liste zu B und dieser Textart,
    alphabetisch ohne Wiederholung. Die einfache Sprache, die Schritt 8 wegen der
    zurückgehaltenen Zusammenfassung sperrt, steht nur unter checks.withheld, nie im Vermerk.
    Was die Liste nennt, aber nicht vermerkt ist (schon von der Pipeline gesperrt oder im
    Bericht nicht geführt), ist kein Befund."""
    listed: dict[tuple[int, str], set[str]] = {}
    for x in items:
        listed.setdefault((x["business"], x["kind"]), set()).add(x["code"])
    for rid, rep in sorted(reports.items()):
        for key, b in sorted((rep.get("businesses") or {}).items()):
            if not isinstance(b, dict):
                continue
            bid = business_id(key, b)
            if VORLAGEN_FIELD in b:
                where = f"{rid}: businesses[{b.get('number') or key}].{VORLAGEN_FIELD}"
                _check_vorlagen_covered(bid, b[VORLAGEN_FIELD], listed, findings, where, label)
            for field, value in _vermerke(b):
                where = f"{rid}: businesses[{b.get('number') or key}].{field}"
                for kind in (k for k in KINDS if k in value):
                    codes = value[kind]
                    _check_covered(bid, kind, codes, listed, findings, f"{where}.{kind}", label)


def _check_covered(
    bid: int | None,
    kind: str,
    codes: object,
    listed: dict[tuple[int, str], set[str]],
    findings: Findings,
    where: str,
    label: str,
) -> None:
    if bid is None:
        findings.error(
            "P4",
            "text_withheld_unlisted",
            where,
            f"Vermerk an einem Geschäft ohne eindeutige ID, durch die Liste {label} nicht gedeckt",
            expected="Schlüssel unter businesses als ID (ganze Zahl > 0, gleich id)",
            actual=where,
        )
        return
    wanted = listed.get((bid, kind))
    if wanted is None:
        hint = (
            "; die einfache Sprache, die Regel 8 wegen der zurückgehaltenen Zusammenfassung "
            "sperrt, steht nur unter checks.withheld"
            if kind == "summaryEasy" and (bid, "summary") in listed
            else ""
        )
        findings.error(
            "P4",
            "text_withheld_unlisted",
            where,
            f"Von checks zurückgehalten vermerkt, aber kein Eintrag in der Liste {label}{hint}",
            expected=f"Eintrag business {bid}, kind {kind}",
            actual=codes,
        )
        return
    expected = sorted(wanted)
    # Folge und Wiederholung prüft schon die Form (text_withheld_by_checks), hier nur die Menge
    given = sorted({c for c in codes if isinstance(c, str)}) if isinstance(codes, list) else None
    if given is not None and given != expected:
        findings.error(
            "P4",
            "text_withheld_unlisted",
            where,
            f"Codes des Vermerks weichen von den Einträgen der Liste {label} ab "
            "(zusammengefasst, alphabetisch, ohne Wiederholung)",
            expected=expected,
            actual=codes,
        )


def _check_vorlagen_covered(
    bid: int | None,
    codes: object,
    listed: dict[tuple[int, str], set[str]],
    findings: Findings,
    where: str,
    label: str,
) -> None:
    """Vermerk vorlagenWithheldByChecks: Eintrag der Liste zum Geschäft mit kind vorlagen,
    dieselben Codes (Menge; Folge und Wiederholung prüft vorlagen.py)."""
    wanted = listed.get((bid, VORLAGEN)) if bid is not None else None
    if wanted is None:
        findings.error(
            "P4",
            "vorlagen_withheld_unlisted",
            where,
            f"Kurzbeschriebe von checks zurückgehalten vermerkt, aber kein Eintrag in der Liste "
            f"{label}",
            expected=f"Eintrag business {bid}, kind {VORLAGEN}"
            if bid is not None
            else "Schlüssel unter businesses als ID (ganze Zahl > 0, gleich id)",
            actual=codes,
        )
        return
    expected = sorted(wanted)
    given = sorted({c for c in codes if isinstance(c, str)}) if isinstance(codes, list) else None
    if given != expected:
        findings.error(
            "P4",
            "vorlagen_withheld_unlisted",
            where,
            f"Codes des Vermerks weichen von den Einträgen der Liste {label} ab "
            "(zusammengefasst, alphabetisch, ohne Wiederholung)",
            expected=expected,
            actual=codes,
        )
