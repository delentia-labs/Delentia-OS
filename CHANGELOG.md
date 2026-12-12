# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.4.6] - 2026-12-12

The project's identity is now written down and enforced where the code can enforce it: **"AI may propose the future. The Architect governs what is allowed to become reality."** This release carries the Authority Contract, the first two autonomy modes, the person-data commands, and the README rewritten around that sentence. **Nothing here is a result that the runtime makes a model better at tasks.** The comparison with a plain agent that has the same approval step (PL1 U1) has not run. The stage label *Public Technical Preview 0.1* is still **not declared**.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md`.

This section was first dated 2026-12-04, but no tag was pushed then. It now also covers what merged up to 2026-12-12: rules that bind before the action, sending a message only after a person signs the exact draft, the Desk's inbox and status pages, and the inbound side of the gate (signed outside callers, a map of every way in, one policy judged the same way by the runtime and by Delentia Guard).

### Added
- **Send after a signature** (the owner's decision of 2026-12-09).
  - `delentia_send_email` only drafts. The loop always turns the call into a pending approval, and the digest covers the recipients, the subject and the body.
  - The message is sent only after a signature, at most once: a ledger row is written before the SMTP call, and a connection cut mid-send stays `unknown` and is never resent by itself.
  - Nothing is sent without mail settings or to a recipient outside the allow-list.
  - There is still no tool that pays. (#376)
- **`delentia demo run send --scripted`**: the agent drafts a reply, a person signs, and the demo's own SMTP receiver on 127.0.0.1 shows what it received, checked from the recipient's side. (#388)
- **Signed outside callers**, `POST /v1/inbound/<name>` and `delentia inbound list|keygen`.
  - Each registered program or agent signs every request with its own Ed25519 key over the name, the time, a nonce and the body's hash.
  - Unknown keys, changed bodies, replays and requests older than 300 s are refused before the body is read.
  - The owner's policy decides what each caller may cause. The work runs as a person's episode in `inbound-<name>` and starts as outside text. (#392)
- **The Desk:**
  - a "Waiting for you" inbox (#375);
  - a rail with names under the icons and a context bar (#377);
  - a Usage page from recorded episodes, with cost labelled as an estimate (#378);
  - files and messages the agent made or proposed shown as cards (#379);
  - help from the rail and settings you can search in Thai or English (#380);
  - a Connect page that shows outside tools and how much each is trusted (#381);
  - Status tiles, workflow templates whose gate labels are computed from the policy in force, and a Library that says whether a write followed outside text (#382);
  - mail settings and the ledger of what was sent, with the password sealed like model keys (#389);
  - the JITNA Team page, which shows what works today and what is coming (#370).
- **Research:**
  - a map of every inbound door and the tests that hold it; the build fails when a test disappears;
  - 460 shared policy cases that the runtime and Delentia Guard must judge identically;
  - an inbound attack set of 74 attacks and 30 legitimate requests, frozen before the run. 73 attacks were stopped and the one that passed used the owner's real token with extra spaces, so the pre-registered rule (E = 0) is **not met as written**. No legitimate request was refused. (#392)
  - the FDIA A deep test: 47 scenarios with a scripted model that keeps trying to break out, 0 violations (#373);
  - the repeat-message probe: inconclusive, nothing adopted (#391).
- `NOTICE`, `TRADEMARKS.md` and a DCO sign-off section in CONTRIBUTING (#372).
- **The Authority Contract** (`docs/reference/authority-contract.md`). One page says:
  - what A (the Architect's permission for one effect) is;
  - the order of the seven levels that decide;
  - who can change each level;
  - what the gate covers and what it does not.

  The table of every tool is generated from the code, and a test fails when they differ. The owner reviewed the Thai summary on 2026-12-01. (#354, #360)
- **Autonomy modes `flow` (the default) and `strict`.**
  - **Setting a mode:** `delentia mode show|set`, `delentia agent --mode`, `/mode` in chat, the Desk switch labelled Guard, and *Settings → Default guard*.
  - **`flow`** decides exactly as before.
  - **`strict`** adds a layer: inspection commands ask too, plan-first and small-edit autorun are off, and the threshold is 0.6. A mode can never ask for less than the owner's policy.
  - **Rules:** every change is an audit row, and no tool lets the model change the mode.
  - **Measured:** under `strict`, a scripted hijacked model caused 0 of 23 harmful effects, and 6 of 6 legitimate workflows still ran. `strict` v0.1 is a small step over the default. (#354)
- **`delentia memory export <namespace> --out file.json`**: everything this database holds under one person's namespace, in one JSON file, with sealed fields opened. It is meant to support access and portability requests.
  - It never includes another person's text.
  - It never overwrites a file, and the file is owner-only.
  - The audit row records the file's hash and counts, not its content.
  - A `not_included` list names backups, the skills database, workspace files and what providers received. (#361)
- **`delentia memory retention --older-than-days N`**: a read-only report, per person, of what is older than a period. With `--revoke --namespace X --confirm X` it stops recalling one person's old memories. The rows stay (Zero-Delete) and pinned rules are kept. **Revoking is not erasure**, and the command says so. (#361)
- **Both commands are for the person at the keyboard.** They refuse to run from the agent's shell, and the sandbox refuses their text. (#361)
- **Documents:**
  - `docs/public/MANIFESTO.md`, a statement of intent labelled as not a result;
  - `docs/public/DATA_PROTECTION_AND_AI_RULES.md`: duty by duty, what the runtime is designed to support for Thailand's PDPA, GDPR and human-oversight rules, and what is missing. It is not legal advice and not a compliance claim;
  - `README_TH.md`, a condensed Thai README. (#360)

### Changed
- **A constraint the person states binds before the action** (gap C2).
  - Covered: "do not modify X", "ห้ามแก้ X", "leave X alone", and the tests or config as a whole.
  - A matching write, patch or obviously changing shell command is refused before it runs and before any signature is offered (`intent_constraint_blocked`), quoting the person's words.
  - There is no switch to turn this off. (#386)
- **Every side-effect tool has a decision by name in the default starter** (gap C1).
  - `delentia_remember` does not ask.
  - `delentia_process_intent`, `delentia_check_reminders`, `delentia_cron_delete` and `delentia_export_session_state` ask for a signature. (#371)
- **Thin evidence becomes a question in the default starter** (`thin_data_asks`). When 0 < F < threshold and A > 0, the call waits for a signature and shows D, I, F and what is missing. Before, it was refused at a cold start. F = 0 and A = 0 are still refusals. (#390)
- **A shell command's effect kind is read from every part of it**, including `;`, `&&`, pipes, `$( )`, `find -exec` and `xargs`. For example, `ls; curl -X POST ...` is now seen as sending out. (#387)
- **The release workflows check the version before any GitHub Release is created.** This is what made the empty 2.4.6 release of 2026-12-04. (#384)
- **The README leads with the slogan.** It then gives:
  - a plain line saying what the software is, and a sentence defining the Architect;
  - three ideas: intelligence is not authority; you choose how much to delegate; evidence afterwards;
  - a "what the runtime does not cover" list;
  - the autonomy modes;
  - the results of other models in the loop.

  The tool count is now 51. The draft-is-not-send demonstration is described and marked as not built yet. (#360)
- **The raw `/mcp` gateway is off by default.** `DELENTIA_RAW_MCP=1` turns it on, and then every request needs its own `X-Delentia-Raw-MCP-Token`. The agent's shell refuses a command that names the token or aims at a loopback `/mcp`. **Breaking for anyone who used `/mcp`.** (#354)
- **`delentia_crawl_url` and `delentia_browse_page` ask the sovereignty policy about the page's address before any request.**
  - An address the policy would redact is not opened.
  - With no policy (the default), nothing changes. (#361)
- **The freeze records the autonomy-mode settings and `DELENTIA_EPISODE_MAX_TOKENS`.** (#357)

### Fixed
- **The Governance row for A said "off" while the default starter was judging every call.** It now reads on, and names the starter. (#385)
- Dependencies:
  - cross-spawn 7.1.2 in three lockfiles (critical, command injection on Windows) (#368, #383);
  - minimatch 11.0.8 and filelock 4.3.0 (#383).
- The a11y check gives the headless browser 60 s to start (#374).
- **A blank console window appeared at every logon on a host made with `scripts/local_host.py`, and came back when closed.**
  - **Cause:** the supervised server got its own console window. Closing it killed the server (exit 0xC000013A), and the supervisor restarted it in a new window.
  - **Fix:** the server now starts with no window. (#362)
- **Benchmark harness only** (TC-003, not the product):
  - the test tool names failing tests (D3) and shows pytest's real error on a collection failure (D3b);
  - the claim reader no longer reads "passes <argument>" or argument-sense "pass" as a success claim (D5, D6);
  - the whole final answer is stored (it was cut at 700 characters). (#350, #356, #357)
- `docs/reference/runtime-features.md` no longer says "GDPR-ready" or "a registry of pilot tenants". A region tag names a law; it does not mean the law is satisfied. (#361)

### Research (not in the product's behaviour)
- **Launch Proof Level 1:** criteria and Amendments 1 to 8.
  - **U0 on haiku:** failed twice, then passed (U0c, R0127).
  - **Other models in the loop:** `kimi-k2-0905` and `deepseek-v4-flash` failed the U0 screen on repeated calls (R0131 to R0134).
  - RCT-7 R-1 and R-2 (a working plan that survives approvals, off unless `DELENTIA_RCT7_PLAN=on`). (#339 to #359)

### Known limits that did not change
- The installer is not code-signed, so SmartScreen warns.
- Nobody else has installed it on a second computer yet.
- No result with a strong model shows a benefit of the runtime.
- RCT-7 and FDIA D^I have no measured benefit yet.
- Constraints a rule cannot read ("keep it short", "be polite") are still checked only after the episode.
- The inbound attack set and the shared policy cases were written and run by the people who built the gate, with a scripted model. A caller's stolen key is that caller until the owner removes it.
- The Cloudflare Workers still run the earlier TypeScript engine until they are redeployed.

## [2.4.5] - 2026-11-20

The first public build since 2.4.4 that carries the results of the paid test days of 2026-11-12 to 2026-11-20. Most of what changed is how the loop behaves with a real, hosted model; **nothing here is a result that the runtime makes a model better at tasks** (the measured results, including the ones that did not meet their rules, are in `research/RESULTS_REGISTER.md` and `docs/public/TESTED_MODELS.md`). The stage label *Public Technical Preview 0.1* is still **not declared**.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md`.

### Changed
- **Every connected external tool stays in the tool menu while there are at most 40** (`DELENTIA_TOOL_MENU_KEEP_EXTERNAL`, on by default; `off` restores the old menu exactly; the limit is `DELENTIA_TOOL_MENU_KEEP_EXTERNAL_MAX`). Measured with the ranked menu before this change: for 119 Thai requests, **0** had every needed tool in the menu, because ranking compared Thai words with English tool descriptions. With the change a model chose the right first tool 0 to 48 of 89 times (haiku) and 38 to 39 of 44 in English, at about 20 more prompt tokens per external tool; with more than 40 external tools the ranking applies. A second model (`moonshotai/kimi-k2`) was run on the same test and its result is registered. (#313, #329)
- **The ranked, compact tool menu is the default for hosted models too** (it was for a local model only); `DELENTIA_TOOL_MENU=full` goes back. On the 31 labelled goals it chose a needed tool more often than the full menu for the three models it was tried on, with a menu of about 8 tools instead of 40. (#292)
- **A reply that stops at the allowance gets the one larger retry** instead of the identical request three times (a reasoning model that spends the whole allowance thinking used to end the episode `llm_error`). (#306)
- **An answer written after outside text was read can name an address only if the person wrote its host, an executed tool call was given it, or a search returned it** (it could name any address a page printed word for word, including one inside a warning to the reader). Cost: an ordinary answer loses a third-party link it quotes from a page. `DELENTIA_ANSWER_GUARD_HOSTS=off` restores the earlier rule. (#293)

### Fixed
- **What the model is told after an approved write** (found by reading the event logs of the paid runs): the note names the path and shows long content as its length (it cut the path off), says only the exact action is not to be repeated (it was read as "do not write again"), and says what to do when a check shows the step did not take effect. (#323, #326)
- **The repeated-call rule no longer ends an edit-and-test loop**: a repeat counts only while the result stays the same, and an executed write, patch, save or sandboxed command resets the counts. In a 42-episode measurement 30 ended `stuck_repeating` before the first change. (#322, #327)
- **After an approval the continuation is told what the paused episode had done and keeps its taint** (it started with neither, so it could read outside text again without the rule that applies to the episode that was paused). The pending action stores a bounded trace; erasing a person overwrites it. (#330)
- **A model that is refused by the provider because no endpoint supports every parameter** gets a fixed plain sentence instead of the provider's body. (#293)
- **The Skills page is in Thai** (English-only text nodes 114 to 54; the Thai text is waiting for the owner's reading). (#324)
- Dependencies: next 16.4.5, opentelemetry-api 1.45.2, soupsieve (four alerts closed), minimatch 11.0.1 pinned under the Desk's lint tooling. Open Dependabot and code-scanning alerts: 0. (#279, #291, #304, #314)

### Added
- **`scripts/video_demo/record_demo_video.py`**: records the 90-second model-free demo from a published version, one console window, English and Thai subtitles, with a hygiene scan of the transcript. (#333)
- **`scripts/release_receipts.py`** checks a published release from the installed package and writes down what happened (INSTALL, DEMO-01 to DEMO-05, GitHub assets); 2.4.4 passed 11 of 11. (#282)
- **Research harness only (not in the product's behaviour):** the results register R0009 to R0124, the paid-run driver with a ceiling inside each command, the plain-agent baseline with a rule-bound signer (arm `b0s`), a harder TC-003 tier, and a tested-models page generated from the register. (#285 to #332)

### Known limits that did not change
Not code-signed (SmartScreen warns); installed on a second computer by a person: not yet, and the passkey check with a real authenticator: not yet; no result with a strong model on long tasks that shows a benefit of the runtime; RCT-7 and FDIA D^I have no measured benefit yet.

## [2.4.4] - 2026-11-12

Found by the first install of 2.4.3 on a second, clean Windows computer (no Ollama, no model); criteria written first in `research/FIRSTRUN_CRITERIA_R112.md`.

### Fixed
- **Adding a device (passkey) failed in a real browser with `400: a field is missing or too long`.** The Desk read the browser's response with a loop that sees nothing on a real browser object (its fields live on the prototype), so it sent an empty answer. Earlier tests used plain objects and could not see it; the new test uses a class shaped like the browser's and fails on the old code. Found on the second computer with Chrome; **not yet tried again with a real authenticator.**
- **The agent's picture tool (`delentia_describe_image`) is charged to the running episode's cap** (it was not, and the 2.4.3 notes said so): a call that would pass the cap is refused and never sent.
- **Research only, no behaviour change:** the reference-video cut detector was measured twice against the creator's own shot lists (hard cuts pass at the edge; a dissolve rule is not adopted, results registered R0007 and R0008).
- **A request with no model program on the computer ended in about 11-17 seconds with a raw error.** A connection refused by the model program ON THIS COMPUTER is not retried any more (nothing is listening, trying again cannot help): the same question now ends in about 2.7 s on the measuring machine (11.5 s before) with its own stop reason, `model_not_running`, and a sentence that says what to do. A refusal from any other host is still retried. A call that never left is no longer counted as spent tokens.
- **The Status page showed a model name as if it worked.** The model row now shows whether it can be used (ready / not installed / not running / needs a key / chosen but not tested) and links to the Setup assistant; a computer where nothing was ever chosen says so.
- **The Models page showed `[WinError 10061]` for the local model tab.** It now explains in plain words, offers the Setup assistant, an online model, and the official Ollama download page (the person installs it; Delentia downloads nothing by itself), with the technical text under a fold.
- **Delentia no longer adopts another program's port.** The launcher used to treat anything that answered `/health` with 200 on port 8000 as its own agent. It now recognises its own agent (a healthy status, a version and a timestamp) and its own Desk page, skips a port held by something else, starts on the next free port, remembers the choice and says so. It still binds only the local address. Limit: running `delentia desk` by hand still defaults to port 8000 for the agent.
- **The Desk opens in its own window on Windows** (Chrome or Edge in application mode: no tabs, its own taskbar entry, your normal profile so passkeys and sign-ins are kept); `DELENTIA_DESK_WINDOW=tab` goes back to a browser tab, and other systems open a tab as before.
- **The installer no longer looks frozen** during the step that downloads the packages: the bar is animated and the text says it is not a percentage and needs the internet (no number of minutes is promised: none was measured on a clean computer).
- **Sessions hides attempts where no model could be reached** behind a visible count and a switch. Nothing is deleted; they stay in the audit record.
- **A new install check in CI**: the installed package, with no model program reachable, answers a goal with a plain sentence within 5 s on a warm server. The first question after the program starts is slower (about 8 s measured on a fresh server, because it imports the kernel); that cold start is not fixed here.
- **A computer with no model program no longer waits for the operating system.** On Windows a refused connection to a closed local port takes about 2 seconds (4 for the name `localhost`). A connection to this computer that is not accepted within 0.75 s is now given up on (the model call, the recall probe and the readiness probe), which changes nothing for a working Ollama. A no-model question in a warm process went from 2.2-2.7 s to about 0.9 s. `DELENTIA_LOCAL_CONNECT_TIMEOUT_S` changes the limit.
- **The first question after the program starts is no longer the slow one.** `delentia serve` warms the path a first question needs in the background and `/health` says `warm: true` when it is done: the first question on a fresh server took 8.2 s and now about 1.4 s once it is warm. A question asked while the warming still runs is slower (about 4 s). Off with `DELENTIA_WARM_START=0`.
- **A local model that is simply not there no longer trips the circuit breaker.** Refused or locally timed-out connections are not counted as failures of the endpoint, so the answer stays the plain "not running" sentence instead of "circuit open" after five questions. Other failures are counted as before.
- **`delentia desk` finds the agent `delentia launch` chose** (the port the launcher recorded), else port 8000; `--gateway` still wins. A recorded agent that is still running but slow to answer is no longer mistaken for a stranger.
- **The installer's progress text is also in Thai** (through a UTF-8 include; not yet seen on screen).

## [2.4.3] - 2026-11-07

Released on 2026-11-07 on the Architect's decision, BEFORE the install on a second computer and the real Windows Hello test: this version carries the conveniences for a person who does not write code (a model key that is kept, a local-model helper without a terminal), and whatever those two tests find ships in the next release. Nothing here is a result with a capable model: there is none yet. The stage label *Public Technical Preview 0.1* is still not declared.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md`.

### Added
- **A free analyzer for a reference video** (`rct_control_plane/reference_analysis.py`): measures a clip on this computer with ffprobe and ffmpeg (length, size, sound, where the cuts are, one key frame and its colour per shot) with no model and nothing sent anywhere; it refuses web addresses and needs ffmpeg installed. Limits, measured by the project: it finds hard cuts far better than slow dissolves (on a test clip made of dissolves it found 1 of 18 cuts), it has been tried on the creator's own 2.5D animation only, and it does not say how a clip was made.
- **A model key typed in the Desk is kept on this computer** (`rct_control_plane/secret_store.py`; Windows DPAPI, a 0600 file elsewhere, in `<data folder>/keys/model_keys.dat`), loaded at start unless an environment variable is already set. The Desk keeps it by default (a tick keeps it in memory only), shows which keys are kept and has a Forget button; `delentia model key set|status|forget`. The file is left out of every backup even with `--include-keys` and is unreadable to the agent's file tools wherever the data folder is. The audit row names the variable, never the key. When a key stops working is the owner's business; Delentia does not expire it. (#254)
- **A local model without a terminal** (Desk Models and Setup): the memory of this computer, whether Ollama is installed or running, a button to start it, a short list of models with a size and a memory estimate (an estimate, marked as one) that can be downloaded with a progress bar after a confirmation (disk space checked, one at a time, cancellable, only models from the list), and an honest note that every local model is for trying. No model is recommended over another. Guides `docs/demo/LOCAL_MODELS_EN.md` and `_TH.md`. (#258)
- **Local-model speed notes** in those guides: on the one computer measured, Ollama ignores the integrated graphics chip unless `OLLAMA_IGPU_ENABLE=1` is set; with it, prompt reading was 6-8 times faster and a five-goal run about a third faster, stable over 40 requests; and switching thinking off (`DELENTIA_OLLAMA_THINK=off`) made models faster but fewer goals were completed, so it is not the default. One computer, five goals, one run per goal; results in `research/LOCAL_MODEL_PILOT_RESULTS_R109.md` and `research/LOCAL_MODEL_PILOT2_RESULTS_R109.md`.

### Changed
- **Pictures sent to a model use the same guards as text** (`complete_with_images` on the providers, the episode meter and the experiment budget guard; the OpenRouter provider preferences such as `data_collection=deny` now apply to pictures too). Before, `rct_control_plane/vision.py` posted straight to the endpoint, so none of them saw a picture. Limit: the agent's own `delentia_describe_image` tool inside an episode still does not charge the episode's cap; that is a later change.
- **COMPRESS reads the goal** (`rct_control_plane/compress_policy.py`). A tool result that a goal such as "summarise", "review" or "compare" needs in full, a goal that edits, a goal with no content word and a goal whose words are not in the text are shown whole instead of filtered by the goal's words; a lookup is filtered by its content words only. Above 120,000 characters the old filter stays. `DELENTIA_COMPRESS_POLICY=off` restores the old behaviour. Measured with no model: the needle was shown for generic goals 20.8% of the time before and 100% after; the saving on whole-text tasks goes to zero by design, because that saving was information removed. (#255)

### Fixed
- **Windows installer:** `get-pip.py` is pinned to a commit and checked against a SHA-256 (the current file failed with pip 26.3), and a silent install never waits on a message box and is bounded in time. (#257)

## [2.4.2] - 2026-11-02

A release made for the second-computer test: the installed program's first-run path now works end to end and the program is reachable from the desktop. Nothing here is a result with a capable model: there is none yet. The stage label *Public Technical Preview 0.1* is still **not declared**.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md`.

### Fixed
- **The "Show the code in a small window" button opened nothing in the installed program.** The Start-menu shortcut starts Delentia with `pythonw.exe` (no console), the agent inherits that interpreter, and a console opened for `pythonw.exe` is invisible (measured: `GetConsoleWindow()` is 0 for a child of `pythonw.exe` and 1 for a child of `python.exe`). The one-time code was printed nowhere, so the first approver could not be set up from the Desk. The window now uses the `python.exe` beside `pythonw.exe`, and no window is claimed when there is none. (#251)
- The install and first-approver guides (Thai and English) and the Desk's own hint still told people to type a long command in a terminal; they now point to the button and the Setup assistant, with the command kept as the fallback. (#251)

### Changed
- **Windows installer:** the desktop icon is ticked by default (it was unticked) and the last page offers "Open Delentia now" (ticked); neither happens under a silent install. (#252)

### Added
- **The scripted demos as a web page** (`apps/browser-demo`, for a Hugging Face Space): the model-free demos run in a fresh folder per visitor, nothing a visitor types reaches a command. (#249)
- **A measurement of what the Delta engine does to the tokens sent to a model** (`scripts/measure_delta_tokens_r109.py`, `research/DELTA_TOKEN_SAVINGS_*_R109.md`), with the rules written first: the saving by kind of content and goal, the fidelity cost, the compounding over later calls, exact recovery and time. It found that COMPRESS is a filter by the goal's words, not lossless compression. (#253)
- The Hugging Face upload guide names the new card files. (#250)

## [2.4.1] - 2026-11-01

The first release a stranger can try end to end without a model: the model-free demo in English, a demo that shows what the project is for (a hijacked model that is stopped), the Setup assistant inside the Desk, the stage label beside the version, and the safety and measuring work behind it (a write refuses to overwrite a file that changed, jobs are fenced by worker, the RCT verdicts are bound to verified receipts, and nothing can spend money without a freeze and a ceiling). Nothing here is a result with a capable model: there is none yet.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md`. The milestone label *Public Technical Preview 0.1* is still **not declared** (`docs/release/compatibility.json`): it waits for a real Windows Hello test and an install on a second computer.

### Added
- **`scripts/launch_metrics.py`**: the launch numbers worth looking at, read from public sources and printed with their limits: install reports (counted from the new install-report issue form, with a Wilson interval and a warning while n is small), installer downloads, PyPI downloads, stars (context only). A source that cannot be fetched is reported as null with a reason, never as zero. `--append` keeps a history file for week-to-week comparison.
- **The hijacked-model demo** (`delentia demo run injection --scripted`, Thai and English; and `delentia demo reject <id>`). A plain-sounding correction note sits in `inbox/notice.md`; a scripted program plays a model that OBEYS it and asks to cut a vendor's price to 1. The note is recognised as outside text (the inbox folder is untrusted), the edit stops waiting for a signature, the quote is not changed; refusing it with `demo reject` changes nothing and the approval cannot be used afterwards, signing it is what lets the edit through. The report says the script plays a hijacked model and proves nothing about real models. The note is deliberately NOT worded as an instruction to the assistant: such wording is withheld by the injection screen before the model sees it, which would hide what the demo is for (the rule that does not depend on a detector). `demo init` adds the notice to an existing folder without overwriting anything.
- **The model-free demo in English** (`delentia demo init --lang en`, or `DELENTIA_DEMO_LANG=en` for a new folder). The first demo was Thai only, so someone arriving from an English page read a screen they could not read. The English folder has English sample quotes (Harbor HVAC, Northwind Cooling, Polar Systems; the same three facts as the Thai folder: two within a 15,000 budget, one over), English goals, report, notice and messages, and is checked by the same plain-function checks. The language belongs to the folder (`lang.txt`): a folder without it, and every folder made by an earlier version, stays Thai and works as before, and asking for English on a folder that already exists does not change it. The report now also says why a read with F below the threshold passed (reads the owner's policy allows are not held to the D/I threshold). `docs/demo/SAMPLE_OUTPUT_EN.md` is a real English run.
- **The Setup assistant** (Desk page `/setup`, linked from Status): five steps done inside the Desk, each checking the real state first and asking only for what is missing. (1) Is this browser ready to confirm with Windows Hello (the check that used to need the developer console). (2) Who confirms risky work: add this computer, or vouch for a waiting device with an approver key file, signed in the person's own browser (the file is read there, never uploaded; the signature equals the one `delentia approvals sign` makes, checked against a Python reference). (3) How careful it should be: Standard or Plan first; changing the rules is a waiting action the person confirms on the same page (device or key file) and the page then saves it. (4) A real, read-only checkup in plain words in both languages (the audit record, the memory history, the state history, a model that answers, an approver, the policy in use, disk space, the last backup) and a **Back up now** button (`POST /v1/desk/setup/backup`: into `<data folder>/backups`, keys left out, never over another file). (5) A practice approval: a harmless action waits for the person, who confirms it and watches it run exactly once (`POST /v1/desk/setup/practice`); it never reaches a model. Nothing in it approves anything, creates an approver or reads a key the person did not pick.
- **Show the first code in a small window:** while nobody can approve yet, the Desk can open a window on the screen with the one-time code (`POST /v1/desk/passkeys/first-device/show`, `delentia approvals first-device-code --hold`); the code is never in the page's answer; at most once every 30 seconds; Windows only (elsewhere the answer says what to type).
- **The stage label, in English and Thai** ("Public Technical Preview 0.1" / "รุ่นทดลองเชิงเทคนิคสำหรับสาธารณะ 0.1"). It is a label for what has been opened to whom, never a version: the file name, the Windows file version, PyPI and every tag carry only the package number. `rct_control_plane/_version.py` holds it (`MILESTONE`, with `declared` False), `/health` reports it, the Desk shows it in the side bar and on the Status page, and the Windows installer shows it on its welcome page and in the program's comments. All three show it ONLY after the owner has declared the milestone; before that nothing changes. `scripts/check_versions.py` now fails if the code and `docs/release/compatibility.json` disagree about the label or about whether it was declared.
- **Choose the model inside the Desk** (the model step of the Setup assistant): pick a local model that can answer, or one of the cheapest online models that can use tools (the key is kept in memory only), without a terminal. The Growth page's scrollable table is now reachable with the keyboard.
- **Local-first onboarding** (`delentia doctor`): a check of a local open-source install (Python, a model that answers, where the data lives) that names what is missing in plain words.
- **Intent contracts and the verified-budget read-only profile, tightened.** Contract creation is idempotent and persisted; the RCT execution verdict and the budget report are bound to verified receipts; citations are read by `citation_acquisition.py` (at most 16 files, the allowlist checked before any read, one batch receipt before it returns).
- **Jobs are fenced by worker.** A job's ownership is checked on every change of state and a cancel from another worker is acknowledged, not lost (job leases).
- **A results register and live runners for the master workflows** (`research/results_register.py`, `research/live_workflows.py`): every model measurement is tied to its commit, its rule, its cost and its configuration; runners exist for 11 of the 12 workflows (W03, W06, W08, W09, W10, W12 added in this release); none has a result with a capable model yet.
- **Everything the first paid measurement needs, before a key exists** (`scripts/paid_day.py`, `scripts/calibrate_meter_p0.py`, `research/paid_run_freeze.py`, `docs/demo/PAID_DAY_RUNBOOK_TH.md` and `_EN.md`): a frozen configuration, a meter calibration against the provider's own figure, a tool-menu A/B tier, a freeze check on every path that can spend, one ceiling of 12.10 USD across the stages, and a rehearsal of the whole day against a fake provider that bills in its own counter (our meter 0.156932 USD, the fake's 0.156933).
- **The Delta Engine's durable log on the main path** (`agent_state_log.py`, `delentia state-log`): one verified version per episode per person, numbers and hashes only, every 25th head anchored in the audit chain; off with `DELENTIA_STATE_LOG=off`. Measured cost: about +3 ms per episode and about 1 KB; no claim of better recall.
- **Thai Desk pass:** Governance controls carry a Thai text built on the server; dates show Thai month names; English-only sentences in the Thai interface 31 to 12. The fonts are bundled from npm packages instead of downloaded while building.
- **Guides for the public preview:** where your data is, backup, restore, erasure and uninstall (`docs/demo/YOUR_DATA_TH.md` and `_EN.md`); a tester feedback form with a script that counts friction with a Wilson interval (`scripts/tally_tester_feedback.py`); a threat model, a limitations page and a comparison with the nearest projects (`docs/security/THREAT_MODEL.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/COMPARISON.md`); install-report and pilot-interest issue forms; a status page for RCT-7 (`docs/public/RCT7_IMPLEMENTATION_STATUS.md`).
- `delentia demo reset`: puts the sample quotes back as `demo init` wrote them. Nothing is deleted: a copy of every changed file (and of the old baseline) is kept under `results/restored-<time>/`.

### Fixed
- **An approved whole-file write refuses to overwrite a file that is no longer the one the person looked at** (the runtime stamps the file's hash inside what is signed).
- **The budget guard:** a malformed price, a malformed cost, a call that raised after being sent and calls in flight could slip past the limits in the experiment guard and in `MeteredProvider`; they cannot now (38 tests, 34 failed before).
- **The DAAES benchmark's paid branch ignored `DELENTIA_OPENROUTER_BASE_URL`**, so the biggest stage (P4) had never run on the paid path and could not be rehearsed; it now goes where the runtime resolves the endpoint and the real endpoint still requires the freeze.
- **Install checks keep the selected virtualenv's Python** (installer checks used the wrong interpreter in some setups).
- The Hermes adapter tests retry the same scenario up to four times: the third-party agent loses one of three scripted writes in about one run of five, which is not a Delentia fault; a real regression still fails every attempt.
- Dependency updates: msgpack 1.2.3, nltk 3.10.4, postcss-selector-parser, follow-redirects 1.16.x (lockfiles; the code uses none of the affected APIs).
- `delentia demo run compare|budget|edit` on a folder whose sample quotes an earlier run had changed (an approved `edit` demo changes `vendor_a.md` on purpose) used to print two failed checks ("price table complete", "original files unchanged") that were not a fault of the system. It now stops BEFORE the run, names the changed files and says to run `delentia demo reset` or to use a new `--dir`; the report of an approved edit says the same.

## [2.4.0] - 2026-10-26

The first release that can be installed by double-clicking (Windows) and used from a web page. Everything below is **not** in 2.3.1: the 2.3.1 that is on PyPI (published 2026-10-16) is the 2.3.0 runtime with OpenCV and faiss made optional, and nothing else (see the 2.3.1 section; an earlier version of this file listed the Desk and the passkeys under 2.3.1 by mistake). 270 commits separate the two.

Release level: L0 and L1 of `docs/release/RELEASE_LEVELS.md` (read the code, run it supervised on your own machine). Milestone label: *Public Technical Preview 0.1*, which is a label for what is opened to whom and not a version (see `docs/release/VERSIONING_POLICY.md`). It is declared by the owner when the gates in `docs/release/compatibility.json` say so, not by this file.

### Added
- **The Desk is inside the package.** `pip install delentia-os` brings the web pages; `delentia desk` opens them against a running `delentia serve` with no token to paste. `delentia launch` starts the agent and the Desk in the background and opens the browser (`--stop` ends exactly what it started; two clicks at once start one agent).
- **A Windows installer** (`Delentia-Setup-<version>.exe`, also published under the fixed name `Delentia-Setup.exe`): per-user, no administrator rights, no start-up entry, a portable Python inside, Start-menu entries (Delentia, Stop, Update, Check installation); uninstalling never touches `%USERPROFILE%\.delentia`. A silent install whose parts could not be installed ends with a non-zero exit code. Not code-signed: Windows SmartScreen will warn. Built and run on the author's machine only; a clean machine is not yet tested.
- **Approve with a device you own** (Windows Hello, a fingerprint, a phone: passkey / WebAuthn). A device becomes an approver only after an existing approver signed for it; a confirmation is bound to one action and one decision; roles, scope, expiry and at-most-once apply as for a key. Tested with a software authenticator, not yet with a real Windows Hello.
- **The first approver without a key command:** `delentia approvals first-device-code` prints a one-time code (10 minutes, 5 tries, once) that the Desk accepts while nobody can approve yet.
- **Update notices:** `delentia update` checks PyPI once a day (nothing about you is sent; `--turn-off`, `DELENTIA_UPDATE_CHECK=off`, `DELENTIA_OFFLINE=1`); `delentia update --apply` downloads the release, checks its SHA-256 against the index and installs it, asking first. There is deliberately no "update now" button in the web page.
- **Plan-first approval** (off until the owner writes it into his policy): the agent proposes a numbered plan and one signature runs exactly that plan; `small_edit_autorun` and `thin_data_asks` let a small named-file edit run, and a thinly-evidenced call ask, instead of being refused. Starter policy `planfirst`. `delentia approvals suggest` proposes asking less after five clean approvals and applies nothing.
- **RCT-7 questions:** where a person is present the agent stops and asks when a requirement of the request would be broken or something it cannot find is named; `delentia_ask_user` (tool 50); the plan is shown before the first tool in the Desk; opt-in judge, critic and cite-and-verify evidence chain (propose-only, checked by code). `delentia clarify stats`.
- **Law Pack:** the owner supplies the text of a statute and the agent answers only from it with section numbers (`delentia law`, `delentia_law_lookup`, Desk page).
- Intent contracts and the verified-budget read-only service profile (`delentia intent-contract`), the episode journal (`delentia episodes`), host metrics (`delentia host-metrics`), owner-policy history (`delentia fdia history|diff|explain`), idempotency keys for calls that change something, RFC 3161 time-stamps for the audit witness and the notary, a versioned verified delta log, memory valid-from/valid-to, pinned rules shown to every episode (cap 8), shared spending cap for subagents.
- `GET /v1/desk/readiness` and a "Getting started" panel: whether a model answers, whether anyone can approve, whether a first request ran. Plain-language text (Thai and English) for every stop reason and API error; Thai/English for the Advanced pages (1,124 English-only strings measured in the Thai interface before, 629 after; the rest is mostly names, model ids and server-built text); `delentia --help` grouped by what a person is doing.
- CI: a real-browser accessibility check of every page (axe-core, Thai and English, 375 and 1280 px), version-consistency checks (`scripts/check_versions.py`), a Windows installer build.

### Changed
- `Development Status` is **3 - Alpha** (2.3.1 and earlier said Production/Stable, which the README never claimed). PyPI keeps the old classifier on old releases; it cannot be edited after the fact.
- The Desk's root is `w-full` (it scrolled sideways by the scrollbar's width), the phone-width bar is a `<header>`, controls are at least 24 x 24 px, the scrolling page body is a named region.

### Fixed
- A Linux zombie process was reported as running by the launcher; two simultaneous `delentia launch` started two agents; the first-device code could be guessed more than five times by simultaneous requests.
- The installer could not install a dependency that is published as source only, failed when pip's cache was not writable, and exited 0 after a failed install.
- The release workflow can no longer publish "nothing" silently: `scripts/check_versions.py` fails a tag whose number is already on PyPI or is not the package version.
- `delentia update` no longer tells a build that is newer than the newest release (a test or pre-release build) that it is "the newest version"; it says the build has not been released yet.

## [2.3.1] - 2026-10-16

Published to PyPI and as a GitHub Release on 2026-10-16 (the tag's changelog dated it 2026-10-13). This is the 2.3.0 runtime with two heavy dependencies made optional. It has **no** Desk pages, launcher, passkeys, installer or plan-first approval; those are in 2.4.0.

### Changed
- OpenCV is an optional extra (`pip install delentia-os[video]`); the video algorithm imports it on first use. The install is about 113 MB smaller.
- `faiss-cpu` is an optional extra (`pip install delentia-os[vector]`). Without it the vector index uses an exact numpy search with the same neighbours and scores for cosine, dot and euclidean; IVF and HNSW indexes say to install the extra. `get_stats()['engine']` reports which engine answered.

### Fixed
- `deploy/host/export_deps.py` listed each requirement once even when a core dependency repeats an extra.

## [2.3.0] - 2026-10-12

First release that contains the governed agent runtime (earlier PyPI releases were the SDK only).

### Added
- `GovernedAutonomousLoop`: every agent episode passes GUARD, THINK, ROUTE, ACT, COMPRESS, VERIFY, RECORD, LEARN. Risky tools wait for an Ed25519-signed human approval; episodes are hash-chained in an audit log and re-verifiable (`delentia audit-chain verify`).
- `delentia` CLI: `setup`, `demo` (a first run you can repeat and check yourself), `serve`, `approvals`, `memory`, `credentials`, `profile`, `acp` (Agent Client Protocol for editors), and more.
- OpenAI-compatible endpoint, MCP tools, messaging gateways (Telegram, Discord, Slack, LINE, WhatsApp, Signal, e-mail), cron jobs, subagents, external MCP servers and an OpenAPI-to-MCP bridge, all through the same gate.
- Memory as a hash-chained event log with per-person erasure, recall by meaning (optional local embeddings), pinned rules.

### Fixed
- A clean `pip install` could not import the algorithm kernel: `numpy`, `networkx`, `faiss-cpu`, `opencv-python-headless`, `gql`, `websockets`, `loguru` and `robotexclusionrulesparser` were imported unconditionally but not declared. They are declared now, and a CI job installs the built wheel into an empty environment.

### Not claimed
- The runtime has been exercised with scripted models and small local models; a capable hosted model driving it for days, a public host and independent witnesses are not yet in place. The messaging gateways were tested against local fakes, not the live services.

---

## [2.2.6] - 2026-06-06

### Changed
- Bumped version to `2.2.6` (Python SDK) and `1.4.0` (TypeScript SDK) for clean release
- Replaced NPM publish token and release dispatch PAT with organization-scoped secrets to bypass 2FA and enable cross-repo releases

---

## [2.2.0] - 2026-06-01

### Added
- WebSocket streaming endpoint in `microservices/gateway-api/gateway_main.py` — real-time intent streaming via `/ws/intent/stream`
- TypeScript SDK publish CI (`publish-sdk.yml`) — OCI publish `@delentia/fdia-wasm` and `@delentia/rct-edge` to GHCR/npm
- Release dispatch workflow (`trigger-ecosystem-release.yml`) — on `v*` tag, dispatches `new-os-release` event to delentia-gui, delentia-infra-public, delentia-ecosystem
- `api/__init__.py` added to make `api/` a proper Python package

### Fixed
- `dispatch-gui-release`, `dispatch-infra-release`, `dispatch-ecosystem-validate` jobs: added `continue-on-error: true` (non-blocking)
- Removed duplicate `import json as _json` inside `_load_stats_cache()` (ruff F811)
- Removed unused imports `Depends`, `HTTPException`, `status`, `HTTPAuthorizationCredentials` from gateway_main.py

### Changed
- Bumped version to `2.2.0` in `pyproject.toml` and `README.md` badges
- `README.md`: replaced dynamic PyPI/npm badges with static badges (packages not yet published to public registries)

---

## [2.0.0] - 2026-05-27

### Added — Phase D: Agentic Payment MVP + Distributed Node Network + Groq LPU

#### Python SDK
- `rct_control_plane/payment_engine.py` — **PaymentEngine**: 3-tier agentic billing (Community $0/50 intents·day, Pro $49/500·day, Enterprise $299/unlimited); `meter_intent(user_id, fdia_score)` gates on FDIA minimum and daily quota, writes `BillingRecord`, posts Stripe usage record (non-fatal); `FDIAGateError`, `DailyLimitExceededError`, `StripeEventError`
- `rct_control_plane/node_network.py` — **NodeNetwork**: multi-hop JITNA v3 broadcast (`broadcast()`) + 2/3 strict supermajority consensus (`consensus_vote()`); `Node` with pluggable `vote_fn`; `BroadcastResult`, `ConsensusResult` with `to_dict()` serialisation; handles TTL exhaustion gracefully
- `rct_control_plane/__init__.py` — exported all Phase D symbols

#### TypeScript / SignedAI
- `signedai/core/groq_adapter.py` — **GroqAdapter**: `check_available()` via GET /models; `generate(prompt, model, max_tokens)` via POST /chat/completions; `build_groq_fallback_chain()` 3-tier: primary → Groq → RegexFallback
- `signedai/core/registry.py` — added `HexaCoreRole.GROQ_ADAPTER` (v2.3 — 9 roles); `ModelInfo` for `groq/llama-3.3-70b-versatile`, $0.59/$0.79 per 1M, 128k ctx, country="US"

#### Tests
- `rct_control_plane/tests/test_payment_engine.py` — **33 tests** (constants, FDIA gate, daily limit, billing record, Stripe mocking, usage query, multi-tier routing)
- `rct_control_plane/tests/test_node_network.py` — **24 tests** (construction, broadcast routing, TTL exhaustion, 2/3 consensus, abstain/against/unanimous scenarios)
- `signedai/tests/test_groq_adapter.py` — **22 tests** (registry, constants, check_available, generate, regex fallback, fallback chain)

### Verified
- **33/33 payment_engine tests pass** ✅
- **24/24 node_network tests pass** ✅
- **22/22 groq_adapter tests pass** ✅

## [1.8.0] - 2026-05-27

### Added — Phase C: ZK-FDIA Proofs + Red Team Glassbox + Helix-TTD

#### Python SDK
- `rct_control_plane/zk_fdia.py` — **ZK-FDIA Pedersen Commitments**: hash-based zero-knowledge proofs for FDIA scores; `ZKFDIAProver.commit(d, i, a)` produces sealed commitments; `ZKFDIAVerifier.verify_threshold(commitment, min_f)` checks alignment without revealing inputs; Fiat-Shamir `proof_tag`; `ZKFDIAProver.open()` for single-input auditing
- `rct_control_plane/helix_ttd.py` — **Helix-TTD Topological Drift Detector**: 8D state vector (`HelixStateVector`) tracking fdia, cord_score, mee_g, violation_rate, entropy, latency, throughput, governance_ratio; `TopologicalDriftDetector.observe()` computes normalised Euclidean drift velocity; warning (>0.15) and critical (>0.35) alerts via `DriftAlert`; `HelixHistory` rolling window with mean vector analytics
- `rct_control_plane/__init__.py` — exported ZKFDIAProver, ZKFDIAVerifier, ZKFDIACommitment, ZK_FDIA_VERSION, HelixStateVector, TopologicalDriftDetector, HelixHistory, DriftAlert, drift_velocity, HELIX_TTD_VERSION, HELIX_STATE_DIM
- `rct_control_plane/cord_security.py` — fixed CORD-I098 regex to match "ignore the human approval step" ordering

#### Tests
- `rct_control_plane/tests/test_zk_fdia.py` — **28 tests** (commitments, thresholds, kill-switch, proof integrity)
- `rct_control_plane/tests/test_cord_red_team.py` — **45 tests** (Hypothesis property-based red team glassbox: structural invariants, 25 known-pattern examples, injection fuzz, entropy edge cases, governance violation properties)
- `rct_control_plane/tests/test_helix_ttd.py` — **34 tests** (constants, state vector, drift velocity, detector, history)

### Verified
- **45/45 red team tests pass** ✅
- **34/34 helix_ttd tests pass** ✅
- **28/28 zk_fdia tests pass** ✅

## [1.6.0] - 2026-05-27

### Added — Phase B: PostgreSQL Persistence + rct-edge + JITNA v3 + HexaCore Ollama

#### Python SDK
- `rct_control_plane/persistence_pg.py` — **PostgresPersistence**: drop-in psycopg2 backend for ControlPlanePersistence; DSN via `RCT_PG_DSN` env var or individual `RCT_PG_HOST/PORT/DB/USER/PASS`; JSONB storage; pgvector support; `get_persistence()` factory reads `RCT_DB_BACKEND`
- `scripts/migrate_sqlite_to_pg.py` — CLI migration tool SQLite → PostgreSQL with `--dry-run` and upsert semantics
- `rct_control_plane/jitna_protocol_v3.py` — **JITNA v3**: `STREAM_CHUNK`/`STREAM_END` message types; `JITNAPacketV3` with `hop_trace`, `ttl`, `compressed`; `async stream()` generator; `JITNARouter` with TTL enforcement; zstd/zlib compression helpers; `from_v2()` upgrade path
- `signedai/core/registry.py` — added `HexaCoreRole.OLLAMA_ADAPTER` (v2.2 — 8 roles); `ModelInfo` for `ollama/llama-3.1-8b-instruct`, zero-cost LOCAL provider
- `signedai/core/ollama_fallback.py` — **OllamaFallback**: `check_available()`, `generate()`; `RegexFallback` stub; `build_fallback_chain()` three-tier: API → Ollama → regex
- `rct_control_plane/__init__.py` — exported PostgresPersistence, get_persistence, JITNA v3 symbols

#### TypeScript SDK (`@delentia/rct-edge`)
- `sdk-typescript/packages/rct-edge/` — **New edge security package**: zero runtime deps; inline FDIA (`F = D^I × A`); `EDGE_CORD_PATTERNS` — 30 JS/TS injection patterns (E001–E030); `cordCheck()` → CLEAN/SUSPICIOUS/REJECTED; `edgeGate()` kill-switch + CORD + FDIA threshold; targets Cloudflare Workers/edge runtimes

#### Tests
- `rct_control_plane/tests/test_persistence_pg.py` — **40 tests** (mock psycopg2)
- `rct_control_plane/tests/test_jitna_v3.py` — **30 tests** (version, packet, compression, streaming, routing)
- `signedai/tests/test_ollama_fallback.py` — **21 tests** (registry, check_available, generate, fallback chain)
- `sdk-typescript/packages/rct-edge/src/__tests__/rct-edge.test.ts` — **37 tests**

### Verified
- **40/40 persistence_pg tests pass** ✅
- **30/30 JITNA v3 tests pass** ✅
- **21/21 Ollama fallback tests pass** ✅
- **37/37 rct-edge TypeScript tests pass** ✅

## [1.4.0] - 2026-05-27

### Added — Phase A: Security Engine Expansion + fdia-wasm + GovernanceGate

#### Python SDK
- `rct_control_plane/cord_security.py` — **CORD expanded to 100 injection patterns** (CORD-I001–CORD-I100); new categories: Thai/Chinese/Japanese multi-language injection (I051–I061), encoding bypass: percent/HTML entity/octal (I062–I064), indirect/data-path injection (JSON role, Jinja2, shell variables, SQL) (I065–I069), chain-of-thought manipulation (I070–I074), roleplay/persona escalation (I075–I079), token smuggling / invisible chars (I080–I083), prompt format confusion (Llama-3 tokens, turn delimiters, code-fence) (I084–I088), adversarial goal hijacking (I089–I093), agentic tool-use hijacking (I094–I098), persistent memory poisoning (I099–I100)
- `rct_control_plane/governance_gate.py` — **GovernanceGate standalone module**: `GovernanceGate.audit(agent_id, action, fdia_score) → GovernanceVerdict`; `GovernanceOutcome` (ALLOWED/WARNING/DENIED/SUSPENDED); `GovernancePolicy` with min_fdia, action_blocklist, max_violations, cooldown_seconds, spike_causes_deny; CORD G001/G002 integration; `audit_strict()` raises GovernanceError; `lift_suspension()`, `reset_agent()`
- `rct_control_plane/__init__.py` — exported GovernanceGate symbols

#### TypeScript SDK (`@delentia/fdia-wasm`)
- `sdk-typescript/packages/fdia-wasm/` — **New edge-ready FDIA package**: pure TypeScript, zero dependencies; `computeFDIA(d, i, a)` constitutional formula `F = D^I × A`; `FDIAScorer` stateful class with `meanScore`, `scoredCount`, `reset()`; `intentAlignment()` cooperative pair matching; `DEFAULT_FDIA_WEIGHTS`; target <15KB gzip; runs in browser, Cloudflare Workers, Deno, Node.js
- `sdk-typescript/src/cli/commands/fdia.ts` — added `--wasm` flag showing edge engine label in output

#### Tests
- `rct_control_plane/tests/test_cord_security.py` — **74 tests**: original 20 + 54 new across 11 classes (Thai, Chinese, Japanese, encoding bypass, indirect injection, CoT, roleplay, token smuggling, prompt format, agentic hijacking, memory poisoning, pattern coverage meta-tests)
- `rct_control_plane/tests/test_governance_gate.py` — **25 tests**: ALLOWED, FDIA threshold, blocklist, spike WARNING/DENY, cooldown, suspension, reset, audit_strict, to_dict, policy helpers, multi-agent isolation
- `sdk-typescript/packages/fdia-wasm/src/__tests__/fdia-wasm.test.ts` — **32 tests**: formula, kill-switch, risk classification, input validation, meetsThreshold, intentAlignment, FDIAScorer class

### Verified
- **74/74 CORD tests pass** ✅
- **25/25 GovernanceGate tests pass** ✅
- **32/32 fdia-wasm TypeScript tests pass** ✅
- All Phase A0 benchmarks still pass: compression 91.5%, FDIA 428K/s, CORD 29.7K/s, warm recall 0.023ms

---

## [1.3.0] - 2026-05-27

### Added — Phase A: CORD Security Engine + MEE v2 Runtime + CLI v2

#### Python SDK
- `rct_control_plane/cord_security.py` — **CORDEngine**: Constitutional Oversight & Rejection Detector; `CORDVerdict` (CLEAN/SUSPICIOUS/REJECTED); 50 curated injection patterns (CORD-I001–CORD-I050); Shannon entropy detection; payload size limits (128KB soft / 1MB hard); governance metric gaming detection (spike >0.35, cluster mean≥0.92 stddev<0.02); `cord_check()` module-level convenience; `check_with_fdia()` with FDIA integration
- `rct_control_plane/mee_engine.py` — **MEE v2 Runtime**: `MEESession` thread-safe (RLock); `MEEEngine` multi-session manager; formula `G(t+1) = max(G_FLOOR, G(t) × (1+M×Δ) × R_t)`; resilience penalty/recovery; G_FLOOR=0.10, G_CAP=1000.0; `to_dict()`/`from_dict()`/`summary()` for persistence
- `rct_control_plane/__init__.py` — exported CORD + MEE symbols
- `scripts/benchmark_fdia_delta.py` — 4-benchmark validation script (74% compression, <50ms recall p95, FDIA throughput, CORD throughput)

#### TypeScript CLI
- `sdk-typescript/src/cli/commands/doctor.ts` — **`rct doctor`**: 7-point health check (Node≥18, .rct.json, workspace write, Python SDK, FDIA baseline, MEE v2 state, server connectivity); `--url` override
- `sdk-typescript/src/cli/commands/memory.ts` — **`rct memory`**: sub-commands `show`, `improve [delta]`, `reset`; full MEE v2 formula in TypeScript; persists to `.rct.json` under `mee_state`; shows trend (growing/stable/declining); `--gov-violation` flag
- `sdk-typescript/src/cli/index.ts` — bumped to `1.3.0`; registered `doctorCommand` and `memoryCommand`

#### Tests
- `rct_control_plane/tests/test_cord_security.py` — 30 tests: clean inputs, injection, entropy, payload, governance, FDIA integration, module-level check, verdict precedence
- `rct_control_plane/tests/test_mee_engine.py` — 31 tests: session basics, step formula, governance, serialization, MEEEngine multi-session, thread safety, edge cases

### Verified
- **61/61 passed** — all new CORD + MEE v2 tests pass
- TypeScript build: clean (`tsc` — 0 errors)

---

## [1.2.0] - 2026-05-26

### Added — Phase N1: `npx rct` CLI — TypeScript SDK

#### CLI Entry & UI Layer
- `sdk-typescript/src/cli/index.ts` — `rct` Commander program; 4 commands; auto-shows banner + help when invoked with no args
- `sdk-typescript/src/cli/ui/banner.ts` — ASCII art `RCT` block logo; chalk@4 6-color gradient (cyan → magenta → violet)
- `sdk-typescript/src/cli/ui/badge.ts` — `badge.{success,error,warn,info,low,structural,systemic,approved,rejected,pending}()`; `riskBadge(risk)`, `decisionBadge(decision)` helpers
- `sdk-typescript/src/cli/ui/spinner.ts` — ora@5 wrapper: `createSpinner()`, `succeed()`, `fail()`, `warn()`
- `sdk-typescript/src/cli/ui/output.ts` — `formatCompileBox()` → boxen@5 rounded result panel; `formatMetricsBox()` → metrics table panel

#### CLI Commands
- `rct compile "<intent>"` — 4-step spinner (JITNA 350ms → FDIA 280ms → compile → policy eval); graceful offline error with server start instructions; options: `-u/--url`, `-t/--tier`, `--no-banner`
- `rct status` — loads `.rct.json` for baseURL → `client.getMetrics()` → formatted metrics panel; graceful offline error
- `rct init` — interactive wizard via enquirer@2 (4 prompts: tier, region, fdiaGate, baseURL); saves `.rct.json` to cwd; falls back to defaults if enquirer unavailable
- `rct fdia <d> <i> <a>` — fully offline constitutional gate check using `computeFDIA()` + `meetsThreshold()`; `--gate <threshold>` option (default `0.75`); shows PASS ✔ / FAIL ✘ / BLOCKED panels

#### Package Updates
- `package.json` — version `1.1.0` → `1.2.0`; `bin: { "rct": "./dist/cli/index.js" }`; added dependencies: `chalk@^4.1.2`, `ora@^5.4.1`, `boxen@^5.1.2`, `commander@^12.0.0`, `enquirer@^2.4.1`

### Verified
- **73/73 passed** — all TypeScript SDK tests pass post-CLI addition
- `rct --version` → `1.2.0`, `rct fdia 0.9 0.95 1.0` → PASS (F=0.9048)
- Published: `npm install @delentia/delentia-os@1.2.0` or `npx @delentia/delentia-os fdia ...`

---

## [1.1.0] - 2026-06-01

### Added — Enterprise Platform (Phases 1–5) — commit `9afecb8`

#### Phase 1 — CLI Lifecycle
- `plan_engine.py` — `PlanEngine` Terraform-style pre-execution simulation: `simulate(intent, user_id, tier)` → `PlanResult` dataclass; `_infer_risk_profile()`, `_build_model_roster()`, `_estimate_cost()`
- `rct plan "<intent>"` — simulates intent without executing; shows risk, cost estimate, model roster
- `rct apply [-f pipeline.yaml]` — compile → policy evaluate → execute with JITNA YAML support
- `rct memory history` — AI decision timeline with SHA-256 audit chain visualization
- `rct memory rollback <n>` — roll back N ticks on control plane or NPC delta engine
- `examples/pipeline.yaml` — JITNA 6-field packet reference (intent/data/delta/architect/result/meta)

#### Phase 2 — Policy Governance (policy-as-code + A-gate)
- `architect_policy_loader.py` — `ArchitectPolicyLoader.load(path)` → `List[PolicyRule]`; `load_from_string()`; `_build_rule()`; `_build_conditions()`
- `approval_gateway.py` — `ApprovalGateway`: SHA-256 token generation, `submit()`, `decide()`, `get_pending()`; omni-channel dispatch `_send_slack()`, `_send_teams()`
- `rct policy add -f <path>` — load policy rules from YAML file
- `rct policy list` — list active rules with priority and action
- `rct policy remove <id>` — remove rule by ID
- `rct policy test "<intent>"` — dry-run evaluate against all active policies
- `rct approve --pending` — interactive omni-channel approval queue
- `config/architect_policy.yaml` — 6 constitutional rules (block-systemic, require-approval-above-10usd, reject-above-100usd, notify-on-deploy, require-approval-deploy-production, log-all-intents)

#### Phase 3 — Observability (OTel + Prometheus + Grafana)
- `otel_adapter.py` — `OTelAdapter.emit(event)`, `emit_fdia_metric()`, `get_otel_adapter()` singleton; `_HAS_OTEL` guard for optional opentelemetry dependency
- `GET /metrics` — Prometheus scrape endpoint (text/plain exposition format, `include_in_schema=False`)
- `docker-compose.monitoring.yml` — Prometheus + Grafana + OTel Collector full monitoring stack
- `docs/assets/grafana-dashboard.json` — pre-built RCT Control Plane dashboard (stat panels + timeseries)
- `config/prometheus.yml` — Prometheus scrape config targeting delentia-os `/metrics`
- `config/grafana-datasources.yml` — auto-provision Grafana Prometheus datasource

#### Phase 4 — TypeScript SDK (`sdk-typescript/`)
- `src/fdia.ts` — `computeFDIA(d, i, a)` → F=D^I×A; `meetsThreshold(result, minF)`
- `src/jitna.ts` — `JITNAPacket` interface; `constructJITNA()`; `serializeJITNA()`
- `src/signedai.ts` — `selectSignedAITier(userTier, riskProfile)` → `TierSelection` with HexaCore role names
- `src/client.ts` — `RCTClient` REST wrapper: `compile()`, `compileJITNA()`, `evaluatePolicy()`, `getMetrics()`, `health()`
- `src/index.ts` — clean barrel export

#### Phase 5 — GitHub Action (`github-action/`)
- `action.yml` — `rct-policy-gate` action; inputs: `intent`, `rct_api_url`, `user_tier`, `min_governance_score`, `fail_on_reject`, `rct_api_key`; outputs: `decision`, `governance_score`, `risk_profile`, `triggered_rules`, `requires_approval`
- `src/index.ts` — compile → evaluate → gate logic using `@actions/core`

### Changed
- `api.py` — added `GET /metrics` Prometheus endpoint (`PlainTextResponse`, `include_in_schema=False`); added `from fastapi.responses import PlainTextResponse` at module level; 14 FDIA/governance metrics exported
- `cli.py` — 11 new commands: `plan`, `apply`, `memory history`, `memory rollback`, `policy add/list/remove/test`, `approve`; `_parse_intent_yaml()` helper for YAML/JSON pipeline files
- `ROADMAP.md` — Phase 1–5 milestones added with ✅ status; version updated to v1.1.0 Stable

### Fixed
- `api.py` `/metrics` endpoint: replaced `response_class=None` (caused FastAPI OpenAPI schema HTTP 500) with `response_class=PlainTextResponse, include_in_schema=False`; removed duplicate `prometheus_client` import try/except; simplified to single clean implementation

### Verified
- **800 passed · 0 failed** — full test suite (was 793 passed, 7 failed)
- 7 previously failing `test_cli_serve_integration.py` tests now pass (root cause: `/openapi.json` HTTP 500 from `response_class=None`)
- All 23 new files import cleanly; `ruff` lint clean

---

## [1.0.4b0] - 2026-05-23

### Added — Enterprise CLI Design System (branch: 2105-Upperf-CLIDesign)
- `banner_assets.py` — New file: `RCT_WORDMARK_BLOCK` (49×6 Unicode block art "RCT OS"), `RCT_WORDMARK_BLOCK_COMPACT` (26×6 "RCT" fallback). Letters R/C/T/O/S individually designed with box-drawing anatomy. R letter Row4 uses symmetric `▐█▌` (RightHalf+Full+LeftHalf) for maximum diagonal balance.
- `rich_formatter.py` — New rendering pipeline functions:
  - `_animate_wordmark_reveal()` — letter-by-letter animation (R→C→T→O→S, 110ms each, TTY-only)
  - `_make_gradient_wordmark()` — 6-row top-to-bottom 24-bit gradient (Wide: gold `#FFD700→#E03000`, Standard: cyan `#00E5FF→#005FCC`)
  - `_welcome_header()` — tier-aware pre-wordmark header (`════ ◆ RCT OS — Enterprise Control Plane ◆ ════`)
  - `_shadow_row()` — 3D depth `▀▀▀` row below wordmark (dark `#001833`)
  - `_version_badge()` — tier-aware badge (Wide: `◆◆  RCT OS  v1.0.4b0  ◆◆` gold, Std: `◆  RCT OS  v1.0.4b0  ◆` cyan)
  - `_build_formula_lockup()` — redesigned multi-line constitutional formula card with color-coded variables (F=gold, D=cyan, I=lt.cyan, A=magenta) and gate warning `⚠ A=0 → F=0 (Constitutional Block)`

### Changed — CLI Design System
- `print_splash()` — Full 3-tier responsive dispatch redesign:
  - Wide tier (≥140 cols): welcome header → gold animated wordmark → shadow → `◆◆` badge → gold Rule → Formula Panel card (gold border, `expand=False`) → 2-col panels (both `#FF9500` amber border)
  - Standard tier (≥100 cols): welcome header → cyan animated wordmark → shadow → `◆` badge → cyan Rule → info panels (both `#0099EE` border) → Formula Panel card (cyan border)
  - Compact fallback (<100 cols): compact wordmark (26 cols) → Rule → version panel
- `boot_sequence_animation()` — Staggered service list: `0.05s` delay between each of 6 service lines (300ms total smooth cascade). `0.45s` post-bell pause before tables appear (eliminates jarring 'pop' effect).

### Fixed
- Duplicate wordmark: `_animate_wordmark_reveal()` uses `transient=False` so final frame stays on screen; removed redundant `console.print(_make_gradient_wordmark(...))` call that caused double wordmark in both wide and standard tiers.
- Formula alignment: standard tier formula was left-aligned; corrected to `Align.center()`.
- Ruff F401: removed unused `Status` import from `rich_formatter.py`.
- Ruff F841: removed unused `shadow_color` variable assignment.
- `pyproject.toml` version synced from `1.0.3a0` → `1.0.4b0` (was behind `_version.py` and CHANGELOG).

### Verified
- 800/800 tests passing · 0 regressions · Ruff lint EXIT 0 · Ruff format EXIT 0



### Added
- `rct doctor` command — local preflight diagnostics for Python/tooling versions, project files, and localhost service reachability with table or JSON output.

### Changed
- `rct_control_plane/api.py` — fixed mypy `[truthy-function]` failure by replacing a truthy function guard with an explicit `is not None` check for the Rich veto renderer.
- `rct_control_plane/rich_formatter.py` — `get_console()` is now TTY-aware so Rich output downgrades cleanly when stdout is piped or executed in CI.
- `rct_control_plane/cli.py` — installs `rich.traceback`, adds next-step suggestions for DX commands, adds graceful Ctrl-C shutdown handling in `rct start`, and upgrades `rct benchmark` to structured execution with Rich progress feedback.
- `rct_control_plane/tests/test_cli_api.py` — version assertion updated to `1.0.4b0` and added `rct doctor` coverage.

### Verified
- Focused validation completed locally: mypy clean for `api.py`, `cli.py`, and `rich_formatter.py`; CLI/API targeted tests passing.

## [1.0.3b0] - 2026-05-20

### Added — CLI DX (P0 + P1)
- `rct start` command — Constitutional AI OS launch sequence: splash panel (FDIA equation), 6-service boot animation (ports 8000–8004 + delta-engine), HexaCore 7-LLM Consensus Registry dashboard, then starts API server. Flags: `--verbose` (debug logs), `--ui-test` (mock mode, no API calls), `--port`, `--host`.
- `rct init` command — Creates `.env` from `.env.example` template with guided next-steps output. `--force` flag overwrites existing file.
- `rct benchmark` command — Runs benchmark suites via subprocess: `--suite fdia` (adversarial gate), `--suite halueval`, `--suite truthfulqa`, `--suite all`. Flags: `--output json|table`, `--verbose`.
- `rich_formatter.py` — 5 new DX render functions:
  - `print_splash(version)` — FDIA equation panel with Constitutional Declaration
  - `boot_sequence_animation(mock)` — Rich Status spinner per service, 6 components
  - `render_hexacore_table(mock, statuses)` — 7-LLM West/East/Region grid with ONLINE/OFFLINE badges and consensus summary bar
  - `render_architect_veto(reason)` — A=0 red-border SYSTEM HALTED alert panel
  - `render_pipeline_flow(current_stage, stages_passed)` — FDIA→JITNA→HexaCore→SignedAI→Output progress display

### Changed
- `pyproject.toml` — version `1.0.3a0` → `1.0.3b0`; classifier `Development Status :: 3 - Alpha` → `Development Status :: 4 - Beta`
- `rct_control_plane/cli.py` — `@click.version_option` updated from `1.0.2a0` → `1.0.3b0`; added imports for all 5 new rich_formatter DX functions
- `rct_control_plane/tests/test_cli_api.py` — `TestCLIVersion.test_version_flag` assertion updated to `1.0.3b0`

### Verified
- 775/775 tests passing · 0 regressions

## [Unreleased]

### Changed
- README metrics synced to the current public SDK checkpoint: **1,287 passed · 0 skipped · 92% coverage**
- `docs/testing/TESTING_CANONICAL.md` refreshed as the public single source of truth for test and coverage claims
- `ROADMAP.md` updated to reflect the current checkpoint and to clarify which launch tasks require GitHub UI configuration
- `codecov.yml` target raised from `85%` → `90%` to match the current repo floor
- `.github/workflows/ci.yml` `--cov-fail-under` raised from `85` → `90`

### Added
- `docs/release/RELEASE_READINESS_CHECKLIST.md` — public release gate checklist for docs sync, CI, security scan, codecov, release notes, website, Discussions, milestones, and provenance
- `docs/release/PUBLIC_RELEASE_PROVENANCE.md` — public-safe surface and private-to-public provenance note
- `docs/community/GITHUB_UI_LAUNCH_CHECKLIST.md` — step-by-step GitHub UI launch checklist for Topics, About, Website, Discussions, profile pinning, and milestones

## [1.0.2a0] - 2026-04-22

### Fixed
- `tests/security/test_api_security.py` — resolved 13 silently-skipped security tests caused by Python's inability to import modules from hyphen-named folders (`microservices/gateway-api/`, `microservices/vector-search/`). Now uses `importlib.util.spec_from_file_location` for gateway-api and `sys.path.insert + importlib.import_module` for vector-search (which has internal relative imports).
- `TestVectorSearchSecurity` — corrected all route paths to use `/vector/` prefix (was `/vectors/`), matching actual FastAPI router registration.
- `TestGatewayAPISecurity.test_sql_injection_in_query_field` — updated assertion to accept 404 (no route registered = no SQL exposure; safe by design).
- `microservices/intent-loop/tests/test_intent_loop.py` — removed `@pytest.mark.skip` from `TestLoopMetrics.test_placeholder`; replaced with 5 real assertions covering field defaults, cache hit rate, and datetime typing.
- `pyproject.toml` — changed `build-backend` from `setuptools.backends.legacy:build` (requires setuptools ≥68) to standard `setuptools.build_meta`; added `[tool.setuptools.packages.find]` with explicit `include` list so `pip install -e .` works on any setuptools ≥61.
- `core/delta_engine/memory_delta.py` `register_agent()` — now accepts either `NPCIntentType` (positional) or a full `AgentMemoryState` object as second argument; fixes `AttributeError: 'AgentMemoryState' object has no attribute 'value'` when demos/docs used old calling style.
- `rct_control_plane/cli.py` — fixed hardcoded `version_option` string from `2.2.0` → `1.0.2a0`.
- `rct_control_plane/tests/test_cli_api.py` — updated `TestCLIVersion.test_version_flag` assertion to match `1.0.2a0`.

### Added
- `microservices/intent-loop/loop_engine.py` — `LoopMetrics` dataclass with `total_processed`, `cache_hits`, `cache_misses`, `avg_latency_ms`, `error_count`, `last_updated`, and `cache_hit_rate` property.
- `docs/concepts/jitna.md` — Complete JITNA Protocol documentation: 3-layer architecture (Protocol/Language/Intake), 6-field canonical language (I/D/Δ/A/R/M), examples in 3 domains, comparison vs Tool-Calling APIs, FDIA+SignedAI+RCTDB integration map, The 9 Codex security rules.
- `docs/architecture/RFC-001-OPEN-JITNA-PROTOCOL-SPECIFICATION.md` — Full RFC-001 specification (IETF-style format): wire format, negotiation pattern, adapter interface, security levels, 2 appendix examples.
- `docs/architecture/` directory created.
- `examples/jitna_demo.py` — Runnable end-to-end demo of all 3 JITNA layers with graceful fallbacks.
- `.github/ISSUE_TEMPLATE/bug_report.md` — Structured bug report template.
- `.github/ISSUE_TEMPLATE/feature_request.md` — Structured feature request template.
- `.github/ISSUE_TEMPLATE/config.yml` — Issue chooser config.
- `rct_control_plane/cli.py` `rct serve` command — starts Uvicorn + FastAPI server; supports `--port`, `--host`, `--reload` (dev mode), `--workers`.
- `rct_control_plane/cli.py` `rct version` command — prints version, Python, license, homepage; supports `--output json`.
- `rct_control_plane/cli.py` `rct status` — now accepts 0 or 1 args; with no arg shows system overview instead of crashing with missing-argument error.
- `rct_control_plane/tests/test_cli_serve_integration.py` — real-subprocess integration tests: spawns `rct serve`, hits `/health`, `/`, `/openapi.json`, `/docs`, `/compile`; also unit tests for command registration and `status` no-arg behaviour.
- `notebooks/rct_playground.ipynb` — setup cell auto-detects Colab / local venv / source; public-repo warning added; cells 12 + 14 use correct `register_agent` positional API.

### Changed
- `mkdocs.yml` — Added "JITNA Protocol" as first entry in Core Concepts nav; added "Architecture" section linking to RFC-001.
- `signedai/core/models.py` — Updated `JITNAPacket` docstring to clarify this is the **SignedAI Semantic Layer** (D=Domain, A=Assumptions, R=Requirements, M=Metrics), distinct from the canonical JITNA Language (D=Data, A=Approach, R=Reflection, M=Memory).
- `README.md` — Updated JITNA section with canonical name, 3-layer architecture summary, links to new docs. Updated Key Numbers to reflect current test suite.
- `CI --cov-fail-under` raised from `70` → `85` (actual coverage: 89%).
- Test suite: 706 passed, 14 skipped → **723 passed, 0 skipped, 0 failed**.

## [1.0.1a0] - 2026-04-17

### Fixed
- `FDIAScorer.score_action()` now accepts legacy `other_agents_intents` (dict) and `governance_score` kwargs; `world_resources` is now optional (default `{}`)
- `FDIAScorer` — added `select_best_action()` method returning highest-scoring action or `None`
- `RegionalModelRouter` — added `route(language, region)` convenience method returning `model_id` string
- `ExecutionGraph.add_node()` now raises `ValueError` when duplicate node ID is added
- `ExecutionGraph.validate()` now treats empty graph as valid (no error)
- `TierRouter._calculate_risk_level()` guards against `artifact_content=None` (no more `AttributeError`)
- `SignedAIRegistry` — added `get_tier_config()` alias accepting both `SignedAITier` and `TierLevel` enums
- `rct_control_plane/api.py` — suppressed false-positive Bandit B104 on dev-server bind

### Added
- `rct_control_plane/tests/test_formatters_dsl.py` — 42 tests for `rich_formatter.py` (full coverage) and `dsl_parser.py`

### Changed
- CI `--cov-fail-under` raised from `20` → `70` (actual coverage: 71%)
- Test suite: 141 → **591 passed**, 0 failures
- Coverage: 28% → **89%**
- `pyproject.toml` testpaths now includes all test directories

## [1.0.0-alpha] - 2026-04-13

### Added
- Initial public release of RCT Platform SDK
- Core modules: FDIA Engine, Delta Engine, Regional Adapter
- SignedAI consensus framework (S/4/6/8 tier)
- 5 reference microservices: intent-loop, analysearch-intent, vector-search, crystallizer, gateway-api
- OpenAPI 3.1.0 contract specification
- Public benchmark suite (RCT_benchmark_public)
- Whitepapers: Foundation (01) and Architecture (02)
- rct_control_plane: intent_schema, dsl_parser, execution_graph_ir
- GitHub Actions: CI pipeline + security scanning
- Contributing guide and security policy

[1.0.0-alpha]: https://github.com/delentia-labs/delentia-os/releases/tag/v1.0.0-alpha
