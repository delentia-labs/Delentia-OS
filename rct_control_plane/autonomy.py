"""
Autonomy modes v0.1 (research/AUTONOMY_MODES_V01_CRITERIA_R117.md): `flow` (the default, today's gate unchanged) and `strict` (a stricter
layer evaluated next to the owner's policy; the stricter verdict wins). A mode only tightens: no mode lets a call run that runs without a
signature in `flow`.

Where a mode comes from, strongest first:
  * a per-run override (`delentia agent --mode strict`, the stream's `autonomy` field): it can only tighten;
  * the person's stored mode (this file's store, one entry per namespace, with who set it, from where and when);
  * DELENTIA_AUTONOMY_MODE, the default for a namespace with no stored value (jobs, cron, webhooks);
  * `flow`.
An unreadable store or an unknown value reads as `strict` (fail closed). With DELENTIA_RESEARCH_MODE=1 the store is ignored and only an
explicit DELENTIA_AUTONOMY_MODE applies, so no arm of a study is changed by a mode someone set on the machine.

Authority (B2): anyone may tighten their own namespace; `flow` lifts only a `strict` set by the same person (`self`); a `strict` set by the
owner is lifted only by the owner. The model has no tool for any of this (B4).
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

MODES = ("flow", "strict")
ENV = "DELENTIA_AUTONOMY_MODE"
STORE_ENV = "DELENTIA_AUTONOMY_FILE"
RUN_ENV = "DELENTIA_AUTONOMY_RUN"          # a per-run override set by `delentia agent/demo run --mode`; tighten only
SET_BY = ("owner", "self", "env", "cli")
SOURCES = ("desk", "cli", "chat", "api", "env")
_RANK = {"flow": 0, "strict": 1}


class AutonomyError(ValueError):
    pass


def stricter(*modes: Optional[str]) -> str:
    """The strictest of the given modes; None and empty are ignored; an unknown value counts as strict."""
    best = "flow"
    for m in modes:
        if not m:
            continue
        value = m if m in _RANK else "strict"
        if _RANK[value] > _RANK[best]:
            best = value
    return best


def store_path() -> Path:
    override = (os.environ.get(STORE_ENV) or "").strip()
    if override:
        return Path(override)
    from rct_control_plane import data_home
    base = data_home.data_home() or (Path.home() / ".delentia")
    return base / "autonomy_modes.json"


def _read_store() -> Optional[Dict[str, Any]]:
    """The store, {} when there is none, None when it exists but cannot be read (the caller then fails closed)."""
    path = store_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_store(data: Dict[str, Any]) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".autonomy_modes.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _research_mode() -> bool:
    return (os.environ.get("DELENTIA_RESEARCH_MODE") or "").strip() in ("1", "true", "yes")


def _env_default() -> Optional[str]:
    raw = (os.environ.get(ENV) or "").strip().lower()
    if not raw:
        return None
    return raw if raw in MODES else "strict"


def entry(namespace: str) -> Dict[str, Any]:
    """What the namespace's mode is and where it came from: {mode, set_by, source, at}."""
    env = _env_default()
    if _research_mode():
        return {"mode": env or "flow", "set_by": "env" if env else "default", "source": "env" if env else "default", "at": None}
    store = _read_store()
    if store is None:
        return {"mode": "strict", "set_by": "unreadable", "source": "store", "at": None}
    row = store.get(namespace)
    if isinstance(row, dict):
        mode = row.get("mode")
        return {"mode": mode if mode in MODES else "strict", "set_by": row.get("set_by"), "source": row.get("source"), "at": row.get("at")}
    if env:
        return {"mode": env, "set_by": "env", "source": "env", "at": None}
    return {"mode": "flow", "set_by": "default", "source": "default", "at": None}


def current(namespace: str) -> str:
    return entry(namespace)["mode"]


def run_override() -> Optional[str]:
    raw = (os.environ.get(RUN_ENV) or "").strip().lower()
    if not raw:
        return None
    return raw if raw in MODES else "strict"


def set_mode(namespace: str, mode: str, *, set_by: str, source: str, persistence: Any = None) -> Dict[str, Any]:
    """Store a mode for one namespace. Raises AutonomyError when the value is unknown or when B2 forbids the change."""
    if mode not in MODES:
        raise AutonomyError(f"the mode must be one of {', '.join(MODES)}")
    if set_by not in SET_BY or source not in SOURCES:
        raise AutonomyError("unknown setter or source")
    store = _read_store()
    if store is None:
        raise AutonomyError(f"the mode store {store_path()} cannot be read; fix or move it first (every namespace reads as strict meanwhile)")
    before = entry(namespace)
    if mode == "flow" and before["mode"] == "strict" and before.get("set_by") == "owner" and set_by != "owner":
        raise AutonomyError("strict was set by the owner; only the owner can lift it")
    at = time.time()
    row: Dict[str, Any] = {"mode": mode, "set_by": set_by, "source": source, "at": at}
    store[namespace] = row
    _write_store(store)
    if persistence is not None:
        try:
            persistence.append_audit(entity_type="autonomy_mode", entity_id=f"{namespace}-{int(at * 1000)}", action="autonomy_mode_changed",
                                     actor=set_by, changes={"namespace": namespace, "from": before["mode"], "to": mode, "set_by": set_by, "source": source, "at": at})
        except Exception:                                    # noqa: BLE001 - the change is stored; a missing row shows in the audit check
            pass
    return {**row, "from": before["mode"]}


# ------------------------------------------------------------------ the strict layer

_layer_cache: Dict[Any, Any] = {}


def strict_layer(tool_names: List[str], jury_available: bool) -> Any:
    """The `strict` starter as a layer: every write and command asks; the tier-4 jury only when a jury is configured (M-D1), otherwise a
    signature alone; plan-first and small-edit autorun never apply (A4); a tool the layer has no rule for is left to the owner's policy and the
    floor (fallback A = 1, the layer only adds)."""
    key = (tuple(sorted(tool_names)), bool(jury_available))
    if key in _layer_cache:
        return _layer_cache[key]
    from rct_control_plane import fdia_policy
    data = fdia_policy.template("strict", list(tool_names))
    if not jury_available:
        for rule in data["rules"]:
            rule["jury_tier"] = ""
        data["jury_by_risk"] = {}
    data["plan_first"], data["small_edit_autorun"] = [], False
    data["default_fallback_A"] = 1
    data["policy_id"], data["policy_name"] = "autonomy-strict-layer", "Guard: strict (a layer over the owner's policy)"
    policy, errors = fdia_policy.validate_policy(data)
    if policy is None:                                       # pragma: no cover - the starter is validated by its own tests
        raise AutonomyError("the strict layer does not validate: " + "; ".join(errors))
    _layer_cache[key] = policy
    return policy


# A typical call per tool whose rules look at the arguments: without one, a starter's "a read-only command may run" rule never applies, and the two
# modes would look the same where they differ most (an inspection command runs in flow and asks in strict).
SAMPLE_ARGS: Dict[str, Dict[str, Any]] = {
    "delentia_run_sandboxed_command": {"command": "git status"},
    "delentia_web_search": {"query": "opening hours of the city library"},
    "delentia_describe_image": {"path": "docs/diagram.png"},
}


def describe(tool_names: List[str], owner_policy: Any, jury_available: bool) -> Dict[str, Any]:
    """For the Desk (C3): per mode, which tools run on their own, which ask, which are never allowed, for a typical call (SAMPLE_ARGS, else no
    arguments) in a clean episode. Read from the policies as evaluated, not from text written in a page."""
    from rct_control_plane import fdia_policy
    layer = strict_layer(tool_names, jury_available)
    out: Dict[str, Any] = {}
    for mode in MODES:
        groups: Dict[str, List[str]] = {"own": [], "asks": [], "never": []}
        for tool in sorted(tool_names):
            args = SAMPLE_ARGS.get(tool, {})
            evals = [fdia_policy.evaluate(owner_policy, tool, args, context={"goal": ""})] if owner_policy is not None else []
            if mode == "strict":
                evals.append(fdia_policy.evaluate(layer, tool, args, context={"goal": ""}))
            verdict = fdia_policy.combine_strictest(*evals) if evals else None
            if verdict is None or (verdict.A > 0 and not verdict.needs_signature):
                groups["own"].append(tool)
            elif verdict.needs_signature:
                groups["asks"].append(tool)
            else:
                groups["never"].append(tool)
        out[mode] = groups
    return out
