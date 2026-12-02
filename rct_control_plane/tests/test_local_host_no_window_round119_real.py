"""
Round 119: the host's server starts with no console window on Windows.

Found on the owner's PC: a blank black window appeared at every logon and came back when closed. The supervisor runs detached (no console), so the
`delentia serve` it started got a NEW console window; closing it killed the server (exit 0xC000013A in restarts.jsonl) and the supervisor started it
again in another window. These tests pin the fix: the server is started with CREATE_NO_WINDOW on Windows and with no flag elsewhere.
"""
import os
import sys
import subprocess

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts")))

import local_host as lh


def test_the_flag_is_no_window_on_windows_and_nothing_elsewhere(monkeypatch):
    monkeypatch.setattr(lh.os, "name", "nt")
    assert lh.server_creationflags() == getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) == 0x08000000
    monkeypatch.setattr(lh.os, "name", "posix")
    assert lh.server_creationflags() == 0


def test_the_supervisor_starts_the_server_with_that_flag(tmp_path, monkeypatch):
    lh.init(tmp_path / "host", "ollama", "qwen3:8b", None, None, None, 8123, 0.0, 0.0, 0)
    seen = []

    class FakeServer:
        pid = 4242
        returncode = 0

        def poll(self):
            (tmp_path / "host" / "STOP").write_text("stop", encoding="utf-8")       # end the loop after the first start
            return 0

    def fake_popen(cmd, **kwargs):
        seen.append(kwargs)
        return FakeServer()

    # Do NOT fake os.name here: on Linux, os.name = "nt" makes pathlib build WindowsPath objects inside supervise() and it fails
    # (found by CI on Python 3.10-3.12). The flag itself is pinned by the test above; this one checks that supervise passes it.
    monkeypatch.setattr(lh, "server_creationflags", lambda: 0x08000000)
    monkeypatch.setattr(lh.subprocess, "Popen", fake_popen)
    assert lh.supervise(tmp_path / "host") == 0
    assert len(seen) == 1 and seen[0]["creationflags"] == 0x08000000
