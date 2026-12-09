# D1: the "waiting for you" inbox, criteria (Round 120O, written before any code)

Owner's request (2026-12-09): build the Desk plan D1-D6 from the OpenBot teardown
(`DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md`), with a rounded, premium look in Delentia's own style.

D1 is one place that answers "what needs me, what is running, what is waiting". It reads; it never decides.

## What it shows

| Group | Source | Rule |
|---|---|---|
| needs_you | `pending_actions` with status PENDING | every one, a plan (`tool_name = delentia_plan`) is labelled as a plan |
| needs_you | `clarifications` with status PENDING | every one |
| working | `agent_jobs` with status queued or running | every one, with `last_tool` and `steps` |
| working | `agent_tasks` with status running | every one |
| waiting | `agent_tasks` with status waiting or waiting_approval | every one |
| waiting | `cron_jobs` enabled and not deleted | every one, ordered by next run |
| banner | the envelope pause file | shown above everything when present |

## Pass rules

- **C1 exactly once.** With a real SQLite store holding items of every source, each item appears once; keys `source_kind:source_id` are unique; each count equals the length of its list. Items in other states (approved, answered, finished, deleted, disabled) do not appear.
- **C2 read only.** The route answers GET only (POST, PUT and DELETE give 405). The inbox page source contains no request with a method other than GET and calls no approve, decide, resume or answer function of the client.
- **C3 no approval without a signature.** Every approval item carries `needs_signature: true`, the number of signatures required and collected, and a link to `/approvals`; the inbox offers no approve or refuse control. Deciding stays on the Approvals page, where only a signature (key or device) decides.
- **C4 owner only.** The route is not in `api_auth.PERSON_ROUTES`; the existing route-walk test with a person token must still pass (403).
- **C5 fresh install.** With none of the tables present the route answers 200 with three empty lists and no error.
- **C6 nothing leaks.** An item never contains `tool_args` whole: only the tool name, the goal cut to 240 characters, and a file path when the arguments name one (`path`, `relative_path`, `file_path`). A path the secret-path list blocks is replaced by `[hidden]`.
- **C7 both languages.** Every label the page shows has Thai and English text (node test over the page's strings table).
- **C8 accessibility.** axe-core (WCAG 2.2 AA) reports 0 violations on `/inbox` and `/` in Thai and English at 375 and 1280 px, with no sideways scroll.
- **C9 freshness.** The page reloads the list every 5 seconds and shows when it was last read.

## The rounded look (part of the same PR)

- Radius is a scale by size, not one value: chips and badges are pills, controls (buttons, inputs, list rows) 10 px, panels and cards 16 px, sheets and dialogs 22 px. The primary action is a capsule.
- No colour changes, so contrast stays as measured in Round 101E. axe must still report 0 on the pages listed in C8.
- Pass: the scale is defined once in `tailwind.config.js`, `ui.tsx` primitives use it, and the a11y e2e check passes.

## Not in D1

The rail shell (D2), the Usage page (D3), chat artifacts (D4), help and settings (D5), the Connect page (D6).
