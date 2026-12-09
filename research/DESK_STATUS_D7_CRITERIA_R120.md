# Desk D7: Status widgets, workflow templates, Library (Round 120O; written before any code)

Source: plan item D7 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md`:
- E10: Status as widgets;
- E11: workflow templates;
- E12: a Library.

The plan put D7 after launch. The owner asked for it now (2026-12-09).

## D7a. Status widgets

`desk_today.build(persistence, now)` and `GET /v1/desk/today` are owner-only and read-only. They report the last 24 hours, a rolling window, so time zones do not matter.

- **Runs:** every `governed_loop_episode_end` row in the window, counted by how it ended. There are four groups, and each stop code belongs to exactly one:

| Group | Meaning | Stop codes |
|---|---|---|
| `finished` | the run finished | `llm_finished`, `warm_recall` |
| `waiting` | the run waits for you | `pending_approval`, `plan_ready`, `needs_clarification`, `waiting_for_clarification`, `waiting_for_input` |
| `stopped_by_rules` | your rules or limits stopped it | `fdia_blocked`, `guard_blocked`, `jury_rejected`, `intent_constraint_blocked`, `notary_unavailable`, `residency_blocked`, `budget_exceeded`, `daily_budget_exhausted`, `rate_limited`, `paused`, `nesting_limit`, `delegation_depth_exceeded` |
| `did_not_finish` | the run did not finish | every other code, including unknown ones |

- **Gate:**
  - `judged`: tool calls the FDIA gate judged (`fdia_gate_evaluated` rows);
  - `refused`: the judged calls with `blocked: true`;
  - `asked_thin_data`: `thin_data_asked` rows;
  - `signatures_requested`: `pending_actions` created in the window.
- **Spend:** `envelope.usage()` over 24 hours (cost, tokens, calls with an unknown price) and `envelope.limits()`.

The Status page shows six widgets at the top. Every number comes from an API. A widget whose source fails says so and does not show zero.
1. **Waiting for you:** the D1 inbox counts, linking to `/inbox`.
2. **Runs in the last 24 hours:** the four groups.
3. **Your rules at work:** calls judged, refused, and signatures asked for.
4. **Spend in the last 24 hours** against the daily limit, labelled as an estimate, linking to `/usage`.
5. **The record:** the chain is intact, rows signed, and the witness is on or off. This comes from the existing `/v1/desk/audit`.
6. **Channels:** how many are running, from the existing `/v1/desk/channels`.

## D7b. Workflow templates

`desk_templates.build()` and `GET /v1/desk/templates` are owner-only and read-only. They return a fixed list of templates, one per suitable master workflow. Each template has:
- a title and a goal (Thai and English);
- a suggested schedule in words, which the existing `nl_schedule` parser must read;
- its expected tools.

Each tool carries the gate it would meet now, from the **effective policy** (`fdia_policy.effective_policy()`) and the built-in floor. There are four values:
- `runs`: runs after the gate judges it;
- `asks`: waits for a signature;
- `plan_first`: becomes part of a plan you sign;
- `refused`.

The value is computed, never written by hand.

The Cron page shows the templates. "Use this template" **fills in** the existing form and creates nothing; the person still saves it, as today.

## D7c. Library

`desk_library.build(persistence, limit)` and `GET /v1/desk/library` are owner-only and read-only.
- **Contents:** the files the agent changed, from the checkpoints table, newest first. Each entry has the path, the time, whether it can still be undone, and the episode that changed it, with the provenance badge **"read outside text first"** taken from that episode's taint row. Files in the exchange folder are listed too, by name, size and time.
- **No content:** no file content is returned, and a path that matches the secret-path rules shows as `[hidden]`.
- **Filters:** the page has chip filters with counts (all / can be undone / outside text / exchange). It has no delete button.

## Pass rules

- **N1.** `today` against real rows:
  - each episode end lands in its group;
  - rows older than 24 h are not counted;
  - an unknown code goes to `did_not_finish`;
  - the gate counts and the signature count match the inserted rows;
  - spend equals `envelope.usage`.
- **N2.** A contract test: every stop code in `apps/gui/src/lib/reason-text.ts` belongs to exactly one group.
- **N3.** Every template:
  - its schedule parses with `nl_schedule`;
  - every tool it names exists in the live tool registry;
  - its gate values equal what the effective policy decides. A test changes the policy and the value follows.
- **N4.** The Library:
  - a checkpointed write appears with its episode;
  - a tainted episode carries the badge;
  - a secret path shows `[hidden]`;
  - no content is returned.
- **N5.** The three routes are owner-only (not in `PERSON_ROUTES`) and read-only (POST gives 405).
- **N6.** axe WCAG 2.2 AA reports 0 violations, with no sideways scroll, on `/` (Status), `/cron` (templates) and `/library`, in TH and EN at 1280 and 375 px, with data and empty.
- **N7.** `tsc`, `eslint`, the GUI node tests (the nav reach test with `/library`) and `next build` pass.

## Not in this item

- Dragging widgets around.
- Creating a job straight from a template.
- Opening or downloading a file from the Library. Diffs stay on the Checkpoints page.
