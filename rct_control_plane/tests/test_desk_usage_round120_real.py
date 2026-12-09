"""Round 120O (D3): the Desk Usage page (criteria research/DESK_USAGE_D3_CRITERIA_R120.md, U1-U6). Real SQLite, a real governed episode with a scripted model that reports usage."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

from rct_control_plane import api_auth, desk_usage, llm_provider as lp
from rct_control_plane.persistence import ControlPlanePersistence
from test_governed_autonomous_loop_real import _loop

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _run(p, run_id, when, model, **metrics):
    with p._connect() as conn:
        conn.execute("INSERT INTO experiments (id, name, description, created_at) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
                     ("exp", "e", "", NOW.isoformat()))
        conn.execute("INSERT INTO experiment_runs (id, experiment_id, timestamp, algorithm_id, metrics, jitna_state) VALUES (?, 'exp', ?, ?, ?, '{}')",
                     (run_id, when.isoformat(), f"governed_loop/{model}", json.dumps(metrics)))


@pytest.fixture
def p(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("DELENTIA_DAILY_BUDGET_USD", raising=False)
    return ControlPlanePersistence(db_path=str(tmp_path / "u.db"))


def test_u2_a_fresh_install_gives_zeros_not_an_error(p):
    out = desk_usage.build(p, 7, now=NOW.timestamp())
    assert out["totals"]["episodes"] == 0 and out["since"] is None and len(out["by_day"]) == 7
    assert out["totals"]["cache_hit_rate"] is None and out["by_model"] == []


def test_u3_totals_by_model_and_by_day_match_a_hand_sum(p):
    _run(p, "a", NOW - timedelta(hours=1), "openrouter:haiku", llm_calls=2, prompt_tokens=1000, completion_tokens=100, cost_usd=0.01)
    _run(p, "b", NOW - timedelta(days=1), "openrouter:haiku", llm_calls=3, prompt_tokens=2000, completion_tokens=200, cost_usd=0.02)
    _run(p, "c", NOW - timedelta(days=2), "ollama:qwen3:8b", llm_calls=4, prompt_tokens=500, completion_tokens=50, cost_usd=None)
    _run(p, "old", NOW - timedelta(days=40), "openrouter:haiku", llm_calls=9, prompt_tokens=9, completion_tokens=9, cost_usd=9.0)
    out = desk_usage.build(p, 30, now=NOW.timestamp())
    t = out["totals"]
    assert (t["episodes"], t["llm_calls"], t["prompt_tokens"], t["completion_tokens"]) == (3, 9, 3500, 350)
    assert t["cost_usd"] == pytest.approx(0.03) and t["episodes_unknown_cost"] == 1       # unknown is not $0, and the old run is outside the window
    models = {m["model"]: m for m in out["by_model"]}
    assert set(models) == {"openrouter:haiku", "ollama:qwen3:8b"} and out["by_model"][0]["model"] == "openrouter:haiku"
    assert models["ollama:qwen3:8b"]["episodes_unknown_cost"] == 1
    days = {d["day"]: d for d in out["by_day"]}
    assert days["2026-12-09"]["cost_usd"] == pytest.approx(0.01) and days["2026-12-07"]["episodes_unknown_cost"] == 1
    assert out["since"].startswith("2026-10-30")                                              # collecting since the first episode ever


def test_u4_cache_rate_only_over_runs_that_recorded_it(p):
    _run(p, "a", NOW, "m", prompt_tokens=1000, cached_prompt_tokens=400, cost_usd=0.0)
    _run(p, "b", NOW, "m", prompt_tokens=5000, cost_usd=0.0)                                # an older run without the field
    assert desk_usage.build(p, 1, now=NOW.timestamp())["totals"]["cache_hit_rate"] == 0.4


@pytest.mark.parametrize("value,expected", [("0", 1), ("9999", 365), ("abc", 30), (None, 30), ("7", 7)])
def test_u5_days_are_clamped(value, expected):
    assert desk_usage.clamp_days(value) == expected


def test_u1_owner_only_and_read_only():
    assert not any("/v1/desk/usage".startswith(route) if prefix else route == "/v1/desk/usage" for route, _m, prefix in api_auth.PERSON_ROUTES)
    from fastapi.testclient import TestClient
    from rct_control_plane.api import app
    with TestClient(app) as client:
        assert client.post("/v1/desk/usage").status_code == 405
        body = client.get("/v1/desk/usage?days=3").json()
        assert body["days"] == 3 and body["basis"] == "meter_list_price"


class _Cached(lp.LLMProvider):
    model = "cache-model"

    async def complete(self, prompt, system_prompt=None, temperature=0.7, max_tokens=2048, json_mode=False):
        self.last_usage = lp.LLMUsage(800, 20, 0.0, cached_tokens=600)
        return json.dumps({"action": "finish", "reasoning": "done", "final_answer": "done"})


def test_u6_the_loop_records_cached_prompt_tokens(tmp_path):
    loop = _loop(tmp_path, "cache", llm_provider=_Cached())
    result = asyncio.run(loop.run("summarise the audit log"))
    runs = loop._persistence.get_experiment_runs(result["experiment"]["experiment_id"])
    metrics = runs[0]["metrics"]
    metrics = json.loads(metrics) if isinstance(metrics, str) else metrics
    assert metrics["cached_prompt_tokens"] == 600
