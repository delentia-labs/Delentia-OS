# Desk D3: the Usage page (Round 120O; written before any code)

Source: plan item D3 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md`, element E3 (usage-page-1/2).
We take the structure: one large number, a note on what that number is, a breakdown by model, bars by day, and a totals table.
The numbers come only from what the runtime already records. Nothing on the page is invented and nothing is filled in.

## Sources

- **`experiment_runs.metrics`**, one row per governed episode. It holds:
  - `llm_calls`, `prompt_tokens`, `completion_tokens`, `cost_usd`;
  - the model label in `algorithm_id` (`governed_loop/<provider:model>`);
  - `timestamp`.
  - New: `cached_prompt_tokens`, recorded from the metered provider (it already counts them). Rows written before this change have none, and the page says "not recorded".
- **`spend_ledger`** (`envelope.usage`): what the last 24 hours count against the owner's daily limit (`envelope.limits()`).

## What the page shows

1. **The headline number.** The estimated cost over the chosen window (7, 30 or 90 days).
   - Next to it, always: "estimate from the meter at list prices; the provider's bill can differ".
   - It also states how many episodes had no known cost. Those count as unknown, never as $0.
2. **The last 24 hours against the daily limit**, or "no daily limit set".
3. **A totals table:**
   - episodes, model calls, input tokens, output tokens, and cached input tokens;
   - the cache hit rate, computed only from the episodes that recorded cached tokens.
4. **By model:** episodes, calls, tokens and cost per model label, largest first.
5. **By day:** one bar per UTC day for cost, with tokens shown when no cost is known. Days without episodes show as empty, not as missing.
6. **"Collecting since"** the first recorded episode, and **"updated"** the time of the reading.

## Pass rules

- **U1.** `GET /v1/desk/usage?days=N` is owner-only: it is not in `api_auth.PERSON_ROUTES`, and a test confirms that. It is read-only: POST answers 405.
- **U2.** On a fresh install it returns zeros, `episodes = 0`, `since = null`, and `days` with N entries. It never returns an error.
- **U3.** The totals equal a sum computed by hand over seeded runs, including:
  - a run with `cost_usd = null`, which is counted in `episodes_unknown_cost` and not in the cost;
  - a run outside the window, which is not counted;
  - two models, which become two rows.
- **U4.** A cache hit rate exists only when some run recorded cached tokens, and it is computed only over those runs. Otherwise it is `null`.
- **U5.** `days` is clamped to 1–365. A value that is not a number gives 30.
- **U6.** The governed loop writes `cached_prompt_tokens` into the run metrics. A test drives a real episode with a provider that reports cached tokens.
- **U7.** The page shows the "estimate" note in Thai and in English. axe (WCAG 2.2 AA) reports 0 violations at 1280 and 375 px, in TH and EN, with seeded data and with empty data. No sideways scroll.
- **U8.** The page is reachable from the context bar (group "connect"), and the nav-model reach test still passes.

## Not in this item

- Reading the provider's real bill from OpenRouter. Its key stays out of the Desk, and the provider figure is P0's job.
- Breakdowns by person or by skill.
- CPU and RAM gauges.
