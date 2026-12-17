"""KI-Texte aus content/businesses/ in den Export übernehmen (businesses[].texts).

Abbildung nach docs/texte.md, «Für den Export». Übernommen wird ein Text nur, wenn
- die Prüfung nicht fail ergab (checks.status ok oder warn) oder der Befund fail nur
  Zusammenfassung oder einfache Sprache betrifft (Freigabe pro Textart, seit config/texts.yaml
  0.15.0) oder eine gültige Freigabe von Hand ihn aufhebt (weiche Befunde seit 0.17.0, harte,
  deren Regel sie ausdrücklich übersteuert, seit 0.19.0): Dann erscheinen die freien
  Textarten, die gesperrte bleibt in allen Sprachen leer (release_state in
  pipeline/texts/checks.py). Mit den Namen der Ratsmitglieder aus den Rohdaten dieses Exports:
  Eine Textart mit vollem Namen (Vor- und Nachname) in einem Satz oder einem Beleg einer
  Sprache erscheint nie, auch nicht übersteuert,
- er nicht verworfen oder wegen geänderter Quelle markiert ist (review.status),
- seine Quelle noch dieselbe ist wie in den Rohdaten dieses Exports (source.hash) und
- er jede erscheinende Textart in allen Sprachen des Exports hat.
Alles andere bleibt draussen und steht im Log. Die Texte ändern keine Kennzahl.

texts.fileHash nennt die Datei, aus der exportiert wurde (die ersten 12 Hex-Zeichen ihres
SHA-256): So erkennt die Nachrechnung einen Export, der älter ist als die Datei (etwa nach
einer Freigabe im Dashboard, wenn die Website aus den alten Releases gebaut wird).

Zurückgehalten von checks (--withhold-texts, docs/texte.md «Zurückgehalten von checks»,
Entscheid E1 vom 17.12.2026): Meldet die unabhängige Prüfung Befunde nur in Texten, lässt ein
zweiter Export genau diese Textarten dieser Geschäfte weg (load_withhold liest die Liste als
reines JSON, ohne checks/ zu importieren). Vermerk: texts.checks.withheldByChecks, beim Teaser
businesses[<id>].textsWithheldByChecks. Sonst ändert sich nichts.

review.kinds[K] nennt seit config/texts.yaml 0.20.2 auch, wo die Redaktion den Text selbst
geschrieben hat (written: jeder Satz mit hand: true, nur Sprachen aus H(K)) und, wenn die
deutsche Fassung von Hand ist, welches Modell wann übersetzt hat (translator, aus dem letzten
Verlaufseintrag translated der Textart). Die Website sagt damit «von Menschen geschrieben»
statt «mit KI zusammengefasst».
"""

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..texts import store
from ..texts.checks import last_translation, names_for, release_state, written_languages
from ..texts.settings import TextSettings, load_text_settings
from ..texts.source import BusinessSource, load_sources

LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
EXPORTED_REVIEW = ("unreviewed", "reviewed")
# Länge von texts.fileHash (Hex-Zeichen), wie die übrigen Hashes der KI-Texte
FILE_HASH_CHARS = 12
# Eingabe von --withhold-texts: Schlüssel eines Eintrags und Form eines Befundcodes. Codes
# stehen im Export, darum nur Kleinbuchstaben, Ziffern und «_» (nie ein Name oder Satz).
WITHHOLD_KEYS = {"business", "kind", "lang", "code"}
WITHHOLD_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}")


class WithholdError(ValueError):
    """Ungültige Liste für --withhold-texts: Der Export bricht ab, ohne Dateien zu schreiben."""


def load_withhold(path: Path) -> dict[int, dict[str, list[str]]]:
    """Liste der Textbefunde von checks (--withhold-texts) lesen und prüfen.

    Datei: JSON-Liste von Objekten {"business": <ID>, "kind": <Textart>, "lang": <Sprache>,
    "code": <Befundcode>}; lang ist freiwillig (auch null) und nur Auskunft, denn eine
    gesperrte Textart ist in allen Sprachen leer. Ergebnis: Geschäft -> Textart -> Codes
    (sortiert, ohne Wiederholung), Textarten in der Folge teaser, summary, summaryEasy.
    Jede Abweichung vom Format ist ein Fehler (WithholdError), nie ein stilles Weglassen.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise WithholdError(f"{path}: nicht lesbar ({type(e).__name__})") from None
    if not isinstance(data, list):
        raise WithholdError(f"{path}: erwartet eine JSON-Liste")
    found: dict[int, dict[str, set[str]]] = {}
    for i, item in enumerate(data):
        where = f"{path}[{i}]"
        if not isinstance(item, dict):
            raise WithholdError(f"{where}: erwartet ein Objekt")
        if unknown := sorted(set(item) - WITHHOLD_KEYS):
            raise WithholdError(f"{where}: unbekannte Angabe {', '.join(unknown)}")
        bid, kind, lang, code = (item.get(k) for k in ("business", "kind", "lang", "code"))
        if not isinstance(bid, int) or isinstance(bid, bool) or bid <= 0:
            raise WithholdError(f"{where}: business muss die ID des Geschäfts sein (Zahl > 0)")
        if kind not in KINDS:
            raise WithholdError(f"{where}: kind muss eine von {', '.join(KINDS)} sein")
        if lang is not None and lang not in LANGS:
            raise WithholdError(f"{where}: lang muss eine von {', '.join(LANGS)} sein")
        if not isinstance(code, str) or not WITHHOLD_CODE.fullmatch(code):
            raise WithholdError(f"{where}: code muss ein Befundcode sein (a-z, 0-9, _)")
        found.setdefault(bid, {}).setdefault(kind, set()).add(code)
    return {
        bid: {k: sorted(kinds[k]) for k in KINDS if k in kinds}
        for bid, kinds in sorted(found.items())
    }


def held_by_checks(exported: dict, wanted: dict[str, list[str]]) -> dict[str, list[str]]:
    """Textarten aus wanted, die ohne Befund von checks erschienen wären (im Export ohne
    Sperre stehen), mit ihren Codes. Eine Textart, die die Pipeline selbst schon sperrt,
    fehlt: Sie steht wie bisher nur unter checks.withheld."""
    own = set((exported.get("checks") or {}).get("withheld") or [])
    return {k: list(wanted[k]) for k in KINDS if k in wanted and k not in own}


# Datum eines Verlaufseintrags (review.kinds[K].translator.date)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _sentences(record: dict, lang: str, kind: str, facts: dict[str, dict]) -> list[dict]:
    """Sätze einer Textart mit ihren Belegen (amtliche Zitate aus facts)."""
    return [
        {
            "text": sentence["text"].strip(),
            "facts": [facts[f] for f in sentence.get("facts") or [] if f in facts],
        }
        for sentence in record["texts"][lang].get(kind) or []
    ]


def _date_text(value) -> str | None:
    """Datum aus YAML (date oder Text) als ISO-Text."""
    return value.isoformat() if isinstance(value, date) else value


def _hand_kind(
    record: dict, kind: str, hand: list[str], base: str, labels: dict[str, str] | None
) -> dict:
    """review.kinds[K] im Export: date, languages = H(K), dazu (seit config/texts.yaml 0.20.2)
    written = die Sprachen aus H(K), in denen jeder Satz von Hand geschrieben ist (hand: true),
    und translator = Modell und Datum der letzten Übersetzung von K (Verlauf translated mit
    model), nur wenn die Ausgangssprache in written steht und eine Sprache des Exports nicht.
    Beide nur, wenn es sie gibt (docs/texte.md «Für den Export»)."""
    entry = ((record.get("review") or {}).get("kinds") or {}).get(kind) or {}
    out: dict = {"date": entry.get("date"), "languages": hand}
    written = written_languages(record, kind, hand)
    if written:
        out["written"] = written
    if base in written and any(lang not in written for lang in LANGS):
        last = last_translation(record, kind) or {}
        model, day = last.get("model"), _date_text(last.get("date"))
        if isinstance(model, str) and model and isinstance(day, str) and _DAY.fullmatch(day):
            writer = last.get("writer")
            label = (labels or {}).get(writer) if isinstance(writer, str) else None
            out["translator"] = {"model": model, "label": label or model, "date": day}
    return out


def export_record(
    record: dict,
    source: BusinessSource | None,
    labels: dict[str, str] | None = None,
    settings: TextSettings | None = None,
    file_hash: str | None = None,
    names=None,
    held: dict[str, list[str]] | None = None,
) -> tuple[dict | None, str]:
    """Exportform eines Texts, oder None mit dem Grund, warum er draussen bleibt.

    labels: lesbarer Name pro Modellschlüssel (config/texts.yaml models.<key>.label).
    file_hash: SHA-256 (Hex) der Datei content/businesses/<id>.yaml, aus der record gelesen
    wurde; der Export nennt die ersten FILE_HASH_CHARS Zeichen (fileHash).
    names: Namen der Ratsmitglieder aus den Rohdaten (pipeline.texts.checks.names_for); eine
    Textart mit vollem Namen in Satz oder Beleg bleibt gesperrt (release_state).
    held: Textarten, die checks beanstandet hat, mit den Codes (held_by_checks); sie sind
    gesperrt und stehen mit den Codes unter checks.withheldByChecks. Ist der Teaser darunter,
    erscheint nichts (Grund «von checks zurückgehalten»).
    """
    checks = record.get("checks") or {}
    review = record.get("review") or {}
    held = held or {}
    settings = settings or load_text_settings()
    state = release_state(record, settings, names=names, held=held)
    released, reason = state.released, state.reason
    if not released:
        return None, reason
    if review.get("status") not in EXPORTED_REVIEW:
        return None, f"Review {review.get('status')}"
    if source is None:
        return None, "nicht in den Rohdaten"
    if (record.get("source") or {}).get("hash") != source.hash():
        return None, "Quelle geändert"
    texts = record.get("texts") or {}
    if any(not (texts.get(lang) or {}).get(kind) for lang in LANGS for kind in released):
        return None, "Sprache oder Textart fehlt"
    withheld = [kind for kind in KINDS if kind not in released]

    generated = record.get("generated") or {}
    writer = generated.get("writer") or {}
    src = record["source"]
    facts = {
        f["id"]: {"id": f["id"], "field": f["field"], "lang": f["lang"], "quote": f["quote"]}
        for f in record.get("facts") or []
    }
    # Pro Textart und Sprache die Sätze; das Frontend verbindet sie mit Leerzeichen und
    # zeigt beim Antippen eines Satzes die belegte Stelle. Eine gesperrte Textart bleibt in
    # allen Sprachen leer (keine Rückfall-Sprache auf der Website).
    out = {
        kind: {
            lang: _sentences(record, lang, kind, facts) if kind in released else []
            for lang in LANGS
        }
        for kind in KINDS
    }
    # Gültig von Hand freigegebene Textarten (review.kinds), nur erschienene: Die Website
    # zeigt «von Menschen geprüft» pro Textart und Sprache, seit 0.20.2 «von Menschen
    # geschrieben» (written) und für Übersetzungen daraus das Modell (translator).
    hand = {
        kind: _hand_kind(record, kind, langs, settings.base_language, labels)
        for kind in released
        if (langs := state.kinds[kind].hand)
    }
    out |= {
        "review": {
            "status": review["status"],
            "date": review.get("date"),
            "languages": list(review.get("languages") or []),
        }
        | ({"kinds": hand} if hand else {}),
        "checks": {
            # Mit gesperrter Textart oder Freigabe von Hand trotz fail warn: Die erschienenen
            # Textarten haben nur Befunde fail, die eine gültige Freigabe von Hand aufhebt:
            # weiche, und seit 0.19.0 harte, deren Regel sie ausdrücklich übersteuert (nie einen
            # vollen Namen, release_state mit names).
            "status": "warn" if withheld or checks["status"] == "fail" else checks["status"],
            # Lief eine KI-Prüfung durch eine zweite Modellfamilie? Im MVP nein.
            "aiCheck": bool(checks.get("ai")),
            "warnings": sorted(
                {x["check"] for x in checks.get("rules") or [] if x.get("level") == "warn"}
                | ({"ai_note"} if (checks.get("ai") or {}).get("notes") else set())
            ),
        }
        | ({"withheld": withheld} if withheld else {})
        # Von checks zurückgehalten (Teilmenge von withheld): Textart -> Befundcodes
        | ({"withheldByChecks": dict(held)} if held else {}),
        "generated": {
            "date": generated.get("date"),
            "model": writer.get("model"),
            # Lesbarer Name für die Website (Supervision AH2), sonst die Kennung
            "label": (labels or {}).get(writer.get("key")) or writer.get("model"),
            "family": writer.get("family"),
            "configVersion": generated.get("configVersion"),
            "promptVersion": generated.get("promptVersion"),
        },
        "source": {
            "snapshot": src.get("snapshot"),
            "downloadedAt": src.get("downloadedAt"),
            "fields": list(src.get("fields") or []),
            "url": src.get("url"),
        },
    }
    if file_hash is not None:
        out["fileHash"] = file_hash[:FILE_HASH_CHARS].lower()
    return out, ""


@dataclass
class BusinessTexts:
    """Exportierbare Texte pro Geschäft, einmal pro Lauf aus content/ und Rohdaten geladen."""

    texts: dict[int, dict] = field(default_factory=dict)
    skipped: dict[int, str] = field(default_factory=dict)
    # Von checks zurückgehalten: Geschäft -> Textart -> Codes. Mit Teaser ganz ohne texts,
    # dann im Bericht businesses[<id>].textsWithheldByChecks.
    held: dict[int, dict[str, list[str]]] = field(default_factory=dict)
    # Einträge von --withhold-texts ohne Wirkung (Geschäft -> Grund), nur fürs Log
    held_ignored: dict[int, str] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        snapshots: list[Path],
        content: Path = store.CONTENT,
        withhold: dict[int, dict[str, list[str]]] | None = None,
    ) -> "BusinessTexts":
        """withhold: Textbefunde von checks (load_withhold); ohne wie bisher."""
        withhold = withhold or {}
        settings = load_text_settings()
        sources = load_sources(snapshots, LANGS, settings.source_fields)
        # Dieselben Einzelstimmen wie die Nachrechnung der Berichte (Snapshots der Sessionen):
        # Ein voller Name in Satz oder Beleg sperrt die Textart, auch übersteuert
        names = names_for(snapshots, settings)
        labels = {k: m["label"] for k, m in settings.raw["models"].items() if m.get("label")}
        out = cls()
        loaded: set[int] = set()
        for record, digest in store.all_records_hashed(content):
            bid = int(record["id"])
            loaded.add(bid)
            args = (record, sources.get(bid), labels, settings, digest, names)
            exported, reason = export_record(*args)
            if exported is not None and bid in withhold:
                if held := held_by_checks(exported, withhold[bid]):
                    out.held[bid] = held
                    exported, reason = export_record(*args, held=held)
                else:
                    out.held_ignored[bid] = "Textart schon gesperrt"
            elif bid in withhold:
                out.held_ignored[bid] = f"ohnehin ohne KI-Text ({reason})"
            if exported is None:
                out.skipped[bid] = reason
            else:
                out.texts[bid] = exported
        for bid in sorted(set(withhold) - loaded):
            out.held_ignored[bid] = "keine Datei in content/businesses"
        if withhold:
            print(
                f"--withhold-texts: {len(withhold)} Geschäfte, {len(out.held)} davon "
                f"zurückgehalten, {len(out.held_ignored)} ohne Wirkung"
            )
        return out

    def attach(self, report: dict, compact: bool = False) -> dict:
        """Setzt businesses[].texts. compact (Legislatur, Sachbereich): Sätze ohne Belege,
        die stehen in der Bilanz der Session."""
        for key, business in report.get("businesses", {}).items():
            item = self.texts.get(int(key))
            if item is None:
                # Teaser von checks zurückgehalten: kein Text, nur der Vermerk
                if held := self.held.get(int(key)):
                    business["textsWithheldByChecks"] = dict(held)
                continue
            if compact:
                item = {
                    k: {lang: [{"text": x["text"], "facts": []} for x in v[lang]] for lang in v}
                    if k in KINDS
                    else v
                    for k, v in item.items()
                }
            business["texts"] = item
        return report

    def log(self, report: dict) -> None:
        ids = {int(k) for k in report.get("businesses", {})}
        n = sum(1 for b in ids if b in self.texts)
        reasons = Counter(self.skipped[b] for b in ids if b in self.skipped)
        partial = sum(1 for b in ids if (self.texts.get(b) or {}).get("checks", {}).get("withheld"))
        print(f"KI-Texte: {n} von {len(ids)} Geschäften", end="")
        print(f", davon {partial} mit gesperrter Textart" if partial else "", end="")
        print(f", ausgelassen {dict(reasons)}" if reasons else "")
        for b in sorted(ids & set(self.skipped)):
            print(f"  ohne KI-Text {b}: {self.skipped[b]}")
        # Nur Codes und Textarten, nie Satztext (Befunde können Namen betreffen)
        for b in sorted(ids & set(self.held)):
            kinds = "; ".join(f"{k} ({', '.join(v)})" for k, v in self.held[b].items())
            print(f"  von checks zurückgehalten {b}: {kinds}")
        for b in sorted(ids & set(self.held_ignored)):
            print(f"  --withhold-texts ohne Wirkung {b}: {self.held_ignored[b]}")
