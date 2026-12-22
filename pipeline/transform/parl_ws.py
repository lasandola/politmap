"""Rohdaten von ws.parl.ch -> Tabellen des Datenmodells (clean).

Namen der Ratsmitglieder werden nicht übernommen: Der Monitor wertet auf Ebene der
Fraktionen aus, die ID genügt, um Stimmen zuzuordnen.
"""

import json
from pathlib import Path

import duckdb
import polars as pl

from ..councils import Council
from ..sources.parl_ws import session_vote_ids

SCHEMA = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 3  # mit schema.sql erhöhen

# Bedeutung der Tokens gemäss den Texten, die die Schnittstelle mitliefert.
# Unbekannte Tokens brechen die Pipeline ab, statt still falsch zu zählen.
DECISIONS = {
    "+": "yes",
    "-": "no",
    "=": "abstain",
    "0": "absent",  # hat nicht teilgenommen
    "E": "excused",  # entschuldigt
    "P": "president",  # Präsidium, stimmt in der Regel nicht
    # «Anwesend»: im Saal, aber keine Stimme abgegeben (Ständerat, z. B. Wintersession 2025).
    # Zählt wie «nicht teilgenommen» weder für das Resultat noch für Fraktionspositionen.
    "X": "present",
}
PRESENT = ("yes", "no", "abstain")
# Fraktionslose sind keine Fraktion. Ihre Stimmen zählen fürs Resultat, aber nie für
# Fraktionspositionen, Geschlossenheit, Übereinstimmung oder Achse: Das wäre die
# Auswertung einzelner, identifizierbarer Personen.
NO_GROUP = "FRAKTIONSLOS"
SESSION_FIELDS = ("id", "name", "legislature", "start", "end")


class ValidationError(Exception):
    pass


class NoVotes(ValidationError):
    """Die Session hat in diesem Rat (noch) keine Abstimmungen, z. B. Sondersession des
    anderen Rats oder erster Sessionstag vor der ersten Abstimmung."""


def _key(value) -> str | None:
    """Stammdaten kommen als Objekt mit key oder als einfacher Wert."""
    if isinstance(value, dict):
        return value.get("key") or value.get("name")
    return None if value is None else str(value)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _vote_ids(folder: Path, council: Council, session: dict) -> list[int]:
    """Abstimmungen, die zur Session gehören.

    Nationalrat: alle Abstimmungen, die die Schnittstelle unter der Session führt.
    Ständerat: aus dem Verzeichnis aller Abstimmungen, über das Datum zugeordnet.
    """
    if council.api == "nc":
        ids = []
        files = sorted(folder.glob("votes_de_p*.json"))
        if not files:  # auch ohne Abstimmungen liegt die (leere) erste Seite da
            raise ValidationError(f"Keine Rohdaten in {folder}")
        for f in files:
            for v in _read(f)["payload"]["content"]:
                if (v.get("session") or {}).get("id") != session["id"]:
                    raise ValidationError(f"Abstimmung {v['id']} gehört nicht zur Session")
                ids.append(v["id"])
        return ids
    index = [
        v for f in sorted(folder.glob("index_p*.json")) for v in _read(f)["payload"]["content"]
    ]
    if not index:
        raise ValidationError(f"Verzeichnis der Abstimmungen fehlt in {folder}")
    return session_vote_ids(index, session)


def _session_votes(folder: Path, lang: str, vote_ids: set[int]) -> list[dict]:
    """Abstimmungen der Session in einer Sprache. Jede muss genau einmal vorkommen."""
    found = [
        v
        for f in sorted(folder.glob(f"votes_{lang}_p*.json"))
        for v in _read(f)["payload"]["content"]
        if v["id"] in vote_ids
    ]
    ids = [v["id"] for v in found]
    if len(ids) != len(set(ids)) or set(ids) != vote_ids:
        missing = sorted(vote_ids - set(ids))[:10]
        raise ValidationError(f"Abstimmungen in {lang} unvollständig oder doppelt: {missing}")
    return found


def load_session(folder: Path, council: Council) -> dict[str, pl.DataFrame]:
    session_env = _read(folder / "session.json")
    session = session_env["payload"]
    vote_ids = set(_vote_ids(folder, council, session))
    vote_files = sorted(folder.glob("votes_de_p*.json"))
    voting_files = sorted((folder / "votings").glob("*.json"))
    if not vote_ids:
        raise NoVotes(f"Keine Abstimmungen in {folder}")
    if not vote_files or not voting_files:
        raise ValidationError(f"Keine Rohdaten in {folder}")

    # Downloadzeitpunkt = letzter Abruf dieser Session (wie in types.ts und methode.md).
    downloaded = max(_read(f)["downloaded_at"] for f in vote_files + voting_files)

    vote_rows = []
    for v in _session_votes(folder, "de", vote_ids):
        business = v.get("business") or {}
        vote_rows.append(
            {
                "vote_id": v["id"],
                "council": council.code,
                "session_id": session["id"],
                "legislature": session["legislature"],
                "date": v["start"],
                "subject": v.get("subject"),
                "meaning_yes": v.get("meaningYes"),
                "meaning_no": v.get("meaningNo"),
                "business_id": business.get("id"),
                "business_number": business.get("number"),
                "business_title": business.get("title"),
                "business_type": (business.get("type") or {}).get("abbreviation"),
                "draft_title": (v.get("draft") or {}).get("title"),
                "draft_number": _draft_number(v.get("draft")),
                "result": json.dumps(v.get("result") or {}, sort_keys=True),
            }
        )

    ballot_rows = []
    token_texts: dict[str, set[str]] = {}
    for f in voting_files:
        for b in _read(f)["payload"]["content"]:
            token = b["decision"]["token"]
            token_texts.setdefault(token, set()).add(b["decision"]["text"])
            member = b["assemblyMember"]
            group = member.get("parliamentaryGroup") or {}
            ballot_rows.append(
                {
                    "council": council.code,
                    "vote_id": b["vote"]["id"],
                    "member_id": member["id"],
                    "token": token,
                    "group_code": group.get("code"),
                    "in_group": group.get("code") not in (None, NO_GROUP),
                    "group_name": group.get("name"),
                    "party": (member.get("party") or {}).get("shortName"),
                    "canton": (member.get("canton") or {}).get("abbreviation"),
                }
            )

    unknown = set(token_texts) - set(DECISIONS)
    if unknown:
        raise ValidationError(f"Unbekannte Stimm-Tokens: {sorted(unknown)} {token_texts}")

    votes = pl.DataFrame(vote_rows).with_columns(
        pl.col("date").str.to_datetime(), pl.lit(downloaded).alias("downloaded_at")
    )
    ballots = pl.DataFrame(ballot_rows).with_columns(
        pl.col("token").replace_strict(DECISIONS).alias("decision")
    )
    validate(votes, ballots, council.seats)
    texts = load_texts(folder, vote_ids)
    from .businesses import load_businesses  # hier, sonst zirkulärer Import

    business_ids = {int(b) for b in votes["business_id"].drop_nulls()}
    texts |= load_businesses(folder, business_ids)
    titles = [{"lang": "de", "title": session["name"]}]
    for lang in ("fr", "it"):
        localized = _read(folder / f"session_{lang}.json")["payload"]
        if localized["id"] != session["id"]:
            raise ValidationError(f"Session in {lang} weicht ab")
        titles.append({"lang": lang, "title": localized["name"]})
    return {
        **texts,
        "session_titles": pl.DataFrame(titles),
        "session": pl.DataFrame(
            [
                {
                    **{k: session[k] for k in SESSION_FIELDS},
                    "council": council.code,
                    "type": _key(session.get("type")),
                }
            ]
        ),
        "votes": votes,
        "ballots": ballots,
        "token_texts": pl.DataFrame(
            [{"token": t, "texts": " | ".join(sorted(x))} for t, x in sorted(token_texts.items())]
        ),
    }


def _draft_number(draft: dict | None) -> str | None:
    number = (draft or {}).get("number")
    return None if number is None else str(number)


def load_texts(folder: Path, vote_ids: set[int]) -> dict[str, pl.DataFrame]:
    """Texte pro Sprache: Abstimmungen (Gegenstand, Bedeutung, Geschäft) und Fraktionen."""
    vote_rows, group_rows = [], []
    for lang in ("de", "fr", "it"):
        for v in _session_votes(folder, lang, vote_ids):
            business = v.get("business") or {}
            vote_rows.append(
                {
                    "vote_id": v["id"],
                    "lang": lang,
                    "subject": v.get("subject"),
                    "meaning_yes": v.get("meaningYes"),
                    "meaning_no": v.get("meaningNo"),
                    "business_title": business.get("title"),
                    "business_type": (business.get("type") or {}).get("name"),
                    # Entwurf (Vorlage) eines Geschäfts: unterscheidet mehrere
                    # Gesamtabstimmungen zum selben Geschäft
                    "draft_title": (v.get("draft") or {}).get("title"),
                }
            )
        pattern = "votings/*.json" if lang == "de" else f"groupnames_{lang}_p*.json"
        files = sorted(folder.glob(pattern))[:1] if lang == "de" else sorted(folder.glob(pattern))
        for f in files:
            for b in _read(f)["payload"]["content"]:
                g = b["assemblyMember"].get("parliamentaryGroup") or {}
                if g.get("code"):
                    group_rows.append({"group_code": g["code"], "lang": lang, "name": g["name"]})
    return {
        "vote_texts": pl.DataFrame(vote_rows),
        "group_names": pl.DataFrame(group_rows).unique().sort(["group_code", "lang"]),
    }


def validate(votes: pl.DataFrame, ballots: pl.DataFrame, seats: int) -> None:
    """Prüft die Einzelstimmen gegen die Resultate, die die Schnittstelle selbst angibt.

    Pro Abstimmung muss jede Stimme der Zählung entsprechen. Die Zahl der Einzelstimmen
    darf unter der Sitzzahl liegen (vakante Sitze, z. B. 199 im Nationalrat), nie darüber.
    """
    errors = []
    if votes["vote_id"].is_duplicated().any():
        errors.append("Doppelte Abstimmungen")
    if ballots.select(["vote_id", "member_id"]).is_duplicated().any():
        errors.append("Doppelte Einzelstimmen")
    orphan = set(ballots["vote_id"]) - set(votes["vote_id"])
    if orphan:
        errors.append(f"{len(orphan)} Abstimmungen mit Einzelstimmen fehlen in votes")
    missing_group = ballots.filter(
        pl.col("decision").is_in(PRESENT) & pl.col("group_code").is_null()
    )
    if missing_group.height:
        errors.append(f"{missing_group.height} abgegebene Stimmen ohne Fraktion")

    per_vote = ballots.group_by("vote_id").len()
    missing = set(votes["vote_id"]) - set(per_vote["vote_id"])
    if missing:
        errors.append(f"{len(missing)} Abstimmungen ohne Einzelstimmen")
    too_many = per_vote.filter(pl.col("len") > seats)
    if too_many.height:
        errors.append(f"{too_many.height} Abstimmungen mit mehr als {seats} Einzelstimmen")

    counted = ballots.group_by(["vote_id", "token"]).len()
    for row in votes.select(["vote_id", "result"]).iter_rows(named=True):
        expected = {k: v for k, v in json.loads(row["result"]).items() if v}
        actual = {
            r["token"]: r["len"]
            for r in counted.filter(pl.col("vote_id") == row["vote_id"]).iter_rows(named=True)
        }
        if expected != actual:
            errors.append(f"Abstimmung {row['vote_id']}: Resultat {expected} ≠ gezählt {actual}")
            if len(errors) > 20:
                break
    if errors:
        raise ValidationError("\n".join(errors))


def _check_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Bricht ab, wenn die Datenbank ein älteres Schema hat.

    Die Datenbank ist abgeleitet und lässt sich jederzeit aus data/raw neu aufbauen.
    Darum wird nicht migriert: Datei löschen und neu laden.
    """
    tables = {
        r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()
    }
    if "vote" not in tables:
        return
    version = (
        con.execute("SELECT max(version) FROM schema_version").fetchone()[0]
        if "schema_version" in tables
        else None
    )
    if version != SCHEMA_VERSION:
        raise RuntimeError(
            f"Datenbank hat Schema {version}, erwartet {SCHEMA_VERSION}. "
            "Die Datei data/monitor.duckdb löschen und die Sessionen neu laden."
        )


def write_clean(tables: dict[str, pl.DataFrame], target: Path, db: Path) -> None:
    """Schreibt die Tabellen als Parquet und lädt sie in DuckDB gemäss schema.sql.

    Das Laden in das feste Schema prüft zugleich Typen, Pflichtfelder und Schlüssel.
    """
    target.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.write_parquet(target / f"{name}.parquet")

    votes = tables["votes"]  # noqa: F841 (von DuckDB per Name gelesen)
    ballots = tables["ballots"]  # noqa: F841
    session_id = int(tables["session"]["id"][0])
    council = str(tables["session"]["council"][0])
    db.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db)) as con:
        _check_schema(con)
        con.execute(SCHEMA.read_text(encoding="utf-8"))
        con.execute("BEGIN TRANSACTION")
        try:
            con.execute(
                "DELETE FROM ballot WHERE council = ? AND vote_id IN "
                "(SELECT vote_id FROM vote WHERE council = ? AND session_id = ?)",
                [council, council, session_id],
            )
            con.execute(
                "DELETE FROM vote WHERE council = ? AND session_id = ?", [council, session_id]
            )
            con.execute(
                "INSERT INTO vote BY NAME "
                "SELECT * EXCLUDE (date), date::TIMESTAMP AS date FROM votes"
            )
            con.execute("INSERT INTO ballot BY NAME SELECT * EXCLUDE (group_name) FROM ballots")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise


def group_seats(ballots: pl.DataFrame) -> pl.DataFrame:
    """Sitze pro Fraktion: Zahl der verschiedenen Mitglieder in der Session."""
    return (
        ballots.group_by("group_code")
        .agg(seats=pl.col("member_id").n_unique(), name=pl.col("group_name").first())
        .sort("seats", descending=True)
    )
