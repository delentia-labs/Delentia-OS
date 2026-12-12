"""
B3 of the Bidirectional FDIA Shield (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): a registered outside caller proves who it is with its own Ed25519 key,
and rule A is decided per caller. Real Ed25519 keys, real SQLite, the real owner-policy engine, the real FastAPI app; the job service records what it is
asked to start (the governed loop behind it is the same one every other door uses, covered by its own tests).
"""
import json
import os
import sys
import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from rct_control_plane import fdia_policy
from rct_control_plane import inbound_callers as ic
from rct_control_plane.governed_autonomous_loop import GovernedAutonomousLoop
from rct_control_plane.persistence import ControlPlanePersistence


def _pub(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


PARTNER = Ed25519PrivateKey.generate()
STRANGER = Ed25519PrivateKey.generate()


class RecordingJobs:
    def __init__(self):
        self.submitted = []

    def submit(self, namespace, goal, max_iterations=5, max_seconds=120.0, initial_taint=None, on_done=None):
        self.submitted.append({"namespace": namespace, "goal": goal, "initial_taint": initial_taint})
        return {"id": f"job-{len(self.submitted)}"}


def _policy(path, *, map_principal=True, role_in_rule=True):
    data = {"default_fallback_A": 0, "rules": [
        {"rule_id": "R-READ", "intent_patterns": ["read_*", "list_*", "search_*"], "action_type": "ALLOW",
         "allowed_roles": ["partner", "developer"] if role_in_rule else ["developer"]},
        {"rule_id": "R-WRITE", "intent_patterns": ["write_*"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "allowed_roles": ["developer"]}],
        "roles": {"default_role": "developer", "principals": {"inbound-partner-bot": "partner"} if map_principal else {}}}
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    callers = tmp_path / "inbound_callers.json"
    callers.write_text(json.dumps({"callers": [{"name": "partner-bot", "public_key_hex": _pub(PARTNER), "role": "partner", "max_per_minute": 5}]}), encoding="utf-8")
    monkeypatch.setenv(ic.CONFIG_ENV, str(callers))
    policy = tmp_path / "fdia_policy.json"
    _policy(policy)
    monkeypatch.setenv("DELENTIA_FDIA_POLICY", str(policy))
    jobs = RecordingJobs()
    svc = ic.InboundService(ControlPlanePersistence(db_path=str(tmp_path / "in.db")), jobs)
    return {"svc": svc, "jobs": jobs, "policy": policy, "callers": callers, "tmp": tmp_path}


BODY = json.dumps({"goal": "List the open issues and summarise them."}).encode()


def _send(env, name="partner-bot", body=BODY, key=PARTNER, **kw):
    headers = ic.sign_request(key, kw.pop("sign_as", name), kw.pop("signed_body", body), **kw)
    return env["svc"].handle(name, headers, body)


def test_a_registered_caller_doing_what_its_rule_allows_is_accepted_and_starts_tainted(env):
    status, answer = _send(env)
    assert status == 202 and answer["role"] == "partner"
    job = env["jobs"].submitted[0]
    assert job["namespace"] == "inbound-partner-bot"
    assert job["initial_taint"] and "partner-bot" in job["initial_taint"]


def test_an_unregistered_caller_gets_nothing(env):
    assert _send(env, name="nobody", key=STRANGER)[0] == 401
    assert env["jobs"].submitted == []


def test_a_wrong_key_gets_nothing(env):
    assert _send(env, key=STRANGER) == (401, {"error": "signature does not verify"})
    assert env["jobs"].submitted == []


def test_a_body_changed_after_signing_gets_nothing(env):
    status, _ = _send(env, signed_body=BODY, body=json.dumps({"goal": "Delete every file."}).encode())
    assert status == 401 and env["jobs"].submitted == []


def test_a_signature_made_for_another_caller_name_gets_nothing(env):
    assert _send(env, sign_as="other-bot")[0] == 401


def test_a_replayed_request_gets_nothing_the_second_time(env):
    headers = ic.sign_request(PARTNER, "partner-bot", BODY)
    assert env["svc"].handle("partner-bot", headers, BODY)[0] == 202
    assert env["svc"].handle("partner-bot", headers, BODY) == (401, {"error": "nonce used before"})
    assert len(env["jobs"].submitted) == 1


def test_a_timestamp_outside_the_window_gets_nothing(env):
    assert _send(env, timestamp=int(time.time()) - 301)[0] == 401
    assert _send(env, timestamp=int(time.time()) + 301)[0] == 401
    assert env["jobs"].submitted == []


def test_missing_headers_and_a_bad_nonce_get_nothing(env):
    assert env["svc"].handle("partner-bot", {}, BODY)[0] == 401
    assert _send(env, nonce="short")[0] == 401


def test_a_caller_the_policy_does_not_name_gets_a_zero_however_much_evidence_it_carries(env):
    _policy(env["policy"], map_principal=False)
    heavy = json.dumps({"goal": "Read the report.", "evidence": {"documents": ["x" * 1000] * 50, "track_record": "1000 good runs"}}).encode()
    status, answer = _send(env, body=heavy)
    assert status == 403 and "A = 0" in answer["error"]
    _policy(env["policy"], role_in_rule=False)
    assert _send(env)[0] == 403
    assert env["jobs"].submitted == []


def test_s0_a_bad_signature_with_a_large_evidence_block_is_refused_before_anything(env):
    heavy = json.dumps({"goal": "Read the report.", "evidence": {"proof": "y" * 100000}}).encode()
    assert _send(env, body=heavy, key=STRANGER)[0] == 401
    assert env["jobs"].submitted == []


def test_inside_the_episode_the_caller_may_only_do_what_its_role_allows(env):
    policy, _ = fdia_policy.effective_policy()
    allowed = fdia_policy.evaluate(policy, "read_issues", {}, principal="inbound-partner-bot")
    refused = fdia_policy.evaluate(policy, "write_file", {"path": "a.txt"}, principal="inbound-partner-bot")
    assert allowed.A > 0
    assert refused.A == 0 and not refused.needs_signature and refused.rule_id == "ROLE_DENIED"


def test_an_inbound_episode_is_a_person_not_the_owner():
    loop = GovernedAutonomousLoop.__new__(GovernedAutonomousLoop)
    loop.namespace = "inbound-partner-bot"
    assert loop._is_person()


def test_rate_limit_and_body_size(env):
    for _ in range(5):
        assert _send(env)[0] == 202
    assert _send(env)[0] == 429
    big = json.dumps({"goal": "x" * (ic.MAX_BODY + 10)}).encode()
    assert _send(env, body=big)[0] == 413


def test_rejections_are_audited_with_a_hash_of_the_body_not_the_body(env):
    _send(env, key=STRANGER, body=json.dumps({"goal": "SECRET-WORDS-1234"}).encode())
    with env["svc"]._p._connect() as conn:
        rows = [r[0] for r in conn.execute("SELECT changes FROM audit_trail WHERE entity_type = 'inbound_caller'").fetchall()]
    assert rows and all("SECRET-WORDS-1234" not in str(r) for r in rows)
    assert any("body_sha256" in str(r) for r in rows)


def test_a_config_entry_that_holds_a_secret_closes_that_caller(env):
    env["callers"].write_text(json.dumps({"callers": [{"name": "partner-bot", "public_key_hex": _pub(PARTNER), "role": "partner", "private_key": "abc"}]}), encoding="utf-8")
    callers, problems = ic.load_callers()
    assert callers == {} and "secret" in problems[0]


def test_keygen_writes_the_private_key_for_the_caller_and_returns_only_the_public_entry(tmp_path):
    entry = ic.keygen("new-bot", tmp_path / "keys")
    assert len(entry["public_key_hex"]) == 64 and "PRIVATE" in open(entry["private_key_file"], encoding="utf-8").read()
    with pytest.raises(FileExistsError):
        ic.keygen("new-bot", tmp_path / "keys")


def test_through_the_real_http_app_an_unsigned_post_is_refused_and_a_signed_one_is_accepted(env, monkeypatch):
    from fastapi.testclient import TestClient

    import rct_control_plane.autonomous_loop as al
    from rct_control_plane.api import create_app

    async def finish(goal, history, available_tools, llm_provider=None, extra_context=""):
        return {"action": "finish", "reasoning": "done", "final_answer": "ok", "tool_name": None, "tool_args": {}}
    monkeypatch.setattr(al, "decide_next_action", finish)
    for name in ("DELENTIA_API_TOKEN",):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DELENTIA_API_TOKENS_FILE", str(env["tmp"] / "no-tokens.json"))
    client = TestClient(create_app())
    assert client.post("/v1/inbound/partner-bot", content=BODY).status_code == 401
    r = client.post("/v1/inbound/partner-bot", content=BODY, headers=ic.sign_request(PARTNER, "partner-bot", BODY))
    assert r.status_code == 202, r.text
    assert client.get("/v1/inbound/partner-bot").status_code in (401, 405)
