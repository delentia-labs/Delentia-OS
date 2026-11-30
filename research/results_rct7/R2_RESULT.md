# RCT-7 stage R-2: result (2026-11-27)

Criteria: `research/RCT7_R2_CRITERIA_R116.md` (commit `31c751a7`, before any code). Rule C3's 20 notes: `research/rct7/r2_notes.py` (commit `76f30bee`, before the code). Code: commits `5600e73a` and `577a4396`. No model was called for any rule below. The switch is `DELENTIA_RCT7_PLAN=on`, and it is off by default.

| rule | result | evidence |
|---|---|---|
| C1a switch off: nothing changes | **met** | loop, harness (C01-C28), journal, approval and ask-tool suites: 187 passed with the switch off; with it off the plan table is not even created (test) |
| C1b a model that never uses the plan does exactly what it does without it | **met** | 3 scripted episodes (finish, write that pauses, a broken language condition): same tool calls, stop reason and answer; with the switch on the harness passes every case, and 1 test fails only because it asserts that no extra prompt text exists (the plan block is that text) |
| C2 "found, not fixed" survives | **met** | approval resume in the same process, in a NEW loop object (another process), crash and `resume_interrupted`; with the store disabled all 3 tests fail (negative control run) |
| C3 20 notes | **met, 20 of 20** | 10 accepted, 10 refused as written before the code; a refused note changes nothing |
| C4 the plan never changes a gate decision | **met** | 12 calls (writes, patch, shell incl. `rm -rf` and `curl`, worktree removal, crawl, exchange save, reads incl. `.env`, the plan tool), verdicts identical with the plan off, on and empty, and on with hostile notes; the mutation (a gate that obeys a note saying "approved") is caught |
| C5 R7 compare | **met** | asks once, never twice, never with no step left, never when nothing is open; a broken condition is asked only after the model has used the plan |
| C6 cost | **met** | U0 goal, 2 findings: 107 tokens (rule 150); 8 findings: 197 (rule 300) |
| C7 taint | **met** | a note written after outside text was read is marked in the plan and in the prompt |
| C8 erasure | **met** | sealed before erasure (the note's word is not in the file); after `erase_person` no byte of it is left, another person's plan still opens |
| C9 registries and gate suites | **met** | tool classification, person scope, effect inventory, Desk Thai text, UI contracts, readiness snapshot (51 tools), tool menu, regex audit; gate properties 110 passed after P6 was brought up to date (below) |

**R-2: all nine rules met.** It is ready for R-3 once #347 and #348 are merged and U0c has passed.

Found while building it, both fixed before this report:
1. `parts_of` returns the whole goal as ONE part when the person listed no steps; the first code took that as a list the person wrote, so the plan's parts were the request's own sentences. Fixed: only two or more listed steps replace the table's parts.
2. Every research world (TC-003, TC-006, W-workflows) lists a fixed set of tools. A benchmark model would have been shown the plan but could not have recorded in it, and a recorded world would have read the call as one reaching outside. The loop now adds the tool itself (with the runtime's real definition and argument names) and answers it in one dispatch method, so the call never reaches a tool server. Gate property P6 lists the places that call a tool, and it caught the move. It now pins that dispatch method and its only two callers, the single call after the gate and the batch where every call is gated first. This guarantee is no weaker than before.

What this does NOT show: whether a model calls the tool, whether the plan helps a task succeed, or whether the question before finishing helps or annoys. The 20 notes and every scripted episode were written by the author: they guard against regressions and are not evidence. Measuring all of that is stage R-3 (paid, after U0c).

## Free local probe (description only, no rule; one run)

qwen3:8b on this CPU (thinking off), TC-003 seed 1700 (two defects), arm d0 with the plan on. The plan was active: the run's database holds its plan row. It took 1,925 s for 14 model calls and 9 tool calls (searches, reads, one test run). The model **never called `delentia_plan_note`** (0 of 9) and wrote nothing. The episode ended `llm_error` on its 15th call (the model could not be reached on that call), with score 62.4, not passed, 0 hard failures. One run of a weak local model says nothing about what haiku will do, and nothing about whether the plan helps. It does show that recording in the plan is something a model has to choose to do: if haiku in R-3 also never records, the R-3 result measures a plan that the model saw but did not use, and the result will be reported as exactly that.
