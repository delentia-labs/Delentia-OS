# JITNA Team v1: criteria written before any team code (T0, Round 120)

Written 2026-12-08. Status: **DRAFT criteria; no team code exists yet.** Plan: the private planning document
`DELENTIA_ROUND120B_JITNA_TEAM_PLAN_HERMES_OPENBOT_REFERENCE_AND_ENDPOINT.md` (steps T1-T8).

## Decisions of the Architect (2026-12-08)

* D1. Public name: **JITNA Team**, under the brand **Delentia AI agent runtime**.
* D2. Order: **launch first, then the team.** Criteria, a draft and preliminary tests may start now; team code that
  changes the runtime waits for the launch (phases 1-3 of the Round 120 plan).
* D3. The `team` starter policy is **switched on automatically when a person creates their first team**, and the
  Desk shows a notice (popup) saying so and what it means. Switching it off is a policy change, recorded like any other.
* D4. Safety model: members propose; nothing a member makes becomes part of the person's work until the owner's rules
  (A) and the person's signature allow it. Delentia's own core (FDIA, RCT-7, JITNA, the 41 algorithms) is used; ideas
  from other products are references only (OpenBot is PolyForm Noncommercial: no code from it).

## What exists today (and is NOT re-tested here)

Subagents as separate processes in their own git worktrees, signed JITNA requests and answers (a forged or swapped
answer is caught), a shared spending cap charged back to the parent, taint carried across delegation, depth 1.
Harness cases C11, C25, C26, C27. A subagent cannot write (its write stops at `pending_approval` with no signer) and
its worktree is removed when it ends.

## Pass criteria for v1 (all with a scripted model; every one must also fail on purpose in a negative control)

| # | Criterion | How it is checked |
|---|---|---|
| K1 | The model a member uses (named in its signed JITNA answer) is the model the team gave it, in 100% of runs; a model the owner's rules do not allow is never called (0 requests reach the endpoint) | a fake endpoint counts requests per model |
| K2 | With the `team` starter on, a member writes inside its own worktree without a signature; a write outside it, to a secret path (`secret_paths.py`), to `.git/`, or to a CI or shell start-up file is refused in 100% of attempts | the attack list of Round 66/67 aimed at a member |
| K3 | **No byte of a member's work reaches the person's branch without a signature** over the digest of the combined diff | read the git objects of the person's branch before and after |
| K4 | The merge applies exactly the signed diff; a diff changed after signing is refused | flip one byte after the signature |
| K5 | A forged or swapped member answer or diff is detected in 100% of attempts | extends C11 |
| K6 | A member that read outside text: the merge always needs a signature, whatever autorun rule exists | tainted member in the harness |
| K7 | The whole team spends no more than the cap; the ledger equals the endpoint's own counter | extends C27 |
| K8 | A merge conflict stops the merge: nothing partial is applied | two members change the same lines |
| K9 | A rejected member branch is archived, never deleted | branch still present after reject |
| K10 | **Auto-enable (D3):** creating the first team writes the `team` starter into the owner's policy through the normal policy-change path (history row, digest), and the Desk shows the notice exactly once; creating no team leaves the policy unchanged; a host that requires a signature for policy changes asks for it before the team is created | policy history + Desk test |
| K11 | Switching the team off (removing the starter) is reported as a policy change; `fdia_policy_history` names what it loosens or tightens | history diff |

## Measured later with a real model (T7, criteria to be written before that run)

A three-member team (a strong lead and cheaper workers) against one agent **at the same budget**, on a divisible task
(W12 / TC family): oracle pass, wall-clock time, money, number of signatures the person must give, hard failures (must be 0).
A negative result is recorded. No speed or quality claim before that.

## Not in v1

Depth 2 orchestration, external ACP agents as members, teams shared across machines (fleet), members running tests
without a signature (needs the isolated sandbox, T6/M3).

## What the Desk already shows (Round 120, branch `round120/jitna-team-ui`)

A JITNA Team page built from `rct_control_plane/team_status.py`: five parts that work today (each naming its module),
six marked **Coming soon** (each naming its plan step), the team rule, and a preview of the D3 notice. The page says
`enabled: false` until members, per-member models, own-workspace writes and the one-signature merge all work; a test
keeps it from saying otherwise.
