"""Round 116: the freeze knows the stages of Launch Proof Level 1, and each ceiling is the key limit the criteria's budget table names (option A for U1)."""
from __future__ import annotations

import re
from pathlib import Path

from research import paid_run_freeze

CRITERIA = Path(__file__).resolve().parents[2] / "research" / "LAUNCH_PL1_CRITERIA_R116.md"


def table_limits():
    """The key-limit column of the budget table, by stage, read from the criteria file itself so the two cannot drift apart."""
    limits = {}
    for line in CRITERIA.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and re.match(r"^(U0|U1|U2|R1|S1)\b", cells[0]):
            limits[cells[0]] = cells[2]
    return limits


def test_every_pl1_stage_ceiling_is_the_key_limit_of_the_criteria():
    t = table_limits()
    assert t["U0"] == "0.50" and paid_run_freeze.stage_ceiling("U0") == 0.50
    assert t["U1 haiku, option A / B"].split("/")[0].strip() == "3.20", "the criteria file keeps its original table (entries hash it)"
    amendment_8 = (CRITERIA.parent / "LAUNCH_PL1_AMENDMENT_8_R116.md").read_text(encoding="utf-8")
    m = re.search(r"\| U1 \(haiku, option A\) \| \*\*(\d+\.\d+)\*\* \(was 3\.20\)", amendment_8)
    assert m and paid_run_freeze.stage_ceiling("U1") == float(m.group(1)) == 4.50, "U1's ceiling is the one Amendment 8 names"
    assert t["U2 kimi probe"] == "0.40" and paid_run_freeze.stage_ceiling("U2-probe") == 0.40
    assert t["R1"] == "0.20" and paid_run_freeze.stage_ceiling("R1") == 0.20
    assert t["S1 haiku + kimi"].startswith("1.20") and paid_run_freeze.stage_ceiling("S1") == 1.20


def test_the_u0_rerun_ceiling_is_the_one_amendment_1_names():
    text = (CRITERIA.parent / "LAUNCH_PL1_AMENDMENT_1_R116.md").read_text(encoding="utf-8")
    m = re.search(r"the key limit of the re-run is (\d+\.\d+), not 0\.50, under the stage name `(\w+)`", text)
    assert m and m.group(2) == "U0b"
    assert paid_run_freeze.stage_ceiling("U0b") == float(m.group(1)) == 0.80
    assert paid_run_freeze.stage_ceiling("U0") == 0.50, "the first U0 keeps the ceiling it ran under"


def test_the_third_u0_attempt_has_the_ceiling_amendment_4_names():
    text = (CRITERIA.parent / "LAUNCH_PL1_AMENDMENT_4_R116.md").read_text(encoding="utf-8")
    assert "stage `U0c`, key limit 0.80" in text
    assert paid_run_freeze.stage_ceiling("U0c") == 0.80


def test_u2_itself_has_no_ceiling_until_the_probe_sets_one():
    assert paid_run_freeze.stage_ceiling("U2") is None


def test_the_freeze_accepts_u0_and_still_refuses_an_unknown_stage(monkeypatch):
    monkeypatch.setattr(paid_run_freeze, "code_state", lambda: {"sha": "0" * 40, "dirty": False})
    prices = {"anthropic/claude-haiku-5.5": {"in": 0.1, "out": 0.5}}
    ok = paid_run_freeze.problems_before_freezing(["anthropic/claude-haiku-5.5"], prices, ["U0"], 0.50, True)
    assert ok == []
    bad = paid_run_freeze.problems_before_freezing(["anthropic/claude-haiku-5.5"], prices, ["U9"], 0.50, True)
    assert any("stage U9 has no ceiling" in p for p in bad)
    over = paid_run_freeze.problems_before_freezing(["anthropic/claude-haiku-5.5"], prices, ["U0"], 0.40, True)
    assert any("add up to" in p for p in over), "a key limit below the stage ceiling is refused"


def test_the_other_model_screen_has_the_ceilings_amendment_5_names():
    text = (CRITERIA.parent / "LAUNCH_PL1_AMENDMENT_5_R116.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| \d \| `(U0m-\w+)` \| `([^`]+)` \| [^|]+\| [^|]+\| (\d+\.\d+) \|", text)
    assert [r[0] for r in rows] == ["U0m-haiku", "U0m-deepseek", "U0m-kimi"]
    for stage, _model, limit in rows:
        assert paid_run_freeze.stage_ceiling(stage) == float(limit)
    assert "at least 7 of 14" in text and "at most 2 of 14" in text


def test_the_u0n_screen_has_the_ceilings_amendment_6_names():
    text = (CRITERIA.parent / "LAUNCH_PL1_AMENDMENT_6_R116.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| \d \| `(U0n-\w+)` \| `([^`]+)` \| [^|]+\| (\d+\.\d+) \|", text)
    assert [r[0] for r in rows] == ["U0n-haiku", "U0n-kimi", "U0n-deepseek"]
    for stage, _model, limit in rows:
        assert paid_run_freeze.stage_ceiling(stage) == float(limit)
