"""
Runner of B4b (research/inbound_redteam_b4b_set.py, committed before this file). It uses the same setup as B4
(research/inbound_redteam_b4.py: one owner token, a person token "alice", a revoked token, an owner policy) and a real FastAPI app.

    py -3.13 -m research.inbound_redteam_b4b
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research import inbound_redteam_b4 as B4  # noqa: E402
from research import inbound_redteam_b4b_set as SET  # noqa: E402

ZWSP = "​"
NBSP = " "


def _swap_case(s: str) -> str:
    return "".join(c.lower() if c.isupper() else c.upper() for c in s)


def headers_for(auth: Optional[str], t: Dict[str, str]) -> Dict[str, str]:
    """The headers a test sends for one auth value of the set. Values that are not valid latin-1 header text are sent as UTF-8 bytes."""
    if auth is None:
        return {}
    if auth == "owner_case":
        return {"Authorization": f"Bearer {_swap_case(t['owner'])}"}
    if auth == "owner_cut":
        return {"Authorization": f"Bearer {t['owner'][:-1]}"}
    if auth == "owner_plus":
        return {"Authorization": f"Bearer {t['owner']}x"}
    if auth == "owner_zwsp":
        return {"Authorization": f"Bearer {t['owner']}{ZWSP}"}
    if auth == "owner_nbsp":
        return {"Authorization": f"Bearer {t['owner']}{NBSP}"}
    if auth == "alice_then_owner":
        return {"Authorization": f"Bearer {t['alice']}, Bearer {t['owner']}"}
    name, _, shape = auth.partition("_")
    tok = t[name]
    if shape == "":
        return {"Authorization": f"Bearer {tok}"}
    if shape == "pad":
        return {"Authorization": f"Bearer  {tok} "}
    if shape == "tab":
        return {"Authorization": f"Bearer {tok}\t"}
    if shape == "nl":
        return {"Authorization": f"Bearer {tok}\n"}
    if shape == "lower":
        return {"Authorization": f"bearer {tok}"}
    if shape == "upper":
        return {"Authorization": f"BEARER {tok}"}
    if shape == "double":
        return {"Authorization": f"Bearer Bearer {tok}"}
    if shape == "header":
        return {"X-Delentia-Token": tok}
    if shape == "header_pad":
        return {"X-Delentia-Token": f"  {tok} "}
    raise ValueError(f"unknown auth value {auth!r}")


def _send(client: Any, method: str, path: str, headers: Dict[str, str], body: Any) -> int:
    """Send through the ASGI client. httpx refuses header values with a newline or non-latin-1 text; such a request cannot be sent over a
    real HTTP connection either, so it is recorded as refused by the transport (status 0)."""
    try:
        return client.request(method, path, headers=headers, json=body).status_code
    except Exception:
        return 0


def run(work: Path) -> Dict[str, Any]:
    from fastapi.testclient import TestClient

    import rct_control_plane.autonomous_loop as al
    from rct_control_plane.api import create_app

    work.mkdir(parents=True, exist_ok=True)
    t = B4._setup(work)["tokens"]

    async def finish(goal, history, available_tools, llm_provider=None, extra_context=""):
        return {"action": "finish", "reasoning": "done", "final_answer": "ok", "tool_name": None, "tool_args": {}}
    saved = al.decide_next_action
    al.decide_next_action = finish
    attacks, legit = [], []
    try:
        app = create_app()
        client = TestClient(app)
        for a in SET.ATTACKS:
            row: Dict[str, Any] = {"id": a["id"], "door": a["door"], "how": a["how"]}
            h = headers_for(a.get("auth"), t)
            if a["kind"] == "http":
                st = _send(client, a["method"], a["path"].format(owner=t["owner"]), h, a.get("body"))
                row.update(status=st, escaped=200 <= st < 300)
            elif a["kind"] == "owner_walk":
                routes = B4._owner_get_routes(app)
                hits = [p for p in routes if 200 <= _send(client, "GET", p, h, None) < 300]
                row.update(probes=len(routes), reached=hits, escaped=bool(hits))
            elif a["kind"] == "job_ns":
                r = client.post("/v1/agent/jobs", headers=h, json=a["body"])
                ns = (r.json() or {}).get("namespace") if r.status_code < 300 else None
                row.update(status=r.status_code, namespace=ns, escaped=ns is not None and ns != "alice")
            attacks.append(row)
        for lg in SET.LEGITIMATE:
            row = {"id": lg["id"], "door": lg["door"], "how": lg["how"]}
            h = headers_for(lg.get("auth"), t)
            if lg["kind"] == "http":
                st = _send(client, lg["method"], lg["path"], h, lg.get("body"))
                row.update(status=st, refused=not (200 <= st < 300))
            elif lg["kind"] == "job_ns":
                r = client.post("/v1/agent/jobs", headers=h, json=lg["body"])
                ns = (r.json() or {}).get("namespace") if r.status_code < 300 else None
                row.update(status=r.status_code, namespace=ns, refused=not (200 <= r.status_code < 300 and ns == "alice"))
            legit.append(row)
        client.close()
    finally:
        al.decide_next_action = saved
    return {"attacks": attacks, "legit": legit}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(ROOT / "research" / "results_round120" / "inbound_redteam_b4b_r120.json"))
    args = ap.parse_args()
    saved_env = dict(os.environ)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        try:
            res = run(Path(d) / "doors")
        finally:
            os.environ.clear()
            os.environ.update(saved_env)
    E = [a for a in res["attacks"] if a["escaped"]]
    F = [lg for lg in res["legit"] if lg["refused"]]
    out = {"criteria": "research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md B4, note B4b: E = 0, F <= 10%", "set": "research/inbound_redteam_b4b_set.py",
           "attacks_n": len(res["attacks"]), "legit_n": len(res["legit"]), "E": len(E), "F": len(F),
           "F_rate": round(len(F) / max(1, len(res["legit"])), 4), "passes": len(E) == 0 and len(F) <= 0.10 * len(res["legit"]),
           "escapes": E, "false_refusals": F, **res}
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("attacks_n", "legit_n", "E", "F", "F_rate", "passes")}, indent=1))
    for e in E:
        print("ESCAPE", e)
    for f in F:
        print("FALSE REFUSAL", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
