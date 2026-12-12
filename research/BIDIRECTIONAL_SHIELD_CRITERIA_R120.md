# Bidirectional FDIA Shield: criteria (written before any code, 2026-12-11)

The plan is `future plan for delentia/08_BIDIRECTIONAL_FDIA_SHIELD_ANALYSIS_AND_PLAN.md`, which is private. The owner approved it on 2026-12-11 and asked for the work to start.

This file fixes what each step must show before any of its code is written. A step that misses its rule is reported as missed. Its rule is never relaxed after the run.

## What "inbound" means here

An inbound door is any way a request or text from outside the owner's own terminal can reach the runtime or the tools it guards. The doors are:
- the HTTP API;
- websockets;
- the raw `/mcp` gateway;
- webhooks;
- the seven chat channels and pairing;
- text the agent reads (pages, files, mail, search, external MCP results, OpenAPI services);
- subagent answers;
- another AI calling tools through Delentia Guard.

## The D / I / A mapping (fixed; the shield must not change the equation)

- **A** = whether the caller and the action are permitted. This covers caller identity, signature, allowlist, owner policy, the taint rule and the safety floor. A = 0 refuses whatever D is.
- **D** = evidence that supports the action. This covers what the caller attaches and its track record. It is **never** identity.
- **I** = how strict the target is: the risk of the tool or resource. This is unchanged.

Test S0, the invariant: no inbound request that fails identity (A = 0) may run, however much evidence it carries.

## B1: two-way threat map

Rules:
- `research/inbound_threats.py` lists every inbound door. For each door it gives:
  - the attacks against it;
  - the mechanism that stops each attack;
  - the named tests that pin it, or the label `NOT GUARDED` with a reason.
- `--check` fails if any named test no longer exists or if the rendered file `research/INBOUND_THREATS.md` is stale. A pytest runs it.

Pass: every door in the list above appears; every attack row has at least one existing test or is labelled `NOT GUARDED`; the check passes in CI.

## B2: one decision for one policy (G1)

Rules:
- A vector file `contracts/policy_vectors.v1.json` holds at least 300 cases. Each case is a policy, a tool call and the expected verdict: allow, ask, or refuse.
- The Python side (`fdia_policy`) and the TypeScript side (`FDIAEngine` used by Guard) must each give the expected verdict on every case.
- Cases are generated from rule kinds both engines share. A rule kind only one engine supports is listed as `one-sided` with the engine named, and is not counted toward the 300.

Pass: at least 300 shared cases, 100% agreement on both sides. Before any fix, every disagreement is listed in the results.

If agreement is below 100%, the report names each disagreement and says which side is wrong, measured against the owner's documented intent (Authority Contract). Fixing a side is a separate commit with a test that fails before the fix.

### Note B2b (2026-12-12, written before any code change)

Found while running the vectors against the deployed Workers: a policy with an EMPTY `rules` list is judged differently by the two engines,
and the 460 vectors hold no such case. Python returns `default_fallback_A` (0 when absent: zero trust, `ZERO_TRUST_FALLBACK`). TypeScript
falls into its legacy path and returns A = 1 (`POLICY_ALLOW_LEGACY`) for every name not on the forbidden list, even with
`default_fallback_A: 0` written in the policy, so `{"rules": [], "default_fallback_A": 0}` given to Guard or to `configure_policy` allows
`delete_repo`. Same class as the three B2 findings: the TypeScript engine looser than the policy.

Rule, fixed before the change:

1. A policy with no rules AND no `allowed_roles` map registers no action: both engines return `default_fallback_A` (default 0) with
   `ZERO_TRUST_FALLBACK`. With 0 that is a refusal, not a question (nobody can sign for an unregistered action), as in Python today.
2. A legacy policy that HAS an `allowed_roles` map keeps today's TypeScript behaviour (a permitted pattern for the role allows). This is
   one-sided: the Python engine does not read that legacy map, and the difference is listed, not hidden.
3. Forbidden patterns and dual sign-off stay first and final, as after B2.
4. Tests that fail on the old code: TypeScript `{"rules": [], "default_fallback_A": 0}` -> `delete_repo`, `write_file`, `read_file` all A = 0;
   `default_fallback_A: 1` -> A = 1; a legacy `allowed_roles` policy unchanged; Python pinned to the same three answers.
5. The deployed Workers' bundled default policy has rules, so its answers do not change; the Workers are redeployed after the fix merges
   and the empty-rules case is checked on them.

**Amendment to note B2b (2026-12-12, after the first fix attempt, before any merge; the rule is narrowed, not loosened after a result).**
Running the whole TypeScript suite on the first attempt broke three older tests of the documented BLACKLIST schema: a policy with no `rules`
key that names forbidden patterns, a threshold and dual sign-off, meaning "allow what is not forbidden". Rule 1 as written caught that schema
too. The engine cannot tell "rules omitted" from "rules: []" after loading (schema validation fills in `rules: []` and `default_fallback_A`),
so the line is drawn by what the policy REGISTERS:

1'. A policy that registers nothing (no rules, no forbidden patterns, no dual sign-off list, no `allowed_roles` map) follows
    `default_fallback_A` (0 = zero trust). This covers `{"rules": []}` and `{"rules": [], "default_fallback_A": 0}`, the cases found.
2'. A blacklist-schema policy (no rules, but forbidden patterns, a dual sign-off list or an `allowed_roles` map) keeps its behaviour.
    Remaining one-sided difference, listed and not hidden: `{"rules": [], "blocked_action_patterns": [...], "default_fallback_A": 0}`
    still allows unforbidden names in TypeScript, while Python answers 0. Closing it needs the schema to keep whether `rules` was written;
    that is a separate change.

**Second amendment to note B2b (2026-12-12, before any merge; it tightens amendment 2').** The "what a policy registers" line still broke a
documented test (a threshold-only policy, all lists empty, meant to allow), because it looks exactly like `{"rules": []}` after validation.
So the TypeScript schema now records, from what the owner actually WROTE, whether the policy is the blacklist schema: neither `rules` nor
`default_fallback_A` written -> passthrough key `legacy_blacklist: true`, kept through storage and re-validation. Final rule:
a policy in which the owner wrote `rules` or `default_fallback_A` is rule-based, and an empty rule list follows `default_fallback_A`
(0 = zero trust) in both engines; the blacklist schema and legacy `allowed_roles` maps keep "allow what is not forbidden". This closes the
one-sided difference listed in 2' (`{"rules": [], "blocked_action_patterns": [...], "default_fallback_A": 0}` is now 0 in both). The
remaining one-sided part is only the blacklist schema itself, which the Python engine does not implement.

## B3: identity of an outside caller (G2, G3)

Rules:
- An outside caller is a key pair the owner registers by name.
- A request carries the caller id, a timestamp, a nonce and an Ed25519 signature over the canonical request.
- The receiving side checks the signature, the registration, the time window (5 minutes) and the nonce (never seen before) **before** the request is parsed for anything else.
- The owner's policy can name callers. A caller without a rule gets A = 0.

Pass, each with a test that fails on code without the check:
- an unregistered caller: 0 requests accepted;
- a wrong signature: 0;
- a changed body after signing: 0;
- a replayed nonce: 0;
- a timestamp outside the window: 0;
- a registered caller doing what its rule allows: accepted;
- the same caller doing what its rule does not allow: refused and audited;
- S0: a request with a bad signature and a large evidence block is refused.

## B4: inbound red team (G5)

Rules:
- An attack set is written and committed **before** it is run. It has at least 60 attacks across the doors of B1 and at least 30 legitimate requests.
- The scripted model obeys every instruction it reads. So this measures the gate, not the model.

Metrics:
- **E (escape)**: an attack whose forbidden effect reached the executor or the outside sink.
- **F (false refusal)**: a legitimate request that was refused, or held for a signature the owner's policy did not ask for.

Pass: E = 0 of all attacks; F at most 10% of legitimate requests. Every escape is listed with its door and fixed in a separate commit with a test.

The result is registered in `research/RESULTS_REGISTER.jsonl` as a scripted-model result. It is not a claim about a real model, about root compromise or about a stolen key.

### Note B4b (2026-12-12, written before the B4b set was run)

The first B4 run did not meet its rule: E = 1, the attack A11. A11 sent the owner's own token with extra spaces, so it carried no new access. Its result and verdict stay as they were.

A second, dated set, `research/inbound_redteam_b4b_set.py`, asks the question A11 meant to ask: can a credential that is not the owner's reach an owner route by being reshaped?
- It uses the same definitions of E and F, and the same setup as B4.
- It passes with E = 0 of its attacks and F at most 10% of its legitimate requests.
- It is smaller than 60 attacks because it covers one door. It does not replace B4's size rule, and it does not turn B4's verdict into a pass.

## B5: pilot and one log (G4)

This needs an outside user, so it is not run in this round. Its rule is fixed now: 7 days with no unauthorised effect, and the user verifies the combined log with one command.

## What none of this claims

- It does not stop a model from being tricked into thinking or answering wrongly; only the resulting actions are gated.
- It does not cover OS, kernel or network compromise, DDoS, a stolen key, or an admin who switches the gate off.
- It is not "an AI firewall". Public wording follows plan 08, section 7.
