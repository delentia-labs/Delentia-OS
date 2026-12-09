"""The Desk's "waiting for you" inbox (Round 120O, D1; criteria in research/DESK_INBOX_D1_CRITERIA_R120.md).

One read of everything a person may need to act on or know about, in three groups:
needs_you (approvals and questions), working (background jobs and running tasks), waiting (tasks that wait, scheduled jobs).
It only reads. Deciding an approval stays on the Approvals page, where only a signature decides.

The tables are read with plain SELECTs so the stores that own them are not changed; a table that does not exist yet
(a fresh install) gives an empty list, never an error.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any, Dict, List, Optional

GOAL_CHARS = 240
PATH_KEYS = ("path", "relative_path", "file_path")
PLAN_TOOL = "delentia_plan"


def _cut(text: Any, limit: int = GOAL_CHARS) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _path_of(args: Any) -> Optional[str]:
    """The one file an action names, if it names one; a path on the secret list is never shown."""
    if not isinstance(args, dict):
        return None
    for key in PATH_KEYS:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            try:
                from rct_control_plane.secret_paths import blocked_reason
                if blocked_reason(value):
                    return "[hidden]"
            except Exception:  # noqa: BLE001 - if the check cannot run, show nothing rather than the path
                return "[hidden]"
            return _cut(value, 160)
    return None


def _rows(conn: sqlite3.Connection, sql: str, args: tuple = ()) -> List[sqlite3.Row]:
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.OperationalError as exc:            # no such table: a fresh install
        if "no such table" in str(exc).lower():
            return []
        raise


def _item(source_kind: str, source_id: str, version: Any, state: str, **fields: Any) -> Dict[str, Any]:
    return {"key": f"{source_kind}:{source_id}", "source_kind": source_kind, "source_id": source_id, "version": version, "state": state, **fields}


def _approvals(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    out = []
    for r in _rows(conn, "SELECT * FROM pending_actions WHERE status = 'PENDING' ORDER BY created_at DESC LIMIT 200"):
        keys = r.keys()
        try:
            args = json.loads(r["tool_args_json"]) if "tool_args_json" in keys and r["tool_args_json"] else {}
        except (TypeError, ValueError):
            args = {}
        tool = r["tool_name"]
        steps = len(args.get("steps") or []) if tool == PLAN_TOOL and isinstance(args, dict) else None
        out.append(_item(
            "approval", r["approval_id"], int(r["signatures_collected"] or 0) if "signatures_collected" in keys else 0, "needs_you",
            kind="plan" if tool == PLAN_TOOL else "action",
            tool=tool, goal=_cut(r["goal"]), path=None if tool == PLAN_TOOL else _path_of(args), plan_steps=steps,
            namespace=r["namespace"], since=float(r["created_at"]),
            needs_signature=True,
            signatures_required=int(r["required_signatures"] or 1) if "required_signatures" in keys else 1,
            signatures_collected=int(r["signatures_collected"] or 0) if "signatures_collected" in keys else 0,
            reason=_cut(r["reason"], 200) if r["reason"] else None,
            href=f"/approvals?focus={r['approval_id']}",
        ))
    return out


def _questions(persistence: Any, now: float) -> List[Dict[str, Any]]:
    """Read through the store: a question's text is sealed under the person's key, so a plain SELECT would show ciphertext or nothing."""
    from rct_control_plane.clarifications import ClarificationStore
    out = []
    for c in ClarificationStore(persistence).list(namespace=None, status="PENDING", limit=200):
        if c.expires_at is not None and float(c.expires_at) < now:
            continue                                      # an expired question is no longer waiting on anybody
        out.append(_item(
            "question", c.clarification_id, int(c.intent_version or 0), "needs_you",
            kind="question", question=_cut(c.question, 300), goal=_cut(c.original_goal), criterion=c.criterion,
            namespace=c.namespace, since=float(c.created_at), expires_at=c.expires_at,
            needs_signature=False, href=f"/approvals?question={c.clarification_id}",
        ))
    return out


def _jobs(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    out = []
    for r in _rows(conn, "SELECT * FROM agent_jobs WHERE status IN ('queued', 'running') ORDER BY created_at DESC LIMIT 200"):
        out.append(_item(
            "job", r["id"], int(r["steps"] or 0), "working", kind="job", status=r["status"], goal=_cut(r["goal"]),
            last_tool=r["last_tool"], steps=int(r["steps"] or 0), namespace=r["namespace"],
            since=float(r["started_at"] or r["created_at"]), href="/sessions",
        ))
    return out


def _tasks(conn: sqlite3.Connection) -> Dict[str, List[Dict[str, Any]]]:
    working: List[Dict[str, Any]] = []
    waiting: List[Dict[str, Any]] = []
    for r in _rows(conn, "SELECT * FROM agent_tasks WHERE status IN ('running', 'waiting', 'waiting_approval') ORDER BY updated_at DESC LIMIT 200"):
        try:
            steps = json.loads(r["steps_json"] or "[]")
        except (TypeError, ValueError):
            steps = []
        done = sum(1 for s in steps if isinstance(s, dict) and s.get("status") == "done")
        state = "working" if r["status"] == "running" else "waiting"
        item = _item("task", r["id"], int(r["updated_at"] or 0), state, kind="task", status=r["status"], goal=_cut(r["goal"]),
                     steps_total=len(steps), steps_done=done, tainted=bool(r["tainted"]), namespace=r["namespace"],
                     since=float(r["updated_at"] or r["created_at"]), href="/cron")
        (working if state == "working" else waiting).append(item)
    return {"working": working, "waiting": waiting}


def _cron(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    out = []
    for r in _rows(conn, "SELECT * FROM cron_jobs WHERE enabled = 1 AND deleted = 0 ORDER BY (next_run_at IS NULL), next_run_at LIMIT 200"):
        out.append(_item(
            "cron", r["id"], int(r["run_count"] or 0), "waiting", kind="schedule", name=_cut(r["name"], 120), goal=_cut(r["goal"]),
            schedule=_cut(r["schedule_text"], 120), next_run_at=r["next_run_at"], last_status=r["last_status"],
            namespace=r["namespace"], since=float(r["created_at"]), href="/cron",
        ))
    return out


def build(persistence: Any, now: Optional[float] = None, paused: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Everything the inbox shows, read once. `persistence` must offer `_connect()` (the runtime's SQLite persistence)."""
    now = time.time() if now is None else float(now)
    questions = _questions(persistence, now)
    with persistence._connect() as conn:
        conn.row_factory = sqlite3.Row
        needs = _approvals(conn) + questions
        tasks = _tasks(conn)
        working = _jobs(conn) + tasks["working"]
        waiting = tasks["waiting"] + _cron(conn)
    needs.sort(key=lambda i: i["since"], reverse=True)
    working.sort(key=lambda i: i["since"], reverse=True)
    return {
        "generated_at": now,
        "paused": paused,
        "needs_you": needs,
        "working": working,
        "waiting": waiting,
        "counts": {"needs_you": len(needs), "working": len(working), "waiting": len(waiting),
                   "approvals": sum(1 for i in needs if i["source_kind"] == "approval"),
                   "questions": sum(1 for i in needs if i["source_kind"] == "question")},
    }
