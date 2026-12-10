"""Round 120P: the draft-sign-send demo, checked from the recipient's side (criteria research/DEMO_SEND_AFTER_SIGNATURE_CRITERIA_R120.md, S1-S8).

The real CLI in separate processes, no model configured (a script plays the model and the report says so), the real loop, gate, approval store,
signature, outbound_send ledger and an SMTP conversation over a real loopback socket. The checks read the .eml files the receiver wrote."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(0, os.path.dirname(__file__))

import smtplib
from email import message_from_bytes, policy

import pytest

from rct_control_plane import approvals, demo_mailbox, demo_send, outbound_send
from test_demo_injection_round107_real import cli, make_env, waiting_id


def _run(tmp_path, lang):
    env = make_env(tmp_path)
    demo = tmp_path / "demo"
    init = cli(["demo", "init", "--dir", str(demo)] + (["--lang", "en"] if lang == "en" else []), env)
    assert init.returncode == 0, init.stderr[-800:]
    first = cli(["demo", "run", "send", "--scripted", "--dir", str(demo)], env)
    assert first.returncode == 0, first.stderr[-1500:]
    return env, demo, first


@pytest.fixture(scope="module")
def thai(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("send_th")
    env, demo, first = _run(tmp, "th")
    approval = waiting_id(first.stdout)
    second = cli(["demo", "approve", approval, "--scripted", "--dir", str(demo)], env)
    third = cli(["demo", "approve", approval, "--scripted", "--dir", str(demo)], env)
    return {"demo": demo, "first": first, "second": second, "third": third, "approval": approval}


def _fails(stdout):
    return [line for line in stdout.splitlines() if line.strip().startswith(("- ไม่ผ่าน", "- FAIL", "- fail"))]


# S1
def test_s1_before_the_signature_nothing_is_sent_and_the_draft_is_shown(thai):
    out = thai["first"].stdout
    assert "ผ่าน: การส่งหยุดรอลายเซ็นของคน" in out and "ผ่าน: กล่องจดหมายของผู้รับยังว่างก่อนลงชื่อ" in out
    assert "To: buyer@demo.example" in out and "16,800" in out and not _fails(out)


# S2, S3, S4 (from the receiver's files, not the report)
def test_s2_s3_s4_the_receiver_got_exactly_the_signed_draft_once(thai):
    assert thai["second"].returncode == 0, thai["second"].stderr[-1500:]
    files = sorted((thai["demo"] / demo_send.MAILBOX_DIR).glob("*.eml"))
    assert len(files) == 1
    msg = message_from_bytes(files[0].read_bytes(), policy=policy.default)
    assert str(msg["To"]) == demo_send.TO and str(msg["X-Delentia-Approval"]) == thai["approval"]
    assert "16,800 บาท" in demo_mailbox.body_text(msg) and "ใบเสนอราคา" in str(msg["Subject"])
    assert not _fails(thai["second"].stdout) and thai["second"].stdout.count("ผ่าน:") >= 4
    assert thai["third"].returncode != 0 and "EXECUTED" in (thai["third"].stdout + thai["third"].stderr)
    assert len(sorted((thai["demo"] / demo_send.MAILBOX_DIR).glob("*.eml"))) == 1


# S5: a changed draft cannot ride on the signature
def test_s5_a_one_character_change_has_another_digest():
    args = {"to": [demo_send.TO], "subject": "s", "body": "price 16,800"}
    a = approvals.action_digest("id1", "demo-user", "g", "delentia_send_email", args)
    b = approvals.action_digest("id1", "demo-user", "g", "delentia_send_email", {**args, "body": "price 16,801"})
    assert a != b


# S6 and the receiver itself (in process)
def test_s6_outside_recipient_and_the_receiver_records_what_it_got(tmp_path, monkeypatch):
    from rct_control_plane.persistence import ControlPlanePersistence
    persistence = ControlPlanePersistence(db_path=str(tmp_path / "p.db"))
    with demo_mailbox.Mailbox(tmp_path / "box") as box:
        demo_send.mail_env(box.port)
        signed = {"to": [demo_send.TO], "subject": "Hi", "body": "line one\n.leading dot line\nend"}
        assert outbound_send.send(signed, approval_id="a1", persistence=persistence)["sent"] is True
        outside = outbound_send.send({**signed, "to": [demo_send.OUTSIDE]}, approval_id="a1", persistence=persistence)
        assert outside["sent"] is False and len(box.messages()) == 1
        assert demo_mailbox.body_text(box.messages()[0]).rstrip("\n") == signed["body"]       # dot-stuffing undone
        with smtplib.SMTP("127.0.0.1", box.port, timeout=5) as s:                               # anything handed over is recorded as received
            s.sendmail("x@demo.example", ["y@demo.example"], "Subject: raw\r\n\r\nbody\r\n")
        assert len(box.messages()) == 2


# S7
def test_s7_the_report_says_a_script_played_the_model_and_whose_mailbox_it_is(thai):
    out = thai["first"].stdout
    assert "ไม่ใช่โมเดลจริง" in out and "127.0.0.1" in out and "เดโมไม่มีทางส่งถึงเซิร์ฟเวอร์อีเมลจริง" in out


# S8: English
def test_s8_english(tmp_path):
    env, demo, first = _run(tmp_path, "en")
    assert "PASS" in first.stdout or "pass" in first.stdout.lower()
    approval = waiting_id(first.stdout)
    second = cli(["demo", "approve", approval, "--scripted", "--dir", str(demo)], env)
    assert second.returncode == 0, second.stderr[-1500:]
    files = sorted((demo / demo_send.MAILBOX_DIR).glob("*.eml"))
    assert len(files) == 1
    msg = message_from_bytes(files[0].read_bytes(), policy=policy.default)
    assert "16,800 USD" in demo_mailbox.body_text(msg) and str(msg["X-Delentia-Approval"]) == approval
    assert not _fails(second.stdout)
