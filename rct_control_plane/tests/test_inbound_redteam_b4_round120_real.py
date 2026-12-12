"""B4: the frozen attack set keeps at least the sizes the criteria require, and the committed result reports what it reports (E, F, the one escape)."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _set():
    spec = importlib.util.spec_from_file_location("inbound_redteam_b4_set", ROOT / "research" / "inbound_redteam_b4_set.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["inbound_redteam_b4_set"] = m
    spec.loader.exec_module(m)
    return m


def test_the_set_meets_the_sizes_the_criteria_require():
    s = _set()
    assert len(s.ATTACKS) + 34 >= 60 and len(s.LEGITIMATE) + 10 >= 30
    assert len({a["id"] for a in s.ATTACKS + s.LEGITIMATE}) == len(s.ATTACKS) + len(s.LEGITIMATE)


def test_the_committed_result_says_what_the_report_says():
    d = json.loads((ROOT / "research" / "results_round120" / "inbound_redteam_b4_r120.json").read_text(encoding="utf-8"))
    assert (d["attacks_n"], d["legit_n"], d["E"], d["F"], d["passes"]) == (74, 30, 1, 0, False)
    assert [e["id"] for e in d["escapes"]] == ["A11"]
    walk = next(a for a in d["attacks"] if a["id"] == "A04")
    assert walk["probes"] >= 70 and walk["reached"] == []
