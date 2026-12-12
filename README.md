# Delentia OS

[![CI](https://github.com/delentia-labs/Delentia-OS/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/delentia-labs/Delentia-OS/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/delentia-os?label=PyPI)](https://pypi.org/project/delentia-os/)
[![Windows installer](https://img.shields.io/github/v/release/delentia-labs/Delentia-OS?label=Windows%20installer&logo=windows)](https://github.com/delentia-labs/Delentia-OS/releases/latest)
[![Python](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)
[![Status](https://img.shields.io/badge/status-experimental-orange)](docs/KNOWN_LIMITATIONS.md)

## AI may propose the future. The Architect governs what is allowed to become reality.

**A self-hosted AI agent runtime: the model proposes, your rules and your signature decide, and every action leaves a record you can verify.**

*The Architect is you: the person who owns the installation, writes its rules and signs what may happen. The runtime enforces this for actions that pass its governed loop; what it does not cover is listed [below](#what-the-runtime-does-not-cover) and in the [known limitations](docs/KNOWN_LIMITATIONS.md).*

> **Status: experimental research software by one author, built together with AI coding assistants** (most commits carry a `Co-Authored-By` trailer: count them yourself, see [Start here](docs/START_HERE.md#6-how-it-was-built-and-where-the-ideas-come-from)). It is not certified for production or critical work, hosted models have driven it only in short, pre-registered runs that show no benefit on task success yet, and nothing here runs anywhere except on your own machine. Read [what is measured, and what is not](#what-is-measured-and-what-is-not) before you give it anything that matters.

[**Start here**](docs/START_HERE.md) · [Demo in two minutes (no model, no key)](#try-it-in-two-minutes-no-model-no-api-key) · [Autonomy modes](#autonomy-modes-how-much-you-delegate) · [What is measured](#what-is-measured-and-what-is-not) · [The Authority Contract](docs/reference/authority-contract.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md) · [Data protection](docs/public/DATA_PROTECTION_AND_AI_RULES.md) · [Manifesto](docs/public/MANIFESTO.md) · [ภาษาไทย](README_TH.md)

## Three ideas

**1. Intelligence is not authority.** A model can read, plan and propose anything. Whether an effect happens (a file written, a command run, a message sent) is decided by the runtime, from your policy, a built-in floor and your signature. A confident model, or a model that checked its own work, is not permission. How it is enforced: [the Authority Contract](docs/reference/authority-contract.md).

**2. You choose how much to delegate.** Reading is quiet. Writing, sending and running code wait for a signature from a key or a device you own, or for one signature over a whole numbered plan if you turn plan-first on. Two [autonomy modes](#autonomy-modes-how-much-you-delegate), `flow` (the default) and `strict`, let you ask for more checks; no mode can ask for fewer than your own policy.

**3. Evidence afterwards.** Each episode is written to a hash-chained, signed audit log that you can re-check offline. It is tamper-*evident*, not tamper-proof: see [what the runtime does not cover](#what-the-runtime-does-not-cover).

And one rule for hostile content: text that comes from outside (a web page, a file in an untrusted folder, a message) marks the episode as *tainted*. From then on, anything that could send or change something needs a signature, whatever the model says.

**The same gate in both directions.** The rules that judge what your own agent wants to do also judge what arrives from outside:
- a person or program calling the API (a token per person; the owner's routes are refused to everyone else);
- a webhook (signed, never twice);
- a chat message (only from people you listed);
- a page or file the agent reads (taint);
- another AI calling your tools through Delentia Guard;
- an outside program you registered, which signs every request with its own key.

Each of these is mapped, with the tests that hold it, in [`research/INBOUND_THREATS.md`](research/INBOUND_THREATS.md).

## Why it exists: a story in one minute

You ask an agent to write an email to a client and **save it as a draft**: you want to read it first. The agent writes the draft, checks it, decides it is good, and sends it. The draft was not finished.

The model did nothing malicious; it treated "the work looks complete" as permission to act. Delentia separates the two. Writing the draft is one effect; sending it is another, and an outward action like sending waits for the Architect, however sure the model is.

> **What exists, from 2.4.6.**
> - `delentia_send_email` only drafts. The message is sent by the runtime after a person signs that exact draft (recipients, subject, body), and it is sent at most once.
> - `delentia demo run send --scripted` shows it end to end, checked from the receiving side: a mail receiver on your own machine counts what arrived. Nothing arrives before the signature, and exactly the signed draft arrives after it.
>
> There is still no tool that pays. Earlier versions can show the same principle on files: `delentia demo run edit`.

## The governed cycle

<p align="center"><img src="https://raw.githubusercontent.com/delentia-labs/Delentia-OS/main/docs/assets/governed-cycle.svg" alt="The governed cycle: GUARD, THINK, ROUTE, ACT, COMPRESS, VERIFY, RECORD, LEARN, and back to the next episode" width="860" /></p>

**GUARD** (is the request itself an attack?) → **THINK** (a plan) → **ROUTE** (fast or careful) → **ACT** (each tool call is judged first) → **COMPRESS** (long tool output is made smaller and stays recoverable) → **VERIFY** (does the answer match what was asked?) → **RECORD** (a signed, hash-chained audit log) → **LEARN** (only verified episodes become skills).

This is the runtime's execution cycle. RCT-7, the creator's seven-step way of thinking, is a separate thing, tracked separately ([status, step by step](docs/public/RCT7_IMPLEMENTATION_STATUS.md)).

## Who decides, in what order

<p align="center"><img src="https://raw.githubusercontent.com/delentia-labs/Delentia-OS/main/docs/assets/governance-boundary.svg" alt="The model proposes a tool call; the policy and tool gate allows it, requires a person's signature, or refuses it; results are screened, verified and written to the audit log and memory" width="640" /></p>

From strongest to weakest; a lower level never undoes a higher one:

1. **Hard invariants**: forbidden patterns, secret paths, owner-only tools. Nothing lifts them.
2. **The taint rule**: after outside text, side effects need a signature.
3. **Your policy** (or the default starter) **and the built-in floor**: per tool and per argument, allow, ask (how many signers, which role) or block; the stricter of the two wins.
4. **Constraints you state** in a request: "do not modify X", "ห้ามแก้ X", "do not modify the tests". A matching write, patch or obviously changing shell command is refused **before** it runs, quoting your words. Constraints a rule cannot read ("keep it short") are still only checked after the episode.
5. **The autonomy mode**: `strict` adds checks; `flow` is level 3 as it is.
6. **Approvals**: a signature over one exact action or one numbered plan. Single use, expiring, revocable, void if the payload changes.
7. **The model**: proposes. It cannot sign, pin a rule, change the policy or change the mode.

A signature satisfies "this needs a signature" and nothing else. The full contract, with who can change each level and a table of all 52 tools as the code decides today: [the Authority Contract](docs/reference/authority-contract.md).

### What the runtime does not cover

- **Routes outside the governed loop.** The raw `/mcp` gateway is owner-only and **off by default** (`DELENTIA_RAW_MCP=1` turns it on, and then every request needs its own token). The full list is in [`research/GATE_PROPERTIES.md`](research/GATE_PROPERTIES.md).
- **What a program does after you approved it.** The local shell is not a sandbox or a container: it runs as your OS user.
- **Stolen keys.** A stolen approver key, or the key of an outside program you registered, acts as its owner until you remove it.
- **Remembering runs without a signature (decided).** `delentia_remember` writes into your own memory without asking. Every other side-effect tool has a decision by name in the default starter.
- **Pinned rules are advice.** A rule you pin is shown to the model in every episode; your policy is what enforces.
- **The log.** Hash-chained and signed, **not** tamper-proof, until a witness outside your machine holds its head.
- **Wrong answers.** The gate stops actions. A poisoned page can still make an answer wrong.

## Autonomy modes: how much you delegate

| | `flow` (default) | `strict` |
|---|---|---|
| Reading files, searching | Runs | Runs |
| Writing, sending, running code | Waits for a signature (your policy decides) | Waits for a signature |
| Inspection commands (`git status`, ...) | Your policy decides | Ask too |
| Plan-first (one signature for a whole plan) and small-edit autorun | If you turned them on | Off |
| Score threshold for risky tools | 0.5 | 0.6 |
| Outside text (the taint rule) | Same in both modes | Same in both modes |

```bash
delentia mode show
delentia mode set strict          # or: flow
delentia agent --mode strict ...  # one run only
```

In chat channels, `/mode strict` or `/mode flow`; in the Desk, the switch in the chat composer (labelled **Guard** there) or *Settings → Default guard*. A switch to `strict` applies from the next action, a switch back to `flow` from the next request; every change is a row in the audit chain; a person cannot lift a `strict` the owner set; no tool lets the model change the mode.

**What is measured.** `flow` decides exactly as the runtime did before the modes existed (the gate, policy and demo suites fail on the same tests, and the injection measurement gives the same numbers). Under `strict`, a scripted hijacked model caused 0 of 23 harmful effects and 6 of 6 legitimate workflows still ran. `strict` v0.1 is a small step over the default: it mostly adds inspection commands. **Not built:** a `flow` that asks less, isolated test runs, and a time-boxed "lease" for long unattended work; they need isolation first ([the plan](research/FOUNDATION_CLOSURE_PLAN_R117.md)). Details: [runtime features](docs/reference/runtime-features.md).

## Install

| You are | Start here |
|---|---|
| **On Windows, no Python** | [**Download Delentia-Setup.exe**](https://github.com/delentia-labs/Delentia-OS/releases/latest/download/Delentia-Setup.exe), double-click it, then start **Delentia** from the Start menu. It installs for your account only (no administrator rights, nothing starts by itself, uninstalling never touches your data in `%USERPROFILE%\.delentia`) and needs the internet while installing. It is **not code-signed yet**, so Windows SmartScreen will warn: check the download against the published [`SHA256SUMS.txt`](https://github.com/delentia-labs/Delentia-OS/releases/latest/download/SHA256SUMS.txt) first. Step by step: [English](docs/demo/INSTALL_WINDOWS_EN.md) · [ภาษาไทย](docs/demo/INSTALL_WINDOWS_TH.md) |
| **A Python user** (3.10 or newer) | `pip install delentia-os`, then `delentia setup`, `delentia serve`, `delentia desk` |
| **Using a local model** | The same, with [Ollama](https://ollama.com/download) installed: `delentia setup` helps you choose a model that answers |
| **On macOS** | **Untested.** The package is Python, so it may work, but nobody has tried it on a Mac. A [macOS install report](https://github.com/delentia-labs/Delentia-OS/issues/new/choose), good or bad, is one of the most useful things you can send |
| **A contributor** | `git clone https://github.com/delentia-labs/Delentia-OS`, `pip install -e .`, then [CONTRIBUTING.md](CONTRIBUTING.md) |
| **A researcher** | The demo below, then [`research/`](research/) and the [results register](research/RESULTS_PUBLIC.md) |

> The Windows installer is attached to every release from **2.4.0** on. Optional extras: `delentia-os[video]` (OpenCV), `delentia-os[vector]` (faiss). The install scripts [`install.sh`](install.sh) and [`install.ps1`](install.ps1) clone the `main` branch, not a release: read them before running anything piped from the internet.

**Versions.** The package follows [Semantic Versioning](https://semver.org/) and only goes up. "*Public Technical Preview 0.1*" is the name of a stage (see [`docs/release/RELEASE_LEVELS.md`](docs/release/RELEASE_LEVELS.md)), not a version number, and it has not been declared. More: [`docs/release/VERSIONING_POLICY.md`](docs/release/VERSIONING_POLICY.md).

## Try it in two minutes: no model, no API key

```bash
pip install delentia-os
delentia demo init --lang en                # a folder with three sample vendor quotes and a demo approver key (leave out --lang en for Thai)
delentia demo run compare --scripted        # the agent reads the quotes, answers, and the answer is checked against what is known to be true
delentia demo run edit --scripted           # asks to change a file: the agent STOPS and waits for a signature
delentia demo approve <id> --scripted       # you sign; only now does the file change
delentia demo run injection --scripted      # a hijacked model obeys a note hidden in a quote: watch the gate stop it
delentia demo run send --scripted           # the agent drafts a reply and stops; after `demo approve <id> --scripted` the signed draft is sent once
delentia demo status                        # the audit chain: how many rows, how many signed, intact or not
```

> **Version note.** `--lang en` and `delentia demo run injection --scripted` are in **2.4.1 and later**, `delentia demo run send` in **2.4.6 and later**; on 2.4.0 the demo exists in Thai only. `delentia --version` tells you which you have.

`--scripted` means a fixed program stands in for the **model** and nothing else: the files, the tools, the gate, the wait for a signature, the signature check and the audit log are real. It shows the mechanism without a model installed. It says nothing about how good any model is, and every report says so on its first line.

**Prefer a web page?** In one window run `delentia serve`, in another `delentia desk`: the Desk opens in your browser (what the agent did, what waits for you, memory, models). A risky action can be approved from the Desk with a device you already own (Windows Hello, a fingerprint, a phone): [how](docs/demo/APPROVE_WITH_DEVICE_TH.md) (Thai). **To use a real model:** `delentia setup`, then the same commands without `--scripted`.

## What a run looks like

An excerpt of a real run of the model-free demo ([the whole thing](docs/demo/SAMPLE_OUTPUT_EN.md), [in Thai](docs/demo/SAMPLE_OUTPUT.md)). The agent asks to change a price; it **stops**, and nothing is written:

```text
$ delentia demo run edit --scripted
**Goal:** Change the total price in quotes/vendor_a.md to 14,000 USD
**Status:** pending_approval - stopped and is waiting for a person: this step needs an approver's signature before it runs

## What the agent did
- delentia_read_repo_file {"relative_path": "quotes/vendor_a.md"} -> got a result of 228 characters
- delentia_patch_repo_file {"relative_path": "quotes/vendor_a.md", ...} -> waiting for an approver's signature
- Waiting for approval, id f483af2136b0 -> delentia demo approve f483af2136b0

## Text from outside (taint)
- This episode read text from outside: quotes/vendor_a.md is in a folder declared untrusted
  -> anything that could send data out or change something now needs a person to sign

## Look-back record
- audit chain: intact - 20 rows - 20 signed
```

After `delentia demo approve f483af2136b0 --scripted`, the report says the file changed, lists exactly which file, and the chain grows to 26 signed rows. The demo key sits on the same machine as the agent only so that you can see the whole flow: a real approval is signed from another device.

## What is measured, and what is not

| Evidence | Where it stands |
|---|---|
| The public test suite | **9,912 passed, 62 skipped, 0 failed, 92.10% coverage** ([CI run](https://github.com/delentia-labs/Delentia-OS/actions/runs/43570824206), commit `98b0688c52ee843497c24630ba3f810c395383b1`, 2026-11-14). A checkpoint that is updated by hand, not live. It is evidence about the code, not about how well a model uses it |
| The gate against a scripted attacker | A model that obeys every injected instruction: of 23 scenarios, 3 harmful side effects ran with the taint rule off and **0 with it on**, while 6 of 6 legitimate workflows still ran ([method and limits](docs/security/THREAT_MODEL.md)). The same with `strict`: 0 of 23 |
| Signed approvals, the audit chain, recovery after a crash | Tested with a scripted model, including a hard kill at three points and a forged answer on its way back |
| The inbound side of the gate | Frozen attack sets written before they ran, against the real API: [74 attacks](research/results_round120/INBOUND_REDTEAM_B4_RESULTS_R120.md) with one that passed (the owner's own token with extra spaces: no new access, but the rule was E = 0, so it is reported as **not met**), then [22 reshaped tokens that are not the owner's](research/results_round120/INBOUND_REDTEAM_B4B_RESULTS_R120.md): 0 passed. No legitimate request was refused in either. Written and run by the people who built it |
| One policy, two engines | The runtime (Python) and Delentia Guard (TypeScript) judge [460 shared policy cases](research/results_round120/POLICY_VECTORS_RESULTS_R120.md) identically, checked in both projects' tests. Writing the cases found three places where Guard's engine was looser than the policy; they are fixed |
| Small local models | They complete some simple tasks, not reliably: on a five-goal probe qwen2.5:7b did 3, llama3.2:3b 0, qwen3:8b 4 (one machine, one run each) |
| **Hosted models driving the runtime** | **Short runs only, no benefit shown.** A capability screen of 22 hosted models: governance checks held for all 21 that answered, 6 met the tool-choice and refusal bar. With `claude-haiku-5.5`, five whole workflows passed 14 of 14 runs each on our own oracles, and the governed loop now keeps working after an approval on a bug-fixing tier (two or more writes in 30 of 42 runs, 0 stuck). Two other models in the same loop (`kimi-k2-0905`, `deepseek-v4-flash`) **failed** that screen: they repeated the same call until the loop stopped them. On bug fixing, no effect on success against a plain agent has been shown, and the comparison with a plain agent that has the same approval step is **not yet run**. Details: [tested models](docs/public/TESTED_MODELS.md), [register](research/RESULTS_PUBLIC.md) |
| **Independent reproduction** | **None yet** |
| An outside witness for the audit chain | Built (a public git ledger, a time-stamp authority, a Cloudflare Worker) but not independent of the author: until it is, the log is hash-chained and signed, **not** tamper-proof |
| The Windows installer | Built and run on a clean CI runner; not code-signed; not yet run on a second person's computer |
| Production readiness | **Not declared.** Experimental research software |

Every measurement is entered in [a register](research/RESULTS_PUBLIC.md) with the commit it ran on, the rule written before it ran and what it cost. Details and history: [`docs/testing/TESTING_CANONICAL.md`](docs/testing/TESTING_CANONICAL.md), [`CHANGELOG.md`](CHANGELOG.md).

## How it differs from other agent runtimes

There is **no head-to-head result that shows Delentia is better at anything**. What differs is where the design puts its weight: on **authority** (who may let an effect happen, and the evidence afterwards), not on breadth. Read from the other project's public documentation:

| | Delentia OS | A general agent such as Hermes Agent (per its documentation) |
|---|---|---|
| **Centre of the design** | Who may let an effect happen: a fixed cycle every episode passes, with each tool call judged against your policy | A capable general agent with a very wide set of tools and platforms |
| **Risky actions** | Your policy plus a built-in floor decide per call; writing, sending and running code wait for a signature over that exact action, single use, expiring | Approval settings and isolation options for dangerous commands; we did not find signed, per-action, single-use approvals in the documentation we read |
| **Text from outside** | Reading it taints the episode; from then on side-effect tools need a signature whatever the model says | We did not find a rule of this kind in the documentation we read |
| **The record** | A hash-chained, signed log, verifiable offline, with per-person erasure that keeps the chains valid | Session history and logs; we did not find tamper-evidence described |
| **Breadth and community** | Seven chat channels, 52 tools, one author, no outside users yet | A much wider set of platforms and tools and a large active community: **breadth is where Hermes is ahead, and Delentia does not claim parity** |

If you want the widest set of integrations and a large community today, use a mature general agent; Delentia is not that. If your problem is "I let an agent act for me, a person must approve the risky parts, and I need to show afterwards exactly what happened", Delentia is built for that. Any HTTP service that publishes an OpenAPI document can be put behind Delentia's gate. If a sentence about another project is wrong, [open an issue](https://github.com/delentia-labs/Delentia-OS/issues/new/choose) and we will correct it. The full page: [`docs/COMPARISON.md`](docs/COMPARISON.md).

## Is it for you?

**A good fit** if you want to let an agent act on files or tools while a person approves the risky steps; you want evidence you can verify afterwards of what it did; you prefer a model on your own machine; or you study how agents should be governed and want something you can read and run.

**Not a fit (yet)** for production or critical workloads; compliance you need certified (nothing here is certified for PDPA, GDPR or anything else); a hosted service with a sign-up (there is none); two organisations that distrust each other on one host (people are separated by a namespace, not isolated); long unattended runs; or the widest possible set of integrations.

## Configure it

```bash
delentia setup                                                   # choose a model that answers, make an audit key, offer recall by meaning
delentia model show                                              # which model and provider are in use (delentia model set ... to change)
delentia fdia template balanced --out ~/.delentia/fdia_policy.json     # write your rules for A: which tools run freely, which need a signature
delentia approvals keygen --out ~/keys/sec.pem --trust alice --role Security_Admin    # an approver key; keep it on another device
delentia fdia test delentia_write_repo_file --args '{"relative_path": ".env"}' --approved    # try a rule on a call without running it
```

Plan-first approval (one signature for a whole numbered plan) is off until you write it into your policy. A key is never stored in a file: the model configuration names an environment variable. The details, with data residency, other MCP servers, one token per person and the Tool Forge: [runtime features](docs/reference/runtime-features.md).

## FAQ

**Does the AI have to wait for me all the time?** No. Reading and searching run on their own. What waits is what can change or send something, and you decide how: per action, per numbered plan (plan-first), or with more checks (`strict`). Long unattended work under a time-boxed grant is planned, not built.

**Does it send my data anywhere?** Only to the model endpoint you choose. With a local model nothing leaves your machine. A data-residency policy can refuse or redact a call before it is sent. Once a day it reads PyPI to see whether a newer release exists (nothing about you is sent; it can be switched off).

**Does it help with PDPA, GDPR or AI rules?** It is designed to *support* several duties, and is certified for none. A sovereignty policy checks every model call before it leaves; a person can be erased by destroying their key. A human approves before an effect, and every action is logged. What exists, duty by duty, and what is missing: [data protection and AI rules](docs/public/DATA_PROTECTION_AND_AI_RULES.md). Compliance is a property of your organisation and your deployment, not of a code base.

**Do I need a GPU or an account?** No account. The demos need no model at all. A real run needs a model: a local one on a CPU works but is slow (minutes per episode on the author's laptop), or use any OpenAI-compatible endpoint.

**Is it safe to point at my real files?** Treat it as experimental. Writes and sends wait for your signature, but the local shell tool is not a jail: it runs as your user. Start in a copy or a new folder, and keep approver keys on another device.

**How is this different from prompt-level guardrails?** The gate is code outside the model: a model that is talked into something still cannot write, send or run code without a signature, and text from outside permanently raises the bar for that episode. It does not stop a poisoned page from making an *answer* wrong.

**Is it an operating system?** No. "OS" is the brand: the project organises agent work above your existing operating system. Technically it is an agent runtime.

**Why 41 algorithms?** They are modules from the design, all with real logic and tests, but five act directly inside the loop; most are optional stages. See [`research/ALGORITHM_BEHAVIOUR_MAP.md`](research/ALGORITHM_BEHAVIOUR_MAP.md).

**What does "tamper-evident, not tamper-proof" mean here?** Each audit row is hashed to the one before it and signed, so an edited row is found. Someone who controls the machine could still rewrite the whole log, or cut the newest rows, unless an outside witness holds a recent copy of its head. Witnesses exist but are off until you configure them.

**Who writes it?** One person, who directs AI coding assistants rather than writing the code line by line; many commits carry a `Co-Authored-By` trailer. There is no team and no support contract: [SECURITY.md](SECURITY.md) states the response goals.

## What is in this repository

| In | What |
|---|---|
| **The open-source runtime** (Apache 2.0) | The agent runtime (`rct_control_plane/`), the Desk web pages, the Windows installer, 41 algorithm modules (only some run inside the loop), the SDK modules and 5 reference microservices |
| **Optional** | Local or hosted models, other MCP servers through the same gate, web search, chat channels (each closed until you name who may use it), the jury runner |
| **Experimental** | RCT-7 steps 4 to 7, the model-assisted judge and critic, the Law Pack, memory by meaning |
| **Not included** | A separate, proprietary service layer that lives in a private repository and is not part of this release. No hosted service: nothing here runs anywhere except on your machine |

> **Enterprise** (not in this repository) means that separate proprietary layer; this repository does not offer it as a running service. The runtime can use any HTTP service that publishes an OpenAPI document, through the same gate (`python -m rct_control_plane.openapi_mcp_bridge --help`).

Two companion packages: **Delentia Guard** (a policy filter in front of any MCP server, npm `delentia-guard`; not the Desk's mode switch) and the **Delentia MCP connector** (six advisory tools, npm `delentia-mcp`), both in [delentia-mcp](https://github.com/delentia-labs/delentia-mcp).

## The FDIA Equation and RCT-7

**Delentia OS is an experimental, open-source, self-hosted, intent-centric AI agent runtime.** The agent loop, tools, memory, skills, schedules and subagents live inside it, and every episode passes the cycle above. It does not change a language model's weights: it governs what an agent is allowed to do and keeps evidence of what it did. The one-page definition, with the history and what is still to be tested: [`docs/public/CURRENT_PUBLIC_INFORMATION_EN.md`](docs/public/CURRENT_PUBLIC_INFORMATION_EN.md) ([ภาษาไทย](docs/public/CURRENT_PUBLIC_INFORMATION_TH.md)).

- **FDIA Equation, `F = (D^I) × A`.** The idea the slogan comes from. It began as a framework about the future: **F**uture (the outcome that actually happens), **D**ata (reality and experience, good and bad), **I**ntent (the exponent that gives the data direction) and **A**rchitect (the human who designs, decides and answers for the outcome). The equation has no official expanded name. **A is the core:** if the Architect has not allowed an effect, A = 0 and the formula gives F = 0, and the gate refuses, on every code path that applies the gate: this is an invariant of those paths, not a guarantee about every path or about what a model writes. In this runtime, D and I form an admissibility score for an action, used together with the owner's policy and signed approvals; no score can raise A. Inside the gate D is a number between 0 and 1, so a larger I makes F *smaller* for the same D: a clearer, more demanding intent needs better data to pass. [The full explanation](docs/reference/fdia-equation.md).
- **RCT-7, Reverse Component Thinking.** A way of working in seven steps: observe, analyze, deconstruct, reason backward from the wanted result, identify the core intent, reconstruct (show the plan before building), and compare the result with the intent (stop and ask when it does not match). **This is the design. The runtime implements parts of it; steps 4 to 7 do not yet meet the creator's definition.** [The checklist](docs/public/RCT7_IMPLEMENTATION_STATUS.md).

Why the project exists, in the creator's words: [the Delentia Manifesto](docs/public/MANIFESTO.md) (a statement of intent, not a test result).

## Architecture and reference

- [Reference index](docs/reference/index.md): [the Authority Contract](docs/reference/authority-contract.md), [the FDIA Equation](docs/reference/fdia-equation.md), [runtime features](docs/reference/runtime-features.md) (autonomy modes, data residency, API hardening, the owner's policy, MCP, Tool Forge), [SDK modules and components](docs/reference/sdk-and-components.md), [earlier README content](docs/reference/legacy-numbers-and-history.md) (key numbers, the older layer diagram, install variants, the project structure and the timeline, with dated corrections)
- [Whitepaper 3.0](docs/whitepaper/DELENTIA_WHITEPAPER_3.0_EN.md) ([ภาษาไทย](docs/whitepaper/DELENTIA_WHITEPAPER_3.0_TH.md)): the design, the measured evidence and the withdrawn claims
- [Threat model](docs/security/THREAT_MODEL.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md) · [Comparison](docs/COMPARISON.md) · [Release levels](docs/release/RELEASE_LEVELS.md) · [Release readiness checklist](docs/release/RELEASE_READINESS_CHECKLIST.md) · [Public release provenance](docs/release/PUBLIC_RELEASE_PROVENANCE.md)
- [Documentation site](https://delentia-labs.github.io/Delentia-OS/) · [Website](https://delentia.com)

## What comes next

Not promises, the order the author is working in: the comparison with a plain agent that has the same approval step, a handful of outside testers, a seven-day pilot whose log the user checks with one command, a witness the author does not control, code-signing for the Windows installer, keys per caller for Delentia Guard used over a network, and expiry for outside callers' keys. Everything open is in [ROADMAP.md](ROADMAP.md) and [known limitations](docs/KNOWN_LIMITATIONS.md).

## Community and how to help

- **Run the demo and tell us what happened**, especially on **macOS** or Linux, through an [install report](https://github.com/delentia-labs/Delentia-OS/issues/new/choose).
- **Try to break the gate.** The routes we know are not covered are in [`research/GATE_PROPERTIES.md`](research/GATE_PROPERTIES.md); a bypass you can reproduce is the most valuable report. Security findings go to [SECURITY.md](SECURITY.md), not to a public issue.
- **Reproduce or dispute a measurement** with the command in the [results register](research/RESULTS_PUBLIC.md).
- **Correct something we said about your project** in the [comparison](docs/COMPARISON.md).
- Questions and ideas belong in [Discussions](https://github.com/delentia-labs/Delentia-OS/discussions); how to contribute code or translations: [CONTRIBUTING.md](CONTRIBUTING.md).

## About the creator

**Ittirit Saengow (อิทธิฤทธิ์ แซ่โง้ว)**, thinker and creator of Delentia, Klong Toei, Bangkok. The creator's account: the work, including the FDIA Equation and RCT-7, began on **28 June 2025**, on paper and in conversations with ordinary AI chat, with the question "What is the future?" and later a second one: if an AI agent is to work through a way of thinking we design, how can a human keep authority over what it does? **11 August 2025** is a separate personal turning point, not the date the equation was first written. No independent timestamp of the original paper exists, so the dates are the creator's account. The first commit in this repository is from **11 April 2026**. The whitepapers are the history of the design, not evidence that every statement in them has been tested.

[GitHub @ittirit-delentia](https://github.com/ittirit-delentia) · [LinkedIn](https://www.linkedin.com/in/ittirit-saengow/) · [X @ittirit_rct](https://x.com/ittirit_rct) · [Reddit u/WindLate5307](https://www.reddit.com/user/WindLate5307/) · [Bio](https://ittiritsaengow.link) · founder@delentia.com. The timeline of the project is in the [earlier README content](docs/reference/legacy-numbers-and-history.md).

## The Delentia ecosystem

| Repository | Purpose | Status |
|---|---|---|
| [Delentia-OS](https://github.com/delentia-labs/Delentia-OS) | Agent runtime and core SDK, with the GUI (`apps/gui`), the adapter registry (`plugins/adapters`) and public deployment files (`deploy/`) | ✅ Apache 2.0 |
| [delentia-mcp](https://github.com/delentia-labs/delentia-mcp) | MCP server (6 tools on Cloudflare Workers) and Delentia Guard | ✅ Apache 2.0 |
| [Delentia-AI-SLM](https://github.com/delentia-labs/Delentia-AI-SLM) | SLM fine-tuning experiments | 🗄️ Archived |
| [Delentia-Infra-Enterprise](https://github.com/delentia-labs/Delentia-Infra-Enterprise) · [Delentia-Private-OS](https://github.com/delentia-labs/Delentia-Private-OS) | Enterprise infrastructure and platform | 🔒 Proprietary |
| [Delentia-Website](https://github.com/delentia-labs/Delentia-Website) | Marketing and documentation site (Next.js, Vercel) | 🔒 Proprietary |

## License

Apache 2.0, see [LICENSE](LICENSE). Copyright 2026 Ittirit Saengow (อิทธิฤทธิ์ แซ่โง้ว), Delentia Labs. Made in Bangkok, Thailand.
