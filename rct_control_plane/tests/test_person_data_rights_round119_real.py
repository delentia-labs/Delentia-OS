"""
Round 119: a person's data export, a retention report with a soft revoke, and the sovereignty policy on crawled and browsed addresses.
Criteria written before the code: research/PERSON_DATA_RIGHTS_CRITERIA_R119.md (E1-E6, R1-R5, C1-C4). Real SQLite, real AES-GCM, real approver keys,
a real local HTTP server that counts requests. Nothing is mocked except the sovereignty policy loader (as in the Round 55 search test).
"""
import asyncio
import json
import os
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from click.testing import CliRunner

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from rct_control_plane import approvals, audit_text, memory_rights, sandbox, url_safety
from rct_control_plane import memory_erasure as er
from rct_control_plane import memory_eventlog as me
from rct_control_plane.approvals import PendingActionStore
from rct_control_plane.persistence import ControlPlanePersistence
from rct_control_plane.session_search import SessionLog

A_SECRET = "alice's landlord Somchai, phone 081-234-5678"
B_SECRET = "bob keeps his budget at 15000 baht in Chiang Mai"


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.delenv(me.ENABLE_ENV, raising=False)
    monkeypatch.delenv(er.SEAL_ENV, raising=False)
    monkeypatch.delenv(memory_rights.AGENT_SHELL_ENV, raising=False)
    monkeypatch.setenv(er.KEYS_ENV, str(tmp_path / "keys"))
    monkeypatch.setenv("DELENTIA_APPROVERS_FILE", str(tmp_path / "no-approvers.json"))
    monkeypatch.delenv(approvals.APPROVERS_ENV, raising=False)
    db = str(tmp_path / "rights.db")
    p = ControlPlanePersistence(db_path=db)
    p.save_memory("a1", "alice", "fact", A_SECRET, {}, 0.8)
    p.save_memory("a2", "alice", "fact", "alice prefers short answers", {}, 0.5)
    p.revoke_memory("a2", "alice", "she changed her mind")
    p.save_memory("b1", "bob", "fact", B_SECRET, {}, 0.5)
    SessionLog(p).record("alice", "find alice's contract with Somchai", "it is in contracts/somchai.md", "llm_finished")
    SessionLog(p).record("bob", "summarise bob's Chiang Mai budget", "15000 baht", "llm_finished")
    PendingActionStore(p).create("alice", "write the reply to Somchai", "delentia_write_repo_file", {"relative_path": "reply_somchai.md", "content": "Dear Somchai"})
    p.append_audit(entity_type="governed_loop_episode_start", entity_id="e1", action="started", actor="alice",
                   changes=audit_text.protect("alice", {"goal": "ask Somchai about the deposit"}, ["goal"]))
    p.append_audit(entity_type="governed_loop_episode_start", entity_id="e2", action="started", actor="bob",
                   changes=audit_text.protect("bob", {"goal": "move bob's Chiang Mai budget"}, ["goal"]))
    return p, tmp_path, db


# ------------------------------------------------------------------ E: export

def test_e1_the_export_holds_every_item_of_the_person(world):
    p, _tmp, _db = world
    data = memory_rights.export_person(p, "alice")
    text = json.dumps(data, ensure_ascii=False)
    states = {m["id"]: m["state"] for m in data["memories"]}
    assert states == {"a1": "live", "a2": "revoked"}                       # revoked memories are included and marked
    assert A_SECRET in text and "contracts/somchai.md" in text           # memory and past answer
    assert "episode_log" in data["tables"] and "pending_actions" in data["tables"]
    assert "Dear Somchai" in text                                        # the waiting approval's arguments
    assert "ask Somchai about the deposit" in text                        # the sealed audit field is opened for its owner
    stored = sqlite3.connect(_db).execute("SELECT changes FROM audit_trail WHERE actor = 'alice'").fetchone()[0]
    assert "ask Somchai about the deposit" not in stored                 # ... while it is sealed on disk


def test_e2_the_export_holds_no_text_of_another_person(world):
    p, _tmp, _db = world
    text = json.dumps(memory_rights.export_person(p, "alice"), ensure_ascii=False)
    for word in ("bob keeps", "Chiang Mai", "15000", "bob's"):
        assert word not in text, word


def test_e3_an_erased_person_exports_as_erased_and_it_does_not_fail(world, monkeypatch):
    p, tmp, _db = world
    pem = tmp / "outside" / "approver.pem"
    public = approvals.generate_approver_key(str(pem))
    monkeypatch.setenv(approvals.APPROVERS_ENV, public)
    signed = er.sign_erase(str(pem), "alice", me.MemoryEventLog(p).head()["hash"])
    er.erase_person(p, "alice", "requested by the person", signed["public_key"], signed["signature"])
    data = memory_rights.export_person(p, "alice")
    text = json.dumps(data, ensure_ascii=False)
    assert data["erased"] is True and "Somchai" not in text
    assert any(row["changes"].get("goal") == audit_text.ERASED for row in data["audit_rows"] if isinstance(row["changes"], dict) and "goal" in row["changes"])


def test_e4_the_command_refuses_in_the_agent_shell_and_the_sandbox_refuses_its_text(world, monkeypatch):
    p, tmp, _db = world
    monkeypatch.setenv(memory_rights.AGENT_SHELL_ENV, "1")
    with pytest.raises(memory_rights.RightsError, match="agent's shell"):
        memory_rights.write_export(p, "alice", str(tmp / "out.json"))
    assert not (tmp / "out.json").exists()
    for command in ("delentia memory export alice --out x.json", "delentia  memory   retention --older-than-days 30 --namespace a --revoke --confirm a",
                    "python -m rct_control_plane.cli memory export bob --out /tmp/b.json"):
        assert sandbox.classify_command_risk(command) == "denied", command


def test_e4_no_agent_tool_exports_or_revokes_by_retention():
    from rct_control_plane import mcp_server
    names = set(getattr(mcp_server.mcp, "_tool_manager")._tools) if hasattr(mcp_server.mcp, "_tool_manager") else set()
    assert names, "the tool list could not be read"
    assert not any("export" in n and ("person" in n or "memory" in n) for n in names)
    assert not any("retention" in n for n in names)


def test_e5_never_overwrites_writes_owner_only_and_audits_the_hash_only(world):
    p, tmp, db = world
    out = tmp / "exports" / "alice.json"
    report = memory_rights.write_export(p, "alice", str(out))
    assert out.exists() and report["counts"]["memories"] == 2
    if os.name != "nt":
        assert (out.stat().st_mode & 0o077) == 0
    with pytest.raises(memory_rights.RightsError, match="already exists"):
        memory_rights.write_export(p, "alice", str(out))
    row = sqlite3.connect(db).execute("SELECT changes FROM audit_trail WHERE entity_type = 'person_data_export'").fetchone()
    assert row and report["sha256"] in row[0] and "Somchai" not in row[0]


def test_e6_the_export_describes_itself(world):
    p, _tmp, _db = world
    data = memory_rights.export_person(p, "alice")
    assert data["schema"] == memory_rights.SCHEMA and data["namespace"] == "alice" and data["generated_at"] and data["delentia_version"]
    assert any("backup" in item for item in data["not_included"]) and any("skills" in item for item in data["not_included"])


def test_e_the_cli_command_writes_the_file(world, monkeypatch):
    from rct_control_plane.cli import cli
    _p, tmp, db = world
    out = tmp / "cli_alice.json"
    result = CliRunner().invoke(cli, ["memory", "export", "alice", "--out", str(out), "--db", db])
    assert result.exit_code == 0, result.output
    assert json.loads(out.read_text(encoding="utf-8"))["namespace"] == "alice"
    monkeypatch.setenv(memory_rights.AGENT_SHELL_ENV, "1")
    refused = CliRunner().invoke(cli, ["memory", "export", "alice", "--out", str(tmp / "again.json"), "--db", db])
    assert refused.exit_code == 1 and not (tmp / "again.json").exists()


# ------------------------------------------------------------------ R: retention

def _age(db: str, memory_id: str, days: int) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    conn = sqlite3.connect(db)
    conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (old, memory_id))
    conn.execute("UPDATE episode_log SET created_at = ? WHERE namespace = 'alice'", (time.time() - days * 86400,))
    conn.commit()
    conn.close()


def test_r1_the_report_counts_old_items_and_changes_nothing(world):
    p, _tmp, db = world
    _age(db, "a1", 400)
    before = open(db, "rb").read()
    report = memory_rights.retention_report(p, 365)
    assert report["people"]["alice"]["live_memories_older"] == 1
    assert report["people"]["alice"]["tables"].get("episode_log") == 1          # seconds since 1970 compared as such
    assert "bob" not in report["people"]                                    # bob's rows are new
    assert open(db, "rb").read() == before
    assert "not erasure" in report["note"]


def test_r2_revoke_is_soft_scoped_to_one_person_and_spares_pinned_rules(world):
    p, _tmp, db = world
    p.save_memory("a3", "alice", "fact", "alice's standing rule", {}, 0.9)
    p.pin_memory("a3", "alice")
    for mid in ("a1", "a3", "b1"):
        conn = sqlite3.connect(db)
        conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", ((datetime.now(timezone.utc) - timedelta(days=500)).isoformat(), mid))
        conn.commit()
        conn.close()
    out = memory_rights.retention_revoke(p, "alice", 365)
    assert out["revoked"] == 1 and out["pinned_kept"] == 1 and "not erasure" in out["note"]
    rows = dict(sqlite3.connect(db).execute("SELECT id, revoked_reason FROM memories").fetchall())
    assert rows["a1"] == "retention: older than 365 days" and rows["a3"] is None and rows["b1"] is None
    assert sqlite3.connect(db).execute("SELECT content FROM memories WHERE id = 'a1'").fetchone()[0] == A_SECRET     # still on disk (Zero-Delete)
    assert memory_rights.retention_revoke(p, "alice", 365, include_pinned=True)["revoked"] == 1


@pytest.mark.parametrize("bad", [0, -3, 1.5, "30", True])
def test_r5_the_period_must_be_whole_days(world, bad):
    p, _tmp, _db = world
    with pytest.raises(memory_rights.RightsError):
        memory_rights.retention_report(p, bad)


def test_r4_revoke_needs_confirmation_and_refuses_in_the_agent_shell(world, monkeypatch):
    from rct_control_plane.cli import cli
    _p, _tmp, db = world
    no_confirm = CliRunner().invoke(cli, ["memory", "retention", "--older-than-days", "30", "--namespace", "alice", "--revoke", "--db", db])
    assert no_confirm.exit_code == 1
    monkeypatch.setenv(memory_rights.AGENT_SHELL_ENV, "1")
    refused = CliRunner().invoke(cli, ["memory", "retention", "--older-than-days", "30", "--db", db])
    assert refused.exit_code == 1


# ------------------------------------------------------------------ C: crawl and browse addresses

class _Counter(BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self):                                         # noqa: N802
        if not self.path.startswith("/robots.txt"):          # the crawler asks for robots.txt first (it honours it); count page requests only
            _Counter.hits += 1
        body = b"<html><body>hello</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):                                # noqa: D401
        pass


@pytest.fixture
def counter():
    server = HTTPServer(("127.0.0.1", 0), _Counter)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _Counter.hits = 0
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _strict_policy(monkeypatch, pii="block"):
    from core.regional_adapter.sovereignty import SovereigntyPolicy
    from rct_control_plane import residency
    monkeypatch.setattr(residency, "load_policy", lambda: SovereigntyPolicy(home_region="TH", allow_cross_border=False, pii_policy=pii))


def test_c1_a_cross_border_address_is_refused_before_any_request(monkeypatch):
    from rct_control_plane import mcp_server
    _strict_policy(monkeypatch)
    out = run(mcp_server.delentia_crawl_url("https://example.com/page"))
    assert out["refused_by"] == "sovereignty_policy"
    browsed = run(mcp_server.delentia_browse_page("https://example.com/page"))
    assert browsed["refused_by"] == "sovereignty_policy"


def test_c2_an_address_the_policy_would_redact_is_not_opened(monkeypatch):
    from core.regional_adapter.sovereignty import SovereigntyPolicy
    from rct_control_plane import mcp_server, residency
    monkeypatch.setattr(residency, "load_policy", lambda: SovereigntyPolicy(home_region="TH", allow_cross_border=True, pii_policy="redact"))
    out = run(mcp_server.delentia_crawl_url("https://example.com/lookup?email=alice@example.com"))
    assert out["refused_by"] == "sovereignty_policy" and "redact" in out["error"]


def test_c3_without_a_policy_nothing_changes(counter, monkeypatch):
    from rct_control_plane import mcp_server, residency
    monkeypatch.setattr(residency, "load_policy", lambda: None)
    monkeypatch.setenv(url_safety.ALLOW_PRIVATE_ENV, "1")
    out = run(mcp_server.delentia_crawl_url(counter + "/"))
    assert out.get("status_code") == 200 and _Counter.hits == 1


def test_c4_an_allowed_local_address_is_local_not_cross_border(counter, monkeypatch):
    from rct_control_plane import mcp_server
    _strict_policy(monkeypatch)
    monkeypatch.setenv(url_safety.ALLOW_PRIVATE_ENV, "1")
    out = run(mcp_server.delentia_crawl_url(counter + "/"))
    assert out.get("status_code") == 200 and _Counter.hits == 1
