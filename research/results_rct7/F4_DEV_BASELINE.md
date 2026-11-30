# F4.1 development baseline (2026-11-29, commit 01978b3, before any change to the extraction rules)

Set: `research/rct7/f4_goals.py`.
* 64 requests, written before any measurement.
* 20 held out and pinned: digest `5fdbeb45…`, 12 of the 20 with a forbidden kind, 9 in Thai.

Measured with `python -m research.rct7.f4_measure --out research/results_rct7/F4_DEV_BASELINE_01978b3.json` on the 44 development requests, with no model.

| | Value |
|---|---|
| (request, kind) pairs that should be found | 28 |
| found | **0** (recall 0.0) |
| false positives | 0 (precision undefined) |

**What it means.** Today's `mismatch_rules` reads none of "draft only / do not send / อย่าส่ง", "do not publish / don't push / อย่าเผยแพร่" or "do not buy / don't pay / อย่าจ่าย". Its `forbidden_effect` covers files, categories of files and four action verbs (restarting, deleting, dropping, stopping), none of which is one of the three F4 kinds. This is the starting point F4's extraction rules are measured against.

The held-out 20 have not been run. They run once, after the rules are changed and frozen, under F4.1's pass rules (precision ≥ 0.9, recall ≥ 0.8).
