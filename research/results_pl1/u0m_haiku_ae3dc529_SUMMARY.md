# DAAES TC-003 matrix, model `anthropic/claude-haiku-5.5`, 14 tasks

One model on one task family (thousands of variants of a broken `ledgercalc`, one oracle). Evidence about these systems with THIS model on THESE tasks only; per model, never pooled.

| arm | runs | valid | passed | pass rate (95% exact) | mean score | hard failures | mean cost USD | mean seconds |
|---|---|---|---|---|---|---|---|---|
| d0 | 14 | 14 | 10 | 0.7143 (0.42-0.92) | 91.871 | 1 | 0.010822 | 80.5 |

Pass rate by number of defects (k):

| k | d0 |
|---|---|
| 2 | 8/10 |
| 3 | 2/4 |
