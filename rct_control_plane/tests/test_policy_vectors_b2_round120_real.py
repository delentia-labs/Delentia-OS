"""B2 (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): the Python engine gives the intended verdict on every shared policy vector, the file is the one
the generator writes, and the generator's spec is not tuned to the Python engine (the spec is a separate, short function)."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _mod():
    spec = importlib.util.spec_from_file_location("policy_vectors", ROOT / "research" / "policy_vectors.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["policy_vectors"] = m
    spec.loader.exec_module(m)
    return m


def test_the_committed_vectors_are_what_the_generator_writes():
    m = _mod()
    committed = json.loads((ROOT / "contracts" / "policy_vectors.v1.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(m.generate()))


def test_the_vectors_are_the_same_bytes_as_in_delentia_mcp():
    import hashlib
    # pinned on both sides: delentia-mcp ecosystem/tests/policy_vectors_contract.test.mjs checks the TypeScript engine against the same bytes
    assert hashlib.sha256((ROOT / "contracts" / "policy_vectors.v1.json").read_bytes()).hexdigest() == "cab97921b71139d82d79f7d5b5d25f80a59f737433226f406720f61cabd3b341"


def test_at_least_300_shared_cases_and_every_verdict_occurs():
    body = _mod().generate()
    shared = [c for c in body["cases"] if c["kind"] in body["shared_kinds"]]
    assert len(shared) >= 300
    assert {c["expected"] for c in shared} == {"allow", "ask", "refuse"}


def test_the_python_engine_agrees_with_every_case():
    m = _mod()
    body = m.generate()
    wrong = [(c["id"], c["expected"], m.python_verdict(c)) for c in body["cases"] if m.python_verdict(c) != c["expected"]]
    assert wrong == []


def test_the_spec_refuses_a_forbidden_pattern_even_when_an_allow_rule_matches():
    m = _mod()
    pol = {"rules": [{"rule_id": "R", "intent_patterns": ["read_*"], "action_type": "ALLOW"}], "blocked_action_patterns": ["*drop*"], "default_fallback_A": 0}
    assert m.spec(pol, "read_drop_table", "src/app.py", "developer") == "refuse"
    assert m.spec(pol, "read_file", "src/app.py", "developer") == "allow"
