# B2 results: one decision for one policy (2026-12-11)

The criteria are in `research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md` (committed at `936b6d1f` before any code). The vectors are in `contracts/policy_vectors.v1.json`, made by `research/policy_vectors.py`. That file is deterministic (seed 20261211) and has 460 cases.

## Result

| Kind | n | Python | TypeScript, before | TypeScript, after delentia-mcp #13 |
|---|---|---|---|---|
| core (shared) | 260 | 260 | 260 | 260 |
| denied_paths_conditional (shared) | 80 | 80 | 80 | 80 |
| **shared total** | **340** | **340 (100%)** | **340 (100%)** | **340 (100%)** |
| blocked_with_rules | 40 | 40 | **28** | 40 |
| denied_paths_on_signature_rule | 40 | 40 | **21** | 40 |
| dual_with_rules | 40 | 40 | **15** | 40 |
| **all** | **460** | **460** | **391** | **460** |

**The criteria rule (at least 300 shared cases, 100% agreement on both sides) is met.**

The three kinds that were suspected to be read differently did differ. Every difference was the TypeScript engine (Delentia Guard and the Workers) being **looser** than the policy says:

1. **Forbidden patterns were ignored whenever the policy had rules.**
   - Under the default policy that ships, `search_exfiltrate_secrets`, `get_export_credentials`, `update_truncate_table` and `read_wipe_logs` got A = 1.
   - Yet the same policy forbids `*exfiltrate*`, `*export_credentials*`, `*truncate*` and `*wipe*`.
2. **Dual sign-off was ignored whenever the policy had rules.** `modify_financial_ledger` ran unsigned on the CONDITIONAL write rule.
3. **Denied paths were read only on CONDITIONAL rules.**
   - A signature rule with `.env` denied accepted a signature for `.env`.
   - Through Guard, this was offered as a human approval, because Guard decides "approvable" from the rule name alone.

All three are fixed in delentia-mcp #13, test first:
- 7 tests, 5 of which fail on the old code; one goes through Guard itself.
- `npm run test:all`: 305 passed, 0 failed.

The Workers are not redeployed; a redeploy needs the owner's yes.

## Disclosed change to the spec

The first run showed that the spec had left out the documented precedence item 3: dual sign-off applies whether or not a rule matches.
- Under the first spec, an action on the dual list with fallback A = 1 would run with no signature, which is looser than the documented intent.
- The spec was corrected **after** seeing that run. The correction is marked in `research/policy_vectors.py`.
- The correction made the spec stricter, never looser.

## Notes

- The TypeScript engine merges a policy given as an **object** with the bundled default lists, so it inherits forbidden and dual patterns. A policy given as a string or file is not merged, and that is how Guard loads `--policy`. The vectors use the string form. The object form (the Workers' `configure_policy`) is stricter, not looser.
- The vectors cover the rule kinds both engines document. They do not cover:
  - Python-only features: `when`/`unless` argument conditions, `jury_tier`, `thin_data_asks`, `plan_first`;
  - TypeScript-only features: Architect tokens inside the call, legacy `allowed_roles` maps.
- Denied-path values are chosen where segment matching (Python) and substring matching (TypeScript) are meant to agree.
  - On look-alike names such as `my.envelope.txt`, TypeScript is **stricter**: a substring of `.env` matches.
  - That is a known difference and is not counted.
