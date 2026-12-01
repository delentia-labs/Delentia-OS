"""
Round 119: a person's data rights other than erasure - export (access and portability) and a retention report with a soft revoke.

Criteria, written before this code: research/PERSON_DATA_RIGHTS_CRITERIA_R119.md (E1-E6, R1-R5).

Erasure already exists (memory_erasure.py, Rounds 67-68). What was missing:
  * `export_person`: everything this database holds under one person's namespace, with sealed fields opened, as one JSON document the
    person can be given. It is found by looking at the schema (the same discovery as the erasure inventory), not by a list we wrote.
  * `retention_report` / `retention_revoke`: what is older than N days, per person; and a soft revoke of one person's old memories (the rows
    stay on disk, Zero-Delete; they are no longer recalled). Revoking is NOT erasure: the text stays until a signed `memory erase`.

Both are for the person at the keyboard. The CLI commands refuse to run for the agent (DELENTIA_AGENT_SHELL), the sandbox refuses the command
text, and there is no MCP tool for either.

This is designed to support access, portability and retention duties; it is not a statement that any law is satisfied.

Apache 2.0 - Delentia Labs
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "delentia-person-export/1"
AGENT_SHELL_ENV = "DELENTIA_AGENT_SHELL"
NOT_INCLUDED = [
    "backups made with `delentia backup` (they are separate files)",
    "the separate skills database",
    "files in the workspace or the exchange folder",
    "what a model provider, a chat platform or any other service received",
    "anything outside this database file",
]
# tables that are hash-chained or hold no words of a person; their person rows are reported by count or (audit) opened below
_SKIP = {"memories", "memory_events", "memory_checkpoints", "audit_trail", "audit_chain", "memory_vectors", "spend_ledger"}


class RightsError(ValueError):
    pass


def refuse_in_agent_shell() -> None:
    if os.environ.get(AGENT_SHELL_ENV):
        raise RightsError("this command is for the person at the keyboard; it refuses to run from the agent's shell")


def _jsonable(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"bytes": len(value)}
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return value
        return parsed if isinstance(parsed, (dict, list)) else value
    return value


def _person_tables(conn: sqlite3.Connection) -> List[str]:
    found = []
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        if table in _SKIP or "_fts" in table:
            continue
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        if "namespace" in cols:
            found.append(table)
    return found


def export_person(persistence: Any, namespace: str) -> Dict[str, Any]:
    """Everything this database holds under `namespace` (E1-E3, E6). Read-only."""
    from rct_control_plane import audit_text, memory_erasure
    if not namespace or not namespace.strip():
        raise RightsError("a namespace is required")
    try:
        from rct_control_plane._version import get_package_version
        version = get_package_version()
    except Exception:                                                    # noqa: BLE001
        version = "unknown"
    has_key = memory_erasure.get_key(namespace) is not None
    with persistence._connect() as conn:
        conn.row_factory = sqlite3.Row
        memories = []
        for row in conn.execute("SELECT * FROM memories WHERE namespace = ? ORDER BY created_at", (namespace,)).fetchall():
            item = {k: _jsonable(row[k]) for k in row.keys()}
            item["state"] = "revoked" if row["revoked_at"] else "live"
            memories.append(item)
        tables: Dict[str, List[Dict[str, Any]]] = {}
        for table in _person_tables(conn):
            rows = conn.execute(f'SELECT * FROM "{table}" WHERE namespace = ?', (namespace,)).fetchall()
            if rows:
                tables[table] = [{k: _jsonable(r[k]) for k in r.keys()} for r in rows]
        audit = []
        for row in conn.execute("SELECT id, entity_type, entity_id, action, changes, created_at FROM audit_trail WHERE actor = ? ORDER BY id", (namespace,)).fetchall():
            changes = _jsonable(row["changes"])
            audit.append({"id": row["id"], "entity_type": row["entity_type"], "entity_id": row["entity_id"], "action": row["action"], "created_at": row["created_at"],
                          "changes": audit_text.reveal_changes(namespace, changes) if isinstance(changes, dict) else changes})
        events = conn.execute("SELECT COUNT(*) FROM memory_events WHERE namespace = ?", (namespace,)).fetchone()[0] \
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'memory_events'").fetchone() else 0
    erased = not has_key and any(m.get("content") == memory_erasure.ERASED_TEXT for m in memories)
    return {
        "schema": SCHEMA, "namespace": namespace, "generated_at": datetime.now(timezone.utc).isoformat(), "delentia_version": version,
        "erased": erased,
        "note": ("This person was erased: fields read '[erased]'." if erased else
                 "Everything this database holds under this namespace. Revoked and expired memories are included and marked."),
        "memories": memories, "tables": tables, "audit_rows": audit, "memory_log_events": int(events),
        "counts": {"memories": len(memories), "audit_rows": len(audit), **{t: len(r) for t, r in tables.items()}},
        "not_included": NOT_INCLUDED,
    }


def write_export(persistence: Any, namespace: str, out: str) -> Dict[str, Any]:
    """E4-E5: refuse in the agent's shell, never overwrite, owner-only file, an audit row with the hash and counts only."""
    refuse_in_agent_shell()
    path = Path(out)
    if path.exists():
        raise RightsError(f"{path} already exists; choose a new file (nothing is overwritten)")
    data = export_person(persistence, namespace)
    body = json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(body)
    digest = hashlib.sha256(body).hexdigest()
    persistence.append_audit(entity_type="person_data_export", entity_id=namespace, action="exported", actor="owner",
                             changes={"namespace": namespace, "sha256": digest, "bytes": len(body), "counts": data["counts"]})
    return {"path": str(path), "sha256": digest, "bytes": len(body), "counts": data["counts"], "not_included": NOT_INCLUDED}


def _days(older_than_days: Any) -> int:
    if isinstance(older_than_days, bool) or not isinstance(older_than_days, int) or older_than_days < 1:
        raise RightsError("--older-than-days must be a whole number of days, at least 1")
    return older_than_days


def retention_report(persistence: Any, older_than_days: int, namespace: Optional[str] = None) -> Dict[str, Any]:
    """R1: per person, how much is older than N days. Read-only."""
    days = _days(older_than_days)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    people: Dict[str, Dict[str, Any]] = {}
    with persistence._connect() as conn:
        where, args = ("AND namespace = ?", [namespace]) if namespace else ("", [])
        for ns, n in conn.execute(f"SELECT namespace, COUNT(*) FROM memories WHERE revoked_at IS NULL AND created_at < ? {where} GROUP BY namespace", [cutoff] + args):
            people.setdefault(ns, {"live_memories_older": 0, "tables": {}})["live_memories_older"] = int(n)
        cutoff_epoch = (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
        for table in _person_tables(conn):
            info = {r[1]: (r[2] or "").upper() for r in conn.execute(f'PRAGMA table_info("{table}")')}
            stamp = next((c for c in ("created_at", "started_at", "requested_at", "updated_at") if c in info), None)
            if not stamp:
                continue
            # some tables keep seconds since 1970 (episode_log: REAL), others an ISO text; compare like with like (SQLite orders every number before every text)
            numeric = any(t in info[stamp] for t in ("REAL", "INT", "NUM", "FLOAT", "DOUBLE"))
            bound = cutoff_epoch if numeric else cutoff
            for ns, n in conn.execute(f'SELECT namespace, COUNT(*) FROM "{table}" WHERE "{stamp}" < ? {where} GROUP BY namespace', [bound] + args):
                people.setdefault(ns, {"live_memories_older": 0, "tables": {}})["tables"][table] = int(n)
    return {"older_than_days": days, "cutoff": cutoff, "people": people,
            "note": "A report only: nothing was changed. `--revoke` stops old memories being recalled; it is not erasure (the text stays until a signed `memory erase`)."}


def retention_revoke(persistence: Any, namespace: str, older_than_days: int, include_pinned: bool = False) -> Dict[str, Any]:
    """R2: soft-revoke one person's live memories older than N days. Rows stay on disk (Zero-Delete)."""
    refuse_in_agent_shell()
    days = _days(older_than_days)
    if not namespace or not namespace.strip():
        raise RightsError("a namespace is required")
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with persistence._connect() as conn:
        rows = conn.execute("SELECT id, pinned_at FROM memories WHERE namespace = ? AND revoked_at IS NULL AND created_at < ?", (namespace, cutoff)).fetchall()
    revoked, kept_pinned = [], 0
    for memory_id, pinned_at in rows:
        if pinned_at and not include_pinned:
            kept_pinned += 1
            continue
        if persistence.revoke_memory(memory_id, namespace, reason=f"retention: older than {days} days"):
            revoked.append(memory_id)
    return {"namespace": namespace, "older_than_days": days, "revoked": len(revoked), "pinned_kept": kept_pinned,
            "note": "Revoked memories stay in the database and are no longer recalled. This is not erasure: use `delentia memory erase` for that."}
