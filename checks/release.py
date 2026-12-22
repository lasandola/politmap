"""Release-Tag gegen den Inhalt prüfen (P4).

Ein Release heisst daten-<bericht>-<snapshot>, und der Bericht beginnt mit dem Rat
(daten-nr-5216-…, daten-sr-leg52-…). Die Nachrechnung prüft nur, ob der Inhalt in sich stimmt.
Liegen Daten des anderen Rats unter dem Tag, bleibt sie grün (Release
daten-nr-leg52-20261207T111344Z vom 7.12.2026 enthielt Daten des Ständerats). Darum hier
zusätzlich: Rat, Bericht und Snapshot im Tag gegen die Exporte und die Release-Dateien.
"""

from __future__ import annotations

import re
from pathlib import Path

from .files import JsonFiles
from .findings import Findings

TAG = re.compile(r"^daten-(?P<report>(?P<council>[a-z]+)-[a-z0-9]+)-(?P<snapshot>\d{8}T\d{6}Z)$")


def _council(value: object) -> str:
    return str(value or "").upper()


def _get(doc: object, key: str) -> object:
    """Wert aus einem Objekt; None, wenn die Datei an dieser Stelle kein Objekt hat."""
    return doc.get(key) if isinstance(doc, dict) else None


def check_council_ids(reports: dict[str, dict], findings: Findings) -> None:
    """Der Rat im Bericht passt zur Kennung (nr-5216 gehört zum NR)."""
    for rid, rep in sorted(reports.items()):
        slug = rid.split("-", 1)[0].upper()
        if _council(rep.get("council")) != slug:
            findings.error(
                "P4",
                "council_id",
                rid,
                "Rat im Bericht passt nicht zu seiner Kennung",
                expected=slug,
                actual=rep.get("council"),
            )


def check_release_tag(
    tag: str,
    reports: dict[str, dict],
    release_dir: Path | None,
    findings: Findings,
    loader: JsonFiles | None = None,
) -> None:
    """Rat, Bericht und Snapshot aus dem Tag gegen Exporte, bilanz.json und index-<rat>.json."""
    m = TAG.match(tag)
    if m is None:
        findings.error(
            "P4",
            "tag_format",
            tag,
            "Release-Tag nicht im Format daten-<rat>-<bericht>-<snapshot>",
        )
        return
    council = m["council"].upper()
    # Ein Befund für alle Berichte: Meist liegt der ganze Inhalt falsch.
    other = {rid: _get(rep, "council") for rid, rep in sorted(reports.items())}
    other = {rid: c for rid, c in other.items() if _council(c) != council}
    if other:
        findings.error(
            "P4",
            "tag_council",
            tag,
            f"{len(other)} von {len(reports)} Berichten gehören nicht zum Rat im Release-Tag",
            expected=council,
            actual=dict(list(other.items())[:5]),
        )
    rep = reports.get(m["report"])
    if rep is None:
        findings.error(
            "P4",
            "tag_report_missing",
            tag,
            "Bericht aus dem Release-Tag fehlt in den Exporten",
            expected=m["report"],
            actual=sorted(reports)[:5],
        )
    elif _get(_get(rep, "source"), "snapshot") != m["snapshot"]:
        findings.error(
            "P4",
            "tag_snapshot",
            f"{tag}: {m['report']}",
            "Snapshot im Release-Tag passt nicht zum Bericht",
            expected=m["snapshot"],
            actual=_get(_get(rep, "source"), "snapshot"),
        )
    if release_dir is not None:
        _check_release_files(tag, m["report"], council, release_dir, findings, loader)


def _check_release_files(
    tag: str,
    report_id: str,
    council: str,
    folder: Path,
    findings: Findings,
    loader: JsonFiles | None,
) -> None:
    loader = loader or JsonFiles(findings)
    for f in sorted(folder.glob("index-*.json")):
        named = f.stem.split("-", 1)[1].upper()
        if (got := loader.read(f)) is None:
            continue
        data = got[0]
        inside = _council(data.get("council")) if isinstance(data, dict) else ""
        if named != council or (inside and inside != council):
            findings.error(
                "P4",
                "tag_index",
                f"{tag}: {f.name}",
                "Index gehört nicht zum Rat im Release-Tag",
                expected=council,
                actual=inside or named,
            )
    bilanz = folder / "bilanz.json"
    if bilanz.exists() and (got := loader.read(bilanz)) is not None:
        data = got[0]
        if _get(data, "id") != report_id or _council(_get(data, "council")) != council:
            findings.error(
                "P4",
                "tag_bilanz",
                f"{tag}: bilanz.json",
                "bilanz.json ist nicht der Bericht aus dem Release-Tag",
                expected=report_id,
                actual=_get(data, "id"),
            )
