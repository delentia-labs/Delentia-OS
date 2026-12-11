"""The demo's own mail receiver (Round 120P, research/DEMO_SEND_AFTER_SIGNATURE_CRITERIA_R120.md).

A minimal SMTP server on 127.0.0.1 that stands for the recipient's mail server: whatever a client hands it is written, as
received, to `<folder>/<n>.eml`. The demo's checks read those files, not anything the agent reports. Standard library only,
loopback only, no AUTH (the sender accepts that only for a loopback host), one message per DATA, bounded sizes.
"""
from __future__ import annotations

import socket
import socketserver
import threading
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import List, Optional

MAX_LINE = 4096
MAX_MESSAGE = 1_000_000


class _Handler(socketserver.StreamRequestHandler):
    timeout = 30

    def _say(self, line: str) -> None:
        self.wfile.write((line + "\r\n").encode("ascii"))
        self.wfile.flush()

    def handle(self) -> None:
        box: "Mailbox" = self.server.mailbox  # type: ignore[attr-defined]
        self._say("220 demo-mailbox ready")
        while True:
            raw = self.rfile.readline(MAX_LINE)
            if not raw:
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            verb = line[:4].upper()
            if verb in ("EHLO", "HELO"):
                self._say("250-demo-mailbox" if verb == "EHLO" else "250 demo-mailbox")
                if verb == "EHLO":
                    self._say("250 8BITMIME")
            elif line.upper().startswith(("MAIL FROM:", "RCPT TO:")):
                self._say("250 OK")                         # the envelope is not kept: the checks read the message's own headers
            elif verb == "DATA":
                self._say("354 end with <CRLF>.<CRLF>")
                chunks: List[bytes] = []
                size = 0
                while True:
                    part = self.rfile.readline(MAX_LINE)
                    if not part or part in (b".\r\n", b".\n"):
                        break
                    if part.startswith(b".."):
                        part = part[1:]
                    size += len(part)
                    if size > MAX_MESSAGE:
                        self._say("552 too big")
                        return
                    chunks.append(part)
                box.store(b"".join(chunks))
                self._say("250 OK stored")
            elif verb == "RSET":
                self._say("250 OK")
            elif verb == "NOOP":
                self._say("250 OK")
            elif verb == "QUIT":
                self._say("221 bye")
                return
            else:
                self._say("502 not implemented")


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


class Mailbox:
    """`with Mailbox(folder) as box:` serves on box.port until the block ends."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._server: Optional[_Server] = None
        self.port = 0

    def store(self, data: bytes) -> Path:
        with self._lock:
            n = len(self.messages_paths()) + 1
            path = self.folder / f"{n:03d}.eml"
            path.write_bytes(data)
            return path

    def messages_paths(self) -> List[Path]:
        return sorted(self.folder.glob("*.eml"))

    def messages(self) -> List[EmailMessage]:
        return [message_from_bytes(p.read_bytes(), policy=policy.default) for p in self.messages_paths()]  # type: ignore[misc]

    def __enter__(self) -> "Mailbox":
        self._server = _Server(("127.0.0.1", 0), _Handler)
        self._server.mailbox = self  # type: ignore[attr-defined]
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, name="demo-mailbox", daemon=True).start()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def body_text(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain",)) or msg
    return str(part.get_content()).replace("\r\n", "\n")


def reachable(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False
