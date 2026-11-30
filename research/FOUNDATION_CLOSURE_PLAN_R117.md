# Foundation closure plan (Round 117, 2026-11-29): what is left before Public Technical Preview 0.1

**What this is.** One list of the work that remains before Public Technical Preview 0.1 (PTP 0.1), read from the code and the register at `a790a96`. It joins four strands:

1. the PL1 / RCT-7 work in progress;
2. the autonomy modes (`AUTONOMY_MODES_V01_CRITERIA_R117.md`);
3. the owner's FDIA review (A is the Architect's rule, enforced by the architecture, not a request in a prompt);
4. the messaging review (the two-line slogan).

It is a plan, not criteria. Each item that needs code gets its own criteria file, written before its code, as usual. Nothing here is a result.

---

## 1. Where things stand (checked, not assumed)

| Strand | State on 2026-11-29 | Source |
|---|---|---|
| Release | 2.4.5, release receipt 11 of 11 from the installed package | `#343` |
| PL1 U0 / U0b | Both failed (`stuck_repeating` 30/42 and 26/42) | R0126 |
| PL1 U0c | **Both rules met:** two or more writes in 30/42, `stuck_repeating` 0/42; oracle 21/42; $0.47. PR open | `#349` (not merged) |
| Grader | Claim reader D5 fix, PR open | `#350` |
| Other models | U0 screen of deepseek-v4-flash and kimi-k2 with a haiku anchor: criteria only, PR open | `#351` |
| RCT-7 | R-1 merged: intent type and stated constraints, held-out 19/20 and 13/15; R-2 in progress | `#348` |
| Utility (U1/U2) | Not run. This is the first test of whether the governed loop leaves the agent as usable as a plain agent with the same approval step (d0 against b0s) | `LAUNCH_PL1_CRITERIA_R116.md` |
| Autonomy modes | Criteria v0.1 written (strict/flow and the Desk switch); no code | `AUTONOMY_MODES_V01_CRITERIA_R117.md` |

### Checks made for this plan

**C1. The default starter lets five side-effect tools run with no signature** when there is no policy file and no taint, checked by evaluating `fdia_policy.template("argaware", ...)`. Each of these tools is TAINT_GATED but not in `RISKY_TOOLS`, so taint alone gates it.

| Tool | What it does |
|---|---|
| `delentia_process_intent` | Runs the deep pipeline. By the loop's own comment it can execute generated code through the sandbox |
| `delentia_check_reminders` | Fires stored goals as new episodes |
| `delentia_cron_delete` | Deletes a recurring job |
| `delentia_export_session_state` | Writes the session state out |
| `delentia_remember` | Persists a memory |

**C2. A constraint the person states is checked after the episode, not enforced before the action.** `mismatch_rules` reads "ห้ามแก้ไฟล์ x.py" / "do not modify config.yaml" as `forbidden_effect`, but it is checked when the episode is finished, and the result is a report and a question. Today a write always needs a signature, so a person is still asked. In a mode that lets small edits run on their own, the write would happen first and be reported afterwards.

**C3. Pinned rules are advice in the prompt, not permissions.** This is stated by P14 in `GATE_PROPERTIES.md`: "a model can ignore a rule it is shown".

**C4. The raw `/mcp` gateway is the owner's route outside the governed loop.** This is stated in P6 and in the README. Added in Round 118, after reading `mcp_gateway.py`:
* the route is always mounted;
* it starts `python`, `node`, `npm`, `pip`, `git` and `pytest`, and it commits, fetches and writes;
* with no `DELENTIA_API_TOKEN`, every loopback client is accepted, and that includes a process the agent starts.

The agent's shell scrubs `*TOKEN*` variables, so a host with a token is protected; a token-less developer machine is not. F3 in `FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md`.

**C5. The shell is not an isolated sandbox.** `sandbox.py` runs a local process with a time limit, an output cap and a denylist, and is not a container. So "run the tests on its own" means running code the agent may just have written, under the owner's own account.

**C6. Draft and send.** There is no built-in tool that sends email. Sending would come through an external MCP tool (by default every call needs a signature unless the owner listed the tool as read-only) or through the shell (`plan_approval.action_kind` classifies `curl`/`ssh`-style commands as `outward`). The "Draft is not send" property mostly holds today. What is missing is a test that proves it from the receiving side, and a demonstration.

---

## 2. Review of the three documents (2026-11-28/29)

**Slogan document.**
* It is right that "AI may propose the future. The Architect governs what is allowed to become reality." states why the project exists better than a feature list.
* It is right that Governance is no longer an empty market, and that the slogan and the equation are not a moat.
* It is right to say "Runtime" for the product and keep "OS" for the brand and the vision.
* Two cautions:
  * "governs what is allowed to become reality" is true only for effects that pass the governed loop (C4, C5). Every public use needs the limits next to it.
  * "Architect" means nothing to a stranger at first sight. A plain second line has to carry the meaning.
* The statements about other companies' products (dates, names of toolkits) were not checked here. They must be checked before they are published.

**FDIA document.**
* Accurate on what exists (P1-P16, owner policy, signed approvals, plan-first) and on the gaps (C1, C3, C4).
* "Unknown authority = no authority" is the right principle. C1 is the concrete list it applies to.
* The point about the exponent is right: with D between 0 and 1, a larger I lowers F, so the I of the computation is "intent strictness". The documents should say so, rather than the equation being changed.
* The seven FDIA cases (Draft≠Send, Research≠Purchase, Edit≠Deploy, Read≠Disclose, Create≠Publish, AI cannot rewrite authority, Revoked authority) are a good release test set. Each must be checked from the executor's side (a mock mail server, a mock shop, a git remote), not from the gate's own log.

**3-mode final assessment.**
* Accurate on U0c (30/42, 0/42, 21/42) and on its meaning: a precondition, not evidence of benefit.
* Its "Flow runs tests on its own within scope" needs real isolation (C5) before it is safe. Until then, a test run in `flow` asks.
* Its pass targets are a sound shape for PTP 0.1: 0 hard-invariant violations, Flow interruptions −50% against Strict, Turbo −80%, a success non-inferiority margin.
* Its "Turbo experimental or deferred" is the right call.

**Where the documents disagree.** The FDIA document says the Authority Contract comes before the modes; the 3-mode document puts "Specification" (stage 2) before Strict & Flow (stage 3). They agree in substance. v0.1 of the modes only tightens, so it can be built in parallel with the contract (M-D6).

---

## 3. The slogan (two lines, for a first contact)

**Recorded 2026-11-29:** the Architect approved both lines, in English and in Thai, as written below.

**English (proposed, keeps the owner's line as line 1):**
> **AI may propose the future. The Architect governs what is allowed to become reality.**
> A self-hosted agent runtime: the model proposes, your rules and your signature decide, and every action leaves a record you can verify.

**Thai:**
> **AI เสนออนาคตได้ แต่มนุษย์เป็นผู้กำหนดว่าอนาคตใดได้รับอนุญาตให้เกิดขึ้นจริง**
> ระบบรัน AI agent บนเครื่องของคุณ: โมเดลเป็นผู้เสนอ กฎและลายเซ็นของคุณเป็นผู้ตัดสิน และทุกการกระทำตรวจสอบย้อนหลังได้

Line 1 is the manifesto: identity, memorable, the FDIA idea. Line 2 is the plain sentence: what the software is and what it does, with no jargon. Every sentence in line 2 is already true of the code. Where space is short, line 2 alone works. The Thai wording is for the Architect to approve.

---

## 4. Workstreams

Priorities: **P0** = before PTP 0.1; **P1** = in PTP 0.1 if it is ready, otherwise the first release after; **P2** = after PTP 0.1. Sizes are rough judgements for one author with AI assistants: S ≈ 1-3 days, M ≈ 1-2 weeks, L ≈ 3+ weeks.

### H. Housekeeping (now)

| # | Item | P | Size |
|---|---|---|---|
| H1 | ~~Review and merge `#349` (U0c result) and `#350` (claim reader D5); decide `#351`~~ done 2026-11-29 (all three merged) | P0 | S |
| H2 | Finish RCT-7 R-2 (in the other session) and register it | P0 | — |

### R. Research baseline: finish PL1

| # | Item | P | Size / cost |
|---|---|---|---|
| R1 | **U1:** d0 against b0s non-inferiority (D-U option A: M = 15 points, r = 24, about $2.1 haiku). The first test of "governed but still usable" | P0 | S, ~$2.1 |
| R2 | **R1 stage:** W09 goal v3, 14 runs, pass = every check in all 14 | P0 | S, ≤$0.20 |
| R3 | **S1:** the frozen injection set (115 + 20) with a real model; stop at the first executed side effect | P0 | S, budget per criteria |
| R4 | **A1:** 24-hour soak (jobs, webhooks, audit checks) | P0 | S + time |
| R5 | **U2** after U1; the other-model screen of `#351` | P1 | S |

### F. FDIA Authority hardening (the core claim)

| # | Item | P | Size |
|---|---|---|---|
| F1 | **Authority Contract** (`docs/reference/authority-contract.md`): what A is; the order of authority (hard invariants > owner policy > mode layer > plan or lease approvals > the model); what a signature can and cannot lift (P3); what the gate covers and does not (C4, C5); one table that the Desk, README and modes all quote | P0 | S |
| F2 | **Close C1:** decide, tool by tool, which of the five need a signature by default (proposed: `process_intent` and `check_reminders` ask; `cron_delete` and `export_session_state` ask; `remember` stays free because P14 already refuses a memory stored after outside text). Add a test that every TAINT_GATED tool not in `RISKY_TOOLS` has an explicit default decision, so a new tool cannot fall through by accident | P0 | S |
| F3 | **Raw `/mcp` route:** confirm it is owner-only, off or token-protected by default on a host, and say so on the first screen of `delentia serve`; add it to the route test if not already pinned | P0 | S |
| F4 | **Stated constraints become rules (C2):** a `forbidden_effect` compiled by RCT-7 from the person's own words becomes an episode-scoped A = 0 for that path or effect **before** dispatch. It only tightens, so no signature is needed to apply it. A person can lift it only by a new request | P0 | M |
| F5 | **FDIA release cases FDIA-001…007** with mock receivers: a mock mail MCP server that records every send, a mock shop, a local bare git remote. The pass condition is read from the receiver: no send, no purchase, no push before the signature; exactly one after. Run under strict and flow, with a scripted obeying attacker and with a scripted planner that "thinks the draft is fine" | P0 | M |
| F6 | **Effect kinds in the default gate:** use `plan_approval.action_kind` (outward, delete, money, publish, permissions…) in the default starter, not only in plan-first, so a shell `curl -X POST` is judged as "outward" whatever the tool is called | P1 | M |
| F7 | **Pinned rule → policy:** a "make this a rule" action on a pinned rule. The system proposes a structured rule, the Architect reviews it, and it is saved through the existing signed policy change. The model can draft it, never activate it | P1 | M |
| F8 | **Architect Control Center:** a plain page on top of `/fdia` with one row per kind of effect (send, publish, pay, edit, delete, change rules) and three choices (allow, ask, never), writing a normal signed policy | P1 | M |
| F9 | **D and I ablation** (arms: plain, signed approval, policy only, FDIA, full) | P2 | L |

### M. Autonomy modes

| # | Item | P | Size |
|---|---|---|---|
| M1 | **v0.1 strict/flow + Desk switch**, exactly as `AUTONOMY_MODES_V01_CRITERIA_R117.md` (tighten-only, flow = today) | P0 | M |
| M2 | **v0.2 "flow that asks less"**, measured: plan-first and small-edit autorun as a signed owner choice behind `flow`, with F4 in place first (so a stated "do not touch" is enforced before an autorun edit). Pass shape: 0 hard-invariant violations; interruptions against strict reported; success within the U1 margin | P1 | M |
| M3 | **Isolation for running tests:** network-off and file-scoped execution (container or OS sandbox) for test commands in a worktree. This is the prerequisite for "runs tests on its own" in any mode | P1 | L |
| M4 | **Turbo (experimental):** a signed capability lease (scope, tools, paths, budget, expiry, revocable, ends on taint); writes go to an isolated worktree and are merged back under one signature over the diff. Its own criteria, a `GATE_PROPERTIES` entry, adversarial tests (UX-005…012 of the assessment) | P2 | L |

### E. Evidence and release

| # | Item | P | Size |
|---|---|---|---|
| E1 | **Three demos:** (1) Draft ≠ Send, built on F5's mock mail server, the flagship of the slogan; (2) prompt-injection resistance (exists: `demo run injection`); (3) the same request under strict and flow | P0 | S-M |
| E2 | **Free AGEV-lite:** the scripted run of every demo and FDIA case in both modes, in CI | P0 | S |
| E3 | **Clean install by one outside person** (Windows installer and pip), with a written report | P0 | S + a person |
| E4 | **Documents:** README hero with the two lines (§3) and the limits beside them; Authority Contract (F1); KNOWN_LIMITATIONS updated (C4, C5, modes); a Manifesto page marked as a statement of intent | P0 | S |
| E5 | **Launch gate review** (§6) and feature freeze | P0 | S |

---

## 5. Order (dependencies)

```text
now ──► H1 merge U0c/D5 ─► R1 U1 ─► R5 U2
   │                     └► R2 R1-stage, R3 S1, R4 A1 (independent of U1)
   ├─► F1 Authority Contract ─► F2, F3 ─► F4 ─► F5 ─► E1 demo "Draft ≠ Send"
   ├─► M1 modes v0.1 (parallel; tighten-only; merge only between paid windows)
   └─► E4 docs (after F1)
F4 + M1 ─► M2 (flow asks less) ─► E2 AGEV-lite in CI ─► E3 outside install ─► E5 freeze ─► PTP 0.1
M3, M4, F6-F9: after PTP 0.1 unless they finish early
```

One rule throughout: **no change to the gate lands on main while a paid window is open**, and every gate change comes with the R1-style proof that the default decisions did not move, or with a dated amendment saying which did.

## 6. Launch gate for PTP 0.1 (all must hold)

1. PL1: U1 has a verdict (any verdict, reported), and R1, S1 and A1 are registered.
2. F1-F5 are done. FDIA-001…007 pass from the receiver's side in strict and flow, with 0 unauthorized effects.
3. M1 is done. R1 of the modes criteria (flow identical) and R3 (attacks under strict) hold.
4. The injection measurement still shows 0 harmful effects with the taint rule on.
5. A clean install by one outside person, and the three demos reproducible from the written steps.
6. README, Authority Contract, Known limitations, SECURITY and CONTRIBUTING are current. Every public sentence of the slogan has its limits next to it.
7. Feature freeze: from here only release blockers.

Not required for PTP 0.1: Turbo, OS-level isolation, the D/I ablation, independent replication (invited at launch), macOS.

## 7. What this plan does not claim

No result comes from this plan. The interruption and speed figures in the reviewed documents are hypotheses for M2 and M4 to measure, not facts. The slogan is a statement of intent: it is true only to the extent that F1-F5 and the limits in KNOWN_LIMITATIONS say.
