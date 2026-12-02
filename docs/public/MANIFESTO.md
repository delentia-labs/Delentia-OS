# The Delentia Manifesto

> **What this page is.** A statement of intent by the creator: why the project exists and what it is trying to build. It is **not** a test result and not a description of what the code does today. For what is enforced and what is not, read [the Authority Contract](../reference/authority-contract.md) and the [known limitations](../KNOWN_LIMITATIONS.md).

Artificial intelligence is becoming more capable of reasoning, planning and acting on our behalf.

But intelligence is not authority.

The ability to perform an action does not make it permitted. A model that is confident, or that has checked its own work and found it good, has not been given permission by that.

Human intent should not be a suggestion that a machine may choose to follow. It should set the boundaries within which the machine's autonomy works, and those boundaries should be enforced by the system around the model, not requested in a prompt.

Delentia is built on this principle. Through the FDIA Equation, intent-centric reasoning (RCT-7), memory and governed execution, it tries to create a place where an AI agent can act on its own without being able to grant itself unlimited authority.

The Architect is not merely a user, an observer or an approver. The Architect is the person who defines the boundaries, sets the rules and delegates the authority under which the system acts, and who answers for what is allowed to happen.

The goal is not to stop artificial intelligence. It is to make meaningful autonomy possible without giving up human authority, and to leave evidence afterwards of what was done and who allowed it.

**AI may propose the future. The Architect governs what is allowed to become reality.**

---

## Where this stands today

The principle above is the design. How far the code honours it is measured, not assumed:

- **Enforced today**, for actions that pass the governed loop: every tool call is judged against your policy and a built-in floor; writing, sending and running code wait for a signature; text from outside raises the bar for the rest of the episode; every episode is written to a hash-chained, signed log.
- **Not yet**: constraints you state in a request are checked after the episode, not before the action; five side-effect tools run without a signature under the default starter; the local shell is not a sandbox; the log is tamper-evident, not tamper-proof, until a witness you do not control holds its head.
- **Not shown**: that the runtime makes a model succeed more often. No independent reproduction exists yet.

The full list: [known limitations](../KNOWN_LIMITATIONS.md). The order of work: [the foundation plan](https://github.com/delentia-labs/Delentia-OS/blob/main/research/FOUNDATION_CLOSURE_PLAN_R117.md).

*Ittirit Saengow (อิทธิฤทธิ์ แซ่โง้ว), creator of Delentia. The work began on 28 June 2025 with the question "What is the future?"; the dates are the creator's account.*
