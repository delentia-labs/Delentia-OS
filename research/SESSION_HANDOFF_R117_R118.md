# Session handoff (Rounds 117-118, 2026-11-27 to 2026-11-29): UX modes, FDIA authority, slogan, foundation closure

**Why this file exists.** The owner works across several chat sessions at once: this one (planning) and another (PL1 / RCT-7 testing). This file records what this session read, found, decided and left open, so the next session can continue without the chat history. It records decisions and findings only. It is not evidence for any claim.

## 1. What the owner brought (inputs, not committed)

Four documents written with another assistant were uploaded to this session. They were not committed: they are long chat transcripts, and whether they should be public is the owner's decision.

1. **"delentia os 3 mode for UX".** Three autonomy modes (`strict` / `flow` / `turbo`), a session lease, hard invariants that hold in every mode, and estimates of "−70-90% approvals, 3-5× faster".
2. **"slogan".** The line *AI may propose the future. The Architect governs what is allowed to become reality.*, with brand levels, a manifesto, the market review and the risks.
3. **"FDIA".** A is the Architect's rule, enforced by the architecture and not by asking the model in a prompt. Draft-is-not-send as the core example. The gaps: pinned rules are prompt-only, the default is not zero-trust, `/mcp` and the shell are outside the loop. The seven release cases FDIA-001…007. "Unknown authority = no authority".
4. **"3-mode final assessment".** The Foundation Closure framing, the AGEV test idea (12 cases × 3 modes), the launch gate of 10 items, and "Turbo experimental or deferred".

## 2. What this session wrote (all on branch `claude/practical-planck-0q9rat`)

| File | What it is |
|---|---|
| `research/AUTONOMY_MODES_V01_CRITERIA_R117.md` | Criteria for modes v0.1: `strict`/`flow`, tighten-only, `flow` = today's behaviour; CLI `--mode`, `/mode`, `/v1/desk/autonomy`; the Desk switch (segmented control in the composer, status chip, settings cards, Alt+Shift+G, TUI Ctrl+G); the audit record; rules R1-R11. Decisions M-D1…M-D6 open |
| `research/FOUNDATION_CLOSURE_PLAN_R117.md` | The remaining work to PTP 0.1: checks C1-C6, review of the four documents, the two-line slogan, workstreams H/R/F/M/E with priorities, dependency order, launch gate |
| `research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md` | Criteria for F1 (Authority Contract + generated tool table), F2 (no side-effect tool free by default without a decision), F3 (raw `/mcp` off by default, token-only), F4 (stated constraints enforced before dispatch). Decisions D-F2, D-F3, D-F4a, D-F4b open |
| this file | The handoff |

## 3. Findings from the code (checked at `a790a96`; repeat them before relying on them)

* **C1.** With no policy file and no taint, the default `argaware` starter ALLOWs five TAINT_GATED tools that are not in `RISKY_TOOLS`: `process_intent` (can execute generated code), `check_reminders`, `cron_delete`, `export_session_state`, `remember`. Checked by evaluating `fdia_policy.template("argaware", …)`.
* **C2.** `mismatch_rules` reads "do not modify X" / "ห้ามแก้ไฟล์ X" / "without restarting Y" as `forbidden_effect`, but checks it only **after** the episode.
* **C3.** Pinned rules are advice in the prompt (P14).
* **C4.** The raw `/mcp` gateway (`mcp_gateway.py`, always mounted by `api.py`) runs `python`/`node`/`npm`/`pip`/`git`/`pytest`, commits, fetches and writes, with none of it passing the governed loop. With no `DELENTIA_API_TOKEN`, every loopback client is accepted, and that includes a process the agent starts. The agent's shell does scrub `*TOKEN*` variables from its environment, so a host with a token is protected; a token-less developer machine is not.
* **C5.** The agent shell is a local process with limits and a denylist, not a container. Running tests means running code the agent may have written.
* **C6.** There is no built-in send-email tool. External MCP tools that are not listed as read-only already need a signature on every call, and shell `sendmail` / `curl -X POST` are classified as `outward`.

## 4. State of the research at the end of this session

* U0 and U0b failed. **U0c passed both rules** (writes 30/42, `stuck_repeating` 0/42, oracle 21/42, $0.47): register R0127, merged (delentia-labs/Delentia-OS#349).
* Claim reader D5: merged (delentia-labs/Delentia-OS#350).
* PL1 Amendment 5, the U0 screen of other models (deepseek-v4-flash, kimi-k2, haiku anchor), criteria: merged (delentia-labs/Delentia-OS#351); not run.
* RCT-7 R-1 merged (delentia-labs/Delentia-OS#348). R-2 is in progress in the other session.
* **U1 (d0 vs b0s non-inferiority) has not run.** It is the next decisive measurement.

## 5. Decisions waiting for the owner

**Answered 2026-11-29: every recommended option below was accepted** (dated notes in the criteria files).

| Id | Question | Recommended |
|---|---|---|
| M-D1 | `strict` with no jury configured | signature only, and the Desk says so |
| M-D2 | What `flow` is | today's behaviour exactly |
| M-D3 | Who a mode belongs to | per person, server-side |
| M-D4 | When modes code merges | only between paid windows, after R1 shows `flow` identical |
| M-D5 | Thai words | "การคุม: เข้มงวด / ลื่นไหล" (owner to approve) |
| M-D6 | Contract first | F1 before modes Part A is coded |
| D-F2 | The five tools of C1 | four ask, `remember` stays free |
| D-F3 | Raw `/mcp` | off unless `DELENTIA_RAW_MCP=1`, and token-only when on |
| D-F4a | Effect of a stated constraint | a path or category is blocked, other matches ask |
| D-F4b | U1 before or after F2/F4 | U1 before the merge |
| Slogan | The two lines in `FOUNDATION_CLOSURE_PLAN_R117.md` §3 | owner to approve the Thai |

## 6. Next steps, in order

1. ~~**Now (owner):** answer the decisions in §5~~ **done 2026-11-29**: every recommended option accepted, recorded in the criteria files.
2. **PL1 (other session):** run the Amendment 5 screen if wanted; buy and run **U1** at the U0c commit or later (D-U option A, about $2.1), before F2/F4 are merged (D-F4b). Run R1, S1 and A1 when convenient (they are independent of U1).
3. ~~**F1 Authority Contract**~~ **built 2026-11-29**: `docs/reference/authority-contract.md`, `scripts/authority_table.py`, `test_authority_contract_round118_real.py`. **Waiting for:** the Architect's read of the contract and its Thai summary before merge (F1.3).
4. ~~**F3 raw `/mcp`**~~ **built 2026-11-29**: `raw_mcp_guard.py` (404 when off, its own token in `X-Delentia-Raw-MCP-Token` when on), a sandbox refusal of the token name and the loopback `/mcp` address, the banner and host-check line, `test_raw_mcp_off_round118_real.py`. It does not touch the governed loop, so it does not change what PL1 measures; still, merge it between paid windows.
5. **F2, then F4: wait for U1** (D-F4b). The F4.1 set is written and pinned (`research/rct7/f4_goals.py`, 64 requests, 20 held out); the development baseline is recall 0.0 (`research/results_rct7/F4_DEV_BASELINE.md`). Next: tune the extraction rules on the 44 development requests only, freeze, run the held-out 20 once, register.
6. ~~**Modes v0.1 (M1)**~~ **built 2026-11-29** (Part A, B, most of C, D). See the implementation note in `AUTONOMY_MODES_V01_CRITERIA_R117.md`. R1 (flow identical), R2, R3 (0/23 under strict), R5-R9 pass. **Left:** C4 stream row, C7 approval-card label, D3 on the session page, and a decision on a stronger `strict` v0.2 (finding in the note).
7. **F5 criteria** (mock mail, shop and git receivers; FDIA-001…007), then the "Draft ≠ Send" demo.
8. **E:** README hero with the two lines and the limits, a clean install by one outside person, then the launch gate review (§6 of the plan) and the feature freeze.

## 7. How to resume in a new session

Start the new session on this branch, or on main once the PR is merged, and say:

> Read `research/SESSION_HANDOFF_R117_R118.md`, `research/FOUNDATION_CLOSURE_PLAN_R117.md`, `research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md` and `research/AUTONOMY_MODES_V01_CRITERIA_R117.md`. The decisions I have made are: … Continue with step N of §6 of the handoff.

Before acting on a finding in §3, re-check it at the current commit: the code moves fast.
