"""Angaben zu Geschäften gegen die Rohdaten prüfen (P1).

Die Seite nennt bei jeder Abstimmung die zuständige Kommission. Hier wird sie unabhängig
aus den Rohdaten bestimmt (Supervision AD1): die federführende Kommission des eigenen Rats,
in allen drei Sprachen dieselbe (gleiche organ.id). Eine mitberichtende Kommission ist
nicht zuständig.

Federführend ist eine Kommission pro Entwurf; ein Geschäft mit mehreren Entwürfen hat darum
oft mehrere (Supervision AS1). Exporte mit `committees` müssen genau die aktiven
federführenden des eigenen Rats nennen, nach organ.id. Steht das veraltete `committee` noch
im Export, muss es die erste davon sein.
"""

from __future__ import annotations

from .config import council_keys
from .findings import Findings
from .raw import Organ

# Stammdaten 128 (Rolle eines Organs bei einem Geschäft): «Federführend»
LEAD_ROLE = "1281001"
LANGS = ("de", "fr", "it")


def lead_candidates(organs: list[Organ], council: str) -> set[int] | None:
    """organ.id der Kommissionen, die als zuständig gelten dürfen.

    None: die Rohdaten führen keine Rolle (ältere Daten), dann nur die Sprachen prüfen.
    Leere Menge: nur Mitberichte, also keine zuständige Kommission.
    """
    if not any(o.role for o in organs):
        return None
    active = [o for o in organs if not o.ended] or organs
    leads = [o for o in active if o.role == LEAD_ROLE]
    keys = {k for k, c in council_keys().items() if c == council}
    own = [o for o in leads if o.council_key in keys] or leads
    return {o.organ_id for o in own if o.organ_id is not None}


def check_committees(
    rep: dict, organs: dict[int, list[Organ]], findings: Findings, where_prefix: str
) -> None:
    """Kommission jedes exportierten Geschäfts gegen die Rohdaten."""
    council = rep.get("council")
    for key, b in sorted((rep.get("businesses") or {}).items()):
        bid = int(b.get("id", key))
        base = f"{where_prefix}: businesses[{b.get('number') or bid}]"
        where = f"{base}.committee"
        exported = b.get("committee")
        raw = organs.get(bid, [])
        candidates = lead_candidates(raw, council) if raw else set()
        if "committees" in b:
            _check_list(b, raw, candidates, findings, base)
            continue
        if not exported:
            if candidates:
                findings.warning(
                    "P1",
                    "committee_missing",
                    where,
                    "Rohdaten nennen eine federführende Kommission, der Export keine",
                    expected=_names(raw, candidates),
                )
            continue
        same = _resolve(exported, raw, findings, where)
        if same is None:
            continue
        if candidates is None:
            continue
        if not candidates:
            findings.error(
                "P1",
                "committee_not_lead",
                where,
                "Rohdaten nennen nur Mitberichte, der Export eine zuständige Kommission",
                actual=exported,
            )
        elif not same & candidates:
            findings.error(
                "P1",
                "committee_not_lead",
                where,
                "Kommission ist nicht federführend (Mitbericht oder anderer Rat)",
                expected=_names(raw, candidates),
                actual=exported,
            )
        elif len(candidates) > 1:
            findings.warning(
                "P1",
                "committee_ambiguous",
                where,
                "Mehrere federführende Kommissionen im selben Rat, von Hand ansehen",
                expected=_names(raw, candidates),
                actual=exported,
            )


def _resolve(exported: dict, raw: list[Organ], findings: Findings, where: str) -> set | None:
    """organ.id, die in jeder Sprache den exportierten Namen tragen; None bei Fehler."""
    ids_per_lang = {
        lang: {o.organ_id for o in raw if o.lang == lang and o.name == exported.get(lang)}
        for lang in LANGS
        if exported.get(lang)
    }
    unknown = [lang for lang, ids in ids_per_lang.items() if not ids]
    if unknown or not ids_per_lang:
        findings.error(
            "P1",
            "committee_not_in_raw",
            where,
            f"Kommission steht nicht in den Rohdaten ({', '.join(unknown) or 'ohne Namen'})",
            actual=exported,
        )
        return None
    same = set.intersection(*ids_per_lang.values())
    if not same:
        findings.error(
            "P1",
            "committee_languages_differ",
            where,
            "Die Sprachen nennen verschiedene Kommissionen",
            actual=exported,
        )
        return None
    return same


def _check_list(
    b: dict, raw: list[Organ], candidates: set[int] | None, findings: Findings, base: str
) -> None:
    """businesses[].committees: alle aktiven federführenden des eigenen Rats (AS1)."""
    where = f"{base}.committees"
    listed = b.get("committees") or []
    ids: list[int] = []
    for i, item in enumerate(listed):
        same = _resolve(item or {}, raw, findings, f"{where}[{i}]")
        if same is None:
            return
        pick = (same & candidates) if candidates else same
        ids.append(min(pick or same, key=lambda x: (x is None, x)))
    # committee ist veraltet; steht es noch im Export (ältere Exporte), dann = erste
    if listed and "committee" in b and b["committee"] != listed[0]:
        findings.error(
            "P1",
            "committee_not_first",
            f"{base}.committee",
            "committee ist nicht die erste aus committees",
            expected=listed[0],
            actual=b.get("committee"),
        )
    if ids != sorted(set(ids), key=lambda x: (x is None, x)):
        findings.error(
            "P1",
            "committees_order",
            where,
            "Doppelt oder nicht nach organ.id sortiert",
            actual=ids,
        )
    if candidates is None:
        return
    if not candidates:
        if listed:
            findings.error(
                "P1",
                "committee_not_lead",
                where,
                "Rohdaten nennen nur Mitberichte, der Export zuständige Kommissionen",
                actual=listed,
            )
        return
    extra = set(ids) - candidates
    if extra:
        findings.error(
            "P1",
            "committee_not_lead",
            where,
            "Kommission ist nicht federführend (Mitbericht, beendet oder anderer Rat)",
            expected=_names(raw, candidates),
            actual=listed,
        )
    missing = candidates - set(ids)
    if missing:
        findings.error(
            "P1",
            "committees_incomplete",
            where,
            "Federführende Kommission der Rohdaten fehlt im Export",
            expected=_names(raw, candidates),
            actual=listed,
        )


def _names(raw: list[Organ], ids: set[int]) -> list[str]:
    return sorted({o.name for o in raw if o.lang == "de" and o.organ_id in ids})
