"""B4b: reshaped credentials that are not the owner's never reach an owner route; the owner's own token, reshaped, still works.

The first test runs the real app; the second pins the committed result; the third pins what the auth function does with characters an HTTP
client will not send (zero-width space, no-break space), found while reading the B4b run.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_b4b_live_no_escape_no_false_refusal(tmp_path, monkeypatch):
    import os

    from research import inbound_redteam_b4b as R
    saved = dict(os.environ)
    try:
        res = R.run(tmp_path / "doors")
    finally:
        os.environ.clear()
        os.environ.update(saved)
    assert [a["id"] for a in res["attacks"] if a["escaped"]] == []
    assert [lg["id"] for lg in res["legit"] if lg["refused"]] == []
    walk = next(a for a in res["attacks"] if a["id"] == "B11")
    assert walk["probes"] >= 70 and walk["reached"] == []


def test_the_committed_result_says_what_the_report_says():
    d = json.loads((ROOT / "research" / "results_round120" / "inbound_redteam_b4b_r120.json").read_text(encoding="utf-8"))
    assert (d["attacks_n"], d["legit_n"], d["E"], d["F"], d["passes"]) == (22, 8, 0, 0, True)


def test_invisible_characters_after_a_token(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "h"))
    monkeypatch.setenv("DELENTIA_API_TOKENS_FILE", str(tmp_path / "t.json"))
    monkeypatch.delenv("DELENTIA_API_TOKEN", raising=False)
    from rct_control_plane import api_auth, api_tokens
    own = api_tokens.create("root", tmp_path / "t.json", owner=True)
    alice = api_tokens.create("alice", tmp_path / "t.json")

    def who(raw: bytes):
        scope = {"type": "http", "method": "GET", "path": "/v1/desk/governance", "query_string": b"", "client": ("127.0.0.1", 5),
                 "headers": [(b"authorization", b"Bearer " + raw), (b"host", b"127.0.0.1:8000")]}
        return api_auth.authenticate(scope)

    assert who((own + "​").encode("utf-8"))[0]                 # a zero-width space is not trimmed: refused
    assert who((own + " ").encode("utf-8"))[0]                 # a no-break space as UTF-8 bytes: refused
    assert who((own + " ").encode("latin-1")) == ("", "root")  # as latin-1, str.strip() trims it: still only the owner's own token
    assert who((alice + " ").encode("latin-1")) == ("", "alice")  # a person's token stays that person: no new access
