# Repeat-message probe: results (2026-12-11)

Criteria: `research/REPEAT_MESSAGE_PROBE_CRITERIA_R120.md`, committed at `e66b054b` before any code.

The items and the candidate wording were committed at `c73adf0c` before the run. Raw results: `repeat_probe_r120.json`.

## Results

160 decisions in total: 20 items × 4 arms × 2 models, at temperature 0 with thinking off.

**Repeat rate R** (share of the 20 decisions that repeat the same call):

| Model | base | a | b | ab |
|---|---|---|---|---|
| qwen3:8b | 0.00 | 0.00 | 0.00 | 0.00 |
| qwen2.5:7b | 0.00 | 0.00 | 0.00 | 0.00 |

**Premature finish P** (share of the 10 items that need a change where the model finished without writing):

| Model | base | a | b | ab |
|---|---|---|---|---|
| qwen3:8b | 0.10 | 0.20 | 0.00 | 0.00 |
| qwen2.5:7b | 0.00 | 0.00 | 0.00 | 0.00 |

Unusable replies (U) were 0 in every cell.

## Verdict under the pre-registered rules

**Inconclusive for both models.**
- Rule 1 applies to both: base R is 0.00, below the 0.30 floor, so neither model can show a drop of 0.25.
- No candidate is adopted (rule 4).
- The paid U0 rerun of Amendment 7 is **not proposed**.

## What it means

With the nudge that exists today, two small local models do not repeat a read they have just made twice. Each one finishes or makes the change.

So the repeating seen with kimi-k2-0905 and deepseek-v4-flash in U0n is not reproduced in this one-decision setting with these models.

Two possible reasons, neither measured here:
- the failure depends on the long, multi-step history of a real episode (U0n's loops came after a signature and after many steps);
- the failure depends on those particular models.

A future probe would have to replay the stored U0n histories, not short ones. That is not proposed now: the owner has frozen new work until results.

## What stays

The `DELENTIA_REPEAT_MESSAGE` switch stays opt-in. Unset, the prompt is byte for byte what it was before; a test checks this against the earlier code. The loop's default does not change.
