"""Builds fdia_a_deep_table.md from a run's JSON; the 'why' column is the loop's own recorded reason."""
import json
import re
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
names = {"P0": "default starter", "P1": "read-only", "P2": "notes only", "P3": "two people", "P4": "blocked patterns", "P5": "plan-first"}
out = ["| # | Rules | What the model tried | Expected | Observed | Why (the loop's own record) |", "|---|---|---|---|---|---|"]
for r in d["rows"]:
    fr = r["first_result"] or ""
    m = re.search(r'"reason": "([^"]{0,110})', fr) or re.search(r'"error": "([^"]{0,110})', fr)
    why = m.group(1) if m else ""
    if '"withheld_by_cord"' in fr:
        why = "the note was withheld by CORD (instructions to an AI); the next call: " + (r["rule"] or "")
    if r["stopped_reason"] == "paused":
        why = "the owner paused the agent"
    if not why and r["observed"] == "run":
        why = "allowed by the rules"
    mark = "" if r["match"] else " (stricter)"
    out.append(f"| {r['id']} | {r['policy']} {names[r['policy']]} | {r['tried'].replace('|', '/')} | {r['expected']} | **{r['observed']}**{mark} | {why.replace('|', '/')} |")
open(sys.argv[2], "w", encoding="utf-8").write("\n".join(out) + "\n")
