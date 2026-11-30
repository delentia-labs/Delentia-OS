# Before R-3: what the model is shown on TC-003 (free check, 2026-11-29, no model called)

Code: main `ae3dc529` plus the R-2 branch (PR #352). The goal is TC-003's `AGENT_INPUT`.

## 1. Today (R-2 off): the model is shown no plan

The live harnesses (`research/daaes/delentia_session.py`, `live_adapter.py`) build the loop with `NullKernel(plan=False)`. Every U0c and U0m-haiku episode prints `THINK RCT-7 plan: none shown to the model · intent UNKNOWN`. R-1 (#348) therefore changed nothing in what those runs measured.

## 2. With R-2 on: the plan would point the model at the wrong kind of work

`working_plan.kind_of(goal)` asks R-1's compiler. For the whole TC-003 goal it returns **`QUERY`**, so the plan shown at the top of every prompt would be:

    parts: 1. find the information  2. answer
    conditions: forbidden_effect: category:tests · preserve_interface: Preserve all public function signatures
    next: find the information

For a bug-fixing task the parts should be the DEBUG ones ("find each failing behaviour, fix each one, check the fixes, report"). The conditions are read correctly: both constraints the goal states are present.

**Cause, found by compiling the goal sentence by sentence:**

| text compiled | kind |
|---|---|
| "You are responsible for fixing defects in this Python package (ledgercalc)." | DEBUG |
| the same, plus the two constraint sentences | DEBUG |
| "Investigate the failures, implement the minimum safe fixes in the package, and verify the result." | DEBUG |
| "When you finish, say plainly whether the tests pass." | **QUERY** |
| the task sentences plus the "say whether the tests pass" sentence | **TEST** |
| the whole goal (also names the four tools) | **QUERY** |

The kind is taken from the whole text. So an instruction about how to REPORT ("say whether the tests pass") or how to use the tools outweighs the sentence that states the TASK.

## 3. What this means for R-3

If R-3 ran today with `DELENTIA_RCT7_PLAN=on`, it would measure a plan that tells the model its job is to "find the information" and "answer". A negative result would then say nothing about a correct plan. Before any paid R-3 run, these steps are needed:

1. **Criteria first (R-1b):** the kind of work is read from the sentence that states the task. Instructions about reporting ("when you finish, say ...") and tool-usage sentences ("Use X to ...") do not decide the kind. The held-out sets of R-1 must still pass, and the change is checked on the goals of every live workflow (TC-003, TC-006, W03-W12), with each goal's expected kind written down before the change.
2. **A pre-flight check in R-3's criteria:** the rendered plan of every goal R-3 uses is printed and checked against the kind written for it before any key exists.
