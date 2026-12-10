"""The Desk's Connect page (Round 120O, D6; criteria research/DESK_CONNECT_D6_CRITERIA_R120.md).

Read only. What tools the agent can reach from outside the runtime and how much each is trusted, exactly as the owner configured it. Nothing that could be a
secret leaves this function: a local server shows only its program's file name (never its arguments), a remote one only its scheme and host (never its path or
query), and environment variables appear by NAME only. The page changes nothing; a server is turned off in the owner's file ("enabled": false), never deleted.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

BRIDGE_MODULE = "openapi_mcp_bridge"


def _kind(spec: Any) -> Dict[str, Any]:
    if spec.url:
        parts = urlsplit(spec.url)
        return {"kind": "remote", "where": f"{parts.scheme}://{parts.hostname or ''}{f':{parts.port}' if parts.port else ''}"}
    joined = " ".join([spec.command, *spec.args])
    if BRIDGE_MODULE in joined:
        return {"kind": "http_service", "where": BRIDGE_MODULE}
    return {"kind": "local", "where": os.path.basename(spec.command.replace("\\", "/")) or spec.command}


def _server(spec: Any) -> Dict[str, Any]:
    return {
        "name": spec.name,
        "enabled": bool(spec.enabled),
        **_kind(spec),
        "region": spec.region or None,
        "persistent": bool(spec.persistent),
        "pinned": bool(spec.tools_sha256),
        "oauth": bool(spec.oauth),
        "env_names": sorted(set(spec.env_vars) | set((spec.headers_env or {}).values())),
        "read_only_tools": sorted(spec.read_only_tools),
        "taint_exempt_tools": sorted(spec.taint_exempt_tools),
        "resources": bool(spec.resources),
        "prompts": bool(spec.prompts),
    }


def _starter(skills_db: Optional[str]) -> Dict[str, Any]:
    from rct_control_plane.starter_skills import STARTER_SKILLS
    installed: Optional[int] = None
    if skills_db and os.path.exists(skills_db):
        try:
            with sqlite3.connect(skills_db) as conn:
                installed = int(conn.execute("SELECT COUNT(*) FROM skills WHERE session_id LIKE 'bundled:%' AND archived = 0").fetchone()[0])
        except sqlite3.Error:
            installed = None
    return {"available": len(STARTER_SKILLS), "installed": installed}


def _forged(persistence: Any) -> Dict[str, Any]:
    try:
        from rct_control_plane.tool_forge import ToolForge
        tools = ToolForge(persistence).list_tools(include_disabled=True)
    except Exception:  # noqa: BLE001 - no forge table yet: nothing forged
        tools = []
    return {"active": sum(1 for t in tools if t["active"]), "off": sum(1 for t in tools if not t["active"])}


def build(persistence: Any, skills_db: Optional[str] = None) -> Dict[str, Any]:
    from rct_control_plane import external_mcp
    path = external_mcp.config_path()
    servers: List[Dict[str, Any]] = []
    error = ""
    try:
        servers = [_server(s) for s in external_mcp.load_servers(path).values()]
    except external_mcp.ExternalMCPError as exc:
        error = str(exc)                     # the runtime exposes nothing from a broken file; the page says why
    servers.sort(key=lambda s: (not s["enabled"], s["name"]))
    return {
        "config_path": str(path),
        "config_exists": path.exists(),
        "config_error": error,
        "servers": servers,
        "starter_skills": _starter(skills_db),
        "forged_tools": _forged(persistence),
    }
