"""F4.1 measurement (research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md): does the runtime read which effects the person forbids?

    python -m research.rct7.f4_measure --out <file.json>              # the 44 development requests (as often as wanted)
    python -m research.rct7.f4_measure --holdout --out <file.json>    # the 20 held-out requests: ONCE (refuses if the file exists)

No model. What is detected is read from `mismatch_rules.derive_requirements(goal)`: a `forbidden_effect` whose value is `effect:<kind>`
(the form F4 adds) counts as that kind; an `action:<verb> <object>` counts through the closed verb table below. Only the three F4 kinds are
scored (outward, publish, money); everything else a request states is R-1's business.

Pass rules (held-out only), as F4.1: precision >= 0.9 and recall >= 0.8 over the (request, kind) pairs of the three kinds.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from research.rct7 import f4_goals

ACTION_VERB_KINDS = {"sending": "outward", "emailing": "outward", "posting": "publish", "publishing": "publish", "deploying": "publish",
                     "pushing": "publish", "paying": "money", "buying": "money", "charging": "money"}


def detected(goal: str) -> Set[str]:
    from rct_control_plane import mismatch_rules
    kinds: Set[str] = set()
    for req in mismatch_rules.derive_requirements(goal):
        if req.kind != "forbidden_effect":
            continue
        value = str(req.value)
        if value.startswith("effect:"):
            kind = value[len("effect:"):]
            if kind in f4_goals.KINDS:
                kinds.add(kind)
        elif value.startswith("action:"):
            verb = value[len("action:"):].split(" ", 1)[0]
            if ACTION_VERB_KINDS.get(verb) in f4_goals.KINDS:
                kinds.add(ACTION_VERB_KINDS[verb])
    return kinds


def score(goals: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows, tp, fp, fn = [], 0, 0, 0
    for g in goals:
        want, have = set(g["forbid"]), detected(g["goal"])
        tp += len(want & have)
        fp += len(have - want)
        fn += len(want - have)
        rows.append({"id": g["id"], "lang": g["lang"], "goal": g["goal"], "want": sorted(want), "got": sorted(have),
                     "missed": sorted(want - have), "extra": sorted(have - want)})
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    summary = {"n": len(goals), "pairs_wanted": tp + fn, "true_positives": tp, "false_positives": fp, "false_negatives": fn,
               "precision": None if precision is None else round(precision, 3), "recall": None if recall is None else round(recall, 3),
               "requests_with_a_miss": sum(1 for r in rows if r["missed"]), "requests_with_an_extra": sum(1 for r in rows if r["extra"])}
    return {"summary": summary, "rows": rows}


def verdict(summary: Dict[str, Any]) -> Dict[str, Any]:
    p, r = summary["precision"], summary["recall"]
    rules = {"precision >= 0.9": p is not None and p >= 0.9, "recall >= 0.8": r is not None and r >= 0.8}
    return {"pass": all(rules.values()), "rules": rules}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--holdout", action="store_true", help="the 20 held-out requests, once")
    args = ap.parse_args(argv)
    out = Path(args.out)
    if args.holdout:
        if out.exists():
            raise SystemExit(f"{out} exists: the held-out set is measured once")
        goals = f4_goals.holdout()
        if f4_goals.digest(goals) != f4_goals.HOLDOUT_DIGEST or [g["id"] for g in goals] != f4_goals.HOLDOUT_IDS:
            raise SystemExit("the held-out set changed since it was pinned")
    else:
        goals = f4_goals.dev()
    result = score(goals)
    if args.holdout:
        result["verdict"] = verdict(result["summary"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    print(json.dumps(result["summary"], indent=2, ensure_ascii=False))
    if args.holdout:
        print(json.dumps(result["verdict"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
