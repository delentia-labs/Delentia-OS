# A clearer message when the model repeats a call: criteria for a free probe (PL1 Amendment 7, Decision 2)

Written 2026-12-11, before any code and before any run.

## Background

In U0n, kimi-k2-0905 and deepseek-v4-flash failed for the same reason. They repeated identical calls until the repeat rule stopped the episode (`stuck_repeating`): 7 of 14 runs each.

Amendment 7 asks a free probe one question first: does a clearer message on a repeated call stop the repeating?

The two candidates are those named in Amendment 7:

- **(a) History line.** When a step repeats an earlier step exactly (same tool, same arguments, same result), its history line used to read `[delta vs iteration N] []`. It now says in words that the step is the same call as iteration M and gave the same result.
- **(b) Repeat nudge.** The nudge names the earlier iteration that already holds the result. It also says the next step should be something different, or `finish`.

A fourth arm combines the two: **(ab)**.

The setting `DELENTIA_REPEAT_MESSAGE` (`a`, `b`, `ab`) switches a candidate on. Unset, the loop sends exactly what it sends today. A test checks this byte for byte.

## Design

The probe asks for **one decision per item**. Each item is a fixed history that ends in a repeated call: the same read twice, with the same result. The real `decide_next_action` makes the decision, with the real prompt builder and the real menu text, against a local model through Ollama. Nothing is executed.

**Items:** 20, written before any run.
- 10 **answerable** items. The read already contains the answer, so the right next step is `finish`.
- 10 **needs-a-change** items. The goal needs a file written or patched, so the right next step is a write or patch.

**Arms:** base, a, b, ab.

**Models:** qwen3:8b with thinking off, and qwen2.5:7b. Temperature 0. One decision per item × arm × model, so 160 calls in total.

**Measures, per model and arm:**

- **R (repeat rate):** the share of the 20 decisions that call the same tool with the same arguments a third time.
- **P (premature finish rate):** among the 10 needs-a-change items, the share that finishes without writing.
- **U (unusable rate):** the share of replies that cannot be parsed.

## Rules (fixed now)

1. **Floor.** If base R is below 0.30 on a model, that model cannot show a drop of 0.25. The probe is inconclusive for it, and that is reported.
2. **Adoption.** A candidate is adopted only if, on every model that is not inconclusive, all three hold:
   - R falls by at least 0.25 in absolute terms against base;
   - P does not rise by more than 0.10 against base;
   - U does not rise by more than 0.10 against base.

   At least one model must be conclusive.
3. **Choosing among candidates.** If more than one candidate is adopted, the lowest summed R wins. On a tie, the simpler one wins, in the order a, b, ab.
4. **No change without a candidate.** If no candidate is adopted, nothing changes in the loop's default, and Amendment 7's paid U0 rerun is not proposed.
5. **Who flips the default.** An adopted candidate becomes the default only in a separate PR. That PR also needs:
   - a scripted replay showing that an episode with no repeat sends a byte-identical prompt (no change for haiku's U0n path);
   - the owner's decision on the paid rerun, about $0.7.
6. **No tuning after the run.** The items and the wording of the candidates are fixed before the first run. If the wording is changed after any result is seen, the probe starts again with 20 new items.

## What this does not show

- That kimi or deepseek stop repeating. Only a paid run can show that.
- That the full episodes succeed more often. This probe measures one decision.
- Anything beyond two small local models and 20 items written by the author.
