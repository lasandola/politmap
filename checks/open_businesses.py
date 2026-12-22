"""Neuere Fassungen offener Geschäfte: `<rat>-leg<n>-open.json` (P1, P4).

Grundlage ist allein docs/methode.md, Abschnitt «Stand heute je Vorlage und Vorstoss», Absatz
«Jüngste Fassung eines Geschäfts» (Regeln ab 0.18.0). Die Datei ist kein Bericht. Geprüft werden
Name, Form und innere Stimmigkeit gegen die Sessionsberichte des Ordners, mit Rohdaten zudem
Auswahl und Inhalt gegen `<rat>/businesses_leg<n>/<Zeitstempel>/businesses/<id>_<lang>.json`.
combined.py nimmt daraus die Fassung für `status`, `drafts`, `stand` und `standAsOf`.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import council_slugs
from .files import JsonFiles, Unreadable, read_bytes, read_json
from .findings import Findings

LANGS = ("de", "fr", "it")
KEYS = ["id", "kind", "council", "legislature", "source", "businesses"]
SOURCE_KEYS = ["name", "downloadedAt", "snapshot"]
ENTRY_KEYS = ["downloadedAt", "status", "drafts"]
RAW_FILE = re.compile(r"^(?P<id>\d+)_(de|fr|it)\.json$")
LIMIT = 20


def open_file_pattern() -> re.Pattern:
    names = "|".join(re.escape(c) for c in council_slugs())
    return re.compile(rf"^(?P<council>{names})-leg(?P<leg>\d+)-open\.json$")


def is_open(path: Path) -> bool:
    return bool(open_file_pattern().match(path.name))


@dataclass
class OpenFile:
    path: Path
    doc: object
    text: str
    council: str  # klein, aus dem Dateinamen
    leg: int
    rank: int  # NR vor SR
    entries: dict[int, dict] = field(init=False)  # Einträge, die als Fassung gelten können

    def __post_init__(self) -> None:
        self.entries = self._entries()

    def problems(self) -> list[tuple[str, object, object]]:
        """Kopf passt nicht zum Namen: combine bricht ab."""
        if not isinstance(self.doc, dict):
            return [("(Datei)", "object", type(self.doc).__name__)]
        want = {
            "id": self.path.stem,
            "kind": "openBusinesses",
            "council": self.council.upper(),
            "legislature": self.leg,
        }
        return [
            (k, v, self.doc.get(k))
            for k, v in want.items()
            if self.doc.get(k) != v or isinstance(self.doc.get(k), bool)
        ]

    def _entries(self) -> dict[int, dict]:
        """Einträge mit lesbarem Abruf; leer, wenn der Kopf nicht zum Dateinamen passt."""
        items = {} if self.problems() else self.doc.get("businesses")
        return {
            int(k): e
            for k, e in (items if isinstance(items, dict) else {}).items()
            if str(k).isdigit() and isinstance(e, dict) and time(e.get("downloadedAt"))
        }


def load_open(folder: Path, loader: JsonFiles | None = None) -> list[OpenFile]:
    loader = loader or JsonFiles()
    pattern, slugs = open_file_pattern(), council_slugs()
    out = []
    for f in sorted(folder.glob("*-open.json")):
        if (m := pattern.match(f.name)) and (got := loader.read(f)):
            doc, text = got
            rank = slugs.index(m["council"])
            out.append(OpenFile(f, doc, text, m["council"], int(m["leg"]), rank))
    return out


def time(value: object) -> datetime | None:
    """Zeitpunkt mit Zeitzone, None, wenn nicht lesbar."""
    try:
        t = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return t if t is not None and t.tzinfo is not None else None


def newer_version(bid: int, after: datetime, opens: list[OpenFile]) -> dict | None:
    """Fassung mit dem spätesten Zeitpunkt nach `after`, bei Gleichstand NR vor SR."""
    found = [(time(e["downloadedAt"]), -o.rank, e) for o in opens
             if (e := o.entries.get(bid)) is not None]  # fmt: skip
    found = [x for x in found if x[0] > after]
    return max(found, key=lambda x: x[:2])[2] if found else None


# Rohdaten ---------------------------------------------------------------------------------


def _groups(root: Path, council: str, leg: int) -> list[Path]:
    """Ordner businesses_leg<n> des Rats: Pipeline-Ablage (auch mit data/raw als Wurzel) oder
    entpacktes Release-Archiv."""
    name = f"businesses_leg{leg}"
    places = [root / council / name, root / "parl_ws" / council / name]
    if root.name == council:
        places.append(root / name)
    return [p for p in places if p.is_dir()]


def find_open_snapshot(root: Path, council: str, leg: int, snapshot: str) -> Path | None:
    return next((p / snapshot for p in _groups(root, council, leg) if (p / snapshot).is_dir()),
                None)  # fmt: skip


def newest_snapshot(root: Path, council: str, leg: int) -> str | None:
    """Neuster Ordner, Name als Zeitpunkt; Namen mit Punkt am Anfang zählen nie."""
    names = {p.name: time(p.name) for g in _groups(root, council, leg) for p in g.iterdir()
             if p.is_dir() and not p.name.startswith(".")}  # fmt: skip
    return max((n for n, t in names.items() if t), key=lambda n: names[n], default=None)


def _raw(path: Path) -> dict | None:
    """Rohdatei mit payload, None, wenn sie fehlt oder sich nicht lesen lässt. Kein harter Befund:
    Nach docs/methode.md fehlt ein solches Geschäft im Export (Hinweis open_unreadable)."""
    try:
        data = read_json(path)
    except Unreadable:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("payload"), dict) else None


def _status(payloads: dict[str, dict]) -> dict | None:
    names = {}
    for lang in LANGS:
        current = payloads[lang].get("currentStatus")
        names[lang] = (current.get("name") if isinstance(current, dict) else None) or None
    if not any(names.values()):
        return None
    return {lang: names[lang] or names["de"] for lang in LANGS}


def expected_entries(
    folder: Path, youngest: dict[int, datetime]
) -> tuple[dict[int, dict], list[int]]:
    """businesses der Datei aus dem Rohdaten-Ordner und die Geschäfte, deren drei Dateien sich
    nicht alle lesen lassen (sie fehlen im Export); youngest: Geschäft -> Abruf des jüngsten
    Sessionsberichts dieses Rats und dieser Legislatur, der es in businesses führt."""
    from .drafts import expected_drafts  # drafts.py braucht combined.py, das dieses Modul lädt

    out: dict[int, dict] = {}
    unreadable = []
    names = (RAW_FILE.match(f.name) for f in (folder / "businesses").glob("*.json"))
    for bid in sorted({int(m["id"]) for m in names if m} & set(youngest)):
        raw = {x: _raw(folder / "businesses" / f"{bid}_{x}.json") for x in LANGS}
        if not all(raw.values()):
            unreadable.append(bid)
            continue
        at = raw["de"].get("downloaded_at")
        if (t := time(at)) is None or t <= youngest[bid]:
            continue
        payloads = {x: raw[x]["payload"] for x in LANGS}
        entry = {"downloadedAt": at}
        if (status := _status(payloads)) is not None:
            entry["status"] = status
        entry["drafts"] = expected_drafts(payloads)
        out[bid] = entry
    return out, unreadable


# Prüfung ----------------------------------------------------------------------------------


class _Report:
    def __init__(self, findings: Findings, label: str) -> None:
        self.f, self.label, self.count = findings, label, {}

    def error(self, code: str, where: str, message: str, expected, actual, check="P4") -> None:
        n = self.count[code] = self.count.get(code, 0) + 1
        if n <= LIMIT:
            self.f.error(check, code, f"{self.label}: {where}", message,
                         expected="null" if expected is None else expected,
                         actual="null" if actual is None else actual)  # fmt: skip

    def close(self) -> None:
        for code, n in sorted(self.count.items()):
            if n > LIMIT:
                self.f.error("P4", code, self.label, f"{n - LIMIT} weitere Abweichungen",
                             expected=0, actual=n)  # fmt: skip


def youngest_reports(reps: list, council: str, leg: int) -> dict[int, datetime]:
    """Geschäft -> spätester Abruf unter den Sessionsberichten, die es in businesses führen."""
    out: dict[int, datetime] = {}
    for r in reps:
        if r.council != council or r.doc.get("legislature") != leg:
            continue
        for key in r.doc.get("businesses") or {}:
            out[int(key)] = max(out.get(int(key), r.downloaded), r.downloaded)
    return out


def _key_order(value: dict, want: list[str], where: str, out: _Report) -> None:
    keys = [k for k in value if k in want]
    if keys != (exp := [k for k in want if k in value]):
        out.error("open_order", where, "Reihenfolge der Schlüssel", exp, keys)


def check_open(
    opens: list[OpenFile],
    reps: list,
    legislatures: list[str],
    raw_root: Path | None,
    findings: Findings,
) -> dict[str, str]:
    """Alle `<rat>-leg<n>-open.json` eines Ordners. reps: Sessionsberichte (combined.Rep),
    legislatures: Kennungen der Legislaturberichte mit aktuellem Regelstand (zu jedem gehört
    eine Datei). Gibt die Prüfsummen der gelesenen Rohdateien zurück."""
    digests: dict[str, str] = {}
    present = {f"{o.council}-leg{o.leg}" for o in opens}
    for rid in sorted(set(legislatures) - present):
        findings.error("P4", "open_missing", f"{rid}-open.json",
                       "Legislaturbericht mit aktuellem Regelstand ohne Datei der neueren "
                       "Fassungen offener Geschäfte", expected="vorhanden, auch leer",
                       actual="fehlt")  # fmt: skip
    for o in opens:
        out = _Report(findings, o.path.name)
        for where, exp, act in (problems := o.problems()):
            out.error("open_input", where, "passt nicht zum Dateinamen (combine bricht ab)",
                      exp, act)  # fmt: skip
        if not problems:
            youngest = youngest_reports(reps, o.council, o.leg)
            _check_inner(o, youngest, out)
            if raw_root is not None:
                digests |= _check_raw(o, youngest, raw_root, out)
        out.close()
    return digests


def _check_inner(o: OpenFile, youngest: dict[int, datetime], out: _Report) -> None:
    doc = o.doc
    source, items = doc.get("source"), doc.get("businesses")
    if not isinstance(source, dict) or not isinstance(items, dict):
        out.error("open_mismatch", "source, businesses", "Kein Objekt", "object", "anderer Typ")
        return
    _key_order(doc, KEYS, "(Datei)", out)
    _key_order(source, SOURCE_KEYS, "source", out)
    if o.text != json.dumps(doc, ensure_ascii=False, indent=1):
        # Eingabe von combine wie ein Bericht: Der Leerraum ändert keine Angabe, nur Warnung
        out.f.warning("P4", "open_format", out.label, "Format weicht ab",
                      expected="Einrückung ein Leerzeichen, Umlaute unverändert, ohne "
                      "Zeilenumbruch am Ende", actual="anderes Format")  # fmt: skip
    if [k for k in items if not re.fullmatch(r"[1-9][0-9]*", k)]:
        out.error("open_mismatch", "businesses", "Schlüssel ist keine Geschäfts-ID", "Ziffern",
                  [k for k in items if not k.isdigit()][:5])  # fmt: skip
        return
    ids = [int(k) for k in items]
    if ids != sorted(ids):
        out.error("open_order", "businesses", "Schlüssel nicht aufsteigend", sorted(ids)[:5],
                  ids[:5])  # fmt: skip
    times = []
    for key, e in items.items():
        where = f"businesses.{key}"
        if not isinstance(e, dict) or (at := time(e.get("downloadedAt"))) is None:
            out.error("open_mismatch", f"{where}.downloadedAt", "Abruf nicht lesbar",
                      "Zeitpunkt mit Zeitzone", "nicht lesbar")  # fmt: skip
            continue
        times.append((at, e["downloadedAt"]))
        _key_order(e, ENTRY_KEYS, where, out)
        if "status" in e and list(e["status"]) != list(LANGS):
            out.error("open_mismatch", f"{where}.status", "Sprachen", list(LANGS),
                      list(e["status"]))  # fmt: skip
        report = youngest.get(int(key))
        if report is None:
            out.error("open_mismatch", where, "Geschäft in keinem Sessionsbericht des Rats und "
                      "der Legislatur", "kein Eintrag", key)  # fmt: skip
        elif at <= report:
            out.error("open_mismatch", f"{where}.downloadedAt",
                      "Nicht jünger als der jüngste Sessionsbericht mit dem Geschäft",
                      f"nach {report.isoformat()}", e["downloadedAt"])  # fmt: skip
        for i, d in enumerate(e.get("drafts") or []):
            dates = [str(x.get("date")) for x in d.get("decisions") or []]
            if dates != sorted(dates):
                out.error("open_mismatch", f"{where}.drafts[{i}].decisions",
                          "Beschlüsse nicht nach Datum", sorted(dates), dates)  # fmt: skip
    latest = max(times)[0] if times else None
    if time(source.get("downloadedAt")) != latest or (
        latest is None and source.get("downloadedAt") is not None
    ):
        out.error("open_mismatch", "source.downloadedAt", "Nicht der späteste Abruf der "
                  "aufgeführten Geschäfte", max(times)[1] if times else None,
                  source.get("downloadedAt"))  # fmt: skip
    if items and source.get("snapshot") is None:
        out.error("open_mismatch", "source.snapshot", "Geschäfte ohne Rohdaten-Ordner",
                  "Name des Ordners", None)  # fmt: skip


def _check_raw(o: OpenFile, youngest: dict, root: Path, out: _Report) -> dict[str, str]:
    from .drafts import _diff

    snapshot = o.doc["source"].get("snapshot")
    newest = newest_snapshot(root, o.council, o.leg)
    if newest is not None and snapshot != newest:
        out.error("open_snapshot", "source.snapshot", "Nicht der neuste Rohdaten-Ordner",
                  newest, snapshot, "P1")  # fmt: skip
    if snapshot is None:
        return {}
    folder = find_open_snapshot(root, o.council, o.leg, str(snapshot))
    if folder is None:
        out.error("open_snapshot", "source.snapshot", "Rohdaten-Ordner nicht gefunden",
                  f"{o.council}/businesses_leg{o.leg}/{snapshot}", "fehlt", "P1")  # fmt: skip
        return {}
    expected, unreadable = expected_entries(folder, youngest)
    if unreadable:
        out.f.info("P1", "open_unreadable", out.label,
                   f"{len(unreadable)} Geschäfte mit fehlender oder nicht lesbarer Rohdatei "
                   "(de, fr, it), im Export ohne neuere Fassung", expected="kein Eintrag",
                   actual=unreadable[:LIMIT])  # fmt: skip
    actual = {int(k): v for k, v in o.doc["businesses"].items() if k.isdigit()}
    for bid in sorted(set(expected) - set(actual)):
        out.error("open_mismatch", f"businesses.{bid}", "Neuere Fassung fehlt im Export",
                  expected[bid]["downloadedAt"], "fehlt", "P1")  # fmt: skip
    for bid in sorted(set(actual) - set(expected)):
        out.error("open_mismatch", f"businesses.{bid}", "Nicht (neuer) in den Rohdaten",
                  "kein Eintrag", str(bid), "P1")  # fmt: skip
    items: list = []
    for bid in sorted(set(actual) & set(expected)):
        _diff(expected[bid], actual[bid], f"businesses.{bid}", items)
    for path, message, exp, act in items:
        out.error("open_mismatch", path, message, exp, act, "P1")
    return {
        f"{o.council}/businesses_leg{o.leg}/{folder.name}/{f.relative_to(folder)}":
        hashlib.sha256(read_bytes(f)).hexdigest()
        for f in sorted(folder.rglob("*.json"))
    }  # fmt: skip
