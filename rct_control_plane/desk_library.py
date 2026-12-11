"""The Desk's Library (Round 120O, D7c; criteria research/DESK_STATUS_D7_CRITERIA_R120.md).

Read only. The files the agent changed (from the checkpoint store, newest first) with the episode that changed them and whether that episode had read outside
text BEFORE the write (recorded at write time since Round 120O; older rows say "not recorded"), plus the files in the exchange folder. No file content is ever
returned, and a path the secret-path rules block is shown as [hidden]. Nothing here deletes anything: undoing stays on the Checkpoints page.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List

HIDDEN = "[hidden]"
MAX_ITEMS = 500


def _shown(path: str) -> str:
    from rct_control_plane import secret_paths
    return HIDDEN if secret_paths.blocked_reason(path) else path


def _changes(persistence: Any, limit: int) -> List[Dict[str, Any]]:
    from rct_control_plane.checkpoints import CheckpointStore
    CheckpointStore(persistence)                     # creates the table and the Round 120O columns when missing
    with persistence._connect() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM repo_checkpoints WHERE tool != 'rollback' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        r = dict(r)
        undoable = bool(r.get("protected")) and r.get("after_sha") is not None and r.get("rolled_back_at") is None
        recorded = r.get("episode_id") is not None
        out.append({
            "id": r["id"], "path": _shown(r["rel_path"]), "tool": r["tool"], "at": r["created_at"],
            "created": not bool(r["existed_before"]), "can_undo": undoable, "undone": r.get("rolled_back_at") is not None,
            "episode_id": r.get("episode_id"),
            "outside_text": ("yes" if r.get("outside_text") else "no") if recorded else "not_recorded",
            "outside_source": r.get("outside_text") or None,
        })
    return out


def _exchange(limit: int) -> Dict[str, Any]:
    from rct_control_plane.exchange_bridge import NeuralExchangeBridge
    try:
        root = NeuralExchangeBridge().root_dir
    except Exception as exc:  # noqa: BLE001
        return {"root": None, "files": [], "error": str(exc)[:200]}
    files: List[Dict[str, Any]] = []
    for base, dirs, names in os.walk(root):
        dirs.sort()
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.relpath(full, root).replace("\\", "/")
            try:
                st = os.stat(full)
            except OSError:
                continue
            files.append({"path": _shown(rel), "bytes": st.st_size, "at": st.st_mtime})
    files.sort(key=lambda f: f["at"], reverse=True)
    return {"root": root, "files": files[:limit], "error": ""}


def build(persistence: Any, limit: int = 200) -> Dict[str, Any]:
    limit = max(1, min(int(limit), MAX_ITEMS))
    changes = _changes(persistence, limit)
    exchange = _exchange(limit)
    return {
        "changes": changes,
        "exchange": exchange,
        "counts": {
            "changes": len(changes),
            "can_undo": sum(1 for c in changes if c["can_undo"]),
            "outside_text": sum(1 for c in changes if c["outside_text"] == "yes"),
            "exchange": len(exchange["files"]),
        },
    }
