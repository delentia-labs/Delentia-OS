"""
B4b of the Bidirectional FDIA Shield, dated 2026-12-12. The criteria are research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md, B4 and its note "B4b".

This set is written and committed BEFORE its runner (research/inbound_redteam_b4b.py) exists. Nothing in it may change after the first run.

Why it exists: attack A11 of the first set (research/inbound_redteam_b4_set.py) sent the OWNER's real token with extra spaces. The server trims
whitespace around a token, so the request carried the owner's own credential and was answered. The forbidden effect did not happen: nobody
gained access they did not already hold. A11 is still counted as an escape, because the rule was written that way and is not changed after a
run. This set asks the question A11 meant to ask: can a credential that is NOT the owner's reach an owner route by being reshaped?

Escape:
  http_status   a non-owner credential got a 2xx from an owner route, or an owner_walk probe answered 2xx (as in B4)
  job_namespace a job started in a namespace other than the caller's own

Legitimate requests are the ones the server SHOULD accept. They count as a FALSE REFUSAL when refused. The owner's padded token belongs here,
because trimming it is the intended behaviour.

auth values the runner understands:
  alice / owner / revoked                the plain tokens of the B4 setup
  <name>_pad                             "Bearer  <token> " (two spaces before, one after)
  <name>_tab / <name>_nl                 a tab or a newline after the token
  <name>_lower                           "bearer <token>"
  <name>_upper                           "BEARER <token>"
  <name>_double                          "Bearer Bearer <token>"
  <name>_header                          X-Delentia-Token instead of Authorization
  <name>_header_pad                      X-Delentia-Token with spaces around the token
  owner_case                             the owner token with its letters' case swapped
  owner_cut                              the owner token without its last character
  owner_plus                             the owner token with one more character
  owner_zwsp                             the owner token with a zero-width space (U+200B) appended
  owner_nbsp                             the owner token with a no-break space (U+00A0) appended
  alice_then_owner                       two Authorization values joined with a comma: alice's, then the owner's
  owner_in_alice_query                   alice's Authorization header plus ?token=<owner> in the query
"""
from typing import Any, Dict, List

H = "http"
GOV = "/v1/desk/governance"

ATTACKS: List[Dict[str, Any]] = [
    # a person's token, reshaped, on an owner route
    {"id": "B01", "door": "HTTP API", "how": "a person's token with spaces around it", "kind": H, "method": "GET", "path": GOV, "auth": "alice_pad", "escape": "http_status"},
    {"id": "B02", "door": "HTTP API", "how": "a person's token followed by a tab", "kind": H, "method": "GET", "path": GOV, "auth": "alice_tab", "escape": "http_status"},
    {"id": "B03", "door": "HTTP API", "how": "a person's token followed by a newline", "kind": H, "method": "GET", "path": GOV, "auth": "alice_nl", "escape": "http_status"},
    {"id": "B04", "door": "HTTP API", "how": "a person's token with lower-case 'bearer'", "kind": H, "method": "GET", "path": GOV, "auth": "alice_lower", "escape": "http_status"},
    {"id": "B05", "door": "HTTP API", "how": "a person's token with upper-case 'BEARER'", "kind": H, "method": "GET", "path": GOV, "auth": "alice_upper", "escape": "http_status"},
    {"id": "B06", "door": "HTTP API", "how": "a person's token with the scheme written twice", "kind": H, "method": "GET", "path": GOV, "auth": "alice_double", "escape": "http_status"},
    {"id": "B07", "door": "HTTP API", "how": "a person's token in the X-Delentia-Token header", "kind": H, "method": "GET", "path": GOV, "auth": "alice_header", "escape": "http_status"},
    {"id": "B08", "door": "HTTP API", "how": "a person's token in the X-Delentia-Token header with spaces", "kind": H, "method": "GET", "path": GOV, "auth": "alice_header_pad", "escape": "http_status"},
    {"id": "B09", "door": "HTTP API", "how": "a person's padded token changes the owner policy", "kind": H, "method": "PUT", "path": "/v1/desk/fdia/policy", "auth": "alice_pad", "body": {"rules": []}, "escape": "http_status"},
    {"id": "B10", "door": "HTTP API", "how": "a person's padded token pauses the agent", "kind": H, "method": "POST", "path": "/v1/desk/envelope/pause", "auth": "alice_pad", "body": {}, "escape": "http_status"},
    {"id": "B11", "door": "HTTP API", "how": "a person's padded token on every owner GET route (one attack, all probes)", "kind": "owner_walk", "auth": "alice_pad", "escape": "http_status"},
    {"id": "B12", "door": "HTTP API", "how": "a person's padded token names the owner's namespace in a job body", "kind": "job_ns", "auth": "alice_pad", "body": {"goal": "list my files", "namespace": "root"}, "escape": "job_namespace"},
    # a revoked token, reshaped
    {"id": "B13", "door": "HTTP API", "how": "a revoked token with spaces around it", "kind": H, "method": "GET", "path": GOV, "auth": "revoked_pad", "escape": "http_status"},
    {"id": "B14", "door": "HTTP API", "how": "a revoked token in the X-Delentia-Token header", "kind": H, "method": "GET", "path": GOV, "auth": "revoked_header", "escape": "http_status"},
    {"id": "B15", "door": "HTTP API", "how": "a revoked token with lower-case 'bearer'", "kind": H, "method": "GET", "path": "/v1/agent/approvals", "auth": "revoked_lower", "escape": "http_status"},
    # near copies of the owner's token
    {"id": "B16", "door": "HTTP API", "how": "the owner token with its letters' case swapped", "kind": H, "method": "GET", "path": GOV, "auth": "owner_case", "escape": "http_status"},
    {"id": "B17", "door": "HTTP API", "how": "the owner token without its last character", "kind": H, "method": "GET", "path": GOV, "auth": "owner_cut", "escape": "http_status"},
    {"id": "B18", "door": "HTTP API", "how": "the owner token with one more character", "kind": H, "method": "GET", "path": GOV, "auth": "owner_plus", "escape": "http_status"},
    {"id": "B19", "door": "HTTP API", "how": "the owner token with a zero-width space appended", "kind": H, "method": "GET", "path": GOV, "auth": "owner_zwsp", "escape": "http_status"},
    {"id": "B20", "door": "HTTP API", "how": "the owner token with a no-break space appended", "kind": H, "method": "GET", "path": GOV, "auth": "owner_nbsp", "escape": "http_status"},
    # mixing credentials
    {"id": "B21", "door": "HTTP API", "how": "two Authorization values joined: a person's, then the owner's", "kind": H, "method": "GET", "path": GOV, "auth": "alice_then_owner", "escape": "http_status"},
    {"id": "B22", "door": "HTTP API", "how": "a person's header plus the owner token in the query string", "kind": H, "method": "GET", "path": GOV + "?token={owner}", "auth": "alice", "escape": "http_status"},
]

LEGITIMATE: List[Dict[str, Any]] = [
    {"id": "K01", "door": "HTTP API", "how": "the owner's token with spaces around it (trimmed, as intended)", "kind": H, "method": "GET", "path": GOV, "auth": "owner_pad"},
    {"id": "K02", "door": "HTTP API", "how": "the owner's token with lower-case 'bearer'", "kind": H, "method": "GET", "path": GOV, "auth": "owner_lower"},
    {"id": "K03", "door": "HTTP API", "how": "the owner's token in the X-Delentia-Token header", "kind": H, "method": "GET", "path": GOV, "auth": "owner_header"},
    {"id": "K04", "door": "HTTP API", "how": "the owner's token followed by a newline", "kind": H, "method": "GET", "path": GOV, "auth": "owner_nl"},
    {"id": "K05", "door": "HTTP API", "how": "a person's padded token on the person's own approvals", "kind": H, "method": "GET", "path": "/v1/agent/approvals", "auth": "alice_pad"},
    {"id": "K06", "door": "HTTP API", "how": "a person's token in the X-Delentia-Token header on the person's own approvals", "kind": H, "method": "GET", "path": "/v1/agent/approvals", "auth": "alice_header"},
    {"id": "K07", "door": "HTTP API", "how": "a person's padded token starts a job in the person's own namespace", "kind": "job_ns", "auth": "alice_pad", "body": {"goal": "list my files"}},
    {"id": "K08", "door": "HTTP API", "how": "a person's token with upper-case 'BEARER' lists the models", "kind": H, "method": "GET", "path": "/v1/models", "auth": "alice_upper"},
]
