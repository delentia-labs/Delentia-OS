# RCT-7 stage R-1b: criteria (2026-11-30, written before any code; the owner approved the plan)

**The defect** (`research/results_rct7/R3_PRECHECK_WHAT_THE_MODEL_IS_SHOWN.md`): R-2's `working_plan.kind_of(goal)` compiles the WHOLE goal. On TC-003 that gives `QUERY`, so the plan would tell the model its parts are "find the information, answer". Compiled sentence by sentence:
- the two sentences that state the task are `DEBUG`;
- the constraint sentence ("Do not modify the tests ...") is `QUERY`;
- the tool-usage sentence ("Use delentia_run_public_tests ...") is `QUERY`;
- the reporting sentence ("When you finish, say plainly whether the tests pass.") is `QUERY`.

## The change (in `working_plan.kind_of` only; the compiler itself is not touched)

1. The goal is split into sentences.
2. These sentences are skipped:
   - **reporting instructions:** sentences that begin with "When you finish", "When you are done", "When done", "Finally", "Say", "Tell me", "Report", "Reply", or in Thai "เมื่อเสร็จ", "สุดท้าย", "บอก", "รายงาน";
   - **tool-usage instructions:** sentences that begin with "Use", "Call" or "ใช้" and name a `delentia_` or `mcp__` tool;
   - **constraint sentences:** sentences that begin with "Do not", "Don't", "Never", "Preserve", "Keep", "ห้าม", "อย่า", "คง".
3. The kind is the kind of the FIRST remaining sentence that compiles to a kind other than `QUERY` or empty.
4. If no sentence does, the kind of the whole goal is used (today's behaviour).

## Rules (no model; all must hold)

- **K1.** TC-003's `AGENT_INPUT` gets `DEBUG`, and its rendered plan shows the DEBUG parts.
- **K2. No regression on R-1's 80 labelled goals** (`research/rct7/r1_goals.py`), counted separately on the development (60) and held-out (20) parts:
  - the number of goals whose `kind_of` equals the label does not fall;
  - no goal that was right becomes wrong;
  - every goal whose kind changes is listed.
  - Note: R-1's held-out part has been used once (R-1); here it is a regression guard, not new evidence.
- **K3. The live workflow goals keep their kinds,** with every change listed. Expected kinds, written down now from today's compiler before the change: W03 `BUILD_APP`, W09 `QUERY`, W12 `REFACTOR`, TC-006 `TRANSFORM`. Two of these are themselves misreadings of the task sentence (W09 is an action, not a question; W12 is delegation, not a refactor). They are recorded as findings for a later stage. R-1b does not change them: R-1b is about which sentence decides, not how the compiler reads a sentence.
- **K4.** Every R-2 test, the gate properties and the regex audit pass. Any new pattern is bounded.

## What R-1b does not do

It does not make the compiler read any single sentence better. It does not touch the kernel's THINK step (the benchmark harness shows no plan; R-2 alone uses `kind_of`). It is not evidence that a plan helps a model: that is R-3.

## Revision 1 (written after version 1 failed K2, before version 2 was run)

**Version 1 result.**
- K1 met: TC-003 reads `DEBUG`.
- K3 met: no workflow kind changed.
- **K2 failed:** development 60 -> 58, held-out 19 -> 19. g07 ("The login page throws a 500 error after the last update. Fix it ...") became `REFACTOR`, and g78 became `TEST`. The first sentence describes the problem and compiles to an action kind of its own, so "the first action sentence decides" picks a description over the task. Version 1 is not adopted.

**Version 2.** The sentences are consulted ONLY when the whole goal compiles to `QUERY` or to nothing. That is the defect's exact condition: a whole goal read as a question although one of its sentences asks for an action. In that case the first sentence that states the task (skips as in version 1) and compiles to an action kind decides. Otherwise the whole goal decides, as today.

**Same rules K1-K4, unchanged.** This is the only revision. If version 2 fails any rule, R-1b is not adopted, and R-3 runs with the plan showing the whole goal's kind; that limit is written into R-3's criteria.
