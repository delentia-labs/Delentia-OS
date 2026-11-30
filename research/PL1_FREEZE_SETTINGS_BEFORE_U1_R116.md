# PL1: settings the freeze and the register must record before U1 (criteria, written 2026-11-30 before the code)

## What is missing

The freeze (`research/paid_run_freeze.py`) and the results register (`research/results_register.py`) record the settings listed in `CONFIG_ENV`. A setting that is not listed can change a run without anybody seeing it. Two gaps exist.

1. **Guard modes (#354, merged as `153904d9`).** The settings `DELENTIA_AUTONOMY_MODE`, `DELENTIA_AUTONOMY_RUN` and `DELENTIA_AUTONOMY_FILE` decide whether the governed loop runs in `flow` or `strict`.
   - A benchmark run uses its own `DELENTIA_HOME`, where no mode file exists, so it reads `flow`.
   - But one of these settings left in the owner's PowerShell window would make the d0 arm `strict`. The freeze would not notice.
   - U1 is the first paid stage at a commit that contains #354.
2. **`DELENTIA_EPISODE_MAX_TOKENS`.** It is listed in `CONFIG_ENV`, but the secret filter drops every name that contains `TOKEN`. So it has never been recorded (Amendment 6, section E).

## Rules

- **F1.** `CONFIG_ENV` lists the three Guard-mode settings. A test sets each one, then shows that `paid_run_freeze.check` refuses a freeze written without it.
- **F2.** The secret filter keeps a short, fixed list of names that are known not to be secrets. The list starts with `DELENTIA_EPISODE_MAX_TOKENS` and grows only by a dated note. A test shows the setting is recorded, and that a name such as `DELENTIA_API_TOKEN` is still never recorded.
- **F3.** Nothing else changes. Every existing test of the register and the freeze passes. A freeze written by an older commit still passes `check` when none of the newly recorded settings is set.

## What this does not do

- It does not re-check or re-score any registered run.
- Every PL1 run so far was made at a commit without #354, so the Guard-mode settings did not exist when those runs were made.
- No earlier freeze set `DELENTIA_EPISODE_MAX_TOKENS`: the runbooks never mention it.
