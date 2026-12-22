"""Regelversion der Dateien aus `monitor combine` (docs/methode.md, «Regelversion der Dateien»)."""

import copy
import json

import pytest
from test_stories import ADOPT, _dec, _draft, _report, _vote

from pipeline.config import load_rules
from pipeline.export.combine import CombineError, combine, write_combined

CURRENT = load_rules()
DAY = "2026-12-10"


def _rules(version: str, *without: str) -> dict:
    raw = copy.deepcopy(CURRENT.raw) | {"version": version}
    return {k: v for k, v in raw.items() if k not in without}


def _folder(tmp_path, rules_of: dict[str, dict | None], version_of: dict[str, str] | None = None):
    """Ein Sessionsbericht pro Rat mit den genannten Regeln (source.rules), None = ohne."""
    for council, rules in rules_of.items():
        votes = [_vote(1, 1, f"{DAY}T10:00:00", 30, 10, council=council, vote_type="overall")]
        drafts = {1: [_draft(1, _dec(DAY, council.upper(), ADOPT))]}
        report = _report(council, votes, [DAY], {1: []}, drafts=drafts)
        report["source"]["rulesVersion"] = (version_of or {}).get(council) or rules["version"]
        if rules is not None:
            report["source"]["rules"] = rules
        (tmp_path / f"{council}-5216.json").write_text(json.dumps(report), encoding="utf-8")
    return tmp_path


def test_rules_of_the_reports_apply(tmp_path):
    """Berichte 0.18.0 mit anderen Werten als die aktuelle rules.yaml: Deren Werte gelten."""
    old = _rules("0.18.0")
    old["stories"]["max_also"] = 1
    old["scale"]["digits"] = 3
    # «Annahme» gilt in diesen Regeln als unklar: kein Stand statt «offen»
    old["stand"]["decision_classes"]["accept"].remove(ADOPT)
    files = combine(_folder(tmp_path, {"nr": old, "sr": copy.deepcopy(old)}))
    stories, stand = files["stories-5216.json"], files["stand-5216.json"]
    assert stories["rulesVersion"] == stand["rulesVersion"] == "0.18.0"
    assert stories["rules"]["maxAlso"] == 1 and stories["rules"]["scaleDigits"] == 3
    assert stand["businesses"]["1"]["stand"] == []
    assert files["businesses/1.json"]["businesses"]["1"]["stand"] == []


def test_missing_block_comes_from_current_rules(tmp_path):
    """Berichte 0.17.0 ohne `stand`: Stories 0.17.0, Stand mit der aktuellen rules.yaml."""
    old = _rules("0.17.0", "stand")
    old["stories"]["max_also"] = 2
    files = combine(_folder(tmp_path, {"nr": old, "sr": old}))
    assert files["stories-5216.json"]["rulesVersion"] == "0.17.0"
    assert files["stories-5216.json"]["rules"]["maxAlso"] == 2
    assert files["stand-5216.json"]["rulesVersion"] == CURRENT.version
    assert files["stand-5216.json"]["businesses"]["1"]["stand"][0]["state"]
    # die Kopfangaben nennen immer die Version der Berichte
    assert files["session-5216.json"]["source"]["nr"]["rulesVersion"] == "0.17.0"


def test_reports_without_rules_use_current(tmp_path):
    files = combine(_folder(tmp_path, {"nr": None}, {"nr": "0.9.0"}))
    assert files["stories-5216.json"]["rulesVersion"] == CURRENT.version
    assert files["stand-5216.json"]["rulesVersion"] == CURRENT.version


def test_different_versions_stop_without_writing(tmp_path):
    _folder(tmp_path, {"nr": _rules("0.19.0"), "sr": _rules("0.18.0")})
    (tmp_path / "stories-5216.json").write_text("alt", encoding="utf-8")
    with pytest.raises(CombineError) as e:
        write_combined(tmp_path)
    assert "0.18.0: sr-5216; 0.19.0: nr-5216" in str(e.value)
    assert (tmp_path / "stories-5216.json").read_text(encoding="utf-8") == "alt"
    assert not (tmp_path / "session-5216.json").exists()


@pytest.mark.parametrize("other", ["changed", "missing"])
def test_same_version_with_other_content_stops(tmp_path, other):
    changed = _rules("0.19.0")
    changed["filter"]["min_counted_votes"] += 1
    sr = changed if other == "changed" else None
    _folder(tmp_path, {"nr": _rules("0.19.0"), "sr": sr}, {"sr": "0.19.0"})
    with pytest.raises(CombineError, match="0.19.0 mit verschiedenem Inhalt: nr-5216 gegen sr"):
        combine(tmp_path)


def test_legislature_report_counts_too(tmp_path):
    _folder(tmp_path, {"nr": _rules("0.19.0")})
    report = json.loads((tmp_path / "nr-5216.json").read_text(encoding="utf-8"))
    leg = report | {"id": "nr-leg52", "kind": "legislature"}
    leg["source"] = report["source"] | {"rulesVersion": "0.18.0", "rules": _rules("0.18.0")}
    (tmp_path / "nr-leg52.json").write_text(json.dumps(leg), encoding="utf-8")
    with pytest.raises(CombineError, match="0.18.0: nr-leg52"):
        combine(tmp_path)


def test_version_must_match_its_rules(tmp_path):
    _folder(tmp_path, {"nr": _rules("0.18.0")}, {"nr": "0.19.0"})
    with pytest.raises(CombineError, match="nr-5216: source.rulesVersion 0.19.0"):
        combine(tmp_path)


def test_incomplete_block_is_a_clear_stop(tmp_path):
    """Block da, aber älter als der Code (stories vor 0.15.0): Abbruch, nichts wird ergänzt."""
    old = _rules("0.14.1", "stand")
    del old["stories"]["decision_classes"]
    with pytest.raises(CombineError, match="Regeln 0.14.1, Block stories"):
        combine(_folder(tmp_path, {"nr": old}))


def _legislature_53(tmp_path, rules: dict, council="nr"):
    """Bericht `<rat>-5301` der Legislatur 53 mit einer Abstimmung zum selben Geschäft 1."""
    votes = [_vote(9, 1, "2027-12-10T10:00:00", 30, 10, council=council, vote_type="overall")]
    drafts = {1: [_draft(1, _dec("2027-12-10", council.upper(), ADOPT))]}
    report = _report(council, votes, ["2027-12-10"], {1: []}, drafts=drafts)
    report |= {"id": f"{council}-5301", "legislature": 53}
    report |= {"start": "2027-12-06", "end": "2027-12-23"}
    report["source"] |= {
        "rulesVersion": rules["version"],
        "rules": rules,
        "downloadedAt": "2027-12-12T12:00:00+00:00",
    }
    (tmp_path / f"{council}-5301.json").write_text(json.dumps(report), encoding="utf-8")


def test_legislatures_keep_their_rules_but_stand_is_one(tmp_path):
    """Abgeschlossene Legislatur mit alten Regeln: Stories je Legislatur, Stand überall nach der
    neusten, auch für das Geschäft in der alten Session."""
    old, new = _rules("0.18.0"), _rules("0.19.0")
    old["stories"]["max_also"], new["stories"]["max_also"] = 1, 2
    # nach den alten Regeln wäre «Annahme» unklar und der Stand leer
    old["stand"]["decision_classes"]["accept"].remove(ADOPT)
    _folder(tmp_path, {"nr": old, "sr": old})
    _legislature_53(tmp_path, new)
    files = combine(tmp_path)
    for sid, rules in ((5216, old), (5301, new)):
        stories = files[f"stories-{sid}.json"]
        assert stories["rulesVersion"] == rules["version"]
        assert stories["rules"]["maxAlso"] == rules["stories"]["max_also"]
        assert files[f"session-{sid}.json"]["source"]["nr"]["rulesVersion"] == rules["version"]
        stand = files[f"stand-{sid}.json"]
        assert stand["rulesVersion"] == "0.19.0"
        shard = files["businesses/1.json"]["businesses"]["1"]
        assert stand["businesses"]["1"] == {k: shard[k] for k in ("stand", "standAsOf")}
        assert shard["stand"]


def test_newest_legislature_without_stand_uses_current_rules(tmp_path):
    """Ersatz ist die aktuelle rules.yaml, nie der Block einer anderen Legislatur."""
    _folder(tmp_path, {"nr": _rules("0.18.0")})
    _legislature_53(tmp_path, _rules("0.18.5", "stand"))
    files = combine(tmp_path)
    assert {files[f"stand-{s}.json"]["rulesVersion"] for s in (5216, 5301)} == {CURRENT.version}


def test_same_version_with_other_content_in_other_legislature_is_fine(tmp_path):
    changed = _rules("0.19.0")
    changed["filter"]["min_counted_votes"] += 1
    _folder(tmp_path, {"nr": changed})
    _legislature_53(tmp_path, _rules("0.19.0"))
    assert combine(tmp_path)["stories-5301.json"]["rulesVersion"] == "0.19.0"


def test_councils_of_newer_legislature_must_agree(tmp_path):
    _folder(tmp_path, {"nr": _rules("0.18.0"), "sr": _rules("0.18.0")})
    _legislature_53(tmp_path, _rules("0.19.0"))
    _legislature_53(tmp_path, _rules("0.18.0"), "sr")
    with pytest.raises(CombineError, match="Legislatur 53 mit verschiedenen Regelversionen"):
        combine(tmp_path)


def test_report_without_legislature_stops(tmp_path):
    _folder(tmp_path, {"nr": _rules("0.19.0")})
    path = tmp_path / "nr-5216.json"
    report = json.loads(path.read_text(encoding="utf-8")) | {"legislature": None}
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(CombineError, match="nr-5216: ohne Legislatur"):
        combine(tmp_path)
