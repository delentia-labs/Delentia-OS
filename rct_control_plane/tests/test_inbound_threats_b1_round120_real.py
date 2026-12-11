"""B1 (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): the inbound threat map names only tests that exist, and the rendered file is current."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _mod():
    spec = importlib.util.spec_from_file_location("inbound_threats", ROOT / "research" / "inbound_threats.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["inbound_threats"] = m
    spec.loader.exec_module(m)
    return m


def test_every_named_test_exists_and_every_guarded_row_has_one():
    assert _mod().missing_tests() == []


def test_the_committed_map_is_current():
    m = _mod()
    committed = (ROOT / "research" / "INBOUND_THREATS.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert committed == m.render()


def test_every_door_of_the_criteria_is_listed():
    doors = " ".join(d["door"] for d in _mod().DOORS).lower()
    for word in ("http api", "websocket", "/mcp", "webhook", "chat", "text the agent reads", "external mcp", "subagent", "guard", "signed inbound"):
        assert word in doors, word


def test_the_known_gaps_stay_labelled_until_they_are_built():
    m = _mod()
    gaps = [t["reason"] for d in m.DOORS for t in d["threats"] if t["stops"] == m.NOT_GUARDED]
    assert any("G1" in r for r in gaps) and any("G2" in r for r in gaps)


def test_a_missing_test_is_caught(monkeypatch):
    m = _mod()
    monkeypatch.setattr(m, "DOORS", [{"door": "x", "who": "y", "threats": [{"attack": "a", "stops": "s", "tests": ["test_api_auth_real.py::no_such_test"]}]}])
    assert m.missing_tests() == ["test_api_auth_real.py::no_such_test"]
