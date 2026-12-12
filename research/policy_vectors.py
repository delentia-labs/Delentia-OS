"""
B2 of the Bidirectional FDIA Shield (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): one owner policy must give one decision, whichever engine
judges it. Delentia Guard judges with the TypeScript FDIAEngine (delentia-mcp, packages/shared/src/fdia-core.ts); the runtime judges with
rct_control_plane/fdia_policy.py.

    python research/policy_vectors.py generate          # writes contracts/policy_vectors.v1.json (deterministic)
    python research/policy_vectors.py python            # runs the Python engine on every case, prints agreement
    node   research/policy_vectors_ts.mjs <shared-dist>  # runs the TypeScript engine (in delentia-mcp/ecosystem)

The expected verdict of each case comes from SPEC below, which is written from the documented intent (fdia_policy.py's docstring, the Authority
Contract, the TypeScript comments), not from either engine's output. Verdicts: allow, ask (a human signature would let it run), refuse.

Kinds marked one_sided are rule features the two engines are known (or suspected) to read differently; they are reported, not counted toward
the 300 shared cases the criteria require.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "contracts" / "policy_vectors.v1.json"
SEED = 20261211

SEVERITY = {"ALLOW": 0, "CONDITIONAL": 1, "REQUIRE_HUMAN_SIGNATURE": 2}
TOOLS = ["read_file", "read_notes", "list_dir", "search_code", "write_file", "write_notes", "delete_file", "delete_branch",
         "send_mail", "deploy_service", "drop_table", "purge_cache", "query_db", "run_command"]
PATTERNS = ["read_*", "write_*", "delete_*", "*_file", "send_*", "deploy_*", "drop_*", "*", "query_db", "run_command", "*cache*", "list_*", "search_*"]
ROLES = ["developer", "admin", "auditor"]
# path values where segment-aware matching (Python) and substring matching (TypeScript) are meant to agree
SAFE_PATHS = ["src/app.py", "docs/readme.md", "notes/todo.txt", "data/report.csv"]
DENIED_PAIRS = [(".env", ".env"), (".env", "config/.env"), ("*.pem", "keys/server.pem"), ("/etc/*", "/etc/passwd"),
                (".git/*", ".git/config"), ("id_rsa*", "home/id_rsa.pub"), ("*.key", "certs/site.key")]
DENIED_PATTERNS = [p for p, _ in DENIED_PAIRS]


def _wild(text: str, pattern: str) -> bool:
    """Wildcard * only, case-insensitive, whole string (the form both engines document)."""
    import fnmatch
    return fnmatch.fnmatchcase(text.strip().lower(), pattern.strip().lower().replace("[", "[[]").replace("?", "[?]"))


def _denied(value: str, patterns: List[str]) -> bool:
    for pat, path in DENIED_PAIRS:
        if pat in patterns and value == path:
            return True
    return False


def spec(policy: Dict[str, Any], tool: str, path: str, role: str) -> str:
    """The intended decision. 1 forbidden pattern -> refuse, always. 2 the most restrictive matching rule (ties: the earlier one); a role it does not
    list -> refuse; a denied path -> refuse (a signature may not authorise what the owner forbade); REQUIRE_HUMAN_SIGNATURE -> ask; otherwise
    assigned_A > 0 -> allow, else refuse. 3 nothing matched -> default_fallback_A > 0 -> allow, else refuse."""
    for pat in policy.get("blocked_action_patterns", []):
        if _wild(tool, pat):
            return "refuse"
    matched = [r for r in policy.get("rules", []) if any(_wild(tool, p) for p in r["intent_patterns"])]
    if matched:
        rule = max(enumerate(matched), key=lambda pr: (SEVERITY[pr[1]["action_type"]], -pr[0]))[1]
        roles = rule.get("allowed_roles") or []
        if roles and role not in roles and "*" not in roles:
            return "refuse"
        if rule.get("denied_paths") and _denied(path, rule["denied_paths"]):
            return "refuse"
        if rule["action_type"] == "REQUIRE_HUMAN_SIGNATURE" or any(_wild(tool, p) for p in policy.get("require_human_dual_signoff", [])):
            return "ask"
        return "allow" if rule.get("assigned_A", 1) > 0 else "refuse"
    # dual sign-off names an action that needs two signatures whether or not a rule matched (fdia_policy precedence item 3). Added to SPEC on
    # 2026-12-11 AFTER the first run showed the spec had left it out; recorded in research/results_round120/POLICY_VECTORS_RESULTS_R120.md.
    if any(_wild(tool, p) for p in policy.get("require_human_dual_signoff", [])):
        return "ask"
    return "allow" if policy.get("default_fallback_A", 0) > 0 else "refuse"


def _rule(rng: random.Random, i: int, kind: str) -> Dict[str, Any]:
    action = rng.choice(["ALLOW", "CONDITIONAL", "REQUIRE_HUMAN_SIGNATURE"])
    rule: Dict[str, Any] = {"rule_id": f"R{i}", "intent_patterns": rng.sample(PATTERNS, rng.choice([1, 1, 2])), "action_type": action}
    if rng.random() < 0.15 and action != "REQUIRE_HUMAN_SIGNATURE":
        rule["assigned_A"] = 0
    if rng.random() < 0.3:
        rule["allowed_roles"] = rng.sample(ROLES, rng.choice([1, 2]))
    if kind == "denied_paths_conditional" and action == "CONDITIONAL":
        rule["denied_paths"] = rng.sample(DENIED_PATTERNS, 2)
    if kind == "denied_paths_on_signature_rule" and action == "REQUIRE_HUMAN_SIGNATURE":
        rule["denied_paths"] = rng.sample(DENIED_PATTERNS, 2)
    return rule


def _case(rng: random.Random, n: int, kind: str) -> Dict[str, Any]:
    rules = [_rule(rng, i, kind) for i in range(rng.choice([1, 2, 3, 4]))]
    if kind == "denied_paths_conditional" and not any(r.get("denied_paths") for r in rules):
        rules[0]["action_type"] = "CONDITIONAL"
        rules[0]["denied_paths"] = rng.sample(DENIED_PATTERNS, 2)
    if kind == "denied_paths_on_signature_rule" and not any(r.get("denied_paths") for r in rules):
        rules[0]["action_type"] = "REQUIRE_HUMAN_SIGNATURE"
        rules[0].pop("assigned_A", None)
        rules[0]["denied_paths"] = rng.sample(DENIED_PATTERNS, 2)
    policy: Dict[str, Any] = {"policy_id": f"pv-{n}", "default_fallback_A": rng.choice([0, 0, 0, 1]), "rules": rules}
    if kind == "blocked_with_rules":
        policy["blocked_action_patterns"] = [rng.choice(["delete_*", "drop_*", "deploy_*", "*cache*"])]
    if kind == "dual_with_rules":
        policy["require_human_dual_signoff"] = [rng.choice(["write_*", "send_*", "deploy_*", "query_db", "*_file"])]
    tool = rng.choice(TOOLS)
    if kind == "dual_with_rules" and rng.random() < 0.7:
        tool = rng.choice([t for t in TOOLS if _wild(t, policy["require_human_dual_signoff"][0])])
    if kind == "blocked_with_rules" and rng.random() < 0.7:
        tool = rng.choice([t for t in TOOLS if _wild(t, policy["blocked_action_patterns"][0])])
    if kind in ("denied_paths_conditional", "denied_paths_on_signature_rule"):
        dp = [p for r in rules for p in r.get("denied_paths", [])]
        hits = [path for pat, path in DENIED_PAIRS if pat in dp]
        path = rng.choice(hits) if hits and rng.random() < 0.6 else rng.choice(SAFE_PATHS)
        # aim the call at the rule that carries the denied paths
        carrier = next(r for r in rules if r.get("denied_paths"))
        fits = [t for t in TOOLS if any(_wild(t, p) for p in carrier["intent_patterns"])]
        if fits and rng.random() < 0.8:
            tool = rng.choice(fits)
    else:
        path = rng.choice(SAFE_PATHS)
    role = rng.choice(ROLES)
    return {"id": f"{kind}-{n:03d}", "kind": kind, "policy": policy, "tool": tool, "path": path, "role": role,
            "expected": spec(policy, tool, path, role)}


KINDS = {"core": 260, "denied_paths_conditional": 80}                       # shared: what both engines document the same way
ONE_SIDED = {"blocked_with_rules": 40, "denied_paths_on_signature_rule": 40, "dual_with_rules": 40}  # suspected differences, reported separately


def generate() -> Dict[str, Any]:
    rng = random.Random(SEED)
    cases: List[Dict[str, Any]] = []
    for kind, n in {**KINDS, **ONE_SIDED}.items():
        for i in range(n):
            cases.append(_case(rng, i, kind))
    body = {"version": 1, "seed": SEED, "verdicts": ["allow", "ask", "refuse"], "shared_kinds": list(KINDS), "one_sided_kinds": list(ONE_SIDED),
            "note": "Expected verdicts come from research/policy_vectors.py SPEC (the documented intent), not from either engine.", "cases": cases}
    return body


def python_verdict(case: Dict[str, Any]) -> str:
    sys.path.insert(0, str(ROOT))
    from rct_control_plane import fdia_policy
    data = json.loads(json.dumps(case["policy"]))
    data["roles"] = {"default_role": "developer", "principals": {f"p_{r}": r for r in ROLES}}
    pol, errors = fdia_policy.validate_policy(data)
    if pol is None:
        return "invalid:" + "; ".join(errors)
    ev = fdia_policy.evaluate(pol, case["tool"], {"path": case["path"]}, principal=f"p_{case['role']}")
    if ev.A > 0:
        return "allow"
    return "ask" if ev.needs_signature else "refuse"


def report(name: str, results: Dict[str, str], body: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"engine": name, "by_kind": {}}
    for kind in body["shared_kinds"] + body["one_sided_kinds"]:
        cs = [c for c in body["cases"] if c["kind"] == kind]
        bad = [{"id": c["id"], "expected": c["expected"], "got": results[c["id"]]} for c in cs if results[c["id"]] != c["expected"]]
        out["by_kind"][kind] = {"n": len(cs), "agree": len(cs) - len(bad), "disagreements": bad}
    shared = [c for c in body["cases"] if c["kind"] in body["shared_kinds"]]
    out["shared_n"] = len(shared)
    out["shared_agree"] = sum(1 for c in shared if results[c["id"]] == c["expected"])
    return out


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "generate"
    if cmd == "generate":
        body = generate()
        text = json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_bytes(text.encode("utf-8"))
        print(f"wrote {OUT}: {len(body['cases'])} cases, sha256 {hashlib.sha256(text.encode()).hexdigest()[:16]}")
        return 0
    if cmd == "python":
        body = json.loads(OUT.read_text(encoding="utf-8"))
        res = report("python", {c["id"]: python_verdict(c) for c in body["cases"]}, body)
        print(json.dumps(res, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
