"""Round 120O: send after a signature (criteria research/SEND_AFTER_SIGNATURE_CRITERIA_R120.md, S1-S9).
Real loop, real Ed25519 signatures, real SQLite ledger, a scripted model, and an SMTP stand-in that records what it was handed."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json
import smtplib

import pytest

import rct_control_plane.autonomous_loop as autonomous_loop_module
from rct_control_plane import approvals, mcp_server, outbound_send, plan_approval
from rct_control_plane.persistence import ControlPlanePersistence
from test_governed_autonomous_loop_real import _FakeMCP, _loop

DRAFT = {"to": ["ana@example.org"], "subject": "Quote for March", "body": "Hello Ana,\nthe quote is attached in the shared folder.\nBest"}
SEND = {"action": "call_tool", "tool_name": "delentia_send_email", "tool_args": dict(DRAFT), "reasoning": "send the reply"}


class FakeSMTP:
    sent: list = []
    fail_send = None

    def __init__(self):
        self.logged_in = None

    def login(self, user, password):
        self.logged_in = user

    def send_message(self, msg):
        if FakeSMTP.fail_send:
            raise FakeSMTP.fail_send
        FakeSMTP.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    FakeSMTP.sent = []
    FakeSMTP.fail_send = None
    monkeypatch.delenv(approvals.APPROVERS_ENV, raising=False)
    monkeypatch.delenv(outbound_send.ALLOW_ENV, raising=False)
    monkeypatch.setenv("DELENTIA_APPROVERS_FILE", str(tmp_path / "approvers.json"))
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DELENTIA_EMAIL_ADDRESS", "agent@example.com")
    monkeypatch.setenv("DELENTIA_EMAIL_PASSWORD", "test-only")
    monkeypatch.setenv("DELENTIA_EMAIL_SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(outbound_send, "_default_smtp", lambda: FakeSMTP())


@pytest.fixture
def approver(tmp_path, monkeypatch):
    key = tmp_path / "keys" / "owner.pem"
    monkeypatch.setenv(approvals.APPROVERS_ENV, approvals.generate_approver_key(str(key)))
    return str(key)


def _script(monkeypatch, decisions):
    seen = {"n": 0}

    async def fake(goal, history, available_tools, llm_provider=None, extra_context=""):
        i = seen["n"]
        seen["n"] += 1
        return dict(decisions[i]) if i < len(decisions) else {"action": "finish", "reasoning": "done", "final_answer": "Done.", "tool_name": None, "tool_args": {}}
    monkeypatch.setattr(autonomous_loop_module, "decide_next_action", fake)


def _sign(store, key, action):
    signed = approvals.sign_decision(key, action.approval_id, action.action_sha256, "APPROVED")
    return store.decide(action.approval_id, "APPROVED", signed["public_key_hex"], signed["signature_hex"])


def _paused(tmp_path, monkeypatch, name="send"):
    _script(monkeypatch, [SEND])
    monkeypatch.setattr(mcp_server, "REPO_ROOT", tmp_path / "repo")
    loop = _loop(tmp_path, name, mcp=_FakeMCP())
    result = asyncio.run(loop.run("reply to Ana with the March quote"))
    return loop, result


def test_s1_the_models_call_waits_for_a_signature_and_sends_nothing(tmp_path, monkeypatch):
    loop, result = _paused(tmp_path, monkeypatch)
    assert result["stopped_reason"] == "pending_approval"
    action = loop._pending_actions().get(result["approval_id"])
    assert action.tool_name == "delentia_send_email" and action.tool_args == DRAFT
    assert FakeSMTP.sent == []


def test_s2_s3_after_a_signature_it_is_sent_once_exactly_as_signed(tmp_path, monkeypatch, approver):
    loop, result = _paused(tmp_path, monkeypatch)
    store = loop._pending_actions()
    _sign(store, approver, store.get(result["approval_id"]))
    out = asyncio.run(loop.resume(result["approval_id"]))
    sent = out["executed_result"]
    assert sent["sent"] is True and len(FakeSMTP.sent) == 1
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "ana@example.org" and msg["Subject"] == DRAFT["subject"]
    assert msg.get_content().strip() == DRAFT["body"].strip()
    assert msg["Message-ID"] == sent["message_id"] and msg["X-Delentia-Approval"] == result["approval_id"]
    with pytest.raises(approvals.ApprovalError):         # the approval is used: a second resume is refused by the store
        asyncio.run(loop.resume(result["approval_id"]))
    again = outbound_send.send(DRAFT, approval_id=result["approval_id"], persistence=loop._persistence)   # and the ledger alone also refuses
    assert again["already_sent"] is True and len(FakeSMTP.sent) == 1


def test_s2_a_changed_draft_does_not_carry_the_signature(tmp_path, monkeypatch, approver):
    loop, result = _paused(tmp_path, monkeypatch)
    store = loop._pending_actions()
    action = store.get(result["approval_id"])
    changed = dict(DRAFT, to=["mallory@example.net"])
    other_digest = approvals.action_digest(action.approval_id, action.namespace, action.goal, action.tool_name, changed,
                                           action.policy_digest, action.workspace)
    assert other_digest != action.action_sha256


def test_s4_a_send_left_unfinished_by_a_crash_is_never_resent(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "x.db"))
    d = outbound_send.normalise(DRAFT)
    key = outbound_send.key_for("appr-1", d)
    with p._connect() as conn:
        conn.executescript(outbound_send.SCHEMA)
        conn.execute("INSERT INTO outbound_messages (key, approval_id, channel, recipients, subject_sha, body_sha, status, message_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     (key, "appr-1", "email", "[]", "s", "b", "sending", "<m>", 1.0))
    out = outbound_send.send(DRAFT, approval_id="appr-1", persistence=p)
    assert out["sent"] is None and out["unknown"] is True and FakeSMTP.sent == []


def test_s4_a_connection_dropped_mid_send_stays_unknown_and_is_not_retried(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "x.db"))
    FakeSMTP.fail_send = smtplib.SMTPServerDisconnected("gone")
    first = outbound_send.send(DRAFT, approval_id="appr-2", persistence=p)
    assert first["sent"] is None and first["unknown"] is True
    FakeSMTP.fail_send = None
    second = outbound_send.send(DRAFT, approval_id="appr-2", persistence=p)
    assert second["unknown"] is True and FakeSMTP.sent == []


def test_a_server_that_refuses_before_accepting_may_be_tried_again(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "x.db"))
    FakeSMTP.fail_send = smtplib.SMTPRecipientsRefused({"ana@example.org": (550, b"no")})
    assert outbound_send.send(DRAFT, approval_id="appr-3", persistence=p)["sent"] is False
    FakeSMTP.fail_send = None
    assert outbound_send.send(DRAFT, approval_id="appr-3", persistence=p)["sent"] is True and len(FakeSMTP.sent) == 1


def test_s5_the_mcp_tool_itself_only_drafts():
    out = asyncio.run(mcp_server.delentia_send_email(**DRAFT))
    assert out["sent"] is False and out["needs_signature"] is True and FakeSMTP.sent == []


@pytest.mark.parametrize("args,reason", [
    ({**DRAFT, "to": ["not an address"]}, "not an email address"),
    ({**DRAFT, "subject": "Hi\nBcc: x@evil.example"}, "line break"),
    ({**DRAFT, "to": [f"p{i}@example.org" for i in range(11)]}, "more than 10"),
    ({**DRAFT, "body": "x" * (outbound_send.MAX_BODY + 1)}, "longer than"),
    ({**DRAFT, "body": "   "}, "empty"),
])
def test_s6_malformed_drafts_are_refused(tmp_path, args, reason):
    p = ControlPlanePersistence(db_path=str(tmp_path / "x.db"))
    out = outbound_send.send(args, approval_id="appr-4", persistence=p)
    assert out["sent"] is False and reason in out["error"] and FakeSMTP.sent == []


def test_s6_missing_settings_and_the_allowlist_refuse(tmp_path, monkeypatch):
    p = ControlPlanePersistence(db_path=str(tmp_path / "x.db"))
    monkeypatch.setenv(outbound_send.ALLOW_ENV, "@example.com")
    assert "not on" in outbound_send.send(DRAFT, approval_id="a5", persistence=p)["error"]
    monkeypatch.setenv(outbound_send.ALLOW_ENV, "@example.org")
    monkeypatch.delenv("DELENTIA_EMAIL_SMTP_HOST")
    assert "not set up" in outbound_send.send(DRAFT, approval_id="a5", persistence=p)["error"]
    assert outbound_send.send(DRAFT, approval_id="", persistence=p)["sent"] is False
    assert FakeSMTP.sent == []


def test_s7_the_body_is_never_stored_or_returned(tmp_path, monkeypatch, approver):
    loop, result = _paused(tmp_path, monkeypatch)
    store = loop._pending_actions()
    _sign(store, approver, store.get(result["approval_id"]))
    out = asyncio.run(loop.resume(result["approval_id"]))
    assert "quote is attached" not in json.dumps(out["executed_result"])
    with loop._persistence._connect() as conn:
        rows = conn.execute("SELECT * FROM outbound_messages").fetchall()
    assert rows and "quote is attached" not in json.dumps([list(r) for r in rows])


def test_s8_it_is_an_outward_kind_for_plan_first():
    assert plan_approval.action_kind("delentia_send_email", DRAFT) == "outward"


def test_s9_classified_everywhere():
    from rct_control_plane import governed_autonomous_loop as g
    name = "delentia_send_email"
    assert name in g._ALWAYS_NEEDS_APPROVAL_TOOLS and name in g.TAINT_GATED_TOOLS and name in g.RISKY_TOOLS and name in g.PERSON_NEUTRAL_TOOLS
