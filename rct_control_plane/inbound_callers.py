"""
Round 120, Bidirectional FDIA Shield step B3 (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): an outside program or agent that the owner registered by
name may ask this runtime for work, and it proves who it is with its own Ed25519 key on every request.

Until now a request from outside arrived through a door whose credential belonged to somebody else (the owner's API token, a chat channel's allowlist,
a webhook route's shared HMAC secret). None of them says WHICH outside program is asking, so the owner's policy could not give one partner more or
less than another. Here each caller is a key pair: the owner keeps only the PUBLIC key, the caller keeps its private key, and rule A decides per caller.

The owner declares callers in `<data home>/inbound_callers.json` (or the file named by DELENTIA_INBOUND_CALLERS):

    {"callers": [{"name": "partner-bot", "public_key_hex": "<64 hex>", "role": "partner", "max_per_minute": 20, "max_iterations": 5}]}

and `POST /v1/inbound/<name>` does this, refusing at the first failure, BEFORE the body is parsed for anything else:
  1. the caller is registered (an unknown name gets the same answer as a closed one);
  2. the body is at most 256 KB;
  3. the headers X-Delentia-Timestamp (within 5 minutes), X-Delentia-Nonce (16-128 printable characters) and X-Delentia-Signature are present;
  4. the signature verifies with the caller's registered public key over  "delentia-inbound-v1\\n<name>\\n<timestamp>\\n<nonce>\\n<sha256 of the body>";
  5. the nonce was never seen from this caller (kept 10 minutes, longer than the window), so a captured request cannot be sent again;
  6. A for the caller: the owner's policy maps the caller's principal `inbound-<name>` to the caller's role AND at least one rule names that role in
     allowed_roles. A caller the owner's policy does not name gets A = 0, however much evidence its request carries (the evidence is D; identity is A);
  7. the caller is under its rate.
Then the answer is 202 and the request runs as a governed episode (a job) in the namespace `inbound-<name>`, STARTED TAINTED like a webhook: the
signature proves who sent the request, not that its words are harmless, so nothing with a side effect runs without a human signature, and every tool
call is judged by the owner's policy with the caller's role.

What this does NOT do: it does not stop a registered caller's key from being stolen, it does not prove the request's content is true, and it does not
make the caller's words safe; it decides who may ask and what each asker may cause.

Apache 2.0 - Delentia Labs
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

CONFIG_ENV = "DELENTIA_INBOUND_CALLERS"
MAX_BODY = 256_000
MAX_AGE_S = 300
NONCE_KEEP_S = 600
SCHEME = "delentia-inbound-v1"
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
_ROLE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_NONCE = re.compile(r"^[A-Za-z0-9_.:-]{16,128}$")
_FORBIDDEN_FIELDS = ("private", "secret", "seed", "token")

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbound_nonces (
    caller  TEXT NOT NULL,
    nonce   TEXT NOT NULL,
    at      REAL NOT NULL,
    PRIMARY KEY (caller, nonce)
);
"""


@dataclass
class Caller:
    name: str
    public_key_hex: str
    role: str
    max_per_minute: int = 20
    max_iterations: int = 5

    @property
    def principal(self) -> str:
        return f"inbound-{self.name}"


def config_path() -> Path:
    from rct_control_plane.data_home import data_home
    named = os.environ.get(CONFIG_ENV, "").strip()
    return Path(named) if named else (data_home() or (Path.home() / ".delentia")) / "inbound_callers.json"


def load_callers() -> Tuple[Dict[str, Caller], List[str]]:
    """(callers by name, problems). A caller with any problem is left out (closed), never half-loaded."""
    path = config_path()
    if not path.exists():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, [f"{path} is not readable JSON: no caller is accepted"]
    raw = data.get("callers") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return {}, ["the file needs a list named callers"]
    callers: Dict[str, Caller] = {}
    problems: List[str] = []
    for i, entry in enumerate(raw[:200]):
        label = f"callers[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{label} must be an object")
            continue
        bad = [k for k in entry if any(word in k.lower() for word in _FORBIDDEN_FIELDS)]
        if bad:
            problems.append(f"{label} has a field that looks like a secret ({', '.join(bad)}): only the PUBLIC key belongs in this file; the caller is closed")
            continue
        name = str(entry.get("name", "")).strip()
        key = str(entry.get("public_key_hex", "")).strip().lower()
        role = str(entry.get("role", "")).strip()
        if not _NAME.match(name):
            problems.append(f"{label}.name must be 1-41 lower-case letters, digits, - or _")
            continue
        if name in callers:
            problems.append(f"{label}.name {name!r} is used twice; neither is accepted")
            callers.pop(name, None)
            continue
        if not _HEX64.match(key):
            problems.append(f"{label} ({name}): public_key_hex must be 64 hex characters (an Ed25519 public key)")
            continue
        if not _ROLE.match(role):
            problems.append(f"{label} ({name}): role must be 1-40 letters, digits, . _ -")
            continue
        try:
            per_min = max(1, min(600, int(entry.get("max_per_minute", 20))))
            iters = max(1, min(20, int(entry.get("max_iterations", 5))))
        except (TypeError, ValueError):
            problems.append(f"{label} ({name}): max_per_minute and max_iterations must be whole numbers")
            continue
        callers[name] = Caller(name=name, public_key_hex=key, role=role, max_per_minute=per_min, max_iterations=iters)
    return callers, problems


def message(caller: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    return f"{SCHEME}\n{caller}\n{timestamp}\n{nonce}\n{hashlib.sha256(body).hexdigest()}".encode("utf-8")


def sign_request(private_key: Any, caller: str, body: bytes, timestamp: Optional[int] = None, nonce: Optional[str] = None) -> Dict[str, str]:
    """The headers a caller sends (used by callers and by the tests). `private_key` is a cryptography Ed25519PrivateKey."""
    ts = str(int(time.time()) if timestamp is None else timestamp)
    n = nonce or os.urandom(16).hex()
    sig = private_key.sign(message(caller, ts, n, body)).hex()
    return {"X-Delentia-Timestamp": ts, "X-Delentia-Nonce": n, "X-Delentia-Signature": sig}


def verify_signature(caller: Caller, headers: Dict[str, str], body: bytes, now: float) -> Tuple[bool, str]:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    h = {k.lower(): v for k, v in headers.items()}
    ts, nonce, sig = h.get("x-delentia-timestamp", ""), h.get("x-delentia-nonce", ""), h.get("x-delentia-signature", "")
    if not ts or not nonce or not sig:
        return False, "missing signature headers"
    if not ts.isdigit() or abs(now - int(ts)) > MAX_AGE_S:
        return False, "timestamp outside the 5-minute window"
    if not _NONCE.match(nonce):
        return False, "nonce must be 16-128 printable characters"
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(caller.public_key_hex)).verify(bytes.fromhex(sig), message(caller.name, ts, nonce, body))
    except (ValueError, InvalidSignature):
        return False, "signature does not verify"
    return True, nonce


def caller_permitted(caller: Caller) -> Tuple[bool, str]:
    """A for the caller (step 6). Read from the policy the loop will judge with, so what is checked here is what is enforced there."""
    from rct_control_plane import fdia_policy
    policy, source = fdia_policy.effective_policy()
    if policy is None:
        return False, "there is no owner policy, so no outside caller has a rule (A = 0)"
    if policy.role_for(caller.principal) != caller.role:
        return False, f"the owner policy does not map {caller.principal} to the role {caller.role!r} (A = 0)"
    if not any(caller.role in r.allowed_roles for r in policy.rules):
        return False, f"no rule of the owner policy names the role {caller.role!r} (A = 0)"
    return True, source


class InboundService:
    def __init__(self, persistence: Any, jobs: Any):
        self._p = persistence
        self._jobs = jobs
        self._recent: Dict[str, Deque[float]] = {}
        with self._p._connect() as conn:
            conn.executescript(SCHEMA)

    def _audit(self, action: str, caller: str, extra: Dict[str, Any]) -> None:
        try:
            self._p.append_audit(entity_type="inbound_caller", entity_id=caller, action=action, actor=f"inbound-{caller}", changes=extra)
        except Exception:
            pass

    def _first_time(self, caller: str, nonce: str, now: float) -> bool:
        with self._p._connect() as conn:
            conn.execute("DELETE FROM inbound_nonces WHERE at < ?", (now - NONCE_KEEP_S,))
            if conn.execute("SELECT 1 FROM inbound_nonces WHERE caller = ? AND nonce = ?", (caller, nonce)).fetchone():
                return False
            conn.execute("INSERT INTO inbound_nonces (caller, nonce, at) VALUES (?, ?, ?)", (caller, nonce, now))
        return True

    def _under_rate(self, caller: Caller, now: float) -> bool:
        window = self._recent.setdefault(caller.name, deque())
        while window and window[0] < now - 60:
            window.popleft()
        if len(window) >= caller.max_per_minute:
            return False
        window.append(now)
        return True

    def handle(self, name: str, headers: Dict[str, str], body: bytes, now: Optional[float] = None) -> Tuple[int, Dict[str, Any]]:
        now = time.time() if now is None else now
        body_sha = hashlib.sha256(body).hexdigest()
        caller = load_callers()[0].get(name)
        if caller is None:
            self._audit("rejected", name[:41], {"reason": "unknown caller", "body_sha256": body_sha})
            return 401, {"error": "unknown caller"}
        if len(body) > MAX_BODY:
            self._audit("rejected", caller.name, {"reason": "body too large", "bytes": len(body)})
            return 413, {"error": "body too large"}
        ok, why = verify_signature(caller, headers, body, now)
        if not ok:
            self._audit("rejected", caller.name, {"reason": why, "body_sha256": body_sha})
            return 401, {"error": why}
        nonce = why
        if not self._first_time(caller.name, nonce, now):
            self._audit("rejected", caller.name, {"reason": "nonce used before (replay)", "body_sha256": body_sha})
            return 401, {"error": "nonce used before"}
        permitted, why = caller_permitted(caller)
        if not permitted:
            self._audit("refused", caller.name, {"reason": why, "body_sha256": body_sha})
            return 403, {"error": why}
        if not self._under_rate(caller, now):
            self._audit("rate_limited", caller.name, {"body_sha256": body_sha})
            return 429, {"error": "too many requests from this caller"}
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            return 400, {"error": "the body must be JSON"}
        goal = str(payload.get("goal") or "").strip() if isinstance(payload, dict) else ""
        if not goal:
            return 400, {"error": "a goal is required"}
        self._audit("accepted", caller.name, {"body_sha256": body_sha, "role": caller.role})
        try:
            job = self._jobs.submit(caller.principal, goal[:8000], max_iterations=caller.max_iterations,
                                    initial_taint=f"an inbound request from the registered caller {caller.name}")
        except Exception as exc:                                       # noqa: BLE001 - the caller gets a plain refusal, the audit row has the type
            self._audit("not_started", caller.name, {"error_type": type(exc).__name__})
            return 429, {"error": "the agent could not take this request now"}
        return 202, {"accepted": True, "job_id": job["id"], "caller": caller.name, "role": caller.role}


def keygen(name: str, out_dir: Path) -> Dict[str, str]:
    """A key pair for a caller: the private key is written to <out_dir>/<name>.ed25519.pem (0600 where the OS allows) for the CALLER to keep; the entry
    returned holds only the public key, for the owner's inbound_callers.json."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if not _NAME.match(name):
        raise ValueError("name must be 1-41 lower-case letters, digits, - or _")
    key = Ed25519PrivateKey.generate()
    out_dir.mkdir(parents=True, exist_ok=True)
    pem_path = out_dir / f"{name}.ed25519.pem"
    if pem_path.exists():
        raise FileExistsError(f"{pem_path} already exists; a key is never overwritten")
    pem_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    try:
        os.chmod(pem_path, 0o600)
    except OSError:
        pass
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return {"name": name, "public_key_hex": pub, "private_key_file": str(pem_path)}
