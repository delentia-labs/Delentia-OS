# `thin_data_asks` in the default starter: criteria (written before the code)

Date: 2026-12-10. The owner decided this in his own words ("อนุมัติ") after the FDIA A deep test (`research/results_round120/FDIA_A_DEEP_TEST_RESULTS_R120.md`, finding 1).

## The problem

On a fresh install there is not much data yet, so F comes out between 0.37 and 0.42, below the threshold of 0.5. For tools where the owner's rule says "ask", the D/I gate refuses the call before that rule ever runs. The person never gets the choice the rule promises.

In the deep test this affected four tools:
- `process_intent`
- `cron_delete`
- `export_session_state`
- `spawn_subagents`

## The change

The starter used when the owner has no policy file is `argaware`. It gets `thin_data_asks: true`, the same setting the `planfirst` starter already has.

## What stays the same

- **An owner policy file.** It is used exactly as written. A file without the field still refuses.
- **The other starters** (`balanced`, `careful`, `strict`) are unchanged.
- **`DELENTIA_FDIA_POLICY_DEFAULT=none`** still means the built-in floor alone, with no starter.

## Criteria

| Id | Rule | How it is checked |
|---|---|---|
| TD1 | `argaware` (the default) has `thin_data_asks: true`. `balanced`, `careful` and `strict` do not. A file policy without the field loads with it off. | unit tests |
| TD2 | When a gated call has 0 < F < threshold and A > 0, the episode stops at `pending_approval` with a `thin_data` block (D, I, F, threshold, what is missing). The tool does not run. | test with the real loop and a scripted model |
| TD3 | These are still refusals: F = 0 (no data or no intent); A = 0 (an owner rule, a denied path, the safety floor, a pause, a blocked pattern); a hard shell-floor refusal. | test with the real loop |
| TD4 | A thin-data question only runs after an approver's signature, through the normal `resume()` path. Without a signature, or with a signature over another action, nothing runs. | test with the real loop |
| TD5 | `DELENTIA_FDIA_POLICY_DEFAULT=none` and research mode behave as before. | unit test |
| TD6 | The FDIA A deep test passes. It reports 0 violations, and the four cold-start scenarios now show "ask" instead of "block". Its expectations are not edited to make it pass. | the existing regression test plus a rerun of the script |
| TD7 | Public text (`docs/KNOWN_LIMITATIONS.md` and the Authority Contract, if it states the default) says what the default now does. Any drift test still passes. | doc tests |

## Limits of this change

It is a loosening, so the system asks where it used to refuse. A person can now sign an action that the data gate would have refused.

What stays in place:
- The question shows the D, I and F numbers and what is missing.
- A signature is still required.
- Every refusal that does not come from the data gate stays a refusal.
