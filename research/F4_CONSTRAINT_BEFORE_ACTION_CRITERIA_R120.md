# F4: a constraint the person states is enforced BEFORE the action (Round 120P)

Written before any code. Closes gap C2 of `research/FOUNDATION_CLOSURE_PLAN_R117.md` for the constraints a rule can read.

## The gap today

`mismatch_rules.derive_requirements(goal)` already reads "do not change X" / "ห้ามแก้ X" / "leave X alone" / "do not modify the tests"
as `forbidden_effect` requirements. They are checked by `mismatch_rules.check()` AFTER the episode (and by stop-and-ask
where a person is present). The write has already happened by then; a checkpoint can undo it, but the person's words did
not stop it.

## What changes

In `GovernedAutonomousLoop._judge_tool_call`, before the owner policy and before any approval is offered, a call whose effect
would land on something the goal forbids is refused with `stopped_reason = "intent_constraint_blocked"` and a reason that
quotes the person's own words. Nothing runs.

Covered (each a rule, no model):

| Requirement read from the goal | Calls refused |
|---|---|
| a named file (`forbidden_effect` = path) | `delentia_write_repo_file` / `delentia_patch_repo_file` on that path (same matching as `check()`: equal, or ends with `/name`) |
| a category (`category:tests`, `category:config`, `category:any`) | the same two tools on a path in that category (`_in_category`) |
| a named file | `delentia_run_sandboxed_command` whose command names that file as a whole word AND changes files by an obvious form: a redirect `>`/`>>` onto it, `tee`, `sed -i`, `rm`/`del`/`erase`/`mv`/`move`/`ren`/`truncate`, `git rm`/`git mv`/`git checkout --`/`git restore` |

Not covered (stated, not guessed): actions such as "without restarting the database" (`action:` requirements stay shown and
are not enforced), categories through the shell, constraints no rule can read, a file changed by a program the shell runs.

## Rules (each a test; a rule that fails is reported as failed)

- **N1** A write or patch to a file the goal names as not to change is refused before it runs; the file is byte-for-byte unchanged; `stopped_reason == "intent_constraint_blocked"`; the reason contains the person's words.
- **N2** Thai: "ห้ามแก้ไฟล์ X" refuses a write to X.
- **N3** A category: "do not modify the tests" refuses a write to `tests/test_x.py` and lets a write to `src/x.py` go on to the normal gate.
- **N4** The shell: `echo hi > X` and `rm X` are refused when X is forbidden; `cat X` and `grep a X` are not refused by this rule.
- **N5** No false refusals: a goal with no such words refuses nothing new (the same 10 goal/call pairs judged before and after give the same verdicts apart from the new rule), and a write to a different file is not refused by this rule.
- **N6** A later update in the same goal (`split_updates`) that no longer forbids the file follows the existing `derive_requirements` reading; the rule adds no reading of its own.
- **N7** The refusal is audited (`governed_loop_constraint`, action `refused_before_action`) with the tool name and SHA-256 hashes of the arguments and of the person's words (amended before the tests ran: the audit chain keeps goals sealed or hashed so a person can be erased; plain words there would break that), no file content.
- **N8** The rule cannot be turned into a loosening: there is no setting that switches it off. It only refuses; it never allows a call another rule refuses.

## What this does not claim

It does not make the agent understand constraints in general. It enforces, before the action, the constraint kinds a rule
already reads; the model can still do something the person did not want in words no rule recognises.
