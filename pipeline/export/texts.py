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
"""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..texts import store
from ..texts.checks import names_for, release_state
from ..texts.settings import TextSettings, load_text_settings
from ..texts.source import BusinessSource, load_sources

LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
EXPORTED_REVIEW = ("unreviewed", "reviewed")
# Länge von texts.fileHash (Hex-Zeichen), wie die übrigen Hashes der KI-Texte
FILE_HASH_CHARS = 12


def _sentences(record: dict, lang: str, kind: str, facts: dict[str, dict]) -> list[dict]:
    """Sätze einer Textart mit ihren Belegen (amtliche Zitate aus facts)."""
    return [
        {
            "text": sentence["text"].strip(),
            "facts": [facts[f] for f in sentence.get("facts") or [] if f in facts],
        }
        for sentence in record["texts"][lang].get(kind) or []
    ]


def export_record(
    record: dict,
    source: BusinessSource | None,
    labels: dict[str, str] | None = None,
    settings: TextSettings | None = None,
    file_hash: str | None = None,
    names=None,
) -> tuple[dict | None, str]:
    """Exportform eines Texts, oder None mit dem Grund, warum er draussen bleibt.

    labels: lesbarer Name pro Modellschlüssel (config/texts.yaml models.<key>.label).
    file_hash: SHA-256 (Hex) der Datei content/businesses/<id>.yaml, aus der record gelesen
    wurde; der Export nennt die ersten FILE_HASH_CHARS Zeichen (fileHash).
    names: Namen der Ratsmitglieder aus den Rohdaten (pipeline.texts.checks.names_for); eine
    Textart mit vollem Namen in Satz oder Beleg bleibt gesperrt (release_state).
    """
    checks = record.get("checks") or {}
    review = record.get("review") or {}
    state = release_state(record, settings or load_text_settings(), names=names)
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
    # zeigt «von Menschen geprüft» pro Textart und Sprache.
    hand = {
        kind: {
            "date": ((review.get("kinds") or {}).get(kind) or {}).get("date"),
            "languages": langs,
        }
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
        | ({"withheld": withheld} if withheld else {}),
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

    @classmethod
    def load(cls, snapshots: list[Path], content: Path = store.CONTENT) -> "BusinessTexts":
        settings = load_text_settings()
        sources = load_sources(snapshots, LANGS, settings.source_fields)
        # Dieselben Einzelstimmen wie die Nachrechnung der Berichte (Snapshots der Sessionen):
        # Ein voller Name in Satz oder Beleg sperrt die Textart, auch übersteuert
        names = names_for(snapshots, settings)
        labels = {k: m["label"] for k, m in settings.raw["models"].items() if m.get("label")}
        out = cls()
        for record, digest in store.all_records_hashed(content):
            bid = int(record["id"])
            exported, reason = export_record(
                record, sources.get(bid), labels, settings, digest, names
            )
            if exported is None:
                out.skipped[bid] = reason
            else:
                out.texts[bid] = exported
        return out

    def attach(self, report: dict, compact: bool = False) -> dict:
        """Setzt businesses[].texts. compact (Legislatur, Sachbereich): Sätze ohne Belege,
        die stehen in der Bilanz der Session."""
        for key, business in report.get("businesses", {}).items():
            item = self.texts.get(int(key))
            if item is None:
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
