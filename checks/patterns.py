"""Muster und Massstab unabhängig nachrechnen (Vision, Regeln ab 0.11.0).

Anteil der zwei genannten Muster in der Schlagzeile (headline.coverage) ab Regeln 0.12.0.

Grundlage sind docs/methode.md (Abschnitte «Muster» und «Massstab») und config/rules.yaml
(patterns, scale, display.group_order), nicht pipeline/export/patterns.py. Die Mehrheit jeder
Abstimmung kommt aus der eigenen Nachrechnung (recompute.py), Status, Art und Daten jeder
Session aus den Rohdaten.

Genau verglichen wird, was eine Aussage auf der Seite trägt: Anzahlen, Rang und Art der
Muster, Band und Einordnung (auf scale.digits Stellen, kaufmännisch aus dem exakten Bruch,
Grenzen eingeschlossen), Schlagzeile (mit Anzahl der zwei genannten Muster) und Geschäft.
Anteile auf 4 Stellen mit der Toleranz für Anteile aus config/checks.yaml.

Braucht eine Session das Band der Vorlegislatur und ist diese aufgenommen (first_legislature in
config/councils.yaml), müssen deren Sessionsberichte im Lauf sein, sonst ist das ein Fehler. Mehr
als die Berichte braucht es nicht: Ohne Rohdaten der Vorlegislatur kommen Mehrheiten und Anzahlen
aus ihren Berichten (facts_from_report).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from zoneinfo import ZoneInfo

from .config import Rules, first_legislature
from .findings import Findings
from .recompute import Basis, Vote, is_cross

ZURICH = ZoneInfo("Europe/Zurich")
SHARE_DIGITS = 4
# Felder, die diese Prüfung abdeckt (für compare.py: nicht als «unbekannt» melden)
FIELDS = ("patterns", "crossCampScale", "headline", "topBusiness")
FIELDS_BY_KIND = {"legislature": ("perSession",)}
FLOAT_EPS = 1e-9
LIMIT = 50


@dataclass(frozen=True)
class PatternRules:
    count: int
    close_within: Fraction
    min_sessions: int
    digits: int
    session_types: frozenset[str]
    only_earlier: bool
    position_while_provisional: bool
    order: tuple[str, ...]
    min_businesses: int


def pattern_rules(rules: Rules) -> PatternRules | None:
    """Regeln für Muster und Massstab, None bei älterem Regelstand ohne diese Abschnitte."""
    p, s = rules.raw.get("patterns"), rules.raw.get("scale")
    if p is None or s is None:
        return None
    return PatternRules(
        count=int(p["count"]),
        # Wie in rules.yaml geschrieben (0.03 = 3/100), nicht als Binärbruch
        close_within=Fraction(str(p["close_within"])),
        min_sessions=int(s["min_sessions"]),
        digits=int(s["digits"]),
        session_types=frozenset(str(t) for t in s.get("session_types") or []),
        only_earlier=bool(s["only_earlier"]),
        position_while_provisional=bool(s["position_while_provisional"]),
        order=tuple((rules.raw.get("display") or {}).get("group_order") or []),
        min_businesses=int(rules.raw["filter"].get("min_businesses", 0)),
    )


@dataclass
class ScopeFacts:
    """Was Muster und Massstab von einem Ausschnitt brauchen, nachgerechnet."""

    id: str
    status: str | None
    session_type: str | None
    start: str | None
    end: str | None
    below: bool
    # Gezählte Abstimmungen: (ID, Fraktionen in der Mehrheit, Geschäft)
    counted: list[tuple[str, frozenset[str], int | None]]
    cross: int
    # Alle Abstimmungen des Ausschnitts (auch nicht gezählte), für votes[].pattern
    vote_ids: set[str]
    legislature: int | None = None

    @property
    def n(self) -> int:
        return len(self.counted)

    def counts(self) -> Counter[frozenset[str]]:
        return Counter(m for _, m, _ in self.counted)


def facts_from_votes(
    scope_id: str,
    votes: list[Vote],
    basis: Basis,
    rules: Rules,
    *,
    status: str | None = None,
    session_type: str | None = None,
    start: str | None = None,
    end: str | None = None,
    legislature: int | None = None,
) -> ScopeFacts:
    """Mehrheit jeder gezählten Abstimmung aus der eigenen Nachrechnung. Gespaltene oder
    abwesende Fraktionen sind «nicht in der Mehrheit» (methode.md, Muster)."""
    counted = []
    cross = 0
    for v in votes:
        if v.filter_reason(rules.min_minority_share) is not None:
            continue
        winners = [g for g in basis.groups if v.in_majority(g) is True]
        counted.append((v.id, frozenset(winners), v.raw.business_id))
        cross += is_cross(winners, basis)
    return ScopeFacts(
        id=scope_id,
        status=status,
        session_type=session_type,
        start=start,
        end=end,
        below=len(counted) < rules.min_counted_votes,
        counted=counted,
        cross=cross,
        vote_ids={v.id for v in votes},
        legislature=legislature,
    )


def facts_from_report(rep: dict) -> ScopeFacts:
    """Dasselbe aus einem Sessionsbericht, für die Vorlegislatur ohne Rohdaten. Es gelten die
    Einordnung und die Mindestzahl des Berichts (seine Legislatur behält ihre Regeln)."""
    counted = [v for v in rep.get("votes") or [] if v.get("filtered") is False]
    return ScopeFacts(
        id=rep["id"],
        status=rep.get("status"),
        session_type=session_type_key(rep.get("sessionType")),
        start=rep.get("start"),
        end=rep.get("end"),
        below=len(counted) < int(rep["minVotes"]),
        counted=[
            (
                str(v["id"]),
                frozenset(g["group"] for g in v["groups"] if g.get("inMajority") is True),
                v.get("businessId"),
            )
            for v in counted
        ],
        cross=sum(v.get("coalitionType") == "cross_camp" for v in counted),
        vote_ids={str(v["id"]) for v in rep.get("votes") or []},
        legislature=rep.get("legislature"),
    )


def session_status(fetched_at: str | None, end: str) -> str:
    """final nur, wenn die Rohdaten nach dem letzten Sessionstag (Zürcher Datum) abgerufen
    wurden (methode.md, Massstab). Das heutige Datum spielt keine Rolle."""
    if not fetched_at:
        return "provisional"
    fetched = datetime.fromisoformat(fetched_at)
    day = fetched.astimezone(ZURICH).date() if fetched.tzinfo else fetched.date()
    return "final" if day > _day(end) else "provisional"


def session_type_key(value: object) -> str | None:
    """Sessionsart aus den Stammdaten: Objekt mit key (oder name) oder einfacher Wert."""
    if isinstance(value, dict):
        value = value.get("key") or value.get("name")
    return None if value is None else str(value)


def _day(value: str | None) -> date:
    return date.fromisoformat(str(value)[:10])


def round_half_up(x: Fraction, digits: int) -> Fraction:
    """Kaufmännisch auf digits Stellen, exakt (0,5 aufwärts). Anteile sind nie negativ."""
    scale = 10**digits
    return Fraction(math.floor(x * scale + Fraction(1, 2)), scale)


def _placer(order: tuple[str, ...]) -> Callable[[str], tuple[int, str]]:
    pos = {g: i for i, g in enumerate(order)}

    def place(group: str) -> tuple[int, str]:
        # Fraktionen ausserhalb der festen Folge hinten, unter sich nach Kürzel
        return (pos[group], "") if group in pos else (len(order), group)

    return place


def in_display_order(groups, order: tuple[str, ...]) -> list[str]:
    return sorted(groups, key=_placer(order))


def rank_patterns(counts: Counter, order: tuple[str, ...], k: int) -> list[frozenset[str]]:
    """Die k häufigsten Mehrheitsmengen. Gleichstand: sortierte Positionen der Fraktionen in
    der festen Folge vergleichen (methode.md, Muster)."""
    place = _placer(order)
    ranked = sorted(counts, key=lambda m: (-counts[m], sorted(place(g) for g in m)))
    return ranked[:k]


def _share(n: int, of: int, below: bool) -> Fraction | None:
    if below or of == 0:
        return None
    return round_half_up(Fraction(n, of), SHARE_DIGITS)


def eligible(
    pool: list[ScopeFacts], current: ScopeFacts, pr: PatternRules, span: bool
) -> list[ScopeFacts]:
    """Sessionen fürs Band: abgeschlossen, über der Mindestzahl, nicht die eigene, erlaubte
    Art und (only_earlier) vor Beginn der betrachteten Session zu Ende."""
    out = []
    for s in pool:
        if s.id == current.id or s.status != "final" or s.below or s.n == 0:
            continue
        if pr.session_types and str(s.session_type) not in pr.session_types:
            continue
        if not span and pr.only_earlier and not _day(s.end) < _day(current.start):
            continue
        out.append(s)
    return sorted(out, key=lambda s: (_day(s.start), s.id))


def band(
    value: Fraction | None,
    sessions: list[ScopeFacts],
    basis: str,
    pick: Callable[[ScopeFacts], Fraction],
    pr: PatternRules,
    with_position: bool,
) -> dict:
    xs = sorted(pick(s) for s in sessions)
    n = len(xs)
    median = xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
    shown, lo, hi = (round_half_up(x, pr.digits) for x in (value, xs[0], xs[-1]))
    position = None
    if with_position:
        position = "above" if shown > hi else "below" if shown < lo else "within"
    return {
        "value": shown,
        "min": lo,
        "max": hi,
        "median": round_half_up(median, pr.digits),
        "sessions": [s.id for s in sessions],
        "basis": basis,
        "position": position,
    }


@dataclass
class PatternBasis:
    """Muster einer Legislatur (oder eines Einzellaufs) und ihre Sessionen."""

    id: str
    patterns: list[frozenset[str]]
    types: dict[frozenset[str], str]
    groups: list[str]
    sessions: list[ScopeFacts]


def pattern_basis(
    basis_id: str,
    basis: Basis,
    votes: list[Vote],
    sessions: list[ScopeFacts],
    rules: Rules,
    pr: PatternRules,
) -> PatternBasis:
    """Muster aus allen Abstimmungen der Achsengrundlage (Legislatur oder Einzellauf)."""
    facts = facts_from_votes(basis_id, votes, basis, rules)
    patterns = rank_patterns(facts.counts(), pr.order, pr.count)
    types = {p: "cross_camp" if is_cross(sorted(p), basis) else "one_camp" for p in patterns}
    return PatternBasis(basis_id, patterns, types, list(basis.groups), sessions)


def pattern_values(s: ScopeFacts, patterns: list[frozenset[str]]) -> dict:
    counts = s.counts()
    per = [counts.get(p, 0) for p in patterns]
    return {"patterns": per, "coverage": sum(per), "cross": s.cross}


def _frac(n: int, of: int) -> Fraction | None:
    return Fraction(n, of) if of else None


def expected_headline(counts: list[int], counted: int, below: bool, pr: PatternRules):
    ranked = sorted((i for i, n in enumerate(counts) if n > 0), key=lambda i: (-counts[i], i))
    if not counted or not ranked:
        return None
    first = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    close = None
    if second is not None and not below:
        close = Fraction(counts[first] - counts[second]) <= pr.close_within * counted
    tie = second is not None and counts[first] == counts[second]
    # Alle weiteren Muster gleichauf mit dem ersten, nach Rang (z. B. 9/9/9)
    tied = [i for i in ranked[1:] if counts[i] == counts[first]]
    return {"first": first, "second": second, "close": close, "tie": tie, "tiedWith": tied}


def expected_headline_coverage(
    headline: dict | None, counts: list[int], counted: int, below: bool
) -> dict | None:
    """Anteil der zwei genannten Muster (methode.md, Muster, Schlagzeile; Regeln ab 0.12.0).

    count: gezählte Abstimmungen mit Muster first oder second (nicht die Muster in tiedWith),
    share: count / gezählt auf 4 Stellen kaufmännisch, unter der Mindestzahl null. Ohne second
    (oder ohne Schlagzeile) gibt es keinen Anteil: null.
    """
    if headline is None or headline.get("second") is None:
        return None
    n = counts[headline["first"]] + counts[headline["second"]]
    return {"count": n, "share": _share(n, counted, below)}


def expected_top_business(facts: ScopeFacts) -> dict | None:
    counts = Counter(b for _, _, b in facts.counted if b is not None)
    if not counts:
        return None
    best = max(counts.values())
    tied = sorted(b for b, n in counts.items() if n == best)
    return {"businessId": tied[0], "counted": best, "tiedWith": tied[1:]}


def expected_per_business(
    facts: ScopeFacts, index: dict[str, int | None], k: int, pr: PatternRules
) -> dict:
    per: dict[int, list[int | None]] = {}
    without = 0
    for vid, _, business in facts.counted:
        if business is None:
            without += 1
        else:
            per.setdefault(business, []).append(index[vid])
    n = len(per)
    enough = n >= pr.min_businesses and not facts.below and n > 0

    def mean(hit: Callable[[int | None], bool]) -> Fraction | None:
        if not enough:
            return None
        total = sum(
            (Fraction(sum(1 for p in ps if hit(p)), len(ps)) for ps in per.values()), Fraction(0)
        )
        return round_half_up(total / n, SHARE_DIGITS)

    return {
        "businesses": n,
        "votesWithoutBusiness": without,
        "patterns": [mean(lambda p, i=i: p == i) for i in range(k)],
        "coverage": mean(lambda p: p is not None),
    }


class _Cmp:
    def __init__(self, findings: Findings, where: str, share_tol: float) -> None:
        self.f = findings
        self.where = where
        self.share_tol = share_tol
        self.count = 0

    def error(self, code: str, path: str, message: str, exp: object, act: object) -> None:
        self.count += 1
        if self.count <= LIMIT:
            self.f.error(
                "P2", code, f"{self.where}: {path}", message, expected=_plain(exp), actual=act
            )

    def same(self, code: str, path: str, exp: object, act: object) -> None:
        if _plain(exp) != act:
            self.error(code, path, "Wert weicht ab", exp, act)

    def number(self, code: str, path: str, exp: Fraction | None, act: object, tol: float):
        if exp is None or act is None:
            if exp is not None or act is not None:
                self.error(code, path, "Anteil fehlt oder ist zu viel", exp, act)
            return
        if isinstance(act, bool) or not isinstance(act, int | float):
            self.error(code, path, "Kein Zahlenwert", exp, act)
            return
        if abs(float(exp) - float(act)) > tol:
            self.error(code, path, "Wert weicht ab", exp, act)

    def extra(self, path: str, act: object, known) -> None:
        """Feld im Export, das diese Prüfung nicht kennt: sichtbar machen (Warnung, sperrt
        nicht), damit kein neues Feld ungeprüft auf die Seite kommt."""
        if not isinstance(act, dict):
            return
        for key in sorted(set(act) - set(known)):
            self.f.warning(
                "P2",
                "pattern_field_unchecked",
                f"{self.where}: {path}.{key}",
                "Feld nicht nachgerechnet (checks/patterns.py nachziehen)",
            )

    def finish(self) -> None:
        if self.count > LIMIT:
            self.f.error(
                "P2",
                "patterns_more",
                self.where,
                f"Weitere {self.count - LIMIT} Abweichungen bei Muster und Massstab",
            )


def _plain(value: object) -> object:
    """Brüche für den Prüfbericht als Zahl, gerundete Werte ohne Binärrest."""
    if isinstance(value, Fraction):
        return float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


class PatternChecker:
    """Muster, Abdeckung, Massstab, Schlagzeile und Geschäft eines Exports nachrechnen."""

    def __init__(self, findings: Findings, share_tol: float) -> None:
        self.f = findings
        self.share_tol = share_tol
        # Sessionen aller geprüften Berichte (für das Band der Vorlegislatur)
        self.known: dict[str, ScopeFacts] = {}
        # Alle Berichte des Laufs, für die Vorlegislatur ohne Rohdaten
        self.reports: dict[str, dict] = {}

    def remember(self, facts: ScopeFacts) -> None:
        self.known.setdefault(facts.id, facts)

    def has_fields(self, rep: dict, strict: bool) -> bool:
        kind = rep.get("kind", "session")
        missing = [k for k in FIELDS + FIELDS_BY_KIND.get(kind, ()) if k not in rep]
        votes = rep.get("votes") or []
        if votes and any("pattern" not in v for v in votes):
            missing.append("votes[].pattern")
        for key in missing:
            if strict:
                self.f.error(
                    "P2",
                    "missing_field",
                    f"{rep['id']}: {key}",
                    "Feld fehlt im Export, obwohl er mit dem aktuellen Regelstand gerechnet ist",
                )
            else:
                self.f.info(
                    "P2",
                    "not_in_export",
                    f"{rep['id']}: {key}",
                    "Feld fehlt im Export (älterer Regelstand?), nicht verglichen",
                )
        return not missing

    def check(
        self,
        rep: dict,
        facts: ScopeFacts,
        basis: PatternBasis,
        pr: PatternRules,
        with_scale: bool,
    ) -> None:
        """with_scale: Bericht aus einem Legislaturlauf (Session oder Legislatur). Themen und
        Einzelläufe haben kein Band."""
        c = _Cmp(self.f, rep["id"], self.share_tol)
        kind = rep.get("kind", "session")
        span = kind == "legislature"
        patterns = basis.patterns
        k = len(patterns)
        counts = facts.counts()
        per = [counts.get(p, 0) for p in patterns]
        covered = sum(per)
        n = facts.n
        below = facts.below
        act = rep.get("patterns") or {}
        c.extra("patterns", act, ("basis", "items", "other", "coverage", "perBusinessEqual"))
        c.extra("patterns.other", act.get("other"), ("count", "combinations", "maxCount"))
        c.extra("patterns.coverage", act.get("coverage"), ("count", "share", "scale"))
        c.extra(
            "patterns.perBusinessEqual",
            act.get("perBusinessEqual"),
            ("businesses", "votesWithoutBusiness", "patterns", "coverage"),
        )

        c.same("patterns", "patterns.basis", basis.id, act.get("basis"))
        items = act.get("items") or []
        if len(items) != k:
            c.error("patterns", "patterns.items", "Anzahl Muster weicht ab", k, len(items))
        rest = {m: x for m, x in counts.items() if m not in set(patterns)}
        other = act.get("other") or {}
        c.same("patterns", "patterns.other.count", sum(rest.values()), other.get("count"))
        c.same("patterns", "patterns.other.combinations", len(rest), other.get("combinations"))
        c.same(
            "patterns",
            "patterns.other.maxCount",
            max(rest.values(), default=0),
            other.get("maxCount"),
        )
        cov = act.get("coverage") or {}
        c.same("patterns", "patterns.coverage.count", covered, cov.get("count"))
        c.number(
            "patterns",
            "patterns.coverage.share",
            _share(covered, n, below),
            cov.get("share"),
            self.share_tol,
        )

        # Band: Sessionen dieser Legislatur, sonst die Vorlegislatur, sonst keins
        chosen: tuple[list[ScopeFacts], str] | None = None
        unverified = False
        if with_scale and not below and n:
            mine = eligible(basis.sessions, facts, pr, span)
            if len(mine) >= pr.min_sessions:
                chosen = (mine, "legislature")
            elif not span:
                chosen, unverified = self._previous(rep, facts, pr)
        position = not span and (facts.status == "final" or pr.position_while_provisional)

        def scale(path: str, value: Fraction | None, pick, actual) -> None:
            if unverified:
                return
            exp = None
            if chosen is not None and value is not None:
                exp = band(value, chosen[0], chosen[1], pick, pr, position)
            self._compare_band(c, path, exp, actual)

        for i, p in enumerate(patterns):
            path = f"patterns.items[{i}]"
            item = items[i] if i < len(items) else {}
            c.extra(path, item, ("index", "majority", "others", "type", "count", "share", "scale"))
            c.same("patterns", f"{path}.index", i, item.get("index"))
            c.same(
                "patterns", f"{path}.majority", in_display_order(p, pr.order), item.get("majority")
            )
            others = [g for g in basis.groups if g not in p]
            c.same(
                "patterns", f"{path}.others", in_display_order(others, pr.order), item.get("others")
            )
            c.same("patterns", f"{path}.type", basis.types.get(p), item.get("type"))
            c.same("patterns", f"{path}.count", per[i], item.get("count"))
            c.number(
                "patterns",
                f"{path}.share",
                _share(per[i], n, below),
                item.get("share"),
                self.share_tol,
            )
            scale(
                f"{path}.scale",
                _frac(per[i], n),
                lambda s, p=p: Fraction(s.counts().get(p, 0), s.n),
                item.get("scale"),
            )
        scale(
            "patterns.coverage.scale",
            _frac(covered, n),
            lambda s: Fraction(pattern_values(s, patterns)["coverage"], s.n),
            cov.get("scale"),
        )
        scale(
            "crossCampScale",
            _frac(facts.cross, n),
            lambda s: Fraction(s.cross, s.n),
            rep.get("crossCampScale"),
        )

        headline = expected_headline(per, n, below, pr)
        self._compare_dict(c, "headline", headline, rep.get("headline"), known=("coverage",))
        self._headline_coverage(c, rep, headline, per, n, below)
        self._compare_dict(
            c, "top_business", expected_top_business(facts), rep.get("topBusiness"), "topBusiness"
        )

        index = {vid: patterns.index(m) if m in patterns else None for vid, m, _ in facts.counted}
        for vote in rep.get("votes") or []:
            vid = str(vote.get("id"))
            if vid in facts.vote_ids:
                exp = index.get(vid)
                if vote.get("pattern") != exp:
                    c.error(
                        "vote_pattern",
                        f"votes[{vid}].pattern",
                        "Muster der Abstimmung weicht ab",
                        exp,
                        vote.get("pattern"),
                    )

        pbe = expected_per_business(facts, index, k, pr)
        act_pbe = act.get("perBusinessEqual") or {}
        for name in ("businesses", "votesWithoutBusiness"):
            c.same(
                "pattern_per_business",
                f"patterns.perBusinessEqual.{name}",
                pbe[name],
                act_pbe.get(name),
            )
        act_list = act_pbe.get("patterns") or []
        for i, exp in enumerate(pbe["patterns"]):
            c.number(
                "pattern_per_business",
                f"patterns.perBusinessEqual.patterns[{i}]",
                exp,
                act_list[i] if i < len(act_list) else None,
                self.share_tol,
            )
        if len(act_list) > k:
            c.error(
                "pattern_per_business",
                "patterns.perBusinessEqual.patterns",
                "Mehr Einträge als Muster",
                k,
                len(act_list),
            )
        c.number(
            "pattern_per_business",
            "patterns.perBusinessEqual.coverage",
            pbe["coverage"],
            act_pbe.get("coverage"),
            self.share_tol,
        )

        if span:
            self._per_session(c, basis, patterns, rep.get("perSession"))
        c.finish()

    def _previous(
        self, rep: dict, facts: ScopeFacts, pr: PatternRules
    ) -> tuple[tuple[list[ScopeFacts], str] | None, bool]:
        """Band der Vorlegislatur aus deren mitgeprüften Sessionsberichten.

        Gibt (Sessionen und Basis oder None, nicht nachprüfbar) zurück. Nötig sind nur die
        Sessionsberichte der Vorlegislatur desselben Rats (methode.md «Fehlende Vorlegislatur»):
        kein einziger da, oder einer fehlt, den ihr Legislaturbericht nennt (falls er da ist),
        ist ein Fehler. Vor der ersten aufgenommenen Legislatur gibt es kein Band.
        """
        leg = rep.get("legislature")
        if leg is None or leg - 1 < first_legislature(rep["council"]):
            return None, False
        slug = str(rep["id"]).split("-", 1)[0]
        prev = self._previous_facts(slug, leg - 1)
        listed = (self.reports.get(f"{slug}-leg{leg - 1}") or {}).get("sessions") or []
        actual = ((rep.get("patterns") or {}).get("coverage") or {}).get("scale")
        named = actual.get("sessions") or [] if isinstance(actual, dict) else []
        if isinstance(actual, dict) and actual.get("basis") != "previous_legislature":
            named = []
        missing = sorted({*listed, *named} - set(prev))
        if not prev or missing:
            self.f.error(
                "P2",
                "pattern_scale_unverified",
                f"{rep['id']}: Band der Vorlegislatur",
                f"Sessionsberichte der Legislatur {leg - 1} fehlen, Band nicht nachrechenbar",
                expected=missing or f"{slug}-<sessionId>.json der Legislatur {leg - 1}",
                actual=sorted(prev) or "keiner im Lauf",
            )
            return None, True
        mine = eligible(list(prev.values()), facts, pr, span=False)
        if len(mine) < pr.min_sessions:
            return None, False  # Berichte da, aber zu wenige taugen: kein Band, kein Fehler
        if actual is None:
            self.f.error(
                "P2",
                "pattern_scale_previous_missing",
                f"{rep['id']}: Band der Vorlegislatur",
                "Band aus der Vorlegislatur fehlt im Export",
                expected=[s.id for s in mine],
                actual=None,
            )
        return (mine, "previous_legislature"), False

    def _previous_facts(self, slug: str, leg: int) -> dict[str, ScopeFacts]:
        """Sessionen eines Rats und einer Legislatur: aus den Rohdaten nachgerechnet, sonst aus
        dem Sessionsbericht."""
        out = {
            rid: facts_from_report(r)
            for rid, r in self.reports.items()
            if r.get("kind", "session") == "session"
            and r.get("legislature") == leg
            and rid.split("-", 1)[0] == slug
            and rid not in self.known
        }
        out |= {
            s.id: s
            for s in self.known.values()
            if s.legislature == leg
            and s.id.split("-", 1)[0] == slug
            # Massgeblich ist der Bericht im Ordner, nicht nur sein Snapshot
            and (not self.reports or s.id in self.reports)
        }
        return out

    def _compare_band(self, c: _Cmp, path: str, exp: dict | None, act: object) -> None:
        if exp is None or act is None:
            if exp is not None or act is not None:
                c.error("pattern_scale", path, "Band fehlt oder ist zu viel", exp, act)
            return
        if not isinstance(act, dict):
            c.error("pattern_scale", path, "Band hat keine Felder", exp, act)
            return
        for name in ("value", "min", "max", "median"):
            c.number("pattern_scale", f"{path}.{name}", exp[name], act.get(name), FLOAT_EPS)
        for name in ("sessions", "basis", "position"):
            c.same("pattern_scale", f"{path}.{name}", exp[name], act.get(name))
        c.extra(path, act, exp)

    def _compare_dict(
        self,
        c: _Cmp,
        code: str,
        exp: dict | None,
        act: object,
        name: str | None = None,
        known: tuple[str, ...] = (),
    ) -> None:
        """known: Felder, die eine eigene Prüfung vergleicht (nicht als ungeprüft melden)."""
        path = name or code
        if exp is None or act is None:
            if exp is not None or act is not None:
                c.error(code, path, "Angabe fehlt oder ist zu viel", exp, act)
            return
        if not isinstance(act, dict):
            c.error(code, path, "Angabe hat keine Felder", exp, act)
            return
        for key, value in exp.items():
            c.same(code, f"{path}.{key}", value, act.get(key))
        c.extra(path, act, (*exp, *known))

    def _headline_coverage(
        self,
        c: _Cmp,
        rep: dict,
        headline: dict | None,
        per: list[int],
        n: int,
        below: bool,
    ) -> None:
        """headline.coverage gegen die eigene Zählung aus den Rohdaten. Fehlt das Feld, meldet
        das check_headline_coverage (P4, auch ohne Rohdaten); fehlt die Schlagzeile selbst,
        der Vergleich der Schlagzeile."""
        act_head = rep.get("headline")
        if not isinstance(act_head, dict) or "coverage" not in act_head:
            return
        exp = expected_headline_coverage(headline, per, n, below)
        act = act_head["coverage"]
        code, path = "headline_coverage", "headline.coverage"
        if exp is None or act is None:
            if exp is not None or act is not None:
                c.error(code, path, "Anteil der zwei Muster fehlt oder ist zu viel", exp, act)
            return
        if not isinstance(act, dict):
            c.error(code, path, "Angabe hat keine Felder", exp, act)
            return
        c.same(code, f"{path}.count", exp["count"], act.get("count"))
        c.number(code, f"{path}.share", exp["share"], act.get("share"), self.share_tol)
        c.extra(path, act, exp)

    def _per_session(
        self, c: _Cmp, basis: PatternBasis, patterns: list[frozenset[str]], act: object
    ) -> None:
        sessions = sorted(basis.sessions, key=lambda s: (_day(s.start), s.id))
        act = act if isinstance(act, list) else []
        c.same(
            "per_session",
            "perSession[].sessionId",
            [s.id for s in sessions],
            [a.get("sessionId") for a in act if isinstance(a, dict)],
        )
        by_id = {a.get("sessionId"): a for a in act if isinstance(a, dict)}
        for s in sessions:
            a = by_id.get(s.id)
            if a is None:
                continue
            p = f"perSession[{s.id}]"
            v = pattern_values(s, patterns)
            c.same("per_session", f"{p}.status", s.status, a.get("status"))
            c.same("per_session", f"{p}.counted", s.n, a.get("counted"))
            c.same("per_session", f"{p}.belowMinimum", s.below, a.get("belowMinimum"))
            pairs = [
                ("crossCamp", v["cross"], a.get("crossCamp")),
                ("coverage", v["coverage"], a.get("coverage")),
            ]
            act_p = a.get("patterns") or []
            if len(act_p) != len(patterns):
                c.error(
                    "per_session",
                    f"{p}.patterns",
                    "Anzahl Muster weicht ab",
                    len(patterns),
                    len(act_p),
                )
            pairs += [
                (f"patterns[{i}]", x, act_p[i] if i < len(act_p) else None)
                for i, x in enumerate(v["patterns"])
            ]
            for name, count, item in pairs:
                item = item if isinstance(item, dict) else {}
                c.same("per_session", f"{p}.{name}.count", count, item.get("count"))
                c.number(
                    "per_session",
                    f"{p}.{name}.share",
                    _share(count, s.n, s.below),
                    item.get("share"),
                    self.share_tol,
                )


def check_headline_export(rep: dict, pr: PatternRules, findings: Findings) -> None:
    """P4 ohne Rohdaten: headline gegen die Anzahlen der Muster im Export. Ein Muster mit Anzahl
    0 steht nie in der Schlagzeile, ohne eines über 0 ist sie null (methode.md, Muster)."""
    items = (rep.get("patterns") or {}).get("items")
    counted = (rep.get("totals") or {}).get("counted")
    if "headline" not in rep or not isinstance(items, list) or not isinstance(counted, int):
        return
    counts = [i.get("count") if isinstance(i, dict) else None for i in items]
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in counts):
        return  # meldet das Schema
    exp = expected_headline(counts, counted, bool(rep.get("belowMinimum")), pr)
    act = rep["headline"]
    if isinstance(act, dict) and exp is not None:
        # coverage hat eine eigene Prüfung, unbekannte Felder meldet das Schema
        act = {k: act.get(k) for k in exp}
    if exp != act:
        findings.error("P4", "headline", f"{rep.get('id', '?')}: headline",
                       "Schlagzeile passt nicht zu den Anzahlen der Muster",
                       expected=exp, actual=act)  # fmt: skip


def check_headline_coverage(rep: dict, strict: bool, findings: Findings, share_tol: float) -> None:
    """P4 ohne Rohdaten: headline.coverage (Regeln ab 0.12.0) gegen die Muster im Export.

    methode.md (Muster, Schlagzeile): count = patterns.items[first].count +
    patterns.items[second].count, share = count / totals.counted auf 4 Stellen kaufmännisch,
    null unter der Mindestzahl (belowMinimum); ohne second ist coverage null. Ob die Anzahlen
    der Muster selbst stimmen, rechnet P2 aus den Rohdaten nach. strict: Export mit dem
    Regelstand von config/rules.yaml; fehlt das Feld, ist das dann ein Fehler, sonst ein
    Hinweis (vor 0.12.0 gab es das Feld nicht).
    """
    rid = rep.get("id", "?")
    head = rep.get("headline")
    if not isinstance(head, dict):
        return
    where = f"{rid}: headline.coverage"
    exp = _coverage_from_export(rep, head)
    if "coverage" not in head:
        if strict:
            findings.error(
                "P4",
                "missing_field",
                where,
                "Feld fehlt im Export, obwohl er mit dem aktuellen Regelstand gerechnet ist",
                expected=None if exp is _UNKNOWN else _plain(exp),
                actual=None,
            )
        else:
            findings.info(
                "P4",
                "not_in_export",
                where,
                "Feld fehlt im Export (Regelstand vor 0.12.0?), nicht geprüft",
            )
        return
    if exp is _UNKNOWN:
        return  # Muster oder Schlagzeile ohne lesbare Anzahlen: meldet das Schema
    act = head["coverage"]

    def err(path: str, message: str, e: object, a: object) -> None:
        findings.error(
            "P4", "headline_coverage_sum", f"{rid}: {path}", message, expected=_plain(e), actual=a
        )

    if exp is None or act is None:
        if exp is not None or act is not None:
            err("headline.coverage", "Anteil der zwei Muster fehlt oder ist zu viel", exp, act)
        return
    if not isinstance(act, dict):
        err("headline.coverage", "Angabe hat keine Felder", exp, act)
        return
    if act.get("count") != exp["count"] or isinstance(act.get("count"), bool):
        err(
            "headline.coverage.count",
            "Nicht die Summe der Anzahlen von first und second",
            exp["count"],
            act.get("count"),
        )
    share = act.get("share")
    if exp["share"] is None or share is None:
        if exp["share"] is not None or share is not None:
            err("headline.coverage.share", "Anteil fehlt oder ist zu viel", exp["share"], share)
    elif isinstance(share, bool) or not isinstance(share, int | float):
        err("headline.coverage.share", "Kein Zahlenwert", exp["share"], share)
    elif abs(float(exp["share"]) - float(share)) > share_tol:
        err("headline.coverage.share", "Nicht Anzahl durch gezählte", exp["share"], share)


_UNKNOWN = object()


def _coverage_from_export(rep: dict, head: dict) -> object:
    """Erwartetes headline.coverage aus Mustern und Summen des Exports, _UNKNOWN wenn die
    Angaben dafür fehlen."""
    if head.get("second") is None:
        return None
    items = (rep.get("patterns") or {}).get("items")
    counted = (rep.get("totals") or {}).get("counted")
    if not isinstance(items, list) or not isinstance(counted, int):
        return _UNKNOWN
    by_index = {i.get("index"): i.get("count") for i in items if isinstance(i, dict)}
    pair = [by_index.get(head.get("first")), by_index.get(head.get("second"))]
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in pair):
        return _UNKNOWN
    n = pair[0] + pair[1]
    return {"count": n, "share": _share(n, counted, bool(rep.get("belowMinimum")))}
