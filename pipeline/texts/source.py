"""Quelltexte der Geschäfte aus den Rohdaten (raw/parl_ws/<rat>/session_<id>/<Abruf>/).

Liest nur, verändert nie etwas. Aus dem amtlichen HTML wird reiner Text für das Modell;
Zitate werden gegen diesen Text geprüft.
"""

import hashlib
import html as htmllib
import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import nh3

from ..paths import RAW

SOURCE = "parl_ws"
BUSINESS_URL = "https://www.parlament.ch/de/ratsbetrieb/suche-curia-vista/geschaeft?AffairId={}"
# Tags, die einen Absatz oder eine Zeile beginnen oder beenden, wie BLOCK_TAGS in checks/texts.py.
# Auch öffnende Tags trennen: Sonst klebt «finanziert:<ol><li>Überwachung» zu
# «finanziert:Überwachung» zusammen, ein Zitat daraus steht nicht im amtlichen Text (17.12.2026).
_BLOCK = re.compile(r"(?i)<\s*/?\s*(?:p|br|div|li|ul|ol|tr|td|th|table|blockquote|h[1-6])\b[^>]*>")


def html_to_text(value: str | None) -> str:
    """Amtliches HTML als Text: Absätze als Zeilen, ohne Markup, Text unverändert."""
    if not value:
        return ""
    marked = _BLOCK.sub("\n", value)
    plain = htmllib.unescape(nh3.clean(marked, tags=set()))
    plain = plain.replace("\xa0", " ").replace("­", "").replace("​", "")
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in plain.split("\n"))
    return "\n".join(line for line in lines if line)


def normalize(text: str) -> str:
    """Vergleichsform für Zitate: nur Leerraum, Apostrophe, Anführungszeichen, Bindestriche.

    Buchstaben, Zahlen und Satzzeichen sonst bleiben gleich. Ein Zitat gilt als gefunden,
    wenn seine Vergleichsform in der Vergleichsform des Quellfelds steht.
    """
    s = unicodedata.normalize("NFC", text)
    s = re.sub("[\u00a0\u2000-\u200b\u202f\u205f\u3000\u00ad]", " ", s)
    s = re.sub(r"[’‘`´]", "'", s)
    s = re.sub(r"[«»“”„‹›]", '"', s)
    s = re.sub(r"[‐‑‒–—]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def _get(data: dict, path: str):
    value = data
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _inner(item: dict, key: str) -> dict:
    value = item.get(key)
    return value if isinstance(value, dict) else item


@dataclass
class BusinessSource:
    id: int
    number: str | None
    type_key: str | None
    snapshot: str
    downloaded_at: str
    title: dict[str, str] = field(default_factory=dict)
    type_name: dict[str, str] = field(default_factory=dict)
    author: dict[str, str] = field(default_factory=dict)  # nur Kanton oder Kommission
    fields: dict[str, dict[str, str]] = field(default_factory=dict)  # Sprache -> Feld -> Text
    official_topics: list[str] = field(default_factory=list)
    # Zuständige Behörde (federführendes Departement), amtliche Angabe pro Sprache
    authority: dict[str, str] = field(default_factory=dict)
    # Amtliche Bezeichnungen aus den Rohdaten: Sprache -> (Feld, Schlüssel) -> Begriff
    # (official_terms). Nicht im Fingerabdruck: Sie ändern keine Quelle der Texte.
    terms: dict[str, dict[tuple[str, str], dict]] = field(default_factory=dict)
    # Begriffsliste dieses Geschäfts (glossary.for_source), gesetzt von load_sources
    glossary: list[dict] = field(default_factory=list)

    @property
    def url(self) -> str:
        return BUSINESS_URL.format(self.id)

    def field_names(self, lang: str = "de") -> list[str]:
        return [k for k, v in self.fields.get(lang, {}).items() if v]

    def hash(self) -> str:
        """Fingerabdruck der Quelle. Ändert sich ein Quellfeld, ändert sich der Hash."""
        payload = {
            "fields": self.fields,
            "author": self.author,
            "type": self.type_key,
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _author(b: dict) -> str | None:
    """Kanton oder Kommission als amtliche Angabe. Ratsmitglieder nie mit Namen."""
    authors = b.get("authors") or {}
    canton = authors.get("canton")
    if isinstance(canton, dict) and canton.get("name"):
        return canton["name"]
    organs = authors.get("organ") or []
    if organs and not authors.get("assemblyMembers"):
        return _inner(organs[0], "organ").get("name")
    return None


def _term(name, abbreviation=None) -> dict | None:
    name = " ".join(str(name or "").split())
    if not name:
        return None
    out = {"name": name}
    abbr = " ".join(str(abbreviation or "").split())
    if abbr and abbr != name:
        out["abbreviation"] = abbr
    return out


def official_terms(payload: dict) -> dict[tuple[str, str], dict]:
    """Amtliche Bezeichnungen eines Geschäfts in einer Sprache (Begriffsliste, docs/texte.md).

    (Feld, Schlüssel) -> {"name", "abbreviation"}. Felder: Geschäftstyp (type), Untertyp
    (subType), Antrag des Bundesrats (response.proposal), Urheberschaft (authors.canton,
    authors.organ), zuständige Kommissionen (drafts.competentOrgans.organ) und ihr Rat
    (organ.council), Departemente (drafts.competentAuthorities.authority) und Ämter
    (drafts.competentOffices.office). Personen (z. B. adminAuthor) nie. Ohne Schlüssel oder
    Namen kein Eintrag; kommt ein Schlüssel mehrfach vor, gilt das erste Vorkommen.
    """
    out: dict[tuple[str, str], dict] = {}

    def add(name_of_field: str, key, name, abbreviation=None) -> None:
        if key is None or str(key).strip() == "":
            return
        if term := _term(name, abbreviation):
            out.setdefault((name_of_field, str(key)), term)

    def add_item(name_of_field: str, x: dict, abbreviation: str = "abbreviation") -> None:
        add(name_of_field, x.get("key"), x.get("name"), x.get(abbreviation))

    def organ(o: dict, name_of_field: str) -> None:
        add(name_of_field, o.get("id"), o.get("name"), o.get("shortName"))
        council = o.get("council")
        if isinstance(council, dict):
            add_item("organ.council", council)

    t = payload.get("type") or {}
    add("type", t.get("key"), t.get("name"), t.get("abbreviation"))
    st = payload.get("subType") or {}
    add("subType", st.get("key"), st.get("name"))
    proposal = (payload.get("response") or {}).get("proposal")
    if isinstance(proposal, dict):
        add("response.proposal", proposal.get("key"), proposal.get("name"))
    authors = payload.get("authors") or {}
    canton = authors.get("canton")
    if isinstance(canton, dict):
        add_item("authors.canton", canton)
    for item in authors.get("organ") or []:
        if isinstance(item, dict):
            organ(_inner(item, "organ"), "authors.organ")
    for draft in payload.get("drafts") or []:
        if not isinstance(draft, dict):
            continue
        for item in draft.get("competentOrgans") or []:
            if isinstance(item, dict):
                organ(_inner(item, "organ"), "drafts.competentOrgans.organ")
        for item in draft.get("competentAuthorities") or []:
            x = (item or {}).get("authority") or {}
            add_item("drafts.competentAuthorities.authority", x)
        for item in draft.get("competentOffices") or []:
            x = (item or {}).get("office") or {}
            add_item("drafts.competentOffices.office", x)
    return out


def _authority(payload: dict) -> str | None:
    """Federführendes Departement (competentAuthorities mit leading) des ersten Entwurfs."""
    for draft in payload.get("drafts") or []:
        for item in (draft or {}).get("competentAuthorities") or []:
            x = (item or {}).get("authority") or {}
            if (item or {}).get("leading") and x.get("name"):
                return " ".join(str(x["name"]).split())
    return None


def load_business(
    folder: Path, business_id: int, langs: Iterable[str], fields: dict[str, str]
) -> BusinessSource:
    """Ein Geschäft aus einem Snapshot, in allen Sprachen."""
    src: BusinessSource | None = None
    for lang in langs:
        path = folder / "businesses" / f"{business_id}_{lang}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        b = envelope["payload"]
        if b.get("id") != business_id:
            raise ValueError(f"{path}: andere ID {b.get('id')}")
        if src is None:
            src = BusinessSource(
                id=business_id,
                number=b.get("number"),
                type_key=(b.get("type") or {}).get("key"),
                snapshot=str(folder.relative_to(folder.parents[3])),
                downloaded_at=envelope.get("downloaded_at", ""),
                official_topics=[
                    t["topic"]["key"]
                    for t in (b.get("indexing") or {}).get("topics") or []
                    if (t.get("topic") or {}).get("key")
                ],
            )
        src.title[lang] = (b.get("title") or "").strip()
        src.type_name[lang] = (b.get("type") or {}).get("name") or ""
        if author := _author(b):
            src.author[lang] = author
        if authority := _authority(b):
            src.authority[lang] = authority
        src.terms[lang] = official_terms(b)
        texts = {"title": src.title[lang]}
        for name, path_in_payload in fields.items():
            value = _get(b, path_in_payload)
            texts[name] = html_to_text(value) if isinstance(value, str) else ""
        src.fields[lang] = texts
    if src is None:
        raise ValueError("Keine Sprache angegeben")
    return src


def find_snapshots(raw: Path = RAW) -> list[Path]:
    """Pro Rat und Session der neuste Abruf mit Geschäften (ältere Abrufe haben keine)."""
    found = []
    for session in sorted((raw / SOURCE).glob("*/session_*")):
        stamps = sorted(p for p in session.iterdir() if (p / "businesses").is_dir())
        if stamps:
            found.append(stamps[-1])
    return found


def business_ids(folder: Path) -> list[int]:
    ids = {int(p.name.split("_")[0]) for p in (folder / "businesses").glob("*_de.json")}
    return sorted(ids)


def snapshot_session(folder: Path) -> int | None:
    """Session eines Snapshot-Ordners raw/parl_ws/<rat>/session_<id>/<Abruf>/."""
    m = re.fullmatch(r"session_(\d+)", folder.parent.name)
    return int(m.group(1)) if m else None


def session_business_ids(snapshots: Iterable[Path], session: int) -> set[int] | None:
    """Geschäfte mit Abstimmungen in einer Session, Nationalrat und Ständerat zusammen.

    Ein Snapshot enthält genau die Geschäfte der Abstimmungen seines Rats in seiner Session
    (beim Ständerat über das Datum zugeordnet). None, wenn kein Snapshot der Session da ist.
    """
    folders = [f for f in snapshots if snapshot_session(f) == session]
    if not folders:
        return None
    return {bid for f in folders for bid in business_ids(f)}


def business_terms(
    folder: Path, business_id: int, langs: Iterable[str]
) -> tuple[str, dict[str, dict[tuple[str, str], dict]]]:
    """Downloaddatum und amtliche Bezeichnungen eines Geschäfts, ohne Quelltexte (für die
    Begriffsliste über alle Geschäfte der Snapshots)."""
    stamp = ""
    terms: dict[str, dict[tuple[str, str], dict]] = {}
    for lang in langs:
        path = folder / "businesses" / f"{business_id}_{lang}.json"
        if not path.exists():
            continue
        envelope = json.loads(path.read_text(encoding="utf-8"))
        stamp = stamp or envelope.get("downloaded_at", "")
        terms[lang] = official_terms(envelope.get("payload") or {})
    return stamp, terms


def load_sources(
    snapshots: Iterable[Path],
    langs: Iterable[str],
    fields: dict[str, str],
    ids: set[int] | None = None,
    glossary: bool = True,
) -> dict[int, BusinessSource]:
    """Geschäfte der Snapshots (nur ids, falls angegeben). Kommt ein Geschäft mehrfach vor,
    gilt der neuste Abruf, wie beim Export über mehrere Sessionen (source.hash passt).

    glossary: Begriffsliste aus den amtlichen Bezeichnungen aller Geschäfte der Snapshots
    (auch der nicht gewählten) und config/glossary.yaml; jedes Geschäft erhält seine
    Einträge in src.glossary (glossary.for_source)."""
    langs = list(langs)
    out: dict[int, BusinessSource] = {}
    others: dict[int, tuple[str, dict]] = {}
    for folder in snapshots:
        for bid in business_ids(folder):
            if ids is not None and bid not in ids:
                if glossary:
                    stamp, terms = business_terms(folder, bid, langs)
                    if bid not in others or stamp > others[bid][0]:
                        others[bid] = (stamp, terms)
                continue
            src = load_business(folder, bid, langs, fields)
            if bid not in out or src.downloaded_at > out[bid].downloaded_at:
                out[bid] = src
    if glossary:
        from .glossary import attach  # glossary importiert source

        attach(out, others, langs)
    return out


def member_name_sets(snapshots: Iterable[Path]) -> tuple[set[str], set[str]]:
    """Namen der Ratsmitglieder aus den Einzelstimmen, nur für die Namensprüfung: Nachnamen
    (ohne Leerraum am Rand, mindestens 3 Zeichen) und volle Namen.

    Voller Name wie in der unabhängigen Nachrechnung (docs/texte.md, Regelbasierte Prüfungen):
    «Vorname Nachname» und «Nachname Vorname» aus firstName und lastName jeder Einzelstimme
    (payload.content[].assemblyMember in votings/*.json), beide nicht leer, unverändert, mit
    einem Leerzeichen dazwischen. Die Namen werden nirgends gespeichert. Sie dienen nur dazu,
    Personennamen in KI-Texten zu finden (Regel: keine Namen von Ratsmitgliedern).
    """
    last_names: set[str] = set()
    full_names: set[str] = set()
    for folder in snapshots:
        for path in sorted((folder / "votings").glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))["payload"]
            for item in payload.get("content", []):
                member = item.get("assemblyMember") or {}
                first, last = member.get("firstName"), member.get("lastName")
                stripped = (last or "").strip() if isinstance(last, str) else ""
                if len(stripped) >= 3:
                    last_names.add(stripped)
                if isinstance(first, str) and isinstance(last, str) and first and last:
                    full_names.add(f"{first} {last}")
                    full_names.add(f"{last} {first}")
    return last_names, full_names


def member_names(snapshots: Iterable[Path]) -> set[str]:
    """Nachnamen der Ratsmitglieder aus den Einzelstimmen (member_name_sets)."""
    return member_name_sets(snapshots)[0]
