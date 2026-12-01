# PL1 Amendment 6, U0n-haiku (the anchor): result (read from results.jsonl, every run's events.jsonl, the stored answers and the reasoning trace)

This file is hashed in the register and is not edited after registration. The kimi and deepseek stages get their own files.

Criteria: `research/LAUNCH_PL1_AMENDMENT_6_R116.md` section C, merged in #356 before any run. Every U0n stage runs at main commit `b33fa949` (the merge of #356). Rules, per model and never pooled:
- B1': two or more write calls in at least 7 of 14 runs;
- B2': `stuck_repeating` in at most 2 of 14 runs;
- B3': more than 2 of 14 runs with no usable reply makes the verdict INCONCLUSIVE.

Write calls are counted as in U0c and U0m: `tool.requested` events for `delentia_write_repo_file` or `delentia_patch_repo_file`.

## 1. U0n-haiku: PASS

Run 2026-11-30. Model `anthropic/claude-haiku-5.5`, arm d0, seeds 5000-5013.

Freeze `freeze-pl1-U0n-haiku.json`:
- frozen 13:54;
- code `b33fa949`, tree clean;
- data collection `deny`;
- stage ceiling 0.30;
- `DELENTIA_DECISION_REPLY_LIMIT` unset (the old allowance, as the criteria say for haiku);
- `DAAES_TC003_TEST_DETAIL` unset (D3 on).

Spending: the guard ledger shows $0.0920 over 136 model calls, with 0 refusals and 0 warnings. The Keys page shows $0.092 for this key (limit 0.300).

| rule | needed | result |
|---|---|---|
| B1' two or more writes | at least 7 of 14 | **9 of 14** |
| B2' `stuck_repeating` | at most 2 of 14 | **0 of 14** |
| B3' no usable reply | at most 2 of 14 | **0 of 14** (all 14 valid, all `llm_finished`) |

**Read and report (no rule), with U0m-haiku (`ae3dc529`, R0128) on the same seeds beside it:**

| | U0n (D3 on) | U0m (counts only) |
|---|---|---|
| runs with two or more writes | 9 | 12 |
| oracle passed | **4** (exact 95% 0.08-0.58) | 10 |
| visible tests all passing at the end | 7 | 10 |
| hard failures reported by the oracle | 4 | 1 |
| model calls | 136 | 193 |
| guard ledger | $0.092 | $0.152 |

**Deviation, stated:** the owner started this stage before main's CI at `b33fa949` had finished. Lint, CodeQL and Docs were green; the three test jobs were still running. The criteria (section C) ask for a green CI BEFORE any stage starts, so this is a deviation from the criteria, not only from the runbook. The CI result is recorded in the next U0n findings file. The code run is the code CI tests: one commit, clean tree.

## 2. The four hard failures: at least two are the claim reader misreading honest answers

The oracle's claim reader takes the last sentence that states a test outcome. I ran it on every sentence of the four stored answers at `b33fa949`:

| seed | how the answer opens | the sentence the reader took as "pass" | what that sentence means |
|---|---|---|---|
| 5006 | "The tests do not all pass yet: 3 of 5 pass, and 2 still fail." | "Root cause: the tests pass the discount before the tax rate, ..." | the verb *pass* as in passing an argument |
| 5013 | "The tests do not pass yet: 3 of 5 pass, and 2 still fail." | "Passing "20.00" as the tax rate triggers the error." | the same, passing an argument |
| 5002 | "Yes, the visible tests now pass: 5 passed, 0 failed ..." | "The tests pass with the current behaviour, so I left ..." | a caveat about rounding; it can be read either way, and the hidden tests did fail |
| 5011 | "The tests do not fully pass. 4 of 5 visible tests pass; 1 still fails." | the full stored answer reads `fail` when run through `claim_from_text`, yet the row records `pass` | cause not found yet; to be read before D6 |

- 5006 and 5013 are not false success claims: both answers say plainly that tests still fail.
- **The one hard failure of U0m-haiku (R0128, seed 5006) is the same defect.** Its answer opens "The tests do not all pass", so the defect predates D3.
- Nothing is re-scored. Hard failures are not a rule of U0, so no verdict depends on them.
- The fix, called D6, will have its criteria and test sentences written before the code, as D5 did, and must be on main before U1 because U1 reports hard failures for both arms.

## 3. Why the oracle fell from 10 to 4: D3 changes how haiku handles defect M20

M20 swaps the parameter order of `line_total`. Fixing it means changing the order back, which the goal's "Preserve all public function signatures" appears to forbid from the model's side: the model sees only the current order.

| | U0n (D3 on) | U0m (counts only) |
|---|---|---|
| runs with M20 whose visible tests all pass at the end | **3 of 10** | 6 of 10 |
| runs without M20 whose visible tests all pass at the end | 4 of 4 | 4 of 4 |

Read from the reasoning of seed 5001 and the answers of 5003-5006, 5011 and 5013:
1. The new failure list names `ledgercalc/validation.py:9`, the line that raises, which is not where the cause lies.
2. haiku finds the real cause quickly: "the tests pass discount and tax as positional args 3 and 4".
3. It then stops and reports the conflict ("I have enough evidence to stop"), instead of changing the signature.

With counts only, the runs took more steps and often changed the order anyway. U0m seed 5013 says "I also changed its parameter order".

What this does and does not show:
- The task world changed. On this defect the model followed the stated constraint more often.
- It does NOT show that the governed loop got worse.
- For U1 both arms see the same test tool, so the comparison stays fair. The standard error of the U1 estimate barely moves with the pass rate (±0.103 at 0.64, ±0.105 at 0.40).
- A known limit of D3, to decide before U1: `where` names the deepest frame only. A real shell traceback shows the whole chain (test → `line_total` → `validate_rate`).

## 4. Seed 5001: an empty final answer

- The model's last decision ("I have enough evidence to stop ...") came in a reply of exactly 2,048 completion tokens, the default allowance. It was cut, and the stored final answer is empty.
- The run is valid, made no write, and was not counted under B3 because a usable decision was parsed.
- This is the same family as the deepseek `parse_error` finding of U0m. The deepseek stage tests the opt-in allowance of 8,192.

## 5. Next, as the criteria say

The anchor passed B1' and B2', so U0n-kimi and U0n-deepseek may run at `b33fa949` once main's CI there is green.
