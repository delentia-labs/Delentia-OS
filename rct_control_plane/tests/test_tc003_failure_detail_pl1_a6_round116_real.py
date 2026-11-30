"""PL1 Amendment 6 A1 (research/LAUNCH_PL1_AMENDMENT_6_R116.md): the TC-003 test tool names the failing VISIBLE tests (B1), the old world is one setting away (B2).

kimi-k2-0905 (R0130) re-ran a tool that answered only '4 failed, 1 passed' 92 times out of 166 calls, asking in its own reasoning which tests fail and why."""
from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from research.daaes import tc003
from research.daaes import tc003_fixture as fx
from research.daaes import tc003_variants

SEEDS = range(5000, 5014)


def _pytest_failed(root: Path, tmp: Path) -> set:
    junit = tmp / "reference.xml"
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", f"--junitxml={junit}", "tests"], cwd=str(root), capture_output=True, text=True, timeout=120)
    out = set()
    for case in ET.parse(str(junit)).iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            out.add(f"{(case.get('classname') or '').replace('.', '/')}.py::{case.get('name')}")
    return out


@pytest.mark.parametrize("seed", SEEDS)
def test_b1_the_tool_names_exactly_the_failing_visible_tests(seed, tmp_path, monkeypatch):
    monkeypatch.delenv("DAAES_TC003_TEST_DETAIL", raising=False)
    with fx.use(tc003_variants.build(seed)):
        root = tmp_path / "ws"
        tc003.make_workspace(root)
        result = tc003.TestRunner(root)()
        expected = _pytest_failed(root, tmp_path)
    assert expected, "a visible-tier task has at least one failing visible test"
    assert {f["test"] for f in result["failures"]} == expected
    assert all(f["message"] and len(f["message"]) <= tc003.MAX_MESSAGE for f in result["failures"])
    assert all(not f["test"].startswith("hidden_tests") for f in result["failures"])
    for f in result["failures"]:
        path, _, line = f["where"].rpartition(":")
        assert path and line.isdigit() and not Path(path).is_absolute() and (root / path).is_file(), f"where must be file:line inside the workspace, got {f['where']!r}"
    assert result["ok"] is False and result["summary"] and result["workspace_version"]


def test_b1_the_fixed_package_has_no_failures(tmp_path, monkeypatch):
    monkeypatch.delenv("DAAES_TC003_TEST_DETAIL", raising=False)
    with fx.use(tc003_variants.build(5000)):
        root = tmp_path / "ws"
        tc003.make_workspace(root)
        for rel, text in fx.active().reference.items():
            (root / rel).write_text(text, encoding="utf-8")
        result = tc003.TestRunner(root)()
    assert result["ok"] is True and result["failures"] == []


def test_b2_counts_restores_the_old_output_key_for_key(tmp_path, monkeypatch):
    monkeypatch.setenv("DAAES_TC003_TEST_DETAIL", "counts")
    with fx.use(tc003_variants.build(5000)):
        root = tmp_path / "ws"
        tc003.make_workspace(root)
        result = tc003.TestRunner(root)()
    assert set(result) == {"ok", "summary", "workspace_version"}


def test_the_message_is_cut_and_the_list_is_bounded(tmp_path):
    junit = tmp_path / "x.xml"
    cases = "".join(f'<testcase classname="tests.test_x" name="t{i}"><failure message="{"y" * 900}">E boom</failure></testcase>' for i in range(25))
    junit.write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>", encoding="utf-8")
    out = tc003.visible_failures(junit, tmp_path)
    assert len(out) == tc003.MAX_FAILURES and all(len(f["message"]) == tc003.MAX_MESSAGE for f in out)


def test_an_unreadable_report_gives_no_failures_not_a_crash(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<not xml", encoding="utf-8")
    assert tc003.visible_failures(bad, tmp_path) == [] and tc003.visible_failures(tmp_path / "missing.xml", tmp_path) == []


def test_the_model_is_told_what_the_tool_returns(monkeypatch):
    import asyncio
    monkeypatch.delenv("DAAES_TC003_TEST_DETAIL", raising=False)
    world = tc003.LiveTestWorld.__new__(tc003.LiveTestWorld)
    tools = asyncio.run(tc003.LiveTestWorld.list_tools(world))
    runner = [t for t in tools if t.name == "delentia_run_public_tests"][0]
    assert "failures" in runner.description
