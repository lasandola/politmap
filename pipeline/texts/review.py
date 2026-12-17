"""Entwurf aus dem Dashboard KI-Texte übernehmen (docs/texte.md, «Freigabe von Hand»).

`python -m pipeline.texts apply-draft <entwurf.json> --summary <md> [--raw <Rohdaten>]`:
Freigeben, Ablehnen, Eingriff aufheben und Sätze bearbeiten, pro Geschäft gegen den Stand der
Datei, den das Dashboard gezeigt hat (base = SHA-256 der Datei). Geändert werden nur
review.kinds, review.history, die Sätze, checks.ai.kindHashes (Nachtrag vor der Bearbeitung)
und die Befunde der Regeln (danach neu, mit Rohdaten). Kein Sprachmodell.

Die Zusammenfassung ist öffentlich (Log, Commit): Nummer, Textart, Aktion, Sprachen, Nummern
der Sätze, übersteuerte harte Regeln und neue harte Befunde, nie Satztext und nie Namen. Eine
Bearbeitung, die einen Befund person_name hinzufügt, macht den ganzen Entwurf ungültig: Namen
von Ratsmitgliedern dürfen nie ins öffentliche Repo. Ausnahme (seit 0.19.0): Derselbe Entwurf
gibt diese Textart in dieser Sprache frei und übersteuert person_name ausdrücklich (override),
die Redaktion bestätigt also, dass kein Ratsmitglied genannt ist. Das hilft nur bei Fehlalarmen
der Nachnamen: Steht in einem Satz dieser Textart und Sprache oder in einem Beleg, den diese
Sätze nennen, ein voller Name (Vor- und Nachname), ist der ganze Entwurf ungültig. Regeln unter
review.not_overridable (missing_text, quote_not_found) machen ein override ungültig. Übernommen
wird nur Übersteuern mit einem Befund nach den Bearbeitungen; der Rest fällt weg und steht in
der Zusammenfassung («Übersteuern ohne Befund, nicht übernommen»).

Übersetzung auf Klick (seit 0.19.4, Häkchen «fr und it danach neu übersetzen»): Pro Geschäft
optional translate = {session, kinds}. Gültig nur, wenn jede Textart unter kinds im selben
Entwurf eine Bearbeitung in der Ausgangssprache hat. apply_draft gibt die Aufträge zurück
(Result.translate), nur für Textarten, deren deutsche Sätze sich geändert haben, in einer
geschriebenen Datei; die Übersetzung macht danach texte.yml (run --translate).
"""

import copy
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import store
from .checks import (
    PERSON_NAME,
    apply_rule_checks,
    fail_findings,
    finding_overridden,
    full_name_kinds,
    hand_languages,
    hand_overrides,
    kind_hashes,
    lang_hash,
    rule_findings,
    texts_hash,
)
from .settings import TEXT_KINDS, TextSettings
from .source import BusinessSource

ACTIONS = ("approve", "reject", "reset")
ACTION_WORDS = {
    "approve": "freigegeben",
    "reject": "abgelehnt",
    "reset": "Eingriff aufgehoben",
    "edit": "bearbeitet",
}
_ID = re.compile(r"[0-9]{1,12}")
# Session-ID im Auftrag zur Übersetzung: vierstellig wie in texte.yml
SESSION_MIN, SESSION_MAX = 1000, 9999
_HASH = re.compile(r"[0-9a-f]{64}")
# Teile des Entwurfs für Seitentexte (inhalte.yml) und der Zeitpunkt, den der Redaktionszugang
# mitliefert (GET api/entwurf/<id>: created, files, base, businesses); hier ohne Bedeutung
IGNORED = {"created", "files", "base"}


class DraftError(ValueError):
    """Ungültiger Entwurf oder Konflikt mit der Datei; Meldung deutsch, ohne Satztext."""


@dataclass
class Change:
    """Was ein Entwurf an einem Geschäft ändert (für Zusammenfassung und Commit)."""

    number: str
    kind: str
    action: str  # approve, reject, reset, edit
    languages: list[str]
    sentences: list[int] = field(default_factory=list)
    # approve: übersteuerte harte Regeln pro Sprache (nur Sprachen mit Regeln)
    overridden: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Result:
    changes: list[Change] = field(default_factory=list)
    hard: list[str] = field(default_factory=list)  # neue harte Befunde, ohne Detail
    written: list[Path] = field(default_factory=list)
    # Übersteuern ohne Befund, weggefallen: «<Nummer> <Textart> <Sprache>: <Regeln>»
    dropped: list[str] = field(default_factory=list)
    # Aufträge zur Übersetzung (seit 0.19.4): [{"number", "session", "kinds"}], nach ID
    translate: list[dict] = field(default_factory=list)
    # Sprachen, die eine Übersetzung neu schreibt (Konfiguration ohne Ausgangssprache)
    targets: list[str] = field(default_factory=list)


def _keys(obj: dict, allowed: set[str], where: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise DraftError(f"{where}: unbekannte Angabe {', '.join(extra)}")


def parse(data, settings: TextSettings) -> dict[int, dict]:
    """Form des Entwurfs prüfen. Ergebnis: Geschäft -> {base, actions, edits, translate}
    (translate None oder {session, kinds}, kinds in der Folge von TEXT_KINDS)."""
    if not isinstance(data, dict):
        raise DraftError("Entwurf: JSON-Objekt erwartet")
    _keys(data, {"businesses"} | IGNORED, "Entwurf")
    businesses = data.get("businesses") or {}
    if not isinstance(businesses, dict):
        raise DraftError("Entwurf: businesses muss ein Objekt sein")
    langs = settings.languages
    out: dict[int, dict] = {}
    for key, item in businesses.items():
        if not isinstance(key, str) or not _ID.fullmatch(key):
            raise DraftError(f"Entwurf: ungültige Geschäfts-ID {key!r}")
        where = f"Geschäft {key}"
        if not isinstance(item, dict):
            raise DraftError(f"{where}: Objekt erwartet")
        _keys(item, {"base", "actions", "edits", "translate"}, where)
        base = item.get("base")
        if not isinstance(base, str) or not _HASH.fullmatch(base):
            raise DraftError(f"{where}: base muss der SHA-256 der Datei sein (64 Hex-Zeichen)")
        actions, edits = item.get("actions") or [], item.get("edits") or []
        if not isinstance(actions, list) or not isinstance(edits, list):
            raise DraftError(f"{where}: actions und edits müssen Listen sein")
        if not actions and not edits:
            raise DraftError(f"{where}: keine Aktion und keine Bearbeitung")
        seen_kinds: dict[str, str] = {}
        for i, a in enumerate(actions, start=1):
            at = f"{where}, Aktion {i}"
            if not isinstance(a, dict):
                raise DraftError(f"{at}: Objekt erwartet")
            _keys(a, {"kind", "action", "languages", "override"}, at)
            kind, action = a.get("kind"), a.get("action")
            if kind not in TEXT_KINDS:
                raise DraftError(f"{at}: unbekannte Textart {kind!r}")
            if action not in ACTIONS:
                raise DraftError(f"{at}: unbekannte Aktion {action!r} (approve, reject, reset)")
            if kind in seen_kinds:
                raise DraftError(f"{at}: zweite Aktion für {kind}")
            seen_kinds[kind] = action
            chosen = a.get("languages")
            if action == "approve":
                if (
                    not isinstance(chosen, list)
                    or not chosen
                    or not all(isinstance(x, str) and x in langs for x in chosen)
                    or len(set(chosen)) != len(chosen)
                ):
                    raise DraftError(
                        f"{at}: approve braucht languages, je einmal aus {', '.join(langs)}"
                    )
                if "override" in a:
                    _check_override(a["override"], chosen, settings, at)
            elif chosen:
                raise DraftError(f"{at}: {action} ohne languages")
            elif "override" in a:
                raise DraftError(f"{at}: {action} ohne override")
        seen_edits: set[tuple] = set()
        for i, e in enumerate(edits, start=1):
            at = f"{where}, Bearbeitung {i}"
            if not isinstance(e, dict):
                raise DraftError(f"{at}: Objekt erwartet")
            _keys(e, {"kind", "lang", "sentence", "text", "facts", "delete"}, at)
            kind, lang, n = e.get("kind"), e.get("lang"), e.get("sentence")
            if kind not in TEXT_KINDS:
                raise DraftError(f"{at}: unbekannte Textart {kind!r}")
            if lang not in langs:
                raise DraftError(f"{at}: unbekannte Sprache {lang!r}")
            if not isinstance(n, int) or isinstance(n, bool) or n < 1:
                raise DraftError(f"{at}: sentence muss eine Satznummer ab 1 sein")
            if (kind, lang, n) in seen_edits:
                raise DraftError(f"{at}: {kind} {lang} Satz {n} doppelt")
            seen_edits.add((kind, lang, n))
            if seen_kinds.get(kind) in ("reject", "reset"):
                raise DraftError(f"{at}: {kind} wird bearbeitet und zugleich {seen_kinds[kind]}")
            if e.get("delete") is not None:
                if e.get("delete") is not True or "text" in e or "facts" in e:
                    raise DraftError(f"{at}: delete nur als true, ohne text und facts")
                continue
            text, facts = e.get("text"), e.get("facts")
            if not isinstance(text, str) or not text.strip():
                raise DraftError(f"{at}: text fehlt")
            if len(text.strip()) > settings.max_sentence_chars:
                raise DraftError(
                    f"{at}: Satz länger als {settings.max_sentence_chars} Zeichen "
                    "(review.max_sentence_chars)"
                )
            if (
                not isinstance(facts, list)
                or not all(isinstance(x, str) for x in facts)
                or len(set(facts)) != len(facts)
            ):
                raise DraftError(f"{at}: facts muss eine Liste von Beleg-IDs sein, je einmal")
        translate = _check_translate(item.get("translate"), edits, settings, where)
        out[int(key)] = {"base": base, "actions": actions, "edits": edits, "translate": translate}
    return out


def _check_translate(value, edits: list[dict], settings: TextSettings, where: str) -> dict | None:
    """translate eines Geschäfts: {"session": vierstellige Session-ID als Zahl, "kinds":
    [Textarten, je einmal]}; jede Textart braucht im selben Entwurf eine Bearbeitung in der
    Ausgangssprache (Ersetzen oder Löschen eines Satzes). Ohne Angabe oder null: None."""
    if value is None:
        return None
    base = settings.base_language
    if not isinstance(value, dict):
        raise DraftError(f"{where}: translate muss ein Objekt {{session, kinds}} sein")
    _keys(value, {"session", "kinds"}, f"{where}, translate")
    session, kinds = value.get("session"), value.get("kinds")
    if (
        not isinstance(session, int)
        or isinstance(session, bool)
        or not SESSION_MIN <= session <= SESSION_MAX
    ):
        raise DraftError(f"{where}: translate braucht session, eine vierstellige Session-ID")
    if (
        not isinstance(kinds, list)
        or not kinds
        or not all(isinstance(k, str) and k in TEXT_KINDS for k in kinds)
        or len(set(kinds)) != len(kinds)
    ):
        raise DraftError(
            f"{where}: translate braucht kinds, Textarten je einmal aus {', '.join(TEXT_KINDS)}"
        )
    edited = {e["kind"] for e in edits if e["lang"] == base}
    if missing := [k for k in TEXT_KINDS if k in kinds and k not in edited]:
        raise DraftError(
            f"{where}: translate {', '.join(missing)} ohne Bearbeitung in {base} im selben Entwurf"
        )
    return {"session": session, "kinds": [k for k in TEXT_KINDS if k in kinds]}


def _hard_list(settings: TextSettings) -> list[str]:
    """review.hard_checks in der Reihenfolge der Konfiguration (ohne Eintrag: jede Regel)."""
    raw = (settings.raw.get("review") or {}).get("hard_checks")
    return [str(x) for x in raw] if raw is not None else ["jede Regel"]


def _normal_checks(checks, settings: TextSettings) -> list[str]:
    """Regeln eines override in fester Folge: wie review.hard_checks, übrige nach Code."""
    order = {c: i for i, c in enumerate(_hard_list(settings))}
    return sorted(set(checks), key=lambda c: (order.get(c, len(order)), c))


def _overridable_list(settings: TextSettings) -> list[str]:
    """Regeln, die sich übersteuern lassen, für Meldungen: review.hard_checks ohne
    review.not_overridable (ohne hard_checks: jede Regel ausser den nie übersteuerbaren)."""
    fixed = settings.not_overridable
    raw = (settings.raw.get("review") or {}).get("hard_checks")
    if raw is None:
        return [f"jede Regel ausser {', '.join(fixed)}" if fixed else "jede Regel"]
    return [str(x) for x in raw if str(x) not in fixed]


def _check_override(override, chosen: list[str], settings: TextSettings, at: str) -> None:
    """override einer Freigabe: {Sprache: [harte Regel, …]}, nicht leer; jede Sprache bekannt
    und unter languages der Aktion, jede Liste nicht leer, jede Regel hart (review.hard_checks),
    nicht unter review.not_overridable und je Sprache einmal."""
    if not isinstance(override, dict) or not override:
        raise DraftError(f"{at}: override muss ein Objekt {{Sprache: [Regeln]}} sein, nicht leer")
    # Die Meldung ist öffentlich: unbekannte Werte nicht wiederholen
    for lang, checks in override.items():
        if lang not in settings.languages:
            raise DraftError(
                f"{at}: override mit unbekannter Sprache (nur {', '.join(settings.languages)})"
            )
        if lang not in chosen:
            raise DraftError(f"{at}: override {lang} ohne Freigabe dieser Sprache (languages)")
        if not isinstance(checks, list) or not checks:
            raise DraftError(f"{at}: override {lang} braucht eine Liste harter Regeln")
        # Nie übersteuerbar (missing_text, quote_not_found): Nennt die Meldung, die Werte
        # stammen aus der Konfiguration, nicht aus dem Entwurf
        fixed = [c for c in settings.not_overridable if c in checks]
        if fixed:
            raise DraftError(
                f"{at}: override {lang}: {', '.join(fixed)} lässt sich nie übersteuern "
                "(review.not_overridable)"
            )
        known = [x for x in checks if isinstance(x, str) and settings.can_override(x)]
        if len(known) != len(checks):
            raise DraftError(
                f"{at}: override {lang}: nur harte Regeln aus review.hard_checks "
                f"({', '.join(_overridable_list(settings))})"
            )
        if len(set(checks)) != len(checks):
            raise DraftError(f"{at}: override {lang}: Regel doppelt")


def _entry(review: dict, kind: str) -> dict:
    return (review.get("kinds") or {}).get(kind) or {}


def _hard_keys(record: dict, settings: TextSettings) -> Counter:
    return Counter(
        (x.get("check"), x.get("lang"), x.get("text"))
        for x in fail_findings(record, settings)
        if settings.is_hard(x.get("check", ""))
    )


def _present_checks(
    record: dict, settings: TextSettings, source: BusinessSource, names
) -> dict[tuple[str, str], set[str]]:
    """Regeln mit Befund fail pro (Textart, Sprache), mit den Regeln neu gerechnet (auf einer
    Kopie; die Regeln hängen nicht von review ab). Ein Befund gilt für (K, L), wenn er an K
    hängt und lang L oder keine lang hat, oder wenn er keine Textart hat, gleich mit welcher
    lang: Einen Befund ohne Textart hebt nur ein Übersteuern in jeder Sprache auf (Freigabe pro
    Textart, Schritt 4)."""
    probe = copy.deepcopy(record)
    apply_rule_checks(probe, settings, source, names)
    langs = settings.languages
    out: dict[tuple[str, str], set[str]] = {}
    for x in fail_findings(probe, settings):
        kind, lang = x.get("text"), x.get("lang")
        if kind in TEXT_KINDS:
            targets = [(kind, lang_) for lang_ in langs if lang in (lang_, None)]
        else:
            targets = [(k, lang_) for k in TEXT_KINDS for lang_ in langs]
        for key in targets:
            out.setdefault(key, set()).add(x.get("check"))
    return out


def _name_keys(record: dict, settings: TextSettings, source: BusinessSource, names) -> Counter:
    """Befunde person_name pro (Textart, Sprache), mit den heutigen Namen gerechnet. Vorher und
    nachher mit denselben Rohdaten, damit ein veralteter gespeicherter Befund nichts verdeckt."""
    return Counter(
        (x.get("text"), x.get("lang"))
        for x in rule_findings(record, settings, source, names)
        if x.get("check") == "person_name"
    )


def apply_business(
    record: dict,
    draft: dict,
    settings: TextSettings,
    source: BusinessSource,
    names,
    today: str,
) -> tuple[dict, list[Change], list[str], list[str]]:
    """Entwurf auf eine Datei anwenden (Kopie). Ergebnis: neuer Stand, Änderungen, neue
    harte Befunde (ohne Detail) und weggefallenes Übersteuern ohne Befund («<Nummer> <Textart>
    <Sprache>: <Regeln>»). Ohne Änderung bleibt der Stand gleich."""
    record = copy.deepcopy(record)
    number = str(record.get("number") or record["id"])
    langs = settings.languages
    review = record.setdefault("review", store.new_review())
    texts = record.setdefault("texts", {})
    fact_ids = {x["id"] for x in record.get("facts") or []}
    before_hard = _hard_keys(record, settings)
    before_names = _name_keys(record, settings, source, names) if names is not None else None
    # Nachtrag: Passt die KI-Prüfung noch zu den Texten vor der Bearbeitung, gilt sie danach
    # für jede nicht bearbeitete Textart weiter (kindHashes aus dem Stand vor der Bearbeitung).
    ai = (record.get("checks") or {}).get("ai")
    if ai and not ai.get("kindHashes") and ai.get("textsHash") == texts_hash(record):
        ai["kindHashes"] = kind_hashes(record, settings)
    valid = {kind: hand_languages(record, kind, settings) for kind in TEXT_KINDS}
    valid_over = {kind: hand_overrides(record, kind, settings, valid[kind]) for kind in TEXT_KINDS}
    actions = {a["kind"]: a for a in draft["actions"]}

    def override(kind: str) -> dict[str, list[str]]:
        a = actions.get(kind) or {}
        return (a.get("override") or {}) if a.get("action") == "approve" else {}

    # Bearbeitungen: Satznummern nach dem Stand der Datei; erst ersetzen, dann löschen
    changes: list[Change] = []
    edited: dict[str, set[str]] = {}
    groups: dict[tuple[str, str], list[dict]] = {}
    for e in draft["edits"]:
        groups.setdefault((e["kind"], e["lang"]), []).append(e)
    for kind in TEXT_KINDS:
        for lang in langs:
            items = groups.get((kind, lang))
            if not items:
                continue
            old = list((texts.get(lang) or {}).get(kind) or [])
            new = [dict(s) for s in old]
            deleted = []
            for e in items:
                n = e["sentence"]
                if n > len(old):
                    raise DraftError(
                        f"Geschäft {number}: {kind} {lang} hat keinen Satz {n}, neu laden"
                    )
                if e.get("delete"):
                    deleted.append(n)
                    continue
                unknown = [f for f in e["facts"] if f not in fact_ids]
                if unknown:
                    raise DraftError(
                        f"Geschäft {number}: {kind} {lang} Satz {n}: Beleg "
                        f"{', '.join(unknown)} steht nicht in der Belegliste"
                    )
                new[n - 1] = {"text": e["text"].strip(), "facts": list(e["facts"])}
            for n in sorted(deleted, reverse=True):
                del new[n - 1]
            if new == old:
                continue
            texts.setdefault(lang, {})[kind] = new
            edited.setdefault(kind, set()).add(lang)
            touched = sorted(e["sentence"] for e in items)
            changes.append(Change(number, kind, "edit", [lang], touched))
            entry = {"date": today, "kind": kind, "action": "edited", "languages": [lang]}
            entry["sentences"] = touched
            if deleted:
                entry["deleted"] = sorted(deleted)
            review.setdefault("history", []).append(entry)

    # Namen von Ratsmitgliedern dürfen nie ins öffentliche Repo: Hat eine Textart in einer
    # Sprache nach der Bearbeitung mehr Befunde person_name als vorher, ist der ganze Entwurf
    # ungültig (keine Datei geändert), ausser derselbe Entwurf gibt sie in dieser Sprache frei
    # und übersteuert person_name (die Redaktion bestätigt: kein Ratsmitglied genannt). Andere
    # neue harte Befunde stehen nur in der Zusammenfassung. Die Meldung nennt weder Satz noch
    # Namen.
    if edited:
        if before_names is None:
            raise DraftError(
                f"Geschäft {number}: Bearbeitung ohne Namen der Ratsmitglieder aus den "
                "Rohdaten nicht prüfbar (person_name), nicht übernommen"
            )
        after_names = _name_keys(record, settings, source, names)
        order = [(kind, lang) for kind in TEXT_KINDS for lang in langs]
        order += sorted(set(after_names) - set(order), key=str)
        named = [
            " ".join(str(x) for x in key if x)
            for key in order
            if after_names.get(key, 0) > before_names.get(key, 0)
            and not (
                key[0] in TEXT_KINDS and "person_name" in override(key[0]).get(key[1] or "", [])
            )
        ]
        if named:
            raise DraftError(
                "; ".join(
                    f"{number} {where}: Bearbeitung nennt vermutlich ein Ratsmitglied, "
                    "nicht übernommen"
                    for where in named
                )
            )

    # Ein voller Name lässt sich nie übersteuern: Die unabhängige Nachrechnung sucht «Vorname
    # Nachname» und «Nachname Vorname» im ganzen Export, auch im Zitat eines Belegs, und ein
    # Treffer macht den Prüfbericht rot (keine Veröffentlichung). override person_name hilft nur
    # bei Fehlalarmen der Nachnamen. Geprüft wird jede Textart und Sprache, für die der Entwurf
    # person_name übersteuert, nach den Bearbeitungen: Sätze und die Belege, die sie nennen. Die
    # Meldung nennt weder Satz noch Namen.
    asked = [
        (kind, lang)
        for kind in TEXT_KINDS
        for lang in langs
        if PERSON_NAME in override(kind).get(lang, [])
    ]
    if asked:
        if names is None:
            raise DraftError(
                f"Geschäft {number}: override person_name ohne Namen der Ratsmitglieder aus den "
                "Rohdaten nicht prüfbar, nicht übernommen"
            )
        full = full_name_kinds(record, settings, names, {k for k, _ in asked})
        if hits := [f"{kind} {lang}" for kind, lang in asked if (kind, lang) in full]:
            raise DraftError(
                "; ".join(
                    f"{number} {where}: Satz oder Beleg nennt ein Ratsmitglied mit Vor- und "
                    "Nachnamen, person_name lässt sich nicht übersteuern, nicht übernommen"
                    for where in hits
                )
            )

    # Übersteuern nur mit Befund (seit 0.19.0): Schreibt der Entwurf den Eintrag einer
    # Textart, bleiben in overrides[L] nur Regeln mit einem Befund fail für (K, L) nach den
    # Bearbeitungen. Sonst verdeckte ein Übersteuern ohne Befund still spätere Befunde.
    present = _present_checks(record, settings, source, names)
    dropped: list[str] = []
    kinds = review.setdefault("kinds", {})
    for kind in TEXT_KINDS:
        action = actions.get(kind)
        mine = edited.get(kind, set())
        if action and action["action"] == "reject":
            current = _entry(review, kind)
            if current.get("status") == "rejected":
                continue
            kinds[kind] = {
                "status": "rejected",
                "date": today,
                "languages": [],
                "hashes": {},
                "edited": list(current.get("edited") or []),
            }
            changes.append(Change(number, kind, "reject", []))
            review.setdefault("history", []).append(
                {"date": today, "kind": kind, "action": "rejected", "languages": []}
            )
            continue
        if action and action["action"] == "reset":
            if kind not in kinds:
                continue
            del kinds[kind]
            changes.append(Change(number, kind, "reset", []))
            review.setdefault("history", []).append(
                {"date": today, "kind": kind, "action": "reset", "languages": []}
            )
            continue
        chosen = set(action["languages"]) if action else set()
        for lang in sorted(chosen):
            if not (texts.get(lang) or {}).get(kind):
                raise DraftError(f"Geschäft {number}: {kind} {lang} hat keine Sätze zum Freigeben")
        # Gültige frühere Freigaben bleiben (bearbeitete Sprachen gelten neu)
        keep = set(valid[kind]) - mine
        new_langs = keep | chosen | mine
        # Übersteuern: Eine neue Freigabe einer Sprache ersetzt ihr override, eine Bearbeitung
        # ohne neue Freigabe lässt es verfallen, übrige gültige Freigaben behalten ihres
        asked = override(kind)
        before_over = valid_over[kind]
        new_over: dict[str, list[str]] = {}
        gone: dict[str, list[str]] = {}
        for lang in langs:
            if lang in chosen:
                checks = _normal_checks(asked.get(lang) or [], settings)
            elif lang in keep:
                checks = _normal_checks(before_over.get(lang) or [], settings)
            else:
                checks = []
            found = present.get((kind, lang), set())
            if without := [c for c in checks if c not in found]:
                gone[lang] = without
            if checks := [c for c in checks if c in found]:
                new_over[lang] = checks
        # Eine Bearbeitung gibt ihre Sprache schon frei (Eintrag edited im Verlauf); eine
        # Freigabe steht im Verlauf, wenn sie eine Sprache neu freigibt oder ihr override ändert
        logged = [
            lang
            for lang in langs
            if lang in chosen
            and (
                (lang not in keep and lang not in mine)
                or (lang in keep and set(new_over.get(lang, [])) != set(before_over.get(lang, [])))
                or (lang in mine and new_over.get(lang))
            )
        ]
        # Weggefallen: Verlangtes immer nennen, bisheriges nur, wenn der Eintrag neu geschrieben
        # wird (sonst bleibt die Datei, wie sie ist)
        write = bool(new_langs) and bool(mine or logged)
        dropped += [
            f"{number} {kind} {lang}: {', '.join(c)}"
            for lang, c in gone.items()
            if lang in chosen or write
        ]
        if not write:
            continue  # nichts Neues
        current = _entry(review, kind)
        entry = {
            "status": "approved",
            "date": today,
            "languages": [lang for lang in langs if lang in new_langs],
            "hashes": {lang: lang_hash(record, kind, lang) for lang in langs if lang in new_langs},
        }
        if new_over:
            entry["overrides"] = new_over
        entry["edited"] = [
            lang for lang in langs if lang in mine | set(current.get("edited") or [])
        ]
        kinds[kind] = entry
        if logged:
            shown = {lang: new_over[lang] for lang in logged if lang in new_over}
            changes.append(Change(number, kind, "approve", logged, overridden=shown))
            item = {"date": today, "kind": kind, "action": "approved", "languages": logged}
            if shown:
                item["overridden"] = shown
            review.setdefault("history", []).append(item)
    if not kinds:
        review.pop("kinds", None)
    if not changes:
        return record, [], [], dropped
    # Feste Reihenfolge in der Datei: bisherige Felder, dann kinds, dann history
    order = ["status", "date", "languages", "note", "kinds", "history"]
    record["review"] = {k: review[k] for k in order if k in review} | {
        k: v for k, v in review.items() if k not in order
    }
    apply_rule_checks(record, settings, source, names)
    after_hard = _hard_keys(record, settings)
    lifted = {
        (x.get("check"), x.get("lang"), x.get("text"))
        for x in fail_findings(record, settings)
        if finding_overridden(record, x, settings, names)
    }
    word = settings.review_text("labels", "overridden")
    new_hard = []
    for key, count in sorted(after_hard.items(), key=lambda kv: tuple(str(v) for v in kv[0])):
        if count > before_hard.get(key, 0):
            check, lang, kind = key
            where = ", ".join(str(x) for x in (kind, lang) if x)
            label = settings.review_text("labels", check)
            note = f", {word}" if key in lifted else ""
            new_hard.append(f"{number}: {check} ({label}){f', {where}' if where else ''}{note}")
    return record, changes, new_hard, dropped


def apply_draft(
    draft: dict[int, dict],
    settings: TextSettings,
    sources: dict[int, BusinessSource],
    names,
    content: Path | None = None,
    today: str | None = None,
) -> Result:
    """Alle Geschäfte des Entwurfs prüfen und anwenden; geschrieben wird erst, wenn alle
    gültig sind (sonst DraftError, keine Datei geändert)."""
    content = content or store.CONTENT
    today = today or date.today().isoformat()
    result = Result()
    pending: list[dict] = []
    for bid, item in sorted(draft.items()):
        path = store.path_for(bid, content)
        if not path.is_file():
            raise DraftError(f"Geschäft {bid}: keine Datei content/businesses/{bid}.yaml")
        if store.file_hash(path) != item["base"]:
            raise DraftError(
                f"Geschäft {bid}: Datei inzwischen geändert, Dashboard neu laden und den "
                "Entwurf noch einmal erstellen"
            )
        record = store.read(path)
        if int(record.get("id", -1)) != bid:
            raise DraftError(f"Geschäft {bid}: Datei nennt eine andere ID")
        if bid not in sources:
            raise DraftError(
                f"Geschäft {bid}: nicht in den Rohdaten (für Zitate und Namen nötig, --raw)"
            )
        new, changes, hard, dropped = apply_business(
            record, item, settings, sources[bid], names, today
        )
        result.changes += changes
        result.hard += hard
        result.dropped += dropped
        if changes:
            pending.append(new)
            job = _translate_job(new, item.get("translate"), changes, settings)
            if job:
                result.translate.append(job)
    result.targets = [x for x in settings.languages if x != settings.base_language]
    for record in pending:
        result.written.append(store.write(record, content))
    return result


def _translate_job(
    record: dict, asked: dict | None, changes: list[Change], settings: TextSettings
) -> dict | None:
    """Auftrag zur Übersetzung für ein geändertes Geschäft: nur Textarten aus asked, deren
    Sätze in der Ausgangssprache sich mit diesem Entwurf geändert haben (Änderung edit)."""
    if not asked:
        return None
    base = settings.base_language
    edited = {c.kind for c in changes if c.action == "edit" and base in c.languages}
    kinds = [k for k in asked["kinds"] if k in edited]
    if not kinds:
        return None
    number = str(record.get("number") or record["id"])
    return {"number": number, "session": asked["session"], "kinds": kinds}


def translate_lines(result: Result) -> list[str]:
    """Eine Zeile pro Auftrag und Textart: «<Nummer> <Textart>: fr und it werden neu
    übersetzt». Nie Satztext."""
    langs = " und ".join(result.targets) or "die Übersetzungen"
    verb = "wird" if len(result.targets) == 1 else "werden"
    return [
        f"{job['number']} {kind}: {langs} {verb} neu übersetzt"
        for job in result.translate
        for kind in job["kinds"]
    ]


def summary_markdown(result: Result, error: str | None = None) -> str:
    """Zusammenfassung für Log und Commit: nie Satztext, nie Namen."""
    if error:
        return f"## KI-Texte: Entwurf nicht übernommen\n\n{error}\n"
    lines = ["## KI-Texte: Entwurf übernommen", ""]
    gone = [dropped_line(result), ""] if result.dropped else []
    if not result.changes:
        return "\n".join(lines + ["Keine Änderung (alles schon so gespeichert).", "", *gone])
    lines += [
        "| Geschäft | Textart | Aktion | Sprachen | Sätze |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in result.changes:
        sentences = ", ".join(str(n) for n in c.sentences) or "–"
        lines.append(
            f"| {c.number} | {c.kind} | {ACTION_WORDS[c.action]} | "
            f"{', '.join(c.languages) or '–'} | {sentences} |"
        )
    lines.append("")
    overridden = [
        f"- {c.number} {c.kind} {lang}: {', '.join(checks)}"
        for c in result.changes
        for lang, checks in c.overridden.items()
    ]
    if overridden:
        lines += [
            "Harte Regeln von Hand übersteuert (gelten als geprüft, solange der Text gleich "
            "bleibt, docs/texte.md):",
            *overridden,
            "",
        ]
    lines += gone
    if result.translate:
        lines += [
            "Neu übersetzen nach der Bearbeitung in de (Lauf KI-Texte, nach der Übernahme):",
            *[f"- {x}" for x in translate_lines(result)],
            "",
        ]
    if result.hard:
        lines += [
            "Neue harte Befunde (sperren auch nach der Freigabe, ausser von Hand übersteuert, "
            "docs/texte.md):",
            *[f"- {x}" for x in result.hard],
            "",
        ]
    else:
        lines += ["Keine neuen harten Befunde.", ""]
    return "\n".join(lines)


def dropped_line(result: Result) -> str:
    """Eine Zeile für weggefallenes Übersteuern ohne Befund (nur Codes, nie Satztext)."""
    return f"Übersteuern ohne Befund, nicht übernommen: {'; '.join(result.dropped)}"


def commit_lines(result: Result) -> list[str]:
    """Kurzform pro Änderung, z. B. für den Commit-Text: Nummer, Textart, Aktion, Sprachen,
    übersteuerte Regeln (nur die behaltenen); danach, falls etwas wegfiel, dropped_line, und
    die Aufträge zur Übersetzung (translate_lines)."""
    out = []
    for c in result.changes:
        langs = f" ({', '.join(c.languages)})" if c.languages else ""
        over = "; ".join(f"{lang}: {', '.join(checks)}" for lang, checks in c.overridden.items())
        over = f", übersteuert {over}" if over else ""
        out.append(f"{c.number} {c.kind}: {ACTION_WORDS[c.action]}{langs}{over}")
    if result.dropped:
        out.append(dropped_line(result))
    return out + translate_lines(result)


def load(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise DraftError(f"Entwurf nicht lesbar: {type(e).__name__}") from None
