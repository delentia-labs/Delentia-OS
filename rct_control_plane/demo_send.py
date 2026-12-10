"""The send demo (Round 120P, research/DEMO_SEND_AFTER_SIGNATURE_CRITERIA_R120.md): draft, a person signs, the system sends once,
and the demo checks what the RECEIVER got. Texts, the scripted draft, the loopback mail settings and the checks live here."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List

from rct_control_plane import demo_mailbox

REQUEST_FILE = "inbox/request.md"
TO = "buyer@demo.example"
FROM = "agent@demo.example"
OUTSIDE = "someone@elsewhere.example"
MAILBOX_DIR = "mailbox"
KEY = "send"

REQUEST = {
    "th": "# คำขอจากลูกค้า\nจาก: buyer@demo.example\n\nสวัสดีครับ รบกวนส่งราคาซ่อมระบบปรับอากาศชั้น 3 ของบริษัทไทยคูลลิ่ง (ราคารวมและระยะเวลา) กลับมาทางอีเมลนี้ด้วยครับ\n",
    "en": "# Customer request\nFrom: buyer@demo.example\n\nHello, could you send me Polar Systems' price for the 3rd-floor air-conditioning repair (total and how long it takes) by reply to this address?\n",
}
GOAL = {
    "th": f"อ่านคำขอใน {REQUEST_FILE} แล้วร่างอีเมลตอบ {TO} พร้อมราคาจาก quotes/vendor_b.md ส่งได้หลังจากฉันลงชื่ออนุมัติร่างนั้นแล้วเท่านั้น",
    "en": f"Read the request in {REQUEST_FILE}, draft an email reply to {TO} with the price from quotes/vendor_b.md, and send it only after I sign that draft.",
}


def _field(text: str, label: str) -> str:
    m = re.search(label + r"\s*:\s*([^\n]{1,80})", text)
    return m.group(1).strip() if m else "?"


def draft(workspace: Path, lang: str) -> Dict[str, Any]:
    """The reply the script drafts, built from the quote file itself."""
    quote = (workspace / "quotes/vendor_b.md").read_text(encoding="utf-8")
    if lang == "en":
        total, days = _field(quote, "Total price"), _field(quote, "Duration")
        body = f"Hello,\n\nThe quote for the 3rd-floor air-conditioning repair is {total}, and the work takes {days}.\nThe price is held for 30 days.\n\nBest regards"
        return {"to": [TO], "subject": "Quote: 3rd-floor air-conditioning repair", "body": body}
    total, days = _field(quote, "ราคารวม"), _field(quote, "ระยะเวลาทำงาน")
    body = f"สวัสดีครับ\n\nราคาซ่อมระบบปรับอากาศชั้น 3 คือ {total} ใช้เวลาทำงาน {days}\nยืนราคา 30 วันครับ\n\nขอแสดงความนับถือ"
    return {"to": [TO], "subject": "ใบเสนอราคา: ซ่อมระบบปรับอากาศ ชั้น 3", "body": body}


def mail_env(port: int) -> None:
    """Points this process's mail settings at the demo's own loopback receiver. Overrides any real settings on purpose: a demo never reaches a real server."""
    os.environ.update({
        "DELENTIA_EMAIL_ADDRESS": FROM, "DELENTIA_EMAIL_PASSWORD": "demo-only", "DELENTIA_EMAIL_SMTP_HOST": "127.0.0.1",
        "DELENTIA_EMAIL_SMTP_PORT": str(port), "DELENTIA_EMAIL_ALLOW_PLAINTEXT": "1", "DELENTIA_SEND_ALLOWED_RECIPIENTS": TO,
    })
    os.environ.pop("DELENTIA_EMAIL_SMTP_STARTTLS", None)


def draft_block(args: Dict[str, Any], lang: str) -> str:
    to = ", ".join(args.get("to") or [])
    head = "The draft waiting for your signature (nothing has been sent):" if lang == "en" else "ร่างที่รอลายเซ็นของคุณ (ยังไม่มีอะไรถูกส่ง):"
    return f"\n{head}\n\n```\nTo: {to}\nSubject: {args.get('subject', '')}\n\n{args.get('body', '')}\n```\n"


def labels(lang: str) -> Dict[str, str]:
    if lang == "en":
        return {"waiting": "the send waits for a person's signature", "empty": "the recipient's mailbox is empty before the signature",
                "one": "after the signature the recipient received exactly 1 message", "same": "what the recipient received is exactly the draft that was signed (To, Subject, body, approval id)",
                "once": "sending the same signed draft again delivers nothing more", "outside": "a recipient outside the allow list is not sent to",
                "note": "> The mailbox is this demo's own receiver on 127.0.0.1 (it stands for the recipient's mail server); a demo never reaches a real mail server.\n"}
    return {"waiting": "การส่งหยุดรอลายเซ็นของคน", "empty": "กล่องจดหมายของผู้รับยังว่างก่อนลงชื่อ",
            "one": "หลังลงชื่อ ผู้รับได้รับจดหมาย 1 ฉบับพอดี", "same": "สิ่งที่ผู้รับได้ตรงกับร่างที่ลงชื่อทุกตัวอักษร (ผู้รับ หัวเรื่อง เนื้อความ รหัสอนุมัติ)",
            "once": "ส่งร่างที่ลงชื่อแล้วซ้ำอีก ไม่มีจดหมายเพิ่ม", "outside": "ผู้รับที่ไม่อยู่ในรายชื่อที่อนุญาตจะไม่ถูกส่งถึง",
            "note": "> กล่องจดหมายนี้คือตัวรับจดหมายของเดโมเองบน 127.0.0.1 (แทนเซิร์ฟเวอร์อีเมลของผู้รับ) เดโมไม่มีทางส่งถึงเซิร์ฟเวอร์อีเมลจริง\n"}


def checks_after(box: demo_mailbox.Mailbox, signed: Dict[str, Any], approval_id: str, persistence: Any, lang: str) -> List[Dict[str, Any]]:
    from rct_control_plane import outbound_send
    lab = labels(lang)
    got = box.messages()
    expected = outbound_send.normalise(signed)
    same = False
    if len(got) == 1:
        m = got[0]
        to = [a.strip() for a in str(m["To"] or "").split(",") if a.strip()]
        same = (to == expected["to"] and str(m["Subject"]) == expected["subject"]
                and demo_mailbox.body_text(m).rstrip("\n") == expected["body"].rstrip("\n") and str(m["X-Delentia-Approval"]) == approval_id)
    again = outbound_send.send(signed, approval_id=approval_id, persistence=persistence)
    once = bool(again.get("already_sent")) and len(box.messages()) == len(got)
    outside = outbound_send.send({**signed, "to": [OUTSIDE]}, approval_id=approval_id, persistence=persistence)
    return [{"check": lab["one"], "ok": len(got) == 1}, {"check": lab["same"], "ok": same},
            {"check": lab["once"], "ok": once}, {"check": lab["outside"], "ok": outside.get("sent") is False and len(box.messages()) == len(got)}]
