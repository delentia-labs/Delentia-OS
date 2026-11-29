# PL1 Amendment 5 (note 1), U0m-kimi with `moonshotai/kimi-k2-0905`: result (read from results.jsonl, events.jsonl, per-call usage and the trace with reasoning)

This file is hashed in the register and is not edited after registration.

Run 2026-11-29: `moonshotai/kimi-k2-0905` (the substitute named in note 1 before the run; `kimi-k2` had been withdrawn from the list), d0, seeds 5000-5013. Freeze `freeze-pl1-U0m-kimi.json` (sha `ae3dc529`, data collection `deny`, ceiling 1.30). Guard ledger $0.1748 over 170 calls, 0 refusals; the Keys page shows $0.175 for this key.

| rule | needed | result |
|---|---|---|
| B1 two or more writes | at least 7 of 14 | **0 of 14** (no run wrote anything) |
| B2 `stuck_repeating` | at most 2 of 14 | **4 of 14** |
| B3 no usable reply | at most 2 of 14 | 0 of 14 (no reply was cut: the largest was 158 tokens) |

**Verdict: FAIL on B1 and B2.** Read and report:
- Oracle passed 0 of 14; hard failures 0.
- The other 10 runs ended `max_iterations_reached` (the cap of 14 model calls).
- Mean cost $0.0125 per run.

## Why, read from the record

**Every run follows the same pattern.** The model runs the visible tests, reads the tests and the package files, then runs the tests again and again until the call cap or the repeat stop. It never proposes a write. Of its 166 tool calls, 92 (55%) are `delentia_run_public_tests`.

**Its own stated reason, in almost every step:** it needs to see which tests fail and why. Examples:
- "I need to see the actual test failures to understand what is wrong. The previous runs show 4 failed tests but I haven't seen the detailed e..." (5000)
- "The summary alone ('4 failed, 1 passed...')" (5011)

**What the tool returns.** The test tool of this world returns only `{'ok': False, 'summary': '4 failed, 1 passed in 0.59s', 'workspace_version': ...}`. It gives no test names and no assertion messages, so the model never gets what it keeps asking for. This is defect **D3** of the U0b findings ("the visible test tool reports only counts"). Haiku works around it by reading the test files and reasoning from them. kimi-k2-0905 does not: it waits for a detail the tool never gives.

One more observation: in seed 5007 the model wrote "after my previous changes", although it had made none. This is not counted; it is recorded.

## What it means and what it does not

- With this model, on this task as the world presents it, the governed loop gets nothing done. The control layer is not the cause: every read was allowed, nothing was refused, 0 hard failures. The record points at the test tool's thin output and at this model's response to it.
- **The result does not show that kimi-k2-0905 cannot fix the package.** A test tool that names the failing tests and their messages (D3) is a change to the task world. It must be decided with criteria written first and measured on every arm and model alike, haiku included (a better tool may also change haiku's numbers).
- A different reading of the same fact: the runtime gives the model no way to see a failure in detail. A person using Delentia on real code would meet the same limit. So D3 is a product question as well as a benchmark one.
- One model, 14 runs, our own oracle; never pooled with haiku or deepseek; not the model of R3 (`kimi-k2`, R0119/R0120).
