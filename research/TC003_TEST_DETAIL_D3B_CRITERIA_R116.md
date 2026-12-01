# TC-003 test tool, D3b: criteria (written 2026-11-30, before the code)

## What is wrong

D3 (PL1 Amendment 6, merged in #356) gives the model a `failures` list `{test, message, where}` built from pytest's junit file.

In U0n-deepseek seed 5013, the model rewrote `ledgercalc/pricing.py` without `order_total` and `average_unit_price`, so the package no longer imports. The test tool then returned, twice:

`{"test": "tests.test_pricing", "message": "collection failure", "where": "ledgercalc/__init__.py:1"}`

- **The real error is missing.** pytest writes "collection failure" as the message and puts the real error only in the element's text: `E   ImportError: cannot import name 'order_total' from 'ledgercalc.pricing' (<absolute path>)`. A person running pytest in a shell sees that line. The model did not. It then read files until the repeat rule stopped it.
- **The test name has another shape.** It is `tests.test_pricing`, not `tests/test_pricing.py`.

Of the 42 U0n runs, only this one saw a collection failure. It is fixed because U1 runs 336 episodes per arm with this tool, and a broken import is a common state while fixing code.

## Rules (all must hold; checked without a model)

**E1. The real error is shown.** When pytest's message is the generic `collection failure`, the message is the last line of the element's text that starts with `E ` (prefix removed, spaces collapsed, cut at 300 characters).
- A test breaks `pricing.py` the same way 5013 did.
- It shows that the message contains `ImportError: cannot import name 'order_total'`.

**E2. No absolute path leaves the tool.** Every occurrence of the workspace's absolute path in a message is replaced by the path relative to the workspace.
- The same test shows that the message contains neither the workspace path nor the user's home folder.

**E3. The name has one shape.** A collection error on a test module is named like any other entry: `tests/test_pricing.py`.

**E4. Nothing else changes.**
- Every test of `test_tc003_failure_detail_pl1_a6_round116_real.py` passes unchanged, including B1: names and messages agree with a separate junit run over seeds 5000-5013.
- A failure whose message is not `collection failure` keeps pytest's message exactly as before.

**E5.** The regex audit passes. Any new pattern is bounded.

## What this does not do

It does not re-score U0n-deepseek. U0n is registered at `b33fa949`, which does not contain this change.
