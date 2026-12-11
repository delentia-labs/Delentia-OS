"""The Desk's Usage page (Round 120O, D3; criteria research/DESK_USAGE_D3_CRITERIA_R120.md).

Read only, and only from what the runtime already records: one `experiment_runs` row per governed episode (tokens, calls, the meter's cost, the model label) and the
spend ledger the safety envelope keeps for the daily limit. A cost the meter did not know is counted as unknown, never as zero. The cost is the meter's estimate at list
prices; the provider's bill can differ, and the page says so.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

DEFAULT_DAYS = 30
MAX_DAYS = 365


def clamp_days(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return DEFAULT_DAYS
    return max(1, min(MAX_DAYS, n))


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f == f and f >= 0 else None          # NaN and negatives are not usage


def _model_of(algorithm_id: str) -> str:
    return algorithm_id.split("/", 1)[1] if algorithm_id.startswith("governed_loop/") else algorithm_id


def build(persistence: Any, days: Any = DEFAULT_DAYS, now: Optional[float] = None) -> Dict[str, Any]:
    n_days = clamp_days(days)
    at = datetime.fromtimestamp(time.time() if now is None else now, tz=timezone.utc)
    first_day = (at - timedelta(days=n_days - 1)).date()
    since_iso = datetime(first_day.year, first_day.month, first_day.day, tzinfo=timezone.utc).isoformat()
    try:
        with persistence._connect() as conn:
            rows = conn.execute("SELECT timestamp, algorithm_id, metrics FROM experiment_runs WHERE algorithm_id LIKE 'governed_loop/%' AND timestamp >= ? ORDER BY timestamp",
                                (since_iso,)).fetchall()
            first = conn.execute("SELECT MIN(timestamp) FROM experiment_runs WHERE algorithm_id LIKE 'governed_loop/%'").fetchone()
    except Exception:            # no table yet (a fresh install): the page shows zeros, not an error
        rows, first = [], (None,)

    totals: Dict[str, Any] = {"episodes": 0, "llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "episodes_unknown_cost": 0,
              "cached_prompt_tokens": 0, "episodes_with_cache_data": 0, "prompt_tokens_with_cache_data": 0}
    by_model: Dict[str, Dict[str, Any]] = {}
    by_day: Dict[str, Dict[str, Any]] = {}
    for i in range(n_days):
        d = (first_day + timedelta(days=i)).isoformat()
        by_day[d] = {"day": d, "episodes": 0, "tokens": 0, "cost_usd": 0.0, "episodes_unknown_cost": 0}
    for ts, algorithm_id, raw in rows:
        try:
            m = json.loads(raw or "{}")
        except ValueError:
            m = {}
        model = _model_of(str(algorithm_id or ""))
        calls = int(_num(m.get("llm_calls")) or 0)
        pt = int(_num(m.get("prompt_tokens")) or 0)
        ct = int(_num(m.get("completion_tokens")) or 0)
        cost = _num(m.get("cost_usd"))
        cached = _num(m.get("cached_prompt_tokens"))
        bm = by_model.setdefault(model, {"model": model, "episodes": 0, "llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "episodes_unknown_cost": 0})
        day = by_day.get(str(ts)[:10])
        for bucket in (totals, bm):
            bucket["episodes"] += 1
            bucket["llm_calls"] += calls
            bucket["prompt_tokens"] += pt
            bucket["completion_tokens"] += ct
            if cost is None:
                bucket["episodes_unknown_cost"] += 1
            else:
                bucket["cost_usd"] += cost
        if cached is not None:
            totals["cached_prompt_tokens"] += int(cached)
            totals["episodes_with_cache_data"] += 1
            totals["prompt_tokens_with_cache_data"] += pt
        if day is not None:
            day["episodes"] += 1
            day["tokens"] += pt + ct
            if cost is None:
                day["episodes_unknown_cost"] += 1
            else:
                day["cost_usd"] += cost
    base = totals.pop("prompt_tokens_with_cache_data")
    totals["cache_hit_rate"] = round(totals["cached_prompt_tokens"] / base, 4) if totals["episodes_with_cache_data"] and base else None
    totals["cost_usd"] = round(totals["cost_usd"], 6)
    for b in list(by_model.values()) + list(by_day.values()):
        b["cost_usd"] = round(b["cost_usd"], 6)

    from rct_control_plane import envelope
    try:
        today = envelope.usage(persistence)
    except Exception:
        today = None
    lim = envelope.limits()
    return {
        "days": n_days,
        "generated_at": at.isoformat(),
        "since": first[0] if first else None,
        "totals": totals,
        "by_model": sorted(by_model.values(), key=lambda b: (-(b["cost_usd"]), -(b["prompt_tokens"] + b["completion_tokens"]))),
        "by_day": list(by_day.values()),
        "last_24h": today,
        "daily_limit_usd": lim.get("daily_usd"),
        "daily_limit_tokens": lim.get("daily_tokens"),
        "basis": "meter_list_price",
    }
