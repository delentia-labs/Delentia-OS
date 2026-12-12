"""Round 120P DS6: mail settings and the outbound ledger in the Desk (criteria research/DESK_MAIL_DS6_CRITERIA_R120.md, M1-M8).
Real files, the real sealing of secret_store, the real backup and read-tool block lists, the real FastAPI app."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import json
import sqlite3

import pytest

from rct_control_plane import api_auth, mail_settings, outbound_send, secret_paths
from rct_control_plane.persistence import ControlPlanePersistence

PW = "pw-must-never-show-9f3a7c"
GOOD = {"address": "agent@example.com", "smtp_host": "smtp.example.com", "smtp_port": 587, "starttls": True, "allowed": ["ana@example.org", "@example.net"]}
NAMES = list(mail_settings.ENV.values()) + [mail_settings.PASSWORD_ENV]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("DELENTIA_HOME", str(tmp_path / "home"))
    for n in NAMES:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(mail_settings, "_applied", set())
    yield tmp_path / "home"
    for n in NAMES:
        os.environ.pop(n, None)


# M1 + M5 + M4
def test_m1_m5_saved_settings_and_password_make_sending_ready_and_the_password_never_shows(home):
    assert mail_settings.view()["ready"] is False
    mail_settings.save(GOOD)
    mail_settings.save_password(PW)
    view = mail_settings.view()
    assert view["ready"] is True and outbound_send.ready() is None and view["password_saved"] is True
    assert os.environ["DELENTIA_EMAIL_SMTP_STARTTLS"] == "1" and os.environ["DELENTIA_SEND_ALLOWED_RECIPIENTS"] == "ana@example.org,@example.net"
    assert PW not in json.dumps(view) and PW not in mail_settings.settings_path().read_text(encoding="utf-8")
    assert PW.encode() not in mail_settings.password_path().read_bytes() or sys.platform != "win32"      # DPAPI on Windows: not even the bytes


def test_m4_a_variable_set_from_outside_is_not_overwritten(monkeypatch):
    monkeypatch.setenv("DELENTIA_EMAIL_SMTP_HOST", "outside.example.com")
    mail_settings.save(GOOD)
    assert os.environ["DELENTIA_EMAIL_SMTP_HOST"] == "outside.example.com"
    assert "DELENTIA_EMAIL_SMTP_HOST" in mail_settings.view()["from_environment"]
    mail_settings.save({**GOOD, "smtp_port": 2525})                       # what the Desk set itself can change again
    assert os.environ["DELENTIA_EMAIL_SMTP_PORT"] == "2525"


def test_m4_a_new_process_loads_what_was_saved(monkeypatch):
    mail_settings.save(GOOD)
    mail_settings.save_password(PW)
    for n in NAMES:
        os.environ.pop(n, None)
    monkeypatch.setattr(mail_settings, "_applied", set())
    loaded = mail_settings.apply_to_environment()
    assert set(loaded) >= {"DELENTIA_EMAIL_ADDRESS", "DELENTIA_EMAIL_SMTP_HOST", "DELENTIA_EMAIL_PASSWORD"} and os.environ["DELENTIA_EMAIL_PASSWORD"] == PW


def test_forget_removes_the_saved_password():
    mail_settings.save_password(PW)
    assert mail_settings.forget_password() is True and not mail_settings.password_path().exists()
    assert "DELENTIA_EMAIL_PASSWORD" not in os.environ and mail_settings.forget_password() is False


# M2
def test_m2_the_password_file_is_not_in_a_backup_and_not_readable_by_the_agent(home, tmp_path):
    # a fresh data home holds nothing to back up (a CI runner has no database): put one real
    # database there, so the backup has something to hold beside the password it must leave out
    import sqlite3
    mail_settings._home().mkdir(parents=True, exist_ok=True)
    sqlite3.connect(str(mail_settings._home() / "agentic.db")).close()
    mail_settings.save_password(PW)
    assert secret_paths.blocked_reason(str(mail_settings.password_path()))
    assert secret_paths.blocked_reason("keys/mail_password.dat")
    from rct_control_plane import backup
    for include_keys in (False, True):
        out = tmp_path / f"b{int(include_keys)}.zip"
        backup.create_backup(str(out), include_keys=include_keys)
        import zipfile
        with zipfile.ZipFile(out) as z:
            assert not any(n.lower().endswith("mail_password.dat") for n in z.namelist())


# M3
@pytest.mark.parametrize("bad", [
    {**GOOD, "address": "not-an-address"}, {**GOOD, "smtp_host": "https://smtp.example.com"}, {**GOOD, "smtp_host": "smtp.example.com/x"},
    {**GOOD, "smtp_host": "a b"}, {**GOOD, "smtp_port": 0}, {**GOOD, "smtp_port": 70000}, {**GOOD, "smtp_port": "x"},
    {**GOOD, "allowed": ["no-at-sign"]}, {**GOOD, "allowed": [f"u{i}@example.org" for i in range(51)]},
])
def test_m3_invalid_input_is_refused_and_nothing_is_saved(bad):
    with pytest.raises(mail_settings.MailSettingsError):
        mail_settings.save(bad)
    assert not mail_settings.settings_path().exists()


@pytest.mark.parametrize("bad", ["", "a\nb", "x" * 2000])
def test_m3_bad_password_refused(bad):
    with pytest.raises(mail_settings.MailSettingsError):
        mail_settings.save_password(bad)


# M7
def test_m7_the_ledger_lists_what_was_sent_without_subject_or_body(tmp_path, monkeypatch):
    p = ControlPlanePersistence(db_path=str(tmp_path / "l.db"))
    mail_settings.save({**GOOD, "smtp_host": "127.0.0.1", "smtp_port": 2525, "starttls": False})
    mail_settings.save_password(PW)

    class Fake:
        def login(self, *a): pass
        def send_message(self, m): pass
        def quit(self): pass
    r = outbound_send.send({"to": ["ana@example.org"], "subject": "Secret subject", "body": "Secret body"}, approval_id="ap1", persistence=p, smtp_factory=Fake)
    assert r["sent"] is True
    rows = outbound_send.ledger(p)
    assert len(rows) == 1 and rows[0]["to"] == ["ana@example.org"] and rows[0]["status"] == "sent" and rows[0]["approval_id"] == "ap1"
    assert "Secret" not in json.dumps(rows)


# M6 + M8 + M1 through the real app
def test_m6_m8_routes_owner_only_audited_and_never_return_the_password(home):
    for path in ("/v1/desk/mail", "/v1/desk/mail/password", "/v1/desk/mail/password/forget"):
        assert not any(path.startswith(r) if prefix else r == path for r, _m, prefix in api_auth.PERSON_ROUTES)
    from fastapi.testclient import TestClient
    from rct_control_plane.api import app
    with TestClient(app) as client:
        assert client.post("/v1/desk/mail", json={**GOOD, "smtp_port": 0}).status_code == 400
        saved = client.post("/v1/desk/mail", json=GOOD)
        assert saved.status_code == 200 and saved.json()["settings"]["smtp_host"] == "smtp.example.com"
        pw = client.post("/v1/desk/mail/password", json={"password": PW})
        assert pw.status_code == 200 and pw.json()["password_saved"] is True
        got = client.get("/v1/desk/mail").json()
        assert got["ready"] is True and "ledger" in got
        for body in (saved.text, pw.text, json.dumps(got)):
            assert PW not in body
        assert client.post("/v1/desk/mail/password/forget").json()["password_saved"] is False
        from rct_control_plane.mcp_server import _kernel
        with sqlite3.connect(_kernel._persistence.db_path) as conn:
            rows = conn.execute("SELECT action, changes FROM audit_trail WHERE entity_type='mail_settings' ORDER BY id").fetchall()
    actions = [r[0] for r in rows]
    assert actions[-3:] == ["saved", "password_saved", "password_forgotten"]
    assert all(PW not in str(r[1]) for r in rows)
