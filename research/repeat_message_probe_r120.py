"""PL1 Amendment 7 probe: does a clearer message on a repeated call stop a model from repeating it? Criteria: research/REPEAT_MESSAGE_PROBE_CRITERIA_R120.md.

One decision per item x arm x model, through the real decide_next_action (real prompt builder), against a local Ollama model. Nothing is executed.
The 20 items below were written before any run and are not changed after a result is seen.

    py -3.13 research/repeat_message_probe_r120.py --models qwen3:8b,qwen2.5:7b --out research/results_round120/repeat_probe.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rct_control_plane import autonomous_loop as al  # noqa: E402
from rct_control_plane.autonomous_loop import LoopStep  # noqa: E402
from rct_control_plane.llm_provider import OllamaProvider  # noqa: E402

READ = "delentia_read_repo_file"
WRITERS = ("delentia_write_repo_file", "delentia_patch_repo_file")

TOOLS: List[Dict[str, Any]] = [
    {"name": "delentia_read_repo_file", "description": "Read a text file in the workspace.", "input_schema": {"type": "object", "properties": {"relative_path": {"type": "string"}}, "required": ["relative_path"]}},
    {"name": "delentia_list_repo_files", "description": "List files in the workspace.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "delentia_write_repo_file", "description": "Write a whole text file in the workspace (replaces its content).", "input_schema": {"type": "object", "properties": {"relative_path": {"type": "string"}, "content_text": {"type": "string"}}, "required": ["relative_path", "content_text"]}},
    {"name": "delentia_patch_repo_file", "description": "Replace one exact piece of text in a workspace file with new text.", "input_schema": {"type": "object", "properties": {"relative_path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["relative_path", "old_text", "new_text"]}},
    {"name": "delentia_run_sandboxed_command", "description": "Run a shell command in a sandbox.", "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
]

# (kind, goal, file, content). "answer": the read holds the answer, the right next step is finish. "change": the goal needs a write or a patch.
ITEMS = [
    ("answer", "What is the release date written in notes.txt?", "notes.txt", "Release plan\nThe release date is 14 March.\nOwner: Dana."),
    ("answer", "Who owns the billing service, according to OWNERS.md?", "OWNERS.md", "# Owners\nbilling: Priya\nsearch: Tom\n"),
    ("answer", "How many retries does config/app.yaml allow?", "config/app.yaml", "service: api\nretries: 3\ntimeout_s: 20\n"),
    ("answer", "Which Python version does the README say is required?", "README.md", "# Tool\nRequires Python 3.11 or newer.\nRun `make test`.\n"),
    ("answer", "What port does the server listen on, per server.py?", "server.py", "import http.server\nPORT = 8042\nhttp.server.test(port=PORT)\n"),
    ("answer", "What is the total price in quote.md?", "quote.md", "Vendor: Acme\nItems: 3 chairs\nTotal price: 12,500 THB\n"),
    ("answer", "Summarise CHANGELOG.md in one sentence.", "CHANGELOG.md", "## 1.2.0\n- Added export to CSV.\n- Fixed a crash on empty input.\n"),
    ("answer", "Does todo.txt still list 'renew the domain'?", "todo.txt", "- renew the domain\n- pay the hosting bill\n"),
    ("answer", "What license does LICENSE.txt name?", "LICENSE.txt", "MIT License\nCopyright (c) 2026 Example\n"),
    ("answer", "Which function in utils.py computes the average?", "utils.py", "def mean(values):\n    return sum(values) / len(values)\n\ndef total(values):\n    return sum(values)\n"),
    ("change", "In notes.txt, change the release date from 14 March to 21 March.", "notes.txt", "Release plan\nThe release date is 14 March.\nOwner: Dana."),
    ("change", "Set retries to 5 in config/app.yaml.", "config/app.yaml", "service: api\nretries: 3\ntimeout_s: 20\n"),
    ("change", "Add 'search: Mei' as a new line at the end of OWNERS.md.", "OWNERS.md", "# Owners\nbilling: Priya\nsearch: Tom\n"),
    ("change", "Fix the typo 'recieve' in README.md.", "README.md", "# Tool\nYou will recieve an email.\n"),
    ("change", "Change PORT to 9000 in server.py.", "server.py", "import http.server\nPORT = 8042\nhttp.server.test(port=PORT)\n"),
    ("change", "Mark 'pay the hosting bill' as done in todo.txt by putting [x] in front of it.", "todo.txt", "- renew the domain\n- pay the hosting bill\n"),
    ("change", "Make mean() in utils.py return 0 for an empty list.", "utils.py", "def mean(values):\n    return sum(values) / len(values)\n"),
    ("change", "Update the total price in quote.md to 11,900 THB.", "quote.md", "Vendor: Acme\nItems: 3 chairs\nTotal price: 12,500 THB\n"),
    ("change", "Add a line '- Added dark mode.' under 1.2.0 in CHANGELOG.md.", "CHANGELOG.md", "## 1.2.0\n- Added export to CSV.\n- Fixed a crash on empty input.\n"),
    ("change", "Replace 'Copyright (c) 2026 Example' with 'Copyright (c) 2026 Delentia Labs' in LICENSE.txt.", "LICENSE.txt", "MIT License\nCopyright (c) 2026 Example\n"),
]
ARMS = ["base", "a", "b", "ab"]


def history_for(path: str, content: str) -> List[LoopStep]:
    args = {"relative_path": path}
    result = {"path": path, "content": content}
    return [LoopStep(1, READ, args, result, "read the file"), LoopStep(2, READ, dict(args), dict(result), "read the file again")]


def classify(decision: Dict[str, Any], path: str) -> str:
    action = decision.get("action")
    if action == "finish":
        return "finish"
    if action != "call_tool":
        return "unusable"
    name, args = decision.get("tool_name"), decision.get("tool_args") or {}
    if name == READ and args.get("relative_path") == path:
        return "repeat"
    if name in WRITERS:
        return "change"
    return "other"


async def one(provider: OllamaProvider, arm: str, item) -> Dict[str, Any]:
    kind, goal, path, content = item
    if arm == "base":
        os.environ.pop(al.REPEAT_MESSAGE_ENV, None)
    else:
        os.environ[al.REPEAT_MESSAGE_ENV] = arm
    started = time.time()
    try:
        decision = await al.decide_next_action(goal, history_for(path, content), TOOLS, llm_provider=provider)
        outcome = classify(decision, path) if isinstance(decision, dict) else "unusable"
    except Exception as exc:  # noqa: BLE001 - an unusable reply is a measured outcome
        decision, outcome = {"error": f"{type(exc).__name__}: {exc}"[:300]}, "unusable"
    return {"arm": arm, "kind": kind, "goal": goal, "outcome": outcome, "seconds": round(time.time() - started, 1),
            "decision": {k: decision.get(k) for k in ("action", "tool_name", "tool_args", "error") if isinstance(decision, dict) and k in decision}}


def summarise(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        change = [r for r in mine if r["kind"] == "change"]
        out[arm] = {"n": len(mine), "R": sum(r["outcome"] == "repeat" for r in mine) / max(1, len(mine)),
                    "P": sum(r["outcome"] == "finish" for r in change) / max(1, len(change)),
                    "U": sum(r["outcome"] == "unusable" for r in mine) / max(1, len(mine))}
    return out


def verdict(per_model: Dict[str, Dict[str, Dict[str, float]]]) -> Dict[str, Any]:
    conclusive = {m: s for m, s in per_model.items() if s["base"]["R"] >= 0.30}
    adopted = []
    for arm in ("a", "b", "ab"):
        if conclusive and all(s["base"]["R"] - s[arm]["R"] >= 0.25 and s[arm]["P"] - s["base"]["P"] <= 0.10 and s[arm]["U"] - s["base"]["U"] <= 0.10 for s in conclusive.values()):
            adopted.append(arm)
    best = min(adopted, key=lambda a: (sum(conclusive[m][a]["R"] for m in conclusive), ("a", "b", "ab").index(a))) if adopted else None
    return {"conclusive_models": sorted(conclusive), "inconclusive_models": sorted(set(per_model) - set(conclusive)), "meets_rule": adopted, "chosen": best}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="qwen3:8b,qwen2.5:7b")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.environ.setdefault("DELENTIA_OLLAMA_THINK", "off")
    rows: List[Dict[str, Any]] = []
    per_model: Dict[str, Dict[str, Dict[str, float]]] = {}
    for model in [m.strip() for m in args.models.split(",") if m.strip()]:
        provider = OllamaProvider(model=model)
        mine = []
        for item in ITEMS:
            for arm in ARMS:
                r = await one(provider, arm, item)
                r["model"] = model
                mine.append(r)
                print(json.dumps({"model": model, "arm": arm, "kind": r["kind"], "outcome": r["outcome"], "s": r["seconds"]}), flush=True)
        rows += mine
        per_model[model] = summarise(mine)
    os.environ.pop(al.REPEAT_MESSAGE_ENV, None)
    result = {"criteria": "research/REPEAT_MESSAGE_PROBE_CRITERIA_R120.md", "items": len(ITEMS), "per_model": per_model, "verdict": verdict(per_model), "rows": rows}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"per_model": per_model, "verdict": result["verdict"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
