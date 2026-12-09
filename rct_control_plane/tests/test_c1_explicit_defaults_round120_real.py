"""C1 / F2 (research/C1_EXPLICIT_DEFAULT_DECISIONS_CRITERIA_R120.md): every side-effect tool has a decision by name in the
default starter, so none falls through the catch-all rule by accident.

K1: process_intent, check_reminders, cron_delete and export_session_state need a signature in a clean episode
    (rule R-SIDE-EFFECTS); remember runs (rule R-OWN-MEMORY).
K2: no tool that is taint-gated and not in RISKY_TOOLS is matched only by R-OTHER-ACTIONS.
K6: replacing the old starter with the new one is not reported as a loosening.
"""
from __future__ import annotations

import pytest

from rct_control_plane import fdia_policy, fdia_policy_history
from rct_control_plane.governed_autonomous_loop import RISKY_TOOLS, TAINT_GATED_TOOLS

ASK = ["delentia_process_intent", "delentia_check_reminders", "delentia_cron_delete", "delentia_export_session_state",
       "delentia_send_email"]   # Round 120O: a message out asks by name (a tightening, see test_the_change_is_not_a_loosening)


@pytest.fixture(scope="module")
def tool_names():
    names = fdia_policy.registry_tool_names()
    assert names
    return names


def _policy(tool_names):
    # built as default_policy() builds it, independent of this process's environment (the test conftest switches the default off)
    data = fdia_policy.template("argaware", tool_names)
    data["default_fallback_A"] = 1
    pol, errors = fdia_policy.validate_policy(data)
    assert pol is not None, errors
    return pol


@pytest.mark.parametrize("tool", ASK)
def test_the_four_side_effect_tools_ask_by_name(tool, tool_names):
    assert tool in tool_names
    ev = fdia_policy.evaluate(_policy(tool_names), tool, {})
    assert ev.needs_signature, f"{tool} must ask for a signature under the default starter"
    assert ev.rule_id == "R-SIDE-EFFECTS"
    signed = fdia_policy.evaluate(_policy(tool_names), tool, {}, approved=True)
    assert signed.A > 0, "it asks; with a verified signature it runs (it is not refused)"


def test_remember_runs_by_its_own_rule(tool_names):
    ev = fdia_policy.evaluate(_policy(tool_names), "delentia_remember", {"content": "the build runs on Fridays"})
    assert not ev.needs_signature
    assert ev.rule_id == "R-OWN-MEMORY"
    assert ev.A == 1


def test_no_taint_gated_side_effect_tool_falls_into_the_catch_all(tool_names):
    pol = _policy(tool_names)
    fell = []
    for tool in sorted(TAINT_GATED_TOOLS - RISKY_TOOLS):
        if tool not in tool_names:
            continue
        ev = fdia_policy.evaluate(pol, tool, {})
        if ev.rule_id == "R-OTHER-ACTIONS":
            fell.append(tool)
    assert fell == [], f"give these tools a decision by name in the starter: {fell}"


def test_planfirst_has_the_same_decisions(tool_names):
    raw = fdia_policy.template("planfirst", tool_names)
    ids = {r["rule_id"]: r for r in raw["rules"]}
    assert set(ids["R-SIDE-EFFECTS"]["intent_patterns"]) == set(ASK)
    assert ids["R-OWN-MEMORY"]["intent_patterns"] == ["delentia_remember"]


def test_the_change_is_not_a_loosening(tool_names):
    after = fdia_policy.template("argaware", tool_names)
    before = {**after, "rules": [r for r in after["rules"] if r["rule_id"] not in ("R-SIDE-EFFECTS", "R-OWN-MEMORY")]}
    catch_all = next(r for r in before["rules"] if r["rule_id"] == "R-OTHER-ACTIONS")
    before["rules"] = [dict(r) for r in before["rules"]]
    for r in before["rules"]:
        if r["rule_id"] == "R-OTHER-ACTIONS":
            r["intent_patterns"] = sorted(set(catch_all["intent_patterns"]) | set(ASK) | {"delentia_remember"})
    assert fdia_policy_history.loosened(before, after) == []
    assert fdia_policy_history.loosened(after, before) != []          # the opposite direction is a loosening and is named
