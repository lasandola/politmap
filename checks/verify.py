"""Alle Prüfungen der Etappe 1 über einen Satz Exportdateien laufen lassen."""

from __future__ import annotations

import os
import re
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from .businesses import check_committees
from .combined import (
    LEGISLATURE_BOTH,
    SHARD_DIR,
    check_combined,
    folder_rules,
    is_combined,
    is_search,
    is_stand,
    is_stories,
    legislature_file_pattern,
    load_derived,
    report_file_pattern,
    session_reports,
)
from .compare import compare_report
from .config import (
    Rules,
    Tolerances,
    council_seats,
    council_slugs,
    load_rules,
    load_tolerances,
    rules_from_export,
    text_finding_codes,
    topic_fields,
    urgency_patterns,
)
from .drafts import check_drafts
from .empty import check_empty
from .export_schema import SchemaBlocks, check_export_schema
from .files import JsonFiles, Unreadable
from .findings import Findings
from .heads import HEAD_SUFFIX, check_heads, is_head, load_heads
from .index import NAME as INDEX_NAME
from .index import check_index, load_indexes
from .invariants import check_report, check_scopes, min_businesses
from .last_vote import check_last_vote_at, check_last_vote_at_raw
from .majority_side import (
    check_majority_side,
    check_majority_side_recomputed,
    check_majority_side_scopes,
)
from .open_businesses import check_open, is_open
from .patterns import (
    PatternBasis,
    PatternChecker,
    check_headline_coverage,
    check_headline_export,
    facts_from_votes,
    pattern_basis,
    pattern_rules,
    session_status,
    session_type_key,
)
from .raw import (
    NO_GROUP,
    Snapshot,
    check_one_session_per_vote,
    find_snapshot,
    load_snapshot,
    report_unreadable_snapshot,
)
from .recompute import Basis, build_basis, expected_report, last_with_ballots
from .reference import check_cases
from .release import check_council_ids, check_release_tag
from .search import check_search
from .stories import check_stories
from .texts import check_quotes, check_texts
from .topics import check_topic_fields_export, check_topic_fields_raw
from .urgency import check_urgency
from .vorlagen import TARGET_KIND as VORLAGEN
from .vorlagen import check_vorlagen
from .withhold import (
    check_withheld_covered,
    check_withheld_list,
    collect_text_findings,
    read_withhold_list,
)

SESSION_INDEX = "index.json"  # Sessionsliste beider Räte


def _report_name() -> re.Pattern:
    """Name eines Berichts: <rat>-….json (auch Sachbereiche)."""
    return re.compile(rf"^({'|'.join(re.escape(c) for c in council_slugs())})-.+\.json$")


def load_exports(
    paths: list[Path], by_path: dict[Path, dict] | None = None, loader: JsonFiles | None = None
) -> dict[str, dict]:
    """Berichte nach ID. by_path erhält zusätzlich jeden Bericht nach Datei (für combined).

    Eine Datei mit dem Namen eines Berichts (<rat>-….json), die keiner ist (kein Objekt, ohne
    votes oder totals), wird unter ihrem Dateinamen ohne .json aufgenommen: Das Schema meldet
    sie, statt dass sie still wegfällt. Ebenso ein Bericht ohne Text als id. Eine unlesbare
    Datei meldet der Lader (file_unreadable), sie fehlt in den Berichten."""
    loader = loader or JsonFiles()
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob("*.json")) if p.is_dir() else [p]
    report_name = _report_name()
    reports = {}
    for f in files:
        if (
            is_head(f)
            or is_combined(f)
            or is_search(f)
            or is_stories(f)
            or is_stand(f)
            or is_open(f)
        ):
            continue  # Kopfdateien und abgeleitete Dateien beider Räte prüfen eigene Module
        if (got := loader.read(f)) is None:
            continue
        data = got[0]
        is_report = isinstance(data, dict) and "votes" in data and "totals" in data
        if not is_report and not report_name.match(f.name):
            continue  # Index und andere Dateien
        rid = data.get("id") if isinstance(data, dict) else None
        reports[rid if is_report and isinstance(rid, str) else f.stem] = data
        if by_path is not None:
            by_path[f] = data
    return reports


def latest_session_files(paths: list[Path], findings: Findings) -> list[Path]:
    """Schneller Modus: aus jedem Ordner nur den neusten Sessionsbericht pro Rat (höchste
    Session-ID im Dateinamen), dazu seine Kopfdatei und index-<rat>.json. Legislatur,
    Sachbereiche und ältere Sessionen fallen weg; was wegfällt, steht in einem Hinweis.
    Einzeln angegebene Dateien bleiben, wie sie sind."""
    out: list[Path] = []
    for p in paths:
        if not p.is_dir():
            out.append(p)
            continue
        files = sorted(p.glob("*.json"))
        # Sessionsbericht <rat>-<id>.json nur mit Räten aus config/councils.yaml:
        # session-<id>.json (beide Räte) ist kein Rat «session»
        session_file = report_file_pattern()
        latest: dict[str, tuple[int, Path]] = {}
        for f in files:
            m = session_file.match(f.name)
            if m and int(m["session"]) > latest.get(m["council"], (-1, f))[0]:
                latest[m["council"]] = (int(m["session"]), f)
        chosen: list[Path] = []
        for council, (_, f) in sorted(latest.items()):
            chosen.append(f)
            for extra in (p / f"{f.stem}{HEAD_SUFFIX}", p / f"index-{council}.json"):
                if extra.exists():
                    chosen.append(extra)
        skipped = [f for f in files if f not in chosen]
        derived = [f for f in skipped if is_combined(f)]
        legs = [f for f in derived if LEGISLATURE_BOTH.match(f.name)]
        search = [f for f in skipped if is_search(f)]
        stories = [f for f in skipped if is_stories(f)]
        stands = [f for f in skipped if is_stand(f)]
        opens = [f for f in skipped if is_open(f)]
        reports = [
            f
            for f in skipped
            if not is_head(f)
            and not INDEX_NAME.match(f.name)
            and not is_combined(f)
            and not is_search(f)
            and not is_stories(f)
            and not is_stand(f)
            and not is_open(f)
        ]
        sessions = [f for f in reports if session_file.match(f.name)]
        findings.info(
            "P4",
            "latest_session_only",
            str(p),
            f"Schneller Modus: geprüft {', '.join(f.name for f in chosen) or 'nichts'}; "
            f"übersprungen {len(sessions)} ältere Sessionen, {len(reports) - len(sessions)} "
            f"weitere Berichte (Legislatur, Sachbereiche) und "
            f"{sum(is_head(f) or bool(INDEX_NAME.match(f.name)) for f in skipped)} "
            "Kopf- und Indexdateien"
            + (
                f", dazu {len(derived) - len(legs)} Sessionen beider Räte"
                + (f", {len(legs)} Legislaturen beider Räte" if legs else "")
                + " und die Schalen businesses/"
                if derived or (p / SHARD_DIR).is_dir()
                else ""
            )
            + (f", {len(search)} Dateien des Suchindex" if search else "")
            + (f", {len(stories)} Session-Stories" if stories else "")
            + (f", {len(stands)} Dateien zum Stand heute" if stands else "")
            + (f", {len(opens)} Dateien offener Geschäfte" if opens else "")
            + ". Legislatur gleich Summe, Index gegen die übrigen Berichte, Dateien beider "
            "Räte und Massstab der Vorsessionen nur im vollen Lauf",
        )
        out += chosen
    return out


def _current_folder(folder: Path, by_path: dict[Path, dict], current: str) -> bool:
    return any(
        p.parent == folder and _source(doc).get("rulesVersion") == current
        for p, doc in by_path.items()
    )


def _session_indexes(
    paths: list[Path], by_path: dict[Path, dict], current: str, loader: JsonFiles
) -> list[tuple[str, object, bool]]:
    """(Name, Inhalt, streng) der Sessionsliste index.json jedes Ordners, streng wie die
    Dateien beider Räte. Eine unlesbare Liste meldet der Lader."""
    out = []
    for p in paths:
        f = p / SESSION_INDEX
        if p.is_dir() and f.is_file() and (got := loader.read(f)):
            out.append((f.name, got[0], _current_folder(p, by_path, current)))
    return out


def _combined_documents(derived: list, by_path: dict[Path, dict], current: str) -> list:
    """(Name, Inhalt, streng) jeder abgeleiteten Datei für das Schema. Streng, wenn ein
    Sessionsbericht des Ordners mit den aktuellen Regeln rechnet (sie entstehen im selben Bau)."""
    out = []
    for d in derived:
        strict = _current_folder(d.folder, by_path, current)
        rules = folder_rules(d.folder, by_path)
        for name, doc in d.documents():
            kind = doc.get("kind") if isinstance(doc, dict) else None
            if kind in ("stories", "stand"):
                # rulesVersion ist die des verwendeten Blocks (methode.md «Regelversion der
                # Dateien»), oft älter als rules.yaml: Das Format ist trotzdem das heutige
                own = rules.stand() if kind == "stand" else rules.stories(doc.get("legislature"))
                out.append((name, doc, doc.get("rulesVersion") in (current, own.version)))
            else:
                out.append((name, doc, strict))
    return out


def _session_id(report_id: str) -> int:
    return int(report_id.split("-", 1)[1])


def _leg(rep: object) -> int:
    """Legislatur eines Berichts, 0 ohne Angabe."""
    leg = rep.get("legislature") if isinstance(rep, dict) else None
    return leg if isinstance(leg, int) and not isinstance(leg, bool) else 0


def _source(rep: object) -> dict:
    src = rep.get("source") if isinstance(rep, dict) else None
    return src if isinstance(src, dict) else {}


# Was für einen übersprungenen Bericht nicht läuft (Hinweis checks_skipped)
SKIPPED_REPORT = (
    "Nachrechnung, Invarianten, Muster, Seite der Mehrheit, Themenfelder, Texte, Rat zur "
    "Kennung, Kopfdatei, Index und Legislatur gleich Summe für diesen Bericht, Dateien beider "
    "Räte des Ordners"
)
SKIPPED_INDEX = "Abgleich des Index mit den Berichten"


def report_skipped(blocks: SchemaBlocks, findings: Findings) -> None:
    """Ein Befund pro Datei, deren Rechenprüfungen wegen eines Schemabefunds nicht laufen.
    Hinweis, wenn das Schema schon einen Fehler meldet; sonst (älterer Regelstand, Befund nur
    als Hinweis) ein Fehler, damit eine nicht geprüfte Datei den Bericht nie grün macht."""
    for kind, items, skipped in (
        ("Bericht", blocks.reports, SKIPPED_REPORT),
        ("Index", blocks.indexes, SKIPPED_INDEX),
    ):
        for label, b in sorted(items.items()):
            path, expected, actual = b.hits[0]
            more = f" (+{len(b.hits) - 1} weitere)" if len(b.hits) > 1 else ""
            message = f"{kind} nicht prüfbar, Schemabefund in {path}: übersprungen {skipped}" + (
                "" if b.strict else "; Regelstand älter oder nicht lesbar, Schemabefund nur Hinweis"
            )
            findings.add(
                "P4",
                "info" if b.strict else "error",
                "checks_skipped",
                f"{label}: {path}{more}",
                message,
                expected=expected,
                actual=actual,
            )


class Verifier:
    def __init__(
        self,
        raw_root: Path | None,
        rules: Rules | None,
        tol: Tolerances,
        findings: Findings,
        allow_old_rules: bool = False,
        current_version: str | None = None,
        require_raw: bool = False,
    ):
        self.raw_root = raw_root
        # Regelstand von rules.yaml: Exporte mit diesem Stand müssen jedes Feld haben.
        self.current_version = current_version
        self.fixed_rules = rules
        self.tol = tol
        self.f = findings
        self.allow_old_rules = allow_old_rules
        # Vor dem Upload: frühere Legislatur ohne Rohdaten ist ein Fehler statt einer Warnung
        self.require_raw = require_raw
        # (Rat, Session, Name): Beide Räte können denselben Zeitstempel haben
        self.snapshots: dict[tuple[str, int, str], Snapshot] = {}
        # Snapshots mit unlesbarer Datei: gemeldet und nie zum Rechnen verwendet
        self.unreadable: set[tuple[str, int, str]] = set()
        self.bases: dict[str, tuple[Basis, dict]] = {}
        self.summaries: list[dict] = []
        self.topic_cfg = topic_fields()
        self.patterns = PatternChecker(findings, tol.share)
        self.pattern_bases: dict[str, PatternBasis] = {}
        # Muster erst nach allen Berichten prüfen: das Band der Vorlegislatur braucht deren
        # Sessionen, die in anderen Berichten stecken.
        self.pattern_jobs: list[tuple] = []
        self.newest = 0  # neuste Legislatur unter den Berichten des Laufs
        # (Rat, Legislatur) früherer Legislaturen: liegen gar keine Rohdaten vor?
        self.without_raw: dict[tuple[str, int], bool] = {}
        self.warned: set[tuple] = set()

    def rules_for(self, rep: dict) -> Rules:
        if self.fixed_rules is None:
            return rules_from_export(rep)
        if 0 < _leg(rep) < self.newest and _source(rep).get("rules"):
            # Eine frühere Legislatur wird nach einer Regeländerung nicht neu gerechnet und
            # behält ihre Regeln (methode.md «Regelversion der Dateien»)
            return rules_from_export(rep)
        return self.fixed_rules

    def _only_report(self, rep: dict, reports: dict[str, dict]) -> str | None:
        """Grund, warum ein Bericht einer früheren Legislatur nur ohne Rohdaten prüfbar ist.

        Fürs Band der Vorlegislatur verlangt die Methode im Ausgabeordner nur deren
        Sessionsberichte, weder Rohdaten noch Legislaturbericht. Fehlen dagegen nur einzelne
        Snapshots, ist das ein Fehler wie sonst, ebenso alles in der neusten Legislatur."""
        leg, council = _leg(rep), rep["council"]
        same = [r for r in reports.values() if r.get("council") == council]
        if leg == 0 or leg >= max(_leg(r) for r in same):
            return None
        key = (council, leg)
        if key not in self.without_raw:
            snaps: dict[int, str] = {}
            for r in same:
                if _leg(r) == leg:
                    snaps |= self._snapshot_map(r, reports)
            self.without_raw[key] = not any(self._has_raw(council, *x) for x in snaps.items())
            if self.without_raw[key]:
                self._warn_only_report(key, "keine Rohdaten dieser Legislatur unter --raw")
        if self.without_raw[key]:
            return "raw"
        basis_id = rep.get("axisBasis", rep["id"])
        if basis_id != rep["id"] and basis_id not in reports:
            known = self._snapshot_map(rep, reports)
            if any(_session_id(s) not in known for s in rep.get("axisSessions") or []):
                if (*key, basis_id) not in self.warned:
                    self.warned.add((*key, basis_id))
                    self._warn_only_report(key, f"{basis_id} nicht im Lauf")
                return "basis"
        return None

    def _has_raw(self, council: str, session_id: int, name: str) -> bool:
        try:
            return find_snapshot(self.raw_root, name, session_id, council) is not None
        except Unreadable:
            return True  # vorhanden: die Nachrechnung meldet die unlesbare Datei

    def _warn_only_report(self, key: tuple[str, int], reason: str) -> None:
        severity = "error" if self.require_raw else "warning"
        self.f.add(
            "P2",
            severity,
            "previous_not_recomputed",
            f"{key[0]} Legislatur {key[1]}",
            "Berichte der früheren Legislatur nicht aus Rohdaten nachgerechnet, nur Invarianten; "
            "ihr Band stützt sich auf die Berichte",
            expected="Rohdaten und Legislaturbericht der Legislatur",
            actual=reason,
        )

    def snapshot(self, council: str, session_id: int, name: str) -> Snapshot | None:
        key = (council, session_id, name)
        if key in self.unreadable:
            return None
        if key not in self.snapshots:
            where = f"{council} Session {session_id} ({name})"
            try:
                folder = (
                    find_snapshot(self.raw_root, name, session_id, council)
                    if self.raw_root
                    else None
                )
            except Unreadable as e:
                self.unreadable.add(key)
                report_unreadable_snapshot(e, e.path.parent, where, self.f)
                return None
            if folder is None:
                self.f.error(
                    "P1",
                    "snapshot_missing",
                    f"{council} Session {session_id}",
                    "Rohdaten-Snapshot nicht gefunden",
                    expected=name,
                )
                return None
            try:
                snap = load_snapshot(folder, council, council_seats(council), self.f)
            except Unreadable as e:
                self.unreadable.add(key)
                report_unreadable_snapshot(e, folder, where, self.f)
                return None
            self.snapshots[key] = snap
        return self.snapshots[key]

    def _snapshot_map(self, rep: dict, reports: dict[str, dict]) -> dict[int, str]:
        """Session-ID -> Snapshot für alle Sessionen der Achsengrundlage."""
        basis = reports.get(rep.get("axisBasis", rep["id"]), rep)
        snaps = dict((basis.get("source") or {}).get("snapshots") or {})
        snaps.update((rep.get("source") or {}).get("snapshots") or {})
        if rep.get("kind", "session") == "session":
            snaps.setdefault(rep["id"], rep["source"]["snapshot"])
        return {_session_id(k): v for k, v in snaps.items()}

    def verify(self, reports: dict[str, dict]) -> None:
        check = "P4" if self.raw_root is None else "P2"
        self.patterns.reports = reports
        self.newest = max((_leg(r) for r in reports.values()), default=0)
        for rid in sorted(reports):
            # Eine Datei mit unerwarteter Struktur bricht nur ihre eigene Prüfung ab
            rep = reports[rid]
            self.f.guard(check, rid, "Prüfung des Berichts", self._verify_one, rep, reports)
        self.f.guard("P4", "Legislatur", "Legislatur gleich Summe", check_scopes, reports, self.f)
        self.f.guard("P4", "Legislatur", "Seite der Mehrheit, Legislatur gleich Summe",
                     check_majority_side_scopes, reports, self.f)  # fmt: skip
        for job in self.pattern_jobs:
            self.f.guard("P2", job[0].get("id"), "Prüfung der Muster", self.patterns.check, *job)

    def _verify_one(self, rep: dict, reports: dict[str, dict]) -> None:
        rules = self.rules_for(rep)
        council = rep["council"]
        seats = council_seats(council)
        names: set[str] = set()
        topics_current = check_topic_fields_export(rep, self.topic_cfg, self.f)
        if self.fixed_rules is not None and rules is not self.fixed_rules:
            version = _source(rep).get("rulesVersion")
            if version != self.fixed_rules.version:
                self.f.warning(
                    "P4",
                    "rules_version_old",
                    f"{rep['id']}: source.rulesVersion",
                    "Bericht einer früheren Legislatur mit ihren eigenen Regeln geprüft",
                    expected=self.fixed_rules.version,
                    actual=version,
                )
        if self.raw_root is not None and self._only_report(rep, reports) is None:
            names = self._recompute(rep, reports, rules, topics_current)
        check_report(rep, rules, self.tol, seats, self.f, self.allow_old_rules, names or None)
        # 0 gezählte Abstimmungen: jedes Feld nach der Tabelle «Leere Ausschnitte»
        check_empty(rep, self.f)
        if (pr := pattern_rules(rules)) is not None:  # Muster ab Regeln 0.11.0
            check_headline_export(rep, pr, self.f)
            strict = (rep.get("source") or {}).get("rulesVersion") == self.current_version
            check_headline_coverage(rep, strict, self.f, self.tol.share)
        # Seite der Mehrheit (ab Regeln 0.13.0) aus Abstimmungen und Fraktionen des Exports
        check_majority_side(rep, rules, self.f, self.tol.share)
        # Zeitpunkt der letzten Abstimmung (ab Regeln 0.16.0) aus votes des Exports
        check_last_vote_at(rep, self.f)
        # Freigabe der KI-Texte nur aus Datei und Konfiguration (seit config/texts.yaml 0.22.0
        # ohne V(K), also ohne Namen aus den Rohdaten)
        check_texts(rep, self.f)

    def _recompute(
        self, rep: dict, reports: dict[str, dict], rules: Rules, topics_current: bool = False
    ) -> set[str]:
        council = rep["council"]
        slug = rep["id"].split("-", 1)[0]
        snaps = self._snapshot_map(rep, reports)
        basis_id = rep.get("axisBasis", rep["id"])
        axis_sessions = [_session_id(s) for s in rep.get("axisSessions") or [rep["id"]]]
        loaded = {}
        for sid in axis_sessions:
            if sid not in snaps:
                self.f.error(
                    "P2",
                    "basis_snapshot_unknown",
                    rep["id"],
                    f"Snapshot der Session {sid} unbekannt, Achse nicht nachrechenbar",
                )
                return set()
            snap = self.snapshot(council, sid, snaps[sid])
            if snap is None:
                if (council, sid, snaps[sid]) in self.unreadable:
                    self.f.info(
                        "P2",
                        "checks_skipped",
                        rep["id"],
                        f"Nachrechnung aus den Rohdaten übersprungen: Snapshot der Session {sid} "
                        "nicht lesbar",
                        expected="alle Snapshots der Achsengrundlage lesbar",
                        actual=snaps[sid],
                    )
                return set()
            loaded[sid] = snap
            if not snap.votes and (basis_id, sid) not in self.warned:
                self.warned.add((basis_id, sid))
                self.f.error(
                    "P2",
                    "empty_session",
                    f"{basis_id}: axisSessions",
                    f"Session {sid} ohne Abstimmungen des Rats: kein Bericht, kein Eintrag",
                    expected="nicht genannt",
                    actual=f"{slug}-{sid}",
                )
        check_one_session_per_vote(list(loaded.values()), council, self.f)
        cache_key = f"{basis_id}|{rules.version}"
        if cache_key not in self.bases:
            all_raw = [v for s in loaded.values() for v in s.votes]
            last = last_with_ballots([(s.session["start"], s.votes) for s in loaded.values()])
            basis, votes = build_basis(basis_id, council, all_raw, rules, last)
            if basis.undetermined:
                self.f.error(
                    "P2",
                    "axis_undetermined",
                    basis_id,
                    "Achse nach der Methode nicht bestimmbar, es dürfte keinen Bericht geben",
                    expected=f"kein Bericht ({basis.undetermined})",
                    actual=rep["id"],
                )
            if basis.center_ambiguous:
                self.f.warning(
                    "P2",
                    "center_ambiguous",
                    basis_id,
                    "Sitzgewichteter Median genau auf der Grenze zweier Fraktionen",
                )
            self.bases[cache_key] = (basis, {v.id: v for v in votes})
        basis, by_id = self.bases[cache_key]

        kind = rep.get("kind", "session")
        # Geschäftsangaben: Session aus ihrem Snapshot, sonst wie die Pipeline vereinigt
        own = [loaded[_session_id(rep["id"])]] if kind == "session" else list(loaded.values())
        organs: dict[int, set] = {}
        for s in own:
            for bid, items in s.business_organs.items():
                organs.setdefault(bid, set()).update(items)
        check_committees(rep, {k: list(v) for k, v in organs.items()}, self.f, rep["id"])
        check_quotes(rep, [s.path for s in own], self.f)
        if kind == "session":
            # Entwürfe und Ratsbeschlüsse (ab Regeln 0.15.0) gegen den eigenen Snapshot
            own_rules = (rep.get("source") or {}).get("rulesVersion")
            check_drafts(rep, own[0].path, self.f, own_rules == self.current_version)
        # Sachbereiche pro Geschäft, über die Sessionen vereinigt wie in der Pipeline
        raw_topics = _business_topics(own)
        if kind == "session":
            scope_ids = [v.id for v in loaded[_session_id(rep["id"])].votes]
        elif kind == "legislature":
            scope_ids = list(by_id)
        else:
            topic = str(rep.get("topicId"))
            scope_ids = [
                vid for vid, v in by_id.items() if topic in raw_topics.get(v.raw.business_id, [])
            ]
        scope = [by_id[i] for i in scope_ids]
        threshold = rules.min_minority_share
        check_topic_fields_raw(
            rep,
            raw_topics,
            [(v.raw.business_id, v.filter_reason(threshold) is None) for v in scope],
            self.topic_cfg,
            topics_current,
            self.f,
        )
        expected = expected_report(scope, basis, rules, compact=kind != "session")
        ev = expected.get("exampleVote")
        if ev and "voteId" in ev:
            ev["sessionId"] = f"{slug}-{by_id[ev['voteId']].raw.session_id}"
        strict = (rep.get("source") or {}).get("rulesVersion") == self.current_version
        compare_report(
            expected,
            rep,
            basis.__dict__,
            self.tol,
            self.f,
            min_businesses(rules),
            strict,
            rules.bootstrap_decimals,
        )
        check_majority_side_recomputed(rep, expected, basis.__dict__, rules, self.f, self.tol.share)
        if kind == "session":
            self._check_status(rep, loaded[_session_id(rep["id"])])
            check_last_vote_at_raw(rep, loaded[_session_id(rep["id"])].votes, self.f)
        self._queue_patterns(rep, rules, strict, cache_key, basis_id, slug, loaded, scope)
        self.summaries.append(_summary(rep, scope, rules))
        names = set()
        for s in loaded.values():
            names |= s.member_names
        return names

    def _check_status(self, rep: dict, snap: Snapshot) -> None:
        """Status «abgeschlossen» aus den Rohdaten: Abruf nach dem letzten Sessionstag. Er
        entscheidet über «vorläufig» auf der Seite und darüber, welche Sessionen ins Band
        kommen."""
        expected = session_status(snap.fetched_at, snap.session["end"])
        if rep.get("status") != expected:
            self.f.error(
                "P2",
                "session_status",
                f"{rep['id']}: status",
                "Status weicht vom Abruf der Rohdaten ab",
                expected=expected,
                actual=rep.get("status"),
            )

    def _queue_patterns(
        self,
        rep: dict,
        rules: Rules,
        strict: bool,
        cache_key: str,
        basis_id: str,
        slug: str,
        loaded: dict[int, Snapshot],
        scope: list,
    ) -> None:
        pr = pattern_rules(rules)
        if pr is None:
            return  # Regelstand vor 0.11.0: keine Muster
        basis, by_id = self.bases[cache_key]
        leg = rep.get("legislature")
        if cache_key not in self.pattern_bases:
            sessions = []
            for sid, snap in sorted(loaded.items()):
                if not snap.votes:
                    continue  # kein Bericht, kein Eintrag in perSession (empty_session)
                s = snap.session
                sessions.append(
                    facts_from_votes(
                        f"{slug}-{sid}",
                        [by_id[v.id] for v in snap.votes],
                        basis,
                        rules,
                        status=session_status(snap.fetched_at, s["end"]),
                        session_type=session_type_key(s.get("type")),
                        start=str(s["start"]),
                        end=str(s["end"]),
                        legislature=leg,
                    )
                )
            self.pattern_bases[cache_key] = pattern_basis(
                basis_id, basis, list(by_id.values()), sessions, rules, pr
            )
        pb = self.pattern_bases[cache_key]
        for s in pb.sessions:
            self.patterns.remember(s)
        if not self.patterns.has_fields(rep, strict):
            return
        kind = rep.get("kind", "session")
        if kind == "session":
            facts = next((s for s in pb.sessions if s.id == rep["id"]), None)
            if facts is None:
                return  # Session ohne Abstimmungen (empty_session)
        else:
            facts = facts_from_votes(
                rep["id"], scope, basis, rules, start=rep.get("start"), legislature=leg
            )
        # Band nur in Legislaturläufen (Sessionen mit der Legislatur als Basis, Legislatur
        # selbst); Themen und Einzelläufe ohne Band
        with_scale = kind == "legislature" or (kind == "session" and basis_id != rep["id"])
        self.pattern_jobs.append((rep, facts, pb, pr, with_scale))


def _business_topics(snapshots: list[Snapshot]) -> dict[int, list[str]]:
    out: dict[int, set[str]] = {}
    for s in snapshots:
        for bid, keys in s.business_topics.items():
            out.setdefault(bid, set()).update(keys)
    return {bid: sorted(keys) for bid, keys in out.items()}


def _summary(rep: dict, scope: list, rules: Rules) -> dict:
    counted = [v for v in scope if v.filter_reason(rules.min_minority_share) is None]
    by_business = Counter(v.raw.business_number for v in counted if v.raw.business_number)
    largest = None
    if by_business:
        number, n = by_business.most_common(1)[0]
        largest = {"number": number, "counted": n, "share": n / len(counted)}
    src = rep.get("source") or {}
    return {
        "id": rep["id"],
        "snapshot": src.get("snapshot"),
        "downloadedAt": src.get("downloadedAt"),
        "rulesVersion": src.get("rulesVersion"),
        "votes": len(scope),
        "counted": len(counted),
        "largestBusiness": largest,
    }


def _raw_votes(snapshots) -> dict:
    out = {}
    for snap in snapshots:
        members: dict[str, set[int]] = {}
        for v in snap.votes:
            for g, ids in v.members.items():
                members.setdefault(g or NO_GROUP, set()).update(ids)
        counts = {g: len(ids) for g, ids in members.items()}
        for v in snap.votes:
            out[(snap.council, v.id)] = (v, counts)
    return out


def _commit() -> str | None:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run(
    exports: list[Path],
    raw_root: Path | None,
    out_dir: Path | None,
    rules_from_exports: bool = False,
    allow_old_rules: bool = False,
    rules_path: Path | None = None,
    tag: str | None = None,
    release_dir: Path | None = None,
    latest_session: bool = False,
    withhold_texts: Path | None = None,
    require_raw: bool = False,
) -> tuple[Findings, dict]:
    """withhold_texts: Liste, mit der der Export --withhold-texts lief (zweiter Lauf, docs/
    texte.md, Zurückgehalten von checks): Keine genannte Textart darf Sätze haben, und jeder
    Vermerk withheldByChecks/textsWithheldByChecks ist durch die Liste gedeckt. Die
    Textbefunde des Laufs stehen in meta["text_findings"] (für --text-findings).
    require_raw: Eine frühere Legislatur ohne Rohdaten oder Legislaturbericht ist ein Fehler
    (previous_not_recomputed), im Lauf eines Rats nur eine Warnung."""
    if require_raw and raw_root is None:
        raise ValueError("--require-raw nur mit Rohdaten (--raw)")
    findings = Findings()
    tol = load_tolerances()
    rules = None if rules_from_exports else (load_rules(rules_path) if rules_path else load_rules())
    if latest_session:
        if raw_root is not None or tag:
            raise ValueError("Schneller Modus nur ohne Rohdaten und ohne Release-Tag")
        exports = latest_session_files(list(exports), findings)
    by_path: dict[Path, dict] = {}
    # Eine unlesbare Datei wird zum harten Befund file_unreadable und fällt aus allen Prüfungen
    loader = JsonFiles(findings)
    reports = load_exports(exports, by_path, loader)
    # Abgeleitete Dateien beider Räte (session-<id>.json, businesses/) nur aus Ordnern; im
    # schnellen Modus sind die Exporte einzelne Dateien und sie fallen weg
    derived = load_derived(list(exports), loader)
    for p in exports:
        if not p.is_dir() and (
            is_combined(p) or is_search(p) or is_stories(p) or is_stand(p) or is_open(p)
        ):
            findings.info("P4", "combined_not_checked", str(p),
                          "Datei beider Räte nur mit ihrem Ordner prüfbar")  # fmt: skip
    if not reports:
        findings.error("P4", "no_reports", ", ".join(map(str, exports)), "Keine Bilanz gefunden")
    index_paths = list(exports) + ([release_dir] if release_dir is not None else [])
    indexes = load_indexes(index_paths, loader)
    heads = load_heads(list(exports), loader)
    current = (load_rules(rules_path) if rules_path else load_rules()).version
    # Schema zuerst: erlaubte Schlüssel, Pflichtfelder und Typen jeder geprüften Datei. Wo ein
    # Schemabefund die Rechenprüfungen sperrt (blocks), fällt die Datei aus allen weiteren
    # Prüfungen; ein Hinweis nennt, was nicht lief (checks_skipped).
    blocks = SchemaBlocks()
    schema_version = check_export_schema(
        reports,
        heads,
        indexes,
        current,
        findings,
        combined=_combined_documents(derived, by_path, current),
        blocks=blocks,
        session_indexes=_session_indexes(list(exports), by_path, current, loader),
    )
    report_skipped(blocks, findings)
    broken = {id(reports[rid]) for rid in blocks.reports}
    skipped_ids = set(blocks.reports)
    all_reports = reports
    reports = {rid: r for rid, r in all_reports.items() if rid not in skipped_ids}
    report_name = _report_name()
    unreadable_reports = {
        p
        for p in loader.unreadable
        if report_name.match(p.name) and not is_head(p) and not is_open(p)
    }
    # Kennung nach Dateiname, für Berichte und Kopfdateien (kein Vergleich, kein head_orphan)
    unreadable_ids = {p.name.removesuffix(HEAD_SUFFIX).removesuffix(".json")
                      for p in loader.unreadable if report_name.match(p.name)}  # fmt: skip
    skipped_paths = [p for p, doc in by_path.items() if id(doc) in broken]
    skipped_paths += unreadable_reports
    by_path = {p: doc for p, doc in by_path.items() if id(doc) not in broken}
    findings.guard("P4", "Berichte", "Rat zur Kennung", check_council_ids, reports, findings)
    # Kopfdateien (Bericht ohne votes und businesses) müssen dem Bericht genau entsprechen
    findings.guard("P4", "Kopfdateien", "Prüfung der Kopfdateien", check_heads, list(exports),
                   reports, findings, heads, skipped_ids | unreadable_ids)  # fmt: skip
    # Index pro Rat gegen die Berichte (Auswahl und Startseite lesen daraus)
    for name, index in sorted(indexes.items()):
        if name not in blocks.indexes:
            findings.guard("P4", name, "Abgleich des Index", check_index, name, index, reports,
                           rules, findings)  # fmt: skip
    if tag:
        findings.guard("P4", tag, "Prüfung des Release-Tags", check_release_tag, tag,
                       all_reports, release_dir, findings, loader)  # fmt: skip
    combined_checked = []
    open_files: dict[str, str] = {}  # Prüfsummen der Rohdaten offener Geschäfte
    for d in derived:
        missing = sorted(p.name for p in skipped_paths if p.parent == d.folder)
        if missing and not d.empty:
            findings.info(
                "P4",
                "checks_skipped",
                str(d.folder),
                "Dateien beider Räte, Suchindex und Session-Stories nicht nachgerechnet: "
                "Berichte des Ordners übersprungen (Schemabefund oder nicht lesbar)",
                expected="alle Berichte prüfbar",
                actual=missing[:5],
            )
            continue
        if not missing:
            # Neuere Fassungen offener Geschäfte (ab Regeln 0.18.0), auch ohne combine
            strict_legs = [
                p.stem
                for p, doc in by_path.items()
                if p.parent == d.folder
                and legislature_file_pattern().match(p.name)
                and _source(doc).get("rulesVersion") == current
                and not d.unreadable_file(f"{p.stem}-open.json")
            ]
            open_files |= (
                findings.guard("P1", str(d.folder), "Prüfung offener Geschäfte", check_open,
                               d.opens, session_reports(d.folder, by_path), strict_legs,
                               raw_root, findings)
                or {}
            )  # fmt: skip
        opens = sorted(p.name for p in d.unreadable if is_open(p))
        if opens and not d.empty:
            # status, drafts und stand kommen aus der neueren Fassung: ohne sie falsche Befunde
            findings.info(
                "P4",
                "checks_skipped",
                str(d.folder),
                "Dateien beider Räte, Suchindex und Session-Stories nicht nachgerechnet: Datei "
                "der offenen Geschäfte nicht lesbar",
                expected="alle Dateien offener Geschäfte lesbar",
                actual=opens,
            )
            continue
        reps = findings.guard("P4", str(d.folder), "Prüfung der Dateien beider Räte",
                              check_combined, d, by_path, findings)  # fmt: skip
        if reps is None:
            continue  # abgebrochen (check_aborted): Suchindex und Stories brauchen die Berichte
        search = findings.guard("P4", str(d.folder), "Prüfung des Suchindex", check_search, d,
                                reps, findings)  # fmt: skip
        stories = findings.guard("P4", str(d.folder), "Prüfung der Session-Stories",
                                 check_stories, d, reps, findings,
                                 folder_rules(d.folder, by_path))  # fmt: skip
        if not d.empty:
            combined_checked.append(
                {
                    "folder": str(d.folder),
                    "sessions": len(d.sessions),
                    "shards": len(d.shards),
                    "search": search,
                    "stories": stories,
                    "stands": len(d.stands),
                    "open": len(d.opens),
                }
            )
    # Dringlichkeit nur in einem Rat erkannt (Warnung, config/checks.yaml urgency_hint): über
    # alle Sessionsberichte des Laufs, nicht im schnellen Modus (dort fehlen die Sessionen)
    if not latest_session:
        findings.guard("P4", "Dringlichkeit in beiden Räten", "Prüfung der Dringlichkeit",
                       check_urgency, reports, rules, urgency_patterns(), findings)  # fmt: skip
    verifier = Verifier(raw_root, rules, tol, findings, allow_old_rules, current, require_raw)
    verifier.verify(reports)
    # Liste des zweiten Laufs zuerst lesen: Für ein Geschäft mit Kurzbeschrieben in der Liste
    # sind Befunde seiner Datei nur Warnungen (Feld zurückgehalten, checks.yaml 1.3.0)
    items, problems = read_withhold_list(withhold_texts) if withhold_texts else ([], [])
    listed = {x["business"] for x in items if x["kind"] == VORLAGEN}
    # Kurzbeschriebe zu Vorlagen (texts.yaml 0.23.0) nach allen Berichten: Die Abstimmungen
    # eines Artikels stehen in Berichten anderer Sessionen und Räte, mit Rohdaten in deren
    # Snapshots
    findings.guard("P4", "Kurzbeschriebe zu Vorlagen", "Prüfung der Kurzbeschriebe",
                   check_vorlagen, reports, findings, verifier.snapshots,
                   listed=listed)  # fmt: skip
    if rules_from_exports:
        repo = load_rules()
        for rid, rep in sorted(reports.items()):
            version = _source(rep).get("rulesVersion")
            if version != repo.version:
                findings.warning(
                    "P4",
                    "rules_version_old",
                    f"{rid}: source.rulesVersion",
                    "Export rechnet mit älterem Regelstand als rules.yaml (DI-B5)",
                    expected=repo.version,
                    actual=version,
                )
    if withhold_texts is not None:
        for problem in problems:
            findings.error(
                "P4",
                "text_withhold_list",
                str(withhold_texts),
                f"Liste für --withhold-texts ungültig: {problem}",
                expected="Liste von {business, kind, lang?, code} (docs/texte.md)",
                actual=problem,
            )
        findings.guard("P4", str(withhold_texts), "Abgleich der zurückgehaltenen Texte",
                       check_withheld_list, reports, items, findings,
                       withhold_texts.name)  # fmt: skip
        # Vermerke gegen die Liste nur mit gültiger Liste: Ohne die verworfenen Einträge wäre
        # jeder Vermerk dazu ein Folgefehler (text_withhold_list ist schon rot)
        if not problems:
            findings.guard("P4", str(withhold_texts), "Abgleich der Vermerke mit der Liste",
                           check_withheld_covered, reports, items, findings,
                           withhold_texts.name)  # fmt: skip
    check_cases(rules or load_rules(), findings, _raw_votes(verifier.snapshots.values()))
    texts_only = collect_text_findings(findings, text_finding_codes())
    meta = {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": _commit(),
        "rules_version": rules.version if rules else "aus dem jeweiligen Export",
        "rules_source": rules.source if rules else "Export (source.rules)",
        "tolerances_version": tol.version,
        "schema_version": schema_version,
        "latest_session": latest_session,
        "combined": combined_checked,
        "tag": tag,
        # Textbefunde (config/checks.yaml text_findings): Liste für --withhold-texts und ob
        # jeder Fehler des Laufs einer ist (Entscheid E1)
        "text_findings": {
            "onlyTexts": texts_only.only_texts,
            "hardErrors": texts_only.hard,
            "items": texts_only.items,
        },
        "reports": verifier.summaries
        or [
            {"id": r, "rulesVersion": _source(all_reports[r]).get("rulesVersion")}
            for r in all_reports
        ],
        "raw_files": {
            f"{s.path.name}/{name}": digest
            for s in verifier.snapshots.values()
            for name, digest in s.files.items()
        }
        | open_files,
    }
    if out_dir is not None:
        from .findings import write_report

        write_report(findings, meta, out_dir)
    return findings, meta
