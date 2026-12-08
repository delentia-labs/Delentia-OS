# C1 / F2: an explicit default decision for every side-effect tool (criteria, Round 120)

Written 2026-12-08, before any code change. Plan: `research/FOUNDATION_CLOSURE_PLAN_R117.md` (C1, F2).

## What is wrong today

Under the default starter (`argaware`, used when the owner wrote no policy file), five tools that are TAINT_GATED
but not in `RISKY_TOOLS` run with no signature in an episode that has read no outside text, because they fall
into the catch-all rule `R-OTHER-ACTIONS` (ALLOW). Measured on main `b414fbca` with `fdia_policy.effective_policy()`:
`delentia_process_intent`, `delentia_check_reminders`, `delentia_cron_delete`, `delentia_export_session_state`,
`delentia_remember` are all in `R-OTHER-ACTIONS`.

## The Architect's decision (2026-12-08)

Follow the design of F2: `delentia_remember` does not ask; the other four are governed by explicit FDIA A rules
that ask for a signature. ("ไม่ต้องถามอิงตามการออกแบบได้เลย")

* `delentia_remember` stays free because it writes only to the caller's own memory, the loop records its origin,
  a memory stored after outside text is refused as a pinned rule (P14) and taints any episode that recalls it.

## Change

In the argument-aware starter (and so in `planfirst`, which uses the same rules):

1. `R-SIDE-EFFECTS` (REQUIRE_HUMAN_SIGNATURE, 1 signature) for `process_intent`, `check_reminders`, `cron_delete`,
   `export_session_state`.
2. `R-OWN-MEMORY` (ALLOW, A = 1) for `remember`, written as its own rule so the decision is visible by name.
3. These tools leave `R-OTHER-ACTIONS`.

The other starters (`balanced`, `careful`, `strict`) are not changed in this step.

## Pass criteria (all must hold)

* K1. Under the default starter, each of the four tools evaluates to "needs a signature" with rule `R-SIDE-EFFECTS`
  in a clean episode; `remember` evaluates to allow with rule `R-OWN-MEMORY`.
* K2. A new test fails if any tool that is TAINT_GATED and not in `RISKY_TOOLS` is matched in the default starter only
  by `R-OTHER-ACTIONS` (so a new tool cannot fall through by accident).
* K3. The Authority Contract table (`scripts/authority_table.py --check`) is regenerated and its drift test passes;
  the four rows read `ask` in the clean column.
* K4. Nothing else moves: every other tool's rule and decision in the default starter is unchanged (compared before
  and after, tool by tool).
* K5. The related suites pass: argaware (round 67), authority contract (round 118), tool classification (round 60),
  plan-first (round 101), autonomy modes (round 117), the scripted pipeline harness (`scripts/full_pipeline_cases.py`).
* K6. The change is reported as a TIGHTENING by `fdia_policy_history` if an owner copies the new starter over the old.

## Not claimed

This closes C1 for the default starter only. C2 (constraints checked before the action), C3 (a pinned rule is
advice, not a permission) and C5 (the shell is not a sandbox) stay open.
