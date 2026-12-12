"""Send a message after a person signed it (Round 120O; criteria in research/SEND_AFTER_SIGNATURE_CRITERIA_R120.md).

The owner's decision of 2026-12-09: draft -> a human reviews and signs -> the system sends (the human does not have to send it).

- The model's call `delentia_send_email` only drafts: the governed loop always turns it into a pending approval, and the MCP tool itself never connects.
- `send()` is called only from the loop's approved path, with the approval id. The approval digest covers the arguments, so what is sent is what was signed.
- At most once: a ledger row is written BEFORE the SMTP call. A key already sent is not sent again; a key left "sending" by a crash is not resent (its result is unknown).
- Fail closed on missing settings, a malformed address, a header with a line break, too many recipients, a body too long, or a recipient outside the optional allowlist.
- The ledger and the returned result hold the recipients and SHA-256 of the subject and body, never the body.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import smtplib
import time
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional

TOOL = "delentia_send_email"
MAX_RECIPIENTS = 10
MAX_SUBJECT = 200
MAX_BODY = 20_000
ALLOW_ENV = "DELENTIA_SEND_ALLOWED_RECIPIENTS"

# One address: a local part and a domain with a dot, no spaces, no angle brackets, no line breaks; bounded so a long string cannot make it slow.
_ADDRESS = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS outbound_messages (
    key           TEXT PRIMARY KEY,
    approval_id   TEXT NOT NULL,
    channel       TEXT NOT NULL,
    recipients    TEXT NOT NULL,
    subject_sha   TEXT NOT NULL,
    body_sha      TEXT NOT NULL,
    status        TEXT NOT NULL,
    message_id    TEXT,
    created_at    REAL NOT NULL,
    sent_at       REAL,
    error         TEXT
);
"""


class SendRefused(ValueError):
    """The message was not sent; the text says why."""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def normalise(args: Dict[str, Any]) -> Dict[str, Any]:
    """The draft in a fixed shape, or SendRefused. Used both when drafting and when sending, so what is checked is what is signed."""
    if not isinstance(args, dict):
        raise SendRefused("the draft must be an object with to, subject and body")
    to = args.get("to")
    recipients: List[str] = [to] if isinstance(to, str) else list(to) if isinstance(to, (list, tuple)) else []
    recipients = [str(r).strip() for r in recipients if str(r).strip()]
    if not recipients:
        raise SendRefused("no recipient")
    if len(recipients) > MAX_RECIPIENTS:
        raise SendRefused(f"more than {MAX_RECIPIENTS} recipients")
    for r in recipients:
        if len(r) > 254 or not _ADDRESS.fullmatch(r):
            raise SendRefused(f"not an email address: {r[:80]!r}")
    subject = str(args.get("subject") or "")
    body = str(args.get("body") or "")
    if "\r" in subject or "\n" in subject:
        raise SendRefused("the subject contains a line break")
    if len(subject) > MAX_SUBJECT:
        raise SendRefused(f"the subject is longer than {MAX_SUBJECT} characters")
    if not body.strip():
        raise SendRefused("the body is empty")
    if len(body) > MAX_BODY:
        raise SendRefused(f"the body is longer than {MAX_BODY} characters")
    return {"to": recipients, "subject": subject, "body": body}


def allowed(recipient: str) -> bool:
    """With DELENTIA_SEND_ALLOWED_RECIPIENTS unset every address may be signed for; set, only the listed addresses or @domains."""
    raw = _env(ALLOW_ENV)
    if not raw:
        return True
    r = recipient.lower()
    for entry in (e.strip().lower() for e in raw.split(",") if e.strip()):
        if entry.startswith("@") and r.endswith(entry):
            return True
        if r == entry:
            return True
    return False


def draft(args: Dict[str, Any]) -> Dict[str, Any]:
    """What the MCP tool returns: the checked draft and the fact that nothing was sent."""
    try:
        d = normalise(args)
    except SendRefused as exc:
        return {"sent": False, "error": str(exc)}
    outside = [r for r in d["to"] if not allowed(r)]
    return {"sent": False, "needs_signature": True, "draft": {"to": d["to"], "subject": d["subject"], "body_chars": len(d["body"])},
            "not_allowed": outside, "note": "Nothing was sent. A person signs this exact draft in the Desk; the system sends it after the signature."}


def ready() -> Optional[str]:
    """None when the mail settings are complete; otherwise what is missing."""
    missing = [n for n in ("DELENTIA_EMAIL_ADDRESS", "DELENTIA_EMAIL_PASSWORD", "DELENTIA_EMAIL_SMTP_HOST") if not _env(n)]
    return f"mail is not set up: {', '.join(missing)} not set" if missing else None


def _plaintext_allowed(host: str) -> bool:
    return _env("DELENTIA_EMAIL_ALLOW_PLAINTEXT") == "1" and host in ("127.0.0.1", "localhost", "::1")


def _default_smtp() -> Any:
    host = _env("DELENTIA_EMAIL_SMTP_HOST")
    if _plaintext_allowed(host):
        return smtplib.SMTP(host, int(_env("DELENTIA_EMAIL_SMTP_PORT", "25")), timeout=30)
    if _env("DELENTIA_EMAIL_SMTP_STARTTLS") == "1":
        server = smtplib.SMTP(host, int(_env("DELENTIA_EMAIL_SMTP_PORT", "587")), timeout=30)
        server.starttls()
        return server
    return smtplib.SMTP_SSL(host, int(_env("DELENTIA_EMAIL_SMTP_PORT", "465")), timeout=30)


def key_for(approval_id: str, d: Dict[str, Any]) -> str:
    return _sha(approval_id + "\n" + json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def _summary(d: Dict[str, Any], **extra: Any) -> Dict[str, Any]:
    return {"to": d["to"], "subject_sha256": _sha(d["subject"]), "body_sha256": _sha(d["body"]), **extra}


def send(args: Dict[str, Any], *, approval_id: str, persistence: Any, smtp_factory: Optional[Callable[[], Any]] = None,
         now: Optional[Callable[[], float]] = None) -> Dict[str, Any]:
    """Send the signed draft once. Called only by the governed loop after a valid signature. Never raises for a refusal: returns sent false and why."""
    clock = now or time.time
    if not approval_id:
        return {"sent": False, "error": "sending needs the id of a signed approval"}
    try:
        d = normalise(args)
    except SendRefused as exc:
        return {"sent": False, "error": str(exc)}
    outside = [r for r in d["to"] if not allowed(r)]
    if outside:
        return {"sent": False, "error": f"not on {ALLOW_ENV}: {', '.join(outside)}"}
    problem = ready()
    if problem:
        return {"sent": False, "error": problem}
    key = key_for(approval_id, d)
    message_id = f"<{key[:32]}@delentia.local>"
    with persistence._connect() as conn:
        conn.executescript(SCHEMA)
        row = conn.execute("SELECT status, message_id, sent_at FROM outbound_messages WHERE key = ?", (key,)).fetchone()
        if row is not None:
            status, mid, sent_at = row[0], row[1], row[2]
            if status == "sent":
                return _summary(d, sent=True, already_sent=True, message_id=mid, sent_at=sent_at)
            if status == "sending":
                return _summary(d, sent=None, unknown=True, message_id=mid,
                                error="a send of this signed message was started and its result is unknown; check the mailbox before signing it again")
            # a refused or failed earlier attempt: try again under the same key
            conn.execute("UPDATE outbound_messages SET status = 'sending', error = NULL WHERE key = ?", (key,))
        else:
            conn.execute("INSERT INTO outbound_messages (key, approval_id, channel, recipients, subject_sha, body_sha, status, message_id, created_at) "
                         "VALUES (?, ?, 'email', ?, ?, ?, 'sending', ?, ?)",
                         (key, approval_id, json.dumps(d["to"]), _sha(d["subject"]), _sha(d["body"]), message_id, clock()))
    msg = EmailMessage()
    msg["From"] = _env("DELENTIA_EMAIL_ADDRESS")
    msg["To"] = ", ".join(d["to"])
    msg["Subject"] = d["subject"]
    msg["Message-ID"] = message_id
    msg["X-Delentia-Approval"] = approval_id
    msg.set_content(d["body"])
    def _failed(reason: str) -> Dict[str, Any]:
        # Nothing reached the server's queue, so this key may be tried again.
        with persistence._connect() as conn:
            conn.execute("UPDATE outbound_messages SET status = 'failed', error = ? WHERE key = ?", (reason, key))
        return _summary(d, sent=False, message_id=message_id, error=f"not sent: {reason}")

    host = _env("DELENTIA_EMAIL_SMTP_HOST")
    try:                                                  # connecting and signing in: a failure here means nothing was handed over
        server = (smtp_factory or _default_smtp)()
    except Exception as exc:  # noqa: BLE001
        return _failed(f"the mail server could not be reached ({type(exc).__name__})")
    try:
        try:
            server.login(_env("DELENTIA_EMAIL_ADDRESS"), _env("DELENTIA_EMAIL_PASSWORD"))
        except smtplib.SMTPNotSupportedError:
            if not _plaintext_allowed(host):              # only a local test server may take mail without signing in
                return _failed("the mail server does not offer sign-in")
        except Exception as exc:  # noqa: BLE001
            return _failed(f"sign-in to the mail server failed ({type(exc).__name__})")
        try:
            server.send_message(msg)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
            return _failed(f"the mail server refused the message ({type(exc).__name__})")
        except Exception as exc:  # noqa: BLE001 - dropped mid-send: the server may or may not have it, so the row stays "sending" and is never resent
            return _summary(d, sent=None, unknown=True, message_id=message_id,
                            error=f"the connection failed during sending ({type(exc).__name__}); check the mailbox before signing it again")
    finally:
        try:
            server.quit()
        except Exception:  # noqa: BLE001 - closing must not change the outcome
            pass
    sent_at = clock()
    with persistence._connect() as conn:
        conn.execute("UPDATE outbound_messages SET status = 'sent', sent_at = ? WHERE key = ?", (sent_at, key))
    return _summary(d, sent=True, message_id=message_id, sent_at=sent_at)


def ledger(persistence: Any, limit: int = 100) -> List[Dict[str, Any]]:
    """Round 120P DS6: what was sent, newest first. Subject and body exist only as hashes in the ledger, so none is returned."""
    limit = max(1, min(int(limit), 500))
    with persistence._connect() as conn:
        conn.executescript(SCHEMA)
        rows = conn.execute("SELECT approval_id, channel, recipients, status, message_id, created_at, sent_at, error FROM outbound_messages "
                            "ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        try:
            to = json.loads(r[2])
        except (TypeError, ValueError):
            to = []
        out.append({"approval_id": r[0], "channel": r[1], "to": to, "status": r[3], "message_id": r[4], "created_at": r[5], "sent_at": r[6], "error": r[7]})
    return out
