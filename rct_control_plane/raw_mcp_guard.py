"""
F3 of research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md: the raw JSON-RPC gateway (/mcp) is off unless the owner turns it on, and needs its own
token when on, even from loopback.

Why. The gateway runs its own shell (python, node, npm, pip, git, pytest), file, git-commit and fetch tools OUTSIDE the governed loop: no owner
policy, no taint rule, no signed approval. On a machine without DELENTIA_API_TOKEN the API accepts every loopback client, and a process the agent
starts is a loopback client. So a script the agent wrote and a person approved to run (or, later, tests a mode runs on its own) could reach the
gateway and act with none of the gate's checks. Off by default closes that; the token keeps it closed when the owner turns it on.

  DELENTIA_RAW_MCP=1                 turn the gateway on (anything else, or unset: every /mcp path answers 404)
  X-Delentia-Raw-MCP-Token: <token>  required on every /mcp request when on. The token is created on first use in
                                     <DELENTIA_HOME or ~/.delentia>/raw_mcp_token with owner-only permissions. The agent's shell refuses
                                     a command that names that folder (sandbox secret paths), and its environment carries no token.
"""
from __future__ import annotations

import hmac
import os
import secrets
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Request

ENV = "DELENTIA_RAW_MCP"
HEADER = "X-Delentia-Raw-MCP-Token"
TOKEN_FILE_NAME = "raw_mcp_token"


def enabled() -> bool:
    return (os.environ.get(ENV) or "").strip().lower() in ("1", "true", "yes", "on")


def token_path() -> Path:
    from rct_control_plane import data_home
    base = data_home.data_home() or (Path.home() / ".delentia")
    return base / TOKEN_FILE_NAME


def read_token(path: Optional[Path] = None) -> Optional[str]:
    target = path or token_path()
    try:
        value = target.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def ensure_token(path: Optional[Path] = None) -> str:
    """The token, created once (atomic write, owner-only permissions where the platform has them)."""
    target = path or token_path()
    existing = read_token(target)
    if existing:
        return existing
    target.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(32)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".raw_mcp_token.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(value)
        try:
            os.chmod(tmp, 0o600)
        except OSError:                                    # pragma: no cover - a platform without POSIX modes
            pass
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return read_token(target) or value


def status_line() -> str:
    """One line for `delentia serve` and host-check."""
    if not enabled():
        return f"raw /mcp gateway: off (set {ENV}=1 to turn it on; it runs tools outside the governed loop)"
    return f"raw /mcp gateway: ON, outside the governed loop; every request needs the {HEADER} header (token in {token_path()})"


async def require(request: Request) -> None:
    """FastAPI dependency of the /mcp router: 404 when off, 401 without the right token when on."""
    if not enabled():
        raise HTTPException(status_code=404, detail=f"the raw /mcp gateway is off; the owner can turn it on with {ENV}=1 (see docs/reference/authority-contract.md)")
    expected = ensure_token()
    given = (request.headers.get(HEADER) or "").strip()
    if not given or not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail=f"the raw /mcp gateway needs the {HEADER} header (the token is in the owner's data folder)")
