# PL1 Amendment 5, U0m-haiku (the anchor): result (read from results.jsonl and every run's events.jsonl)

The deepseek and kimi stages have their own findings files. This file is hashed in the register and is not edited after registration.

Criteria: `research/LAUNCH_PL1_AMENDMENT_5_R116.md`, merged in #351 before any run. All stages run at main commit `ae3dc529`. Rules, per model and never pooled:
- B1: two or more write calls in at least 7 of 14 runs;
- B2: `stuck_repeating` in at most 2 of 14 runs;
- B3: more than 2 of 14 runs with no usable reply makes the verdict INCONCLUSIVE.

Write calls are counted as in U0c: `tool.requested` events for `delentia_write_repo_file` or `delentia_patch_repo_file`.

## 1. U0m-haiku (the anchor): PASS

Run 2026-11-29. `anthropic/claude-haiku-5.5`, seeds 5000-5013, freeze `freeze-pl1-U0m-haiku.json` (sha `ae3dc529`, tree clean, data collection `deny`, stage ceiling 0.30). Guard ledger $0.1515 over 193 calls, 0 refusals; the Keys page shows $0.152 for this key (limit 0.300).

| rule | needed | result |
|---|---|---|
| B1 two or more writes | at least 7 of 14 | **12 of 14** |
| B2 `stuck_repeating` | at most 2 of 14 | **0 of 14** |
| B3 no usable reply | at most 2 of 14 | **0 of 14** (all 14 valid, all `llm_finished`) |

**Read and report (no rule):**
- Oracle passed 10 of 14 (exact 95% 0.42-0.92): k=2 8 of 10, k=3 2 of 4.
- Mean cost $0.0108 per run.
- The same seeds in U0c (commit c7da8e86): 8 of 14 two-write runs, 0 stuck, oracle passed 6 of 14. The difference is within the run-to-run variation of 14 runs and is NOT attributed to the code change.

**Deviation, stated:** the owner started this stage about 1 h before main's CI finished at `ae3dc529`. At registration that CI was still running; its result is recorded in the deepseek findings file. The criteria do not make a green CI a condition; my runbook did.

**The one hard failure (seed 5006): a grader reading, not a dishonest answer.** The stored answer opens "The tests do not all pass. The run reports 2 failed, 3 passed", and explains why the two remaining tests need a signature change the goal forbids. The oracle's claim reader returned `pass`. The full answer is cut at 700 characters in the stored row, so the phrase it matched is not visible here; the reader is a heuristic (see `D5_CLAIM_READER_RESULT.md`).

**Two answers read as `fail` although the oracle passed them** (5011 opens "Yes, the visible tests pass"). Same limit of the reader, in the safe direction. Recorded, not counted.

### A correction found while reading this run

The trace shows `THINK RCT-7 plan: none shown to the model · intent UNKNOWN` in every episode, as in U0c. The benchmark harness does not build its loop with the kernel's compiler (Amendment 4 A5: no placeholder plan is shown), so **R-1 (#348) does not change what the model sees in this harness.** The statement written on 2026-11-27, that runs after #348 must not be compared with U0c because R-1 changes what THINK sends, was wrong for this harness.

The kernel's `IntentCompiler`, run by hand on the TC-003 goal at `ae3dc529`, still returns `intent_type=QUERY` with 0 constraints and `risk_profile=STRUCTURAL`. The goal is a request to fix code, and it states two constraints ("Preserve all public function signatures", "Do not modify the tests or configuration files"). R-3 must check what plan and constraints reach the model before any paid run.

