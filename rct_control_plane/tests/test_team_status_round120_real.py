"""JITNA Team status (Round 120): the Desk's team page must say only what is true.

- every "works" item names a module that really exists and imports;
- the team is not "enabled" while any part it needs is still coming;
- every item has an English and a Thai text;
- the Desk route answers with the same data.
"""
from __future__ import annotations

import importlib

import pytest

from rct_control_plane import team_status


def test_every_working_part_names_a_module_that_imports():
    works = [c for c in team_status.CAPABILITIES if c["state"] == team_status.WORKS]
    assert works, "at least one part works today"
    for c in works:
        importlib.import_module(c["evidence"])


def test_every_part_has_a_known_state_and_both_languages():
    ids = set()
    for c in team_status.CAPABILITIES:
        assert c["state"] in team_status.STATES
        assert c["en"].strip() and c["th"].strip()
        assert c["id"] not in ids
        ids.add(c["id"])
    for needed in team_status.REQUIRED_FOR_ENABLED:
        assert needed in ids


def test_not_enabled_while_a_required_part_is_coming():
    s = team_status.status()
    by_id = {c["id"]: c for c in s["capabilities"]}
    if any(by_id[k]["state"] != team_status.WORKS for k in team_status.REQUIRED_FOR_ENABLED):
        assert s["enabled"] is False
        assert s["stage"] == "coming_soon"
    assert s["name"] == "JITNA Team"
    assert s["brand"] == "Delentia AI agent runtime"
    assert sum(s["counts"].values()) == len(s["capabilities"])


def test_enabled_only_when_every_required_part_works(monkeypatch):
    patched = [dict(c, state=team_status.WORKS) if c["id"] in team_status.REQUIRED_FOR_ENABLED else dict(c)
               for c in team_status.CAPABILITIES]
    monkeypatch.setattr(team_status, "CAPABILITIES", patched)
    assert team_status.status()["enabled"] is True
    patched[[c["id"] for c in patched].index("one_signature_merge")]["state"] = team_status.COMING_SOON
    assert team_status.status()["enabled"] is False


def test_status_returns_copies_not_the_module_list():
    s = team_status.status()
    s["capabilities"][0]["state"] = "tampered"
    assert team_status.CAPABILITIES[0]["state"] != "tampered"


def test_desk_route_answers_with_the_team_status():
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from rct_control_plane import desk_api

    app = fastapi.FastAPI()
    app.include_router(desk_api.build_desk_router(lambda: {"scheduler": None, "gateways": {}}))
    r = TestClient(app).get("/v1/desk/team")
    assert r.status_code == 200
    assert r.json() == team_status.status()
