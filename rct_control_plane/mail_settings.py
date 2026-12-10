"""Mail settings for sending after a signature (Round 120P DS6, research/DESK_MAIL_DS6_CRITERIA_R120.md).

The non-secret settings live in `<data>/mail.json`; the password is sealed like the model keys (secret_store's DPAPI / 0600
file) in `<data>/keys/mail_password.dat`, which no backup copies and no agent tool can read. At start the settings are put
into the process's environment; a variable already set from outside always wins, and the view says so. Nothing here sends
mail: outbound_send does, after a signature.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from rct_control_plane.data_home import data_home

FILE_NAME = "mail.json"
PASSWORD_FILE = "mail_password.dat"
MAX_ALLOWED = 50
ENV = {"address": "DELENTIA_EMAIL_ADDRESS", "smtp_host": "DELENTIA_EMAIL_SMTP_HOST", "smtp_port": "DELENTIA_EMAIL_SMTP_PORT",
       "starttls": "DELENTIA_EMAIL_SMTP_STARTTLS", "allowed": "DELENTIA_SEND_ALLOWED_RECIPIENTS"}
PASSWORD_ENV = "DELENTIA_EMAIL_PASSWORD"
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]{2,45}\]")
_DOMAIN = re.compile(r"@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}")
_applied: Set[str] = set()          # the environment names this module set in this process (only those may be overwritten by a later save)


class MailSettingsError(ValueError):
    pass


def _home() -> Path:
    return data_home() or (Path.home() / ".delentia")


def settings_path() -> Path:
    return _home() / FILE_NAME


def password_path() -> Path:
    return _home() / "keys" / PASSWORD_FILE


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem}-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def validate(raw: Dict[str, Any]) -> Dict[str, Any]:
    """The settings as they would be saved, or MailSettingsError with the reason."""
    from rct_control_plane.outbound_send import _ADDRESS
    address = str(raw.get("address") or "").strip()
    if not _ADDRESS.fullmatch(address):
        raise MailSettingsError("the sender address is not a valid e-mail address")
    host = str(raw.get("smtp_host") or "").strip()
    if not _HOST.fullmatch(host):
        raise MailSettingsError("the mail server must be a host name or an address, with no scheme, path or spaces")
    try:
        port = int(raw.get("smtp_port") or 0)
    except (TypeError, ValueError):
        raise MailSettingsError("the port must be a number") from None
    if not 1 <= port <= 65535:
        raise MailSettingsError("the port must be between 1 and 65535")
    allowed_raw = raw.get("allowed") or []
    if isinstance(allowed_raw, str):
        allowed_raw = [a for a in re.split(r"[,\s]{1,10}", allowed_raw) if a]
    if not isinstance(allowed_raw, list) or len(allowed_raw) > MAX_ALLOWED:
        raise MailSettingsError(f"at most {MAX_ALLOWED} allowed recipients")
    allowed: List[str] = []
    for item in allowed_raw:
        entry = str(item).strip().lower()
        if not (_ADDRESS.fullmatch(entry) or _DOMAIN.fullmatch(entry)):
            raise MailSettingsError(f"not an address or @domain: {entry[:80]}")
        if entry not in allowed:
            allowed.append(entry)
    return {"address": address, "smtp_host": host, "smtp_port": port, "starttls": bool(raw.get("starttls")), "allowed": allowed}


def load() -> Optional[Dict[str, Any]]:
    try:
        return validate(json.loads(settings_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def _env_values(settings: Dict[str, Any]) -> Dict[str, str]:
    return {ENV["address"]: settings["address"], ENV["smtp_host"]: settings["smtp_host"], ENV["smtp_port"]: str(settings["smtp_port"]),
            ENV["starttls"]: "1" if settings["starttls"] else "", ENV["allowed"]: ",".join(settings["allowed"])}


def _set(name: str, value: str) -> None:
    if os.environ.get(name) and name not in _applied:
        return                                              # set from outside the Desk: the environment wins
    if value:
        os.environ[name] = value
    else:
        os.environ.pop(name, None)
    _applied.add(name)


def apply_to_environment() -> List[str]:
    """Put the saved settings and password into this process's environment, except names set from outside. Returns the names set."""
    before = set(_applied)
    settings = load()
    if settings is not None:
        for name, value in _env_values(settings).items():
            _set(name, value)
    secret = _read_password()
    if secret:
        _set(PASSWORD_ENV, secret)
    return sorted(_applied - before)


def save(raw: Dict[str, Any]) -> Dict[str, Any]:
    settings = validate(raw)
    old = load() or {}
    _atomic_write(settings_path(), json.dumps(settings, indent=2, sort_keys=True).encode("utf-8"))
    for name, value in _env_values(settings).items():
        _set(name, value)
    return {"changed": sorted(k for k in settings if settings[k] != old.get(k))}


def _read_password() -> str:
    from rct_control_plane import secret_store
    path = password_path()
    if not secret_store.enabled() or not path.is_file():
        return ""
    try:
        data = json.loads(secret_store._unseal(path.read_bytes()).decode("utf-8"))
        return str(data.get("password") or "")
    except (OSError, ValueError, secret_store.SecretStoreError):
        return ""


def save_password(value: str) -> None:
    from rct_control_plane import secret_store
    if not secret_store.enabled():
        raise MailSettingsError("keeping secrets on this computer is switched off (DELENTIA_SECRET_STORE=off)")
    if not value or len(value) > 1024 or any(c in value for c in "\r\n\x00"):
        raise MailSettingsError("the password is empty, too long, or contains a line break")
    _atomic_write(password_path(), secret_store._seal(json.dumps({"v": 1, "password": value, "saved_at": time.time()}).encode("utf-8")))
    _set(PASSWORD_ENV, value)


def forget_password() -> bool:
    path = password_path()
    had = path.is_file()
    if had:
        path.unlink()
    if PASSWORD_ENV in _applied:
        os.environ.pop(PASSWORD_ENV, None)
    return had


def view() -> Dict[str, Any]:
    """What a page may show. Never a password."""
    from rct_control_plane import outbound_send
    settings = load()
    from_env = sorted(n for n in list(ENV.values()) + [PASSWORD_ENV] if os.environ.get(n) and n not in _applied)
    return {"settings": settings, "password_saved": password_path().is_file(), "from_environment": from_env,
            "ready": outbound_send.ready() is None, "missing": outbound_send.ready() or ""}
