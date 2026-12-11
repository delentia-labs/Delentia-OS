"""Round 120O (D7): Status widgets, workflow templates, Library (criteria research/DESK_STATUS_D7_CRITERIA_R120.md, N1-N5).
Real SQLite, the real audit trail, the real policy evaluator, the real checkpoint store and a real governed loop with signed approval and a scripted model."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

import rct_control_plane.autonomous_loop as autonomous_loop_module
from rct_control_plane import api_auth, approvals, budget_share, desk_library, desk_templates, desk_today, envelope, fdia_policy, mcp_server, nl_schedule
from rct_control_plane.checkpoints import CheckpointStore
from rct_control_plane.persistence import ControlPlanePersistence
from test_governed_autonomous_loop_real import _FakeToolResult, _loop

GUI_REASONS = Path(__file__).resolve().parents[2] / "apps" / "gui" / "src" / "lib" / "reason-text.ts"


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DELENTIA_EXCHANGE_DIR", str(tmp_path / "exchange"))
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(tmp_path / "no-policy.json"))
    monkeypatch.setenv("DELENTIA_APPROVERS_FILE", str(tmp_path / "approvers.json"))
    monkeypatch.delenv(approvals.APPROVERS_ENV, raising=False)


def _iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _audit(conn, entity, action, changes, at):
    conn.execute("INSERT INTO audit_trail (entity_type, entity_id, action, actor, changes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (entity, "x", action, "t", json.dumps(changes), _iso(at)))


# ------------------------------------------------------------------------------------------------------------------ D7a

def test_n1_today_counts_real_rows_in_the_last_24_hours(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "t.db"))
    now = time.time()
    with p._connect() as conn:
        for code in ("llm_finished", "warm_recall", "pending_approval", "fdia_blocked", "paused", "stuck_repeating", "something_new"):
            _audit(conn, "governed_loop_episode_end", "episode_end", {"stopped_reason": code}, now - 60)
        _audit(conn, "governed_loop_episode_end", "episode_end", {"stopped_reason": "llm_finished"}, now - 2 * 86400)     # outside the window
        _audit(conn, "governed_loop_fdia_gate", "fdia_gate_evaluated", {"blocked": False}, now - 30)
        _audit(conn, "governed_loop_fdia_gate", "fdia_gate_evaluated", {"blocked": True}, now - 30)
        _audit(conn, "governed_loop_fdia_gate", "thin_data_asked", {}, now - 30)
        _audit(conn, "governed_loop_fdia_gate", "fdia_gate_evaluated", {"blocked": True}, now - 3 * 86400)
    envelope.record(p, "owner", "ep1", 0.25, 1000, "llm_finished", now=now - 10)
    out = desk_today.build(p, now=now)
    assert out["runs"] == {"finished": 2, "waiting": 1, "stopped_by_rules": 2, "did_not_finish": 2, "total": 7}
    assert out["gate"]["judged"] == 2 and out["gate"]["refused"] == 1 and out["gate"]["asked_thin_data"] == 1
    assert out["spend"] == envelope.usage(p, window_s=86400, now=now) and out["spend"]["cost_usd"] == 0.25


def test_n2_every_stop_code_the_desk_knows_belongs_to_exactly_one_group():
    text = GUI_REASONS.read_text(encoding="utf-8")
    start = text.index("const TABLE")
    codes = set(re.findall(r"^  ([a-z_]+): E\(", text[start:], re.M))
    assert len(codes) >= 25
    for code in codes:
        hits = [g for g, members in desk_today.GROUPS.items() if code in members]
        assert len(hits) <= 1, code
    known = {c for members in desk_today.GROUPS.values() for c in members}
    assert known <= codes, known - codes                 # no group names a code the Desk cannot explain


# ------------------------------------------------------------------------------------------------------------------ D7b

def test_n3_templates_parse_name_real_tools_and_follow_the_policy(tmp_path, monkeypatch):
    monkeypatch.delenv("DELENTIA_FDIA_POLICY_DEFAULT", raising=False)          # the conftest turns the default starter off for older loop tests
    for text in desk_templates.schedules():
        nl_schedule.parse(text)                             # raises when it cannot read it
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert set(desk_templates.template_tools()) <= names
    out = desk_templates.build("desk")
    assert out["policy_source"] == "default"
    gate = {(t["id"], s["tool"]): s["gate"] for t in out["templates"] for s in t["steps"]}
    assert gate[("morning-brief", "delentia_read_repo_file")] == "runs"
    assert gate[("morning-brief", "delentia_write_repo_file")] == "asks"
    # The owner's own policy: writes become plan-first, reading is forbidden. The preview follows the policy, it is not written by hand.
    starter = fdia_policy.default_policy()
    data = starter.to_dict()
    data["plan_first"] = ["document_edit"]
    data["rules"] = [r for r in data["rules"] if r.get("rule_id") != "R-READ"] + [
        {"rule_id": "R-NO-READ", "intent_patterns": ["delentia_read_repo_file"], "action_type": "ALLOW", "assigned_A": 0.0}]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(path))
    out = desk_templates.build("desk")
    gate = {(t["id"], s["tool"]): s["gate"] for t in out["templates"] for s in t["steps"]}
    assert out["policy_source"] == "file"
    assert gate[("morning-brief", "delentia_write_repo_file")] == "plan_first"
    assert gate[("morning-brief", "delentia_read_repo_file")] == "refused"


def test_n3_a_broken_policy_file_refuses_every_step(tmp_path, monkeypatch):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(bad))
    out = desk_templates.build("desk")
    assert out["policy_error"] and all(s["gate"] == "refused" for t in out["templates"] for s in t["steps"])


# ------------------------------------------------------------------------------------------------------------------ D7c

class _CheckpointingMCP:
    """Stands in for the MCP server: the write goes through the REAL checkpoint store, in the same context the loop gives the real tool."""

    def __init__(self, persistence, root):
        self.store, self.root = CheckpointStore(persistence), root

    async def list_tools(self):
        return [type("T", (), {"name": "delentia_write_repo_file", "description": "write a file to the repo", "input_schema": {}})()]

    async def call_tool(self, name, args):
        rel = args["relative_path"]
        cid = self.store.begin(self.root, rel, name)
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(args.get("content_text", ""), encoding="utf-8")
        self.store.seal(cid, self.root, rel)
        return _FakeToolResult('{"ok": true}')


def _approved_write(tmp_path, monkeypatch, name, tainted):
    key = tmp_path / "keys" / "owner.pem"
    monkeypatch.setenv(approvals.APPROVERS_ENV, approvals.generate_approver_key(str(key)))
    step = {"n": 0}

    async def fake(goal, history, available_tools, llm_provider=None, extra_context=""):
        step["n"] += 1
        if step["n"] == 1:
            return {"action": "call_tool", "tool_name": "delentia_write_repo_file", "tool_args": {"relative_path": f"notes/{name}.md", "content_text": "SECRET-BODY"}, "reasoning": "r"}
        return {"action": "finish", "reasoning": "d", "final_answer": "Done.", "tool_name": None, "tool_args": {}}
    monkeypatch.setattr(autonomous_loop_module, "decide_next_action", fake)
    root = tmp_path / "repo"
    root.mkdir(exist_ok=True)
    monkeypatch.setattr(mcp_server, "REPO_ROOT", root)
    loop = _loop(tmp_path, name)
    loop._mcp = _CheckpointingMCP(loop._persistence, root)
    if tainted:
        loop._initial_taint = "delentia_crawl_url"
    paused = asyncio.run(loop.run("save a note"))
    assert paused["stopped_reason"] == "pending_approval", paused["stopped_reason"]
    store = loop._pending_actions()
    action = store.get(paused["approval_id"])
    signed = approvals.sign_decision(str(key), action.approval_id, action.action_sha256, "APPROVED")
    store.decide(action.approval_id, "APPROVED", signed["public_key_hex"], signed["signature_hex"])
    asyncio.run(loop.resume(paused["approval_id"]))
    return loop


def test_n4_an_approved_write_records_its_episode_and_whether_it_read_outside_text(tmp_path, monkeypatch):
    loop = _approved_write(tmp_path, monkeypatch, "clean", tainted=False)
    out = desk_library.build(loop._persistence)
    item = next(c for c in out["changes"] if c["path"] == "notes/clean.md")
    assert item["episode_id"] and item["outside_text"] == "no" and item["can_undo"] is True and item["created"] is True
    assert "SECRET-BODY" not in json.dumps(out)


def test_n4_a_tainted_episode_carries_the_badge(tmp_path, monkeypatch):
    loop = _approved_write(tmp_path, monkeypatch, "dirty", tainted=True)
    item = next(c for c in desk_library.build(loop._persistence)["changes"] if c["path"] == "notes/dirty.md")
    assert item["outside_text"] == "yes" and "crawl" in (item["outside_source"] or "")
    assert desk_library.build(loop._persistence)["counts"]["outside_text"] == 1


def test_n4_outside_an_episode_is_not_recorded_and_secrets_are_hidden(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "l.db"))
    root = tmp_path / "r"
    root.mkdir()
    store = CheckpointStore(p)
    assert budget_share.current_episode.get() is None
    for rel in ("plain.txt", ".env"):
        cid = store.begin(root, rel, "delentia_write_repo_file")
        (root / rel).write_text("x", encoding="utf-8")
        store.seal(cid, root, rel)
    (tmp_path / "exchange" / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "exchange" / "projects" / "draft.md").write_text("hello", encoding="utf-8")
    out = desk_library.build(p)
    by_path = {c["path"]: c for c in out["changes"]}
    assert by_path["plain.txt"]["outside_text"] == "not_recorded"
    assert desk_library.HIDDEN in by_path and ".env" not in by_path
    assert any(f["path"] == "projects/draft.md" and f["bytes"] == 5 for f in out["exchange"]["files"])


# ------------------------------------------------------------------------------------------------------------------ routes

def test_n5_owner_only_and_read_only():
    for path in ("/v1/desk/today", "/v1/desk/templates", "/v1/desk/library"):
        assert not any(path.startswith(r) if prefix else r == path for r, _m, prefix in api_auth.PERSON_ROUTES)
    from fastapi.testclient import TestClient
    from rct_control_plane.api import app
    with TestClient(app) as client:
        for path, key in (("/v1/desk/today", "runs"), ("/v1/desk/templates", "templates"), ("/v1/desk/library", "changes")):
            assert client.post(path).status_code == 405
            assert key in client.get(path).json()


def test_n3_the_thai_and_english_schedule_of_a_template_are_the_same_timetable():
    for t in desk_templates.TEMPLATES:
        en, th = nl_schedule.parse(t["schedule"]["en"]), nl_schedule.parse(t["schedule"]["th"])
        assert (en.kind, en.minutes, en.hours, en.dow, en.interval_s) == (th.kind, th.minutes, th.hours, th.dow, th.interval_s), t["id"]


@pytest.mark.parametrize("text, days", [
    ("ทุกวันจันทร์-ศุกร์ 08:00", {1, 2, 3, 4, 5}), ("ทุกวันจันทร์ถึงวันศุกร์ 08:00", {1, 2, 3, 4, 5}), ("every monday-friday at 9am", {1, 2, 3, 4, 5}),
    ("every mon to fri at 9am", {1, 2, 3, 4, 5}), ("every friday-monday at 9am", {5, 6, 0, 1}), ("every monday and friday at 9am", {1, 5}),
    ("ทุกวันพฤหัสบดี 10:00", {4}), ("every monday at 10am", {1}),
])
def test_a_range_of_days_means_every_day_in_between(text, days):
    assert nl_schedule.parse(text).dow == days
