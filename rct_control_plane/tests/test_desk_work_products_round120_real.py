"""Round 120O (D4): work products in the Desk stream (criteria research/DESK_PRODUCTS_D4_CRITERIA_R120.md, P1-P2). Pure function + a real governed episode."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json

import rct_control_plane.autonomous_loop as autonomous_loop_module
from rct_control_plane.desk_agent_stream import agent_events, work_product
from test_governed_autonomous_loop_real import _FakeMCP, _loop

BODY = "a private body that must never travel in an event"


def test_p1_a_proposed_write_names_the_path_and_size_but_not_the_content():
    p = work_product("delentia_write_repo_file", {"relative_path": "docs/a.md", "content_text": BODY}, {"pending_approval": True}, "pending")
    assert p == {"kind": "file", "tool": "delentia_write_repo_file", "state": "proposed", "path": "docs/a.md", "chars": len(BODY)}
    assert BODY not in json.dumps(p)


def test_p1_a_written_file_reports_bytes_and_its_checkpoint():
    p = work_product("delentia_write_repo_file", {"relative_path": "a.md", "content_text": "x"}, {"path": "a.md", "written_bytes": 1, "checkpoint": "cp-1"}, "tool")
    assert p is not None and p["state"] == "written" and p["bytes"] == 1 and p["checkpoint"] is True


def test_p1_a_patch_counts_lines_and_a_secret_path_is_hidden():
    p = work_product("delentia_patch_repo_file", {"relative_path": "src/x.py", "old_text": "a\nb", "new_text": "a\nb\nc"}, {"pending_approval": True}, "pending")
    assert p is not None and (p["lines_removed"], p["lines_added"]) == (2, 3)
    s = work_product("delentia_write_repo_file", {"relative_path": ".env", "content_text": "K=1"}, {"pending_approval": True}, "pending")
    assert s is not None and s["path"] == "[hidden]"


def test_p1_a_message_carries_recipients_and_subject_never_the_body():
    p = work_product("delentia_send_email", {"to": ["ana@example.org"], "subject": "Quote", "body": BODY}, {"pending_approval": True}, "pending")
    assert p == {"kind": "message", "tool": "delentia_send_email", "state": "proposed", "to": ["ana@example.org"], "subject": "Quote"}
    assert BODY not in json.dumps(p)


def test_p1_exchange_and_media():
    e = work_product("delentia_save_exchange_file", {"category": "reports", "filename": "q.md", "content_text": "x"}, {"pending_approval": True}, "pending")
    assert e is not None and e["kind"] == "exchange" and e["path"] == "reports/q.md"
    m = work_product("delentia_speak", {"text": "hi"}, {"path": "scratch/hi.wav"}, "tool")
    assert m == {"kind": "media", "tool": "delentia_speak", "state": "written", "path": "scratch/hi.wav"}


def test_p1_reads_blocks_and_failures_make_nothing():
    assert work_product("delentia_read_repo_file", {"relative_path": "a"}, {"content": "x"}, "tool") is None
    assert work_product("delentia_write_repo_file", {"relative_path": "a"}, {"fdia_blocked": True}, "blocked") is None
    assert work_product("delentia_write_repo_file", {"relative_path": "a", "content_text": "x"}, {"error": "denied"}, "tool") is None
    assert work_product(None, {}, None, "finish") is None


def test_p2_a_real_episode_streams_a_proposed_product(tmp_path, monkeypatch):
    calls = {"n": 0}

    async def fake(goal, history, available_tools, llm_provider=None, extra_context=""):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"action": "call_tool", "tool_name": "delentia_write_repo_file",
                    "tool_args": {"relative_path": "docs/x.md", "content_text": BODY}, "reasoning": "write it"}
        return {"action": "finish", "reasoning": "done", "final_answer": "done", "tool_name": None, "tool_args": {}}
    monkeypatch.setattr(autonomous_loop_module, "decide_next_action", fake)

    def factory(kernel, namespace, **kwargs):
        return _loop(tmp_path, "products", mcp=_FakeMCP())

    async def run():
        return [e async for e in agent_events("write a note", kernel=None, namespace="desk-test", loop_factory=factory, structured=True)]
    events = asyncio.run(run())
    steps = [e["data"] for e in events if e["type"] == "step"]
    products = [s["product"] for s in steps if s.get("product")]
    assert products and products[0]["state"] == "proposed" and products[0]["path"] == "docs/x.md"
    assert BODY not in json.dumps(products)
