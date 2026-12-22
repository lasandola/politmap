"""Tests der Auswertungslogik mit konstruierten Sessionen, deren Ergebnis bekannt ist."""

import json

import numpy as np
import polars as pl
import pytest

from pipeline.config import load_rules
from pipeline.metrics import axis
from pipeline.metrics.coalitions import analyze, is_cross_camp
from pipeline.metrics.groups import group_positions
from pipeline.metrics.outcome import vote_outcomes, vote_type

RULES = load_rules()
# Sitze wie in der Wintersession 2026 (aus den Daten), plus eine fraktionslose Person.
SEATS = {"G": 23, "S": 41, "GL": 11, "M-E": 31, "RL": 27, "V": 66}


def _ballots(vote_id, group_decisions, no_group_decision="no"):
    """group_decisions: {Fraktion: 'yes'|'no'|'abstain'} -> alle Mitglieder gleich."""
    rows, member = [], 0
    for g, seats in SEATS.items():
        for _ in range(seats):
            member += 1
            d = group_decisions[g]
            rows.append(
                {
                    "vote_id": vote_id,
                    "member_id": member,
                    "group_code": g,
                    "in_group": True,
                    "decision": d,
                    "token": {"yes": "+", "no": "-", "abstain": "="}[d],
                }
            )
    member += 1
    rows.append(
        {
            "vote_id": vote_id,
            "member_id": member,
            "group_code": "FRAKTIONSLOS",
            "in_group": False,
            "decision": no_group_decision,
            "token": {"yes": "+", "no": "-", "abstain": "="}[no_group_decision],
        }
    )
    return rows


def _vote(vote_id, ballots, subject="Art. 1"):
    counts = {"+": 0, "-": 0, "=": 0}
    for b in ballots:
        counts[b["token"]] += 1
    return {
        "vote_id": vote_id,
        "council": "NR",
        "subject": subject,
        "meaning_yes": None,
        "meaning_no": None,
        "result": json.dumps(counts),
    }


# Links-rechts-Muster: G, S links, GL und M-E in der Mitte, RL und V rechts.
PATTERNS = [
    {"G": "yes", "S": "yes", "GL": "yes", "M-E": "yes", "RL": "no", "V": "no"},  # links+Mitte
    {"G": "no", "S": "no", "GL": "no", "M-E": "yes", "RL": "yes", "V": "yes"},  # Mitte+rechts
    {"G": "yes", "S": "yes", "GL": "no", "M-E": "no", "RL": "no", "V": "no"},  # links allein
    {"G": "no", "S": "no", "GL": "yes", "M-E": "yes", "RL": "yes", "V": "yes"},  # Mitte+rechts
    {"G": "yes", "S": "yes", "GL": "yes", "M-E": "no", "RL": "no", "V": "no"},
    {"G": "no", "S": "no", "GL": "no", "M-E": "no", "RL": "yes", "V": "yes"},
    {"G": "yes", "S": "yes", "GL": "yes", "M-E": "yes", "RL": "yes", "V": "no"},  # alle ausser V
]


@pytest.fixture
def session():
    ballots, votes = [], []
    for i, pattern in enumerate(PATTERNS, start=1):
        b = _ballots(i, pattern)
        ballots += b
        votes.append(_vote(i, b))
    return pl.DataFrame(votes), pl.DataFrame(ballots)


def test_position_uses_plurality_with_abstentions():
    rows = [
        {"vote_id": 1, "group_code": "A", "in_group": True, "decision": d}
        for d in ["abstain"] * 5 + ["yes"] * 3 + ["no"] * 2
    ]
    pos = group_positions(pl.DataFrame(rows), 0.5)
    assert pos["position"][0] == "abstain"


def test_position_below_threshold_is_split():
    rows = [
        {"vote_id": 1, "group_code": "A", "in_group": True, "decision": d}
        for d in ["yes"] * 4 + ["no"] * 3 + ["abstain"] * 3
    ]
    assert group_positions(pl.DataFrame(rows), 0.5)["position"][0] == "split"
    assert group_positions(pl.DataFrame(rows), 0.4)["position"][0] == "yes"


def test_no_group_never_in_group_positions(session):
    _, ballots = session
    pos = group_positions(ballots, 0.5)
    assert "FRAKTIONSLOS" not in set(pos["group_code"])


def test_qualified_majority():
    votes = pl.DataFrame(
        [
            {
                "vote_id": 1,
                "council": "NR",
                "subject": "Unterstellung unter die Ausgabenbremse",
                "meaning_yes": None,
                "meaning_no": None,
                "result": json.dumps({"+": 100, "-": 90}),
            },
            {
                "vote_id": 2,
                "council": "NR",
                "subject": "Art. 1",
                "meaning_yes": None,
                "meaning_no": None,
                "result": json.dumps({"+": 100, "-": 90}),
            },
            {
                "vote_id": 3,
                "council": "NR",
                "subject": "Art. 2",
                "meaning_yes": None,
                "meaning_no": None,
                "result": json.dumps({"+": 95, "-": 95}),
            },
        ]
    )
    out = {r["vote_id"]: r for r in vote_outcomes(votes, RULES).iter_rows(named=True)}
    assert out[1]["qualified"] and out[1]["outcome"] == "rejected"
    assert out[1]["winning_side"] == "no"
    assert out[2]["outcome"] == "accepted"
    assert out[3]["outcome"] == "undetermined" and not out[3]["contested"]


@pytest.mark.parametrize(
    ("subject", "meaning", "qualified"),
    [
        ("Art. 4 - Abstimmung über die Ausgabenbremse", None, True),
        ("Ausgabenbremse", None, True),
        ("Dringlichkeitsklausel", None, True),
        ("Art. 1", "Antrag Minderheit (dringliche Massnahmen)", False),
        ("Dringliche Interpellation", None, False),
        ("Art. 2", "Ausgabenbremse beachten", False),
        ("Art. 4 - Vote sur le frein aux dépenses", None, True),
        ("Clausola d'urgenza", None, True),
        # Ab Regeln 0.19.0 (Entscheid 22.12.2026, «eng ergänzen»): amtliche Gegenstände der
        # Legislatur 52, die vorher nicht erkannt wurden (SR 10530, NR 35112, NR 35254,
        # NR 35265, NR 35302).
        ("Abstimmung über die Dringlichkeit (Art. 4)", None, True),
        ("Art. 4, al. 3bis - Vote sur le frein au dépenses", None, True),
        ("Art. 1 - Vote selon la règle sur le frein aux dépenes", None, True),
        ("Vote sur le frain aux dépenses", None, True),
        ("Art. 4 al. 3bis - Vote sur le fein aux dépenses", None, True),
        # Fehlgriffe, die nicht erkannt werden dürfen (NR 33667, SR 9963).
        (
            "Entwurf 2 Bundegesetz über die Stromversorgung (Dringliche Überbrückungshilfen "
            "für Eisen-, Stahl-, und Leichtmetallgiessereien von strategischer Bedeutung) "
            "Gesamtabstimmung",
            None,
            False,
        ),
        (
            "Ziff. römisch II Abs. 1 (Eventualbereinigung unter Vorbehalt des Beschlusses über "
            "Dringlichkeit nach Abschluss der Differenzbereinigung)",
            None,
            False,
        ),
    ],
)
def test_qualified_detection(subject, meaning, qualified):
    votes = pl.DataFrame(
        [
            {
                "vote_id": 1,
                "council": "NR",
                "subject": subject,
                "meaning_yes": meaning,
                "meaning_no": None,
                "result": json.dumps({"+": 100, "-": 90}),
            }
        ]
    )
    row = vote_outcomes(votes, RULES).row(0, named=True)
    assert row["qualified"] is qualified
    assert row["outcome"] == ("rejected" if qualified else "accepted")


def test_vote_types():
    assert vote_type("Schlussabstimmung", "BRG", RULES) == "final"
    assert vote_type("Gesamtabstimmung", "BRG", RULES) == "overall"
    assert vote_type("Ordnungsantrag Muster", "BRG", RULES) == "procedural"
    assert vote_type("Eintreten", "BRG", RULES) == "entry"
    assert vote_type("Rückweisungsantrag (gilt auch für Vorlage 2)", "BRG", RULES) == "entry"
    assert vote_type("Art. 3 Abs. 2", "BRG", RULES) == "detail"
    # Der deutsche Gegenstand kann französisch oder italienisch sein (Abstimmung 39015).
    assert vote_type("Vote sur l'ensemble", "BRG", RULES) == "overall"
    assert vote_type("Vote sur l’ensemble", "BRG", RULES) == "overall"
    assert vote_type("Votazione sul complesso", "BRG", RULES) == "overall"
    assert vote_type("Vote final", "BRG", RULES) == "final"
    assert vote_type("Entrée en matière", "BRG", RULES) == "entry"
    assert vote_type("Art. 3 al. 2", "BRG", RULES) == "detail"


@pytest.mark.parametrize(
    "subject",
    [
        # Formen des Ständerats (Regeln 0.17.0)
        "Abstimmung über das Eintreten",
        "Abstimmung über Eintreten",
        "Abstimmung zum Eintreten",
        "Abstimmung über das Eintreten (Entwurf 1)",
        "Abstimmung über das Eintreten auf Bundesbeschluss 1",
        "Abstimmung über die Rückweisung an den Bundesrat",
        "Abstimmung über Rückweisung an den BR",
        "Abstimmen über das Eintreten",
        "Äbstimmung über das Eintreten",
        # Französische Formen im deutschen Gegenstand des Nationalrats
        "Entrer en matière",
        "Entreé en matière",
        "Proposition de renvoi au Conseil fédéral",
        "Premier vote sur le renvoi au Conseil fédéral",
        "Deuxième vote sur le renvoi au Conseil fédéral",
    ],
)
def test_entry_forms(subject):
    assert vote_type(subject, "BRG", RULES) == "entry"
    # Das Muster des Gegenstands geht dem Geschäftstyp vor.
    assert vote_type(subject, "Mo.", RULES) == "entry"


@pytest.mark.parametrize(
    "subject",
    [
        "Abstimmung über den Ordnungsantrag",
        "Abstimmung über den Antrag der Einigungskonferenz",
        "Einzelantrag (Rückweisung an den Bundesrat)",
        "Anhang 4 - Rückweisung",
    ],
)
def test_entry_forms_not_matched(subject):
    assert vote_type(subject, "BRG", RULES) != "entry"


@pytest.mark.parametrize(
    ("subject", "business_type", "kind"),
    [
        (None, "Mo.", "proposal"),
        ("", "Po.", "proposal"),
        ("Abstimmung über die Motion", "Mo.", "proposal"),
        ("Abstimmung über Punkt 2 der Motion", "Mo.", "proposal"),
        ("Vote sur le postulat", "Po.", "proposal"),
        ("Abstimmung über die Petition", "Pet.", "proposal"),
        ("Abstimmung über die Kt. Iv.", "Kt.Iv.", "proposal"),
        # Muster zuerst: Ordnungsantrag und Rückweisung bleiben, was sie sind
        ("Ordnungsantrag Muster (Überweisung an die Kommission)", "Mo.", "procedural"),
        ("Rückweisungsantrag", "Mo.", "entry"),
        ("Abstimmung über das Eintreten", "Kt.Iv.", "entry"),
        # pa. Iv. bewusst nicht, ebenso andere Typen und Abstimmungen ohne Geschäft
        ("Abstimmung über die pa. Iv.", "pa. Iv.", "detail"),
        ("", "pa. Iv.", "detail"),
        ("", "Ip.", "detail"),
        ("Art. 1", "BRG", "detail"),
        ("", None, "detail"),
        # Abkürzung genau verglichen
        ("", "mo.", "detail"),
        ("", "Kt. Iv.", "detail"),
    ],
)
def test_vote_type_by_business_type(subject, business_type, kind):
    assert vote_type(subject, business_type, RULES) == kind


def test_business_type_list_only_in_rules():
    """Die Liste steht in rules.yaml; ohne Eintrag gibt es keinen Vorstoss."""
    from pipeline.config import Rules

    raw = {**RULES.raw, "vote_types_by_business_type": {"proposal": []}}
    assert vote_type("", "Mo.", Rules(version="test", raw=raw)) == "detail"


def test_proposal_only_changes_vote_type_breakdown(session):
    """Der Geschäftstyp ändert nur byVoteType, nicht Kernzahl, Koalitionen und Achse."""
    votes, ballots = session
    plain = analyze(votes, ballots, RULES)
    typed = analyze(votes.with_columns(business_type=pl.lit("Mo.")), ballots, RULES)
    assert set(plain.summary["by_vote_type"]) == {"detail"}
    assert set(typed.summary["by_vote_type"]) == {"proposal"}
    assert typed.summary["by_vote_type"]["proposal"] == plain.summary["by_vote_type"]["detail"]
    for key in plain.summary:
        if key != "by_vote_type":
            assert typed.summary[key] == plain.summary[key], key
    assert typed.order_stability == plain.order_stability
    assert typed.center_bootstrap == plain.center_bootstrap
    outcomes = vote_outcomes(votes.with_columns(business_type=pl.lit("Mo.")), RULES)
    assert set(outcomes["vote_type"]) == {"proposal"}


def test_axis_order_and_orientation(session):
    votes, ballots = session
    result = analyze(votes, ballots, RULES)
    assert result.groups[0] in {"G", "S"} and result.groups[-1] in {"V", "RL"}
    assert result.coords["V"] > 0
    assert result.center in {"GL", "M-E"}
    assert 0 < result.explained <= 1
    assert abs(sum(result.center_bootstrap.values()) - 1) < 1e-9


def test_cross_camp_definitions():
    coords = {"G": -2, "S": -1.5, "GL": -0.2, "M-E": 0, "RL": 1, "V": 2}
    assert is_cross_camp({"S", "M-E", "RL"}, "M-E", coords)["main"]
    assert not is_cross_camp({"M-E", "RL", "V"}, "M-E", coords)["main"]
    assert is_cross_camp({"M-E", "RL", "V"}, "M-E", coords)["center_both_sides"]
    assert is_cross_camp({"M-E", "RL", "V"}, "M-E", coords)["center_counts_left"]
    assert not is_cross_camp({"M-E", "RL", "V"}, "M-E", coords)["center_counts_right"]
    assert is_cross_camp({"GL", "M-E", "RL", "V"}, "M-E", coords)["main"]


def test_summary_counts(session):
    votes, ballots = session
    result = analyze(votes, ballots, RULES)
    s = result.summary
    assert s["votes_total"] == len(PATTERNS)
    contested = s["contested"]
    assert contested["votes"] == result.votes.filter(pl.col("contested")).height
    assert sum(c["count"] for c in s["constellations"]) == contested["votes"]


def test_classical_mds_recovers_line():
    pts = np.array([0.0, 1.0, 3.0, 6.0])
    d = np.abs(pts[:, None] - pts[None, :])
    coords, explained = axis.classical_mds(d)
    assert explained == pytest.approx(1.0)
    assert np.allclose(np.abs(coords - coords.mean()), np.abs(pts - pts.mean()))


def _report_tables(session):
    from datetime import datetime

    votes, ballots = session
    votes = votes.with_columns(
        date=pl.Series([datetime(2026, 12, 1 + i % 3, 10, i) for i in range(votes.height)]),
        business_id=pl.lit(1),
        business_number=pl.lit("26.001"),
        session_id=pl.lit(1),
        downloaded_at=pl.lit("2026-12-06T16:00:00+00:00"),
    )
    texts = pl.DataFrame(
        [
            {
                "vote_id": v,
                "lang": lang,
                "subject": "Art. 1",
                "meaning_yes": None,
                "meaning_no": None,
                "business_title": "Test",
                "business_type": "BRG",
            }
            for v in votes["vote_id"]
            for lang in ("de", "fr", "it")
        ]
    )
    names = pl.DataFrame(
        [
            {"group_code": g, "lang": lang, "name": f"Fraktion {g}"}
            for g in SEATS
            for lang in ("de", "fr", "it")
        ]
    )
    tables = {
        "session": pl.DataFrame(
            [
                {
                    "id": 1,
                    "name": "Test",
                    "legislature": 52,
                    "start": "2026-11-30",
                    "end": "2026-12-18",
                    "council": "NR",
                }
            ]
        ),
        "votes": votes,
        "ballots": ballots,
        "vote_texts": texts,
        "group_names": names,
    }
    return tables


def test_cli_analyze_below_minimum(session, tmp_path, monkeypatch, capsys):
    """Die Konsolenausgabe darf an fehlenden Anteilen (unter der Mindestzahl) nicht scheitern."""
    from pipeline import cli

    tables = _report_tables(session)
    tables["session_titles"] = pl.DataFrame(
        [{"lang": lang, "title": "Test"} for lang in ("de", "fr", "it")]
    )
    monkeypatch.setattr(cli, "WEB_DATA", tmp_path / "web")
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "RAW", tmp_path / "raw")
    folder = tmp_path / "raw" / "parl_ws" / "nr" / "session_5216" / "20261206T160000Z"
    path = cli._analyze(tables, folder)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["belowMinimum"] and report["coalitionTypes"][0]["share"] is None
    assert "unter der Mindestzahl" in capsys.readouterr().out
    meta = json.loads((tmp_path / "last_run.json").read_text(encoding="utf-8"))
    assert meta["snapshots"] == ["nr/session_5216/20261206T160000Z"]
    assert (tmp_path / "web" / "index-nr.json").exists()


def test_export_report_invariants(session):
    from pipeline.export.session import build_report

    tables = _report_tables(session)
    votes, ballots = tables["votes"], tables["ballots"]
    result = analyze(votes, ballots, RULES)
    titles = {"de": "Test", "fr": "Test", "it": "Test"}
    report = build_report(tables, result, RULES, titles, "20261206T160000Z")

    assert report["id"] == "nr-1"
    assert report["source"]["snapshot"] == "20261206T160000Z"
    assert report["source"]["snapshotUrl"] is None  # ohne öffentliche Adresse kein Link
    assert report["excludedGroups"] == []
    assert report["status"] == "provisional"
    assert [g["code"] for g in report["groups"]] == result.groups
    assert "FRAKTIONSLOS" not in {g["code"] for g in report["groups"]}
    # Feste Anzeigefolge (Entscheid), unabhängig von der Achse
    assert report["displayOrder"] == list(RULES.get("display", "group_order"))
    assert [c for c in report["displayOrder"] if c in SEATS] == ["G", "S", "GL", "M-E", "RL", "V"]
    # Bootstrap-Anteile gerundet, damit jeder Rechner denselben Export ergibt (AJ1)
    shares = [*report["orderStability"].values(), *report["axis"]["centerBootstrap"].values()]
    assert shares and all(round(x, 2) == x for x in shares)
    assert [g["side"] for g in report["groups"]].count("center") == 1
    totals = report["totals"]
    assert totals["counted"] + totals["filtered"] == totals["votes"] == len(PATTERNS)
    assert sum(c["count"] for c in report["coalitionTypes"]) == totals["counted"]
    assert sum(c["count"] for c in report["coalitions"]) == totals["counted"]
    for v in report["votes"]:
        sides = {g["code"]: g["side"] for g in report["groups"]}
        if v["coalitionType"] == "cross_camp":
            because = v["crossCampBecause"]
            assert because["left"] and because["right"]
            assert all(sides[g] == "left" for g in because["left"])
        for g in v["groups"]:
            assert g["yes"] + g["no"] + g["abstain"] + g["absent"] <= SEATS[g["group"]]
    assert len(report["agreementMatrix"]) == 15
    # Abruf nach Sessionsende -> final; Abruf am letzten Sessionstag (Zürcher Zeit) -> vorläufig
    late = {
        **tables,
        "votes": votes.with_columns(downloaded_at=pl.lit("2026-12-18T23:30:00+00:00")),
    }
    final = build_report(late, result, RULES, titles, "20261218T233000Z")
    assert final["status"] == "final" and "lastSittingDay" not in final
    # Letzte Abstimmung: Zürcher Zeit mit Offset, auch bei endgültiger Bilanz
    last = max(final["votes"], key=lambda v: (v["start"], int(v["id"])))
    assert final["lastVoteAt"] == last["start"][:19] + "+01:00"
    assert report["lastVoteAt"] == final["lastVoteAt"]
    assert list(final).index("lastVoteAt") == list(final).index("sittingDays") + 1
    same_day = {
        **tables,
        "votes": votes.with_columns(downloaded_at=pl.lit("2026-12-18T22:30:00+00:00")),
    }
    assert (
        build_report(same_day, result, RULES, titles, "20261218T223000Z")["status"] == "provisional"
    )


def test_qualified_majority_per_council():
    """Im Ständerat braucht das qualifizierte Mehr 24 Ja (Mehrheit von 46)."""
    votes = pl.DataFrame(
        [
            {
                "vote_id": i,
                "council": "SR",
                "subject": "Ausgabenbremse",
                "meaning_yes": None,
                "meaning_no": None,
                "result": json.dumps({"+": yes, "-": 46 - yes - 2}),
            }
            for i, yes in ((1, 23), (2, 24))
        ]
    )
    out = {r["vote_id"]: r["outcome"] for r in vote_outcomes(votes, RULES).iter_rows(named=True)}
    assert out == {1: "rejected", 2: "accepted"}


def test_small_groups_are_not_analyzed(session):
    """Fraktionen unter der Mindestgrösse: keine Position, nicht auf der Achse."""
    import copy

    from pipeline.config import Rules

    votes, ballots = session
    raw = copy.deepcopy(RULES.raw)
    raw["group_position"]["min_members"]["NR"] = 12  # GL hat 11 Mitglieder
    result = analyze(votes, ballots, Rules(version="test", raw=raw))
    assert result.excluded_groups == {"GL": 11}
    assert "GL" not in result.groups and "GL" not in result.coords
    assert "GL" not in set(result.positions["group_code"])
    assert all("GL" not in w for w in result.votes["winners"])


def test_one_council_per_analysis(session):
    votes, ballots = session
    mixed = votes.with_columns(
        council=pl.when(pl.col("vote_id") == 1).then(pl.lit("SR")).otherwise(pl.lit("NR"))
    )
    with pytest.raises(ValueError, match="genau einen Rat"):
        analyze(mixed, ballots, RULES)


def test_snapshot_url_only_with_public_base(monkeypatch):
    from pipeline.export.session import snapshot_url

    monkeypatch.delenv("SNAPSHOT_BASE_URL", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "konto/privat")
    assert snapshot_url("nr-5216", "20261219T060000Z") is None
    monkeypatch.setenv("SNAPSHOT_BASE_URL", "https://example.org/daten/")
    assert (
        snapshot_url("nr-5216", "20261219T060000Z")
        == "https://example.org/daten/daten-nr-5216-20261219T060000Z"
    )


def test_below_minimum_has_no_shares(session):
    """Unter der Mindestzahl gezählter Abstimmungen: nur Anzahlen, keine Anteile."""
    from pipeline.export.session import apply_minimum

    report = {
        "totals": {"counted": 26},
        "coalitionTypes": [{"type": "cross_camp", "count": 6, "share": 0.23}],
        "coalitions": [{"count": 6, "share": 0.23}],
        "majorityShare": [{"group": "S", "count": 10, "share": 0.4, "of": 26}],
        "agreementMatrix": [{"a": "S", "b": "V", "share": 0.21, "n": 26}],
        "alternativeDefinitions": {"center_both_sides": {"count": 25, "share": 0.96}},
        "byVoteType": {"detail": {"votes": 22, "cross": 4, "share": 0.18}},
        "sensitivity": {"0.10": {"votes": 26, "main": {"count": 6, "share": 0.23}}},
        "perBusinessEqual": {"businesses": 16, "share": 0.27},
    }
    out = apply_minimum(report, 30)
    assert out["belowMinimum"] and out["minVotes"] == 30
    assert out["coalitionTypes"][0] == {"type": "cross_camp", "count": 6, "share": None}
    assert "0.2" not in json.dumps(out) and "0.9" not in json.dumps(out)
    assert out["agreementMatrix"][0] == {"a": "S", "b": "V", "share": None, "n": 26}
    assert apply_minimum({"totals": {"counted": 30}}, 30)["belowMinimum"] is False


def test_excluded_groups_in_export_without_votes(session):
    """Kleine Fraktion im Export: Code, Abkürzung und Mitglieder, keine Stimmen."""
    import copy

    from pipeline.config import Rules
    from pipeline.export.session import build_report

    tables = _report_tables(session)
    raw = copy.deepcopy(RULES.raw)
    raw["group_position"]["min_members"]["NR"] = 12
    rules = Rules(version="test", raw=raw)
    result = analyze(tables["votes"], tables["ballots"], rules)
    titles = {"de": "Test", "fr": "Test", "it": "Test"}
    report = build_report(tables, result, rules, titles, "20261206T160000Z")
    (gl,) = report["excludedGroups"]
    assert gl["code"] == "GL" and gl["members"] == 11 and gl["abbr"]["de"]
    assert set(gl) == {"code", "members", "abbr"}
    assert all(g["group"] != "GL" for v in report["votes"] for g in v["groups"])


def test_minimum_applies_to_each_vote_type():
    """Auch innerhalb einer Bilanz über der Mindestzahl: Teilmengen darunter ohne Anteil."""
    from pipeline.export.session import apply_minimum

    report = {
        "totals": {"counted": 140},
        "byVoteType": {
            "detail": {"votes": 125, "cross": 69, "share": 0.552},
            "overall": {"votes": 6, "cross": 5, "share": 0.833},
        },
        "sensitivity": {
            "0.10": {"votes": 140, "main": {"count": 80, "share": 0.57}},
            "0.20": {
                "votes": 20,
                "main": {"count": 9, "share": 0.45},
                "center_both_sides": {"count": 19, "share": 0.95},
            },
        },
        "sideShareSensitivity": {"0.67": {"votes": 20, "main": {"count": 9, "share": 0.45}}},
    }
    out = apply_minimum(report, 30)
    assert not out["belowMinimum"]
    assert out["byVoteType"]["detail"]["share"] == 0.552
    assert out["byVoteType"]["overall"] == {"votes": 6, "cross": 5, "share": None}
    assert out["sensitivity"]["0.10"]["main"]["share"] == 0.57
    assert out["sensitivity"]["0.20"]["main"] == {"count": 9, "share": None}
    # Befund B1: auch die Alternativdefinitionen im selben Eintrag ohne Anteil
    assert out["sensitivity"]["0.20"]["center_both_sides"] == {"count": 19, "share": None}
    assert out["sideShareSensitivity"]["0.67"]["main"]["share"] is None


def _session_with(vote1_overrides):
    """Muster wie im Fixture, in Abstimmung 1 stimmen einzelne Mitglieder anders.

    vote1_overrides: {Fraktion: [Entscheide der ersten Mitglieder]}.
    """
    ballots, votes = [], []
    for i, pattern in enumerate(PATTERNS, start=1):
        b = _ballots(i, pattern)
        if i == 1:
            for g, decisions in vote1_overrides.items():
                members = [r for r in b if r["group_code"] == g]
                for r, d in zip(members, decisions, strict=False):
                    r["decision"] = d
                    r["token"] = {"yes": "+", "no": "-", "abstain": "="}[d]
        ballots += b
        votes.append(_vote(i, b))
    return pl.DataFrame(votes), pl.DataFrame(ballots)


def _vote1(session):
    from pipeline.export.session import build_report

    tables = _report_tables(session)
    result = analyze(tables["votes"], tables["ballots"], RULES)
    report = build_report(tables, result, RULES, {"de": "T", "fr": "T", "it": "T"}, "x")
    sides = {g["code"]: g["side"] for g in report["groups"]}
    assert sides["RL"] == "right" and sides["M-E"] == "center"
    return report, next(v for v in report["votes"] if v["id"] == "1")


def test_narrow_position_is_flagged():
    """FDP mit 15 Ja zu 12 Nein (56 %): Position Ja, aber knapp gekennzeichnet."""
    report, v = _vote1(_session_with({"RL": ["yes"] * 15}))
    rl = next(g for g in v["groups"] if g["group"] == "RL")
    assert rl["position"] == "yes" and rl["narrow"] is True
    assert v["coalitionType"] == "cross_camp"
    assert v["crossCampBecause"]["right"] == ["RL"]
    assert v["crossCampBecause"]["narrow"] == ["RL"]
    assert all("narrow" not in g for g in v["groups"] if g["group"] != "RL")
    # Bei 0.60 wäre die FDP gespalten und die Abstimmung nicht mehr lagerübergreifend.
    alt = report["sideShareSensitivity"]
    assert alt["0.50"]["main"]["count"] == alt["0.60"]["main"]["count"] + 1
    main = next(c for c in report["coalitionTypes"] if c["type"] == "cross_camp")
    assert alt["0.50"]["main"]["count"] == main["count"]
    assert alt["0.50"]["votes"] == report["totals"]["counted"]


def test_tie_within_group_is_split():
    """Gleichstand der stärksten Optionen (13 Ja, 13 Nein, 1 Enthaltung): gespalten."""
    _, v = _vote1(_session_with({"RL": ["yes"] * 13 + ["abstain"]}))
    rl = next(g for g in v["groups"] if g["group"] == "RL")
    assert (rl["yes"], rl["no"], rl["abstain"]) == (13, 13, 1)
    assert rl["position"] == "split" and "narrow" not in rl
    assert rl["inMajority"] is None
    assert v["coalitionType"] == "one_camp"


def test_exactly_half_is_a_side():
    """Genau 50 % der Anwesenden reichen für eine Seite (min_share_for_side 0.50)."""
    rows = [
        {"vote_id": 1, "group_code": "A", "in_group": True, "decision": d}
        for d in ["yes"] * 6 + ["no"] * 5 + ["abstain"]
    ]
    pos = group_positions(pl.DataFrame(rows), 0.5).row(0, named=True)
    assert pos["position"] == "yes" and pos["top_share"] == 0.5


def _counted_report(session):
    from pipeline.export.session import build_report

    tables = _report_tables(session)
    result = analyze(tables["votes"], tables["ballots"], RULES)
    report = build_report(tables, result, RULES, {"de": "T", "fr": "T", "it": "T"}, "x")
    return report, [v for v in report["votes"] if not v["filtered"]]


def test_unity_classes_add_up():
    """Abweichung (15 Ja, 12 Nein), Enthaltung bei Position Nein, Gleichstand."""
    session = _session_with({"RL": ["yes"] * 15, "V": ["abstain"], "S": ["yes"] * 20 + ["no"] * 21})
    report, counted = _counted_report(session)
    unity = {u["group"]: u for u in report["unity"]}
    for u in unity.values():
        assert u["unanimous"] + u["deviations"] + u["split"] + u["notPresent"] == len(counted)
    assert unity["RL"]["deviations"] == 1
    assert unity["V"]["deviations"] == 1  # eine Enthaltung bei Position Nein
    assert unity["S"]["split"] == 0 and unity["S"]["deviations"] == 1  # 21 Nein von 41
    assert unity["G"]["deviations"] == 0 and unity["G"]["unanimous"] == len(counted)


def test_unity_tie_is_split():
    report, _ = _counted_report(_session_with({"RL": ["yes"] * 13 + ["abstain"]}))
    rl = next(u for u in report["unity"] if u["group"] == "RL")
    assert rl["split"] == 1


def test_group_combinations(session):
    report, counted = _counted_report(session)
    n = len(report["groups"])
    combos = report["groupCombinations"]
    assert len(combos) == 2**n - n - 1
    seats = {g["code"]: g["seats"] for g in report["groups"]}
    order = [g["code"] for g in report["groups"]]
    for c in combos:
        assert c["seats"] == sum(seats[g] for g in c["groups"])
        assert c["groups"] == sorted(c["groups"], key=order.index)
        expected = sum(
            all(
                next(gi["inMajority"] for gi in v["groups"] if gi["group"] == g) is True
                for g in c["groups"]
            )
            for v in counted
        )
        assert c["together"] == expected


def _v(vid, start, vote_type, majority, ctype="one_camp"):
    groups = [{"group": g, "inMajority": g in majority} for g in ("S", "M-E", "RL", "V")]
    return {"id": vid, "sessionId": "nr-1", "start": start, "voteType": vote_type,
            "coalitionType": ctype, "groups": groups}  # fmt: skip


def test_example_vote_rule():
    from pipeline.export.session import example_vote

    votes = [
        _v("1", "2026-12-01T10:00", "detail", ["M-E", "RL", "V"]),
        _v("2", "2026-12-02T10:00", "overall", ["M-E", "RL", "V"]),
        _v("3", "2026-12-03T10:00", "detail", ["M-E", "RL", "V"]),
        _v("4", "2026-12-04T10:00", "final", ["S", "M-E"]),  # andere Mehrheit, jünger
    ]
    ex = example_vote(votes, RULES)
    assert ex == {
        "voteId": "2",
        "sessionId": "nr-1",
        "majority": ["M-E", "RL", "V"],
        "minority": ["S"],
        "split": [],
        "count": 3,
        "fallback": False,
        "tiedWith": [],
    }
    # Ohne Gesamt- oder Schlussabstimmung: jüngste Abstimmung mit der Mehrheit
    votes[1]["voteType"] = "detail"
    ex = example_vote(votes, RULES)
    assert ex["voteId"] == "3" and ex["fallback"] is True
    assert example_vote([], RULES) is None


@pytest.mark.parametrize(("businesses", "kept"), [(29, False), (30, True)])
def test_per_business_minimum(businesses, kept):
    """Entscheid (DI-B2): jedes Geschäft gleich gewichtet erst ab 30 Geschäften."""
    from pipeline.export.session import apply_minimum

    report = {
        "totals": {"counted": 140},
        "perBusinessEqual": {"businesses": businesses, "share": 0.699},
    }
    out = apply_minimum(report, 30, RULES.get("filter", "min_businesses"))
    assert out["minBusinesses"] == 30
    assert out["perBusinessEqual"] == {
        "businesses": businesses,
        "share": 0.699 if kept else None,
    }


def test_per_business_excludes_votes_without_business(session):
    """Abstimmungen ohne Geschäft bilden kein gemeinsames «Geschäft» (Supervision Q1)."""
    tables = _report_tables(session)
    ids = tables["votes"]["vote_id"].to_list()
    tables["votes"] = tables["votes"].with_columns(
        business_id=pl.when(pl.col("vote_id") == ids[0]).then(None).otherwise(pl.lit(1))
    )
    result = analyze(tables["votes"], tables["ballots"], RULES)
    pbe = result.summary["per_business_equal"]
    contested = result.votes.filter(pl.col("contested"))
    without = contested.filter(pl.col("vote_id") == ids[0]).height
    assert pbe["businesses"] == 1 and pbe["votesWithoutBusiness"] == without
    with_business = contested.filter(pl.col("business_id").is_not_null())
    assert pbe["share"] == pytest.approx(with_business["cross_main"].cast(pl.Float64).mean())


def test_agreement_pair_below_minimum():
    """Befund DI-B8: Ein Paar mit eigener Basis unter der Mindestzahl hat keinen Anteil."""
    from pipeline.export.session import apply_minimum

    report = {
        "totals": {"counted": 30},
        "agreementMatrix": [
            {"a": "S", "b": "G", "share": 0.97, "n": 30},
            {"a": "M-E", "b": "RL", "share": 0.66, "n": 29},
        ],
    }
    out = apply_minimum(report, 30)
    assert not out["belowMinimum"]
    assert [m["share"] for m in out["agreementMatrix"]] == [0.97, None]


def test_example_vote_tie_takes_latest():
    """Zwei gleich häufige Mehrheiten (wie SR 5216): die mit der jüngsten Abstimmung."""
    from pipeline.export.session import example_vote

    votes = [
        _v("1", "2026-12-01T10:00", "overall", ["S", "M-E"]),
        _v("2", "2026-12-02T10:00", "overall", ["M-E", "RL", "V"]),
        _v("3", "2026-12-03T10:00", "overall", ["S", "M-E"]),
        _v("4", "2026-12-04T10:00", "overall", ["M-E", "RL", "V"]),
    ]
    ex = example_vote(votes, RULES)
    assert ex["voteId"] == "4"
    assert ex["tiedWith"] == [{"majority": ["S", "M-E"], "minority": ["RL", "V"], "split": []}]
    ex = example_vote(votes[:3], RULES)
    assert ex["voteId"] == "3" and ex["tiedWith"] == []


def test_example_vote_counts_like_coalitions():
    """Gleiche Mehrheit, andere Minderheit: zwei Konstellationen wie in coalitions (Z1)."""
    from pipeline.export.session import example_vote

    votes = [
        _v("1", "2026-12-01T10:00", "overall", ["M-E", "RL", "V"]),
        _v("2", "2026-12-02T10:00", "overall", ["M-E", "RL", "V"]),
        _v("3", "2026-12-03T10:00", "overall", ["S", "M-E"]),
        _v("4", "2026-12-04T10:00", "overall", ["S", "M-E"]),
        _v("5", "2026-12-05T10:00", "overall", ["S", "M-E"]),
    ]
    # S gespalten: gleiche Mehrheit, aber andere Konstellation
    votes.append(_v("6", "2026-12-06T10:00", "overall", ["M-E", "RL", "V"]))
    next(g for g in votes[5]["groups"] if g["group"] == "S")["inMajority"] = None
    ex = example_vote(votes, RULES)
    # Nach Mehrheit allein wären M-E+RL+V und S+M-E gleich (3:3), als Konstellation 2 zu 3
    assert ex["majority"] == ["S", "M-E"] and ex["count"] == 3 and ex["voteId"] == "5"
    assert ex["tiedWith"] == []


def test_example_vote_rejects_unknown_count_by():
    import copy

    from pipeline.config import Rules
    from pipeline.export.session import example_vote

    raw = copy.deepcopy(RULES.raw)
    raw["example_vote"]["count_by"] = "majority"
    with pytest.raises(ValueError, match="count_by"):
        example_vote([_v("1", "2026-12-01T10:00", "overall", ["S", "M-E"])], Rules("t", raw))


def test_display_order_covers_groups_yaml():
    import yaml

    from pipeline.config import Rules
    from pipeline.export.session import display_order
    from pipeline.paths import CONFIG

    labels = yaml.safe_load((CONFIG / "groups.yaml").read_text(encoding="utf-8"))
    # Frühere Codes der Schnittstelle (Regeln 0.14.1): Mitte-Block an der Stelle der Mitte
    assert display_order(RULES, labels) == [
        "G", "S", "GL", "BD", "C", "CE", "M-CEB", "M-E", "RL", "V"
    ]  # fmt: skip
    assert {"BD", "C", "CE", "M-CEB"} <= set(labels)
    order = {**RULES.raw, "display": {"group_order": ["G", "S", "V"]}}
    with pytest.raises(ValueError, match="fehlen in display.group_order"):
        display_order(Rules(RULES.version, order), labels)
    twice = {**RULES.raw, "display": {"group_order": [*labels, "V"]}}
    with pytest.raises(ValueError, match="doppelt"):
        display_order(Rules(RULES.version, twice), labels)


def test_last_vote_at_zurich_offset():
    """Grösstes start, dann id als Zahl; Sommer- und Winterzeit, ohne Sekundenbruchteile."""
    from pipeline.export.session import last_vote_at

    votes = [
        {"id": "9", "start": "2026-06-10T09:15:30.500000"},
        {"id": "10", "start": "2026-06-10T09:15:30.500000"},
        {"id": "8", "start": "2026-06-10T08:00:00"},
    ]
    assert last_vote_at(votes) == "2026-06-10T09:15:30+02:00"
    assert last_vote_at([{"id": "1", "start": "2026-12-15T13:15:00"}]) == (
        "2026-12-15T13:15:00+01:00"
    )
    assert last_vote_at([]) is None
    with pytest.raises(ValueError):
        last_vote_at([{"id": "1", "start": "2026-12-15T13:15:00+00:00"}])


def test_vote_type_proposal_only_without_numbered_draft():
    # Abstimmungen über das Geschäft selbst: Entwurf fehlt oder hat die Nummer 0
    assert vote_type(None, "Mo.", RULES) == "proposal"
    assert vote_type(None, "Mo.", RULES, "0") == "proposal"
    # Artikel eines Entwurfs zu einer Standesinitiative bleiben Detail
    assert vote_type("Art. 101 Abs. 1", "Kt.Iv.", RULES, "1") == "detail"
    # Gegenstandsmuster gelten unabhängig vom Entwurf
    assert vote_type("Gesamtabstimmung", "Kt.Iv.", RULES, "1") == "overall"
