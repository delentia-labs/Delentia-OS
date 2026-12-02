# PL1 Amendment 8: U1's budget (written 2026-12-01, before any U1 key exists)

**Decided by the owner on 2026-12-01**, in his words: "เลือก A". He chose option A of the three I proposed.

## Why the budget changes

`LAUNCH_PL1_CRITERIA_R116.md` (decision D-U, option A) gives U1 haiku 336 runs (168 per arm, seeds 5042-5209), an estimate of about $2.1, and a key limit of 3.20. Two facts found while preparing the U1 commands make that limit too tight.

**Fact 1: the benchmark stops starting new runs at 80% of the budget.** `python -m research.daaes benchmark --budget-usd B` builds `BudgetPolicy(stop_new_runs_usd = 0.8 B)`. With B = 3.20, no run starts after $2.56 has been spent.

**Fact 2: haiku's measured cost per run on TC-003 makes $2.56 likely to be reached before run 336.** The mean costs per run below are taken from the stored `results.jsonl` files.

| arm | stage | mean $ per run |
|---|---|---|
| b0 | round 2, 2026-11-15 | 0.0060 |
| b0 | round 2b, 2026-11-15 | 0.0072 |
| b0 | stage 2a, 2026-11-12 | 0.0061 |
| b0 | headroom screen, tier V (the same tier as U1), 2026-11-17 | **0.0088** |
| d0 | round 2 / 2b / stage 2a | 0.0051 / 0.0052 / 0.0067 |
| d0 | U0n-haiku (D3 on, as in U1), R0131 | **0.0066** |
| d0 | U0m-haiku, R0128 | 0.0108 |

Using the two rows closest to U1 (b0 on tier V, and d0 with D3), 168 × (0.0088 + 0.0066) ≈ **$2.59**. That is above $2.56, so U1 would stop before it is complete.

The criteria do not say how an incomplete U1 is analysed. Deciding that after seeing the data would be a rule written after the result.

## The change

| stage | key limit and `--budget-usd` | new runs stop at | expected spend |
|---|---|---|---|
| U1 (haiku, option A) | **4.50** (was 3.20) | $3.60 | about $2.6 (range about $1.9 to $3.4 by the rows above) |

The freeze's ceiling for stage `U1` becomes 4.50 (`research/paid_run_freeze.py`). A test reads this file and checks that the two agree.

## What does not change

Everything else in decision D-U and Amendment 7 decision 3 stays as written:
- arms `b0s` and `d0`;
- seeds 5042-5209 (168 per arm);
- `order_seed` 20261017;
- margin M = 15 points;
- the stratified interval and the verdict rule;
- the outcome definition and the provider-failure re-run rule;
- D3 + D3b on in both arms;
- haiku's default reply allowance;
- the commit: the first main commit that contains #357 and this amendment, with main's CI green there before the key is created.

**The per-run cap.** It is 10% of the budget, $0.45. The most expensive haiku run seen on TC-003 cost $0.0237 (U0c), so the cap does not bind.

**If $3.60 is reached anyway** (spend far above every measurement), U1 is reported as incomplete. Its estimate is computed only on seeds that have both arms, and it is labelled INCONCLUSIVE for the launch sentence. No second window is bought without a new amendment.

## Money

The credit is about $7.59 (the owner checks Billing). After U1 (worst case $4.50, expected about $2.6), R1 (key limit 0.20) and S1 haiku (key limit 1.20, expected $0.3-0.8) still fit.
