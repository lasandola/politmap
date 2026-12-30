"""Durchgehend: erfundene Rohdaten beider Räte -> Berichte -> combine -> `checks verify --raw`.

Die übrigen Tests prüfen je einen Teil: tests/test_checks_pipeline.py die Berichte eines Rats aus
der Pipeline, tests/test_checks_combined.py, _search, _stories und _stand die abgeleiteten Dateien
an Berichten von Hand. Hier läuft checks/ über das, was `monitor build` und `monitor combine`
zusammen wirklich schreiben. Gegenproben mit je einem falschen Wert zeigen, dass die Prüfungen
dabei laufen: eine je Dateiart aus combine, dazu Index, Kopfdatei und vier Stellen, die nur mit
Rohdaten auffallen. Das sind Stichproben, kein Nachweis für jedes Feld.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest
from checks_fixtures import SESSION, write_snapshot

from checks.verify import run
from pipeline import build
from pipeline.cli import _combine
from pipeline.config import load_rules
from pipeline.councils import council

AUTUMN = {**SESSION, "id": 9998, "name": "Herbst", "start": "2026-09-07", "end": "2026-09-25"}
VOTES = {9998: 32, 9999: 40}  # beide über filter.min_counted_votes, 9999 mit Grenzfällen
OFFSET = {"nr": 0, "sr": 5000}
# Je Rat und Session ein eigener Zeitstempel: meta["raw_files"] nennt nur den Namen des Snapshots
SNAPSHOT = {
    ("nr", 9998): "20261206T160000Z", ("nr", 9999): "20261206T160200Z",
    ("sr", 9998): "20261206T160500Z", ("sr", 9999): "20261206T160700Z",
}  # fmt: skip
OPEN_SNAPSHOT = "20261207T060500Z"
COUNCIL_KEY = {"NR": "1311000", "SR": "1311001"}
BILL, MOTION = "GESCHAEFTDESBUNDESRA", "MOTION"
# Geschäft -> (Typ, Beschlüsse als Datum, Rat, Schlüssel). Abstimmungen vom 1. bis 3. Dezember.
BUSINESSES = {
    1: (BILL, [("2026-12-02", "NR", "1101029")]),  # Zweitrat ausstehend
    2: (MOTION, [("2026-09-08", "NR", "1101015"), ("2026-12-02", "SR", "1101015")]),
    3: (BILL, [("2026-09-08", "NR", "1101029"), ("2026-09-09", "SR", "1101065"),
               ("2026-12-03", "NR", "1101019"), ("2026-12-03", "SR", "1101019")]),
    4: (BILL, [("2026-12-02", "SR", "1101056")]),  # Nichteintreten
    5: (MOTION, []),
}  # fmt: skip
# Geschäft -> amtliche Sachbereiche aus config/topics.yaml (Themenfelder social, health, finance)
TOPICS = {1: ["1231018", "1231006"], 2: ["1231006"], 3: ["1231004"], 4: ["1231004"], 5: []}
# Neuere Fassung von Geschäft 1, nach der Session geladen (offene Geschäfte)
NEWER = [*BUSINESSES[1][1], ("2026-12-07", "SR", "1101013")]
# Herbst, Geschäft 3: Nur diese Schlussabstimmungen haben eine Ja-Bedeutung (Texte aus
# stories.yes_means_adopt_text). Der SR hat am selben Tag den amtlichen Beschluss «Zustimmung»:
# In finals zählt trotzdem die Schlussabstimmung (docs/methode.md, «Klasse aus der
# Schlussabstimmung»). Die übrigen Schlussabstimmungen bleiben ohne Bedeutung (class null).
FINAL_MEANING = {"de": "Annahme des Bundesgesetzes", "fr": "Adopter le projet",
                 "it": "Adottare il progetto"}  # fmt: skip
FINAL_WITH_MEANING = 3
# Titel des Entwurfs je Geschäft und Sprache, sonst DRAFT_TITLE. initiativeDecree (docs/methode.md,
# «Beschluss zu einer Volksinitiative»): 1 passt in allen Sprachen, 3 nur auf Französisch, 2 ist
# ein Vorstoss mit passendem Titel (false), 4 nennt die Initiative nicht am Anfang (false).
DRAFT_TITLE = "Bundesbeschluss über den Versuch"
DECREE_TITLE = {
    "de": "Bundesbeschluss über die Volksinitiative «Für den Versuch»",
    "fr": "Arrêté fédéral relatif à l’initiative populaire «Pour l’essai»",
    "it": "Decreto federale concernente l’iniziativa popolare «Per la prova»",
}
DRAFT_TITLES = {
    1: DECREE_TITLE,
    2: DECREE_TITLE,
    3: {"fr": "Message relatif à l'initiative populaire «Pour l’essai»"},
    4: {lang: "Bundesgesetz zum Versuch (zur Volksinitiative «Für den Versuch»)"
        for lang in DECREE_TITLE},
}  # fmt: skip
INITIATIVE_DECREE = {1: True, 2: False, 3: True, 4: False, 5: False}


def _official(payload: dict, decisions: list[tuple[str, str, str]], lang: str) -> dict:
    """Typ, Sachbereiche und Ratsbeschlüsse, wie die Schnittstelle sie zu einem Geschäft führt."""
    kind = BUSINESSES[payload["id"]][0]
    title = DRAFT_TITLES.get(payload["id"], {}).get(lang, DRAFT_TITLE)
    return payload | {
        "type": {"key": kind, "name": kind.title(),
                 "abbreviation": "BRG" if kind == BILL else "Mo."},
        "indexing": {"topics": [{"topic": {"key": t, "name": f"Sachbereich {t}"}}
                                for t in TOPICS[payload["id"]]]},
        "drafts": [{
            "number": 1, "title": title,
            "firstCouncil": {"name": "n"},
            "decisions": [
                {"type": "COUNCIL", "date": day, "council": {"key": COUNCIL_KEY[c]},
                 "decision": {"key": key, "name": f"Beschluss {key}"}}
                for day, c, key in decisions
            ],
        }],
    }  # fmt: skip


def _final_meaning(folder: Path) -> None:
    """meaningYes der Schlussabstimmungen zu FINAL_WITH_MEANING in allen Sprachen setzen."""
    for lang, text in FINAL_MEANING.items():
        for path in folder.glob(f"votes_{lang}_p*.json"):
            env = json.loads(path.read_text(encoding="utf-8"))
            for row in env["payload"]["content"]:
                if (row["subject"], row["business"]["id"]) == (
                    "Schlussabstimmung",
                    FINAL_WITH_MEANING,
                ):
                    row["meaningYes"] = text
            path.write_text(json.dumps(env), encoding="utf-8")


def _raw_data(raw: Path) -> dict[str, build.ReusedRun]:
    """Rohdaten beider Räte und Sessionen, dazu im Nationalrat ein neu geladenes Geschäft."""
    runs = {}
    for slug, offset in OFFSET.items():
        folders = {
            s["id"]: write_snapshot(
                raw, VOTES[s["id"]], SNAPSHOT[slug, s["id"]], session=s,
                vid_offset=offset + 1000 * i, n_businesses=len(BUSINESSES), council=slug,
            )
            for i, s in enumerate((AUTUMN, SESSION))
        }  # fmt: skip
        for folder in folders.values():
            for path in (folder / "businesses").glob("*.json"):
                env = json.loads(path.read_text(encoding="utf-8"))
                lang = path.stem.rsplit("_", 1)[1]
                env["payload"] = _official(
                    env["payload"], BUSINESSES[env["payload"]["id"]][1], lang
                )
                path.write_text(json.dumps(env), encoding="utf-8")
        _final_meaning(folders[AUTUMN["id"]])
        runs[slug] = build.ReusedRun(folders, [AUTUMN, SESSION], date(2026, 12, 7))
    newer = raw / "nr" / "businesses_leg52" / OPEN_SNAPSHOT
    (newer / "businesses").mkdir(parents=True)
    for lang in ("de", "fr", "it"):
        source = runs["nr"].snapshots[9999] / "businesses" / f"1_{lang}.json"
        env = json.loads(source.read_text(encoding="utf-8"))
        env["downloaded_at"] = "2026-12-07T06:05:00+00:00"
        env["payload"] = _official(env["payload"], NEWER, lang)
        (newer / "businesses" / source.name).write_text(json.dumps(env), encoding="utf-8")
    nr = runs["nr"]
    runs["nr"] = build.ReusedRun(nr.snapshots, nr.sessions, nr.as_of, newer)
    return runs


def _files(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*.json")}


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> tuple[Path, Path, set[str]]:
    """(Rohdaten, Exportordner, Dateien aus combine), einmal für alle Tests, ohne Netz und ohne
    Datenbank."""
    root = tmp_path_factory.mktemp("durchgehend")
    raw, out = root / "raw" / "parl_ws", root / "web"
    runs = _raw_data(raw)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(build, "RAW", raw.parent)
        mp.setattr(build.transform, "write_clean", lambda *a: None)
        for slug, reuse in runs.items():
            build.build_legislature(council(slug), 52, load_rules(), out, reuse=reuse)
    before = _files(out)
    _combine(out)
    return raw, out, _files(out) - before


def _errors(findings) -> list[tuple[str, str, str]]:
    return [(f.code, f.where, f.message) for f in findings.errors()]


def _load(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding="utf-8"))


def _kind(name: str) -> str:
    """Dateiart: «stories-9999.json» -> stories, «businesses/1.json» -> businesses."""
    return re.split(r"[-/]", name)[0]


def test_pipeline_combine_and_checks_agree(built):
    raw, out, derived = built
    findings, meta = run([out], raw, None)
    assert findings.ok, _errors(findings)[:10]
    # Übersprungenes meldet checks/ als Warnung oder Hinweis (checks_skipped, combined_absent …).
    # Erlaubt sind nur: Referenzfälle ohne Kontrolle von Hand, Seiten und Vakanz der Testdaten,
    # Felder, die compare.py nicht kennt.
    assert findings.codes("warning") <= {"case_unchecked", "display_order_sides"}
    assert findings.codes("info") <= {"vacancy", "not_recomputed"}
    unknown = {f.where.split(": ")[1] for f in findings.items if f.code == "not_recomputed"}
    assert unknown <= {"lastVoteAt", "topicFieldStats", "topicFields", "updates"}

    # Jeder Bericht hat eine Zusammenfassung aus den Rohdaten (ohne sie fehlen votes und counted)
    ids = {f"{c}-{x}" for c in OFFSET for x in (9998, 9999, "leg52")}
    topics = {f"{c}-leg52-t{t}" for c in OFFSET for keys in TOPICS.values() for t in keys}
    totals = {rid: _load(out, f"{rid}.json")["totals"] for rid in ids | topics}
    assert {r["id"]: (r.get("votes"), r.get("counted")) for r in meta["reports"]} == {
        rid: (t["votes"], t["counted"]) for rid, t in totals.items()
    }
    # Gelesen: alle vier Snapshots der Sessionen und die neuere Fassung des offenen Geschäfts
    assert {f"{name}/session.json" for name in SNAPSHOT.values()} <= set(meta["raw_files"])
    assert any(OPEN_SNAPSHOT in name for name in meta["raw_files"])

    # Jede Datei aus combine gefunden. meta zählt nur; dass geprüft wird, zeigen die Gegenproben
    (checked,) = meta["combined"]
    count = {kind: sum(_kind(n) == kind for n in derived) for kind in map(_kind, derived)}
    assert checked["sessions"] == count["session"] == 2
    assert checked["shards"] == count["businesses"] == 64
    assert checked["stands"] == count["stand"] == 2
    assert checked["open"] == 2
    for kind in ("search", "stories"):
        assert set(checked[kind]) == {n for n in derived if _kind(n) == kind} != set()


def test_derived_files_have_content(built):
    """Kontrolle der Testdaten: Leere Listen wären auch ohne richtige Rechnung gleich."""
    _, out, _ = built
    session = _load(out, "session-9999.json")
    assert session["businesses"] == {"total": 5, "both": 5}
    assert session["finals"] and session["topicFields"]
    stories = _load(out, "stories-9999.json")
    cards = {c["type"] for s in stories["stacks"] for c in s["cards"]}
    assert {"overview", "decision", "pattern"} <= cards
    # Regeln ab 0.20.0: Stapel für Tag, Woche und Session, im Herbst mit Schlussentscheiden
    assert [s["id"] for s in stories["stacks"]][3:] == ["week-1", "sofar"]
    assert {c["type"] for c in _story_stack(stories, "sofar")["cards"]} == {
        "overview", "decision", "alsoDecided", "pattern"}  # fmt: skip
    autumn = _story_stack(_load(out, "stories-9998.json"), "week-1")
    finals = _story_card(autumn, "finals")
    assert finals["summary"] == {"adopted": 1, "rejected": 0, "pending": 1}
    # Geschäft 2: Schlussabstimmung ohne Ja-Bedeutung, der Kandidat besteht nur dank dem
    # amtlichen Beschluss: class null, pending. Geschäft 3: Der SR hat am Tag der
    # Schlussabstimmung amtlich «Zustimmung»; in finals zählt die Abstimmung: adopted
    assert [(x["businessId"], x["result"],
             {c: (v["basis"], v["class"]) for c, v in x["councils"].items()})
            for x in finals["items"]] == [
        (2, "pending", {"nr": ("vote", None)}),
        (3, "adopted", {"nr": ("vote", "adopted"), "sr": ("vote", "adopted")}),
    ]  # fmt: skip
    # Geschäft 3 steht einmal als Karte der Woche, mit der spätesten massgeblichen Abstimmung
    # (Schlussabstimmung vom 9.9., gleich viele Punkte in beiden Räten: NR), nicht mit der
    # Gesamtabstimmung vom 8.9.; der Stand nennt den amtlichen Beschluss des SR
    (card,) = [c for c in autumn["cards"] if c["type"] == "decision"]
    assert (card["council"], card["businessId"], card["date"], card["basis"], card["class"]) == (
        "nr", 3, "2026-09-09", "vote", "adopted")  # fmt: skip
    assert card["vote"]["voteType"] == "final"
    assert card["status"] == {"class": "agreed", "council": "sr", "date": "2026-09-09",
                              "nextStep": "agreed"}  # fmt: skip
    # Nachschärfung vom 30.12.2026: finals auch im Tagesstapel, nach den Entscheiden. Für die
    # Karte des SR vom 9.9. (amtlich «Zustimmung») gilt result des Eintrags
    day = _story_stack(_load(out, "stories-9998.json"), "2026-09-09")
    assert [(c["type"], c["scope"]) for c in day["cards"]] == [
        ("overview", "day"), ("decision", "day"), ("decision", "day"), ("finals", "day"),
        ("pattern", "sofar")]  # fmt: skip
    assert [(x["businessId"], x["result"]) for x in _story_card(day, "finals")["items"]] == [
        (3, "adopted")]  # fmt: skip
    assert (_story_card(day, "decision", 1)["council"],
            _story_card(day, "decision", 1)["class"]) == ("sr", "agreed")  # fmt: skip
    # initiativeDecree in jeder Karte decision und jedem Eintrag: nach dem Titel des Entwurfs,
    # Vorstoss und Gegenentwurf false
    decrees = set()
    for name in ("stories-9998.json", "stories-9999.json"):
        for stack in _load(out, name)["stacks"]:
            for c in stack["cards"]:
                entries = [c] if c["type"] == "decision" else c.get("items") or []
                decrees |= {(x["businessId"], x["initiativeDecree"]) for x in entries}
    assert decrees == {(b, INITIATIVE_DECREE[b]) for b in (1, 2, 3, 4)}
    states = {
        b: [(e["state"], e["reason"]) for e in entry["stand"]]
        for b, entry in _load(out, "stand-9999.json")["businesses"].items()
    }
    # Geschäft 1 nach der neueren Fassung: Der Ständerat hat eine Differenz beschlossen
    assert states == {"1": [("open", "difference")], "2": [("mandate", "accepted")],
                      "3": [("decided", "finalAccepted")], "4": [("open", "rejectedOnce")],
                      "5": []}  # fmt: skip


def _bump(obj: dict, key: str) -> None:
    obj[key] += 1


def _story_stack(doc: dict, sid: str) -> dict:
    return next(s for s in doc["stacks"] if s["id"] == sid)


def _story_card(stack: dict, kind: str, n: int = 0) -> dict:
    return [c for c in stack["cards"] if c["type"] == kind][n]


def _story_vote(doc: dict) -> dict:
    """Abstimmung der ersten Entscheidkarte."""
    return next(c["vote"] for s in doc["stacks"] for c in s["cards"] if c["type"] == "decision")


# Datei aus combine -> (eine Zahl um 1 verfälscht, erwartete Kennungen)
FALSIFIED = {
    "session-9999.json": (
        lambda d: _bump(d["councils"]["sr"]["totals"], "counted"), {"session_both_mismatch"}),
    "legislature-52.json": (
        lambda d: _bump(d["councils"]["nr"]["totals"], "votes"), {"legislature_both_mismatch"}),
    "businesses/3.json": (
        lambda d: _bump(d["businesses"]["3"]["stations"][0]["votes"][0]["result"], "yes"),
        {"business_shard_mismatch"}),
    "search-fr.json": (
        lambda d: _bump(d["businesses"][0][d["columns"].index("votes")], "sr-9998"),
        {"search_mismatch", "search_totals"}),
    "stories-9999.json": (
        lambda d: _bump(_story_vote(d)["result"], "yes"), {"stories_mismatch"}),
    "stand-9999.json": (
        lambda d: _bump(d["businesses"]["1"]["stand"][0], "number"), {"stand_mismatch"}),
}  # fmt: skip
# Dasselbe für Dateien aus build, die checks/ mit den Berichten vergleicht
FALSIFIED_BUILD = {
    "index-nr.json": (
        lambda d: _bump(d["legislatures"][0]["sessions"][0], "counted"), {"index_mismatch"}),
    "nr-9999.head.json": (lambda d: _bump(d["totals"], "counted"), {"head_mismatch"}),
}  # fmt: skip


def test_every_derived_kind_is_falsified(built):
    """Eine neue Dateiart aus combine braucht hier eine Gegenprobe."""
    _, _, derived = built
    assert set(FALSIFIED) <= derived
    assert set(map(_kind, FALSIFIED)) == set(map(_kind, derived))


def _falsify(path: Path, change) -> None:
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text)
    # Format wie geschrieben: Nur der Wert ist falsch, nicht die Einrückung
    style = {"indent": 1} if "\n" in text else {"separators": (",", ":")}
    assert json.dumps(doc, ensure_ascii=False, **style) == text
    change(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False, **style), encoding="utf-8")


@pytest.mark.parametrize("name", sorted(FALSIFIED | FALSIFIED_BUILD))
def test_falsified_number_is_reported(built, tmp_path, name):
    _, out, _ = built
    folder = tmp_path / "web"
    shutil.copytree(out, folder)
    change, codes = (FALSIFIED | FALSIFIED_BUILD)[name]
    _falsify(folder / name, change)
    findings, _ = run([folder], None, None)
    errors = _errors(findings)
    # Genau diese Befunde, nur an der verfälschten Datei
    assert {code for code, _, _ in errors} == codes, errors[:10]
    assert all(where.startswith(name) for _, where, _ in errors), errors[:10]


def _falsify_winter_stories(doc: dict) -> None:
    week, session = _story_stack(doc, "week-1"), _story_stack(doc, "sofar")
    _bump(week, "week")
    _bump(_story_card(week, "overview"), "decided")
    _story_card(week, "decision", 1)["status"]["nextStep"] = None
    _bump(_story_card(session, "overview")["councils"]["sr"], "votes")
    _story_card(session, "alsoDecided")["items"][0]["date"] = "2026-12-01"
    # initiativeDecree: Geschäft 1 (Beschluss zur Initiative) false, Vorstoss 2 true
    _story_card(week, "decision", 1)["initiativeDecree"] = False
    _story_card(session, "alsoDecided")["items"][0]["initiativeDecree"] = True


def _falsify_autumn_stories(doc: dict) -> None:
    week, session = _story_stack(doc, "week-1"), _story_stack(doc, "sofar")
    _bump(_story_card(week, "finals")["summary"], "pending")
    # Werte der Regel vor der Nachschärfung: Klasse und basis des amtlichen Beschlusses,
    # eine Klasse, wo die Schlussabstimmung keine ergibt
    items = _story_card(week, "finals")["items"]
    items[1]["councils"]["sr"] |= {"basis": "official", "class": "agreed"}
    items[0]["councils"]["nr"]["class"] = "adopted"
    _story_card(week, "decision")["date"] = "2026-09-08"
    _story_card(session, "finals")["items"][0]["result"] = "adopted"
    del _story_card(session, "finals")["items"][1]
    # finals im Tagesstapel: Ergebnis, Beschluss zur Initiative (Treffer nur fr), fehlende Karte
    day = _story_stack(doc, "2026-09-09")
    _story_card(day, "finals")["items"][0]["result"] = "pending"
    _story_card(week, "finals")["items"][1]["initiativeDecree"] = False
    earlier = _story_stack(doc, "2026-09-08")
    earlier["cards"] = [c for c in earlier["cards"] if c["type"] != "finals"]


# Datei -> (Änderung, Orte der Befunde). Stapel über mehrere Tage, finals im Tagesstapel und
# initiativeDecree, Regeln ab 0.20.0.
FALSIFIED_STORIES = {
    "stories-9999.json": (_falsify_winter_stories, {
        ("stories_mismatch", "stacks[week-1].week"),
        ("stories_mismatch", "stacks[week-1].cards[overview/week].decided"),
        ("stories_mismatch", "stacks[week-1].cards[decision/week/nr/1/1].status.nextStep"),
        ("stories_mismatch", "stacks[sofar].cards[overview/sofar].councils.sr.votes"),
        ("stories_mismatch", "stacks[sofar].cards[alsoDecided/sofar].items[sr/2/1].date"),
        ("stories_mismatch", "stacks[week-1].cards[decision/week/nr/1/1].initiativeDecree"),
        ("stories_mismatch",
         "stacks[sofar].cards[alsoDecided/sofar].items[sr/2/1].initiativeDecree"),
    }),
    "stories-9998.json": (_falsify_autumn_stories, {
        ("stories_mismatch", "stacks[week-1].cards[finals/week].summary.pending"),
        ("stories_mismatch", "stacks[week-1].cards[finals/week].items[3/1].councils.sr.basis"),
        ("stories_mismatch", "stacks[week-1].cards[finals/week].items[3/1].councils.sr.class"),
        ("stories_mismatch", "stacks[week-1].cards[finals/week].items[2/1].councils.nr.class"),
        ("stories_mismatch", "stacks[week-1].cards[decision/week/nr/3/1].date"),
        ("stories_mismatch", "stacks[sofar].cards[finals/sofar].items[2/1].result"),
        ("stories_items", "stacks[sofar].cards[finals/sofar].items"),
        ("stories_mismatch", "stacks[2026-09-09].cards[finals/day].items[3/1].result"),
        ("stories_mismatch", "stacks[week-1].cards[finals/week].items[3/1].initiativeDecree"),
        ("stories_cards", "stacks[2026-09-08].cards"),
    }),
}  # fmt: skip


def test_falsified_week_and_session_stories_are_reported(built, tmp_path):
    """Jede Karte der Wochen- und Sessionsstapel aus combine, dazu finals im Tagesstapel und
    initiativeDecree: ein falscher Wert, ein Befund an genau dieser Stelle, sonst keiner."""
    _, out, _ = built
    folder = tmp_path / "web"
    shutil.copytree(out, folder)
    for name, (change, _) in FALSIFIED_STORIES.items():
        _falsify(folder / name, change)
    findings, _ = run([folder], None, None)
    got = {(f.code, f.where) for f in findings.errors()}
    expected = {(code, f"{name}: {where}") for name, (_, hits) in FALSIFIED_STORIES.items()
                for code, where in hits}  # fmt: skip
    assert got == expected


def _lower_variance(doc: dict) -> None:
    doc["axis"]["explainedVariance"] -= 0.1


def _rename_draft(doc: dict) -> None:
    doc["businesses"]["3"]["drafts"][0]["title"]["de"] += " (falsch)"


def _rename_status(doc: dict) -> None:
    doc["businesses"]["1"]["status"]["de"] += " (falsch)"


# (Dateien, Änderung, Prüfung, Kennung, Ort des Befunds). Die Kopfdatei trägt denselben Wert.
FALSIFIED_RAW = [
    (["nr-9999.json", "nr-9999.head.json"], _lower_variance,
     ("P2", "mismatch", "nr-9999: axis.explainedVariance")),
    (["nr-9999.json", "nr-9999.head.json"], lambda d: _bump(d["patterns"]["other"], "maxCount"),
     ("P2", "patterns", "nr-9999: patterns.other.maxCount")),
    (["nr-9999.json"], _rename_draft, ("P1", "drafts_mismatch", "nr-9999: ")),
    (["nr-leg52-open.json"], _rename_status, ("P1", "open_mismatch", "nr-leg52-open.json: ")),
]  # fmt: skip


def test_falsified_reports_are_found_only_with_raw_data(built, tmp_path):
    """Falsch schon vor combine: Alle Dateien passen zueinander, nur die Rohdaten widersprechen."""
    raw, out, derived = built
    folder = tmp_path / "web"
    shutil.copytree(out, folder)
    for names, change, _ in FALSIFIED_RAW:
        for name in names:
            _falsify(folder / name, change)
    for name in derived:
        (folder / name).unlink()
    _combine(folder)
    findings, _ = run([folder], None, None)
    assert findings.ok, _errors(findings)[:10]
    findings, _ = run([folder], raw, None)
    got = [(f.check, f.code, f.where) for f in findings.errors()]
    # Jede Verfälschung gefunden (genau ein Befund) und nichts anderes
    assert len(got) == len(FALSIFIED_RAW), got[:10]
    for _, _, (check, code, where) in FALSIFIED_RAW:
        assert any(g[:2] == (check, code) and g[2].startswith(where) for g in got), got[:10]
