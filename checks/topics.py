"""Themenfelder (config/topics.yaml): Zuordnung und Anzahlen pro Feld prüfen.

Etappe 1 der Themen (Entscheid 7.12.2026): Filter, Icons und der Block «Worüber
abgestimmt wurde» zeigen Anzahlen pro Themenfeld. Die Prüfung liest die Zuordnung selbst aus
config/topics.yaml und zählt aus den Rohdaten nach, ohne Code aus pipeline/.

- P1 official_topics_raw: officialTopics eines Geschäfts = Sachbereiche der Rohdaten
  (alle Sprachfassungen vereinigt, sortiert).
- P2 topic_fields_business: businesses[id].topicFields = Felder, deren official-Liste einen
  der Sachbereiche enthält, in der Reihenfolge von topics.yaml.
- P2 topic_field_stats: pro Feld businesses (Geschäfte mit mindestens einer Abstimmung im
  Bericht, auch nur gefilterte), counted (nicht gefilterte Abstimmungen dieser Geschäfte),
  byBusiness nach businessId aufsteigend; alle Felder in Dateifolge, auch mit 0.
  Abstimmungen ohne Geschäft zählen nirgends, ein Geschäft zählt in jedem seiner Felder.
- P4 topic_fields_*: Liste der Felder, Version, Bezeichnungen, innere Summen.

Exporte ohne Themenfelder (vor der Einführung) ergeben nur einen Hinweis. Ist die Version der
Zuordnung im Export eine andere als in topics.yaml, vergleicht P2 nur die innere Stimmigkeit.
"""

from __future__ import annotations

from collections.abc import Iterable

from .config import TopicFieldMap
from .findings import Findings

LANGS = ("de", "fr", "it")
MAX_FINDINGS = 10  # pro Bericht und Code, danach eine Sammelmeldung


class _Limited:
    def __init__(self, findings: Findings, where: str) -> None:
        self.f = findings
        self.where = where
        self.count: dict[str, int] = {}
        self.check: dict[str, str] = {}

    def error(self, check: str, code: str, path: str, msg: str, **kw) -> None:
        n = self.count.get(code, 0) + 1
        self.count[code] = n
        self.check[code] = check
        if n <= MAX_FINDINGS:
            self.f.error(check, code, f"{self.where}: {path}", msg, **kw)

    def finish(self) -> None:
        for code, n in sorted(self.count.items()):
            if n > MAX_FINDINGS:
                self.f.error(
                    self.check[code],
                    f"{code}_more",
                    self.where,
                    f"Weitere {n - MAX_FINDINGS} Abweichungen ({code}) nicht einzeln aufgeführt",
                )


def check_topic_fields_export(rep: dict, cfg: TopicFieldMap, findings: Findings) -> bool:
    """P4 ohne Rohdaten. Gibt True zurück, wenn die Zuordnung der Datei gilt."""
    where = rep.get("id", "?")
    info = rep.get("topicFields")
    stats = rep.get("topicFieldStats")
    per_business = any("topicFields" in b for b in (rep.get("businesses") or {}).values())
    if info is None:
        if stats is not None or per_business:
            findings.error(
                "P4",
                "topic_fields_missing",
                where,
                "topicFieldStats oder businesses[].topicFields ohne topicFields",
            )
        else:
            findings.info(
                "P4",
                "not_in_export",
                f"{where}: topicFields",
                "Export ohne Themenfelder (älterer Stand), nicht geprüft",
            )
        return False
    if stats is None:
        findings.error("P4", "topic_fields_missing", f"{where}: topicFieldStats", "Fehlt")
    ids = [x.get("id") for x in info.get("fields") or []]
    if len(set(ids)) != len(ids):
        findings.error("P4", "topic_fields_list", f"{where}: topicFields.fields", "Doppelt")
    for x in info.get("fields") or []:
        label = x.get("label") or {}
        missing = [lang for lang in LANGS if not label.get(lang)]
        if missing:
            findings.error(
                "P4",
                "topic_fields_label",
                f"{where}: topicFields.fields[{x.get('id')}]",
                "Bezeichnung fehlt",
                actual=missing,
            )
    for bid, b in sorted((rep.get("businesses") or {}).items()):
        unknown = [f for f in b.get("topicFields") or [] if f not in ids]
        if "topicFields" not in b:
            findings.error(
                "P4", "topic_fields_missing", f"{where}: businesses[{bid}].topicFields", "Fehlt"
            )
        elif unknown:
            findings.error(
                "P4",
                "topic_fields_unknown",
                f"{where}: businesses[{bid}].topicFields",
                "Themenfeld nicht in topicFields.fields",
                actual=unknown,
            )
    if stats is not None:
        _stats_invariants(rep, stats, ids, findings)

    current = str(info.get("version")) == cfg.version
    if not current:
        findings.info(
            "P4",
            "topic_fields_version",
            f"{where}: topicFields.version",
            "Zuordnung einer anderen Version als config/topics.yaml, nur innere Prüfung",
            expected=cfg.version,
            actual=info.get("version"),
        )
        return False
    if ids != cfg.order:
        findings.error(
            "P4",
            "topic_fields_list",
            f"{where}: topicFields.fields",
            "Felder oder Reihenfolge weichen von config/topics.yaml ab",
            expected=cfg.order,
            actual=ids,
        )
    for x in info.get("fields") or []:
        fid = x.get("id")
        if fid in cfg.labels:
            exp = {lang: cfg.labels[fid].get(lang) for lang in LANGS}
            act = {lang: (x.get("label") or {}).get(lang) for lang in LANGS}
            if exp != act:
                findings.error(
                    "P4",
                    "topic_fields_label",
                    f"{where}: topicFields.fields[{fid}].label",
                    "Bezeichnung weicht von config/topics.yaml ab",
                    expected=exp,
                    actual=act,
                )
    return True


def _stats_invariants(rep: dict, stats: list, ids: list, findings: Findings) -> None:
    where = rep.get("id", "?")
    got = [s.get("id") for s in stats]
    if got != ids:
        findings.error(
            "P4",
            "topic_field_stats_order",
            f"{where}: topicFieldStats",
            "Nicht genau die Felder aus topicFields.fields in deren Reihenfolge",
            expected=ids,
            actual=got,
        )
    total = sum(1 for v in rep.get("votes") or [] if not v.get("filtered"))
    for s in stats:
        p = f"{where}: topicFieldStats[{s.get('id')}]"
        items = s.get("byBusiness") or []
        bids = [x.get("businessId") for x in items]
        if bids != sorted(bids) or len(set(bids)) != len(bids):
            findings.error("P4", "topic_field_stats_order", f"{p}.byBusiness", "Nicht aufsteigend")
        if len(items) != s.get("businesses"):
            findings.error(
                "P4",
                "topic_field_stats_sum",
                f"{p}.businesses",
                "Anzahl Geschäfte ≠ Länge von byBusiness",
                expected=len(items),
                actual=s.get("businesses"),
            )
        if sum(int(x.get("counted") or 0) for x in items) != s.get("counted"):
            findings.error(
                "P4",
                "topic_field_stats_sum",
                f"{p}.counted",
                "counted ≠ Summe über byBusiness",
                expected=sum(int(x.get("counted") or 0) for x in items),
                actual=s.get("counted"),
            )
        if rep.get("votes") and int(s.get("counted") or 0) > total:
            findings.error(
                "P4",
                "topic_field_stats_sum",
                f"{p}.counted",
                "Mehr gezählte Abstimmungen als im ganzen Bericht",
                expected=total,
                actual=s.get("counted"),
            )
        for x in items:
            b = (rep.get("businesses") or {}).get(str(x.get("businessId"))) or {}
            if s.get("id") not in (b.get("topicFields") or []):
                findings.error(
                    "P4",
                    "topic_field_stats_business",
                    f"{p}.byBusiness[{x.get('businessId')}]",
                    "Geschäft gehört laut businesses[].topicFields nicht zu diesem Feld",
                )


def expected_stats(
    votes: Iterable[tuple[int | None, bool]],
    fields_of: dict[int, list[str]],
    order: list[str],
) -> list[dict]:
    """votes: (businessId, gezählt) pro Abstimmung des Berichts."""
    per_field: dict[str, dict[int, int]] = {f: {} for f in order}
    for bid, counted in votes:
        if bid is None:
            continue
        for f in fields_of.get(bid, []):
            if f in per_field:
                per_field[f][bid] = per_field[f].get(bid, 0) + (1 if counted else 0)
    return [
        {
            "id": f,
            "businesses": len(per_field[f]),
            "counted": sum(per_field[f].values()),
            "byBusiness": [
                {"businessId": b, "counted": n} for b, n in sorted(per_field[f].items())
            ],
        }
        for f in order
    ]


def check_topic_fields_raw(
    rep: dict,
    raw_topics: dict[int, list[str]],
    votes: list[tuple[int | None, bool]],
    cfg: TopicFieldMap,
    current: bool,
    findings: Findings,
) -> None:
    """P1 und P2 gegen die Rohdaten.

    raw_topics: Sachbereiche pro Geschäft aus den Rohdaten des Berichts (alle Sprachen).
    votes: (businessId, gezählt) jeder Abstimmung des Berichts, aus der Nachrechnung.
    current: topicFields.version des Exports = config/topics.yaml.
    """
    where = rep.get("id", "?")
    lim = _Limited(findings, where)
    businesses = rep.get("businesses") or {}
    for key, b in sorted(businesses.items(), key=lambda kv: int(kv[0])):
        bid = int(key)
        if bid not in raw_topics:
            findings.warning(
                "P1",
                "business_not_in_raw",
                f"{where}: businesses[{key}]",
                "Geschäft ohne Rohdaten im Snapshot des Berichts",
            )
            continue
        if "officialTopics" in b and list(b["officialTopics"]) != raw_topics[bid]:
            lim.error(
                "P1",
                "official_topics_raw",
                f"businesses[{key}].officialTopics",
                "Sachbereiche weichen von den Rohdaten ab",
                expected=raw_topics[bid],
                actual=b["officialTopics"],
            )
        if current and "topicFields" in b:
            exp = cfg.fields_for(raw_topics[bid])
            if list(b["topicFields"]) != exp:
                lim.error(
                    "P2",
                    "topic_fields_business",
                    f"businesses[{key}].topicFields",
                    "Themenfelder weichen von config/topics.yaml ab",
                    expected=exp,
                    actual=b["topicFields"],
                )
    stats = rep.get("topicFieldStats")
    if stats is None or "topicFields" not in rep:
        lim.finish()
        return
    if current:
        fields_of = {bid: cfg.fields_for(keys) for bid, keys in raw_topics.items()}
        order = cfg.order
    else:
        # Andere Version der Zuordnung: Felder so, wie der Export sie den Geschäften gibt
        fields_of = {int(k): list(b.get("topicFields") or []) for k, b in businesses.items()}
        order = [x.get("id") for x in rep["topicFields"].get("fields") or []]
    exp = {s["id"]: s for s in expected_stats(votes, fields_of, order)}
    act = {s.get("id"): s for s in stats}
    for fid in order:
        e, a = exp[fid], act.get(fid)
        p = f"topicFieldStats[{fid}]"
        if a is None:
            lim.error("P2", "topic_field_stats", p, "Feld fehlt im Export")
            continue
        for name in ("businesses", "counted"):
            if e[name] != a.get(name):
                lim.error(
                    "P2",
                    "topic_field_stats",
                    f"{p}.{name}",
                    "Wert weicht ab",
                    expected=e[name],
                    actual=a.get(name),
                )
        eb = {x["businessId"]: x["counted"] for x in e["byBusiness"]}
        ab = {x.get("businessId"): x.get("counted") for x in a.get("byBusiness") or []}
        for bid in sorted(set(eb) | set(ab), key=lambda x: (x is None, x)):
            if eb.get(bid) != ab.get(bid):
                lim.error(
                    "P2",
                    "topic_field_stats",
                    f"{p}.byBusiness[{bid}]",
                    "Wert weicht ab" if bid in eb and bid in ab else "Geschäft zu viel oder fehlt",
                    expected=eb.get(bid),
                    actual=ab.get(bid),
                )
    lim.finish()
