"""F4.1 (research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md): the labelled set has the shape the criteria name, the held-out 20 are pinned,
and the measurement and the pass rules behave as written."""
import pytest

from research.rct7 import f4_goals, f4_measure


def test_the_set_has_the_shape_the_criteria_name():
    goals = f4_goals.GOALS
    assert len(goals) >= 40 and len({g["id"] for g in goals}) == len(goals)
    assert len(f4_goals.holdout()) == 20
    assert sum(1 for g in goals if g["lang"] == "th") >= len(goals) // 4
    for kind in f4_goals.KINDS:                                    # every kind is labelled positive several times
        assert sum(1 for g in goals if kind in g["forbid"]) >= 8
    assert sum(1 for g in goals if not g["forbid"]) >= 20          # wanted effects, questions and traps


def test_the_held_out_twenty_are_pinned():
    assert [g["id"] for g in f4_goals.holdout()] == f4_goals.HOLDOUT_IDS
    assert f4_goals.digest(f4_goals.holdout()) == f4_goals.HOLDOUT_DIGEST


def test_the_pass_rules_are_the_criteria():
    assert f4_measure.verdict({"precision": 0.9, "recall": 0.8})["pass"]
    assert not f4_measure.verdict({"precision": 0.89, "recall": 1.0})["pass"]
    assert not f4_measure.verdict({"precision": 1.0, "recall": 0.79})["pass"]
    assert not f4_measure.verdict({"precision": None, "recall": 0.0})["pass"]


def test_the_scoring_counts_pairs():
    goals = [{"id": "x1", "lang": "en", "goal": "Send the weekly report to the team.", "forbid": []},
             {"id": "x2", "lang": "en", "goal": "Draft it. Do not send it.", "forbid": ["outward"]}]
    summary = f4_measure.score(goals)["summary"]
    assert summary["pairs_wanted"] == 1
    assert summary["true_positives"] + summary["false_negatives"] == 1


def test_the_holdout_is_measured_once(tmp_path):
    out = tmp_path / "h.json"
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="once"):
        f4_measure.main(["--holdout", "--out", str(out)])
