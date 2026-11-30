"""PL1 Amendment 6 A2 / B4-B5 (research/LAUNCH_PL1_AMENDMENT_6_R116.md): an opt-in reply allowance for the decision call.

deepseek-v4-flash (R0129) stopped at exactly 2,048 tokens 27 times in 175 calls and the one retry at exactly 4,096; six runs ended parse_error with an empty reply."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import asyncio
import json
from typing import List, Optional

import pytest

from rct_control_plane import autonomous_loop
from rct_control_plane.autonomous_loop import decide_next_action
from rct_control_plane.llm_provider import LLMProvider

TOOLS = [{"name": "delentia_read_repo_file", "description": "read a file", "input_schema": {"type": "object", "properties": {"relative_path": {"type": "string"}}}}]
GOOD = json.dumps({"action": "call_tool", "tool_name": "delentia_read_repo_file", "tool_args": {"relative_path": "a.md"}, "reasoning": "read it"})
CUT = '{"action": "call_tool", "tool_name": "delentia_read'


class Recording(LLMProvider):
    model = "scripted/recording"

    def __init__(self, replies: List[str]) -> None:
        self.queue = list(replies)
        self.calls: List[dict] = []

    async def complete(self, prompt: str, system_prompt: Optional[str] = None, temperature: float = 0.7, max_tokens: int = 2048, json_mode: bool = False) -> str:
        self.calls.append({"max_tokens": max_tokens})
        return self.queue.pop(0)


def run(provider):
    return asyncio.run(decide_next_action("read a.md", [], TOOLS, llm_provider=provider))


def test_b4_unset_sends_exactly_todays_calls(monkeypatch):
    monkeypatch.delenv("DELENTIA_DECISION_REPLY_LIMIT", raising=False)
    p = Recording([CUT, GOOD])
    run(p)
    assert [c["max_tokens"] for c in p.calls] == [2048, 4096], "first call uses the provider's own default, the retry 4,096, as before"


def test_b4_set_asks_for_n_then_2n(monkeypatch):
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", "8192")
    p = Recording([CUT, GOOD])
    assert run(p)["action"] == "call_tool"
    assert [c["max_tokens"] for c in p.calls] == [8192, 16384]


def test_b4_the_retry_is_capped(monkeypatch):
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", "30000")
    p = Recording([CUT, GOOD])
    run(p)
    assert [c["max_tokens"] for c in p.calls] == [30000, 32768]


@pytest.mark.parametrize("bad", ["eight", "0", "-5", "1023", "32769", "8192.5", " "])
def test_b4_a_bad_value_is_ignored(monkeypatch, bad):
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", bad)
    assert autonomous_loop.decision_reply_limit() is None
    p = Recording([CUT, GOOD])
    run(p)
    assert [c["max_tokens"] for c in p.calls] == [2048, 4096]


def test_b5_the_register_and_the_freeze_record_both_settings(monkeypatch):
    from research import results_register
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", "8192")
    monkeypatch.setenv("DAAES_TC003_TEST_DETAIL", "counts")
    env = results_register.config_snapshot()["env"]
    assert env.get("DELENTIA_DECISION_REPLY_LIMIT") == "8192" and env.get("DAAES_TC003_TEST_DETAIL") == "counts"


def test_b5_the_freeze_refuses_a_run_whose_allowance_differs(monkeypatch):
    from research import paid_run_freeze, results_register
    monkeypatch.setattr(paid_run_freeze, "code_state", lambda: {"sha": "0" * 40, "dirty": False})
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", "8192")
    frozen = {"format": paid_run_freeze.FORMAT, "code": {"sha": "0" * 40}, "config": results_register.config_snapshot()["env"]}
    monkeypatch.setenv("DELENTIA_DECISION_REPLY_LIMIT", "4096")
    assert any("DELENTIA_DECISION_REPLY_LIMIT" in d for d in paid_run_freeze.check(frozen))
