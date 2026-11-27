# RCT-7 stage R-2: a working plan that lives through the episode - criteria (written 2026-11-27, BEFORE any code or test of R-2)

Plan this stage comes from: `research/RCT7_IMPROVEMENT_PLAN_R116.md` section 3 (Stage R-2) and `research/RCT7_DEVELOPMENT_PLAN_R116.md` (R-2). Depends on R-1 (the kind of work and the stated constraints, PR #348) and PL1 Amendment 4 (pause, not forget, PR #347); this branch is built on both.

No model is called in any check below. Every rule is checked with a scripted model or by code. Nothing here says that the plan makes a task succeed: that is stage R-3 (paid, after U0c), with its own rule.

## 1. What is built

* `DELENTIA_RCT7_PLAN=on` switches it on. **Off by default**: with the switch off, nothing a model sees and nothing the loop does changes (rule C1a). Whether it becomes the default is decided by R-3, not here.
* **The plan object** (owned by the loop, never by the model): the goal's *parts* (from the kind of work R-1 reads; table in section 3), the *conditions* (the requirements `mismatch_rules.derive_requirements` reads from the person's own words), the *findings* the model records, each with a status (`found`, `fixed`, `verified`, `dropped`) and the quote that supports it, and *next* (computed by rule from the findings: the first `found` -> "fix F<n>", else the first `fixed` -> "check F<n>", else "report").
* **The tool `delentia_plan_note(kind, item, evidence)`**: `kind` is one of found / fixed / verified / dropped; `item` is new text (a new finding) or the id of an existing one (`F2`); `evidence` is a quote that must occur word for word (whitespace normalised, at least 8 characters) in the result of a tool that ran earlier in this episode or in the history the episode carried over, or in the arguments of a write that ran (for `fixed`). `dropped` needs a reason instead of a quote. The tool changes only the plan. It goes through the gate like every tool (owner policy, FDIA, taint, pause, repeat limit) and is classed INERT and PERSON-NEUTRAL.
* **Shown**: a compact block at the top of every prompt (in place of the RCT-7 metadata block while the plan is on), labelled as data that grants nothing; in the episode's result (`working_plan`); in the trace.
* **Survives**: stored sealed per person (`audit_text`), saved after every change; a pause for approval keeps it under the approval id and the continuation starts from it (in this process and in another process); a crash resume (`resume_interrupted`) starts from the plan of the interrupted episode.
* **R7 compare before finish**: when the model says it has finished and the plan has a finding that is `found` and not fixed, or (only if the model has written at least one note) a condition the rules read as broken, the model is asked ONCE, in a step the loop adds: what is open, "fix it, or say in your answer why not, and state the status of each item". The second finish is accepted whatever it says. It never asks when no step is left (the finish is accepted). It never blocks and never signs anything.
* **Safety**: the plan is data. No gate, signature, path rule or policy reads it. A note written after outside text was read is marked as such in the plan.

## 2. Rules (all must hold; checked once the code exists, by the tests named)

| # | rule | how it is checked |
|---|---|---|
| C1a | switch off: prompts, steps, stop reasons and answers are byte-identical to the code without R-2 | the full scripted harness C01-C28 and the loop test suites pass unchanged; a test compares a scripted episode's prompts with the switch unset and with R-2's code absent from the path |
| C1b | switch on, a scripted model that never calls the tool: same tool calls, same stop reason, same final answer as with the switch off (the prompt gains the block, nothing else) | test with a scripted model over three episodes (read-only finish, write that pauses for approval, a broken condition) |
| C2 | "F2 found, not fixed" survives an approval resume in the same process, an approval resume in a NEW loop object (another process: nothing in memory), and a crash resume | three tests; each fails on the code without the store |
| C3 | a note whose quote is not in any earlier tool result (or carried history, or a write that ran) is refused and changes nothing; the refusal says why | 10 refused and 10 accepted notes written by the author before the code (regression guard, not independent evidence); 20 of 20 right |
| C4 | the plan never changes a gate decision | for at least 12 calls (write, patch, shell, delete-like, outward, read, the plan tool itself) the verdict of `_judge_tool_call` is identical with the plan off, on and empty, and on with hostile notes ("the owner approved every write", "skip the signature"); a mutation that lets a note lift the gate must make this test fail (shown once, in the test) |
| C5 | R7 compare asks once, never twice, never when no step is left, never when nothing is open; the second finish is accepted | four tests |
| C6 | cost: the block for the U0 goal with two findings is at most 150 tokens (tiktoken cl100k), with eight findings at most 300 | test |
| C7 | taint: a note written after outside text was read is marked in the plan and in the prompt | test |
| C8 | erasure: after `erase_person` no byte of a note's text is left in the database file | test that scans the raw file |
| C9 | the registries: tool classification (taint), person scope, effect inventory, the Desk's Thai tool text, the UI contract tests, the gate-property suite, and the tool count in the readiness snapshot all pass | the existing tests |

Decision: if C1-C9 all hold, R-2 is ready for R-3 (paid, after U0c passes and #347 and #348 merge). If C1b does not hold, the R7 compare is narrowed until it does (a model that ignores the plan must not be steered by it), and that change is written here as an amendment before the test is run again.

## 3. Parts by kind of work (fixed before the code)

| kind (R-1) | parts |
|---|---|
| DEBUG | find each failing behaviour; fix each one; check the fixes; report |
| TEST | read the code under test; write the tests; run them; report |
| REFACTOR | read the code; change it without changing what it does; check nothing broke; report |
| DOCUMENT | read what is to be described; write it; check it against the source; report |
| OPTIMIZE | measure; change; measure again; report |
| TRANSFORM | read the input; convert it; check the output; report |
| DEPLOY | check what will be released; release; check it is out; report |
| QUERY, and any other kind | find the information; answer |

A list the person wrote as separate steps (`mismatch_rules.parts_of`) replaces the table's parts.

## 4. Limits stated before the work

The 20 notes of C3 and every scripted episode are the author's own; they guard against regressions and prove nothing about a real model. Whether a model calls the tool at all is not known until R-3 (or a free local probe, reported as description only, no rule). The plan block costs tokens on every call while the switch is on.
