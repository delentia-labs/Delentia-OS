"""
F3 of research/FDIA_AUTHORITY_F1_F4_CRITERIA_R118.md: the raw /mcp gateway (tools outside the governed loop) is not reachable by the agent.

F3.1 off (DELENTIA_RAW_MCP unset): every /mcp path answers 404 from loopback, with or without the API token;
F3.2 on: a loopback request without the raw-route token is refused (401); with it, the gateway answers;
F3.3 a process the agent starts cannot get the token: it is not in the scrubbed environment, and the shell refuses a command that names
     its folder or aims at the gateway's own address;
F3.4/F3.5 the host check and the serve banner say which state the route is in.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rct_control_plane import raw_mcp_guard
from rct_control_plane.api import create_app

RPC = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
PATHS = [("get", "/mcp"), ("get", "/mcp/tools"), ("post", "/mcp")]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv(raw_mcp_guard.ENV, raising=False)
    monkeypatch.delenv("DELENTIA_API_TOKEN", raising=False)
    return TestClient(create_app(), base_url="http://127.0.0.1")


def _call(client, method, path, headers=None):
    return client.post(path, json=RPC, headers=headers or {}) if method == "post" else client.get(path, headers=headers or {})


@pytest.mark.parametrize("method,path", PATHS)
def test_off_by_default_every_path_is_404_from_loopback(client, method, path):
    assert _call(client, method, path).status_code == 404


def test_off_even_with_the_api_token(monkeypatch):
    monkeypatch.delenv(raw_mcp_guard.ENV, raising=False)
    monkeypatch.setenv("DELENTIA_API_TOKEN", "t" * 40)
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    assert client.post("/mcp", json=RPC, headers={"Authorization": "Bearer " + "t" * 40}).status_code == 404


@pytest.mark.parametrize("method,path", PATHS)
def test_on_without_the_raw_token_is_401(client, monkeypatch, method, path):
    monkeypatch.setenv(raw_mcp_guard.ENV, "1")
    assert _call(client, method, path).status_code == 401
    assert _call(client, method, path, {raw_mcp_guard.HEADER: "wrong"}).status_code == 401


def test_on_with_the_raw_token_the_gateway_answers(client, monkeypatch):
    monkeypatch.setenv(raw_mcp_guard.ENV, "1")
    token = raw_mcp_guard.ensure_token()
    reply = client.post("/mcp", json=RPC, headers={raw_mcp_guard.HEADER: token})
    assert reply.status_code == 200 and "result" in reply.json()


def test_the_token_is_created_once_and_owner_only(tmp_path):
    path = tmp_path / "raw_mcp_token"
    first = raw_mcp_guard.ensure_token(path)
    assert raw_mcp_guard.ensure_token(path) == first and len(first) >= 32
    import os
    import stat
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_an_agent_process_cannot_get_the_token(monkeypatch):
    from rct_control_plane.sandbox import classify_command_risk, scrubbed_environment
    monkeypatch.setenv(raw_mcp_guard.ENV, "1")
    token = raw_mcp_guard.ensure_token()
    assert token not in scrubbed_environment().values()
    assert classify_command_risk(f"cat {raw_mcp_guard.token_path()}") == "denied"
    assert classify_command_risk("type %USERPROFILE%\\.delentia\\raw_mcp_token") == "denied"
    for command in ("curl -X POST http://127.0.0.1:8000/mcp -d {}", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8000/mcp')\"",
                    "wget http://[::1]:8000/mcp"):
        assert classify_command_risk(command) == "denied", command
    assert classify_command_risk("curl https://example.com/mcp-guide") != "denied"      # another site's page is not the gateway


def test_host_check_and_banner_say_the_state(monkeypatch):
    from rct_control_plane import host_check
    monkeypatch.delenv(raw_mcp_guard.ENV, raising=False)
    off = host_check.check_raw_gateway()[0]
    assert off.status == host_check.PASS and "off" in raw_mcp_guard.status_line()
    monkeypatch.setenv(raw_mcp_guard.ENV, "1")
    on = host_check.check_raw_gateway()[0]
    assert on.status == host_check.INFO and raw_mcp_guard.HEADER in on.detail
    assert "ON" in raw_mcp_guard.status_line()
