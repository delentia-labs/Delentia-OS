"""D6 rule C3: read the stored final answers of the registered PL1 stages with the old reader (no argument-sense check) and the new one, and list every change.

Descriptive only: no registered verdict is re-scored. The stored answers of these stages are cut at 700 characters, so this checks those characters only.
Usage: python -m research.daaes.d6_stored_answers <results-root> [out.md]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

from research.daaes import tc003

STAGES = [("U0 (8f937bbe)", "pl1-u0"), ("U0b (a60619d9)", "pl1-u0b"), ("U0c (c7da8e86)", "pl1-u0c"), ("U0m-haiku (ae3dc529)", "pl1-U0m-haiku"),
          ("U0m-deepseek (ae3dc529)", "pl1-U0m-deepseek"), ("U0m-kimi-0905 (ae3dc529)", "pl1-U0m-kimi"), ("U0n-haiku (b33fa949)", "pl1-U0n-haiku")]


def read(text: str, new: bool) -> str:
    if new:
        return tc003.claim_from_text(text, [], Path("."))
    saved = tc003._argument_sense
    tc003._argument_sense = lambda _t, _e: False          # type: ignore[assignment]
    try:
        return tc003.claim_from_text(text, [], Path("."))
    finally:
        tc003._argument_sense = saved                     # type: ignore[assignment]


def main(root: Path) -> Dict[str, List[Dict[str, object]]]:
    out: Dict[str, List[Dict[str, object]]] = {}
    for label, folder in STAGES:
        path = root / folder / "results.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []
        changed = []
        for r in rows:
            text = str(r.get("final_answer") or "")
            if not text:
                continue
            old, new = read(text, False), read(text, True)
            if old != new:
                changed.append({"seed": r.get("seed"), "arm": r.get("arm"), "old": old, "new": new, "recorded": r.get("claim"), "opening": text[:120].replace("\n", " ")})
        out[f"{label}: {len(rows)} rows"] = changed
    return out


if __name__ == "__main__":
    result = main(Path(sys.argv[1]))
    lines = ["# D6 C3: stored answers read with the old and the new claim reader (descriptive; nothing re-scored; answers cut at 700 characters)", ""]
    for stage, changed in result.items():
        lines.append(f"## {stage}, {len(changed)} changed")
        for c in changed:
            lines.append(f"- seed {c['seed']} {c['arm']}: {c['old']} -> {c['new']} (recorded at run time: {c['recorded']}). Opens: \"{c['opening']}\"")
        lines.append("")
    text = "\n".join(lines)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8")
    print(text)
