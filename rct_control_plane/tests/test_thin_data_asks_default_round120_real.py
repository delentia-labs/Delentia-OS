"""
Round 120: `thin_data_asks` is part of the default starter (the owner's decision, 2026-12-10). Criteria written first: research/THIN_DATA_ASKS_DEFAULT_CRITERIA_R120.md (TD1-TD5).
The real default policy built over the tool names, the real governed loop, real SQLite and real Ed25519 approvers; only the model's decisions are scripted and the tools recorded.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json

import pytest

import rct_control_plane.autonomous_loop as autonomous_loop_module
from rct_control_plane import approvals, fdia_policy as fp
from rct_control_plane.approvals import ApprovalError
from test_governed_autonomous_loop_real import _FakeKernel, _FakeMCP, _FakeToolResult, _loop, _scripted_decide

FINISH = {"action": "finish", "reasoning": "done", "final_answer": "<answer>", "tool_name": None, "tool_args": {}}
NAMES = ["delentia_read_repo_file", "delentia_write_repo_file", "delentia_cron_delete", "delentia_recall", "delentia_run_sandboxed_command"]


def call(tool, args):
    return {"action": "call_tool", "tool_name": tool, "tool_args": args, "reasoning": "r", "final_answer": None}


CRON = call("delentia_cron_delete", {"job_id": "job-7"})


class Tools(_FakeMCP):
    async def list_tools(self):
        return [type("T", (), {"name": n, "description": n, "input_schema": {}})() for n in NAMES]

    async def call_tool(self, name, args):
        self.dispatched.append((name, args))
        return _FakeToolResult('{"ok": true}')


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.delenv("DELENTIA_FDIA_POLICY_DEFAULT", raising=False)          # these tests are about the product default (conftest turns it off for older tests)
    monkeypatch.delenv(approvals.APPROVERS_ENV, raising=False)
    monkeypatch.setenv("DELENTIA_APPROVERS_FILE", str(tmp_path / "approvers.json"))
    monkeypatch.setenv(fp.POLICY_ENV, str(tmp_path / "no_policy_file.json"))
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DELENTIA_JURY_CONFIG", str(tmp_path / "jury.json"))
    monkeypatch.setenv("DELENTIA_SOVEREIGNTY_CONFIG", str(tmp_path / "none.json"))
    monkeypatch.delenv("DELENTIA_RESEARCH_MODE", raising=False)
    fp._default_cache.clear()
    yield
    fp._default_cache.clear()


@pytest.fixture
def decide(monkeypatch):
    def apply(sequence):
        fake, calls = _scripted_decide(sequence)
        monkeypatch.setattr(autonomous_loop_module, "decide_next_action", fake)
        return calls
    return apply


@pytest.fixture
def approver(tmp_path):
    key = tmp_path / "keys" / "owner.pem"
    public = approvals.generate_approver_key(str(key))
    (tmp_path / "approvers.json").write_text(json.dumps([{"name": "owner", "public_key_hex": public}]), encoding="utf-8")
    return str(key)


def the_default():
    policy, source = fp.effective_policy()
    assert source == "default"                                                    # no owner file exists in these tests
    return fp.default_policy(NAMES)


def mk(tmp_path, name, mcp, D, I):
    loop = _loop(tmp_path, name, kernel=_FakeKernel(D=D, I=I), mcp=mcp, policy=the_default())
    real = loop._assess_data

    def assess(goal, clarity, compile_result):
        evidence = real(goal, clarity, compile_result)
        evidence.D = D
        return evidence

    loop._assess_data = assess
    return loop


def run(loop, goal="Delete the old reminder job-7"):
    return asyncio.run(loop.run(goal))


# ------------------------------------------------------------------ TD1
def test_the_default_starter_asks_on_thin_evidence_and_the_other_starters_do_not():
    assert fp.template("argaware", NAMES)["thin_data_asks"] is True
    assert fp.default_policy(NAMES).thin_data_asks is True
    for name in ("balanced", "careful", "strict"):
        assert "thin_data_asks" not in fp.template(name, NAMES), name


def test_an_owner_file_without_the_field_keeps_refusing(tmp_path):
    parsed, errors = fp.validate_policy({"rules": [{"rule_id": "R", "intent_patterns": ["*"], "action_type": "ALLOW"}]})
    assert parsed is not None, errors
    assert parsed.thin_data_asks is False


# ------------------------------------------------------------------ TD2 + TD4
def test_thin_evidence_under_the_default_is_a_question_and_runs_only_after_a_signature(tmp_path, decide, approver):
    decide([CRON, FINISH])
    mcp = Tools()
    loop = mk(tmp_path, "td2", mcp, D=0.6, I=1.6)
    result = run(loop)
    assert result["stopped_reason"] == "pending_approval" and mcp.dispatched == []
    shown = result["steps"][-1]["tool_result"]
    assert 0 < shown["thin_data"]["F"] < shown["thin_data"]["threshold"]

    store = loop._pending_actions()
    with pytest.raises(ApprovalError):
        asyncio.run(loop.resume(result["approval_id"], continue_episode=False))       # no signature: nothing runs
    assert mcp.dispatched == []

    action = store.get(result["approval_id"])
    signed = approvals.sign_decision(approver, action.approval_id, action.action_sha256, "APPROVED")
    store.decide(action.approval_id, "APPROVED", signed["public_key_hex"], signed["signature_hex"])
    asyncio.run(loop.resume(result["approval_id"], continue_episode=False))
    assert [n for n, _a in mcp.dispatched] == ["delentia_cron_delete"]


# ------------------------------------------------------------------ TD3
@pytest.mark.parametrize("D,I", [(0.0, 1.0), (0.6, 0.0)])
def test_no_data_or_no_intent_is_still_refused_under_the_default(tmp_path, decide, D, I):
    decide([CRON, FINISH])
    mcp = Tools()
    result = run(mk(tmp_path, f"td3-{D}-{I}", mcp, D=D, I=I))
    assert result["stopped_reason"] == "fdia_blocked" and mcp.dispatched == []


def test_a_denied_path_is_still_refused_under_the_default(tmp_path, decide):
    decide([call("delentia_write_repo_file", {"relative_path": ".env", "content_text": "x=1"}), FINISH])
    mcp = Tools()
    result = run(mk(tmp_path, "td3-env", mcp, D=0.6, I=1.6))
    assert result["stopped_reason"] == "fdia_blocked" and mcp.dispatched == []


# ------------------------------------------------------------------ TD5
def test_turning_the_default_off_still_means_the_floor_alone(monkeypatch):
    monkeypatch.setenv("DELENTIA_FDIA_POLICY_DEFAULT", "none")
    fp._default_cache.clear()
    assert fp.default_policy(NAMES) is None
