"""Suchindex search-<lang>.json (P4), abgeleitet aus den Sessionsberichten des Ordners.

Grundlage ist allein docs/methode.md, Abschnitt «Beide Räte zusammen», Unterabschnitt
«Suchindex». Die Prüfung rechnet jede Datei aus den Sessionsberichten `<rat>-<sessionId>.json`
desselben Ordners ein zweites Mal aus und vergleicht Wert für Wert (Typen streng), dazu die
Reihenfolge der Schlüssel, das Format ohne Einrückung und die Summe der Anzahlen gegen
`totals.<rat>.votes` der Schale des Geschäfts. Sind Dateien beider Räte da, müssen es genau die
drei Sprachen de, fr, it sein.
"""

from __future__ import annotations

import json
from pathlib import Path

from .combined import SHARD_DIR, SHARDS, SKIP, Derived, Rep, _inputs, _Out, _short, diff
from .config import council_slugs
from .export_schema import json_type
from .findings import Findings

LANGS = ("de", "fr", "it")  # Sprachen der Oberfläche, fest in docs/methode.md
COLUMNS = ["id", "number", "title", "type", "topicFields", "votes", "last"]


def _lang(value: object, lang: str) -> object:
    """Wert einer Sprache aus {de, fr, it}; null, wenn die Sprache oder das Objekt fehlt."""
    return value.get(lang) if isinstance(value, dict) else None


def _versions(reps: list[Rep]) -> list[object]:
    seen: list[object] = []
    for r in reps:
        v = (r.doc.get("topicFields") or {}).get("version")
        if v not in seen:
            seen.append(v)
    return seen


def _row(bid: int, reps: list[Rep], lang: str, ranks: dict[str, int]) -> dict:
    """Eine Zeile als Objekt nach columns (für Pfade in den Befunden)."""
    youngest = max(reps, key=lambda r: r.youngest_key)
    entry = youngest.entry(bid)
    stations = sorted(reps, key=lambda r: (r.session, ranks[r.council]))
    votes = {r.id: len(r.by_business[bid]) for r in stations}
    row = {"id": bid}
    if entry is None:  # combine bricht ab (Vollständigkeit): kein Wert festgelegt
        row.update(number=SKIP, title=SKIP, type=SKIP, topicFields=SKIP)
    else:
        kind = entry.get("type")
        row.update(
            number=entry.get("number"),
            title=_lang(entry.get("title"), lang),
            type=_lang(kind.get("label"), lang) if isinstance(kind, dict) else None,
            topicFields=list(entry.get("topicFields") or []),
        )
    row["votes"] = votes
    row["last"] = max(r.session for r in reps)
    return row


def expected_search(lang: str, reps: list[Rep], councils: list[str]) -> dict:
    """search-<lang>.json nach methode.md. businesses als Liste von Objekten nach columns."""
    ranks = {c: i for i, c in enumerate(councils)}
    source, sessions = {}, {}
    for c in councils:
        mine = [r for r in reps if r.council == c]
        if not mine:
            continue
        # jüngster Bericht des Rats: grösstes downloadedAt, bei Gleichstand höhere Session-ID
        y = max(mine, key=lambda r: (r.downloaded, r.session))
        src = y.doc.get("source") or {}
        source[c] = {k: src.get(k) for k in ("name", "downloadedAt", "rulesVersion")}
        sessions[c] = sorted(r.session for r in mine)
    versions = _versions(reps)
    topic_fields = []
    if reps:
        y = max(reps, key=lambda r: r.youngest_key)
        topic_fields = [
            {"id": f.get("id"), "label": _lang(f.get("label"), lang)} for f in y.fields()
        ]
    by_business: dict[int, list[Rep]] = {}
    for r in reps:
        for bid in r.by_business:
            by_business.setdefault(bid, []).append(r)
    return {
        "id": f"search-{lang}",
        "kind": "search",
        "lang": lang,
        "source": source,
        "sessions": sessions,
        "topicFieldsVersion": (versions[0] if versions else None) if len(versions) <= 1 else SKIP,
        "topicFields": topic_fields,
        "columns": list(COLUMNS),
        "businesses": [_row(b, by_business[b], lang, ranks) for b in sorted(by_business)],
    }


def compact(doc: object) -> str:
    """Format nach methode.md: ohne Einrückung, Trennzeichen , und :, Umlaute unverändert."""
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"))


def expected_search_files(folder: Path, by_path: dict[Path, dict]) -> dict[str, dict]:
    """Die drei Dateien des Suchindex, Zeilen als Listen (für Tests; SKIP, wo offen)."""
    reps = _inputs(folder, by_path, _Out(Findings(), str(folder)))
    out = {}
    for lang in LANGS:
        doc = expected_search(lang, reps, council_slugs())
        doc["businesses"] = [[row[c] for c in COLUMNS] for row in doc["businesses"]]
        out[f"search-{lang}.json"] = doc
    return out


# Vergleich --------------------------------------------------------------------------------


def _order(exp: object, act: object, path: str, out: list) -> None:
    """Reihenfolge der Schlüssel in jedem Objekt wie in der Methode (nur gemeinsame)."""
    if exp is SKIP:
        return
    if isinstance(exp, dict) and isinstance(act, dict):
        e = [k for k in exp if k in act]
        a = [k for k in act if k in exp]
        if e != a:
            out.append((path or "(Datei)", "Reihenfolge der Schlüssel", _short(e), _short(a)))
        for k in e:
            _order(exp[k], act[k], f"{path}.{k}" if path else k, out)
    elif isinstance(exp, list) and isinstance(act, list) and len(exp) == len(act):
        for i, (x, y) in enumerate(zip(exp, act, strict=True)):
            _order(x, y, f"{path}[{i}]", out)


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _shard_votes(derived: Derived, bid: int) -> int | None:
    """Summe von totals.<rat>.votes des Geschäfts in seiner Schale (None, wenn nicht lesbar)."""
    _, doc = derived.shards.get(f"{bid % SHARDS}.json", (None, None))
    entry = ((doc or {}).get("businesses") or {}).get(str(bid)) if isinstance(doc, dict) else None
    totals = entry.get("totals") if isinstance(entry, dict) else None
    if not isinstance(totals, dict):
        return None
    values = [t.get("votes") if isinstance(t, dict) else None for t in totals.values()]
    return sum(values) if all(_is_id(v) for v in values) else None


def _check_rows(exp: dict, act: object, derived: Derived, out: _Out) -> None:
    if not isinstance(act, list):
        out.error("search_rows", "businesses", "Keine Liste", "array", json_type(act))
        return
    expected = {row["id"]: row for row in exp["businesses"]}
    ids: list[int] = []
    rows: dict[int, list] = {}
    for i, row in enumerate(act):
        if not isinstance(row, list) or not row or not _is_id(row[0]):
            out.error("search_rows", f"businesses[{i}]", "Zeile ohne Geschäfts-ID an erster Stelle",
                      expected="[businessId, …]", actual=_short(row))  # fmt: skip
            continue
        bid = row[0]
        if bid in rows:
            out.error("search_rows", f"businesses[{i}]", "Geschäft doppelt im Suchindex",
                      expected=1, actual=sum(isinstance(r, list) and r[:1] == [bid]
                                             for r in act))  # fmt: skip
            continue
        ids.append(bid)
        rows[bid] = row
    missing = sorted(set(expected) - set(rows))
    extra = sorted(set(rows) - set(expected))
    if missing:
        out.error("search_rows", "businesses",
                  f"{len(missing)} Geschäfte mit Abstimmung fehlen im Suchindex",
                  expected=_short(missing[:10]), actual="fehlt")  # fmt: skip
    if extra:
        out.error("search_rows", "businesses",
                  f"{len(extra)} Geschäfte ohne Abstimmung in einem Sessionsbericht des Ordners",
                  expected="kein Eintrag", actual=_short(extra[:10]))  # fmt: skip
    if ids != sorted(ids):
        i = next(i for i, (a, b) in enumerate(zip(ids, sorted(ids), strict=True)) if a != b)
        out.error("search_rows", "businesses", "Zeilen nicht nach businessId aufsteigend",
                  expected=sorted(ids)[i], actual=ids[i])  # fmt: skip
    items: list = []
    order: list = []
    for bid in ids:
        row = rows[bid]
        path = f"businesses[{bid}]"
        if bid in expected:
            if len(row) != len(COLUMNS):
                items.append((path, "Anzahl Spalten (columns)", len(COLUMNS), len(row)))
            else:
                named = dict(zip(COLUMNS, row, strict=True))
                diff(expected[bid], named, path, items, set())
                _order(expected[bid]["votes"], named["votes"], f"{path}.votes", order)
        votes = row[COLUMNS.index("votes")] if len(row) > COLUMNS.index("votes") else None
        if isinstance(votes, dict) and all(_is_id(v) for v in votes.values()):
            total = _shard_votes(derived, bid)
            if total is not None and sum(votes.values()) != total:
                out.error("search_totals", f"{path}.votes",
                          f"Summe der Anzahlen ungleich totals.<rat>.votes in "
                          f"{SHARD_DIR}/{bid % SHARDS}.json",
                          expected=total, actual=sum(votes.values()))  # fmt: skip
    out.diffs("search_mismatch", items)
    out.diffs("search_order", order)


def _check_file(lang: str, entry: tuple, exp: dict, derived: Derived, findings: Findings) -> None:
    path, doc, text = entry
    out = _Out(findings, path.name)
    if not isinstance(doc, dict):
        out.error("search_mismatch", "", "Datei ist kein Objekt", "object", json_type(doc))
        out.close()
        return
    head_exp = {k: v for k, v in exp.items() if k != "businesses"}
    head_act = {k: v for k, v in doc.items() if k != "businesses"}
    items: list = []
    diff(head_exp, head_act, "", items, set())
    out.diffs("search_mismatch", items)
    order: list = []
    _order(exp, doc, "", order)
    out.diffs("search_order", order)
    if "businesses" in doc:
        _check_rows(exp, doc["businesses"], derived, out)
    want = compact(doc)
    if text != want:
        pairs = enumerate(zip(text, want, strict=False))
        i = next((i for i, (a, b) in pairs if a != b), min(len(text), len(want)))
        out.error("search_format", f"Zeichen {i}",
                  "Format weicht ab (ohne Einrückung, Trennzeichen , und :, Umlaute unverändert, "
                  "ohne Zeilenumbruch am Ende)",
                  expected=want[max(0, i - 20) : i + 20],
                  actual=text[max(0, i - 20) : i + 20])  # fmt: skip
    out.close()


def check_search(derived: Derived, reps: list[Rep], findings: Findings) -> list[str]:
    """Suchindex eines Ordners prüfen. Gibt die geprüften Dateien zurück."""
    if derived.empty:
        return []
    folder = derived.folder
    for lang in LANGS:
        if lang not in derived.search and not derived.unreadable_file(f"search-{lang}.json"):
            findings.error("P4", "search_missing", f"{folder}/search-{lang}.json",
                           "Suchindex fehlt (combine schreibt immer de, fr und it)",
                           expected=[f"search-{x}.json" for x in LANGS],
                           actual=sorted(f"search-{x}.json" for x in derived.search))  # fmt: skip
    for lang, (path, _, _) in sorted(derived.search.items()):
        if lang not in LANGS:
            findings.error("P4", "search_orphan", str(path),
                           "Suchindex in einer Sprache ausserhalb der Oberfläche",
                           expected=list(LANGS), actual=lang)  # fmt: skip
    versions = _versions(reps)
    if len(versions) > 1:
        findings.error("P4", "combined_input", f"{folder}: topicFields.version",
                       "Berichte nennen verschiedene Versionen der Themenfelder "
                       "(combine bricht ab)",
                       expected="eine Version", actual=_short(versions))  # fmt: skip
    councils = council_slugs()
    checked = []
    for lang in LANGS:
        if lang in derived.search:
            exp = expected_search(lang, reps, councils)
            _check_file(lang, derived.search[lang], exp, derived, findings)
            checked.append(derived.search[lang][0].name)
    return checked
