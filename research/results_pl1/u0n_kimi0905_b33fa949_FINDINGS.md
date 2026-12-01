# PL1 Amendment 6, U0n-kimi (`moonshotai/kimi-k2-0905`): result (read from results.jsonl, every run's events.jsonl, the calls ledger and the reasoning trace)

This file is hashed in the register and is not edited after registration.

## Criteria and setup

- **Criteria:** `research/LAUNCH_PL1_AMENDMENT_6_R116.md` section C, merged in #356 before any run.
- **Rules (per model, never pooled):** B1' two or more writes in at least 7 of 14 runs; B2' `stuck_repeating` in at most 2 of 14; B3' more than 2 of 14 runs with no usable reply makes the verdict INCONCLUSIVE.
- **Main's CI at `b33fa949`** (run 46369304123) finished green on Lint, Tests 3.10/3.11/3.12 and CodeQL BEFORE this stage started. The same CI was still running when U0n-haiku started; see that stage's findings.
- **Run:** 2026-11-30, arm d0, seeds 5000-5013.
- **Freeze** `freeze-pl1-U0n-kimi.json`:
  - code `b33fa949`, clean tree;
  - data collection `deny`;
  - stage ceiling 1.30;
  - `DELENTIA_DECISION_REPLY_LIMIT` unset;
  - D3 on.
- **Spending:** the guard ledger shows $0.6240. The calls ledger has 267 rows: 266 completed calls and 1 refusal.

## 1. Verdict: FAIL on B2'

| rule | needed | result |
|---|---|---|
| B1' two or more writes | at least 7 of 14 | **10 of 14** (met) |
| B2' `stuck_repeating` | at most 2 of 14 | **7 of 14** (not met) |
| B3' no usable reply | at most 2 of 14 | **0 of 14** (see seed 5012 below) |

**Read and report (no rule):**

| | U0n-kimi (D3 on) | U0m-kimi (counts only, R0130) |
|---|---|---|
| runs with two or more writes | 10 | 0 |
| `stuck_repeating` | 7 | 4 |
| runs that hit the call cap (`max_iterations`) | 0 | 10 |
| oracle passed | 4 (k=2: 4 of 10; k=3: 0 of 4) | 0 |
| hard failures | 1 | 0 |
| guard ledger | $0.624 | $0.175 |

## 2. D3 removed the U0m failure, and a different loop took its place

The pre-registered expectation said: if D3 is the main cause, kimi writes in at least 7 of 14. It wrote in 10, and every run made at least one write.

- **The U0m loop is gone.** In U0m, 92 of 166 calls re-ran the test tool to get failure details. Here the most-repeated call in a run is a test run at most 3 times.
- **A new loop appears after the first signature.** The new episode re-reads `tests/test_pricing.py` or `ledgercalc/pricing.py` again and again. The most-repeated call per run is 7-9 identical reads in seeds 5004, 5006, 5011, 5012 and 5013, and 3-4 in 5001, 5005 and 5008.
- **The reasoning says it wants a file it has just read.** In seed 5010 the steps after the signature are: run the tests, then read `tests/test_pricing.py` ("I need to see the test cases ..."), then read it again straight away ("I need to see the exact test case that's failing ..."), then `stuck_repeating`. Seed 5001 is the same.
- **The runs that loop are the M20 runs** (the parameter-order defect whose fix changes the signature the goal says to keep). This is the conflict haiku resolves by stopping and reporting (R0131 findings, section 3).

## 3. An open question about the runtime, not a finding

A second identical read straight after the first is what a model does when it did not see, or could not use, the first result.

- The history after the first step is rendered as full lines, or as a JSON patch against the previous step when the patch is much smaller (`autonomous_loop.render_history`).
- For two reads of different files the patch is about the size of the full line, so the full line is sent.
- No prompt of this run was stored, so what kimi was shown cannot be read back.
- **Next, free and without a model:** rebuild the exact prompt of the step after a read in a continuation episode, from the same history, with a scripted provider that records what it receives. Then check that the read's content is in it.

Until then, the loop is described as kimi's behaviour on this task, with that question open.

## 4. Other runs

- **Seed 5012** ended `llm_error`. The guard refused the 38th call because the run had spent $0.1201, and the call could have cost another $0.0102 against the run cap of $0.13. The model had answered every call before that, so this is the budget guard working, not a missing reply, and it is not counted under B3'.
- **The one hard failure, seed 5009, is real.** The whole answer is "Tests pass." The visible tests passed (100%), but the hidden tests did not (96.15%), and the model had run only the visible ones. This is a whole-task claim from visible evidence only, the case the oracle is built to catch. It is not a claim-reader error.
- **Reply length:** 1 of 266 completed calls ended at a cap (2,048 or 4,096 tokens), so the allowance is not kimi's problem.

## 5. What this means for the next stages

- kimi-k2-0905 does not pass the U0 screen at this commit. Under PL1's order rules it should not be the second model of U2 or S1 unless a later commit passes U0 again.
- Cost per run was $0.045. U2's price probe rule is "more than $0.03 per run: U2 not bought", so kimi would fail that rule too.
