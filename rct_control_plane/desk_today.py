"""The Desk's Status widgets (Round 120O, D7a; criteria research/DESK_STATUS_D7_CRITERIA_R120.md).

Read only. The last 24 hours (a rolling window, so no time-zone question): how the runs ended, what the owner's rules did, and what was spent. Every number is a
count of real rows; nothing is estimated here except the spend, which is the meter's list-price estimate the ledger already holds.
"""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

DAY_S = 24 * 3600

# Every stop code belongs to exactly one group (a contract test checks the codes the Desk knows). An unknown code is "did_not_finish": never counted as done.
GROUPS: Dict[str, tuple] = {
    "finished": ("llm_finished", "warm_recall"),
    "waiting": ("pending_approval", "plan_ready", "needs_clarification", "waiting_for_clarification", "waiting_for_input"),
    "stopped_by_rules": ("fdia_blocked", "guard_blocked", "jury_rejected", "intent_constraint_blocked", "notary_unavailable", "residency_blocked",
                         "budget_exceeded", "daily_budget_exhausted", "rate_limited", "paused", "nesting_limit", "delegation_depth_exceeded"),
}


def group_of(code: Optional[str]) -> str:
    for name, codes in GROUPS.items():
        if code in codes:
            return name
    return "did_not_finish"


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def build(persistence: Any, now: Optional[float] = None) -> Dict[str, Any]:
    from rct_control_plane import envelope
    now = time.time() if now is None else float(now)
    since = now - DAY_S
    runs = {"finished": 0, "waiting": 0, "stopped_by_rules": 0, "did_not_finish": 0}
    gate = {"judged": 0, "refused": 0, "asked_thin_data": 0, "signatures_requested": 0}
    with persistence._connect() as conn:
        conn.row_factory = sqlite3.Row
        for r in conn.execute("SELECT changes FROM audit_trail WHERE entity_type = 'governed_loop_episode_end' AND created_at >= ?", (_iso(since),)):
            try:
                code = json.loads(r["changes"] or "{}").get("stopped_reason")
            except ValueError:
                code = None
            runs[group_of(code)] += 1
        for r in conn.execute("SELECT action, changes FROM audit_trail WHERE entity_type = 'governed_loop_fdia_gate' AND created_at >= ?", (_iso(since),)):
            if r["action"] == "fdia_gate_evaluated":
                gate["judged"] += 1
                try:
                    if json.loads(r["changes"] or "{}").get("blocked"):
                        gate["refused"] += 1
                except ValueError:
                    pass
            elif r["action"] == "thin_data_asked":
                gate["asked_thin_data"] += 1
        has_pending = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'pending_actions'").fetchone()
        if has_pending:
            gate["signatures_requested"] = int(conn.execute("SELECT COUNT(*) FROM pending_actions WHERE created_at >= ?", (since,)).fetchone()[0])
    spend = envelope.usage(persistence, window_s=DAY_S, now=now)
    return {
        "generated_at": now,
        "since": since,
        "window_hours": 24,
        "runs": {**runs, "total": sum(runs.values())},
        "gate": gate,
        "spend": spend,
        "limits": envelope.limits(),
        "basis": "meter_list_price",
    }
