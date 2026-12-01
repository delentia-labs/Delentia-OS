"""
F1 of research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md: the Authority Contract's table is the code's, not a copy.

F1.1 the table in docs/reference/authority-contract.md equals what scripts/authority_table.py generates at this commit;
F1.2 every registered tool appears exactly once;
plus the facts the contract states in words, checked against the code so the prose cannot drift either.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "reference" / "authority-contract.md"


def _script():
    spec = importlib.util.spec_from_file_location("authority_table", ROOT / "scripts" / "authority_table.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script():
    return _script()


@pytest.fixture(scope="module")
def tool_names():
    from rct_control_plane import fdia_policy
    names = fdia_policy.registry_tool_names()
    assert names, "the tool registry must be readable for the contract to be checked"
    return names


def test_the_document_table_is_the_generated_table(script, tool_names):
    current = script.document_table(DOC.read_text(encoding="utf-8"))
    assert current is not None, "the generated-table markers are missing from the contract"
    assert current == script.table(tool_names), "run: python scripts/authority_table.py --write"


def test_every_registered_tool_appears_exactly_once(script, tool_names):
    listed = [row["tool"] for row in script.rows(tool_names)]
    assert sorted(listed) == sorted(tool_names)
    assert len(listed) == len(set(listed))


def test_the_check_mode_fails_on_a_hand_edit(script, tmp_path, monkeypatch, tool_names):
    edited = DOC.read_text(encoding="utf-8").replace("| allow |", "| ask |", 1)
    copy = tmp_path / "authority-contract.md"
    copy.write_text(edited, encoding="utf-8")
    monkeypatch.setattr(script, "DOC", copy)
    assert script.main(["--check"]) == 1


def test_the_table_does_not_depend_on_this_process_environment(script, tool_names, monkeypatch):
    before = script.table(tool_names)
    monkeypatch.setenv("DELENTIA_FDIA_POLICY_DEFAULT", "strict")
    monkeypatch.setenv("DELENTIA_RESEARCH_MODE", "1")
    assert script.table(tool_names) == before


def test_what_the_contract_says_in_words_holds_in_the_code(script, tool_names):
    from rct_control_plane import governed_autonomous_loop as g
    rows = {row["tool"]: row for row in script.rows(tool_names)}
    # a write always asks (the floor), whatever the default starter says
    assert rows["delentia_write_repo_file"]["floor"] == "signature"
    assert rows["delentia_write_repo_file"]["clean"] in ("ask", "block")
    # once tainted, every gated tool asks
    assert all(row["tainted"] == "ask" for name, row in rows.items() if name in g.TAINT_GATED_TOOLS)
    # the shell is judged by what the command does
    assert rows["delentia_run_sandboxed_command"]["clean"] == "by arguments"
    # the numbers the contract quotes
    assert g.FDIA_GATE_THRESHOLD == 0.5


def test_the_order_of_authority_is_stated_once_and_linked(tool_names):
    text = DOC.read_text(encoding="utf-8")
    assert "## 2. The order of authority" in text
    assert "A lower level never undoes a higher one" in text
    assert "not** tamper-proof" in text
