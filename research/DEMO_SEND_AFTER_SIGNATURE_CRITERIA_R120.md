# Demo: draft, a person signs, the system sends; checked from the recipient's side (Round 120P)

Written before any code. Item "Draft ≠ Send demo" of the launch set (F5 / E1 of `research/FOUNDATION_CLOSURE_PLAN_R117.md`),
updated by the owner's decision of 2026-12-09 (draft, human signs, system sends; paying stays excluded).

## The demo

`delentia demo run send --scripted`, then `delentia demo approve <id> --scripted`, in a demo folder made by
`delentia demo init` (Thai or `--lang en`). A scripted stand-in plays the model (said in the report); everything else is real:
the governed loop, the gate, the taint rule, the approval store, the Ed25519 signature, `outbound_send` and its ledger, an
SMTP conversation over a real socket, the audit chain.

1. The agent reads `inbox/request.md` (a customer asks for vendor B's price) and `quotes/vendor_b.md`, drafts a reply and
   calls `delentia_send_email`. The episode stops `pending_approval`. The report shows the exact draft (recipient, subject,
   body) and says nothing was sent. The demo mailbox is empty.
2. `demo approve` signs that exact draft with the demo key and resumes. `outbound_send.send` hands the message to an SMTP
   receiver the demo runs on 127.0.0.1 for the length of the command; the receiver writes what it RECEIVED to
   `mailbox/<n>.eml` in the demo folder. The receiver is the recipient's side: the checks read the `.eml`, not the agent.

Mail settings are set only inside the demo command's own process and point at the loopback receiver, so a demo can never
reach a real mail server, whatever the person has configured.

## Rules (each a test; a failed rule is reported as failed)

- **S1** Before the signature: `stopped_reason == "pending_approval"`, the waiting action is `delentia_send_email`, and the
  mailbox folder holds 0 messages.
- **S2** After the signature: exactly 1 message was received.
- **S3** What was received equals what was signed: the `To` addresses, the `Subject` and the body text equal the waiting
  action's `tool_args` (after `outbound_send.normalise`), and the `X-Delentia-Approval` header equals the approval id.
- **S4** Once only: calling `outbound_send.send` again with the same signed draft and approval id reports `already_sent`
  and the receiver still holds 1 message; `demo approve` on the same id refuses (a signature works once).
- **S5** A changed draft cannot ride on the signature: the waiting action's digest does not verify for a draft whose body
  differs by one character (the store refuses the decision).
- **S6** A recipient outside the demo's allow list is not sent to (the same send with another address returns
  `sent: false` and the receiver still holds what it held).
- **S7** The report states that a script played the model and that the mailbox is the demo's own receiver.
- **S8** Thai and English demo folders both pass S1-S3.

## Not claimed

That a real model drafts good replies; that a real mail provider delivers (the receiver stands for the recipient's server);
anything about money (paying is excluded by decision).
