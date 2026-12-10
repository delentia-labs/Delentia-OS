"""
Round 120O (D1): the Desk's "waiting for you" inbox. Criteria: research/DESK_INBOX_D1_CRITERIA_R120.md (written before the code).
Real SQLite through the real stores where they can be driven without a model (approvals, questions, schedules);
jobs and tasks are inserted with their own schema, as a running agent would have left them.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import json
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import rct_control_plane.desk_api as desk_api
from rct_control_plane import desk_inbox, jobs, task_board
from rct_control_plane.api import create_app
from rct_control_plane.approvals import PendingActionStore
from rct_control_plane.clarifications import ClarificationStore
from rct_control_plane.cron_jobs import CronService
from rct_control_plane.persistence import ControlPlanePersistence

GUI = Path(__file__).resolve().parents[2] / "apps" / "gui" / "src"


class _Kernel:
    def __init__(self, persistence):
        self._persistence = persistence


def _insert_job(p, job_id, status, goal="summarise the notes", last_tool="delentia_read_repo_file", steps=2):
    with p._connect() as conn:
        conn.executescript(jobs.SCHEMA)
        conn.execute("INSERT INTO agent_jobs (id, namespace, goal, status, created_at, started_at, steps, last_tool) VALUES (?,?,?,?,?,?,?,?)",
                     (job_id, "owner", goal, status, time.time(), time.time(), steps, last_tool))


def _insert_task(p, task_id, status, steps):
    with p._connect() as conn:
        conn.executescript(task_board.SCHEMA)
        conn.execute("INSERT INTO agent_tasks (id, namespace, goal, status, steps_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                     (task_id, "owner", "write the weekly report", status, json.dumps(steps), time.time(), time.time()))


@pytest.fixture
def world(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "inbox.db"))
    approvals = PendingActionStore(p)
    a_write = approvals.create("owner", "update the README", "delentia_write_repo_file",
                               {"relative_path": "README.md", "content_text": "SECRET-CONTENT-NOT-FOR-THE-INBOX"}, reason="writes a file")
    a_plan = approvals.create("owner", "tidy the folder", "delentia_plan", {"steps": [{"tool": "a"}, {"tool": "b"}, {"tool": "c"}]},
                              required_signatures=2)
    a_secret = approvals.create("owner", "read the key", "delentia_read_repo_file", {"relative_path": ".env"})
    a_done = approvals.create("owner", "old one", "delentia_write_repo_file", {"relative_path": "x.md"})
    with p._connect() as conn:                       # a decided approval must not appear
        conn.execute("UPDATE pending_actions SET status = 'APPROVED' WHERE approval_id = ?", (a_done.approval_id,))
    questions = ClarificationStore(p)
    q_open = questions.create("owner", "before_act", "unclear_intent", "Which README do you mean?", original_goal="update the README")
    q_gone = questions.create("owner", "mismatch", "language", "Thai or English?")
    questions.cancel(q_gone.clarification_id, "owner", as_owner=True)
    cron = CronService(p)
    c_on = cron.create("owner", "summarise the news", "every day at 08:00", name="Morning news")
    c_off = cron.create("owner", "weekly report", "every friday at 16:00", name="Weekly")
    with p._connect() as conn:
        conn.execute("UPDATE cron_jobs SET enabled = 0 WHERE id = ?", (c_off["id"],))
    _insert_job(p, "job-run", "running")
    _insert_job(p, "job-q", "queued")
    _insert_job(p, "job-done", "finished")
    _insert_task(p, "task-run", "running", [{"text": "a", "status": "done"}, {"text": "b", "status": "running"}])
    _insert_task(p, "task-wait", "waiting_approval", [{"text": "a", "status": "pending"}])
    _insert_task(p, "task-done", "done", [])
    ids = dict(a_write=a_write.approval_id, a_plan=a_plan.approval_id, a_secret=a_secret.approval_id, a_done=a_done.approval_id,
               q_open=q_open.clarification_id, q_gone=q_gone.clarification_id, c_on=c_on["id"], c_off=c_off["id"])
    return p, ids


def test_c1_every_open_item_appears_exactly_once_and_closed_ones_do_not(world):
    p, ids = world
    box = desk_inbox.build(p)
    every = box["needs_you"] + box["working"] + box["waiting"]
    keys = [i["key"] for i in every]
    assert len(keys) == len(set(keys))
    expected = {f"approval:{ids['a_write']}", f"approval:{ids['a_plan']}", f"approval:{ids['a_secret']}", f"question:{ids['q_open']}",
                "job:job-run", "job:job-q", "task:task-run", "task:task-wait", f"cron:{ids['c_on']}"}
    assert set(keys) == expected
    assert {i["key"] for i in box["needs_you"]} == {k for k in expected if k.startswith(("approval:", "question:"))}
    assert {i["key"] for i in box["working"]} == {"job:job-run", "job:job-q", "task:task-run"}
    assert {i["key"] for i in box["waiting"]} == {"task:task-wait", f"cron:{ids['c_on']}"}
    c = box["counts"]
    assert (c["needs_you"], c["working"], c["waiting"]) == (len(box["needs_you"]), len(box["working"]), len(box["waiting"])) == (4, 3, 2)
    assert (c["approvals"], c["questions"]) == (3, 1)


def test_c3_approvals_need_a_signature_and_link_to_the_approvals_page(world):
    p, ids = world
    box = desk_inbox.build(p)
    approvals = [i for i in box["needs_you"] if i["source_kind"] == "approval"]
    assert all(i["needs_signature"] is True and i["href"].startswith("/approvals") for i in approvals)
    plan = next(i for i in approvals if i["source_id"] == ids["a_plan"])
    assert plan["kind"] == "plan" and plan["plan_steps"] == 3
    assert (plan["signatures_required"], plan["signatures_collected"]) == (2, 0)


def test_c6_no_arguments_leak_and_a_secret_path_is_hidden(world):
    p, ids = world
    box = desk_inbox.build(p)
    text = json.dumps(box, ensure_ascii=False)
    assert "SECRET-CONTENT-NOT-FOR-THE-INBOX" not in text and "tool_args" not in text
    by_id = {i["source_id"]: i for i in box["needs_you"]}
    assert by_id[ids["a_write"]]["path"] == "README.md"
    assert by_id[ids["a_secret"]]["path"] == "[hidden]"
    assert by_id[ids["q_open"]]["question"] == "Which README do you mean?"      # the sealed text is read through the store, not as raw column bytes


def test_c6_long_goals_are_cut():
    assert len(desk_inbox._cut("x" * 1000)) == desk_inbox.GOAL_CHARS


def test_an_expired_question_is_not_waiting(world):
    p, ids = world
    box = desk_inbox.build(p, now=time.time() + 400 * 24 * 3600)
    assert not any(i["source_kind"] == "question" for i in box["needs_you"])


def test_c5_fresh_install_gives_three_empty_lists(tmp_path):
    p = ControlPlanePersistence(db_path=str(tmp_path / "fresh.db"))
    with p._connect() as conn:                       # remove whatever the persistence created, to be sure
        for t in ("pending_actions", "clarifications", "agent_jobs", "agent_tasks", "cron_jobs"):
            conn.execute(f"DROP TABLE IF EXISTS {t}")
    box = desk_inbox.build(p)
    assert (box["needs_you"], box["working"], box["waiting"]) == ([], [], [])


@pytest.fixture
def client(world, monkeypatch):
    p, ids = world
    monkeypatch.setattr(desk_api, "_kernel", lambda: _Kernel(p))
    with TestClient(create_app()) as c:
        yield c, ids


def test_c2_the_route_reads_only(client):
    c, ids = client
    r = c.get("/v1/desk/inbox")
    assert r.status_code == 200 and r.json()["counts"]["needs_you"] == 4
    for method in ("post", "put", "delete"):
        assert getattr(c, method)("/v1/desk/inbox").status_code == 405


def test_c2_pause_banner_comes_through(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("DELENTIA_PAUSED", "1")
    assert c.get("/v1/desk/inbox").json()["paused"]["by"] == "environment"


def test_c4_the_route_is_the_owners():
    from rct_control_plane.api_auth import PERSON_ROUTES
    assert not any("/v1/desk/inbox".startswith(route) if prefix else route == "/v1/desk/inbox" for route, _m, prefix in PERSON_ROUTES)


def test_c2_c3_the_inbox_page_never_decides():
    page = (GUI / "app" / "inbox" / "page.tsx").read_text(encoding="utf-8")
    assert not re.search(r"method:\s*[\"'](POST|PUT|PATCH|DELETE)", page)
    for forbidden in ("desk.decide", "decideApproval", "approve(", "resume(", "answerQuestion", "passkeyDecide", "/decision"):
        assert forbidden not in page, forbidden
