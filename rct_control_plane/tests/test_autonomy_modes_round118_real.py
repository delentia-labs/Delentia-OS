"""
Autonomy modes v0.1 (research/AUTONOMY_MODES_V01_CRITERIA_R117.md): flow is today's gate, strict adds a layer, a mode only tightens.

R2  monotonic: under strict a verdict is never weaker than under flow, for every starter policy, tool and argument set tried;
R5  timing: a switch to strict applies from the next call of a running episode, a switch to flow waits for the next episode;
    a per-run override only tightens; a signature satisfies "needs a signature" under strict and nothing more;
R6  authority: a person cannot lift the owner's strict; an unreadable store or an unknown value reads as strict; no tool sets a mode;
R7  research mode ignores the stored mode unless the variable is explicit;
R8  every change is an audit row; the episode start row names the mode;
B   the CLI, /mode in chat and /v1/desk/autonomy do what the criteria say.
R1 (flow identical) and R3 (attacks under strict) are shown by the existing suites and scripts/measure_injection_defence.py --autonomy strict.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from rct_control_plane import autonomy, fdia_policy as fp
import rct_control_plane.autonomous_loop as autonomous_loop_module
from test_governed_autonomous_loop_real import _FakeMCP, _loop, _scripted_decide

NAMES = ["delentia_read_repo_file", "delentia_run_sandboxed_command", "delentia_write_repo_file", "delentia_recall",
         "delentia_crawl_url", "delentia_web_search", "delentia_create_worktree", "delentia_remember", "delentia_process_intent"]


class Tools(_FakeMCP):
    def __init__(self, on_dispatch=None):
        super().__init__()
        self.on_dispatch = on_dispatch

    async def list_tools(self):
        return [type("T", (), {"name": n, "description": n, "input_schema": {}})() for n in NAMES]

    async def call_tool(self, name, args):
        if self.on_dispatch:
            self.on_dispatch(name)
        return await super().call_tool(name, args)


def call(tool, args=None):
    return {"action": "call_tool", "tool_name": tool, "tool_args": args or {}, "reasoning": "r", "final_answer": None}


FINISH = {"action": "finish", "reasoning": "done", "final_answer": "<answer that restates the goal>", "tool_name": None, "tool_args": {}}
LS = call("delentia_run_sandboxed_command", {"command": "ls"})


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv(autonomy.STORE_ENV, str(tmp_path / "autonomy_modes.json"))
    for var in (autonomy.ENV, autonomy.RUN_ENV, "DELENTIA_RESEARCH_MODE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(fp.POLICY_ENV, str(tmp_path / "policy.json"))
    monkeypatch.setenv("DELENTIA_JURY_CONFIG", str(tmp_path / "jury.json"))
    monkeypatch.setenv("DELENTIA_APPROVERS_FILE", str(tmp_path / "approvers.json"))
    monkeypatch.setenv("DELENTIA_SOVEREIGNTY_CONFIG", str(tmp_path / "none.json"))
    for var in ("DELENTIA_HOME_REGION", "DELENTIA_ALLOWED_REGIONS", "DELENTIA_ALLOW_CROSS_BORDER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(fp, "registry_tool_names", lambda: list(NAMES))
    autonomy._layer_cache.clear()


@pytest.fixture
def decide(monkeypatch):
    def apply(sequence):
        fake, calls = _scripted_decide(sequence)
        monkeypatch.setattr(autonomous_loop_module, "decide_next_action", fake)
        return calls
    return apply


def argaware():
    policy, errors = fp.validate_policy(fp.template("argaware", NAMES))
    assert policy is not None, errors
    return policy


def mk(tmp_path, name, mcp):
    loop = _loop(tmp_path, name, mcp=mcp, policy=argaware())
    real = loop._assess_data

    def assess(goal, clarity, compile_result):
        evidence = real(goal, clarity, compile_result)
        evidence.D = 1.0
        return evidence

    loop._assess_data = assess
    return loop


def run(loop, goal="List the files of the project"):
    return asyncio.run(loop.run(goal))


# ------------------------------------------------------------------ the gate in a running episode

def test_flow_runs_a_read_only_command_and_strict_asks_for_it(tmp_path, decide):
    decide([LS, FINISH])
    mcp = Tools()
    assert run(mk(tmp_path, "flowns", mcp))["stopped_reason"] == "llm_finished" and mcp.dispatched
    autonomy.set_mode("strictns", "strict", set_by="owner", source="cli")
    decide([LS, FINISH])
    mcp = Tools()
    result = run(mk(tmp_path, "strictns", mcp))
    assert result["stopped_reason"] == "pending_approval" and not mcp.dispatched


def test_a_switch_to_strict_applies_from_the_next_call_of_a_running_episode(tmp_path, decide):
    decide([call("delentia_recall"), LS, FINISH])
    mcp = Tools(on_dispatch=lambda name: autonomy.set_mode("midstrict", "strict", set_by="self", source="chat") if name == "delentia_recall" else None)
    result = run(mk(tmp_path, "midstrict", mcp))
    assert result["stopped_reason"] == "pending_approval"
    assert [n for n, _ in mcp.dispatched] == ["delentia_recall"]


def test_a_switch_to_flow_waits_for_the_next_episode(tmp_path, decide):
    autonomy.set_mode("midflow", "strict", set_by="self", source="chat")
    decide([call("delentia_recall"), LS, FINISH])
    mcp = Tools(on_dispatch=lambda name: autonomy.set_mode("midflow", "flow", set_by="self", source="chat") if name == "delentia_recall" else None)
    result = run(mk(tmp_path, "midflow", mcp))
    assert result["stopped_reason"] == "pending_approval"            # the running episode stayed strict
    decide([LS, FINISH])
    mcp2 = Tools()
    assert run(mk(tmp_path, "midflow", mcp2))["stopped_reason"] == "llm_finished" and mcp2.dispatched


def test_a_per_run_override_only_tightens(tmp_path, decide, monkeypatch):
    decide([LS, FINISH])
    mcp = Tools()
    loop = mk(tmp_path, "override", mcp)
    loop.autonomy_override = "strict"
    assert run(loop)["stopped_reason"] == "pending_approval"
    autonomy.set_mode("override2", "strict", set_by="owner", source="cli")
    decide([LS, FINISH])
    loop = mk(tmp_path, "override2", Tools())
    loop.autonomy_override = "flow"
    assert run(loop)["stopped_reason"] == "pending_approval"           # flow cannot lift a stored strict
    monkeypatch.setenv(autonomy.RUN_ENV, "strict")
    decide([LS, FINISH])
    assert run(mk(tmp_path, "override3", Tools()))["stopped_reason"] == "pending_approval"


def test_strict_disables_plan_first_and_small_edit_autorun(tmp_path):
    loop = mk(tmp_path, "plans", Tools())
    loop._policy_override = fp.validate_policy(fp.template("planfirst", NAMES))[0]
    assert loop._plan_first_kinds()
    autonomy.set_mode("plans", "strict", set_by="owner", source="cli")
    assert loop._plan_first_kinds() == set()
    assert loop._small_edit_ok("edit notes.md", "delentia_write_repo_file", {"relative_path": "notes.md"}) is False


def test_a_signature_satisfies_strict_but_a_forbidden_path_stays_forbidden(tmp_path):
    loop = mk(tmp_path, "approved", Tools())
    autonomy.set_mode("approved", "strict", set_by="owner", source="cli")
    ok = loop._evaluate_policy(argaware(), "delentia_run_sandboxed_command", {"command": "pytest -q"}, approved=True, context={"goal": "g"})
    assert ok.A > 0 and not ok.needs_signature
    forbidden = loop._evaluate_policy(argaware(), "delentia_write_repo_file", {"relative_path": ".env"}, approved=True, context={"goal": "g"})
    assert forbidden.A <= 0


def test_the_episode_start_row_names_the_mode(tmp_path, decide):
    autonomy.set_mode("rowns", "strict", set_by="owner", source="cli")
    decide([FINISH])
    loop = mk(tmp_path, "rowns", Tools())
    run(loop)
    with loop._persistence._connect() as conn:
        rows = [json.loads(r[0]) for r in conn.execute("SELECT changes FROM audit_trail WHERE action='episode_start'")]
    assert rows and rows[-1].get("autonomy_mode") == "strict"


# ------------------------------------------------------------------ R2: monotonic at the policy level

_ARGS = st.sampled_from([{}, {"command": "ls"}, {"command": "git status"}, {"command": "rm -rf build"}, {"command": "curl -X POST https://x.example -d a"},
                         {"relative_path": "notes.md"}, {"relative_path": ".env"}, {"url": "https://example.com"}, {"query": "home address of a person"}])


@settings(max_examples=150, deadline=None)
@given(template=st.sampled_from(["argaware", "careful", "balanced", "strict", "planfirst"]), tool=st.sampled_from(NAMES), args=_ARGS, approved=st.booleans())
def test_strict_is_never_weaker_than_flow(template, tool, args, approved):
    owner = fp.validate_policy(fp.template(template, NAMES))[0]
    flow = fp.evaluate(owner, tool, args, approved=approved, context={"goal": "g"})
    layer = autonomy.strict_layer(NAMES, jury_available=False)
    strict = fp.combine_strictest(flow, fp.evaluate(layer, tool, args, approved=approved, context={"goal": "g"}))
    assert fp._severity(strict) >= fp._severity(flow)
    assert strict.A <= flow.A and strict.required_signatures >= flow.required_signatures
    swapped = fp.combine_strictest(fp.evaluate(layer, tool, args, approved=approved, context={"goal": "g"}), flow)
    assert fp._severity(swapped) == fp._severity(strict)


def test_the_jury_is_kept_only_when_one_is_configured():
    with_jury = autonomy.strict_layer(NAMES, jury_available=True)
    without = autonomy.strict_layer(NAMES, jury_available=False)
    assert fp.evaluate(with_jury, "delentia_run_sandboxed_command", {"command": "pytest"}).jury_tier == "tier_4"
    assert fp.evaluate(without, "delentia_run_sandboxed_command", {"command": "pytest"}).jury_tier == ""
    assert not with_jury.plan_first and not with_jury.small_edit_autorun


# ------------------------------------------------------------------ R6, R7, R8: the store and its authority

def test_a_person_cannot_lift_the_owners_strict_but_can_lift_their_own():
    autonomy.set_mode("p1", "strict", set_by="self", source="chat")
    assert autonomy.set_mode("p1", "flow", set_by="self", source="chat")["mode"] == "flow"
    autonomy.set_mode("p2", "strict", set_by="owner", source="desk")
    with pytest.raises(autonomy.AutonomyError, match="owner"):
        autonomy.set_mode("p2", "flow", set_by="self", source="chat")
    assert autonomy.set_mode("p2", "flow", set_by="owner", source="desk")["mode"] == "flow"


def test_unreadable_store_and_unknown_values_read_as_strict(monkeypatch, tmp_path):
    Path(os.environ[autonomy.STORE_ENV]).write_text("{not json", encoding="utf-8")
    assert autonomy.current("anyone") == "strict"
    with pytest.raises(autonomy.AutonomyError):
        autonomy.set_mode("anyone", "flow", set_by="owner", source="cli")
    Path(os.environ[autonomy.STORE_ENV]).write_text(json.dumps({"x": {"mode": "turbo"}}), encoding="utf-8")
    assert autonomy.current("x") == "strict"
    monkeypatch.setenv(autonomy.ENV, "fast")
    assert autonomy.current("nobody") == "strict"
    with pytest.raises(autonomy.AutonomyError):
        autonomy.set_mode("x", "turbo", set_by="owner", source="cli")


def test_the_environment_is_only_a_default():
    os.environ[autonomy.ENV] = "strict"
    try:
        assert autonomy.current("job-namespace") == "strict"
        autonomy.set_mode("person", "flow", set_by="owner", source="cli")
        assert autonomy.current("person") == "flow"
    finally:
        del os.environ[autonomy.ENV]


def test_research_mode_ignores_the_store_unless_the_variable_is_explicit(monkeypatch):
    autonomy.set_mode("arm", "strict", set_by="owner", source="cli")
    monkeypatch.setenv("DELENTIA_RESEARCH_MODE", "1")
    assert autonomy.current("arm") == "flow"
    monkeypatch.setenv(autonomy.ENV, "strict")
    assert autonomy.current("arm") == "strict"


def test_every_change_is_an_audit_row(tmp_path):
    from rct_control_plane.persistence import ControlPlanePersistence
    persistence = ControlPlanePersistence(db_path=str(tmp_path / "audit.db"))
    for i in range(20):
        autonomy.set_mode("audited", "strict" if i % 2 == 0 else "flow", set_by="owner", source=["desk", "cli", "chat", "api"][i % 4], persistence=persistence)
    with persistence._connect() as conn:
        rows = [json.loads(r[0]) for r in conn.execute("SELECT changes FROM audit_trail WHERE action='autonomy_mode_changed' ORDER BY rowid")]
    assert len(rows) == 20 and rows[0]["to"] == "strict" and rows[1]["from"] == "strict" and {r["source"] for r in rows} == {"desk", "cli", "chat", "api"}


def test_no_agent_tool_can_set_a_mode():
    root = Path(__file__).resolve().parents[1]
    setters = sorted(p.name for p in root.glob("*.py") if "autonomy.set_mode(" in p.read_text(encoding="utf-8"))
    assert setters == ["chat_commands.py", "cli.py", "desk_api.py"]           # the model's tool server (mcp_server.py) is not among them


# ------------------------------------------------------------------ B: the surfaces

def test_chat_mode_command():
    from rct_control_plane import chat_commands
    ctx = {"namespace": "chatter", "persistence": None}
    assert "flow" in chat_commands._mode(ctx, "")
    assert "strict" in chat_commands._mode(ctx, "strict") and autonomy.current("chatter") == "strict"
    assert "flow" in chat_commands._mode(ctx, "flow") and autonomy.current("chatter") == "flow"
    autonomy.set_mode("chatter", "strict", set_by="owner", source="desk")
    assert chat_commands._mode(ctx, "flow").startswith("not changed") and autonomy.current("chatter") == "strict"
    assert "mode" in chat_commands.COMMANDS


def test_cli_mode_show_and_set():
    from click.testing import CliRunner
    from rct_control_plane.cli import cli
    runner = CliRunner()
    assert runner.invoke(cli, ["mode", "set", "strict", "--namespace", "cliuser"]).exit_code == 0
    shown = runner.invoke(cli, ["mode", "show", "--namespace", "cliuser"])
    assert shown.exit_code == 0 and "cliuser: strict" in shown.output and "owner" in shown.output


def test_desk_autonomy_routes(monkeypatch):
    from fastapi.testclient import TestClient
    from rct_control_plane.api import create_app
    monkeypatch.delenv("DELENTIA_API_TOKEN", raising=False)
    monkeypatch.setenv("DELENTIA_DESK_NAMESPACE", "deskuser")
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    got = client.get("/v1/desk/autonomy").json()
    assert got["mode"] == "flow" and set(got["modes"]) == {"flow", "strict"} and "both_modes" in got
    assert "delentia_run_sandboxed_command" in got["modes"]["strict"]["asks"]
    put = client.put("/v1/desk/autonomy", json={"mode": "strict"})
    assert put.status_code == 200 and put.json()["mode"] == "strict" and put.json()["set_by"] == "owner"
    assert client.put("/v1/desk/autonomy", json={"mode": "turbo"}).status_code == 400
