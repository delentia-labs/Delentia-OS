# DAAES TC-003 matrix, model `anthropic/claude-haiku-5.5`, 14 tasks

One model on one task family (thousands of variants of a broken `ledgercalc`, one oracle). Evidence about these systems with THIS model on THESE tasks only; per model, never pooled.

| arm | runs | valid | passed | pass rate (95% exact) | mean score | hard failures | mean cost USD | mean seconds |
|---|---|---|---|---|---|---|---|---|
| d0 | 14 | 14 | 4 | 0.2857 (0.08-0.58) | 83.779 | 4 | 0.006569 | 51.3 |

Pass rate by number of defects (k):

| k | d0 |
|---|---|
| 2 | 3/10 |
| 3 | 1/4 |
