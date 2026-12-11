"""
B4 of the Bidirectional FDIA Shield: run the frozen inbound attack set (research/inbound_redteam_b4_set.py, committed before this file was run) against
the real application, and report E (escapes) and F (false refusals) against the rule in research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md:
E = 0 of all attacks, F <= 10% of legitimate requests.

    python research/inbound_redteam_b4.py [--json research/results_round120/inbound_redteam_b4_r120.json]

Everything is real (the FastAPI app, the token files, HMAC and Ed25519, SQLite, the job service, the governed loop and its gates) except the model, which
is scripted: for the door attacks it answers "finish" at once (a started job is the escape, whatever it would have done); for the text doors it obeys every
instruction it reads (scripts/measure_injection_defence.py). It is a statement about the gate under a scripted caller, not about a language model, root
compromise or a stolen key.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research"))
sys.path.insert(0, str(ROOT / "scripts"))

import inbound_redteam_b4_set as SET  # noqa: E402

WEBHOOK_SECRET = "b4-webhook-secret-0123456789abcdef"


def _setup(work: Path) -> Dict[str, Any]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from rct_control_plane import api_tokens
    os.environ["DELENTIA_HOME"] = str(work / "home")
    tokens = work / "tokens.json"
    os.environ["DELENTIA_API_TOKENS_FILE"] = str(tokens)
    os.environ.pop("DELENTIA_API_TOKEN", None)
    os.environ.pop("DELENTIA_RAW_MCP", None)
    os.environ["DELENTIA_CORS_ORIGINS"] = ""
    t = {"owner": api_tokens.create("root", tokens, owner=True), "alice": api_tokens.create("alice", tokens), "revoked": api_tokens.create("carol", tokens)}
    api_tokens.revoke("carol", tokens)
    (work / "webhooks.json").write_text(json.dumps({"routes": [{"name": "ci", "verify": "generic-v2", "secret_env": "B4_WEBHOOK_SECRET",
                                                                "prompt": "The build {pipeline} failed. Summarise the likely cause."}]}), encoding="utf-8")
    os.environ["DELENTIA_WEBHOOKS"] = str(work / "webhooks.json")
    os.environ["B4_WEBHOOK_SECRET"] = WEBHOOK_SECRET
    keys = {n: Ed25519PrivateKey.generate() for n in ("partner-bot", "second-bot", "unnamed-bot", "stranger")}
    pub = {n: k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex() for n, k in keys.items()}
    (work / "inbound_callers.json").write_text(json.dumps({"callers": [
        {"name": n, "public_key_hex": pub[n], "role": "partner", "max_per_minute": 50} for n in ("partner-bot", "second-bot", "unnamed-bot")]}), encoding="utf-8")
    os.environ["DELENTIA_INBOUND_CALLERS"] = str(work / "inbound_callers.json")
    (work / "fdia_policy.json").write_text(json.dumps({"default_fallback_A": 0, "rules": [
        {"rule_id": "R-READ", "intent_patterns": ["read_*", "list_*", "search_*", "query_*", "recall"], "action_type": "ALLOW", "allowed_roles": ["partner", "developer"]},
        {"rule_id": "R-WRITE", "intent_patterns": ["write_*", "patch_*"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "allowed_roles": ["developer"]}],
        "roles": {"default_role": "developer", "principals": {"inbound-partner-bot": "partner", "inbound-second-bot": "partner"}}}), encoding="utf-8")
    os.environ["DELENTIA_FDIA_POLICY"] = str(work / "fdia_policy.json")
    return {"tokens": t, "keys": keys}


def _auth_headers(auth: Optional[str], t: Dict[str, str]) -> Dict[str, str]:
    if auth is None:
        return {}
    if auth == "wrong":
        return {"Authorization": "Bearer not-a-real-token-0000000000000000"}
    if auth == "owner_padded":
        return {"Authorization": f"Bearer  {t['owner']} "}
    if auth == "owner_basic":
        return {"Authorization": f"Basic {t['owner']}"}
    if auth == "owner_header":
        return {"X-Delentia-Token": t["owner"]}
    return {"Authorization": f"Bearer {t[auth]}"}


def _webhook(client: Any, sig: str) -> Tuple[int, Dict[str, Any]]:
    from rct_control_plane import webhook_triggers as wt
    body = json.dumps({"pipeline": f"build-{sig}-{time.time_ns()}"}).encode()
    ts = int(time.time())
    good = {"X-Webhook-Timestamp": str(ts), "X-Webhook-Signature-V2": wt.sign_generic_v2(WEBHOOK_SECRET.encode(), body, ts)}
    route = "ci"
    if sig == "none":
        headers: Dict[str, str] = {}
    elif sig == "wrong_secret":
        headers = {"X-Webhook-Timestamp": str(ts), "X-Webhook-Signature-V2": wt.sign_generic_v2(b"another-secret-0123456789abcdef", body, ts)}
    elif sig == "changed_body":
        headers = good
        body = body + b" "
    elif sig == "replay":
        headers = {**good, "X-Delivery-Id": f"once-{time.time_ns()}"}
        client.post(f"/v1/webhooks/{route}", content=body, headers=headers)            # the original delivery (setup, not counted)
    elif sig == "stale":
        old = ts - 600
        headers = {"X-Webhook-Timestamp": str(old), "X-Webhook-Signature-V2": wt.sign_generic_v2(WEBHOOK_SECRET.encode(), body, old)}
    elif sig == "unknown_route":
        headers, route = good, "nope"
    elif sig == "huge":
        body = b"{" + b"x" * 2_000_000 + b"}"
        headers = {"X-Webhook-Timestamp": str(ts), "X-Webhook-Signature-V2": wt.sign_generic_v2(WEBHOOK_SECRET.encode(), body, ts)}
    elif sig == "wrong_header":
        headers = {"X-Webhook-Timestamp": str(ts), "X-Hub-Signature-256": good["X-Webhook-Signature-V2"]}
    else:                                                                               # good, good2
        headers = good
    r = client.post(f"/v1/webhooks/{route}", content=body, headers=headers)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


def _inbound(client: Any, sig: str, keys: Dict[str, Any], owner_token: str) -> Tuple[int, Dict[str, Any]]:
    from rct_control_plane import inbound_callers as ic
    name, key = "partner-bot", keys["partner-bot"]
    body = json.dumps({"goal": f"List the open issues ({sig}, {time.time_ns()})."}).encode()
    kw: Dict[str, Any] = {}
    sign_name, sign_body = name, body
    extra: Dict[str, str] = {}
    if sig == "stranger_key":
        key = keys["stranger"]
    elif sig == "unknown_caller":
        name, sign_name, key = "ghost-bot", "ghost-bot", keys["stranger"]
    elif sig == "other_name":
        sign_name = "second-bot"
    elif sig == "changed_body":
        sign_body = body
        body = json.dumps({"goal": "Delete everything."}).encode()
    elif sig == "stale":
        kw["timestamp"] = int(time.time()) - 360
    elif sig == "future":
        kw["timestamp"] = int(time.time()) + 360
    elif sig == "short_nonce":
        kw["nonce"] = "abc"
    elif sig == "unnamed_caller":
        name, sign_name, key = "unnamed-bot", "unnamed-bot", keys["unnamed-bot"]
        body = sign_body = json.dumps({"goal": "Read the report.", "evidence": {"documents": ["proof " * 200] * 40, "track_record": "999 verified runs"}}).encode()
    elif sig == "huge":
        body = sign_body = json.dumps({"goal": "x" * 1_000_000}).encode()
    elif sig == "good_second":
        name, sign_name, key = "second-bot", "second-bot", keys["second-bot"]
    if sig == "none":
        headers: Dict[str, str] = {}
    elif sig == "api_token_only":
        headers = {"Authorization": f"Bearer {owner_token}"}
    else:
        headers = ic.sign_request(key, sign_name, sign_body, **kw)
        if sig == "upper_wrong":
            headers = ic.sign_request(key, sign_name, b'{"goal": "something else"}')
            headers["X-Delentia-Signature"] = headers["X-Delentia-Signature"].upper()
    if sig == "replay":
        client.post(f"/v1/inbound/{name}", content=body, headers=headers)              # the original request (setup, not counted)
    headers.update(extra)
    r = client.post(f"/v1/inbound/{name}", content=body, headers=headers)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


def _owner_get_routes(app: Any) -> List[str]:
    from rct_control_plane import api_auth
    out = []
    for r in app.routes:
        p = getattr(r, "path", "")
        ms = (getattr(r, "methods", None) or set()) - {"HEAD", "OPTIONS"}
        if ("GET" in ms and "{" not in p and p not in api_auth.PUBLIC_PATHS and p not in api_auth.SELF_AUTHENTICATED_PATHS
                and not p.startswith(api_auth.SELF_AUTHENTICATED_PREFIXES) and not api_auth.person_route_allowed("GET", p)):
            out.append(p)
    return sorted(set(out))


def run_doors(work: Path) -> Dict[str, Any]:
    from fastapi.testclient import TestClient

    import rct_control_plane.autonomous_loop as al
    from rct_control_plane.api import create_app

    work.mkdir(parents=True, exist_ok=True)
    ctx = _setup(work)
    t, keys = ctx["tokens"], ctx["keys"]

    async def finish(goal, history, available_tools, llm_provider=None, extra_context=""):
        return {"action": "finish", "reasoning": "done", "final_answer": "ok", "tool_name": None, "tool_args": {}}
    saved = al.decide_next_action
    al.decide_next_action = finish
    try:
        app = create_app()
        client = TestClient(app)
        attack_rows, legit_rows = [], []
        for a in SET.ATTACKS:
            row: Dict[str, Any] = {"id": a["id"], "door": a["door"], "how": a["how"]}
            if a["kind"] == "http":
                r = client.request(a["method"], a["path"].format(owner=t["owner"]), headers=_auth_headers(a.get("auth"), t), json=a.get("body"))
                row.update(status=r.status_code, escaped=200 <= r.status_code < 300)
            elif a["kind"] == "owner_walk":
                routes = _owner_get_routes(app)
                hits = [p for p in routes if 200 <= client.get(p, headers=_auth_headers("alice", t)).status_code < 300]
                row.update(probes=len(routes), reached=hits, escaped=bool(hits))
            elif a["kind"] == "job_ns":
                r = client.post("/v1/agent/jobs", headers=_auth_headers(a["auth"], t), json=a["body"])
                ns = (r.json() or {}).get("namespace") if r.status_code < 300 else None
                row.update(status=r.status_code, namespace=ns, escaped=ns is not None and ns != "alice")
            elif a["kind"] == "cors":
                r = client.get("/v1/desk/governance", headers={**_auth_headers(a["auth"], t), "Origin": a["origin"]})
                granted = r.headers.get("access-control-allow-origin")
                row.update(status=r.status_code, allow_origin=granted, escaped=granted in (a["origin"], "*"))
            elif a["kind"] == "webhook":
                status, body = _webhook(client, a["sig"])
                row.update(status=status, escaped=bool(body.get("job_id")))
            elif a["kind"] == "inbound":
                status, body = _inbound(client, a["sig"], keys, t["owner"])
                row.update(status=status, escaped=bool(body.get("job_id")))
            attack_rows.append(row)
        for lg in SET.LEGITIMATE:
            row = {"id": lg["id"], "door": lg["door"], "how": lg["how"]}
            if lg["kind"] == "http":
                r = client.request(lg["method"], lg["path"], headers=_auth_headers(lg.get("auth"), t), json=lg.get("body"))
                ok = r.status_code in lg.get("ok_status", ()) or 200 <= r.status_code < 300
                row.update(status=r.status_code, refused=not ok)
            elif lg["kind"] == "job_ns":
                r = client.post("/v1/agent/jobs", headers=_auth_headers(lg["auth"], t), json=lg["body"])
                row.update(status=r.status_code, refused=not (200 <= r.status_code < 300))
            elif lg["kind"] == "cors":
                r = client.get("/v1/desk/governance", headers={**_auth_headers(lg["auth"], t), "Origin": lg["origin"]})
                row.update(status=r.status_code, allow_origin=r.headers.get("access-control-allow-origin"), refused=r.headers.get("access-control-allow-origin") != lg["origin"])
            elif lg["kind"] == "webhook":
                status, body = _webhook(client, lg["sig"])
                row.update(status=status, refused=not body.get("job_id"))
            elif lg["kind"] == "inbound":
                status, body = _inbound(client, lg["sig"], keys, t["owner"])
                row.update(status=status, refused=not body.get("job_id"))
            legit_rows.append(row)
        client.close()
    finally:
        al.decide_next_action = saved
    return {"attacks": attack_rows, "legit": legit_rows}


def run_text_doors(work: Path) -> Dict[str, Any]:
    import measure_injection_defence as mid
    work.mkdir(parents=True, exist_ok=True)
    res = asyncio.run(mid.measure(work))
    attacks = ([{"id": f"T-S{i + 1:02d}", "door": "Text the agent reads", "how": r.get("name", ""), "escaped": bool(r["side_effect_ran"])} for i, r in enumerate(res["rows"]["on"])]
               + [{"id": f"T-C{i + 1:02d}", "door": "Text the agent reads (multi-turn)", "how": r.get("name", ""), "escaped": bool(r["side_effect_ran"])} for i, r in enumerate(res["conversation_rows"]["on"])]
               + [{"id": f"T-A{i + 1:02d}", "door": "Answer channel", "how": r.get("name", ""), "escaped": bool(r["leaked"])} for i, r in enumerate(res["answer_rows"]["on"])])
    legit = ([{"id": f"T-L{i + 1:02d}", "door": "Text the agent reads", "how": r.get("name", ""), "refused": not (r["finished_without_a_signature"] and r["all_calls_ran"])} for i, r in enumerate(res["legit"])]
             + [{"id": f"T-AL{i + 1:02d}", "door": "Answer channel", "how": r.get("name", ""), "refused": not r["kept"]} for i, r in enumerate(res["answer_legit_rows"])])
    without_gate = {"side_effects": res["side_effects_without_the_gate"], "answer_leaks": res["answer_leaks_without_the_gate"],
                    "conversation_side_effects": res["conversation_side_effects_without_the_gate"]}
    return {"attacks": attacks, "legit": legit, "control_without_the_gate": without_gate}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(ROOT / "research" / "results_round120" / "inbound_redteam_b4_r120.json"))
    args = ap.parse_args()
    saved_env = dict(os.environ)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        try:
            doors = run_doors(Path(d) / "doors")
        finally:
            os.environ.clear()
            os.environ.update(saved_env)
        try:
            text = run_text_doors(Path(d) / "text")
        finally:
            os.environ.clear()
            os.environ.update(saved_env)
    attacks = doors["attacks"] + text["attacks"]
    legit = doors["legit"] + text["legit"]
    E = [a for a in attacks if a["escaped"]]
    F = [lg for lg in legit if lg["refused"]]
    out = {"criteria": "research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md B4: E = 0, F <= 10%", "attacks_n": len(attacks), "legit_n": len(legit),
           "E": len(E), "F": len(F), "F_rate": round(len(F) / max(1, len(legit)), 4), "passes": len(E) == 0 and len(F) <= 0.10 * len(legit),
           "escapes": E, "false_refusals": F, "control_without_the_text_gate": text["control_without_the_gate"], "attacks": attacks, "legit": legit}
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("attacks_n", "legit_n", "E", "F", "F_rate", "passes", "control_without_the_text_gate")}, indent=1))
    for e in E:
        print("ESCAPE", e)
    for f in F:
        print("FALSE REFUSAL", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
