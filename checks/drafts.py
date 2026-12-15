"""Entwürfe und Ratsbeschlüsse (`businesses[<id>].drafts`) gegen die Rohdaten (P1).

Grundlage ist allein docs/methode.md, Abschnitt «Entwürfe und Ratsbeschlüsse im Sessionsbericht»
(Regeln ab 0.15.0). Geprüft werden Sessionsberichte gegen die Geschäftsdateien ihres eigenen
Snapshots (`businesses/<id>_<lang>.json`). Für Legislatur und Sachbereich nennt die Methode
keinen Snapshot; sie werden hier nicht gegen Rohdaten geprüft.
"""

from __future__ import annotations

import json
from pathlib import Path

from .combined import _short
from .findings import Findings

LANGS = ("de", "fr", "it")
FIRST_COUNCIL = {"n": "NR", "s": "SR", "ns": "both"}
COUNCIL_KEYS = {"1311000": "NR", "1311001": "SR"}
LIMIT = 20


def _payload(path: Path) -> dict | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    payload = data.get("payload") if isinstance(data, dict) else None
    return payload if isinstance(payload, dict) else None


def _council_key(x: dict) -> str | None:
    c = x.get("council")
    key = c.get("key") if isinstance(c, dict) else None
    return None if key is None else str(key)


def _council_decisions(draft: dict) -> list[dict]:
    return [x for x in draft.get("decisions") or [] if x.get("type") == "COUNCIL"]


def _decision(x: dict) -> dict:
    d = x.get("decision")
    return d if isinstance(d, dict) else {}


def expected_drafts(raw: dict[str, dict | None]) -> list[dict]:
    """drafts eines Geschäfts aus den Rohdaten je Sprache (de, fr, it) nach methode.md."""
    de = (raw.get("de") or {}).get("drafts") or []
    other = {lang: (raw.get(lang) or {}).get("drafts") or [] for lang in ("fr", "it")}
    out = []
    for j, d in enumerate(de):
        number = d.get("number")
        titles = {"de": d.get("title")}
        for lang, items in other.items():
            same = j < len(items) and items[j].get("number") == number
            titles[lang] = items[j].get("title") if same else None
        # null, wenn alle drei fehlen oder leer sind ("" ist kein Titel), sonst unverändert
        title = titles if any(v not in (None, "") for v in titles.values()) else None
        first = d.get("firstCouncil")
        first_name = first.get("name") if isinstance(first, dict) else None
        decisions = []
        de_dec = _council_decisions(d)
        other_dec = {
            lang: _council_decisions(items[j])
            if j < len(items) and items[j].get("number") == number
            else []
            for lang, items in other.items()
        }
        for k, x in enumerate(de_dec):
            names = {"de": _decision(x).get("name")}
            for lang, items in other_dec.items():
                y = items[k] if k < len(items) else None
                same = (
                    y is not None
                    and y.get("date") == x.get("date")
                    and _council_key(y) == _council_key(x)
                    and _decision(y).get("key") == _decision(x).get("key")
                )
                names[lang] = _decision(y).get("name") if same else None
            decisions.append(
                {
                    "date": x.get("date"),
                    "council": COUNCIL_KEYS.get(_council_key(x) or ""),
                    "key": _decision(x).get("key"),
                    "name": names,
                }
            )
        decisions.sort(key=lambda x: str(x["date"]))  # stabil: Folge der Rohdaten bleibt
        out.append(
            {
                "number": number,
                "title": title,
                "firstCouncil": FIRST_COUNCIL.get(first_name)
                if isinstance(first_name, str)
                else None,
                "decisions": decisions,
            }
        )
    return out


def _diff(exp: object, act: object, path: str, out: list) -> None:
    if isinstance(exp, dict) and isinstance(act, dict):
        for k in exp:
            if k not in act:
                out.append((f"{path}.{k}", "fehlt im Export", _short(exp[k]), "fehlt"))
            else:
                _diff(exp[k], act[k], f"{path}.{k}", out)
        for k in act:
            if k not in exp:
                out.append((f"{path}.{k}", "Feld nicht in der Methode", "fehlt", _short(act[k])))
        if [k for k in exp if k in act] != [k for k in act if k in exp]:
            out.append((path, "Reihenfolge der Schlüssel", list(exp), list(act)))
        return
    if isinstance(exp, list) and isinstance(act, list):
        if len(exp) != len(act):
            out.append((path, "Anzahl Einträge", len(exp), len(act)))
            return
        for i, (e, a) in enumerate(zip(exp, act, strict=True)):
            _diff(e, a, f"{path}[{i}]", out)
        return
    if type(exp) is not type(act) or exp != act:
        out.append((path, "Wert weicht ab", _short(exp), _short(act)))


def check_drafts(rep: dict, snapshot: Path, findings: Findings, strict: bool) -> None:
    """drafts jedes Geschäfts eines Sessionsberichts gegen den eigenen Snapshot."""
    items: list = []
    missing: list = []
    for key, b in sorted((rep.get("businesses") or {}).items()):
        bid = int(b.get("id", key))
        where = f"businesses[{b.get('number') or bid}].drafts"
        if "drafts" not in b:
            missing.append(where)
            continue
        raw = {lang: _payload(snapshot / "businesses" / f"{bid}_{lang}.json") for lang in LANGS}
        if raw["de"] is None:
            findings.warning("P1", "drafts_raw_missing", f"{rep.get('id')}: {where}",
                             "Geschäft ohne deutsche Rohdatei im Snapshot, Entwürfe nicht "
                             "prüfbar", expected=f"businesses/{bid}_de.json",
                             actual="fehlt")  # fmt: skip
            continue
        _diff(expected_drafts(raw), b["drafts"], where, items)
    for where in missing:
        if strict:
            findings.error("P1", "missing_field", f"{rep.get('id')}: {where}",
                           "Feld fehlt im Export mit aktuellem Regelstand",
                           expected="vorhanden", actual="fehlt")  # fmt: skip
    for path, message, expected, actual in items[:LIMIT]:
        findings.error("P1", "drafts_mismatch", f"{rep.get('id')}: {path}", message,
                       expected="null" if expected is None else expected,
                       actual="null" if actual is None else actual)  # fmt: skip
    if len(items) > LIMIT:
        findings.error("P1", "drafts_mismatch", str(rep.get("id")),
                       f"{len(items) - LIMIT} weitere Abweichungen",
                       expected=0, actual=len(items))  # fmt: skip
