# Send after a signature: criteria (Round 120O, written before any code)

## The owner's decision (2026-12-09)

"ร่าง > มนุษย์ตรวจสอบ > ระบบส่งได้เลย ไม่ใช่ให้มนุษย์ไปส่งเอง" (draft, then a human reviews, then the system sends; the human should not have to send it).

This replaces the Q4 answer of 2026-10-25 ("no tool that sends a message or pays: a draft is saved as a file for the human to send") for **sending messages**.
It does not cover paying: there is still no tool that pays or moves money.

## What is built

A tool `delentia_send_email(to, subject, body)` and the step that sends after a signature.

1. **The model's call only drafts.** In the governed loop the call always becomes a pending approval (like a file write), whatever the owner's policy or the autonomy mode says. Called directly (an MCP client, the raw gateway), the tool returns the draft and `sent: false`; it never opens a connection.
2. **The signature binds the exact draft.** The approval digest already covers the tool arguments, so the recipients, subject and body are what is signed. A changed character means a different digest, and the old signature does not apply.
3. **Sending happens only in the approved path**, `_execute_approved`, called with the approval id, after the rules no signature can lift are applied again (floor, denied pattern, owner policy).
4. **At most once.** A ledger row is written before the SMTP call, keyed by the approval id and the canonical arguments.
   - A key already marked sent is not sent again; the earlier result is returned.
   - A key left "sending" by a crash is not resent. The answer says the result is unknown and the mailbox should be checked.
5. **Fail closed.** Missing mail settings, a malformed address, a subject with a line break, more than 10 recipients, a body over 20,000 characters, or a recipient outside the optional allowlist `DELENTIA_SEND_ALLOWED_RECIPIENTS` (addresses or `@domain`): nothing is sent, and the reason is returned.
6. **The settings are the email gateway's.** `DELENTIA_EMAIL_ADDRESS`, `DELENTIA_EMAIL_PASSWORD`, `DELENTIA_EMAIL_SMTP_HOST`, the port and STARTTLS settings, and the same rule that plain SMTP is allowed only on loopback when asked. The password is read from the environment and never written anywhere.
7. **What is recorded.** The result in the audit chain (through the normal resume record) holds the recipients, a SHA-256 of the subject and of the body, the Message-ID and the time; never the body.
8. **Classified everywhere a tool must be:**
   - always-needs-approval, taint-gated and risky;
   - person-neutral (it reads nobody's data);
   - plan-first kind "outward";
   - effect inventory, Authority Contract table, tool menu hints, and Thai tool text in the Desk.

## Pass rules (tests written before the code, each must fail on today's main)

- **S1.** A governed episode whose model asks to send ends `pending_approval`, and the SMTP fake receives nothing.
- **S2.** After a valid signature and `resume`, the fake receives exactly one message, with the signed recipients, subject and body, and the `Message-ID` from the ledger.
- **S3.** `resume` a second time, or calling the send step again with the same approval, sends nothing more (still one message).
- **S4.** A ledger row left "sending" (a crash between the call and the mark) is not resent; the result says "unknown".
- **S5.** Calling the MCP tool directly returns `sent: false` and the SMTP fake receives nothing.
- **S6.** Each fail-closed case in item 5 sends nothing and names the reason.
- **S7.** The audit and ledger never contain the body text.
- **S8.** In a tainted episode the call still waits for a signature (it would anyway); with the owner's `planfirst` starter it is proposed as a plan step of kind "outward".
- **S9.** The existing classification tests (taint, person scope, effect inventory, Authority Contract drift, UI tool text) pass with the new tool.

## Not in this round

- Other channels (LINE, Telegram, Slack) as send targets.
- Attachments, HTML mail, and scheduled sending.
- A Desk "edit the draft before signing" view: a changed draft is a new request.
