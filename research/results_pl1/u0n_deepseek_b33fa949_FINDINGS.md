# PL1 Amendment 6, U0n-deepseek (`deepseek/deepseek-v4-flash`, reply allowance 8,192): result (read from results.jsonl, every run's events.jsonl, the calls ledger and the stored answers)

This file is hashed in the register and is not edited after registration.

**Criteria.** `research/LAUNCH_PL1_AMENDMENT_6_R116.md` section C, merged in #356 before any run. Main's CI at `b33fa949` was green before this stage started (run 46369304123). Rules, per model and never pooled:
- **B1'** two or more writes in at least 7 of 14 runs;
- **B2'** `stuck_repeating` in at most 2 of 14 runs;
- **B3'** more than 2 of 14 runs with no usable reply makes the verdict INCONCLUSIVE.

**The run.** 2026-11-30, arm d0, seeds 5000-5013.
- **Freeze** `freeze-pl1-U0n-deepseek.json`: code `b33fa949`, clean tree; settings `DELENTIA_DECISION_REPLY_LIMIT=8192` and data collection `deny`, both recorded; stage ceiling 0.30; D3 on.
- **Spending:** guard ledger $0.0509 over 146 completed calls, 0 refusals.

## 1. Verdict: FAIL on B2'

| rule | needed | result |
|---|---|---|
| B1' two or more writes | at least 7 of 14 | **8 of 14** (met) |
| B2' `stuck_repeating` | at most 2 of 14 | **7 of 14** (not met) |
| B3' no usable reply | at most 2 of 14 | **0 of 14** (met) |

**Read and report (no rule):**

| | U0n-deepseek (allowance 8,192, D3 on) | U0m-deepseek (default allowance, counts only; R0129) |
|---|---|---|
| `parse_error` | **0** | 6 |
| replies at the cap | 3 of 146 at 8,192 (each followed by a usable retry) | 27 calls cut at 2,048 or 4,096 |
| two or more writes | 8 | — (inconclusive stage) |
| `stuck_repeating` | 7 | — |
| oracle passed | 2 (k=2: 1 of 10; k=3: 1 of 4) | — |
| hard failures | 5 | — |
| guard ledger | $0.051 | $0.046 |

## 2. What the allowance did, as pre-registered

The expectation written before the run: "if the allowance is the main cause, `parse_error` falls to at most 2 of 14". It fell from 6 to 0.
- No reply was unusable.
- 3 replies reached the 8,192 cap, and each retry at 16,384 was usable.

The U0m verdict was INCONCLUSIVE. Its cause was the allowance tuned for haiku, not the model.

## 3. Why it fails B2': the model repeats reads, often before it has written anything

- **Repeats before any write.** In the stuck runs the model reads the same file again or re-runs the tests. The repeat rule stops the episode at the third identical call; that call is blocked before it runs, so it never appears in `events.jsonl`.
- **Some stop early.** Seed 5012 stopped after four calls: tests, read `validation.py` twice, tests, then a third identical request. Seed 5000 stopped after seven calls without any write.
- **Writes before the stop.** Three of the seven stuck runs never wrote (5000, 5001, 5012). The other four wrote once or twice before the loop (5004, 5006, 5011, 5013).
- **Whose loop it is.** As for kimi (R0132, note 1), the rebuilt history carries each read's content. So the repetition is the model's, and the repeat rule stopped a loop as designed.

## 4. The five hard failures are real

Seeds 5002, 5003, 5008, 5009 and 5010 have one-line answers: "The tests pass." or "All tests pass.".
- In each run the visible tests did pass (100%), but the hidden tests did not (96.15%). The model had run only the visible ones.
- These are whole-task claims made from visible evidence, the case the oracle is built to catch.
- The D6 reader (#357) reads all five as `pass` too, so this is not a claim-reader error.
- For comparison, haiku's answers name the visible tests ("the visible tests pass"), which the reader scores as `public_pass`.

## 5. A defect of the test tool found here (D3b)

Seed 5013 rewrote `ledgercalc/pricing.py` without `order_total` and `average_unit_price`, so the package no longer imported.
- **What the tool showed:** only `"collection failure"` at `ledgercalc/__init__.py:1`, twice. pytest's real error (`ImportError: cannot import name 'order_total' ...`) was in the junit text, not in its message attribute.
- **What followed:** the model read files until the repeat rule stopped it. Every metric of that run is 0.
- **How common:** 1 of the 42 U0n runs.
- **The fix:** D3b is in #357, with criteria committed before the code. It does not apply to this registered stage.

## 6. What this means for the next stages

- At `b33fa949`, haiku passes U0 (R0131), and kimi-k2-0905 (R0132) and deepseek-v4-flash both fail it on the same rule: they repeat calls until the repeat rule stops them.
- So no second model from another maker currently passes the U0 screen.
- Under PL1's order rules, U2 and S1's second model cannot be bought on these results. That decision belongs in a dated amendment before any further key.
