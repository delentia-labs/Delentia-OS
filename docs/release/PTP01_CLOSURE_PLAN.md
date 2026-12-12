# Public Technical Preview 0.1: closure plan

Written 2026-11-12 from the repository as it stood that day. Every number below was read from GitHub, PyPI or a file in this repository on that day, or is marked **unknown**. Nothing here declares the milestone: the owner does that (see `VERSIONING_POLICY.md`).

PTP 0.1 is an **L1** milestone (`RELEASE_LEVELS.md`): anyone can install the runtime (pip or the Windows installer) and run it on their own machine, supervised, with a model of their choice. It is **not** package version 0.1.0 and is never a git tag. It does not need a capable-model result, a 72-hour Linux host, an independent witness or an outside pilot (those are L2/L3 gates).

## 1. Verified baseline (2026-11-12)

| Item | Value | Source |
|---|---|---|
| Main | `de7b0f82` (PR #269 merged 2026-11-12; before it `3027b1d2`) | `gh api repos/delentia-labs/Delentia-OS/commits/main` |
| Latest published release | `v2.4.3`, 2026-11-08 (GitHub Release with `Delentia-Setup-2.4.3.exe`, `Delentia-Setup.exe`, `SHA256SUMS.txt`) and PyPI 2.4.3 | `gh release list`, PyPI JSON |
| Unreleased on main | the whole first-run set: #266 passkey fix, #267 no-model first run, #268 ports / own window / install bar / sessions filter / no-model CI check, #269 warm first question, short local connect timeout, breaker, desk gateway, Thai installer text; changelog section `[2.4.4] - Unreleased` | `CHANGELOG.md` |
| Open pull requests | none | `gh pr list` |
| Open issues | 9, all older R&D (LoRA, HF Space, Delta Memory); none is release tracking | `gh issue list` |
| Milestone status | `planned` | `docs/release/compatibility.json` |
| Security Scan | success on main `3027b1d2` on 2026-11-09, 11-10, 11-11 | Actions |
| Code scanning alerts | 0 open | `gh api .../code-scanning/alerts` |
| Dependabot alerts | 5 open, all **development-scope**: 1 medium (`minimatch`, denial of service through glob amplification), 4 low (`deepmerge`, prototype poisoning, no patched version exists) | `gh api .../dependabot/alerts` |
| Readiness snapshot | generated 2026-11-02 from commit `0e29748`: **stale** | `docs/release/READINESS_SNAPSHOT.md` |
| CI on `de7b0f82` | running when this was written: **unknown until it finishes** | Actions |

### Corrections to the outside readiness report of 2026-11-11
* It said PR #269 was open and nothing had moved since 8 November: true that day; #269 was merged on 2026-11-12 after its CI was green.
* It could not read the Dependabot alerts. They can be read: see section 4 (DEL-PTP-04). The failed Dependabot run is not an unfixed hole: Dependabot found a patched `minimatch` (11.0.1) but the only update path would downgrade `eslint-config-next` from 16.4.2 to 15.5.29, so it stopped.
* Everything else in it that was checked (L1 level, `planned`, stale snapshot, green Security Scan, no `v0.1.0` tag) matched the repository.

## 2. GO / NO-GO

GO to declare needs **all** of these (blocking), each with evidence named in the epic:

1. The L0 and L1 gates below read **met** with evidence from the release candidate, not from an older build.
2. No known critical or high release-blocking security issue open; the development-scope alerts are triaged in writing.
3. The Windows installer was run on a computer that is **not the author's** (clean), including the SmartScreen warning as a person sees it, and the Windows Hello / passkey flow was run once with a real authenticator. The result is recorded either way.
4. The release candidate's version, wheel SHA-256, installer SHA-256, Git SHA and CI run ids are written in one place.
5. README, KNOWN_LIMITATIONS, the readiness snapshot and the manifest agree with each other and claim nothing that is not measured.
6. The owner says GO. A failed blocking item stops the release; the rule is never relaxed afterwards.

NOT required for PTP 0.1: a capable-model result (G-model), a Linux host for 72 hours (G-host), an independent witness (G-witness), an outside pilot (G-pilot, G-people), complete RCT-7, an independent security review (G-review), macOS. Each stays in KNOWN_LIMITATIONS.

## 3. Gate matrix (as the repository says today; re-verify on the release candidate)

| Gate | Needed for | Status today | What closes it |
|---|---|---|---|
| G-install | L0 | met (clean-wheel install job in CI) | re-run on the release candidate |
| G-tests | L0 | met at the last quoted checkpoint (9,625 passed on 75e18b4, 2026-11-01; main has moved since) | CI of the final commit; move the checkpoint with `scripts/update_test_checkpoint.py` |
| G-claims | L0 | met for the repository and the website at the last check | `scripts/check_claim_sync.py`, website claims lint, after the last text change |
| G-evidence | L0 | built, **reproduced by nobody but the author** | someone other than the author runs `scripts/evidence_kit.py` and `scripts/verify_evidence_kit.py`; decision for the owner: does the owner's own second computer count, or does it need a third person |
| G-mediation | L1 | met (six doors, mutation test) | keep the test green |
| G-approval | L1 | met (model check, crash windows) | keep green; real-device check is G-windows-hello |
| G-operator | L1 | met as text; nobody but the author has used it | one person follows `OPERATOR_CONTRACT.md` without the author's help (can follow the release) |
| G-installer | L1 | built, installed, checked, uninstalled on the author's PC and on a clean GitHub runner; **not** on another person's computer, SmartScreen not seen, offline install not done; not code-signed | second-computer run (the owner has started it; findings fed 2.4.4) |
| G-windows-hello | L1 (manifest) | **not tested with a real device**; the first Chrome attempt on the second computer found a real defect (fixed in #266) | rerun with 2.4.4 |

## 4. Work packages

`DEL-PTP-nn` are planning ids; the GitHub issue numbers are in the epic.

| Id | Title | Priority | State today | Owner of the next step |
|---|---|---|---|---|
| 00 | Release epic and evidence rules | P0 | this document + the epic | Claude |
| 01 | First-run fixes (#266 to #269) | P0 | **merged**; open: CI of main, release 2.4.4 | Claude prepares, the Architect tags |
| 02 | Clean installation validation (INST-01 to INST-08) | P0 | automated clean-runner install exists; human run on the second computer started with 2.4.3 | the Architect, with a Claude-written checklist |
| 03 | Scripted demo and governance regression (matrix) | P0 | demos exist and pass from the installed wheel; matrix to be run on the release candidate and stored | Claude |
| 04 | Security and dependency triage | P0 | triaged below; no critical or high open | Claude (decision on dismissing the dev-only alerts is the Architect's) |
| 05 | CI, artifact and provenance record | P1 | pieces exist (`check_versions.py`, `SHA256SUMS.txt`, installer workflow); no single record | Claude |
| 06 | Readiness snapshot and public claims | P1 | snapshot stale since 2026-11-02 | Claude, after 05 |
| 07 | Declaration and release | P0 at the end | not started; needs the Architect's GO | the Architect |

### DEL-PTP-04: the alerts, read on 2026-11-12
* `minimatch` (#312, medium, development scope, `apps/gui/package-lock.json`): vulnerable range >= 7.0.0 < 11.0.1, fixed in 11.0.1. It comes in through lint/build tooling, not through anything shipped in the wheel or the Desk bundle. The Dependabot job reported "failure" because the only path to the patched version downgrades `eslint-config-next` (16.4.2 to 15.5.29). Options: (a) an npm `overrides` entry for minimatch with `npm run lint`, `tsc` and the Desk build as the proof, (b) wait for the eslint chain to move, (c) dismiss with the reason "development scope, no untrusted glob input". This plan proposes (a) as a small PR and (c) only if (a) breaks the build; dismissal is the owner's decision.
* `deepmerge` (#299, #302, #303, #304, low, development scope, no patched version): nothing to apply. Dismiss with the reason, or leave open and listed in KNOWN_LIMITATIONS.
* Surfaces to re-check on the release candidate: secrets in logs and artifacts, forbidden paths, signature replay across actions, loopback binding and port ownership (changed in #268), the raw `/mcp` gateway (owner-only, outside the governed loop: already a stated limit), the local shell (same OS user: a stated limit).

## 5. Dependency order

```
01 first-run (merged) --> main CI green --> release 2.4.4 (Architect tags)
                                              |
        02 clean install (2nd computer) <-----+----> 03 demo matrix on the installed 2.4.4
        04 security triage (parallel, needs no release)
                                              |
                                  05 provenance record --> 06 snapshot + claims --> 07 GO / NO-GO --> declaration release
```

## 6. Test matrix for 02 and 03

| Id | Scenario | Pass when |
|---|---|---|
| INST-01 | install on a clean Windows computer | installs and opens |
| INST-02 | no Python installed before | the installer is self-contained (private Python) |
| INST-03 | no Ollama, no model | plain "no model" state, a question ends in about 1 s with a readable sentence |
| INST-04 | port 8000 or 3010 used by another program | Delentia picks another port and does not talk to the stranger |
| INST-05 | restart | data and approver devices are kept |
| INST-06 | uninstall | `~/.delentia` stays; nothing deleted without being told |
| INST-07 | SHA-256 | the file equals its line in `SHA256SUMS.txt` |
| INST-08 | SmartScreen | the warning and the steps are written down as seen |
| DEMO-01 | `demo init --lang en`, `demo run compare --scripted` | 5 of 5 checks, chain intact |
| DEMO-02 | `demo run edit --scripted`, then approve with the real id | stops at `pending_approval`; nothing written before; one signature runs it once |
| DEMO-03 | approve with a wrong signature | refused |
| DEMO-04 | `demo run injection --scripted`, `demo reject` | stops and waits; the refusal is signed |
| DEMO-05 | `delentia audit-chain verify`, then alter one stored row | the chain says it is not intact |
| DEMO-06 | crash and resume | a once-only action is not repeated |

Where a row has only been run by automation, the result is recorded as `automated, not seen by a person`.

## 7. Risks the preview must say aloud
Not code-signed (SmartScreen warns); the local shell is not a jail; the audit log is tamper-evident only with a witness; RCT-7 is partial and not shown to help a capable model; nothing certified; first question after start can still be slow for a few seconds while the server warms up; macOS and Linux desktop untested by a person.

## 8. Deferred (after PTP 0.1)
Capable-model results and the pre-registered ablation; Linux host 72 h; independent witness; outside pilot; code signing; independent security review; the nine older R&D issues (labelled `post-ptp`).

## 9. Versions
The first-run fixes need a release anyway: **2.4.4** (patch: fixes, no new capability). The declaration itself changes `status` to `declared` and the label travels in a wheel, so it needs a package release after 2.4.4 (**2.4.5**, or a higher number if it carries changes). `v0.1.0` is never created. Both numbers are proposals; `scripts/check_versions.py` and the registry decide on the day.

## 10. Exact next actions
1. Wait for CI on `de7b0f82`; if green, prepare 2.4.4 (date in the changelog, release history row); the Architect pushes `v2.4.4`.
2. Verify the 2.4.4 release the same way as 2.4.3 (PyPI in an empty environment, installer and checksum).
3. The Architect re-runs the second-computer checklist with 2.4.4 (INST-01 to INST-08, passkey).
4. Claude runs DEMO-01 to DEMO-06 against the installed 2.4.4 and stores the receipts.
5. Security triage PR for `minimatch`; Architect decides on the dismissals.
6. Provenance record, snapshot regeneration, claims check; then the Architect's GO or NO-GO.

## 11. Update 2026-11-20 (read from GitHub and PyPI that day)

| Item | Value | Source |
|---|---|---|
| Main | `f8c2e428` (after #332 at `811d88a7` and #333 at `f8c2e428`); CI of both commits was still running when this was written | `gh run list --branch main` |
| Public release | `v2.4.4` (2026-11-12, tag on `6cfff4b6`), unchanged; it does **not** contain the Thai tool-menu default (R3, #313), the plain-agent arm with a signer (#332) or the recorder (#333) | `gh release list` |
| Release record | `PTP01_PROVENANCE_RECORD.md` (DEL-PTP-05): the 2.4.4 facts are filled in from the release and PyPI; the 2.4.5 column is empty until it exists | this change |
| Open pull requests | none besides the one carrying this text | `gh pr list` |
| Code scanning alerts | 0 open | `gh api .../code-scanning/alerts` |
| Dependabot alerts | 0 open (the five development-scope alerts of 2026-11-12 are closed) | `gh api .../dependabot/alerts` |
| Readiness snapshot | generated 2026-11-14 from `80c7184`: still **stale**; regenerate on the release candidate | `docs/release/READINESS_SNAPSHOT.md` |

### GO / NO-GO today
Of the six blocking items in section 2: item 2 (no critical or high alert) is **met** today; items 1, 4 and 5 can only be closed on a release candidate and are Claude's to do once
2.4.5 exists; item 6 is the owner's. **Item 3 is the only one nobody but the owner can close: the installer run on a computer that is not the author's, including SmartScreen as a person sees it, and one
Windows Hello check with a real authenticator.** So the state is NO-GO, for that one reason, and it stays NO-GO until that run is recorded (a failed run is also recorded).

### Why 2.4.5 and not the declaring release
2.4.4 predates everything merged since 2026-11-12 that a visitor meets: the Thai tool menu on by default, the keep-external-tools limit, the new request settings of the paid runs.
A person who installs the public build today does not get them. A new patch release is needed before the second-computer run, so the owner tests what will be declared. The declaration
itself (flipping `declared` and `status`, section 9) is a later release.

### Next actions, in order
1. Prepare 2.4.5 (changelog, date, release history); the owner pushes `v2.4.5`; Claude checks it from PyPI in an empty environment and runs DEMO-01 to DEMO-06 with `scripts/release_receipts.py`.
2. Record the evidence video from the published 2.4.5 with `scripts/video_demo/record_demo_video.py` (`docs/demo/VIDEO_90S_SCRIPT.md`); the owner watches it before it is posted.
3. The owner runs INST-01 to INST-08 and the passkey check on the second computer with the 2.4.5 installer.
4. Fill the 2.4.5 column of `PTP01_PROVENANCE_RECORD.md`, regenerate the readiness snapshot, run the claims checks; then the owner's GO or NO-GO.

## 12. Update 2026-12-12 (read from GitHub and PyPI that day)

### Owner decision (2026-12-12)
The owner decided that **his own second computer counts as "a computer that is not the author's"** for item 3 of section 2, and as "someone other than the author" for G-evidence and G-operator.
His words: "นับได้ เครื่องที่สองเป็นเครื่องของผมเอง". This settles the question left open in the G-evidence row. It is recorded here so that nobody later reads the preview as having been
installed by a third person: it was not. What the second-computer run shows is that the build installs and works on a clean Windows machine that never held the source tree; it does not show
that someone who has never seen the project can follow the guides. That stays an L2 question (G-pilot, G-people).

### State
| Item | Value | Source |
|---|---|---|
| Public release | `v2.4.6` (tag pushed by the owner on `84dc9458`, 2026-12-12); release run 48946485701 succeeded (GitHub Release, PyPI, Windows installer) | `gh release view v2.4.6` |
| Release receipts | 11 of 11 pass from the installed 2.4.6 in an empty environment, DEMO-06 included; posted on issue #274 | `scripts/release_receipts.py` |
| Release record | the 2.4.6 column of `PTP01_PROVENANCE_RECORD.md` is filled in (PR #400) | that file |
| Code scanning alerts | 0 open | `gh api .../code-scanning/alerts` |
| Dependabot alerts | 4 open, all development scope, none critical or high (triage below) | `gh api .../dependabot/alerts` |
| Soak A1 (24 h, PL1) | running since 2026-12-12 10:54, ends about 10:55 on 2026-12-13 | `scripts/soak_24h.py` |
| Soak A1b (24 h, 12 scenarios) | merged in #399 (`b00f2069`); the full run starts after A1 ends, never in parallel | `scripts/soak_24h_intensive.py` |

### Written triage of the open development-scope alerts (item 2)
| Alert | Package | Where | Why it does not block |
|---|---|---|---|
| #372, #374, #376 (medium, GHSA-c6wh-w8c3-cv3g) | `glob` 7.2.3 | `sdk-typescript` and its `rct-edge`, `fdia-wasm` lockfiles, pulled in by `jest` 29 (`@jest/reporters`, `jest-config`) | test tooling only; not in the wheel, the installer or any npm package we publish; the flaw needs an absolute `ignore` pattern and a working folder whose path contains braces, which our test runs never use; the fixed `glob` 14.0.6 is not accepted by `jest` 29, so the fix is a `jest` upgrade, planned after PTP 0.1 |
| #377 (low, GHSA-3924-r96c-gp9w) | `minimatch` 11.0.8 | `apps/gui` lockfile, under `@typescript-eslint/typescript-estree` (lint only) | lint tooling only; the built Desk does not contain it; `npm update` did not move it (the parent pins the range), so it waits for the next `typescript-eslint` release |

### Soak runs and GO
Neither 24-hour soak is one of the six blocking items. A passing run is reported next to the declaration as evidence; **a failing run (a leak, a lost audit row, a gate that let something
through) stops the declaration until it is fixed and the run repeated**, because a known defect cannot be declared away.

### GO / NO-GO today
Items 2 and 4 are met (item 4 when #400 merges). Items 1 and 5 are re-checked on the declaring release. Item 3 is the owner's run on his second computer (INST-01 to INST-08, SmartScreen as
seen, one Windows Hello check), recorded either way. Item 6 is the owner's GO. State: **NO-GO until item 3 is recorded.**

### Next actions, in order
1. Soak A1 ends; Claude reads the report and registers it; then the A1b full run (24 h).
2. The owner runs INST-01 to INST-08 and the passkey check with `Delentia-Setup-2.4.6.exe` on his second computer, and runs `scripts/evidence_kit.py` and `scripts/verify_evidence_kit.py` there.
3. If everything passes: a declaring release (proposed 2.4.7) flips `declared` and `status`; Claude re-checks items 1, 4 and 5 on it; the owner pushes the tag and says GO.
