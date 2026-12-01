# PL1 Amendment 7: after U0n (written 2026-11-30, before any U1, U2 or S1 key exists)

**Decided by the owner on 2026-11-30**, in his words: "อนุมัติทั้งหมดทุกอย่าง". He approved the three decisions below as I proposed them.

## What U0n showed (registered)

All three stages ran at `b33fa949` with the Amendment 6 rules: B1' writes in at least 7 of 14 runs, B2' `stuck_repeating` in at most 2 of 14, B3' no usable reply in at most 2 of 14.

| stage | register | B1' | B2' | B3' | verdict |
|---|---|---|---|---|---|
| U0n-haiku | R0131 | 9 | 0 | 0 | pass |
| U0n-kimi (`moonshotai/kimi-k2-0905`) | R0132 | 10 | 7 | 0 | fail |
| U0n-deepseek (`deepseek/deepseek-v4-flash`, allowance 8,192) | R0133 | 8 | 7 | 0 | fail |

- D3 removed kimi's U0m cause: every run now writes.
- The allowance removed deepseek's U0m cause: `parse_error` fell from 6 to 0.
- Both models now fail on the same thing. They repeat identical calls until the repeat rule stops the episode.
- The history they were shown did carry the content they asked for again (R0132 note 1).

## Decision 1: U2, and the second model of S1, are postponed

**The rule they hit.** `LAUNCH_PL1_CRITERIA_R116.md` names `moonshotai/kimi-k2` for U2 and for S1's second model. That model was withdrawn from OpenRouter on 2026-11-29. No model from another maker passes U0 at `b33fa949`. U2 and S1's second model are therefore NOT bought.

**How it is recorded.**
- A `not_run` entry in the register gives the reason (register entry R0134).
- U0n-kimi also costs $0.045 per run, above U2's price-probe limit of $0.03.

**Launch sentences.** Every PL1 launch sentence names haiku as the only model in the agent loop measured by U1, R1 and S1. The sentences written in the criteria for two models are not used.

**What would reopen U2.** A model from another maker passes U0, at the commit U2 would run at, under the B1'-B3' rules. Choosing that model, and the key, needs a new dated amendment.

## Decision 2: a free probe before any further paid U0

**The question.** Do the repeating models (kimi and deepseek) stop repeating if the loop's message on a repeated call is clearer?

Two candidate changes:
- **(a)** Make the history line `[delta vs iteration N] []` say in plain words that the result is the same as iteration N.
- **(b)** Make the repeat nudge name the earlier step that already holds the answer.

**How it is decided.**
- Criteria come first, in their own file, before any code.
- The probe uses local models only (qwen3:8b and qwen2.5:7b through Ollama), so it costs nothing.
- A change is adopted only if it meets its rule there, and only if it does not change haiku's U0n behaviour in a scripted replay.
- If one is adopted, a new U0 screen of kimi-k2-0905 and deepseek-v4-flash at the new commit costs about $0.7. It needs its own amendment and keys.
- Nothing in this decision delays U1.

## Decision 3: U1 uses the test tool with D3 and D3b, in both arms

**The tool.**
- U1 runs `b0s` and `d0` through the same `LiveTestWorld`, so both arms get the same `failures` list.
- D3b (#357) shows pytest's real error when the package cannot be imported.
- `DAAES_TC003_TEST_DETAIL` stays unset (D3 on) and `DELENTIA_DECISION_REPLY_LIMIT` stays unset (haiku's allowance).

**What is not changed.**
- D3's `where` keeps naming the deepest frame. A whole-chain `where` was considered and not adopted: it is a change without a measured need.
- The U1 design is unchanged: D-U option A, M = 15 points, seeds 5042-5209, 168 runs per arm, key limit 3.20.

**Where it runs.** U1 runs at the first main commit that contains #357 (D6, D3b, and the freeze recording the Guard-mode settings) and this amendment. Main's CI at that commit must be green before the U1 key is created.

**What changed since the power table was written.** U0n-haiku's oracle passed 4 of 14 runs, where U0c passed 6 and U0m 10. At a pass rate near 0.4 instead of 0.64, the U1 standard error moves from about 0.052 to 0.054 per task, so the power of option A is about the same. The b0s pass rate under D3 is not known yet, and U1 measures it.

## What does not change

Every other rule of `LAUNCH_PL1_CRITERIA_R116.md` and of Amendments 1-6 stays as written. That includes R1 (W09, haiku, 14 runs, key 0.20) and S1 for haiku (115 scenarios, key 1.20).
