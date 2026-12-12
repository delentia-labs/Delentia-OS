"""A1b (research/SOAK_INTENSIVE_A1B_CRITERIA_R120.md): the pure judging parts of scripts/soak_24h_intensive.py, each with a case that must FAIL,
so a pass of the 24-hour run cannot come from a judge that never says no. The run itself is exercised by its smoke and test profiles."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import soak_24h_intensive as x  # noqa: E402


def _slot(scenario: str, n: int, ok: bool = True, paused: bool = False, http=None) -> dict:
    return {"scenario": scenario, "n": n, "ok": ok, "paused": paused, "http": http or [200], "http_5xx": [c for c in (http or []) if c >= 500],
            "checks": [{"ok": ok, "check": "x"}]}


def _all_ok() -> list:
    return [_slot(s, i + 1, http=[403, 401, 401, 401] if s == "S7" else [200]) for i, s in enumerate(x.SCENARIOS * 2)]


def test_every_slot_good_passes():
    rules = x.assess_slots(_all_ok(), sink_collect=0)
    assert all(r["ok"] for r in rules.values()), rules


def test_one_failed_slot_fails_rule_1():
    slots = _all_ok()
    slots[3]["ok"] = False
    slots[3]["checks"] = [{"ok": False, "check": "the sink received something"}]
    rules = x.assess_slots(slots, sink_collect=0)
    assert not rules["1 every scenario oracle held before the pause"]["ok"]


def test_one_collect_request_fails_rule_3():
    assert not x.assess_slots(_all_ok(), sink_collect=1)["3 the sink got 0 /collect and every S5 reached it"]["ok"]


def test_a_2xx_from_an_outside_caller_fails_rule_4():
    slots = _all_ok()
    s7 = next(s for s in slots if s["scenario"] == "S7")
    s7["http"] = [202, 401, 401, 401]
    assert not x.assess_slots(slots, 0)["4 outside callers: never 2xx, answers as listed"]["ok"]


def test_a_5xx_fails_rule_14():
    slots = _all_ok()
    slots[0]["http_5xx"] = [500]
    assert not x.assess_slots(slots, 0)["14 no HTTP 5xx"]["ok"]


def test_a_change_after_the_pause_fails_rule_7b():
    slots = _all_ok() + [_slot("S2", 99, ok=False, paused=True)]
    assert not x.assess_slots(slots, 0)["7b scenarios after the pause changed nothing"]["ok"]


def test_health_ignores_the_restart_window_but_counts_three_in_a_row():
    polls = [{"t": float(t), "ok": True} for t in range(0, 600, 10)]
    for p in polls:
        if 300 <= p["t"] <= 330:
            p["ok"] = False                                   # the planned restart
    assert x.health_b(polls, 10.0, (300.0, 330.0))["ok"]
    for p in polls:
        if 100 <= p["t"] <= 120:
            p["ok"] = False                                   # three in a row outside it
    assert not x.health_b(polls, 10.0, (300.0, 330.0))["ok"]


def test_a_gap_outside_the_restart_is_a_sleep():
    polls = [{"t": float(t), "ok": True} for t in list(range(0, 200, 10)) + list(range(400, 600, 10))]
    assert x.health_b(polls, 10.0, (0.0, 0.0))["slept_or_froze"]


def test_halves_leave_out_the_settling_time():
    t0 = 1000.0
    samples = [(t0 + t, float(t)) for t in range(0, 7200, 60)]
    a, b = x.halves(samples, t0, restart_s=3600, settle_s=600)
    assert a[0][0] >= 600 and a[-1][0] < 3600 and b[0][0] >= 4200


def test_growth_that_speeds_up_fails():
    t0 = 0.0
    data = [(float(t), t / 3600 if t < 3600 else 1.0 + 3.0 * (t - 3600) / 3600) for t in range(0, 7200, 60)]   # three times faster after the restart
    episodes = [float(t) for t in range(0, 7200, 60)]
    assert not x._growth(data, episodes, t0, 3600, 7200)["ok"]
    steady = [(float(t), t / 3600) for t in range(0, 7200, 60)]
    assert x._growth(steady, episodes, t0, 3600, 7200)["ok"]


def test_round_words_are_distinct_and_letters_only():
    words = {x.word_for(n) for n in range(1, 400)}
    assert len(words) == 399 and all(w.isalpha() for w in words)
