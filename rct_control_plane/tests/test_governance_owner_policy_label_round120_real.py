"""Round 120P (audit item 3.4 of Round 120): the Governance row for A says ON whenever a policy judges tool calls, as the loop does."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import sqlite3

from rct_control_plane import fdia_policy, governance_view
from rct_control_plane.persistence import ControlPlanePersistence


def _row(tmp_path):
    db = tmp_path / "g.db"
    ControlPlanePersistence(db_path=str(db))
    with sqlite3.connect(db) as conn:
        controls, _gaps = governance_view._controls(conn)
    return next(c for c in controls if c["id"] == "owner_policy")


def test_the_default_starter_judging_reads_on_and_names_itself(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(tmp_path / "none.json"))
    monkeypatch.delenv("DELENTIA_FDIA_POLICY_DEFAULT", raising=False)
    policy, source = fdia_policy.effective_policy()
    assert policy is not None and source == "default"
    row = _row(tmp_path)
    assert row["on"] is True and "default starter" in row["detail"]


def test_the_owners_file_reads_on(tmp_path, monkeypatch):
    path = tmp_path / "policy.json"
    monkeypatch.delenv("DELENTIA_FDIA_POLICY_DEFAULT", raising=False)
    path.write_text(fdia_policy.default_policy().to_json() if hasattr(fdia_policy.default_policy(), "to_json")
                    else __import__("json").dumps(fdia_policy.default_policy().to_dict()), encoding="utf-8")
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(path))
    assert _row(tmp_path)["on"] is True


def test_no_policy_at_all_reads_off(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(tmp_path / "none.json"))
    monkeypatch.setenv("DELENTIA_FDIA_POLICY_DEFAULT", "none")
    assert _row(tmp_path)["on"] is False
