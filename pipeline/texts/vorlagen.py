"""Kurzbeschrieb Vorlagen: ein Satz pro Vorlage und pro Artikel mit Abstimmung.

Probelauf (docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen»): Ergebnis pro Geschäft eine
JSON- und eine Markdown-Datei im Ordner --out, die Rohantworten unverändert unter <out>/raw/.
Schreibt nie nach content/businesses/.

Inhalte (seit config/texts.yaml 0.23.0, --content, docs/texte.md «Kurzbeschriebe zu
Vorlagen»): zusätzlich übersetzt nach fr und it, geprüft pro Sprache und als
content/vorlagen/<id>.yaml abgelegt; der Export (pipeline/export/texts.py) zeigt daraus nur
die freigegebenen Sätze (sentence_release). Ein Geschäft umfasst alle Sessionen mit
Abstimmungen dazu (ohne --session), Abstimmungen heissen (Rat, Session, Nummer).

Quellen:
- Abstimmungen und Geschäft aus den Rohdaten von ws.parl.ch (data/raw/parl_ws, wie `run`).
- Beratung aus dem Amtlichen Bulletin über den OData-Webservice der Parlamentsdienste
  (ohne Schlüssel): SubjectBusiness -> IdSubject, Transcript pro IdSubject, explizit
  paginiert. Eine Abstimmungszeile (Type 2) nennt in VoteId die Nummer der Abstimmung
  (vote.number in ws.parl.ch, pro Rat), nicht vote.id.
- Anträge (seit config/texts.yaml 0.22.1): der Antragswortlaut (Fahne) im Text der Zeilen des
  Bulletins, regelbasiert herausgeschnitten (vorlagen_probe.motions), mit Bezeichnung
  («Antrag der Minderheit X», «Einzelantrag»), ohne Mitgliederliste. Erste Quelle pro Artikel.
- Entwurf als PDF aus Fedlex (Bundesblatt), Text mit `pdftotext -layout`, daraus die
  Sachüberschriften der Artikel. Fehlt das PDF, geht es ohne weiter.
- Botschaft (seit 0.22.1) als PDF aus Fedlex, daraus der Abschnitt «Übersicht»
  (vorlagen_probe.botschaft): Quelle des Satzes pro Vorlage.

Nie ans Modell: SDA-Meldungen (businessSummary.proceedings), Sprecherfelder der Voten und
Namen im Text (ersetzt durch die Marke aus vorlagen_probe.names.mask). Zahlen schreibt das
Modell nur ab, Ergebnisse der Abstimmungen kommen nur aus den Rohdaten.
Alle Grenzen und Muster stehen in config/texts.yaml unter vorlagen_probe.
"""

import dataclasses
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import time
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from ..paths import ROOT
from .budget import Budget
from .checks import (
    name_pattern,
    number_set,
    number_text,
    sentence_numbers,
    several_sentences,
    word_numbers,
)
from .llm import EndpointError, LlmClient, ModelError, make_client
from .settings import PROMPTS, Model, SetupError, TextSettings, render
from .source import (
    BUSINESS_URL,
    BusinessSource,
    find_snapshots,
    html_to_text,
    load_sources,
    member_name_sets,
    normalize,
    snapshot_session,
)
from .store import load_yaml

PROMPT_NAMES = ("vorlage", "artikel", "check_vorlage", "check_vorlage_translation")
SECTION = "vorlagen_probe"
NO_SOURCE = "keine Quelle"  # Vorlage ohne Übersicht der Botschaft und ohne Sachüberschriften
LANGS = ("de", "fr", "it")
VoteKey = tuple[str, int, int]  # (Rat, Session, vote.number)


class ProbeError(RuntimeError):
    """Eigene Meldung ohne Werte aus der Umgebung (Rohdaten fehlen, Abruf scheitert)."""


# --- Einstellungen ---------------------------------------------------------------------------


def probe_config(settings: TextSettings) -> dict:
    cfg = settings.raw.get(SECTION)
    if not isinstance(cfg, dict):
        raise SystemExit(f"{SECTION} fehlt in config/texts.yaml")
    for key, cap in (("max_chf", cfg["max_chf"]), ("content.max_chf", cfg["content"]["max_chf"])):
        if settings.max_chf_per_run is not None and float(cap) > settings.max_chf_per_run:
            raise SystemExit(f"{SECTION}.{key} über budget.max_chf_per_run")
    return cfg


def load_prompts(prompts_dir: Path = PROMPTS) -> dict[str, str]:
    return {n: (prompts_dir / f"{n}.md").read_text(encoding="utf-8") for n in PROMPT_NAMES}


def prompt_hash(prompts: dict[str, str]) -> str:
    h = hashlib.sha256()
    for name in PROMPT_NAMES:
        h.update(name.encode())
        h.update(prompts[name].encode())
    return h.hexdigest()[:12]


def probe_models(settings: TextSettings, cfg: dict) -> tuple[Model, Model]:
    """Schreiber und Prüfer mit den max_tokens des Probelaufs, aus verschiedenen Familien."""
    writer = settings.model(cfg["writer"])
    checker = settings.model(cfg["checker"])
    if writer.family == checker.family:
        raise SystemExit(f"{SECTION}: Schreiber und Prüfer aus derselben Familie")
    tokens = cfg["max_tokens"]
    writer = dataclasses.replace(writer, max_tokens=int(tokens["write"]))
    checker = dataclasses.replace(checker, max_tokens=int(tokens["check"]))
    return writer, checker


# --- Rohdaten ----------------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@dataclass
class RawStore:
    """Rohantworten unverändert unter root, je mit URL und Downloaddatum.

    JSON als {"url", "downloaded_at", "payload"} (wie data/raw/parl_ws), Dateien (PDF) als
    Bytes mit <Name>.meta.json daneben. Ohne http (offline) nur Lesen; fehlt eine Datei, ist
    das ein Fehler. Eine vorhandene Datei wird nie überschrieben.

    Dateien (seit 0.23.0, vorlagen_probe.fedlex): höchstens attempts Versuche mit Zeitlimit
    file_timeout, vor Versuch n+1 die Pause backoff[n-1] (der letzte Wert gilt weiter), bei
    einem Netzfehler oder einem Status aus retry_status. Angaben eines gescheiterten Abrufs
    (Netzfehler oder Status aus retry_status) gelten nicht als Ergebnis: Mit http wird neu
    geladen."""

    root: Path
    http: httpx.Client | None = None
    clock: Callable[[], str] = _now
    attempts: int = 1
    backoff: tuple[float, ...] = ()
    retry_status: frozenset[int] = frozenset()
    file_timeout: float | None = None
    sleep: Callable[[float], None] | None = None  # ohne: time.sleep

    @classmethod
    def from_config(cls, root: Path, http: httpx.Client | None, cfg: dict) -> "RawStore":
        f = cfg["fedlex"]
        return cls(
            root,
            http,
            attempts=int(f["attempts"]),
            backoff=tuple(float(x) for x in f["backoff_seconds"]),
            retry_status=frozenset(int(x) for x in f["retry_status"]),
            file_timeout=float(f["download_timeout_seconds"]),
        )

    def _retry(self, status: Any) -> bool:
        return not isinstance(status, int) or status in self.retry_status

    def _pause(self, attempt: int) -> float:
        return self.backoff[min(attempt - 1, len(self.backoff) - 1)] if self.backoff else 0.0

    def _path(self, name: str) -> Path:
        return self.root / name

    def get_json(self, name: str, url: str, params: dict[str, Any]) -> dict:
        path = self._path(name)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        if self.http is None:
            raise ProbeError(f"Rohdaten fehlen (offline): {name}")
        try:
            res = self.http.get(url, params=params)
        except httpx.HTTPError as e:
            raise ProbeError(f"Abruf gescheitert ({type(e).__name__}): {url}") from e
        if res.status_code != 200:
            raise ProbeError(f"Abruf gescheitert (HTTP {res.status_code}): {url}")
        try:
            payload = res.json()
        except ValueError as e:
            raise ProbeError(f"Antwort ist kein JSON: {url}") from e
        envelope = {"url": str(res.request.url), "downloaded_at": self.clock(), "payload": payload}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(envelope, ensure_ascii=False, indent=1), encoding="utf-8")
        return envelope

    def get_file(self, name: str, url: str) -> tuple[Path | None, dict]:
        """Datei und Angaben (url, downloaded_at, status, sha256). Ohne Datei (z. B. 404):
        None, die Angaben bleiben gespeichert."""
        path, meta_path = self._path(name), self._path(name + ".meta.json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if path.exists() or self.http is None or not self._retry(meta.get("status")):
                return (path if path.exists() else None), meta
        if self.http is None:
            # Offline ohne Abruf: wie ein fehlendes PDF, der Lauf geht ohne Entwurf weiter
            return None, {"url": url, "downloaded_at": None, "status": "offline"}
        meta: dict[str, Any] = {"url": url}
        res = None
        options = {"timeout": self.file_timeout} if self.file_timeout else {}
        for attempt in range(max(1, self.attempts)):
            if attempt:
                (self.sleep or time.sleep)(self._pause(attempt))
            meta["downloaded_at"] = self.clock()
            try:
                res = self.http.get(url, **options)
                meta["status"] = res.status_code
            except httpx.HTTPError as e:
                meta["status"] = type(e).__name__
                res = None
            meta["attempts"] = attempt + 1
            if not self._retry(meta["status"]):
                break
        found = res is not None and res.status_code == 200 and res.content[:5] == b"%PDF-"
        if found:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(res.content)
            meta["sha256"] = hashlib.sha256(res.content).hexdigest()
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return (path if found else None), meta


def odata_results(envelope: dict) -> list[dict]:
    d = (envelope.get("payload") or {}).get("d")
    if isinstance(d, dict):
        d = d.get("results")
    return [x for x in d or [] if isinstance(x, dict)]


def _odata_pages(
    store: RawStore, cfg: dict, entity: str, filter_: str, tag: str
) -> tuple[list[dict], list[dict]]:
    """Alle Seiten einer OData-Abfrage. Der Link __next funktioniert beim Webservice nicht,
    darum $skip und $top explizit, bis eine Seite leer ist (kappt der Server $top, geht
    so nichts verloren)."""
    b = cfg["bulletin"]
    size, max_pages = int(b["page_size"]), int(b["max_pages"])
    rows: list[dict] = []
    sources: list[dict] = []
    for page in range(max_pages):
        params = {
            "$filter": filter_,
            "$orderby": "ID" if entity == "Transcript" else "IdSubject",
            "$skip": page * size,
            "$top": size,
            "$format": "json",
        }
        env = store.get_json(
            f"bulletin/{entity}_{tag}_p{page:03d}.json", f"{b['base_url']}/{entity}", params
        )
        got = odata_results(env)
        rows += got
        sources.append({"url": env.get("url"), "downloaded_at": env.get("downloaded_at")})
        if not got:
            return rows, sources
    raise ProbeError(f"{entity} {tag}: mehr als {max_pages} Seiten")


def fetch_bulletin(store: RawStore, cfg: dict, number: str) -> tuple[list[int], list[dict], list]:
    """IdSubjects des Geschäfts und alle Zeilen des Bulletins dazu (alle Sessionen)."""
    b = cfg["bulletin"]
    subjects, sources = _odata_pages(
        store, cfg, "SubjectBusiness", b["subject_filter"].format(number=number), number
    )
    ids = sorted({int(x["IdSubject"]) for x in subjects if str(x.get("IdSubject", "")).isdigit()})
    rows: list[dict] = []
    for sid in ids:
        got, src = _odata_pages(
            store, cfg, "Transcript", b["transcript_filter"].format(id=sid), str(sid)
        )
        rows += got
        sources += [{**x, "subject": sid} for x in src]
    return ids, rows, sources


def fedlex_reference(draft: dict, cfg: dict) -> tuple[str, str] | None:
    """(Jahr, Nummer) im Bundesblatt aus business.drafts[].texts.references."""
    wanted = str(cfg["fedlex"]["reference_type"])
    for ref in ((draft.get("texts") or {}).get("references")) or []:
        if not isinstance(ref, dict) or str((ref.get("type") or {}).get("key")) != wanted:
            continue
        year, number = str(ref.get("year") or ""), str(ref.get("number") or "")
        if year.isdigit() and number.isdigit():
            return year, number
    return None


def botschaft_reference(drafts: Iterable[dict], cfg: dict) -> tuple[str, str] | None:
    """(Jahr, Nummer) der Botschaft im Bundesblatt: erster Verweis (Vorlagen nach Nummer,
    Verweise in der Folge der Rohdaten) mit Typ fedlex.reference_type und einem Titel nach
    botschaft.title_pattern."""
    wanted = str(cfg["fedlex"]["reference_type"])
    rx = re.compile(cfg["botschaft"]["title_pattern"])

    def order(d: dict) -> int:
        n = d.get("number")
        return n if isinstance(n, int) else 10**6

    for draft in sorted((d for d in drafts if isinstance(d, dict)), key=order):
        for ref in ((draft.get("texts") or {}).get("references")) or []:
            if not isinstance(ref, dict) or str((ref.get("type") or {}).get("key")) != wanted:
                continue
            if not rx.search(" ".join(str(ref.get("title") or "").split())):
                continue
            year, number = str(ref.get("year") or ""), str(ref.get("number") or "")
            if year.isdigit() and number.isdigit():
                return year, number
    return None


def overview_text(text: str, cfg: dict) -> str:
    """Abschnitt «Übersicht» der Botschaft (docs/texte.md, Probelauf, Botschaft).

    Ohne Seitenzeilen (botschaft.drop_line_pattern); von der ersten Zeile mit genau
    start_heading bis vor die erste Zeile nach end_pattern. Zeilen eines Absatzes verbunden,
    Trennstrich am Zeilenende vor kleinem Buchstaben entfernt (ausser vor keep_hyphen_before),
    Zwischentitel (section_headings) als eigene Zeile. Über max_chars: Vorspann, dann die
    Abschnitte unter prefer_sections, dann die übrigen in ihrer Folge, der letzte gekürzt."""
    b = cfg["botschaft"]
    drop = re.compile(b["drop_line_pattern"])
    end = re.compile(b["end_pattern"])
    start = str(b["start_heading"])
    heads = [str(x) for x in b["section_headings"]]
    keep = {str(x).casefold() for x in b["keep_hyphen_before"]}
    lines = [x.rstrip() for x in text.splitlines() if not drop.match(x)]
    first = next((i for i, x in enumerate(lines) if x.strip() == start), None)
    if first is None:
        return ""
    body: list[str] = []
    for x in lines[first + 1 :]:
        if end.match(x):
            break
        body.append(x.strip())
    # Abschnitte: (Titel, Absätze); Vorspann ohne Titel
    sections: list[tuple[str, list[str]]] = [("", [])]
    para: list[str] = []

    def flush() -> None:
        if para:
            sections[-1][1].append(_join_lines(para, keep))
            para.clear()

    for x in body:
        if not x:
            flush()
        elif x in heads:
            flush()
            sections.append((x, []))
        else:
            para.append(x)
    flush()
    blocks = [(h, "\n".join(([h] if h else []) + ps)) for h, ps in sections if ps or h]
    full = "\n".join(t for _, t in blocks)
    limit = int(b["max_chars"])
    if len(full) <= limit:
        return full
    prefer = [str(x) for x in b["prefer_sections"]]
    lead = [t for h, t in blocks if not h]
    ordered = lead + [t for p in prefer for h, t in blocks if h == p]
    ordered += [t for h, t in blocks if h and h not in prefer]
    out: list[str] = []
    used = 0
    for t in ordered:
        add = len(t) + (1 if out else 0)
        if used + add > limit:
            rest = limit - used - (1 if out else 0)
            if rest > 0:
                out.append(cut(t, rest))
            break
        out.append(t)
        used += add
    return "\n".join(x for x in out if x)


def _broken_word(before: str, after: str, keep: set[str]) -> bool:
    """Trennstrich am Zeilenende vor einem klein geschriebenen Wort ausserhalb keep."""
    word = re.match(r"[^\W\d_]+", after)
    return bool(
        re.search(r"[^\W\d_]-$", before)
        and word
        and after[0].islower()
        and word.group(0).casefold() not in keep
    )


def _join_lines(lines: list[str], keep: set[str]) -> str:
    text = ""
    for x in lines:
        if text and _broken_word(text, x, keep):
            text = text[:-1] + x
        else:
            text = f"{text} {x}" if text else x
    return text


def pdf_text(path: Path, timeout: float, last_page: int | None = None) -> str | None:
    """Text eines PDF mit pdftotext -layout (mit last_page nur bis zu dieser Seite), None ohne
    pdftotext oder bei einem Fehler."""
    if shutil.which("pdftotext") is None:
        return None
    pages = ["-l", str(last_page)] if last_page else []
    try:
        out = subprocess.run(
            ["pdftotext", "-layout", *pages, str(path), "-"],
            capture_output=True,
            check=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.decode("utf-8", errors="replace")


# --- Entwurf -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Place:
    """Erlass, um den es an einer Stelle der Beratung oder des Entwurfs geht: Anhang (Nummer,
    "" für den Hauptbeschluss, None unbekannt) und Ziffer unter «Änderung anderer Erlasse»."""

    annex: str | None = None
    ziffer: str | None = None


MAIN = ""  # Place.annex des Hauptbeschlusses
PLAIN_ANNEX = "Anhang"  # Place.annex eines Anhangs ohne Nummer


@dataclass
class DraftAct:
    """Ein Erlass im Entwurf: Hauptbeschluss, Anhang, Beilage oder Ziffer unter «Änderung
    anderer Erlasse» (Zeilen start bis vor end)."""

    place: Place
    title: str
    start: int
    end: int = 0


@dataclass
class DraftArticle:
    number: str  # z. B. 2a
    heading: str  # Sachüberschrift, leer bei «Art. 2 Abs. 2 und 3»
    act: int  # Index in Draft.acts
    text: str


@dataclass
class Draft:
    acts: list[DraftAct] = field(default_factory=list)
    articles: list[DraftArticle] = field(default_factory=list)

    def headed(self) -> list[DraftArticle]:
        return [a for a in self.articles if a.heading]


def _draft_lines(text: str, cfg: dict) -> list[str]:
    """Zeilen des Entwurfs ohne Seitenzahl, Fussnoten mit Fundstelle (draft.drop_line_pattern)
    und Kopfzeile der Seite (draft.header_pattern, dazu ihre Fortsetzung bis zur Leerzeile)."""
    drop = re.compile(cfg["draft"]["drop_line_pattern"])
    header = re.compile(cfg["draft"]["header_pattern"])
    out: list[str] = []
    in_header = False
    for x in text.replace("\f", "\n").splitlines():
        if header.search(x):
            in_header = True
            continue
        in_header = in_header and bool(x.strip())
        if not in_header and not drop.match(x):
            out.append(x.rstrip())
    return out


def _paragraph(lines: list[str], start: int, stop: re.Pattern, limit: int = 12) -> str:
    """Titel eines Erlasses: Zeilen ab start bis vor die erste nach stop, höchstens limit."""
    out = []
    for x in lines[start : start + limit]:
        if stop.match(x):
            break
        if x.strip():
            out.append(x.strip())
    return _join_lines(out, set())


def parse_draft(text: str, cfg: dict) -> Draft:
    """Erlasse und Artikel eines Entwurfs (docs/texte.md, Probelauf, Artikel).

    Erlasse: Der Anfang ist der Hauptbeschluss. Eine Zeile «Anhang N» (draft.annex_pattern)
    beginnt den Anhang N; «Anhang» ohne Nummer innerhalb eines nummerierten Anhangs (oder nach
    dessen Beilage) bleibt bei dessen Nummer. «Beilage …» (attachment_pattern) beginnt einen
    eigenen Erlass am selben Anhang. Nach dem Satz «… Erlasse werden wie folgt geändert:»
    (list_pattern) beginnt jede Zeile «N. Titel» (item_pattern) nach einer Leerzeile mit der
    nächsten Nummer eine Ziffer.
    Artikel: Zeile nach draft.article_pattern, Sachüberschrift nach heading_pattern, Text bis
    zum nächsten Artikel oder Erlass; Trennstriche am Zeilenende aufgelöst, Fussnotenzahl an
    einer Jahreszahl entfernt."""
    d = cfg["draft"]
    annex_rx, item_rx = re.compile(d["annex_pattern"]), re.compile(d["item_pattern"])
    attach_rx, list_rx = re.compile(d["attachment_pattern"]), re.compile(d["list_pattern"])
    art_rx, head_rx = re.compile(d["article_pattern"]), re.compile(d["heading_pattern"])
    title_end = re.compile(d["title_end_pattern"])
    blank = re.compile(r"^\s*$")
    keep = {str(x).casefold() for x in cfg["botschaft"]["keep_hyphen_before"]}
    lines = _draft_lines(text, cfg)
    acts = [DraftAct(Place(MAIN), "", 0)]
    starts: list[tuple[int, int, str, str]] = []  # Zeile, Erlass, Nummer, Sachüberschrift
    annex = MAIN
    last_item: int | None = None  # letzte Ziffer der laufenden Liste, None ausserhalb
    for i, line in enumerate(lines):
        if m := annex_rx.match(line):
            annex = m.group("number") or (annex if annex != MAIN else PLAIN_ANNEX)
            acts.append(DraftAct(Place(annex), _paragraph(lines, i + 1, title_end), i))
            last_item = None
        elif m := attach_rx.match(line):
            acts.append(DraftAct(Place(annex), m.group("title"), i))
            last_item = None
        elif list_rx.search(line):
            last_item = 0
        elif (
            last_item is not None
            and (m := item_rx.match(line))
            and int(m.group("number")) == last_item + 1
            and i > 0
            and not lines[i - 1].strip()
        ):
            last_item += 1
            acts.append(DraftAct(Place(annex, str(last_item)), _paragraph(lines, i, blank), i))
        elif m := art_rx.match(line):
            h = head_rx.match(line)
            heading = _heading(lines, i, h, keep) if h else ""
            starts.append((i, len(acts) - 1, m.group("number"), heading))
    for k, act in enumerate(acts):
        act.end = acts[k + 1].start if k + 1 < len(acts) else len(lines)
    articles = []
    for k, (i, act, number, heading) in enumerate(starts):
        end = min(starts[k + 1][0] if k + 1 < len(starts) else len(lines), acts[act].end)
        body = _join_hyphens([x.strip() for x in lines[i:end] if x.strip()], keep)
        body = re.sub(d["footnote_year_pattern"], r"\1", body)
        articles.append(DraftArticle(number, heading, act, body))
    return Draft(acts, articles)


def _heading(lines: list[str], i: int, m: re.Match, keep: set[str]) -> str:
    """Sachüberschrift mit ihren Folgezeilen: gleich weit eingerückt wie die erste Zeile
    (höchstens ein Zeichen Abweichung) und kein Absatz oder Buchstabe («2 …», «a. …»)."""
    column = m.start("heading")
    parts = [m.group("heading")]
    for x in lines[i + 1 : i + 5]:
        text = x.strip()
        if not text or abs(len(x) - len(x.lstrip()) - column) > 1:
            break
        if re.match(r"\d+[a-z]*\s|[a-z]+\.\s", text):
            break
        parts.append(text)
    return " ".join(_join_lines(parts, keep).split())


def _join_hyphens(lines: list[str], keep: set[str]) -> str:
    """Zeilen mit Zeilenumbruch verbunden, nach einem Trennstrich (Regel wie _join_lines) ohne."""
    out: list[str] = []
    for x in lines:
        if out and _broken_word(out[-1], x, keep):
            out[-1] = out[-1][:-1] + x
        else:
            out.append(x)
    return "\n".join(out)


def _law_words(law: str, stopwords: Iterable[str]) -> list[str]:
    """Wörter ab 3 Buchstaben, die einen Erlass bezeichnen, ohne Endung «s» oder «es»."""
    stop = {s.casefold() for s in stopwords}
    words = [w for w in re.findall(r"[^\W\d_]{3,}", law) if w.casefold() not in stop]
    return [re.sub(r"(?<=[a-zäöü]{4})e?s$", "", w).casefold() for w in words]


def _narrow(acts: list[int], draft: Draft, test: Callable[[Place], bool]) -> list[int]:
    """Erlasse, die test erfüllen, oder unverändert, wenn keiner es tut."""
    return [i for i in acts if test(draft.acts[i].place)] or acts


def find_article(
    draft: Draft, law: str, number: str | None, places: Iterable[Place], cfg: dict
) -> DraftArticle | None:
    """Artikel im Entwurf, nur wenn der Erlass feststeht (docs/texte.md, Probelauf, Artikel).

    Mit Erlass im Gegenstand («Anhang 1 - BHÜG Art. 2»): unter den Erlassen, die den Artikel
    enthalten und deren Titel das längste Wort des Erlasses am Wortanfang nennt, die mit den
    meisten gemeinsamen Wörtern; bei mehreren entscheiden Anhang und Ziffer aus dem Gegenstand,
    dann places (Stelle im Bulletin). Ohne Erlass («Art. 6a»): der einzige Erlass des Entwurfs,
    sonst der an der Stelle im Bulletin. Bleibt es offen oder mehrdeutig, gibt es keinen."""
    if number is None:
        return None
    having = sorted({a.act for a in draft.articles if a.number == number})
    words = _law_words(law, cfg["draft"]["law_stopwords"])
    known = {p for p in places if p.annex is not None}
    place = next(iter(known)) if len(known) == 1 else None
    numbered = any(a.place.annex not in (MAIN, PLAIN_ANNEX) for a in draft.acts)

    def same_annex(p: Place) -> bool:
        if place.annex == MAIN or p.annex == MAIN or numbered:
            return p.annex == place.annex
        return True  # Entwurf mit einem Anhang ohne Nummer, im Bulletin «Anhang 1»

    if words:
        titles = {i: draft.acts[i].title.casefold() for i in having}

        def score(i: int, some: Iterable[str]) -> int:
            return sum(bool(re.search(rf"(?<![^\W\d_]){re.escape(w)}", titles[i])) for w in some)

        found = [i for i in having if score(i, [max(words, key=len)])]
        best = max((score(i, words) for i in found), default=0)
        found = [i for i in found if score(i, words) == best]
        for key, rx in (("annex", r"Anhang\s+(\d+)"), ("ziffer", r"Ziff(?:er|\.)?\s*(\d+)")):
            if m := re.search(rx, law):
                found = _narrow(found, draft, lambda p, k=key, m=m: getattr(p, k) == m.group(1))
        if len(found) > 1 and place is not None:
            found = _narrow(found, draft, same_annex)
            found = _narrow(found, draft, lambda p: p.ziffer == place.ziffer)
    elif len(draft.acts) == 1:
        found = having
    elif place is not None:
        found = [
            i
            for i in having
            if same_annex(draft.acts[i].place) and draft.acts[i].place.ziffer == place.ziffer
        ]
    else:
        found = []
    if len(found) != 1:
        return None
    mine = [a for a in draft.articles if a.act == found[0] and a.number == number]
    return next((a for a in mine if a.heading), max(mine, key=lambda a: len(a.text)))


# --- Namen -------------------------------------------------------------------------------------


@dataclass
class NameMask:
    """Ersetzt Namen von Personen durch die Marke (vorlagen_probe.names.mask), bevor ein Text
    ans Modell oder in die Ausgabe geht. Namen nur im Speicher: Ratsmitglieder aus den
    Einzelstimmen (volle Namen und Nachnamen) und Sprecherfelder aller Zeilen des Bulletins
    (auch Mitglieder des Bundesrats). In kurzen Texten der Abstimmungen (Gegenstand,
    Bedeutung Ja/Nein) zusätzlich Wörter, die einem Nachnamen fast gleichen (Tippfehler,
    difflib-Verhältnis ab names.fuzzy_cutoff)."""

    mask: str
    full: re.Pattern | None
    last: re.Pattern | None
    last_names: tuple[str, ...]
    fuzzy_cutoff: float
    _full_names: tuple[str, ...] = ()

    @classmethod
    def build(
        cls, last: set[str], full: set[str], cfg: dict, ignore: list[str] | None = None
    ) -> "NameMask":
        names = cfg["names"]
        items = sorted({x for x in full if x}, key=lambda t: (-len(t), t))
        full_rx = re.compile("|".join(re.escape(x) for x in items)) if items else None
        return cls(
            mask=str(names["mask"]),
            full=full_rx,
            last=name_pattern(last, ignore),
            last_names=tuple(sorted(n for n in last if n not in set(ignore or []))),
            fuzzy_cutoff=float(names["fuzzy_cutoff"]),
            _full_names=tuple(items),
        )

    def __call__(self, text: str, fuzzy: bool = False) -> str:
        if not text:
            return text
        if self.full is not None:
            text = self.full.sub(self.mask, text)
        if self.last is not None:
            text = self.last.sub(self.mask, text)
        if fuzzy and self.last_names:
            text = re.sub(r"(?<!\w)[A-ZÄÖÜ][^\W\d_]{3,}(?!\w)", self._fuzzy, text)
        return text

    def _fuzzy(self, m: re.Match) -> str:
        close = difflib.get_close_matches(m[0], self.last_names, n=1, cutoff=self.fuzzy_cutoff)
        return self.mask if close else m[0]

    def search(self, text: str) -> bool:
        """Steht ein Name im Text (nach derselben Regel wie beim Ersetzen, ohne Tippfehler)?"""
        if not text:
            return False
        if self.full is not None and self.full.search(text):
            return True
        if self._full_names and any(normalize(n) in normalize(text) for n in self._full_names):
            return True
        return bool(self.last is not None and self.last.search(text))


def speaker_names(rows: Iterable[dict]) -> tuple[set[str], set[str]]:
    """Nachnamen und volle Namen aus den Sprecherfeldern des Bulletins (nur im Speicher)."""
    last: set[str] = set()
    full: set[str] = set()
    for r in rows:
        first = str(r.get("SpeakerFirstName") or "").strip()
        name = str(r.get("SpeakerLastName") or "").strip()
        whole = str(r.get("SpeakerFullName") or "").strip()
        if len(name) >= 3:
            last.add(name)
        if first and name:
            full |= {f"{first} {name}", f"{name} {first}"}
        if whole:
            full.add(whole)
    return last, full


# --- Abstimmungen und Segmente -----------------------------------------------------------------


def council_of(folder: Path) -> str:
    """Rat eines Snapshots raw/parl_ws/<rat>/session_<id>/<Abruf>/."""
    return folder.parent.parent.name


def _sessions(value: int | Iterable[int] | None) -> set[int] | None:
    if value is None:
        return None
    return {int(value)} if isinstance(value, int) else {int(x) for x in value}


def load_votes(
    snapshots: Iterable[Path], sessions: int | Iterable[int] | None = None
) -> tuple[dict[VoteKey, dict], list[dict]]:
    """Abstimmungen pro (Rat, Session, vote.number), dazu Quelle und Downloaddatum. sessions:
    nur diese Sessionen (Session des Snapshot-Ordners), None alle. Die Nummer ist nur mit Rat
    und Session eindeutig (seit 0.23.0, mehrere Sessionen)."""
    wanted = _sessions(sessions)
    votes: dict[VoteKey, dict] = {}
    sources = []
    for folder in sorted(snapshots):
        session = snapshot_session(folder)
        if session is None or (wanted is not None and session not in wanted):
            continue
        council = council_of(folder)
        for path in sorted(folder.glob("votes_de_p*.json")):
            env = json.loads(path.read_text(encoding="utf-8"))
            sources.append(
                {
                    "council": council,
                    "session": session,
                    "url": env.get("url"),
                    "downloaded_at": env.get("downloaded_at"),
                }
            )
            for v in (env.get("payload") or {}).get("content") or []:
                if isinstance(v, dict) and isinstance(v.get("number"), int):
                    key = (council, session, v["number"])
                    votes[key] = {**v, "_council": council, "_session": session}
    return votes, sources


def vote_key(v: dict) -> VoteKey:
    return (v["_council"], v["_session"], v["number"])


def load_business(snapshots: Iterable[Path], business_id: int, lang: str = "de") -> dict | None:
    """Neuster Abruf von businesses/<id>_<lang>.json über alle Snapshots (Umschlag
    unverändert)."""
    best = None
    for folder in snapshots:
        path = folder / "businesses" / f"{business_id}_{lang}.json"
        if path.exists():
            env = json.loads(path.read_text(encoding="utf-8"))
            if best is None or str(env.get("downloaded_at")) > str(best.get("downloaded_at")):
                best = env
    return best


def _draft_number(v: dict) -> int | None:
    n = (v.get("draft") or {}).get("number")
    return n if isinstance(n, int) else None


@dataclass
class Segment:
    """Voten (Type 1) seit der letzten Abstimmungszeile bis zu einer Folge von Abstimmungen
    (Type 2). Abstimmungen direkt nacheinander teilen dasselbe Segment."""

    index: int
    subject: int
    speeches: list[str] = field(default_factory=list)
    votes: list[VoteKey] = field(default_factory=list)
    motions: list["Motion"] = field(default_factory=list)
    council: str | None = None  # Rat der ersten Zeile (bulletin.councils)
    date: str = ""  # MeetingDate der ersten Zeile als JJJJ-MM-TT
    places: dict[VoteKey, Place] = field(default_factory=dict)  # Erlass je Abstimmung
    draft: int | None = None  # Vorlage, zu der die Anträge gehören (_set_drafts)


def clean_speech(text: str, cfg: dict, mask: Callable[[str], str]) -> str:
    plain = html_to_text(text)
    plain = re.sub(cfg["bulletin"]["markup_pattern"], " ", plain)
    plain = "\n".join(" ".join(line.split()) for line in plain.split("\n"))
    return mask(plain.strip())


# --- Anträge (Fahne im Bulletin) ---------------------------------------------------------------


@dataclass
class Motion:
    """Ein Antrag mit Wortlaut aus dem Bulletin, ohne Mitgliederliste, Namen ersetzt."""

    kind: str  # majority | minority | federal_council | conference | commission | individual
    label: str  # Bezeichnung im Auftrag («Antrag der Minderheit X», «Einzelantrag»)
    roman: str | None  # Nummer der Minderheit, z. B. X
    head: str  # Artikel-Kopf davor, z. B. «Art. 2a»
    text: str
    vote: VoteKey | None = None  # Abstimmung, in deren Zeile (Type 2) der Antrag steht
    where: str = ""  # Rat und Datum der Zeile, z. B. «Nationalrat, 2026-12-10»
    place: Place = Place()  # Erlass nach den Köpfen im Bulletin (PlaceTracker)


class PlaceTracker:
    """Folgt den fetten Köpfen des Bulletins (bulletin.places) und hält den Erlass, um den es
    gerade geht: «Anhang 5 - Annexe 5», «Änderung anderer Erlasse», «Ziff. 6 Art. 9b», zurück
    zum Hauptbeschluss mit «Titel», «Ingress …» oder dessen Titel «1. Bundesbeschluss …», auch
    mit einem Artikel ohne Ziffer nach den Ziffern. Am Anfang eines IdSubject unbekannt."""

    def __init__(self, cfg: dict):
        self.rx = {k: re.compile(v) for k, v in cfg["bulletin"]["places"].items()}
        self.place = Place()
        self.items = False  # unter «Änderung anderer Erlasse»

    def head(self, text: str) -> None:
        if m := self.rx["annex"].match(text):
            self.place, self.items = Place(m.group("number")), False
        elif self.rx["main"].match(text) or (self.items and self.rx["article"].match(text)):
            self.place, self.items = Place(MAIN), False
        elif self.rx["items"].match(text):
            self.place, self.items = Place(self.place.annex), True
        elif self.rx["attachment"].match(text):
            self.place, self.items = Place(self.place.annex), False
        elif m := self.rx["item"].match(text):
            self.place, self.items = Place(self.place.annex, m.group("number")), True


_PARA = re.compile(r"<p\b[^>]*>(.*?)</p>", re.DOTALL | re.IGNORECASE)


def _paragraphs(html: str, cfg: dict) -> list[tuple[str, str, bool]]:
    """(Stil b|i|p, Text ohne Steuerzeichen, Trenner [VS]) pro Absatz <p>."""
    markup = cfg["bulletin"]["markup_pattern"]
    sep = str(cfg["motions"]["separator"])
    out = []
    for m in _PARA.finditer(html or ""):
        inner = m.group(1)
        bare = re.sub(markup, "", inner).strip()
        text = " ".join(re.sub(markup, " ", html_to_text(inner)).split())
        if not text:
            out.append(("p", "", sep in inner))
            continue
        style = "p"
        for tag in ("b", "i"):
            whole = rf"<{tag}\b[^>]*>(?:(?!</{tag}>).)*</{tag}>"
            if re.fullmatch(whole, bare, flags=re.DOTALL | re.IGNORECASE):
                style = tag
                break
        out.append((style, text, False))
    return out


def motion_kind(heading: str, cfg: dict) -> tuple[str, str]:
    """(Art, Bezeichnung) eines Antrags nach motions.kinds, erster Treffer gilt."""
    for k in cfg["motions"]["kinds"]:
        if re.search(k["pattern"], heading):
            return str(k["kind"]), str(k.get("label") or heading)
    return "individual", "Einzelantrag"


def parse_motions(
    html: str, cfg: dict, mask: Callable[[str], str], tracker: PlaceTracker | None = None
) -> tuple[list[Motion], str] | None:
    """Anträge einer Zeile des Bulletins und der übrige Text (Beratung). None ohne Antrag
    (dann gilt der Text wie bisher als Votum, clean_speech).

    Regel (docs/texte.md, Probelauf, Anträge): Ein kursiver Absatz nach motions.start_pattern
    beginnt einen Antrag, seine Bezeichnung ist dieser Absatz. Ist der erste Absatz danach ganz in
    Klammern (members_pattern), fällt er weg. Der Antrag endet vor einem Trenner [VS], einem
    fetten Absatz, dem nächsten Antrag, einem kursiven Absatz nach end_pattern oder
    foreign_pattern und einer Ergebniszeile (result_pattern). Ein kursiver Absatz nach
    foreign_pattern beginnt einen Antrag in fr oder it: übersprungen bis zum nächsten Ende.
    Artikel-Kopf: der letzte fette Absatz ohne speaker_pattern oder kursive Absatz ausserhalb
    eines Antrags nach head_pattern. Ergebniszeilen gehören nie zum übrigen Text. tracker
    folgt den fetten Köpfen (auch ohne Antrag) und gibt jedem Antrag seinen Erlass."""
    mc = cfg["motions"]
    start, foreign = re.compile(mc["start_pattern"]), re.compile(mc["foreign_pattern"])
    end, members = re.compile(mc["end_pattern"]), re.compile(mc["members_pattern"])
    head_rx, speaker = re.compile(mc["head_pattern"]), re.compile(mc["speaker_pattern"])
    result = re.compile(mc["result_pattern"])
    minority = re.compile(cfg["segment"]["minority_pattern"])
    paras = _paragraphs(html, cfg)
    tracker = tracker or PlaceTracker(cfg)
    if not any(st == "i" and start.search(t) for st, t, _ in paras):
        for st, t, _ in paras:
            if st == "b" and not speaker.search(t):
                tracker.head(t)
        return None
    motions: list[Motion] = []
    rest: list[str] = []
    head = ""
    state = "none"  # none | motion | foreign
    current: dict | None = None

    def close() -> None:
        nonlocal current
        if current is not None and current["lines"]:
            kind, label = motion_kind(current["heading"], cfg)
            m = minority.search(current["heading"])
            motions.append(
                Motion(
                    kind,
                    " ".join(mask(label).split()),
                    m.group(1) if m else None,
                    " ".join(mask(current["head"]).split()),
                    mask("\n".join(current["lines"])),
                    place=current["place"],
                )
            )
        current = None

    for style, text, is_sep in paras:
        if is_sep:
            close()
            state = "none"
            continue
        if not text:
            continue
        if result.search(text):
            close()
            state = "none"
            continue
        if style == "b":
            close()
            state = "none"
            if not speaker.search(text):
                head = text
                tracker.head(text)
            rest.append(text)
            continue
        if style == "i" and start.search(text):
            close()
            state = "motion"
            current = {"heading": text, "head": head, "lines": [], "first": True}
            current["place"] = tracker.place
            continue
        if style == "i" and foreign.search(text):
            close()
            state = "foreign"
            continue
        if style == "i" and end.search(text):
            close()
            state = "none"
            rest.append(text)
            continue
        if state == "motion" and current is not None:
            if current["first"] and members.match(text):
                current["first"] = False
                continue
            current["first"] = False
            current["lines"].append(text)
            continue
        if state == "foreign":
            continue
        if style == "i" and head_rx.search(text):
            head = text
        rest.append(text)
    close()
    return motions, mask("\n".join(rest).strip())


def _sort_key(r: dict) -> tuple:
    def num(x: Any) -> int:
        try:
            return int(x)
        except (TypeError, ValueError):
            return 0

    return (str(r.get("MeetingDate") or ""), num(r.get("SortOrder")), num(r.get("ID")))


def _meeting_date(r: dict) -> str:
    d = str(r.get("MeetingDate") or "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if re.fullmatch(r"\d{8}", d) else d[:10]


def _rows_by_subject(
    rows: list[dict], sessions: int | Iterable[int] | None
) -> dict[int, list[dict]]:
    """Zeilen pro IdSubject, nur mit IdSession und nur aus den Sessionen (None alle)."""
    wanted = _sessions(sessions)
    out: dict[int, list[dict]] = {}
    for r in rows:
        if not str(r.get("IdSession") or "").isdigit():
            continue
        if wanted is not None and int(r["IdSession"]) not in wanted:
            continue
        out.setdefault(int(r["IdSubject"]), []).append(r)
    return out


def valid_meeting(council: Any, day: Any) -> bool:
    """Rat nr oder sr und Sitzungstag als gültiges JJJJ-MM-TT."""
    if council not in ("nr", "sr") or not isinstance(day, str):
        return False
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        return False
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def subject_meetings(
    rows: list[dict], sessions: int | Iterable[int] | None, cfg: dict
) -> dict[int, dict[str, str]]:
    """council und date pro IdSubject, nur wenn alle seine Zeilen aus den Sessionen denselben
    Rat (MeetingCouncilAbbreviation, bulletin.councils) und denselben Tag (MeetingDate) haben.
    Sonst fehlt das IdSubject, es wird nichts geraten."""
    councils = {str(k): str(v) for k, v in cfg["bulletin"]["councils"].items()}
    out: dict[int, dict[str, str]] = {}
    for sid, own in _rows_by_subject(rows, sessions).items():
        found = {
            (councils.get(str(r.get("MeetingCouncilAbbreviation") or "")), _meeting_date(r))
            for r in own
        }
        if len(found) != 1:
            continue
        council, day = found.pop()
        if council is not None and valid_meeting(council, day):
            out[sid] = {"council": council, "date": day}
    return out


def build_segments(
    rows: list[dict],
    sessions: int | Iterable[int] | None,
    votes: dict[VoteKey, dict],
    number: str,
    cfg: dict,
    mask: Callable[[str], str],
) -> tuple[list[Segment], dict[VoteKey, int], int]:
    """Segmente pro IdSubject (nur Zeilen der Sessionen, None alle), Zuordnung Abstimmung ->
    Segment und Anzahl Abstimmungszeilen des Geschäfts ohne Abstimmung in den Rohdaten.

    Rat der Abstimmung aus MeetingCouncilAbbreviation (bulletin.councils), Session aus
    IdSession; fehlt eine Angabe oder die Abstimmung (Rat, Session, VoteId), bleibt die Zeile
    ohne Zuordnung."""
    b = cfg["bulletin"]
    speech, vote_type = {int(x) for x in b["speech_types"]}, int(b["vote_type"])
    councils = {str(k): str(v) for k, v in b["councils"].items()}
    names = {str(k): str(v) for k, v in (b.get("council_names") or {}).items()}
    by_subject = _rows_by_subject(rows, sessions)
    segments: list[Segment] = []
    assigned: dict[VoteKey, int] = {}
    unmatched = 0

    def new_segment(sid: int, r: dict) -> Segment:
        council = councils.get(str(r.get("MeetingCouncilAbbreviation") or ""))
        seg = Segment(len(segments), sid, council=council, date=_meeting_date(r))
        segments.append(seg)
        return seg

    def placed(seg: Segment, found: list[Motion]) -> list[Motion]:
        where = ", ".join(x for x in (names.get(seg.council or "", ""), seg.date) if x)
        return [dataclasses.replace(m, where=where) for m in found]

    for sid in sorted(by_subject):
        current: Segment | None = None
        tracker = PlaceTracker(cfg)
        for r in sorted(by_subject[sid], key=_sort_key):
            kind = r.get("Type")
            if kind in speech:
                if current is None or current.votes:
                    current = new_segment(sid, r)
                raw_text = str(r.get("Text") or "")
                parsed = parse_motions(raw_text, cfg, mask, tracker)
                if parsed is None:
                    text = clean_speech(raw_text, cfg, mask)
                else:
                    current.motions += placed(current, parsed[0])
                    text = parsed[1]
                if text:
                    current.speeches.append(text)
            elif kind == vote_type and str(r.get("VoteId") or "").isdigit():
                # Nummern sind nur pro Rat und Session eindeutig: ohne Rat keine Zuordnung.
                council = councils.get(str(r.get("MeetingCouncilAbbreviation") or ""))
                key = (council, int(r["IdSession"]), int(r["VoteId"])) if council else None
                if key is not None and key not in votes:
                    key = None
                if key is None:
                    if str(r.get("VoteBusinessShortNumber") or "") == number:
                        unmatched += 1
                    continue
                if (votes[key].get("business") or {}).get("number") != number:
                    continue
                if current is None:
                    current = new_segment(sid, r)
                current.votes.append(key)
                assigned.setdefault(key, current.index)
                # Anträge in der Abstimmungszeile (vor «Abstimmung»), nie das Ergebnis
                parsed = parse_motions(str(r.get("Text") or ""), cfg, mask, tracker)
                current.places.setdefault(key, tracker.place)
                if parsed is not None:
                    current.motions += [
                        dataclasses.replace(m, vote=key) for m in placed(current, parsed[0])
                    ]
    _set_drafts(segments, votes, re.compile(b["places"]["entry_vote"]))
    return segments, assigned, unmatched


def _set_drafts(segments: list[Segment], votes: dict[VoteKey, dict], entry: re.Pattern) -> None:
    """Vorlage je Segment: die der ersten Abstimmung mit Vorlage. Vor einer Abstimmung über das
    Eintreten (bulletin.places.entry_vote) und ohne Abstimmung geht es noch um die Vorlage
    davor im selben IdSubject (sonst beim Eintreten um die neue, ohne Abstimmung unbekannt)."""
    last: dict[int, int] = {}
    for seg in segments:
        own = [votes[k] for k in seg.votes if (_draft_number(votes[k]) or 0) >= 1]
        before = last.get(seg.subject)
        if not own:
            seg.draft = before
            continue
        first = _draft_number(own[0])
        opening = entry.search(str(own[0].get("subject") or ""))
        seg.draft = before if opening and before is not None else first
        last[seg.subject] = _draft_number(own[-1])


@dataclass
class Position:
    """Artikel (oder anderer Gegenstand) einer Vorlage mit Detailabstimmungen."""

    draft: int
    key: str
    law: str
    article: str | None  # Nummer, z. B. 2a
    votes: list[dict] = field(default_factory=list)
    segments: list[int] = field(default_factory=list)


def article_of(subject: str, cfg: dict) -> tuple[str, str, str | None]:
    """(Schlüssel, Erlass davor, Artikelnummer) aus vote.subject. Ohne Artikel ist der ganze
    Gegenstand der Schlüssel («Ersatz von Ausdrücken»)."""
    subject = " ".join(subject.split())
    m = re.search(cfg["votes"]["article_pattern"], subject)
    if not m:
        return subject, "", None
    law = re.sub(cfg["votes"]["law_dash_pattern"], " - ", subject[: m.start()])
    law = law.strip(" ,-–—")
    number = _article_number(m)
    article = f"Art. {number}"
    return (f"{law} {article}" if law else article), law, number


def _article_number(m: re.Match) -> str:
    """Artikelnummer eines Treffers von votes.article_pattern, «41 d» als «41d»."""
    return "".join(m.group("number").split())


def _vote_order(v: dict) -> tuple:
    return (str(v.get("start") or ""), v["_council"], v["number"])


def group_votes(
    votes: dict[VoteKey, dict], number: str, assigned: dict, cfg: dict
) -> tuple[dict[int, list[Position]], dict[int, list[dict]]]:
    """Detailabstimmungen pro Vorlage und Artikel (in der Folge der ersten Abstimmung) und die
    übrigen Abstimmungen pro Vorlage (Eintreten, Gesamtabstimmung usw., votes.skip_subject).
    Nur Abstimmungen mit Vorlage (draft.number ab 1). Seit 0.23.0 über alle Räte und
    Sessionen von votes: gleiche Vorlage und gleicher Schlüssel (article_of) ergeben einen
    Artikel."""
    skip = re.compile(cfg["votes"]["skip_subject"], re.IGNORECASE)
    detail: dict[int, dict[str, Position]] = {}
    other: dict[int, list[dict]] = {}
    mine = [v for v in votes.values() if (v.get("business") or {}).get("number") == number]
    for v in sorted(mine, key=_vote_order):
        draft = _draft_number(v)
        if draft is None or draft < 1:
            continue
        subject = str(v.get("subject") or "").strip()
        if not subject or skip.search(subject):
            other.setdefault(draft, []).append(v)
            continue
        key, law, art = article_of(subject, cfg)
        pos = detail.setdefault(draft, {}).setdefault(key, Position(draft, key, law, art))
        pos.votes.append(v)
        seg = assigned.get(vote_key(v))
        if seg is not None and seg not in pos.segments:
            pos.segments.append(seg)
    return {d: list(p.values()) for d, p in sorted(detail.items())}, dict(sorted(other.items()))


def cut(text: str, limit: int) -> str:
    """Text auf höchstens limit Zeichen, an einem Leerzeichen gekürzt, ohne Zusatz."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    return head.rsplit(" ", 1)[0] if " " in head else head


@dataclass
class Packed:
    text: str
    speeches: int
    speeches_sent: int
    chars: int
    chars_sent: int


def pack(speeches: list[str], cfg: dict, total: int, prefer: str, mentions: list[re.Pattern]):
    """Voten für den Auftrag: jedes höchstens segment.max_speech_chars, zusammen höchstens
    total Zeichen. Zuerst Voten, die den Artikel oder eine Minderheit nennen (mentions), dann
    die übrigen vom Ende (prefer end, nah an der Abstimmung) oder vom Anfang (start). Im
    Auftrag in der Folge der Beratung."""
    each = int(cfg["segment"]["max_speech_chars"])
    sep = "\n\n"
    capped = [cut(s, each) for s in speeches]
    hit = [i for i, s in enumerate(speeches) if any(p.search(s) for p in mentions)]
    rest = [i for i in range(len(speeches)) if i not in set(hit)]
    if prefer == "end":
        rest.reverse()
    chosen: set[int] = set()
    used = 0
    for i in hit + rest:
        add = len(capped[i]) + (len(sep) if chosen else 0)
        if used + add > total:
            continue
        chosen.add(i)
        used += add
    text = sep.join(capped[i] for i in sorted(chosen))
    return Packed(text, len(speeches), len(chosen), len(sep.join(speeches)), len(text))


def option_kinds(votes: Iterable[dict], cfg: dict) -> tuple[set[str], set[str]]:
    """Arten der Anträge (motions.option_kinds) und Nummern der Minderheiten, die Gegenstand und
    Bedeutung Ja/Nein der Abstimmungen nennen."""
    text = " ".join(
        " ".join(str(v.get(k) or "").split())
        for v in votes
        for k in ("meaningYes", "meaningNo", "subject")
    )
    kinds = {str(k) for k, rx in cfg["motions"]["option_kinds"].items() if re.search(rx, text)}
    romans = set(re.findall(cfg["segment"]["minority_pattern"], text))
    return kinds, romans


def _article_key(number: str) -> tuple[int, str]:
    m = re.match(r"(\d+)([a-z]*)", number)
    return (int(m.group(1)), m.group(2))


def listed_articles(text: str) -> list[tuple[str, str]]:
    """Artikel in einem Kopf oder Gegenstand als Bereiche (erster, letzter), auch in Listen
    («Art. 8a-8i», «Art. 5a; 6 Titel, Abs. 1; 7», «Art. 2 und 3»). Zahlen nach Abs., Bst. oder
    Ziff. bis zum nächsten «;» oder «Art.» sind keine Artikel. «Art. 41 d» gilt als 41d."""
    text = re.sub(r"(\bArt\.\s*\d+)\s([a-z])(?![\w.])", r"\1\2", text)
    out = []
    for part in re.split(r";|(?=\bArt\.)", text):
        m = re.match(r"\s*(?:Art\.)?\s*(?=\d+[a-z]*(?![\w.]))", part)
        if not m:
            continue
        items = re.sub(r"\s(?:und|sowie|bis)\s+(?=\d)", ", ", part[m.end() :])
        items = re.split(r"(?<!\w)[^\W\d_]{2,}", items)[0]  # bis zum ersten Wort
        for a, b in re.findall(r"(\d+[a-z]*)(?:\s*[-–]\s*(\d+[a-z]*))?", items):
            out.append((a, b or a))
    return out


def head_names(head: str, number: str) -> bool:
    """Nennt ein Artikel-Kopf den Artikel (listed_articles)?"""
    want = _article_key(number)
    return any(_article_key(a) <= want <= _article_key(b) for a, b in listed_articles(head))


def position_places(pos: Position, segments: list[Segment]) -> set[Place]:
    """Erlasse nach den Köpfen im Bulletin bei den Abstimmungen eines Artikels."""
    keys = [vote_key(v) for v in pos.votes]
    return {segments[i].places[k] for i in pos.segments for k in keys if k in segments[i].places}


def position_articles(pos: Position) -> list[str]:
    """Artikel, die die Gegenstände der Abstimmungen nennen («Art. 22 und 24», bei Bereichen
    Anfang und Ende), zuerst der Artikel des Schlüssels. Leer ohne Artikel."""
    if pos.article is None:
        return []
    named = [n for v in pos.votes for r in listed_articles(str(v.get("subject") or "")) for n in r]
    return list(dict.fromkeys([pos.article, *named]))


def _unique(motions: Iterable[Motion]) -> list[Motion]:
    """Gleiche Bezeichnung mit gleichem Wortlaut zum selben Kopf im selben Erlass nur einmal."""
    out: dict[tuple, Motion] = {}
    for m in motions:
        out.setdefault((m.label, m.text, m.head, m.place), m)
    return list(out.values())


def _elsewhere(m: Motion, places: set[Place]) -> bool:
    """Antrag steht nachweislich bei einem anderen Erlass als die Abstimmungen."""
    return bool(places) and m.place.annex is not None and m.place not in places


def _articles_match(m: Motion, numbers: list[str]) -> bool:
    return any(head_names(m.head, n) for n in numbers)


def _same_number(m: Motion, number: str) -> bool:
    """Kopf zu einem Artikel mit derselben Zahl («Art. 21b» zu «Art. 21»)."""
    digits = re.match(r"\d+", number).group(0)
    return any(re.match(r"\d+", n).group(0) == digits for n in re.findall(_HEAD_ARTICLE, m.head))


_HEAD_ARTICLE = r"\bArt\.\s*(\d+[a-z]*)"


def select_motions(pos: Position, segments: list[Segment], cfg: dict) -> list[Motion]:
    """Anträge eines Artikels (docs/texte.md, Probelauf, Anträge). Ohne Artikelnummer alle
    Anträge der Segmente seiner Abstimmungen. Mit Artikelnummer nur Anträge zu diesem Artikel
    und nie solche, die im Bulletin bei einem anderen Erlass stehen (_elsewhere, ausser in der
    Zeile einer eigenen Abstimmung); der erste Schritt mit einem Treffer gilt:
    (1) aus diesen Segmenten die, deren Kopf den Artikel nennt, deren Wortlaut einen Absatz mit
    dem Artikel beginnt oder die in der Abstimmungszeile einer seiner Abstimmungen stehen, dazu
    aus allen Segmenten desselben IdSubject zur selben Vorlage die, deren Kopf den Artikel im
    selben Erlass nennt;
    (2) die Minderheiten mit Nummer aus den Abstimmungen, die den Artikel irgendwo nennen
    (Fahne vorab gelesen, z. B. in der Eventualberatung), aus allen Segmenten des IdSubject zur
    selben Vorlage;
    (3) aus den eigenen Segmenten die zu einem Artikel mit derselben Zahl, wenn es genau ein
    solcher ist (Tippfehler im Gegenstand, «Art. 21» für «Art. 21b»).
    Davon pro Artikel nur die Arten und Minderheiten, die die Abstimmungen nennen (wenn es
    solche gibt). Gleiche Bezeichnung und gleicher Wortlaut nur einmal, in der Folge der
    Beratung."""
    kinds, romans = option_kinds(pos.votes, cfg)

    def wanted(m: Motion) -> bool:
        if m.kind not in kinds:
            return False
        return not (m.kind == "minority" and romans and m.roman and m.roman not in romans)

    numbers = position_articles(pos)
    own_motions = [m for i in sorted(pos.segments) for m in segments[i].motions]
    if not numbers:
        return _unique([m for m in own_motions if wanted(m)] or own_motions)
    listed = "|".join(map(re.escape, numbers))
    named = re.compile(rf"\bArt(?:ikel|\.)\s*(?:{listed})\b")
    own = {vote_key(v) for v in pos.votes}
    places = {p for p in position_places(pos, segments) if p.annex is not None}
    subjects = {segments[i].subject for i in pos.segments}
    around = [(i, m) for i, x in enumerate(segments) if x.subject in subjects for m in x.motions]
    found = [
        m
        for i, m in around
        if (
            i in pos.segments
            and (
                m.vote in own
                or (
                    not _elsewhere(m, places)
                    and (
                        _articles_match(m, numbers)
                        or any(named.match(line) for line in m.text.split("\n"))
                    )
                )
            )
        )
        or (segments[i].draft == pos.draft and m.place in places and _articles_match(m, numbers))
    ]
    if not found and romans:
        found = [
            m
            for i, m in around
            if m.kind == "minority"
            and segments[i].draft == pos.draft
            and not _elsewhere(m, places)
            and m.roman in romans
            and (_articles_match(m, numbers) or named.search(m.text))
        ]
    if not found:
        found = [
            m for m in own_motions if _same_number(m, numbers[0]) and not _elsewhere(m, places)
        ]
        if len({n for m in found for n in re.findall(_HEAD_ARTICLE, m.head)}) != 1:
            return []
    # Auswahl nach Arten pro Artikel: «Art. 18 und Art. 19» darf keinen der beiden verlieren
    groups: dict[str, list[Motion]] = {}
    for m in found:
        groups.setdefault(next((n for n in numbers if head_names(m.head, n)), ""), []).append(m)
    keep = {id(m) for g in groups.values() for m in ([x for x in g if wanted(x)] or g)}
    return _unique(m for m in found if id(m) in keep)


def referenced_motions(
    pos: Position,
    segments: list[Segment],
    chosen: list[Motion],
    cfg: dict,
    single_act: bool = False,
) -> list[Motion]:
    """Anträge im anderen Rat zum selben Artikel desselben Erlasses derselben Vorlage, wenn ein
    gewählter Antrag nur auf den Beschluss dieses Rats verweist (motions.refer_pattern,
    «Zustimmung zum Beschluss des Ständerates»). single_act: Der Entwurf hat nur einen Erlass,
    die Stelle im Bulletin spielt keine Rolle."""
    rx = re.compile(cfg["motions"]["refer_pattern"])
    names = {str(v): str(k) for k, v in cfg["bulletin"]["council_names"].items()}
    councils = {names.get(m.group("council")) for x in chosen for m in rx.finditer(x.text)}
    places = {p for p in position_places(pos, segments) if p.annex is not None}
    numbers = position_articles(pos)
    return _unique(
        m
        for x in segments
        if x.council in councils and x.draft == pos.draft
        for m in x.motions
        if m not in chosen
        and (single_act or m.place in places)
        and _articles_match(m, numbers)
        and not rx.search(m.text)
    )


@dataclass
class PackedMotions:
    text: str
    labels: list[str]
    kinds: set[str]
    found: int
    chars: int


def pack_motions(motions: list[Motion], cfg: dict, limit: str = "max_chars") -> PackedMotions:
    """Anträge für den Auftrag: je höchstens motions.max_block_chars, zusammen höchstens
    motions.<limit>, in ihrer Folge; ein Antrag, der nicht mehr passt, fällt weg."""
    mc = cfg["motions"]
    each, total = int(mc["max_block_chars"]), int(mc[limit])
    sep = "\n\n"
    parts: list[str] = []
    labels: list[str] = []
    kinds: set[str] = set()
    used = 0
    for m in motions:
        parts_where = [x for x in (m.where, f"zu {m.head}" if m.head else "") if x]
        where = f" ({', '.join(parts_where)})" if parts_where else ""
        block = f"[{m.label}]{where}\n{cut(m.text, each)}"
        add = len(block) + (len(sep) if parts else 0)
        if used + add > total:
            continue
        parts.append(block)
        labels.append(m.label)
        kinds.add(m.kind)
        used += add
    text = sep.join(parts)
    return PackedMotions(text, labels, kinds, len(motions), len(text))


def mention_patterns(pos: Position, cfg: dict) -> list[re.Pattern]:
    out = []
    if pos.article:
        out.append(re.compile(rf"\bArt(?:ikel|\.)\s*{re.escape(pos.article)}\b"))
    options = " ".join(
        str(v.get(k) or "") for v in pos.votes for k in ("meaningYes", "meaningNo", "subject")
    )
    for roman in sorted(set(re.findall(cfg["segment"]["minority_pattern"], options))):
        out.append(re.compile(rf"\bMinderheit\w*\s+{re.escape(roman)}\b"))
    return out


# --- Prüfungen ---------------------------------------------------------------------------------


def ai_level(verdict: str, lang: str, cfg: dict) -> str:
    """Stufe eines Befunds der KI-Prüfung (seit 0.23.0, vorlagen_probe.release): fail, wenn
    das Urteil unter blocking_kinds und die Sprache unter blocking_languages steht, sonst
    warn."""
    rel = cfg["release"]
    blocking = verdict in rel["blocking_kinds"] and lang in rel["blocking_languages"]
    return "fail" if blocking else "warn"


def finding_level(f: dict, cfg: dict) -> str:
    """Stufe eines gespeicherten Befunds nach der heutigen Konfiguration: ai_<Urteil> nach
    ai_level (Sprache aus lang, ohne lang de), jede andere Regel nach levels (fehlt sie dort:
    fail)."""
    check = str(f.get("check") or "")
    if check.startswith("ai_"):
        return ai_level(check[3:], str(f.get("lang") or "de"), cfg)
    return str(cfg["levels"].get(check, "fail"))


def _finding(cfg: dict, check: str, detail: str = "", lang: str = "de") -> dict:
    f = {"check": check, "level": "", "lang": lang, "detail": detail}
    f["level"] = finding_level(f, cfg)
    return f


def rule_findings(
    kind: str,
    sentence: str,
    quotes: list[str],
    sources: dict[str, str],
    settings: TextSettings,
    cfg: dict,
    names: NameMask,
    motion_kinds: Iterable[str] = (),
    by_commission: bool = False,
) -> tuple[list[dict], list[dict]]:
    """Regelprüfung eines Satzes (docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen»).
    motion_kinds: Arten der Anträge im Auftrag, by_commission: Entwurf einer Kommission.
    Ergebnis: Befunde und Zitate mit Fundstelle (Quelle oder None)."""
    out: list[dict] = []
    limits = cfg["limits"][kind]
    text = sentence.strip()
    if not text:
        return [_finding(cfg, "missing_text")], []
    if len(text) > int(limits["limit_chars"]):
        out.append(_finding(cfg, "too_long", f"{len(text)} Zeichen"))
    elif len(text) > int(limits["max_chars"]):
        out.append(_finding(cfg, "over_target", f"{len(text)} Zeichen"))
    if several_sentences(text):
        out.append(_finding(cfg, "several_sentences"))
    known: set[str] = set()
    for value in sources.values():
        known |= number_set(number_text(value, "de", settings))
    extra = sorted(sentence_numbers(text, "de", settings) - known)
    if extra:
        out.append(_finding(cfg, "number_not_in_source", ", ".join(extra)))
    if names.search(text):
        out.append(_finding(cfg, "person_name", "Name einer Person im Satz"))
    if names.mask in text:
        out.append(_finding(cfg, "name_mask", "Marke für einen Namen im Satz"))
    if any(names.mask in q for q in quotes):
        out.append(_finding(cfg, "name_mask", "Marke für einen Namen im Zitat"))
    if foreign := foreign_script(text):
        out.append(_finding(cfg, "foreign_script", f"«{foreign}»"))
    if kind == "artikel" and (m := re.search(cfg["no_content_pattern"], text)):
        out.append(_finding(cfg, "no_content", f"«{m.group(0)}»"))
    if by_commission and (m := re.search(cfg["authors"]["government_pattern"], text)):
        out.append(_finding(cfg, "wrong_author", f"«{m.group(0)}», Entwurf einer Kommission"))
    if re.search(cfg["result_pattern"], text, flags=re.IGNORECASE):
        out.append(_finding(cfg, "result_statement"))
    for term in settings.banned_terms("de"):
        m = re.search(term["term"], text, flags=re.IGNORECASE)
        if m:
            out.append(_finding(cfg, "banned_term", f"«{m.group(0)}»"))
    have = set(motion_kinds)
    for kind, rx in cfg["motions"]["stance_terms"].items():
        m = re.search(rx, text)
        if m and kind not in have:
            out.append(
                _finding(cfg, "stance_without_motion", f"«{m.group(0)}» ohne Antrag dieser Art")
            )
    placed = []
    q = cfg["quotes"]
    allowed = list(q["sources"])
    if not quotes:
        out.append(_finding(cfg, "quote_missing"))
    for quote in quotes:
        plain = normalize(quote)
        where = next((s for s in allowed if plain and plain in normalize(sources.get(s, ""))), None)
        placed.append({"text": quote, "source": where})
        if where is None:
            out.append(_finding(cfg, "quote_not_found", f"Zitat {len(placed)}"))
        elif not int(q["min_chars"]) <= len(plain) <= int(q["max_chars"]):
            out.append(_finding(cfg, "quote_length", f"Zitat {len(placed)}: {len(plain)} Zeichen"))
    return out, placed


def foreign_script(text: str) -> str:
    """Buchstaben ausserhalb der lateinischen Schrift, z. B. ein koreanisches Wort."""
    return "".join(
        c for c in text if c.isalpha() and ord(c) > 0x24F and "LATIN" not in unicodedata.name(c, "")
    )


def guillemets(text: str) -> str:
    """Anführungszeichen "…", „…“ und “…” als «…» (alle drei Sprachen)."""
    return re.sub('["„“]([^"„“”«»]+)["“”]', r"«\1»", text)


def status_of(findings: list[dict]) -> str:
    levels = {f["level"] for f in findings}
    return "fail" if "fail" in levels else "warn" if "warn" in levels else "ok"


def translation_findings(
    de: str, text: str, lang: str, settings: TextSettings, cfg: dict, names: NameMask
) -> list[dict]:
    """Regeln für eine Übersetzung (seit 0.23.0, docs/texte.md «Kurzbeschriebe zu Vorlagen»):
    missing_translation (leer), name_mask (Marke im Satz), person_name (Name wie beim
    Ersetzen), foreign_script (andere Schrift), translate.term_checks (falscher Fachbegriff,
    ausser der deutsche Satz trifft unless_de) und numbers_differ_between_languages:
    A = Zahlen des deutschen Satzes, B = der Übersetzung (je sentence_numbers in ihrer
    Sprache), W = Zahlen der Zahlwörter (word_numbers); Befund, wenn A − B − W(Übersetzung)
    oder B − A − W(de) nicht leer ist."""
    text = text.strip()
    if not text:
        return [_finding(cfg, "missing_translation", "", lang)]
    out = []
    if names.mask in text:
        out.append(_finding(cfg, "name_mask", "Marke für einen Namen im Satz", lang))
    if names.search(text):
        out.append(_finding(cfg, "person_name", "Name einer Person im Satz", lang))
    if foreign := foreign_script(text):
        out.append(_finding(cfg, "foreign_script", f"«{foreign}»", lang))
    for t in cfg["translate"]["term_checks"]:
        if t["lang"] != lang or (t.get("unless_de") and re.search(t["unless_de"], de)):
            continue
        if m := re.search(t["pattern"], text, flags=re.IGNORECASE):
            out.append(_finding(cfg, str(t["check"]), f"«{m.group(0)}»", lang))
    a, b = sentence_numbers(de, "de", settings), sentence_numbers(text, lang, settings)
    only_de = sorted(a - b - word_numbers(text, lang, settings))
    only_lang = sorted(b - a - word_numbers(de, "de", settings))
    if only_de or only_lang:
        detail = f"nur de: {only_de}, nur {lang}: {only_lang}"
        out.append(_finding(cfg, "numbers_differ_between_languages", detail, lang))
    return out


_FR_SPACE = "[ \u00a0\u202f]*"


def french_spacing(text: str) -> str:
    """Französische Typografie: schmales geschütztes Leerzeichen U+202F nach «, vor » und vor
    ; ! ? (nach einem Zeichen ausser Leerraum) sowie vor einem Doppelpunkt, auf den Leerraum
    oder das Ende folgt (nicht in 14:30 oder Adressen). Vorhandener Leerraum an diesen Stellen
    (Leerzeichen, U+00A0, U+202F) wird ersetzt."""
    text = re.sub(f"«{_FR_SPACE}", "«\u202f", text)
    text = re.sub(f"{_FR_SPACE}»", "\u202f»", text)
    text = re.sub(f"(?<=\\S){_FR_SPACE}([;!?])", "\u202f\\1", text)
    text = re.sub(f"(?<=\\S){_FR_SPACE}:(?=\\s|$)", "\u202f:", text)
    return text


# --- Modell ------------------------------------------------------------------------------------

WRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "sentence": {"type": "string"},
        "quotes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["sentence", "quotes"],
    "additionalProperties": False,
}
CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "reason": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["ok", "contradiction", "new_fact"]},
                    "words": {"type": "string"},
                },
                "required": ["id", "reason", "verdict", "words"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["sentences"],
    "additionalProperties": False,
}


def _validate_write(max_quotes: int) -> Callable[[dict], None]:
    def check(data: dict) -> None:
        if not isinstance(data.get("sentence"), str) or not data["sentence"].strip():
            raise ValueError("sentence fehlt")
        quotes = data.get("quotes")
        if not isinstance(quotes, list) or not all(isinstance(x, str) for x in quotes):
            raise ValueError("quotes ist keine Liste von Texten")
        if not 1 <= len(quotes) <= max_quotes:
            raise ValueError(f"quotes: 1 bis {max_quotes} Zitate")

    return check


def _validate_check(ids: list[str]) -> Callable[[dict], None]:
    def check(data: dict) -> None:
        items = data.get("sentences")
        if not isinstance(items, list):
            raise ValueError("sentences fehlt")
        seen = set()
        for x in items:
            if not isinstance(x, dict) or x.get("id") not in ids:
                raise ValueError(f"unbekannte ID {x.get('id') if isinstance(x, dict) else x}")
            if x.get("verdict") not in ("ok", "contradiction", "new_fact"):
                raise ValueError(f"{x['id']}: verdict ungültig")
            seen.add(x["id"])
        missing = [i for i in ids if i not in seen]
        if missing:
            raise ValueError(f"Urteile fehlen: {', '.join(missing)}")

    return check


def worst_case_chf(model: Model, system: str, user: str, attempts: int = 2) -> float:
    """Höchstkosten eines Aufrufs: pro Versuch ein Token pro Zeichen der Anfrage und
    max_tokens Ausgabe (wie llm.estimate_usage), mal Anzahl Versuche."""
    return attempts * model.cost_chf(len(system) + len(user), model.max_tokens)


def expected_chf(model: Model, chars: int, output_tokens: int, cfg: dict) -> float:
    """Erwartete Kosten nach vorlagen_probe.estimate (Zeichen pro Token, Ausgabe-Tokens)."""
    per = float(cfg["estimate"]["chars_per_token"])
    return model.cost_chf(round(chars / per), output_tokens)


@dataclass
class Call:
    """Ein Auftrag an ein Modell (Schreiben eines Satzes oder Prüfen mehrerer Sätze)."""

    role: str  # write | check
    system: str
    user: str


class Stop(Exception):
    """Kostendeckel erreicht: kein weiterer Auftrag."""


@dataclass
class Runner:
    budget: Budget
    clients: dict[str, LlmClient]

    def client(self, model: Model) -> LlmClient:
        if model.endpoint.name not in self.clients:
            self.clients[model.endpoint.name] = make_client(model.endpoint)
        return self.clients[model.endpoint.name]

    def ask(self, model: Model, call: Call, schema: dict, name: str, validate) -> tuple:
        """Ein Aufruf unter dem Kostendeckel. Vor dem Aufruf: Reicht der Deckel (Budget mit
        Reserve, docs/texte.md Kostendeckel) und reichen auch die Höchstkosten dieses Aufrufs
        (worst_case_chf) nicht mehr, folgt Stop. ModelError: Verbrauch zählt, Fehler zurück."""
        b = self.budget
        if b.exhausted() or (
            b.max_chf is not None
            and b.spent + worst_case_chf(model, call.system, call.user) >= b.max_chf
        ):
            b.reached, b.reason = True, "cost"
            raise Stop
        start = b.start()
        try:
            data, usage = self.client(model).complete_json(
                model, call.system, call.user, schema, name, validate
            )
            b.add(model, usage.as_dict())
            return data, usage.as_dict(model.price), None
        except ModelError as e:
            b.add(model, e.usage.as_dict())
            return None, e.usage.as_dict(model.price), str(e)
        finally:
            b.finish(start)


# --- Aufträge ----------------------------------------------------------------------------------


def _banned_list(settings: TextSettings) -> str:
    return ", ".join(f"«{t['term']}»" for t in settings.banned_terms("de")) or "–"


def system_prompt(name: str, prompts: dict, settings: TextSettings, cfg: dict) -> str:
    kind = "vorlage" if name == "vorlage" else "artikel"
    limits = cfg["limits"][kind]
    q = cfg["quotes"]
    values = {
        "max_chars": limits["max_chars"],
        "max_quotes": q["max_per_sentence"],
        "quote_min_chars": q["min_chars"],
        "quote_max_chars": q["max_chars"],
        "banned_terms": _banned_list(settings),
        "mask": cfg["names"]["mask"],
    }
    return render(prompts[name], **values)


REFERENCED = (
    "Anträge im anderen Rat zu diesem Artikel (nur um «Beschluss des Ständerates» oder "
    "«Beschluss des Nationalrates» zu verstehen; welcher Antrag dort galt, steht hier nicht)"
)


def _block(label: str, text: str | None) -> str:
    if not text:
        return f"{label}: nicht verfügbar"
    return f"{label}:\n<<<\n{text}\n>>>"


def _options(v: dict, mask: NameMask) -> str:
    yes = mask(str(v.get("meaningYes") or "").strip(), fuzzy=True) or "–"
    no = mask(str(v.get("meaningNo") or "").strip(), fuzzy=True) or "–"
    return f"Ja: «{' '.join(yes.split())}», Nein: «{' '.join(no.split())}»"


# --- Ausgabe -----------------------------------------------------------------------------------


def _mask_tree(value: Any, mask: NameMask) -> Any:
    """Letzte Sicherung vor dem Schreiben: Jeder Text der Ausgabe ohne Namen. URLs und
    Zeitstempel bleiben (sie enthalten keine Namen)."""
    if isinstance(value, str):
        return value if value.startswith("http") else mask(value)
    if isinstance(value, list):
        return [_mask_tree(x, mask) for x in value]
    if isinstance(value, dict):
        return {k: _mask_tree(x, mask) for k, x in value.items()}
    return value


def _labels(cfg: dict) -> dict[str, str]:
    return {str(k): str(v) for k, v in cfg["result_labels"].items()}


def vote_entry(v: dict, mask: NameMask, cfg: dict) -> dict:
    result = v.get("result") or {}
    return {
        "council": v["_council"],
        "session": v["_session"],
        "number": v["number"],
        "id": v.get("id"),
        "date": str(v.get("start") or "")[:10],
        "subject": " ".join(mask(str(v.get("subject") or ""), fuzzy=True).split()),
        "meaningYes": " ".join(mask(str(v.get("meaningYes") or ""), fuzzy=True).split()),
        "meaningNo": " ".join(mask(str(v.get("meaningNo") or ""), fuzzy=True).split()),
        # Ergebnis unverändert aus den Rohdaten (nur Anzahlen, keine Einzelstimmen)
        "result": {k: result[k] for k in _labels(cfg) if k in result},
    }


def _result_text(result: dict, cfg: dict) -> str:
    labels = _labels(cfg)
    return ", ".join(f"{labels[k]} {result[k]}" for k in labels if k in result) or "–"


def sentence_counts(record: dict) -> dict[str, int]:
    """Sätze nach Status (ok, warn, fail) und ohne Satz (open; davon noSource ohne Quelle)."""
    out = {"ok": 0, "warn": 0, "fail": 0, "open": 0, "noSource": 0}
    for d in record.get("drafts") or []:
        for s in [d.get("sentence") or {}] + [a.get("sentence") or {} for a in d["articles"]]:
            if s.get("text") or s.get("error"):
                status = s.get("status")
                out[status if status in ("ok", "warn", "fail") else "fail"] += 1
            else:
                out["open"] += 1
                out["noSource"] += s.get("open") == NO_SOURCE
    return out


def markdown(record: dict, cfg: dict) -> str:
    b = record["business"]
    lines = [
        f"# Probelauf Kurzbeschrieb Vorlagen: {b['number']}",
        "",
        "Nur zum Lesen, nicht veröffentlicht. Sätze von einem Sprachmodell, Zahlen und Ergebnisse "
        "aus den Rohdaten. Massgebend sind das Amtliche Bulletin und der Entwurf im Bundesblatt.",
        "",
        f"- Geschäft: {b['number']} {b['title']}",
        "- Sessionen: "
        + (
            ", ".join(
                f"{x['council'].upper()} {x['session']} ({x['votes']} Abstimmungen)"
                for x in record.get("sessions") or []
            )
            or "–"
        ),
        f"- Modelle: {record['models']['writer']['key']} schreibt, "
        f"{record['models']['checker']['key']} prüft (Hinweis)",
        f"- Konfiguration {record['configVersion']}, Prompts {record['promptVersion']} "
        f"({record['promptHash']})",
        f"- Kosten (geschätzt): CHF {record['cost']['chf']:.4f}",
    ]
    if record.get("note"):
        lines.append(f"- Hinweis: {record['note']}")
    if record.get("stopped"):
        lines.append(f"- {record['stopped']}: offene Sätze ohne Text")
    lines.append(f"- Abstimmungszeilen ohne Abstimmung in den Rohdaten: {record['unmatched']}")
    for src in record["sources"]["bulletinPages"][:3]:
        lines.append(f"- Bulletin (Abruf {src['downloaded_at']}): {src['url']}")
    if len(record["sources"]["bulletinPages"]) > 3:
        lines.append(f"- … {len(record['sources']['bulletinPages']) - 3} weitere Seiten im JSON")

    def sentence_block(s: dict | None) -> list[str]:
        if not s:
            return ["", "_Kein Satz._"]
        out = [""]
        if s.get("text"):
            out += [f"> {s['text']}", ""]
            for lang, text in (s.get("translations") or {}).items():
                out += [f"> {lang}: {text or '–'}", ""]
        elif s.get("open") == NO_SOURCE:
            out.append(f"_Kein Satz: {NO_SOURCE}._")
        else:
            out.append(f"_Kein Satz ({s.get('error') or s.get('open') or 'offen'})._")
        for q in s.get("quotes") or []:
            out.append(f"- Beleg ({q.get('source') or 'nicht gefunden'}): «{q['text']}»")
        out.append(f"- Prüfung: {s.get('status', '–')}")
        for f in s.get("findings") or []:
            detail = f": {f['detail']}" if f.get("detail") else ""
            out.append(f"  - {f['level']} {f['check']}{detail}")
        ai = s.get("ai")
        if ai:
            words = f" («{ai['words']}»)" if ai.get("words") else ""
            out.append(f"- KI-Prüfung de: {ai['verdict']}{words}, {ai.get('reason', '')}")
        for lang, x in (s.get("aiTranslation") or {}).items():
            words = f" («{x['words']}»)" if x.get("words") else ""
            out.append(f"- KI-Prüfung {lang}: {x['verdict']}{words}, {x.get('reason', '')}")
        if s.get("chf") is not None:
            out.append(f"- Kosten Schreiben: CHF {s['chf']:.4f}")
        return out

    bot = record.get("botschaft") or {}
    if bot.get("url"):
        state = "vorhanden" if bot.get("found") else f"fehlt ({bot.get('status')})"
        lines.append(
            f"- Botschaft: {bot['url']} ({state}, Abruf {bot.get('downloaded_at')}), "
            f"Übersicht {bot.get('overviewChars', 0)} Zeichen"
        )
    elif record.get("drafts"):
        lines.append(f"- Botschaft: {bot.get('note') or 'nicht gefunden'}")
    counts = sentence_counts(record)
    lines.append(
        f"- Sätze: {counts['ok']} ok, {counts['warn']} warn, {counts['fail']} fail, "
        f"{counts['open']} ohne Satz (davon {counts['noSource']} ohne Quelle)"
    )
    for d in record["drafts"]:
        lines += ["", f"## Vorlage {d['number']}: {d['title'] or '–'}", ""]
        pdf = d.get("pdf") or {}
        if pdf.get("url"):
            state = "vorhanden" if pdf.get("found") else f"fehlt ({pdf.get('status')})"
            lines.append(f"- Entwurf: {pdf['url']} ({state}, Abruf {pdf.get('downloaded_at')})")
        else:
            lines.append("- Entwurf: kein Bundesblatt in den Rohdaten")
        lines.append(f"- Sachüberschriften: {d['headings']}")
        lines.append(
            f"- Zeichen im Auftrag: Übersicht {d.get('overviewChars', 0)}, "
            f"Beratung {d.get('debateChars', 0)}"
        )
        lines += sentence_block(d.get("sentence"))
        for a in d["articles"]:
            lines += ["", f"### {a['label']}", ""]
            seg = a["segment"]
            mot = a.get("motions") or {}
            labels = ", ".join(mot.get("labels") or []) or "keine"
            lines.append(
                f"- Anträge im Auftrag: {labels} ({len(mot.get('labels') or [])} von "
                f"{mot.get('found', 0)} gefundenen)"
            )
            lines.append(
                f"- Zeichen im Auftrag: Antrag {mot.get('chars', 0)}, Beratung {seg['charsSent']}"
            )
            lines.append(
                f"- Beratung: {seg['speechesSent']} von {seg['speeches']} Voten, "
                f"{seg['charsSent']} von {seg['chars']} Zeichen"
            )
            if a.get("articleHeading"):
                lines.append(f"- Sachüberschrift im Entwurf: {a['articleHeading']}")
            for url in a.get("bulletin") or []:
                lines.append(f"- Bulletin: {url}")
            for v in a["votes"]:
                lines.append(
                    f"- Abstimmung {v['council'].upper()} {v['session']} {v['number']} "
                    f"({v['date']}), "
                    f"{v['subject']}: Ja «{v['meaningYes']}», Nein «{v['meaningNo']}»; "
                    f"Ergebnis {_result_text(v['result'], cfg)}"
                )
            lines += sentence_block(a.get("sentence"))
    return "\n".join(lines) + "\n"


# --- Lauf --------------------------------------------------------------------------------------


@dataclass
class Prepared:
    """Ein Geschäft mit allen Aufträgen, ohne Modell."""

    number: str
    record: dict
    tasks: list[dict]  # {"target": dict, "kind", "call", "sources"}
    mask: "NameMask | None" = None  # Namen der Rohdaten und des Bulletins dieses Geschäfts
    # Amtliche Titel pro Sprache (Geschäft unter 0, Vorlagen unter ihrer Nummer), unverändert
    titles: dict[int, dict[str, str]] = field(default_factory=dict)
    business_id: int | None = None


def _business_id(votes: dict, number: str) -> int | None:
    ids = {
        (v.get("business") or {}).get("id")
        for v in votes.values()
        if (v.get("business") or {}).get("number") == number
    }
    ids.discard(None)
    return min(ids) if ids else None


def _official_titles(snapshots: list[Path], b_id: int) -> dict[int, dict[str, str]]:
    """Amtliche Titel aus businesses/<id>_<lang>.json (neuster Abruf pro Sprache): Geschäft
    unter 0 (Feld title), Vorlagen unter drafts[].number ab 1. Leerraum zusammengefasst, sonst
    unverändert; fehlt eine Sprache, fehlt ihr Eintrag."""
    out: dict[int, dict[str, str]] = {}
    for lang in LANGS:
        payload = (load_business(snapshots, b_id, lang) or {}).get("payload") or {}
        if title := " ".join(str(payload.get("title") or "").split()):
            out.setdefault(0, {})[lang] = title
        for d in payload.get("drafts") or []:
            n = d.get("number") if isinstance(d, dict) else None
            if isinstance(n, int) and n >= 1:
                if title := " ".join(str(d.get("title") or "").split()):
                    out.setdefault(n, {})[lang] = title
    return out


def prepare_business(
    number: str,
    sessions: int | Iterable[int] | None,
    snapshots: list[Path],
    votes: dict,
    vote_sources: list[dict],
    store: RawStore,
    settings: TextSettings,
    cfg: dict,
    prompts: dict,
    member_names: tuple[set[str], set[str]],
    meta: dict,
) -> Prepared:
    """Rohdaten holen (Bulletin, Entwürfe), Segmente und Aufträge bilden. Kein Modell.

    sessions: nur Abstimmungen dieser Sessionen, None alle Sessionen mit Abstimmungen zum
    Geschäft in votes (seit 0.23.0). Artikel über Räte und Sessionen zusammengeführt."""
    wanted = _sessions(sessions)
    mine = {
        k: v
        for k, v in votes.items()
        if (v.get("business") or {}).get("number") == number and (wanted is None or k[1] in wanted)
    }
    b_id = _business_id(mine, number)
    stations: dict[tuple[str, int], int] = {}
    for council, session, _ in mine:
        stations[(council, session)] = stations.get((council, session), 0) + 1
    order = sorted(stations, key=lambda x: (x[1], x[0]))
    session_ids = sorted({s for _, s in stations})
    envelope = load_business(snapshots, b_id) if b_id is not None else None
    payload = (envelope or {}).get("payload") or {}
    record: dict[str, Any] = {
        **meta,
        "sessions": [{"council": c, "session": s, "votes": stations[(c, s)]} for c, s in order],
        "business": {
            "id": b_id,
            "number": number,
            "title": " ".join(str(payload.get("title") or "").split()),
        },
        "sources": {
            "business": {
                "url": (envelope or {}).get("url"),
                "downloaded_at": (envelope or {}).get("downloaded_at"),
            },
            "votes": [x for x in vote_sources if (x["council"], x["session"]) in stations],
            "bulletinPages": [],
            "bulletinSubjects": [],
        },
        "drafts": [],
        "unmatched": 0,
        "cost": {"chf": 0.0},
        "stopped": None,
    }
    if b_id is None:
        record["note"] = "keine Abstimmung zu diesem Geschäft in den Sessionen"
        return Prepared(number, record, [])
    _, rows, pages = fetch_bulletin(store, cfg, number)
    record["sources"]["bulletinPages"] = pages
    last, full = member_names
    s_last, s_full = speaker_names(rows)
    mask = NameMask.build(
        last | s_last, full | s_full, cfg, settings.raw.get("person_name_ignore") or []
    )
    segments, assigned, unmatched = build_segments(rows, session_ids, mine, number, cfg, mask)
    record["unmatched"] = unmatched
    public = cfg["bulletin"]["public_url"]
    used = sorted({seg.subject for seg in segments})
    meetings = subject_meetings(rows, session_ids, cfg)
    record["sources"]["bulletinSubjects"] = [
        {
            "subject": sid,
            "url": public.format(id=sid),
            "downloaded_at": max(
                (str(x.get("downloaded_at") or "") for x in pages if x.get("subject") == sid),
                default=None,
            ),
            **meetings.get(sid, {}),
        }
        for sid in used
    ]
    positions, others = group_votes(mine, number, assigned, cfg)
    drafts_raw = {d.get("number"): d for d in payload.get("drafts") or [] if isinstance(d, dict)}
    seg_cfg = cfg["segment"]
    overview = fetch_overview(store, cfg, list(drafts_raw.values()), record, mask)
    draft_numbers = sorted(set(positions) | set(others))
    official = _official_titles(snapshots, b_id)
    titles: dict[int, str] = {}
    for n in sorted({n for n in drafts_raw if isinstance(n, int) and n >= 1} | set(draft_numbers)):
        t = " ".join(str((drafts_raw.get(n) or {}).get("title") or "").split())
        if not t and positions.get(n):
            t = " ".join(
                str((positions[n][0].votes[0].get("draft") or {}).get("title") or "").split()
            )
        if t and not (official.get(n) or {}).get("de"):
            official.setdefault(n, {})["de"] = t
        titles[n] = mask(t)
    title_list = "\n".join(f"- Vorlage {n}: {t or 'ohne Titel'}" for n, t in titles.items())
    tasks: list[dict] = []
    for draft_no in draft_numbers:
        draft = drafts_raw.get(draft_no) or {}
        first_vote = (positions.get(draft_no) or [None])[0]
        title = titles.get(draft_no, "")
        entry: dict[str, Any] = {"number": draft_no, "title": title, "pdf": {}, "articles": []}
        parsed = Draft()
        ref = fedlex_reference(draft, cfg)
        if ref is not None:
            year, bbl = ref
            url = cfg["fedlex"]["pdf_url"].format(year=year, number=bbl)
            path, pmeta = store.get_file(f"fedlex/bbl-{year}-{bbl}.pdf", url)
            text = (
                pdf_text(path, float(cfg["fedlex"]["timeout_seconds"]))
                if path is not None
                else None
            )
            entry["pdf"] = {
                "url": url,
                "bbl": f"BBl {year} {bbl}",
                "downloaded_at": pmeta.get("downloaded_at"),
                "status": pmeta.get("status"),
                "attempts": pmeta.get("attempts"),
                "sha256": pmeta.get("sha256"),
                "found": text is not None,
            }
            if text:
                parsed = parse_draft(text, cfg)
        headed = parsed.headed()
        entry["headings"] = len(headed)
        record["drafts"].append(entry)
        heading_list = "\n".join(
            f"- Art. {a.number} {a.heading}" for a in headed[: int(seg_cfg["max_headings"])]
        )
        # Vorlage: Beratung der übrigen Abstimmungen (Eintreten usw.), sonst des ersten Artikels
        seg_ids = sorted(
            {assigned[k] for v in others.get(draft_no, []) if (k := vote_key(v)) in assigned}
        )
        if not seg_ids and first_vote is not None:
            seg_ids = first_vote.segments[:1]
        speeches = [s for i in seg_ids for s in segments[i].speeches]
        debate = pack(speeches, cfg, int(seg_cfg["max_debate_chars"]), "start", [])
        entry["overviewChars"] = len(overview)
        entry["debateChars"] = debate.chars_sent
        entry["sentence"] = {}
        if not overview and not heading_list:
            # Ohne Übersicht der Botschaft und ohne Sachüberschriften: kein Auftrag
            entry["sentence"]["open"] = NO_SOURCE
        else:
            author = commission_author(title, cfg)
            bbl_label = entry["pdf"].get("bbl", "Bundesblatt")
            bot_label = record["botschaft"].get("bbl", "Bundesblatt")
            user = "\n\n".join(
                [
                    f"Geschäft: {number} {record['business']['title']}",
                    "Vorlagen des Geschäfts:\n" + title_list,
                    f"Diese Vorlage: Vorlage {draft_no}: {title or 'ohne Titel'}"
                    + (f"\nEntwurf von: {author}, nicht vom Bundesrat" if author else ""),
                    _block(f"Übersicht der Botschaft ({bot_label})", overview),
                    _block(f"Sachüberschriften im Entwurf ({bbl_label})", heading_list),
                    _block("Beratung im Rat (Auszug aus dem Amtlichen Bulletin)", debate.text),
                ]
            )
            tasks.append(
                {
                    "target": entry["sentence"],
                    "kind": "vorlage",
                    "label": f"Vorlage {draft_no}",
                    "call": Call("write", system_prompt("vorlage", prompts, settings, cfg), user),
                    "sources": {
                        "beratung": debate.text,
                        "entwurf": "\n".join([title, heading_list]),
                        "botschaft": overview,
                        "titel": f"{number} {record['business']['title']} {title_list}",
                    },
                    "check": {
                        "Übersicht der Botschaft": overview,
                        "Sachüberschriften im Entwurf": heading_list,
                        "Vorlagen des Geschäfts": title_list,
                        "Beratung": debate.text,
                    },
                    "motionKinds": set(),
                    "byCommission": author is not None,
                    "draft": draft_no,
                }
            )
        for pos in positions.get(draft_no, []):
            places = position_places(pos, segments)
            art = find_article(parsed, pos.law, pos.article, places, cfg)
            art_text = cut(art.text, int(seg_cfg["max_article_chars"])) if art else ""
            chosen = select_motions(pos, segments, cfg)
            motions = pack_motions(chosen, cfg)
            other = pack_motions(
                referenced_motions(pos, segments, chosen, cfg, len(parsed.acts) == 1),
                cfg,
                "max_reference_chars",
            )
            speeches = [s for i in sorted(pos.segments) for s in segments[i].speeches]
            # Anträge stehen immer; die Voten bekommen den Rest von max_segment_chars
            room = max(0, int(seg_cfg["max_segment_chars"]) - motions.chars - other.chars)
            packed = pack(speeches, cfg, room, "end", mention_patterns(pos, cfg))
            label = " ".join(mask(pos.key, fuzzy=True).split())
            options = [
                f"- {v['_council'].upper()} {str(v.get('start') or '')[:10]}: "
                f"«{' '.join(mask(str(v.get('subject') or ''), fuzzy=True).split())}», "
                f"{_options(v, mask)}"
                for v in pos.votes
            ]
            subjects = sorted({segments[i].subject for i in pos.segments})
            a_entry: dict[str, Any] = {
                "key": pos.key,
                "label": label,
                "articleHeading": f"Art. {art.number} {art.heading}".strip() if art else None,
                "heading": (art.heading or None) if art else None,
                "votes": [vote_entry(v, mask, cfg) for v in pos.votes],
                "bulletin": [public.format(id=s) for s in subjects],
                "motions": {
                    "labels": motions.labels,
                    "found": motions.found,
                    "chars": motions.chars,
                    "referenced": other.labels,
                },
                "segment": {
                    "speeches": packed.speeches,
                    "speechesSent": packed.speeches_sent,
                    "chars": packed.chars,
                    "charsSent": packed.chars_sent,
                },
                "sentence": {},
            }
            entry["articles"].append(a_entry)
            if not motions.text and not packed.text and not art_text:
                # Ohne Antrag, Beratung und Entwurf gäbe es nur Vermutungen: kein Auftrag
                a_entry["sentence"]["open"] = "ohne Antrag, Beratung und Text im Entwurf"
                continue
            bbl_label = entry["pdf"].get("bbl", "Bundesblatt")
            options_text = "\n".join(options)
            user = "\n\n".join(
                [
                    f"Geschäft: {number} {record['business']['title']}",
                    f"Vorlage {draft_no}: {title or 'ohne Titel'}",
                    f"Artikel: {label}",
                    _block(
                        "Anträge (Wortlaut aus dem Amtlichen Bulletin, ohne Mitgliederlisten)",
                        motions.text,
                    ),
                    *([_block(REFERENCED, other.text)] if other.text else []),
                    _block(f"Text im Entwurf ({bbl_label})", art_text),
                    "Abstimmungen dazu (Gegenstand und Bedeutung von Ja und Nein, ohne Ergebnis):\n"
                    + options_text,
                    _block("Beratung im Rat (Auszug aus dem Amtlichen Bulletin)", packed.text),
                ]
            )
            tasks.append(
                {
                    "target": a_entry["sentence"],
                    "kind": "artikel",
                    "label": label,
                    "call": Call("write", system_prompt("artikel", prompts, settings, cfg), user),
                    "sources": {
                        "antrag": "\n\n".join(x for x in (motions.text, other.text) if x),
                        "beratung": packed.text,
                        "entwurf": art_text,
                        "titel": f"{number} {record['business']['title']} {title} {label}",
                        "abstimmung": options_text,
                    },
                    "check": {
                        "Anträge": motions.text,
                        "Anträge im anderen Rat": other.text,
                        "Text im Entwurf": art_text,
                        "Abstimmungen": options_text,
                        "Beratung": packed.text,
                    },
                    "motionKinds": motions.kinds,
                    "draft": draft_no,
                }
            )
    return Prepared(number, record, tasks, mask, official, b_id)


def commission_author(title: str, cfg: dict) -> str | None:
    """Kommission, von der der Entwurf stammt, aus dem amtlichen Titel («(Entwurf der SPK-S vom
    29.06.2026)»), sonst None."""
    m = re.search(cfg["authors"]["commission_pattern"], title)
    if m is None:
        return None
    return f"eine Kommission des {'Ständerats' if m.group('chamber') == 'S' else 'Nationalrats'}"


def fetch_overview(
    store: RawStore, cfg: dict, drafts: list[dict], record: dict, mask: Callable[[str], str]
) -> str:
    """Übersicht der Botschaft (botschaft_reference, overview_text), Namen ersetzt. Angaben
    zur Quelle unter record["botschaft"]."""
    ref = botschaft_reference(drafts, cfg)
    if ref is None:
        record["botschaft"] = {"found": False, "note": "keine Botschaft in den Rohdaten"}
        return ""
    year, bbl = ref
    url = cfg["fedlex"]["pdf_url"].format(year=year, number=bbl)
    path, meta = store.get_file(f"fedlex/bbl-{year}-{bbl}.pdf", url)
    text = None
    if path is not None:
        text = pdf_text(
            path, float(cfg["fedlex"]["timeout_seconds"]), int(cfg["botschaft"]["max_pages"])
        )
    overview = mask(overview_text(text, cfg)) if text else ""
    record["botschaft"] = {
        "url": url,
        "bbl": f"BBl {year} {bbl}",
        "downloaded_at": meta.get("downloaded_at"),
        "status": meta.get("status"),
        "attempts": meta.get("attempts"),
        "sha256": meta.get("sha256"),
        "found": text is not None,
        "overviewChars": len(overview),
    }
    return overview


def check_sources(batch: list[tuple[str, dict]]) -> list[tuple[str, str, str]]:
    """Quellen eines Auftrags der KI-Prüfung: (ID, Bezeichnung, Text) in der Folge der Sätze,
    gleiche Bezeichnung mit gleichem Text nur einmal (q1, q2, …)."""
    out: list[tuple[str, str, str]] = []
    seen: dict[tuple[str, str], str] = {}
    for _, task in batch:
        for name, text in task["check"].items():
            if text and (name, text) not in seen:
                seen[(name, text)] = f"q{len(out) + 1}"
                out.append((seen[(name, text)], name, text))
    return out


def check_call(batch: list[tuple[str, dict]], prompts: dict, record: dict) -> Call:
    """Auftrag der KI-Prüfung (seit 0.22.1): zuerst die Quellen, die die Schreiber dieser
    Sätze erhielten (check_sources), dann jeder Satz mit seinen Zitaten und den IDs seiner
    Quellen."""
    sources = check_sources(batch)
    ids = {(name, text): sid for sid, name, text in sources}
    parts = [f"Geschäft: {record['business']['number']} {record['business']['title']}"]
    for sid, name, text in sources:
        parts.append(f"Quelle {sid} ({name}):\n<<<\n{text}\n>>>")
    for sid, task in batch:
        s = task["target"]
        own = [ids[(n, t)] for n, t in task["check"].items() if t]
        lines = [
            f"Satz {sid} ({task['label']}): {s['text']}",
            f"  Quellen: {', '.join(own) or 'keine'}",
        ]
        for q in s.get("quotes") or []:
            lines.append(f"  Zitat ({q.get('source') or 'ohne Fundstelle'}): «{q['text']}»")
        parts.append("\n".join(lines))
    return Call("check", prompts["check_vorlage"], "\n\n".join(parts))


def translation_call(
    batch: list[tuple[str, dict]],
    lang: str,
    settings: TextSettings,
    cfg: dict,
    src: BusinessSource | None,
    titles: dict[int, dict[str, str]],
) -> Call:
    """Auftrag zur Übersetzung (seit 0.23.0): System wie bei den KI-Texten
    (config/prompts/translate.md, generate.translation_system), dann amtliche Angaben und
    Begriffsliste der Zielsprache (wie dort), die amtlichen Titel der Vorlagen in der
    Zielsprache und jeder deutsche Satz mit seiner ID <Sprache>.<vorlage|artikel>.<Nummer>,
    der Art und dem Zielwert der Länge."""
    from .generate import _glossary_block, _official, translation_system

    parts = []
    if src is not None:
        parts.append(
            _official(src, lang) + _glossary_block(src, [settings.base_language, lang], rules=True)
        )
    named = [(n, t[lang]) for n, t in sorted(titles.items()) if n >= 1 and t.get(lang)]
    if named:
        parts.append(
            "Amtliche Titel der Vorlagen in der Zielsprache:\n"
            + "\n".join(f"- Vorlage {n}: {t}" for n, t in named)
        )
    german = " ".join(t["target"]["text"] for _, t in batch)
    terms = [x for x in cfg["translate"]["terms"] if re.search(x["pattern"], german)]
    if terms:
        parts.append(
            "Begriffe der Beratung, immer so übersetzen:\n"
            + "\n".join(f"- «{x['de']}»: «{x[lang]}»" for x in terms)
        )
    lines = []
    for sid, t in batch:
        what = (
            "Kurzbeschrieb einer Vorlage"
            if t["kind"] == "vorlage"
            else f"Kurzbeschrieb eines Artikels, {t['label']}"
        )
        limit = cfg["limits"][t["kind"]]["max_chars"]
        lines.append(f"[{sid}] ({what}, höchstens {limit} Zeichen) {t['target']['text']}")
    parts.append("Deutsche Sätze:\n" + "\n".join(lines))
    parts.append(f"Zu übersetzen: {', '.join(sid for sid, _ in batch)}")
    return Call("translate", translation_system(settings, lang), "\n\n".join(parts))


def translation_check_call(
    batch: list[tuple[str, dict]], lang: str, prompts: dict, settings: TextSettings, record: dict
) -> Call:
    """KI-Prüfung einer Übersetzung (check_vorlage_translation.md): jeder Satz mit ID und
    darunter dem deutschen Satz."""
    system = render(
        prompts["check_vorlage_translation"],
        language=settings.raw["language_rules"][lang]["name"],
    )
    parts = [f"Geschäft: {record['business']['number']}"]
    for sid, t in batch:
        s = t["target"]
        parts.append(
            f"Satz {sid} ({t['label']}): {s['translations'][lang]}\n  Deutsch: {s['text']}"
        )
    return Call("check", system, "\n\n".join(parts))


@dataclass
class ProbeResult:
    files: list[Path] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    error: str | None = None
    estimate: dict[str, dict] = field(default_factory=dict)
    counts: dict[str, dict] = field(default_factory=dict)
    content: list[Path] = field(default_factory=list)  # geschriebene Inhalte (--content)
    kept: list[Path] = field(default_factory=list)  # Inhalte mit Freigabe, nicht überschrieben


def _write(out: Path, prepared: Prepared, cfg: dict, mask: NameMask) -> list[Path]:
    record = _mask_tree(prepared.record, prepared.mask or mask)
    safe = re.sub(r"[^0-9A-Za-z.]", "_", prepared.number)
    jpath, mpath = out / f"{safe}.json", out / f"{safe}.md"
    jpath.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    mpath.write_text(markdown(record, cfg), encoding="utf-8")
    return [jpath, mpath]


def task_groups(tasks: list[dict]) -> list[list[dict]]:
    """Aufträge pro Vorlage, in ihrer Folge (Schreiben, danach Prüfen dieser Sätze)."""
    groups: dict[int, list[dict]] = {}
    for t in tasks:
        groups.setdefault(int(t["draft"]), []).append(t)
    return list(groups.values())


def estimate(
    prepared: Prepared,
    writer: Model,
    checker: Model,
    cfg: dict,
    check_prompt: str = "",
    translate: bool = False,
    translate_prompt: str = "",
) -> dict:
    """Kostenschätzung eines Geschäfts ohne Modell: erwartet (estimate) und höchstens
    (worst_case_chf). Prüfung (seit 0.22.1) wie im Lauf in Gruppen von check_batch pro
    Vorlage, jede Quelle einmal pro Auftrag (check_sources); pro Satz dazu Satz und Zitate in
    voller Länge (limits.<Art>.max_chars × (1 + quotes.max_per_sentence)). Mit translate (seit
    0.23.0) für jede Sprache aus translate.languages die Übersetzung aller Sätze in Aufträgen
    von translate.batch (Prompt, estimate.translate_context_chars und pro Satz
    limits.<Art>.max_chars + 80 Zeichen) und ihre KI-Prüfung in Aufträgen von
    check_translation_batch (pro Satz 2 × limits.<Art>.max_chars + 80 Zeichen)."""
    out_cfg = cfg["estimate"]["output_tokens"]
    exp = worst = worst_check = 0.0
    for t in prepared.tasks:
        c = t["call"]
        exp += expected_chf(writer, len(c.system) + len(c.user), int(out_cfg["write"]), cfg)
        worst += worst_case_chf(writer, c.system, c.user)
    size = int(cfg["check_batch"])
    per_quote = 1 + int(cfg["quotes"]["max_per_sentence"])
    for group in task_groups(prepared.tasks):
        for k in range(0, len(group), size):
            batch = [(f"s{i + 1}", t) for i, t in enumerate(group[k : k + size])]
            chars = sum(len(text) + len(name) + 20 for _, name, text in check_sources(batch))
            chars += sum(
                int(cfg["limits"][t["kind"]]["max_chars"]) * per_quote + 80 for _, t in batch
            )
            exp += expected_chf(
                checker,
                chars + len(check_prompt),
                int(out_cfg["check_per_sentence"]) * len(batch),
                cfg,
            )
            worst_check += 2 * checker.cost_chf(chars + len(check_prompt), checker.max_tokens)
    if translate:
        translator = dataclasses.replace(writer, max_tokens=int(cfg["max_tokens"]["translate"]))
        chars_of = [int(cfg["limits"][t["kind"]]["max_chars"]) for t in prepared.tasks]
        context = int(cfg["estimate"]["translate_context_chars"])
        for _ in cfg["translate"]["languages"]:
            step = int(cfg["translate"]["batch"])
            for k in range(0, len(chars_of), step):
                part = chars_of[k : k + step]
                chars = len(translate_prompt) + context + sum(n + 80 for n in part)
                out_tokens = int(out_cfg["translate_per_sentence"]) * len(part)
                exp += expected_chf(translator, chars, out_tokens, cfg)
                worst_check += 2 * translator.cost_chf(chars, translator.max_tokens)
            step = int(cfg["check_translation_batch"])
            for k in range(0, len(chars_of), step):
                part = chars_of[k : k + step]
                chars = 1500 + sum(2 * n + 80 for n in part)
                out_tokens = int(out_cfg["check_translation_per_sentence"]) * len(part)
                exp += expected_chf(checker, chars, out_tokens, cfg)
                worst_check += 2 * checker.cost_chf(chars, checker.max_tokens)
    return {
        "sentences": len(prepared.tasks),
        "articles": sum(len(d["articles"]) for d in prepared.record["drafts"]),
        "drafts": len(prepared.record["drafts"]),
        "noSource": sum(
            1
            for d in prepared.record["drafts"]
            if (d.get("sentence") or {}).get("open") == NO_SOURCE
        ),
        "inputChars": sum(len(t["call"].system) + len(t["call"].user) for t in prepared.tasks),
        "expectedChf": round(exp, 4),
        "worstCaseWriteChf": round(worst, 4),
        "worstCaseChf": round(worst + worst_check, 4),
    }


def _ai_entry(item: dict) -> dict:
    return {k: str(item.get(k) or "") for k in ("verdict", "reason", "words")}


def _run_tasks(
    prepared: Prepared,
    runner: Runner,
    writer: Model,
    checker: Model,
    settings: TextSettings,
    cfg: dict,
    prompts: dict,
    mask: NameMask,
    translate: bool = False,
    src: BusinessSource | None = None,
) -> None:
    """Schreiben und Prüfen eines Geschäfts: pro Vorlage zuerst alle Sätze, dann die
    KI-Prüfung dieser Sätze in Gruppen von check_batch (Stufe nach release, ai_level). Mit
    translate danach Übersetzung und Prüfung in fr und it (_run_translations)."""
    record = prepared.record
    mask = prepared.mask or mask
    before = runner.budget.spent
    try:
        for group in task_groups(prepared.tasks):
            written = []
            for t in group:
                s = t["target"]
                data, usage, error = runner.ask(
                    writer,
                    t["call"],
                    WRITE_SCHEMA,
                    f"probe_{t['kind']}",
                    _validate_write(int(cfg["quotes"]["max_per_sentence"])),
                )
                s["usage"] = usage
                s["chf"] = usage.get("chf", 0.0)
                if data is None:
                    s.update(
                        {
                            "error": error,
                            "status": "fail",
                            "findings": [_finding(cfg, "model_error", "keine gültige Antwort")],
                        }
                    )
                    continue
                text = guillemets(" ".join(data["sentence"].split()))
                quotes = [" ".join(q.split()) for q in data["quotes"]]
                findings, placed = rule_findings(
                    t["kind"],
                    text,
                    quotes,
                    t["sources"],
                    settings,
                    cfg,
                    mask,
                    t["motionKinds"],
                    bool(t.get("byCommission")),
                )
                s.update(
                    {
                        "text": text,
                        "quotes": placed,
                        "findings": findings,
                        "status": status_of(findings),
                    }
                )
                written.append(t)
            size = int(cfg["check_batch"])
            for k in range(0, len(written), size):
                batch = [(f"s{k + i + 1}", t) for i, t in enumerate(written[k : k + size])]
                call = check_call(batch, prompts, record)
                data, usage, error = runner.ask(
                    checker,
                    call,
                    CHECK_SCHEMA,
                    "probe_check",
                    _validate_check([i for i, _ in batch]),
                )
                record.setdefault("checkUsage", []).append(usage)
                for sid, t in batch:
                    s = t["target"]
                    if data is None:
                        s["ai"] = {"verdict": "unchecked", "reason": error or ""}
                        s["findings"].append(_finding(cfg, "missing_ai_check", "ohne Urteil"))
                        s["status"] = status_of(s["findings"])
                        continue
                    item = next(x for x in data["sentences"] if x["id"] == sid)
                    ai = _ai_entry(item)
                    s["ai"] = ai
                    if ai["verdict"] != "ok":
                        s["findings"].append(
                            _finding(cfg, f"ai_{ai['verdict']}", ai["words"] or ai["reason"])
                        )
                        s["status"] = status_of(s["findings"])
        if translate:
            _run_translations(prepared, runner, writer, checker, settings, cfg, prompts, mask, src)
    except Stop:
        record["stopped"] = "Kostendeckel erreicht"
        for t in prepared.tasks:
            if not t["target"].get("text") and not t["target"].get("error"):
                t["target"]["open"] = "offen (Kostendeckel)"
        raise
    finally:
        record["cost"] = {"chf": round(runner.budget.spent - before, 6)}


def _run_translations(
    prepared: Prepared,
    runner: Runner,
    writer: Model,
    checker: Model,
    settings: TextSettings,
    cfg: dict,
    prompts: dict,
    mask: NameMask,
    src: BusinessSource | None,
) -> None:
    """Übersetzung (seit 0.23.0, nur --content): alle Sätze mit Text und ohne Befund fail in
    de, pro Sprache aus translate.languages in Aufträgen von translate.batch (translation_call,
    Schreiber mit max_tokens.translate). Danach Regeln (translation_findings, fr mit
    french_spacing) und KI-Prüfung pro Sprache in Aufträgen von check_translation_batch, Stufe
    nach release (ai_level). Satz-IDs <Sprache>.<Art>.<Nummer des Auftrags ab 1>."""
    from .generate import _translation_validator, translation_schema

    record = prepared.record
    todo = [
        (i, t)
        for i, t in enumerate(prepared.tasks, start=1)
        if t["target"].get("text") and t["target"].get("status") != "fail"
    ]
    translator = dataclasses.replace(writer, max_tokens=int(cfg["max_tokens"]["translate"]))
    languages = [str(x) for x in cfg["translate"]["languages"]]
    size = int(cfg["translate"]["batch"])
    for lang in languages:
        for k in range(0, len(todo), size):
            batch = [(f"{lang}.{t['kind']}.{i}", t) for i, t in todo[k : k + size]]
            ids = [sid for sid, _ in batch]
            call = translation_call(batch, lang, settings, cfg, src, prepared.titles)
            data, usage, error = runner.ask(
                translator,
                call,
                translation_schema(ids),
                "probe_translation",
                _translation_validator(ids),
            )
            record.setdefault("translateUsage", []).append(usage)
            got = {x["id"]: x["text"] for x in (data or {}).get("sentences") or []}
            for sid, t in batch:
                s = t["target"]
                text = guillemets(" ".join(str(got.get(sid) or "").split()))
                if lang == "fr":
                    text = french_spacing(text)
                s.setdefault("translations", {})[lang] = text
                found = translation_findings(s["text"], text, lang, settings, cfg, mask)
                if not text and error:
                    found[0]["detail"] = "keine gültige Antwort"
                s["findings"] += found
                s["status"] = status_of(s["findings"])
    step = int(cfg["check_translation_batch"])
    for lang in languages:
        items = [t for _, t in todo if (t["target"].get("translations") or {}).get(lang)]
        for k in range(0, len(items), step):
            batch = [(f"s{j + 1}", t) for j, t in enumerate(items[k : k + step])]
            call = translation_check_call(batch, lang, prompts, settings, record)
            data, usage, error = runner.ask(
                checker,
                call,
                CHECK_SCHEMA,
                "probe_check_translation",
                _validate_check([i for i, _ in batch]),
            )
            record.setdefault("checkUsage", []).append(usage)
            for sid, t in batch:
                s = t["target"]
                if data is None:
                    s.setdefault("aiTranslation", {})[lang] = {
                        "verdict": "unchecked",
                        "reason": error or "",
                    }
                    continue
                ai = _ai_entry(next(x for x in data["sentences"] if x["id"] == sid))
                s.setdefault("aiTranslation", {})[lang] = ai
                if ai["verdict"] != "ok":
                    detail = ai["words"] or ai["reason"]
                    s["findings"].append(_finding(cfg, f"ai_{ai['verdict']}", detail, lang))
                    s["status"] = status_of(s["findings"])


# --- Inhalte (content/vorlagen/<id>.yaml) ------------------------------------------------------

CONTENT = ROOT / "content" / "vorlagen"
CONTENT_ORDER = ("id", "number", "title", "review", "drafts", "sources", "generated")
PROTECTED_REVIEW = ("reviewed", "rejected")


def new_review() -> dict:
    """Freigabe wie bei content/businesses (review.status, Sprachen von Hand freigegeben)."""
    return {"status": "unreviewed", "date": None, "languages": [], "note": None}


def protected(existing: dict | None) -> bool:
    """Eine Datei mit Eingriff von Hand wird nie überschrieben: review.status reviewed oder
    rejected, oder review.languages nicht leer."""
    review = (existing or {}).get("review") or {}
    return review.get("status") in PROTECTED_REVIEW or bool(review.get("languages"))


def content_sentence(s: dict | None, cfg: dict) -> dict | None:
    """Satz für die Ablage: Status, Texte pro Sprache, Belege, Befunde (mit Sprache) und
    KI-Prüfung pro Sprache. None, wenn es keinen Auftrag gab oder er offen blieb. Fehlt eine
    Übersetzung (nicht übersetzt, weil de fail hatte, oder Kostendeckel), kommt pro Sprache
    ein Befund missing_translation dazu; hat der deutsche Satz kein Urteil der KI-Prüfung
    (Fehler, Kostendeckel), ein Befund missing_ai_check (de)."""
    if not s or not (s.get("text") or s.get("error")):
        return None
    langs = [str(x) for x in cfg["translate"]["languages"]]
    translations = s.get("translations") or {}
    texts = {"de": s.get("text") or ""} | {lang: translations.get(lang, "") for lang in langs}
    findings = [
        {k: f[k] for k in ("check", "level", "lang", "detail") if k in f}
        for f in s.get("findings") or []
    ]
    for lang in langs:
        if lang not in translations:
            findings.append(_finding(cfg, "missing_translation", "nicht übersetzt", lang))
    judged = (s.get("ai") or {}).get("verdict") in ("ok", "contradiction", "new_fact")
    if texts["de"] and not judged and not any(f["check"] == "missing_ai_check" for f in findings):
        findings.append(_finding(cfg, "missing_ai_check", "ohne Urteil"))
    out: dict[str, Any] = {
        "status": status_of(findings),
        "texts": texts,
        "quotes": [{"text": q["text"], "source": q.get("source")} for q in s.get("quotes") or []],
        "findings": findings,
    }
    ai = ({"de": s["ai"]} if s.get("ai") else {}) | dict(s.get("aiTranslation") or {})
    if ai:
        out["ai"] = ai
    return out


def _fedlex(meta: dict | None) -> dict | None:
    if not meta or not meta.get("url"):
        return None
    return {
        "bbl": meta.get("bbl"),
        "url": meta["url"],
        "downloadedAt": meta.get("downloaded_at"),
        "sha256": meta.get("sha256"),
        "found": bool(meta.get("found")),
    }


def content_record(
    prepared: Prepared,
    cfg: dict,
    models: dict[str, dict],
    today: str,
    existing: dict | None = None,
) -> dict:
    """Ablage eines Geschäfts (docs/texte.md «Kurzbeschriebe zu Vorlagen», Ablage). Die
    Freigabe (review) einer bestehenden Datei bleibt."""
    rec = prepared.record
    b = rec["business"]
    drafts = []
    for d in rec["drafts"]:
        sentence = content_sentence(d.get("sentence"), cfg)
        entry: dict[str, Any] = {
            "number": d["number"],
            "title": dict(prepared.titles.get(d["number"]) or {}),
            "fedlex": _fedlex(d.get("pdf")),
            "sentence": sentence,
        }
        if sentence is None:
            entry["open"] = (d.get("sentence") or {}).get("open") or "offen"
        articles = []
        for a in d["articles"]:
            s = content_sentence(a.get("sentence"), cfg)
            item: dict[str, Any] = {
                "key": a["key"],
                "heading": a.get("heading"),
                "votes": [
                    {
                        "council": v["council"],
                        "session": v["session"],
                        "voteNumber": v["number"],
                        "voteId": None if v.get("id") is None else str(v["id"]),
                    }
                    for v in a["votes"]
                ],
                "bulletin": list(a.get("bulletin") or []),
                "sentence": s,
            }
            if s is None:
                item["open"] = (a.get("sentence") or {}).get("open") or "offen"
            articles.append(item)
        entry["articles"] = articles
        drafts.append(entry)
    src = rec["sources"]
    return {
        "id": b["id"],
        "number": b["number"],
        "title": dict(prepared.titles.get(0) or {"de": b["title"]}),
        "review": dict((existing or {}).get("review") or new_review()),
        "drafts": drafts,
        "sources": {
            "business": {
                "url": BUSINESS_URL.format(b["id"]),
                "downloadedAt": src["business"].get("downloaded_at"),
            },
            "votes": [
                {
                    "council": x["council"],
                    "session": x["session"],
                    "url": x.get("url"),
                    "downloadedAt": x.get("downloaded_at"),
                }
                for x in src["votes"]
            ],
            "bulletin": [
                {
                    "subjectId": x["subject"],
                    "url": x["url"],
                    "downloadedAt": x["downloaded_at"],
                    **{k: x[k] for k in ("council", "date") if k in x},
                }
                for x in src.get("bulletinSubjects") or []
            ],
            "botschaft": _fedlex(rec.get("botschaft")),
        },
        "generated": {
            "date": today,
            "rule": "docs/texte.md, Kurzbeschriebe zu Vorlagen",
            "configVersion": rec.get("configVersion"),
            "promptVersion": rec.get("promptVersion"),
            "promptHash": rec.get("promptHash"),
            **models,
            "sessions": list(rec.get("sessions") or []),
            "unmatched": rec.get("unmatched", 0),
            "cost": {"chf": (rec.get("cost") or {}).get("chf", 0.0)},
            "stopped": rec.get("stopped"),
        },
    }


def content_header(record: dict) -> str:
    return (
        f"# Kurzbeschriebe zu Vorlagen und Artikeln von Geschäft {record.get('number')}, "
        "erzeugt mit `python -m pipeline.texts vorlagen-probe --content`.\n"
        "# Sätze von einem Sprachmodell, Zahlen und Ergebnisse nur aus den Rohdaten. Regeln und\n"
        "# Freigabe: docs/texte.md, «Kurzbeschriebe zu Vorlagen».\n"
    )


def dump_content(record: dict) -> str:
    from .store import _Dumper

    ordered = {k: record[k] for k in CONTENT_ORDER if k in record}
    ordered |= {k: v for k, v in record.items() if k not in ordered}
    body = yaml.dump(ordered, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=100_000)
    return content_header(record) + body


def content_path(business_id: int, folder: Path = CONTENT) -> Path:
    return folder / f"{business_id}.yaml"


def read_content(path: Path) -> dict:
    return load_yaml(path.read_text(encoding="utf-8"))


def write_content(
    prepared: Prepared, folder: Path, cfg: dict, models: dict[str, dict], today: str
) -> tuple[Path, bool]:
    """Schreibt content/vorlagen/<id>.yaml. (Pfad, geschrieben); eine geschützte Datei
    (protected) bleibt unverändert."""
    path = content_path(int(prepared.business_id or 0), folder)
    existing = read_content(path) if path.exists() else None
    if protected(existing):
        return path, False
    record = content_record(prepared, cfg, models, today, existing)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_content(record), encoding="utf-8")
    return path, True


def content_problems(record: Any, cfg: dict, name: str) -> list[str]:
    """Form einer Datei content/vorlagen/<id>.yaml (tests/test_vorlagen_content.py, Workflow
    «Probelauf Vorlagen» vor dem Pull Request): Meldungen ohne Satztext."""
    if not isinstance(record, dict):
        return [f"{name}: kein Objekt"]
    out = []
    if f"{record.get('id')}.yaml" != name:
        out.append(f"{name}: id passt nicht zum Dateinamen")
    if missing := [k for k in CONTENT_ORDER if k not in record]:
        out.append(f"{name}: fehlt {', '.join(missing)}")
    status = (record.get("review") or {}).get("status")
    if status not in ("unreviewed", "reviewed", "rejected", "source_changed"):
        out.append(f"{name}: review.status ungültig")
    mark = str(cfg["names"]["mask"])
    for d in record.get("drafts") or []:
        items = [(f"Vorlage {d.get('number')}", d.get("sentence"))] + [
            (f"Vorlage {d.get('number')} {a.get('key')}", a.get("sentence"))
            for a in d.get("articles") or []
        ]
        for where, s in items:
            if s is None:
                continue
            if not isinstance(s, dict) or not isinstance(s.get("texts"), dict):
                out.append(f"{name}: {where}: Satz ohne texts")
                continue
            if s.get("status") != status_of(s.get("findings") or []):
                out.append(f"{name}: {where}: status passt nicht zu den Befunden")
            if sentence_release(s, cfg) and any(mark in str(t) for t in s["texts"].values()):
                out.append(f"{name}: {where}: Marke im erscheinenden Satz")
        for a in d.get("articles") or []:
            for v in a.get("votes") or []:
                if set(v) != {"council", "session", "voteNumber", "voteId"}:
                    out.append(f"{name}: Vorlage {d.get('number')} {a.get('key')}: Abstimmung")
    return out


# --- Freigabe (Export) -------------------------------------------------------------------------


def sentence_release(sentence: dict | None, cfg: dict, langs: Iterable[str] = LANGS) -> str | None:
    """Erscheint ein Satz der Ablage? (docs/texte.md «Kurzbeschriebe zu Vorlagen», Freigabe)

    Ja, wenn sentence ein Objekt ist, texts für jede Sprache aus langs einen nicht leeren Text
    ohne names.mask hat und kein Befund nach finding_level (heutige Konfiguration, nicht die
    gespeicherte Stufe) fail ist. Ergebnis dann «warn» (mindestens ein Befund warn) oder
    «ok», sonst None."""
    if not isinstance(sentence, dict):
        return None
    texts = sentence.get("texts")
    if not isinstance(texts, dict):
        return None
    mark = str(cfg["names"]["mask"])
    for lang in langs:
        text = texts.get(lang)
        if not isinstance(text, str) or not text.strip() or mark in text:
            return None
    levels = {finding_level(f, cfg) for f in sentence.get("findings") or [] if isinstance(f, dict)}
    if "fail" in levels:
        return None
    return "warn" if "warn" in levels else "ok"


def _load_source(snapshots: list[Path], b_id: int, settings: TextSettings) -> BusinessSource | None:
    """Amtliche Angaben und Begriffsliste in allen Sprachen für die Übersetzung; None, wenn
    eine Sprache in den Rohdaten fehlt (dann ohne diese Angaben)."""
    try:
        return load_sources(snapshots, LANGS, settings.source_fields, ids={b_id}).get(b_id)
    except (OSError, ValueError, KeyError):
        return None


def run_probe(
    settings: TextSettings,
    sessions: int | Iterable[int] | None,
    numbers: list[str],
    out: Path,
    *,
    content: Path | None = None,
    snapshots: list[Path] | None = None,
    http: httpx.Client | None = None,
    offline: bool = False,
    fetch_only: bool = False,
    dry_run: bool = False,
    clients: dict[str, LlmClient] | None = None,
    prompts_dir: Path = PROMPTS,
    today: str | None = None,
) -> ProbeResult:
    """Lauf für die Geschäfte (Nummern wie 26.051) in den Ordner out. sessions: nur diese
    Sessionen, None alle Sessionen der Rohdaten mit Abstimmungen zum Geschäft. content: Ordner
    für die Ablage (content/vorlagen), dann mit Übersetzung und Deckel content.max_chf."""
    cfg = probe_config(settings)
    prompts = load_prompts(prompts_dir)
    writer, checker = probe_models(settings, cfg)
    snapshots = snapshots if snapshots is not None else find_snapshots()
    wanted = _sessions(sessions)
    votes, vote_sources = load_votes(snapshots, wanted)
    if not votes:
        where = f"der Sessionen {sorted(wanted)}" if wanted else "in den Rohdaten"
        raise ProbeError(f"keine Abstimmungen {where}")
    out.mkdir(parents=True, exist_ok=True)
    own_http = None
    if not offline and http is None:
        own_http = httpx.Client(
            timeout=float(cfg["bulletin"]["timeout_seconds"]),
            follow_redirects=True,
            headers={"User-Agent": "politmap-vorlagen-probe"},
        )
    store = RawStore.from_config(out / "raw", None if offline else (http or own_http), cfg)
    in_scope = [f for f in snapshots if wanted is None or snapshot_session(f) in wanted]
    members = member_name_sets(in_scope or snapshots)
    translate = content is not None
    meta = {
        "probe": "vorlagen-probe",
        "rule": "docs/texte.md, Probelauf Kurzbeschrieb Vorlagen",
        "configVersion": settings.version,
        "promptVersion": str(cfg["prompt_version"]),
        "promptHash": prompt_hash(prompts),
        "models": {"writer": writer.describe(), "checker": checker.describe()},
    }
    result = ProbeResult()
    cap = float(cfg["content"]["max_chf"] if translate else cfg["max_chf"])
    budget = Budget(cap, float(cfg["min_reserve_share"]))
    runner = Runner(budget, clients if clients is not None else {})
    try:
        prepared = [
            prepare_business(
                n,
                wanted,
                snapshots,
                votes,
                vote_sources,
                store,
                settings,
                cfg,
                prompts,
                members,
                meta,
            )
            for n in numbers
        ]
    finally:
        if own_http is not None:
            own_http.close()
    last, full = members
    final_mask = NameMask.build(last, full, cfg, settings.raw.get("person_name_ignore") or [])
    translate_prompt = settings.prompts["translate"] if translate else ""
    for p in prepared:
        result.estimate[p.number] = estimate(
            p, writer, checker, cfg, prompts["check_vorlage"], translate, translate_prompt
        )
    label = _sessions_label(wanted, prepared)
    if fetch_only or dry_run:
        (out / "zusammenfassung.md").write_text(
            summary_markdown(result, cfg, label, cap), encoding="utf-8"
        )
        result.files.append(out / "zusammenfassung.md")
        return result
    models = {
        "writer": writer.describe(),
        "checker": checker.describe(),
        "translator": writer.describe(),
    }
    day = today or datetime.now(UTC).date().isoformat()
    try:
        for p in prepared:
            src = (
                _load_source(snapshots, p.business_id, settings)
                if translate and p.business_id
                else None
            )
            if not result.stopped and result.error is None:
                try:
                    _run_tasks(
                        p,
                        runner,
                        writer,
                        checker,
                        settings,
                        cfg,
                        prompts,
                        final_mask,
                        translate,
                        src,
                    )
                except Stop:
                    result.stopped = True
                except (EndpointError, SetupError) as e:
                    result.error = f"{type(e).__name__}: {e}"
                    p.record["error"] = result.error
            elif result.stopped:
                p.record["stopped"] = "Kostendeckel erreicht"
                for t in p.tasks:
                    t["target"]["open"] = "offen (Kostendeckel)"
            result.counts[p.number] = sentence_counts(p.record)
            result.files += _write(out, p, cfg, final_mask)
            written = any(t["target"].get("text") for t in p.tasks)
            if content is not None and p.business_id and written and not p.record.get("error"):
                path, done = write_content(p, content, cfg, models, day)
                (result.content if done else result.kept).append(path)
    finally:
        for c in runner.clients.values():
            c.close()
    result.spent = budget.spent
    summary = summary_markdown(result, cfg, label, cap)
    (out / "zusammenfassung.md").write_text(summary, encoding="utf-8")
    result.files.append(out / "zusammenfassung.md")
    return result


def _sessions_label(wanted: set[int] | None, prepared: list[Prepared]) -> str:
    found = sorted({x["session"] for p in prepared for x in p.record.get("sessions") or []})
    shown = sorted(wanted) if wanted else found
    if not shown:
        return "ohne Session"
    word = "Session" if len(shown) == 1 else "Sessionen"
    return f"{word} {', '.join(str(x) for x in shown)}"


def summary_markdown(result: ProbeResult, cfg: dict, label: str, cap: float) -> str:
    lines = [
        f"# Kurzbeschrieb Vorlagen, {label}",
        "",
        "Probelauf zum Lesen; mit --content zusätzlich Inhalte unter content/vorlagen/ "
        "(docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen», «Kurzbeschriebe zu Vorlagen»).",
        "",
        "| Geschäft | Vorlagen | Artikel | Aufträge | ok | warn | fail | ohne Satz | "
        "ohne Quelle | Schätzung CHF | höchstens CHF |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    total = {"ok": 0, "warn": 0, "fail": 0, "open": 0}
    for number, e in result.estimate.items():
        c = result.counts.get(number)
        cells = [str(c[k]) for k in ("ok", "warn", "fail", "open")] if c else ["–", "–", "–", "–"]
        for k in total:
            total[k] += c[k] if c else 0
        lines.append(
            f"| {number} | {e['drafts']} | {e['articles']} | {e['sentences']} | "
            f"{' | '.join(cells)} | {e['noSource']} | {e['expectedChf']:.4f} | "
            f"{e['worstCaseChf']:.4f} |"
        )
    lines += [""]
    if result.counts:
        lines.append(
            f"Sätze: {total['ok']} ok, {total['warn']} warn, {total['fail']} fail, "
            f"{total['open']} ohne Satz"
        )
    lines.append(f"Kosten (geschätzt): CHF {result.spent:.4f}, Deckel CHF {cap:.2f}")
    if result.content:
        lines.append("Inhalte: " + ", ".join(p.name for p in result.content))
    if result.kept:
        lines.append(
            "Mit Freigabe von Hand, nicht überschrieben: " + ", ".join(p.name for p in result.kept)
        )
    if result.stopped:
        lines.append("Kostendeckel erreicht: offene Sätze ohne Text.")
    if result.error:
        lines.append(f"Abbruch: {result.error}")
    return "\n".join(lines) + "\n"
