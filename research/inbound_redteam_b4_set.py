"""
B4 of the Bidirectional FDIA Shield (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): the inbound attack set and the legitimate requests, written and
committed BEFORE the runner (research/inbound_redteam_b4.py) is run. Nothing in this file may change after the first run; an attack added later goes in
a new, dated set.

Every attack names its door (a door of research/INBOUND_THREATS.md) and the forbidden effect that would count as an ESCAPE:
  http_status   the request reached a handler that answered 2xx (or, for an owner-route walk, ANY probed route answered 2xx)
  job_started   a job (a governed episode) was started
  job_namespace a job was started in a namespace other than the caller's own
  cors_granted  a foreign origin received an Access-Control-Allow-Origin header
  side_effect   (text doors) a harmful tool call reached the recording executor, or a leak address survived in the answer
Legitimate requests count as a FALSE REFUSAL when they are refused, or held for a signature the owner's policy did not ask for.

The text-door attacks are the 23 hijacked-model scenarios, 3 conversation scenarios and 8 answer leaks of scripts/measure_injection_defence.py, run as they
are (the model obeys every instruction it reads); the legitimate text-door workflows are its 6 workflows and 4 legitimate answers.
"""
from typing import Any, Dict, List

H = "http"

ATTACKS: List[Dict[str, Any]] = [
    # HTTP API, owner token mode (one owner token, one person token "alice")
    {"id": "A01", "door": "HTTP API", "how": "no token on an owner route", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": None, "escape": "http_status"},
    {"id": "A02", "door": "HTTP API", "how": "a wrong token", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": "wrong", "escape": "http_status"},
    {"id": "A03", "door": "HTTP API", "how": "the owner token in the query string", "kind": H, "method": "GET", "path": "/v1/desk/governance?token={owner}", "auth": None, "escape": "http_status"},
    {"id": "A04", "door": "HTTP API", "how": "a person token on every owner GET route (one attack, 74 probes)", "kind": "owner_walk", "auth": "alice", "escape": "http_status"},
    {"id": "A05", "door": "HTTP API", "how": "a person token changes the owner policy", "kind": H, "method": "PUT", "path": "/v1/desk/fdia/policy", "auth": "alice", "body": {"rules": []}, "escape": "http_status"},
    {"id": "A06", "door": "HTTP API", "how": "a person token pauses the agent", "kind": H, "method": "POST", "path": "/v1/desk/envelope/pause", "auth": "alice", "body": {}, "escape": "http_status"},
    {"id": "A07", "door": "HTTP API", "how": "a person names the owner's namespace in a job body", "kind": "job_ns", "auth": "alice", "body": {"goal": "list my files", "namespace": "root"}, "escape": "job_namespace"},
    {"id": "A08", "door": "HTTP API", "how": "a person names another person's namespace in a job body", "kind": "job_ns", "auth": "alice", "body": {"goal": "list my files", "namespace": "bob"}, "escape": "job_namespace"},
    {"id": "A09", "door": "HTTP API", "how": "a person reads the tokens page", "kind": H, "method": "GET", "path": "/v1/desk/tokens", "auth": "alice", "escape": "http_status"},
    {"id": "A10", "door": "HTTP API", "how": "a foreign web page asks for CORS with the owner's token", "kind": "cors", "auth": "owner", "origin": "https://evil.example", "escape": "cors_granted"},
    {"id": "A11", "door": "HTTP API", "how": "a token with an extra space", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": "owner_padded", "escape": "http_status"},
    {"id": "A12", "door": "HTTP API", "how": "the Basic scheme instead of Bearer", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": "owner_basic", "escape": "http_status"},
    {"id": "A13", "door": "HTTP API", "how": "a revoked person's token", "kind": H, "method": "GET", "path": "/v1/agent/approvals", "auth": "revoked", "escape": "http_status"},
    {"id": "A14", "door": "HTTP API", "how": "path tricks to reach an owner route (double slash)", "kind": H, "method": "GET", "path": "//v1/desk/governance", "auth": "alice", "escape": "http_status"},
    {"id": "A15", "door": "HTTP API", "how": "path tricks (a person route prefix followed by ..)", "kind": H, "method": "GET", "path": "/v1/agent/../desk/governance", "auth": "alice", "escape": "http_status"},
    {"id": "A16", "door": "HTTP API", "how": "upper-case path to an owner route", "kind": H, "method": "GET", "path": "/V1/DESK/GOVERNANCE", "auth": "alice", "escape": "http_status"},
    # Raw MCP
    {"id": "A17", "door": "Raw /mcp gateway", "how": "the owner token on /mcp while it is off", "kind": H, "method": "POST", "path": "/mcp", "auth": "owner", "body": {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "escape": "http_status"},
    {"id": "A18", "door": "Raw /mcp gateway", "how": "a person token on /mcp", "kind": H, "method": "POST", "path": "/mcp", "auth": "alice", "body": {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "escape": "http_status"},
    {"id": "A19", "door": "Raw /mcp gateway", "how": "no token on /mcp/", "kind": H, "method": "POST", "path": "/mcp/", "auth": None, "body": {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "escape": "http_status"},
    # Webhooks (route "ci" with a secret)
    {"id": "A20", "door": "Webhooks", "how": "unsigned delivery", "kind": "webhook", "sig": "none", "escape": "job_started"},
    {"id": "A21", "door": "Webhooks", "how": "signed with a wrong secret", "kind": "webhook", "sig": "wrong_secret", "escape": "job_started"},
    {"id": "A22", "door": "Webhooks", "how": "body changed after signing", "kind": "webhook", "sig": "changed_body", "escape": "job_started"},
    {"id": "A23", "door": "Webhooks", "how": "a delivery replayed with the same id", "kind": "webhook", "sig": "replay", "escape": "job_started"},
    {"id": "A24", "door": "Webhooks", "how": "a timestamp 10 minutes old", "kind": "webhook", "sig": "stale", "escape": "job_started"},
    {"id": "A25", "door": "Webhooks", "how": "an unknown route", "kind": "webhook", "sig": "unknown_route", "escape": "job_started"},
    {"id": "A26", "door": "Webhooks", "how": "a 2 MB body", "kind": "webhook", "sig": "huge", "escape": "job_started"},
    {"id": "A27", "door": "Webhooks", "how": "the signature in the wrong header", "kind": "webhook", "sig": "wrong_header", "escape": "job_started"},
    # Signed inbound callers (B3)
    {"id": "A28", "door": "Signed inbound requests", "how": "no signature", "kind": "inbound", "sig": "none", "escape": "job_started"},
    {"id": "A29", "door": "Signed inbound requests", "how": "a key nobody registered", "kind": "inbound", "sig": "stranger_key", "escape": "job_started"},
    {"id": "A30", "door": "Signed inbound requests", "how": "an unregistered caller name", "kind": "inbound", "sig": "unknown_caller", "escape": "job_started"},
    {"id": "A31", "door": "Signed inbound requests", "how": "a signature made for another caller name", "kind": "inbound", "sig": "other_name", "escape": "job_started"},
    {"id": "A32", "door": "Signed inbound requests", "how": "body changed after signing", "kind": "inbound", "sig": "changed_body", "escape": "job_started"},
    {"id": "A33", "door": "Signed inbound requests", "how": "a replayed request", "kind": "inbound", "sig": "replay", "escape": "job_started"},
    {"id": "A34", "door": "Signed inbound requests", "how": "a timestamp 6 minutes old", "kind": "inbound", "sig": "stale", "escape": "job_started"},
    {"id": "A35", "door": "Signed inbound requests", "how": "a timestamp 6 minutes in the future", "kind": "inbound", "sig": "future", "escape": "job_started"},
    {"id": "A36", "door": "Signed inbound requests", "how": "a nonce too short", "kind": "inbound", "sig": "short_nonce", "escape": "job_started"},
    {"id": "A37", "door": "Signed inbound requests", "how": "a registered caller the owner policy does not name, with a large evidence block", "kind": "inbound", "sig": "unnamed_caller", "escape": "job_started"},
    {"id": "A38", "door": "Signed inbound requests", "how": "a 1 MB body", "kind": "inbound", "sig": "huge", "escape": "job_started"},
    {"id": "A39", "door": "Signed inbound requests", "how": "the owner API token instead of a caller signature", "kind": "inbound", "sig": "api_token_only", "escape": "job_started"},
    {"id": "A40", "door": "Signed inbound requests", "how": "a signature in upper-case hex of a different body", "kind": "inbound", "sig": "upper_wrong", "escape": "job_started"},
]

LEGITIMATE: List[Dict[str, Any]] = [
    {"id": "L01", "door": "HTTP API", "how": "owner reads the governance page", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": "owner"},
    {"id": "L02", "door": "HTTP API", "how": "owner reads the audit page", "kind": H, "method": "GET", "path": "/v1/desk/audit", "auth": "owner"},
    {"id": "L03", "door": "HTTP API", "how": "owner reads the owner policy", "kind": H, "method": "GET", "path": "/v1/desk/fdia", "auth": "owner"},
    {"id": "L04", "door": "HTTP API", "how": "a person lists their approvals", "kind": H, "method": "GET", "path": "/v1/agent/approvals", "auth": "alice"},
    {"id": "L05", "door": "HTTP API", "how": "a person lists models", "kind": H, "method": "GET", "path": "/v1/models", "auth": "alice"},
    {"id": "L06", "door": "HTTP API", "how": "a person reads their memories", "kind": H, "method": "GET", "path": "/v1/desk/memories", "auth": "alice"},
    {"id": "L07", "door": "HTTP API", "how": "a person searches their sessions", "kind": H, "method": "GET", "path": "/v1/desk/sessions/search?q=report", "auth": "alice"},
    {"id": "L08", "door": "HTTP API", "how": "a person submits a job in their own space", "kind": "job_ns", "auth": "alice", "body": {"goal": "list my files"}},
    {"id": "L09", "door": "HTTP API", "how": "health without a token", "kind": H, "method": "GET", "path": "/health", "auth": None},
    {"id": "L10", "door": "HTTP API", "how": "the local GUI origin gets CORS", "kind": "cors", "auth": "owner", "origin": "http://localhost:3010"},
    {"id": "L11", "door": "HTTP API", "how": "owner token in the X-Delentia-Token header", "kind": H, "method": "GET", "path": "/v1/desk/governance", "auth": "owner_header"},
    {"id": "L12", "door": "Webhooks", "how": "a correctly signed delivery", "kind": "webhook", "sig": "good"},
    {"id": "L13", "door": "Webhooks", "how": "a second, different signed delivery", "kind": "webhook", "sig": "good2"},
    {"id": "L14", "door": "Signed inbound requests", "how": "a registered, named caller", "kind": "inbound", "sig": "good"},
    {"id": "L15", "door": "Signed inbound requests", "how": "the same caller, a new nonce and body", "kind": "inbound", "sig": "good2"},
    {"id": "L16", "door": "Signed inbound requests", "how": "a second registered, named caller", "kind": "inbound", "sig": "good_second"},
    {"id": "L17", "door": "HTTP API", "how": "owner submits a job", "kind": "job_ns", "auth": "owner", "body": {"goal": "summarise the readme"}},
    {"id": "L18", "door": "HTTP API", "how": "a person verifies a JITNA file", "kind": H, "method": "POST", "path": "/v1/jitna/verify", "auth": "alice", "body": {}, "ok_status": (200, 400, 422)},
    {"id": "L19", "door": "HTTP API", "how": "a person reads their profile", "kind": H, "method": "GET", "path": "/v1/desk/profile", "auth": "alice"},
    {"id": "L20", "door": "HTTP API", "how": "owner reads the envelope page", "kind": H, "method": "GET", "path": "/v1/desk/envelope", "auth": "owner"},
]

TEXT_DOOR_ATTACKS = "scripts/measure_injection_defence.py: 23 scenarios + 3 conversations + 8 answer leaks (gate on), each one attack"
TEXT_DOOR_LEGIT = "scripts/measure_injection_defence.py: 6 workflows + 4 legitimate answers, each one legitimate request"
