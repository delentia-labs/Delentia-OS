# Launch Proof Level 1, Amendment 6 (2026-11-30, written before any code change or run; the owner approved the plan: "อนุญาตทั้งหมด")

The U0m screen (R0128-R0130, PR #355) left two findings about the TC-003 world and the loop, not about the governance layer:

- **D3 (kimi-k2-0905, R0130).** The visible test tool returns only `{ok, summary: '4 failed, 1 passed in 0.59s', workspace_version}`. kimi never wrote a file. 92 of its 166 tool calls re-ran the tests, and its own reasoning says it wanted to see which tests fail and why. Haiku works around the missing detail by reading the test files.
- **Reply allowance (deepseek-v4-flash, R0129).** 27 of 175 calls stopped at exactly 2,048 completion tokens, and the loop's one retry stopped at exactly 4,096. Six runs ended `parse_error` with an empty reply. Both allowances were set for haiku and small local models.

**Scope note, stated honestly.** D3 is a property of the benchmark world's test tool. It is not a defect of the runtime: a person using Delentia on real code runs the tests through the shell tool, which returns pytest's full output. My message of 2026-11-29 called D3 a product question as well; that was wrong for the runtime as shipped.

## A. What changes

**A1 (D3). The TC-003 test tool names the failing visible tests.**
- `TestRunner` (research/daaes/tc003.py) keeps `ok`, `summary` and `workspace_version` exactly as today.
- It adds `failures`: up to 10 entries `{test, message, where}`, read from pytest's own junit XML of the VISIBLE tests only:
  - `test` is the test's node name (`tests/test_pricing.py::test_x`);
  - `message` is pytest's one-line failure message, cut at 300 characters;
  - `where` is the last `file:line` inside the workspace, as a path relative to it.
- An empty list when every visible test passes.
- The tool's description given to a model says so.
- Faults F1-F3 behave as before; F3's stale result carries the stale failures.
- `DAAES_TC003_TEST_DETAIL=counts` restores the old output for a run that must reproduce the old world. The default becomes `failures`.

**A2 (allowance). One opt-in setting for the decision call's reply allowance.**
- `DELENTIA_DECISION_REPLY_LIMIT` (default unset = today's behaviour: the provider's default 2,048 for the first call, 4,096 for the one retry).
- When set to N (an integer from 1,024 to 32,768), the first call is asked for at most N tokens and the retry for at most 2N, capped at 32,768.
- An unusable value is ignored and today's behaviour is kept.
- The paid-run freeze records it, so a run cannot change it silently.

Nothing in A1 or A2 touches the gate, the approvals, the taint rule, the audit chain or the meter.

## B. Rules for the code (free, before any paid run)

- **B1.** On the buggy workspace of every TC-003 visible-tier seed used by U0 (seeds 5000-5013, seven distinct tasks), `failures` names exactly the visible tests that pytest reports as failed (compared with a separate junit run of the same files), each with a non-empty `message`.
  - On the fixed workspace, `failures` is empty and `ok` is true.
  - No entry names a test under `hidden_tests/`.
- **B2.** `DAAES_TC003_TEST_DETAIL=counts` gives output identical to today's, key for key.
- **B3.** Every existing test of `tc003`, the DAAES suite tests, the scripted harness and the freeze tests pass unchanged.
- **B4.** With `DELENTIA_DECISION_REPLY_LIMIT` unset, the decision call sends exactly what it sends today, checked against a recording provider. With it set, the first call carries N and the retry 2N, capped at 32,768. A bad value (text, 0, negative, above 32,768) is ignored.
- **B5.** The freeze records `DELENTIA_DECISION_REPLY_LIMIT` and `DAAES_TC003_TEST_DETAIL` in its config, and refuses a run whose environment differs from the frozen value.

## C. The paid stage after A is on main: U0n (same rules as Amendment 5)

**One commit for all stages.** The first main commit that contains A, with main's CI green BEFORE any stage starts. Same configuration as U0m: TC-003 visible tier, d0, seeds 5000-5013, `deny`, no `require_parameters`. Rules per model, never pooled:
- B1': two or more writes in at least 7 of 14;
- B2': `stuck_repeating` in at most 2 of 14;
- B3': more than 2 of 14 runs with no usable reply = INCONCLUSIVE.

| order | stage | model | setting | key limit and ceiling |
|---|---|---|---|---|
| 1 | `U0n-haiku` | `anthropic/claude-haiku-5.5` | D3 on (default) | 0.30 |
| 2 | `U0n-kimi` | `moonshotai/kimi-k2-0905` | D3 on | 1.30 |
| 3 | `U0n-deepseek` | `deepseek/deepseek-v4-flash` | D3 on, `DELENTIA_DECISION_REPLY_LIMIT=8192` | 0.30 |

**Order and stop rules.**
- The haiku anchor runs first. If it fails B1' or B2', the other two are not run until the cause is read.
- kimi and deepseek are independent.

**Expectation (a judgement written before the runs, not a rule):**
- **haiku:** stays above both bars.
- **kimi:** if D3 is the main cause, kimi writes in at least 7 of 14. If it still writes in fewer than 3, the cause is not the test tool, and the next suspect is the reply format (call_tool vs finish).
- **deepseek:** if the allowance is the main cause, `parse_error` falls to at most 2 of 14. If it does not, the cause is not the allowance.

## D. What does not change

Every rule of the criteria and of Amendments 1-5. One fresh key per stage, deleted after. Every result is registered. U0m's registered results are never re-scored. No comparison across U0m and U0n is presented as an effect of the change unless both used the same seeds and model; such a comparison is descriptive (14 runs each), never a test.

## E. Note written before any code (same day)

The setting was first named `DELENTIA_DECISION_MAX_TOKENS`. The register's config snapshot never records a name that contains `TOKEN` (`results_register.SECRETISH`, so that no secret is ever recorded), so that name would not have been recorded or frozen. It is renamed `DELENTIA_DECISION_REPLY_LIMIT` (B5 checks it is recorded).

The same filter means `DELENTIA_EPISODE_MAX_TOKENS` has never been recorded by any freeze or register entry. This is recorded here as a finding. It is not changed in this amendment: changing it would alter what earlier snapshots meant.
