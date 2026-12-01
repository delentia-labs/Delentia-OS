# Repeat-text probe (PL1 Amendment 7, decision 2): criteria, written 2026-12-01 before any code or run

## The question

At `b33fa949`, two models from other makers failed the U0 screen on the same rule:
- `kimi-k2-0905`: `stuck_repeating` in 7 of 14 runs (R0132);
- `deepseek-v4-flash`: 7 of 14 (R0133).

They repeat an identical tool call until the repeat rule stops the episode. The history they were shown did contain the result they asked for again (R0132 note 1).

**Question:** does the text the loop shows around a repeated call make them repeat?

Two texts are in play today:
1. **The empty-patch history line.** After an identical result, the history writes `Iteration 7: [delta vs iteration 6] []` (`autonomous_loop.render_history`). It is correct, but it never says in words that nothing changed.
2. **The repeat nudge** (`autonomous_loop._detect_repeated_call`). It already repeats the full earlier result, and then advises: "If this result already answers the goal, respond with action: finish now, using this result as your answer." In a fixing task the useful next step is usually a *different* action: write a fix, run another check, or report a conflict. The current advice offers only stopping.

## The candidate (one treatment, both parts together)

It is opt-in with `DELENTIA_REPEAT_TEXT=v2`. Unset means today's text, byte for byte. The setting is added to `results_register.CONFIG_ENV`, so the freeze records it.

**(a) Empty patch.** When the patch against the previous step is empty, the history line becomes:

`Iteration {k}: called {tool}({args}) -> same result as iteration {k-1}; nothing changed.`

**(b) Nudge.** The first sentence stays as it is, with the earlier result. The advice becomes:

`This result is already in the history above. Do not call {tool} with these exact arguments again. Use the result and take a different next step: change a file, run a different check, or finish and report what you found and anything you could not resolve.`

Nothing else changes: no rule, no limit (`DELENTIA_REPEAT_LIMIT` stays 3), no prompt outside these two texts.

## Rules

**Stage 1, offline (no model):**
- **O1. No repeat, no change.** With `v2`, every prompt that contains no repeated call is byte-identical to today's. The check rebuilds the decision prompts of the 42 U0n runs from their stored tool sequences (`events.jsonl`, `b33fa949`). Runs without a repeated identical call must give identical history text and identical nudge text (empty) under both settings.
- **O2. The new text appears exactly where it should.** In every rebuilt step that today shows `[delta vs iteration N] []`, `v2` shows the new line with the right tool and iteration. In every step where today's nudge fires, `v2`'s nudge fires with the advice above.
- **O3.** Unset `DELENTIA_REPEAT_TEXT` equals today's code byte for byte. `v1` is the same as unset. Any other value falls back to today's text.

If O1-O3 do not all hold, the code is fixed before stage 2 runs. That fix does not change the candidate texts.

**Stage 2, local model probe (free, Ollama on this computer):**
- **Setup:**
  - model `qwen3:8b` with `DELENTIA_OLLAMA_THINK=off` (speed; this probe measures the loop's text, not the model's ability);
  - arm d0, TC-003 visible tier, seeds 5000-5006 (one per task);
  - both settings, paired by seed: C0 unset, C1 `v2`;
  - `--max-seconds 3600`;
  - no other heavy job on the machine while it runs.
- **Feasibility gate.** If C0 has `stuck_repeating` in fewer than 2 of 7 runs, the model gives the probe nothing to move. The result is reported INCONCLUSIVE, and nothing is adopted.
- **Adopt only if all three hold:**
  - **P1.** C1 has `stuck_repeating` in at least 2 fewer runs than C0.
  - **P2.** C1's runs with two or more writes are not lower than C0's by more than 1.
  - **P3.** C1's runs with no usable reply (`parse_error`, `llm_error` with zero completed calls) are not higher than C0's by more than 1.
- **Report, not rules:** oracle passes, hard failures, identical repeated calls per run, and model calls per run.

**What adoption means.** It does NOT make `v2` the default, and it is NOT a claim that kimi or deepseek improve. It earns one paid confirmation:
- a new amendment written first;
- U0 screens of `kimi-k2-0905` and `deepseek-v4-flash` (allowance 8,192) at the commit that carries the code, with `DELENTIA_REPEAT_TEXT=v2`, about $0.7, under Amendment 6's B1'-B3' rules;
- a haiku anchor at the same commit and setting.

Making `v2` the default needs that result and the owner's decision.

## Limits, stated before the run

- Seven runs per arm with one local model is a screen. A 2-run difference can be noise, which is why adoption only buys a paid check.
- qwen3:8b is not kimi or deepseek. A change that helps one model may not help another, and the reverse.
- The loops of kimi and deepseek happened mostly on defect M20, where the fix conflicts with the goal's "Preserve all public function signatures". A clearer text may not resolve a conflict in the task. Candidate (b) offers "report what you could not resolve" as a way out, and the result may show whether that is used.
