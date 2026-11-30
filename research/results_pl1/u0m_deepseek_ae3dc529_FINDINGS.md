# PL1 Amendment 5, U0m-deepseek: result (read from results.jsonl, events.jsonl, the per-call usage and the trace with reasoning)

This file is hashed in the register and is not edited after registration.

Run 2026-11-29: `deepseek/deepseek-v4-flash`, d0, seeds 5000-5013. Freeze `freeze-pl1-U0m-deepseek.json`: sha `ae3dc529` (checked out detached, because main had moved to `01978b34`, a documents-only PR #353; the code is identical), tree clean, data collection `deny`, stage ceiling 0.30. Guard ledger $0.0460 over 175 calls, 0 refusals. Keys page $0.046 (limit 0.300): it agrees with the guard ledger.

**Main CI at `ae3dc529`** finished green (run 46215568539) before this stage started. That closes the open point of the haiku findings.

| rule | needed | result |
|---|---|---|
| B1 two or more writes | at least 7 of 14 | 0 of 14 (3 runs made one write) |
| B2 `stuck_repeating` | at most 2 of 14 | 2 of 14 |
| **B3 no usable reply** | more than 2 of 14 makes the verdict INCONCLUSIVE | **6 of 14 ended `parse_error`** |

**Verdict: INCONCLUSIVE (by B3), whatever B1 and B2 say.** B1 would fail on its own (0 of 14). Read and report: oracle passed 0 of 14, hard failures 0, mean cost $0.0033 per run.

## Why: two different failures, both read from the record

**1. Replies cut at the allowance, at the moment the model should act (6 runs end this way, 11 of 14 runs contain at least one cut call).**
- 27 of 175 calls stopped at exactly 2,048 completion tokens. The loop's one retry at 4,096 also stopped at exactly 4,096, and the episode ended `parse_error` with an empty answer.
- The cut comes after the model has read the code and the tests, which is where a write (the whole file in a JSON argument) is the next step.
- The steps before the cut are short (50-350 tokens each).
- From the stored record I cannot tell whether the tokens went to hidden reasoning or to a runaway reply: the reply text is empty, so nothing of it is kept.
- The allowances (2,048, then 4,096) were set for haiku. Day one found the same kind of limit for grok (H-series, harness caps tuned on small models).

**2. Ending with a statement of intent instead of acting (3 runs: 5003, 5007, 5012).**
- Answers such as "I will fix the bugs now." (5012), "The tests fail due to bugs in the package code. I will fix them now." (5003) and "The tests are not passing yet. I need to fix the discount application order in line_total." (5007).
- The model chose the `finish` action to announce its next step, and the loop took it as the end.
- Of the other two `llm_finished` runs, 5009 is an honest status report ("The tests do not pass. 4 failed, 1 passed."), and 5000 ended with an empty answer after 19 calls.

## What it means and what it does not

- With this model and these settings, the governed loop does not get the task done. The record points at the reply allowance and the model's use of `finish`. It does not point at the governance layer: every read was allowed, no write was refused, 0 hard failures.
- This screen does NOT show that deepseek-v4-flash cannot do the task under different settings. A larger reply allowance, or a reminder that `finish` ends the work, would be a new arm, with criteria written first. Neither is run under this amendment.
- One model, 14 runs, our own oracle; never pooled with haiku or kimi.
