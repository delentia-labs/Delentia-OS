"""Shield B2b (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md, note B2b): a policy with an empty rules list registers no action.

The Python engine already answers this way; the test pins it, because the TypeScript engine (Guard, the Workers) used to answer A = 1 for
the same policy and the two must agree. Real policy validation and evaluation, no mocks.
"""
from __future__ import annotations

import pytest

from rct_control_plane import fdia_policy as fp

TOOLS = ["delentia_delete_file", "delentia_write_repo_file", "delentia_read_repo_file"]


def _policy(data):
    pol, errors = fp.validate_policy(data)
    assert errors == [] and pol is not None
    return pol


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("data", [{"policy_id": "b2b-0", "rules": [], "default_fallback_A": 0}, {"policy_id": "b2b-absent", "rules": []}])
def test_empty_rules_is_zero_trust(data, tool):
    ev = fp.evaluate(_policy(data), tool, {"relative_path": "notes/a.txt"})
    assert ev.A == 0
    assert ev.rule_id == "ZERO_TRUST_FALLBACK"


@pytest.mark.parametrize("tool", TOOLS)
def test_empty_rules_with_fallback_one_follows_the_owner(tool):
    ev = fp.evaluate(_policy({"policy_id": "b2b-1", "rules": [], "default_fallback_A": 1}), tool, {"relative_path": "notes/a.txt"})
    assert ev.A == 1
    assert ev.rule_id == "FALLBACK_ALLOW"  # the A agrees with TypeScript; the rule NAME differs (TypeScript says ZERO_TRUST_FALLBACK)
