"""Probelauf «Kurzbeschrieb Vorlagen»: ein Satz pro Vorlage und pro Artikel mit Abstimmung.

Nur zum Lesen (docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen»): schreibt nie nach
content/businesses/ und erscheint nicht auf der Website. Ergebnis pro Geschäft eine JSON- und
eine Markdown-Datei im Ordner --out, die Rohantworten unverändert unter <out>/raw/.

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
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from .budget import Budget
from .checks import name_pattern, number_set, number_text, sentence_numbers, several_sentences
from .llm import EndpointError, LlmClient, ModelError, make_client
from .settings import PROMPTS, Model, SetupError, TextSettings, render
from .source import (
    find_snapshots,
    html_to_text,
    member_name_sets,
    normalize,
    snapshot_session,
)

PROMPT_NAMES = ("vorlage", "artikel", "check_vorlage")
SECTION = "vorlagen_probe"
NO_SOURCE = "keine Quelle"  # Vorlage ohne Übersicht der Botschaft und ohne Sachüberschriften


class ProbeError(RuntimeError):
    """Eigene Meldung ohne Werte aus der Umgebung (Rohdaten fehlen, Abruf scheitert)."""


# --- Einstellungen ---------------------------------------------------------------------------


def probe_config(settings: TextSettings) -> dict:
    cfg = settings.raw.get(SECTION)
    if not isinstance(cfg, dict):
        raise SystemExit(f"{SECTION} fehlt in config/texts.yaml")
    cap = float(cfg["max_chf"])
    if settings.max_chf_per_run is not None and cap > settings.max_chf_per_run:
        raise SystemExit(f"{SECTION}.max_chf über budget.max_chf_per_run")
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
    das ein Fehler. Eine vorhandene Datei wird nie überschrieben."""

    root: Path
    http: httpx.Client | None = None
    clock: Callable[[], str] = _now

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
            return (path if path.exists() else None), meta
        if self.http is None:
            # Offline ohne Abruf: wie ein fehlendes PDF, der Lauf geht ohne Entwurf weiter
            return None, {"url": url, "downloaded_at": None, "status": "offline"}
        meta: dict[str, Any] = {"url": url, "downloaded_at": self.clock()}
        try:
            res = self.http.get(url)
            meta["status"] = res.status_code
        except httpx.HTTPError as e:
            meta["status"] = type(e).__name__
            res = None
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
        sources += src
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


def _join_lines(lines: list[str], keep: set[str]) -> str:
    text = ""
    for x in lines:
        if not text:
            text = x
            continue
        word = re.match(r"[^\W\d_]+", x)
        if (
            re.search(r"[^\W\d_]-$", text)
            and word
            and x[0].islower()
            and word.group(0).casefold() not in keep
        ):
            text = text[:-1] + x
        else:
            text = f"{text} {x}"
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


@dataclass
class DraftArticle:
    number: str  # z. B. 2a
    heading: str
    line: int
    text: str


def parse_articles(text: str, cfg: dict) -> tuple[list[DraftArticle], list[str]]:
    """Artikel mit Sachüberschrift: Zeile nach segment.heading_pattern, Text bis zur nächsten."""
    rx = re.compile(cfg["draft"]["heading_pattern"])
    lines = text.splitlines()
    starts = []
    for i, line in enumerate(lines):
        m = rx.match(line)
        if m:
            starts.append((i, m.group("number"), " ".join(m.group("heading").split())))
    out = []
    for k, (i, number, heading) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = "\n".join(x.strip() for x in lines[i:end] if x.strip())
        out.append(DraftArticle(number, heading, i, body))
    return out, lines


def _law_token(law: str, stopwords: Iterable[str]) -> str | None:
    stop = {s.casefold() for s in stopwords}
    words = [w for w in re.findall(r"[^\W\d_]{3,}", law) if w.casefold() not in stop]
    return max(words, key=len) if words else None


def find_article(
    articles: list[DraftArticle], lines: list[str], law: str, number: str | None, cfg: dict
) -> DraftArticle | None:
    """Artikel im Entwurf. Mit Erlass davor («Anhang 1 - BHÜG Art. 2») der erste Artikel
    dieser Nummer nach der ersten Zeile, die das längste Wort des Erlasses nennt (ohne
    draft.law_stopwords); ohne solche Zeile keiner."""
    if number is None:
        return None
    candidates = [a for a in articles if a.number == number]
    if not law:
        return candidates[0] if candidates else None
    token = _law_token(law, cfg["draft"]["law_stopwords"])
    if token is None:
        return None
    first = next((i for i, x in enumerate(lines) if token in x), None)
    if first is None:
        return None
    return next((a for a in candidates if a.line > first), None)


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


def load_votes(snapshots: Iterable[Path], session: int) -> tuple[dict, list[dict]]:
    """Abstimmungen der Session pro (Rat, vote.number), dazu Quelle und Downloaddatum."""
    votes: dict[tuple[str, int], dict] = {}
    sources = []
    for folder in sorted(snapshots):
        if snapshot_session(folder) != session:
            continue
        council = council_of(folder)
        for path in sorted(folder.glob("votes_de_p*.json")):
            env = json.loads(path.read_text(encoding="utf-8"))
            sources.append(
                {
                    "council": council,
                    "url": env.get("url"),
                    "downloaded_at": env.get("downloaded_at"),
                }
            )
            for v in (env.get("payload") or {}).get("content") or []:
                if isinstance(v, dict) and isinstance(v.get("number"), int):
                    votes[(council, v["number"])] = {**v, "_council": council}
    return votes, sources


def load_business(snapshots: Iterable[Path], business_id: int) -> dict | None:
    """Neuster Abruf von businesses/<id>_de.json über alle Snapshots (Umschlag unverändert)."""
    best = None
    for folder in snapshots:
        path = folder / "businesses" / f"{business_id}_de.json"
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
    votes: list[tuple[str, int]] = field(default_factory=list)
    motions: list["Motion"] = field(default_factory=list)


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
    vote: tuple[str, int] | None = None  # Abstimmung, in deren Zeile (Type 2) der Antrag steht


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
    html: str, cfg: dict, mask: Callable[[str], str]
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
    eines Antrags nach head_pattern. Ergebniszeilen gehören nie zum übrigen Text."""
    mc = cfg["motions"]
    start, foreign = re.compile(mc["start_pattern"]), re.compile(mc["foreign_pattern"])
    end, members = re.compile(mc["end_pattern"]), re.compile(mc["members_pattern"])
    head_rx, speaker = re.compile(mc["head_pattern"]), re.compile(mc["speaker_pattern"])
    result = re.compile(mc["result_pattern"])
    minority = re.compile(cfg["segment"]["minority_pattern"])
    paras = _paragraphs(html, cfg)
    if not any(st == "i" and start.search(t) for st, t, _ in paras):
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
            rest.append(text)
            continue
        if style == "i" and start.search(text):
            close()
            state = "motion"
            current = {"heading": text, "head": head, "lines": [], "first": True}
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


def build_segments(
    rows: list[dict],
    session: int,
    votes: dict[tuple[str, int], dict],
    number: str,
    cfg: dict,
    mask: Callable[[str], str],
) -> tuple[list[Segment], dict[tuple[str, int], int], int]:
    """Segmente pro IdSubject (nur Zeilen der Session), Zuordnung Abstimmung -> Segment und
    Anzahl Abstimmungszeilen des Geschäfts ohne Abstimmung in den Rohdaten.

    Rat der Abstimmung aus MeetingCouncilAbbreviation (bulletin.councils); fehlt die Angabe
    oder die Abstimmung dort, bleibt die Zeile ohne Zuordnung."""
    b = cfg["bulletin"]
    speech, vote_type = int(b["speech_type"]), int(b["vote_type"])
    councils = {str(k): str(v) for k, v in b["councils"].items()}
    by_subject: dict[int, list[dict]] = {}
    for r in rows:
        if str(r.get("IdSession")) != str(session):
            continue
        by_subject.setdefault(int(r["IdSubject"]), []).append(r)
    segments: list[Segment] = []
    assigned: dict[tuple[str, int], int] = {}
    unmatched = 0
    for sid in sorted(by_subject):
        current: Segment | None = None
        for r in sorted(by_subject[sid], key=_sort_key):
            kind = r.get("Type")
            if kind == speech:
                if current is None or current.votes:
                    current = Segment(len(segments), sid)
                    segments.append(current)
                raw_text = str(r.get("Text") or "")
                parsed = parse_motions(raw_text, cfg, mask)
                if parsed is None:
                    text = clean_speech(raw_text, cfg, mask)
                else:
                    current.motions += parsed[0]
                    text = parsed[1]
                if text:
                    current.speeches.append(text)
            elif kind == vote_type and str(r.get("VoteId") or "").isdigit():
                # Nummern sind nur pro Rat eindeutig: ohne Rat keine Zuordnung (kein Ausweichen).
                council = councils.get(str(r.get("MeetingCouncilAbbreviation") or ""))
                key = (council, int(r["VoteId"])) if council else None
                if key is not None and key not in votes:
                    key = None
                if key is None:
                    if str(r.get("VoteBusinessShortNumber") or "") == number:
                        unmatched += 1
                    continue
                if (votes[key].get("business") or {}).get("number") != number:
                    continue
                if current is None:
                    current = Segment(len(segments), sid)
                    segments.append(current)
                current.votes.append(key)
                assigned.setdefault(key, current.index)
                # Anträge in der Abstimmungszeile (vor «Abstimmung»), nie das Ergebnis
                parsed = parse_motions(str(r.get("Text") or ""), cfg, mask)
                if parsed is not None:
                    current.motions += [dataclasses.replace(m, vote=key) for m in parsed[0]]
    return segments, assigned, unmatched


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
    law = subject[: m.start()].strip(" ,-–")
    article = f"Art. {m.group('number')}"
    return (f"{law} {article}" if law else article), law, m.group("number")


def _vote_order(v: dict) -> tuple:
    return (str(v.get("start") or ""), v["_council"], v["number"])


def group_votes(
    votes: dict[tuple[str, int], dict], number: str, assigned: dict, cfg: dict
) -> tuple[dict[int, list[Position]], dict[int, list[dict]]]:
    """Detailabstimmungen pro Vorlage und Artikel (in der Folge der ersten Abstimmung) und die
    übrigen Abstimmungen pro Vorlage (Eintreten, Gesamtabstimmung usw., votes.skip_subject).
    Nur Abstimmungen mit Vorlage (draft.number ab 1)."""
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
        seg = assigned.get((v["_council"], v["number"]))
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


def select_motions(pos: Position, segments: list[Segment], cfg: dict) -> list[Motion]:
    """Anträge eines Artikels (docs/texte.md, Probelauf, Anträge): alle Anträge der Segmente
    seiner Abstimmungen; mit Artikelnummer nur die, deren Kopf oder Wortlaut den Artikel nennt
    oder die in der Abstimmungszeile einer seiner Abstimmungen stehen (wenn es solche gibt);
    davon nur die Arten und Minderheiten, die die Abstimmungen nennen (wenn es solche gibt).
    Ohne Antrag in diesen Segmenten: die Anträge aller Segmente desselben IdSubject, die die
    Minderheit einer Abstimmung mit ihrer Nummer tragen und (mit Artikelnummer) den Artikel
    nennen (Fahne vorab gelesen, z. B. in der Eventualberatung).
    Gleiche Bezeichnung und gleicher Wortlaut nur einmal, in der Folge der Beratung."""
    rx = re.compile(rf"\bArt(?:ikel|\.)\s*{re.escape(pos.article)}\b") if pos.article else None
    own = {(v["_council"], v["number"]) for v in pos.votes}

    def names_article(m: Motion) -> bool:
        if rx is None or m.vote in own:  # Antrag in der Zeile einer eigenen Abstimmung
            return True
        return bool(rx.search(m.head) or rx.search(m.text))

    kinds, romans = option_kinds(pos.votes, cfg)

    def wanted(m: Motion) -> bool:
        if m.kind not in kinds:
            return False
        return not (m.kind == "minority" and romans and m.roman and m.roman not in romans)

    found = [m for i in sorted(pos.segments) for m in segments[i].motions]
    if found:
        found = [m for m in found if names_article(m)] or found
        found = [m for m in found if wanted(m)] or found
    elif romans:
        subjects = {segments[i].subject for i in pos.segments}
        found = [
            m
            for seg in segments
            if seg.subject in subjects
            for m in seg.motions
            if m.kind == "minority" and m.roman in romans and names_article(m)
        ]
    out: list[Motion] = []
    seen: set[tuple[str, str]] = set()
    for m in found:
        if (m.label, m.text) not in seen:
            seen.add((m.label, m.text))
            out.append(m)
    return out


@dataclass
class PackedMotions:
    text: str
    labels: list[str]
    kinds: set[str]
    found: int
    chars: int


def pack_motions(motions: list[Motion], cfg: dict) -> PackedMotions:
    """Anträge für den Auftrag: je höchstens motions.max_block_chars, zusammen höchstens
    motions.max_chars, in ihrer Folge; ein Antrag, der nicht mehr passt, fällt weg."""
    mc = cfg["motions"]
    each, total = int(mc["max_block_chars"]), int(mc["max_chars"])
    sep = "\n\n"
    parts: list[str] = []
    labels: list[str] = []
    kinds: set[str] = set()
    used = 0
    for m in motions:
        where = f" (zu {m.head})" if m.head else ""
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


def _finding(cfg: dict, check: str, detail: str = "") -> dict:
    return {"check": check, "level": cfg["levels"].get(check, "fail"), "detail": detail}


def rule_findings(
    kind: str,
    sentence: str,
    quotes: list[str],
    sources: dict[str, str],
    settings: TextSettings,
    cfg: dict,
    names: NameMask,
    motion_kinds: Iterable[str] = (),
) -> tuple[list[dict], list[dict]]:
    """Regelprüfung eines Satzes (docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen»).
    motion_kinds: Arten der Anträge im Auftrag. Ergebnis: Befunde und Zitate mit Fundstelle
    (Quelle oder None)."""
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


def status_of(findings: list[dict]) -> str:
    levels = {f["level"] for f in findings}
    return "fail" if "fail" in levels else "warn" if "warn" in levels else "ok"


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
        "number": v["number"],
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
        f"- Session: {record['session']}",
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
            out.append(f"- KI-Prüfung (Hinweis): {ai['verdict']}{words}, {ai.get('reason', '')}")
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
                    f"- Abstimmung {v['council'].upper()} {v['number']} ({v['date']}), "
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


def _business_id(votes: dict, number: str) -> int | None:
    ids = {
        (v.get("business") or {}).get("id")
        for v in votes.values()
        if (v.get("business") or {}).get("number") == number
    }
    ids.discard(None)
    return min(ids) if ids else None


def prepare_business(
    number: str,
    session: int,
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
    """Rohdaten holen (Bulletin, Entwürfe), Segmente und Aufträge bilden. Kein Modell."""
    b_id = _business_id(votes, number)
    envelope = load_business(snapshots, b_id) if b_id is not None else None
    payload = (envelope or {}).get("payload") or {}
    record: dict[str, Any] = {
        **meta,
        "session": session,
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
            "votes": vote_sources,
            "bulletinPages": [],
        },
        "drafts": [],
        "unmatched": 0,
        "cost": {"chf": 0.0},
        "stopped": None,
    }
    if b_id is None:
        record["note"] = "keine Abstimmung zu diesem Geschäft in der Session"
        return Prepared(number, record, [])
    _, rows, pages = fetch_bulletin(store, cfg, number)
    record["sources"]["bulletinPages"] = pages
    last, full = member_names
    s_last, s_full = speaker_names(rows)
    mask = NameMask.build(
        last | s_last, full | s_full, cfg, settings.raw.get("person_name_ignore") or []
    )
    segments, assigned, unmatched = build_segments(rows, session, votes, number, cfg, mask)
    record["unmatched"] = unmatched
    positions, others = group_votes(votes, number, assigned, cfg)
    drafts_raw = {d.get("number"): d for d in payload.get("drafts") or [] if isinstance(d, dict)}
    public = cfg["bulletin"]["public_url"]
    seg_cfg = cfg["segment"]
    overview = fetch_overview(store, cfg, list(drafts_raw.values()), record, mask)
    draft_numbers = sorted(set(positions) | set(others))
    titles: dict[int, str] = {}
    for n in sorted({n for n in drafts_raw if isinstance(n, int) and n >= 1} | set(draft_numbers)):
        t = " ".join(str((drafts_raw.get(n) or {}).get("title") or "").split())
        if not t and positions.get(n):
            t = " ".join(
                str((positions[n][0].votes[0].get("draft") or {}).get("title") or "").split()
            )
        titles[n] = mask(t)
    title_list = "\n".join(f"- Vorlage {n}: {t or 'ohne Titel'}" for n, t in titles.items())
    tasks: list[dict] = []
    for draft_no in draft_numbers:
        draft = drafts_raw.get(draft_no) or {}
        first_vote = (positions.get(draft_no) or [None])[0]
        title = titles.get(draft_no, "")
        entry: dict[str, Any] = {"number": draft_no, "title": title, "pdf": {}, "articles": []}
        articles: list[DraftArticle] = []
        lines: list[str] = []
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
                "sha256": pmeta.get("sha256"),
                "found": text is not None,
            }
            if text:
                articles, lines = parse_articles(text, cfg)
        entry["headings"] = len(articles)
        record["drafts"].append(entry)
        heading_list = "\n".join(
            f"- Art. {a.number} {a.heading}" for a in articles[: int(seg_cfg["max_headings"])]
        )
        # Vorlage: Beratung der übrigen Abstimmungen (Eintreten usw.), sonst des ersten Artikels
        seg_ids = sorted(
            {
                assigned[k]
                for v in others.get(draft_no, [])
                if (k := (v["_council"], v["number"])) in assigned
            }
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
            bbl_label = entry["pdf"].get("bbl", "Bundesblatt")
            bot_label = record["botschaft"].get("bbl", "Bundesblatt")
            user = "\n\n".join(
                [
                    f"Geschäft: {number} {record['business']['title']}",
                    "Vorlagen des Geschäfts:\n" + title_list,
                    f"Diese Vorlage: Vorlage {draft_no}: {title or 'ohne Titel'}",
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
                    "draft": draft_no,
                }
            )
        for pos in positions.get(draft_no, []):
            art = find_article(articles, lines, pos.law, pos.article, cfg)
            art_text = cut(art.text, int(seg_cfg["max_article_chars"])) if art else ""
            motions = pack_motions(select_motions(pos, segments, cfg), cfg)
            speeches = [s for i in sorted(pos.segments) for s in segments[i].speeches]
            # Anträge stehen immer; die Voten bekommen den Rest von max_segment_chars
            room = max(0, int(seg_cfg["max_segment_chars"]) - motions.chars)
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
                "key": label,
                "label": label,
                "articleHeading": f"Art. {art.number} {art.heading}" if art else None,
                "votes": [vote_entry(v, mask, cfg) for v in pos.votes],
                "bulletin": [public.format(id=s) for s in subjects],
                "motions": {
                    "labels": motions.labels,
                    "found": motions.found,
                    "chars": motions.chars,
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
                        "antrag": motions.text,
                        "beratung": packed.text,
                        "entwurf": art_text,
                        "titel": f"{number} {record['business']['title']} {title} {label}",
                        "abstimmung": options_text,
                    },
                    "check": {
                        "Anträge": motions.text,
                        "Text im Entwurf": art_text,
                        "Abstimmungen": options_text,
                        "Beratung": packed.text,
                    },
                    "motionKinds": motions.kinds,
                    "draft": draft_no,
                }
            )
    return Prepared(number, record, tasks, mask)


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


@dataclass
class ProbeResult:
    files: list[Path] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    error: str | None = None
    estimate: dict[str, dict] = field(default_factory=dict)
    counts: dict[str, dict] = field(default_factory=dict)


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
    prepared: Prepared, writer: Model, checker: Model, cfg: dict, check_prompt: str = ""
) -> dict:
    """Kostenschätzung eines Geschäfts ohne Modell: erwartet (estimate) und höchstens
    (worst_case_chf). Prüfung (seit 0.22.1) wie im Lauf in Gruppen von check_batch pro
    Vorlage, jede Quelle einmal pro Auftrag (check_sources); pro Satz dazu Satz und Zitate in
    voller Länge (limits.<Art>.max_chars × (1 + quotes.max_per_sentence))."""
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


def _run_tasks(
    prepared: Prepared,
    runner: Runner,
    writer: Model,
    checker: Model,
    settings: TextSettings,
    cfg: dict,
    prompts: dict,
    mask: NameMask,
) -> None:
    """Schreiben und Prüfen eines Geschäfts: pro Vorlage zuerst alle Sätze, dann die
    KI-Prüfung dieser Sätze in Gruppen von check_batch (Hinweis, sperrt nichts)."""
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
                    s.update({"error": error, "status": "fail", "findings": []})
                    continue
                text = " ".join(data["sentence"].split())
                quotes = [" ".join(q.split()) for q in data["quotes"]]
                findings, placed = rule_findings(
                    t["kind"], text, quotes, t["sources"], settings, cfg, mask, t["motionKinds"]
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
                        continue
                    item = next(x for x in data["sentences"] if x["id"] == sid)
                    ai = {k2: str(item.get(k2) or "") for k2 in ("verdict", "reason", "words")}
                    s["ai"] = ai
                    if ai["verdict"] != "ok":
                        s["findings"].append(
                            _finding(cfg, f"ai_{ai['verdict']}", ai["words"] or ai["reason"])
                        )
                        s["status"] = status_of(s["findings"])
    except Stop:
        record["stopped"] = "Kostendeckel erreicht"
        for t in prepared.tasks:
            if not t["target"].get("text") and not t["target"].get("error"):
                t["target"]["open"] = "offen (Kostendeckel)"
        raise
    finally:
        record["cost"] = {"chf": round(runner.budget.spent - before, 6)}


def run_probe(
    settings: TextSettings,
    session: int,
    numbers: list[str],
    out: Path,
    *,
    snapshots: list[Path] | None = None,
    http: httpx.Client | None = None,
    offline: bool = False,
    fetch_only: bool = False,
    dry_run: bool = False,
    clients: dict[str, LlmClient] | None = None,
    prompts_dir: Path = PROMPTS,
) -> ProbeResult:
    """Probelauf für die Geschäfte (Nummern wie 26.051) einer Session in den Ordner out."""
    cfg = probe_config(settings)
    prompts = load_prompts(prompts_dir)
    writer, checker = probe_models(settings, cfg)
    snapshots = snapshots if snapshots is not None else find_snapshots()
    votes, vote_sources = load_votes(snapshots, session)
    if not votes:
        raise ProbeError(f"keine Abstimmungen der Session {session} in den Rohdaten")
    out.mkdir(parents=True, exist_ok=True)
    own_http = None
    if not offline and http is None:
        own_http = httpx.Client(
            timeout=float(cfg["bulletin"]["timeout_seconds"]),
            follow_redirects=True,
            headers={"User-Agent": "politmap-vorlagen-probe"},
        )
    store = RawStore(out / "raw", None if offline else (http or own_http))
    members = member_name_sets(
        [f for f in snapshots if snapshot_session(f) == session] or snapshots
    )
    meta = {
        "probe": "vorlagen-probe",
        "rule": "docs/texte.md, Probelauf Kurzbeschrieb Vorlagen",
        "configVersion": settings.version,
        "promptVersion": str(cfg["prompt_version"]),
        "promptHash": prompt_hash(prompts),
        "models": {"writer": writer.describe(), "checker": checker.describe()},
    }
    result = ProbeResult()
    budget = Budget(float(cfg["max_chf"]), float(cfg["min_reserve_share"]))
    runner = Runner(budget, clients if clients is not None else {})
    try:
        prepared = [
            prepare_business(
                n,
                session,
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
    for p in prepared:
        result.estimate[p.number] = estimate(p, writer, checker, cfg, prompts["check_vorlage"])
    if fetch_only or dry_run:
        (out / "zusammenfassung.md").write_text(
            summary_markdown(result, cfg, session), encoding="utf-8"
        )
        result.files.append(out / "zusammenfassung.md")
        return result
    try:
        for p in prepared:
            if not result.stopped and result.error is None:
                try:
                    _run_tasks(p, runner, writer, checker, settings, cfg, prompts, final_mask)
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
    finally:
        for c in runner.clients.values():
            c.close()
    result.spent = budget.spent
    summary = summary_markdown(result, cfg, session)
    (out / "zusammenfassung.md").write_text(summary, encoding="utf-8")
    result.files.append(out / "zusammenfassung.md")
    return result


def summary_markdown(result: ProbeResult, cfg: dict, session: int) -> str:
    lines = [
        f"# Probelauf Kurzbeschrieb Vorlagen, Session {session}",
        "",
        "Nur zum Lesen, nicht veröffentlicht (docs/texte.md, «Probelauf Kurzbeschrieb Vorlagen»).",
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
    lines.append(f"Kosten (geschätzt): CHF {result.spent:.4f}, Deckel CHF {cfg['max_chf']}")
    if result.stopped:
        lines.append("Kostendeckel erreicht: offene Sätze ohne Text.")
    if result.error:
        lines.append(f"Abbruch: {result.error}")
    return "\n".join(lines) + "\n"
