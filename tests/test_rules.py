from pipeline.config import load_rules


def test_rules_schema():
    """Prüft die Struktur von rules.yaml, nicht die gewählten Werte."""
    rules = load_rules()
    assert rules.version
    share = rules.get("filter", "min_minority_share")
    assert 0 <= share < 0.5
    assert 0 < rules.get("group_position", "min_share_for_side") <= 1
    assert "vote_weights" not in rules.raw  # Entscheid: keine Gewichte
    assert set(rules.get("vote_types")) == {"final", "overall", "entry", "procedural"}


def test_rules_cover_every_council():
    """Jeder Rat aus councils.yaml braucht Quorum und Mindestgrösse."""
    from pipeline.councils import councils

    rules = load_rules()
    for code, c in councils().items():
        quorum = rules.get("outcome", "qualified_majority_yes")[code]
        assert quorum == c.seats // 2 + 1  # Mehrheit aller Mitglieder
        assert 1 <= rules.get("group_position", "min_members")[code] < c.seats
    assert rules.get("filter", "min_counted_votes") >= 1
