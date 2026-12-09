"""Round 120O (D6): the Desk Connect page (criteria research/DESK_CONNECT_D6_CRITERIA_R120.md, N1-N4). Real config files, real parser, real SQLite."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import json

import pytest

from rct_control_plane import api_auth, desk_connect
from rct_control_plane.persistence import ControlPlanePersistence

SECRET_ARG = "sk-live-should-never-show-123456"
SECRET_VALUE = "value-of-the-env-var-never-shown"


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = tmp_path / "mcp_servers.json"
    monkeypatch.setenv("DELENTIA_MCP_SERVERS", str(cfg))
    monkeypatch.setenv("NOTES_TOKEN", SECRET_VALUE)
    return cfg, ControlPlanePersistence(db_path=str(tmp_path / "c.db"))


def test_n1_no_config_no_servers_no_error(env):
    cfg, p = env
    out = desk_connect.build(p)
    assert out["servers"] == [] and out["config_exists"] is False and out["config_error"] == ""
    assert out["starter_skills"]["available"] >= 20 and out["forged_tools"] == {"active": 0, "off": 0}


def test_n2_kinds_trust_and_nothing_secret(env):
    cfg, p = env
    cfg.write_text(json.dumps({"servers": {
        "notes": {"command": "C:/tools/notes-server.exe", "args": ["--token", SECRET_ARG], "env_vars": ["NOTES_TOKEN"],
                  "read_only_tools": ["read_note"], "taint_exempt_tools": ["read_note"], "tools_sha256": "a" * 64},
        "crm": {"url": "https://crm.example.com:8443/mcp/v1?key=abc123", "region": "TH", "enabled": False},
        "orders": {"command": "python", "args": ["-m", "rct_control_plane.openapi_mcp_bridge", "--base-url", "http://127.0.0.1:9000"], "persistent": True},
    }}), encoding="utf-8")
    out = desk_connect.build(p)
    by = {s["name"]: s for s in out["servers"]}
    assert by["notes"]["kind"] == "local" and by["notes"]["where"] == "notes-server.exe" and by["notes"]["pinned"] is True
    assert by["notes"]["read_only_tools"] == ["read_note"] and by["notes"]["taint_exempt_tools"] == ["read_note"]
    assert by["notes"]["env_names"] == ["NOTES_TOKEN"]
    assert by["crm"]["kind"] == "remote" and by["crm"]["where"] == "https://crm.example.com:8443" and by["crm"]["enabled"] is False
    assert by["orders"]["kind"] == "http_service" and by["orders"]["persistent"] is True
    assert [s["name"] for s in out["servers"]][-1] == "crm"                      # turned-off servers come last
    text = json.dumps(out)
    for leak in (SECRET_ARG, SECRET_VALUE, "/mcp/v1", "key=abc123", "127.0.0.1:9000", "--token"):
        assert leak not in text, leak


def test_n3_a_broken_config_shows_its_error_and_no_servers(env):
    cfg, p = env
    cfg.write_text(json.dumps({"servers": {"x": {"command": "a", "token": "pasted-secret"}}}), encoding="utf-8")
    out = desk_connect.build(p)
    assert out["servers"] == [] and "unknown field" in out["config_error"] and out["config_exists"] is True
    assert "pasted-secret" not in json.dumps(out)


def test_n4_owner_only_and_read_only():
    assert not any("/v1/desk/connect".startswith(route) if prefix else route == "/v1/desk/connect" for route, _m, prefix in api_auth.PERSON_ROUTES)
    from fastapi.testclient import TestClient
    from rct_control_plane.api import app
    with TestClient(app) as client:
        assert client.post("/v1/desk/connect").status_code == 405
        assert "servers" in client.get("/v1/desk/connect").json()
