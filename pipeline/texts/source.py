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
_BLOCK_END = re.compile(r"(?i)<\s*(?:br\s*/?|/p|/h[1-6]|/li|/div|/tr|/td|/blockquote)\s*>")


def html_to_text(value: str | None) -> str:
    """Amtliches HTML als Text: Absätze als Zeilen, ohne Markup, Text unverändert."""
    if not value:
        return ""
    marked = _BLOCK_END.sub("\n", value)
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
    s = re.sub(r"[    ​­]", " ", s)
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


def load_sources(
    snapshots: Iterable[Path],
    langs: Iterable[str],
    fields: dict[str, str],
    ids: set[int] | None = None,
) -> dict[int, BusinessSource]:
    """Geschäfte der Snapshots (nur ids, falls angegeben). Kommt ein Geschäft mehrfach vor,
    gilt der neuste Abruf, wie beim Export über mehrere Sessionen (source.hash passt)."""
    langs = list(langs)
    out: dict[int, BusinessSource] = {}
    for folder in snapshots:
        for bid in business_ids(folder):
            if ids is not None and bid not in ids:
                continue
            src = load_business(folder, bid, langs, fields)
            if bid not in out or src.downloaded_at > out[bid].downloaded_at:
                out[bid] = src
    return out


def member_names(snapshots: Iterable[Path]) -> set[str]:
    """Nachnamen der Ratsmitglieder aus den Einzelstimmen, nur für die Namensprüfung.

    Die Namen werden nirgends gespeichert. Sie dienen nur dazu, Personennamen in
    KI-Texten zu finden (Regel: keine Namen von Ratsmitgliedern).
    """
    names: set[str] = set()
    for folder in snapshots:
        for path in (folder / "votings").glob("*.json"):
            payload = json.loads(path.read_text(encoding="utf-8"))["payload"]
            for item in payload.get("content", []):
                last = ((item.get("assemblyMember") or {}).get("lastName") or "").strip()
                if len(last) >= 3:
                    names.add(last)
    return names
