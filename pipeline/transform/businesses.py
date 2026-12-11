"""Geschäfte (ws.parl.ch /businesses) -> amtliche Angaben für den Geschäftskontext.

Übernommen werden nur amtliche Felder: Titel, Typ, Sachbereiche, federführendes
Departement und Kommission, Urheberschaft, Status, Zusammenfassung und Link auf die
Botschaft. Von Ratsmitgliedern als Urheber bleiben nur Rat und Fraktion, nie der Name.
"""

import json
from pathlib import Path

import polars as pl

from ..councils import council_code
from .parl_ws import ValidationError

LANGS = ("de", "fr", "it")
FEDERAL_COUNCIL_TYPES = {"GESCHAEFTDESBUNDESRA"}
MESSAGE_REFERENCE = "1331001"  # Stammdaten 133: «Beratungsgegenstand / Entwurf» (Botschaft)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["payload"]


def _inner(item: dict, key: str) -> dict:
    """Einträge kommen als {key: {...}} oder direkt als Objekt."""
    value = item.get(key)
    return value if isinstance(value, dict) else item


def _author(b: dict) -> dict:
    authors = b.get("authors") or {}
    members = authors.get("assemblyMembers") or []
    organs = authors.get("organ") or []
    if members:
        m = members[0]
        return {
            "author_kind": "member",
            "author_label": None,
            "author_council": council_code(m.get("council")),
            "author_group": (m.get("parliamentaryGroup") or {}).get("code"),
        }
    if organs:
        o = _inner(organs[0], "organ")
        return {
            "author_kind": "committee",
            "author_label": o.get("name"),
            "author_council": council_code(o.get("council")),
            "author_group": None,
        }
    if authors.get("canton"):
        canton = authors["canton"]
        label = canton.get("name") if isinstance(canton, dict) else str(canton)
        return {
            "author_kind": "canton",
            "author_label": label,
            "author_council": None,
            "author_group": None,
        }
    if (b.get("type") or {}).get("key") in FEDERAL_COUNCIL_TYPES:
        return {
            "author_kind": "federal_council",
            "author_label": None,
            "author_council": None,
            "author_group": None,
        }
    return {
        "author_kind": "other" if authors.get("petitioner") else None,
        "author_label": None,
        "author_council": None,
        "author_group": None,
    }


def _parse(b: dict, lang: str) -> tuple[dict, list[dict], list[dict], list[dict]]:
    drafts = b.get("drafts") or []
    authorities, committees = [], []
    for d in drafts:
        for item in d.get("competentAuthorities") or []:
            a = _inner(item, "authority")
            if a.get("name"):
                authorities.append(a)
        for item in d.get("competentOrgans") or []:
            o = _inner(item, "organ")
            # Rolle (Stammdaten 128: federführend, Mitbericht) und Ende stehen beim
            # äusseren Eintrag, nicht beim Organ.
            outer = item if o is not item else {}
            if o.get("name"):
                committees.append(
                    {
                        "business_id": b["id"],
                        "lang": lang,
                        "council": council_code(o.get("council")),
                        "name": o["name"],
                        "abbreviation": o.get("shortName") or o.get("abbreviation"),
                        "organ_id": o.get("id"),
                        "role": (outer.get("type") or {}).get("key"),
                        "ended": outer.get("end") is not None,
                    }
                )
    message_url = next(
        (
            r.get("link")
            for d in drafts
            for r in ((d.get("texts") or {}).get("references") or [])
            if (r.get("type") or {}).get("key") == MESSAGE_REFERENCE and r.get("link")
        ),
        None,
    )
    status = b.get("currentStatus") or {}
    summary = b.get("businessSummary") or {}
    text = {
        "business_id": b["id"],
        "lang": lang,
        "title": b.get("title"),
        "type_name": (b.get("type") or {}).get("name"),
        "type_abbr": (b.get("type") or {}).get("abbreviation"),
        "status_name": status.get("name"),
        "summary_html": summary.get("initialSituation") or None,
        "authority": authorities[0]["name"] if authorities else None,
        "message_url": message_url,
        "author_label": _author(b)["author_label"],
    }
    topics, topic_names = [], []
    for t in (b.get("indexing") or {}).get("topics") or []:
        topic = t.get("topic") or {}
        if topic.get("key"):
            topics.append({"business_id": b["id"], "topic_key": topic["key"]})
            topic_names.append({"topic_key": topic["key"], "lang": lang, "name": topic["name"]})
    return text, topics, topic_names, committees


def load_businesses(folder: Path, business_ids: set[int]) -> dict[str, pl.DataFrame]:
    """Liest die Geschäfte eines Snapshots. Jedes Geschäft muss in de, fr und it vorliegen.

    Ältere Snapshots ohne Ordner businesses/ ergeben leere Tabellen.
    """
    if not (folder / "businesses").is_dir():
        business_ids = set()
    base_rows, text_rows, topic_rows, name_rows, committee_rows = [], [], [], [], []
    for bid in sorted(business_ids):
        for lang in LANGS:
            path = folder / "businesses" / f"{bid}_{lang}.json"
            if not path.exists():
                raise ValidationError(f"Geschäft {bid} fehlt in {lang}")
            b = _read(path)
            if b.get("id") != bid:
                raise ValidationError(f"Geschäft {bid} in {lang}: andere ID {b.get('id')}")
            text, topics, names, committees = _parse(b, lang)
            text_rows.append(text)
            name_rows += names
            committee_rows += committees
            if lang == "de":
                topic_rows += topics
                author = _author(b)
                base_rows.append(
                    {
                        "business_id": bid,
                        "number": b.get("number"),
                        "type_key": (b.get("type") or {}).get("key"),
                        "status_key": (b.get("currentStatus") or {}).get("key"),
                        "author_kind": author["author_kind"],
                        "author_council": author["author_council"],
                        "author_group": author["author_group"],
                    }
                )
    for lang in LANGS:
        path = folder / f"topics_{lang}.json"
        if path.exists():
            for t in _read(path)["content"]:
                if t.get("key") and t.get("name"):
                    name_rows.append({"topic_key": t["key"], "lang": lang, "name": t["name"]})

    def frame(rows: list[dict], schema: dict) -> pl.DataFrame:
        return pl.DataFrame(rows, schema=schema) if rows else pl.DataFrame(schema=schema)

    s = pl.String
    return {
        "businesses": frame(
            base_rows,
            {
                "business_id": pl.Int64,
                "number": s,
                "type_key": s,
                "status_key": s,
                "author_kind": s,
                "author_council": s,
                "author_group": s,
            },
        ),
        "business_texts": frame(
            text_rows,
            {
                "business_id": pl.Int64,
                "lang": s,
                "title": s,
                "type_name": s,
                "type_abbr": s,
                "status_name": s,
                "summary_html": s,
                "authority": s,
                "message_url": s,
                "author_label": s,
            },
        ),
        "business_topics": frame(topic_rows, {"business_id": pl.Int64, "topic_key": s}).unique(),
        "topic_names": frame(name_rows, {"topic_key": s, "lang": s, "name": s})
        .unique(["topic_key", "lang"], keep="first")
        .sort(["topic_key", "lang"]),
        "business_committees": frame(
            committee_rows,
            {
                "business_id": pl.Int64,
                "lang": s,
                "council": s,
                "name": s,
                "abbreviation": s,
                "organ_id": pl.Int64,
                "role": s,
                "ended": pl.Boolean,
            },
        )
        .unique()
        .sort(["business_id", "lang", "organ_id", "name"], nulls_last=True),
    }
