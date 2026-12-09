# Desk D4: what the agent made, shown in the chat and in the Inspector (Round 120O; written before any code)

**Source:** plan item D4 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md`, elements E7 and E12. The design takes OpenBot's structure only: a work product is a card in the conversation.

## What is built

1. **`desk_agent_stream.work_product(tool, args, result, kind)`.** A pure function. It returns a small object, or `None`, for a step that made or proposed a file or a message. It is added to the step event as `product`.

   | Tool | Product kind | State |
   |---|---|---|
   | `delentia_write_repo_file`, `delentia_patch_repo_file` | `file` | `proposed` while waiting for a signature; `written` when it ran, with `checkpoint` if the runtime kept one |
   | `delentia_save_exchange_file` | `exchange` | `proposed` or `written` |
   | `delentia_send_email` | `message` | `proposed` (it always waits) |
   | `delentia_speak`, `delentia_generate_image` | `media` | `written`, with the path only when the tool returned one |

   Each product carries:
   - the path (secret paths shown as `[hidden]`, using the D1 rule);
   - the size in characters of the proposed content, or the written bytes the tool reported;
   - for a patch, the number of lines removed and added;
   - for a message, the recipients and the subject (never the body).

   No content is copied into the event beyond these.
2. **Chat.** A card under the step: an icon, the path or recipients, the state, and one action.
   - `proposed`: "Open to sign", linking to `/approvals?focus=<id>` when the episode's approval id is known, otherwise to `/approvals`.
   - `written` with a checkpoint: "Undo is possible", linking to `/checkpoints`.
3. **Inspector.** A section "Work products" that lists the same products for the current run. When there are none it says "Nothing made in this run".

## Pass rules

- **P1.** Python tests for every row of the table:
  - a blocked step and an ordinary read give `None`;
  - a secret path is hidden;
  - the email body is never in the product;
  - a patch counts lines;
  - the content of a write is not copied.
- **P2.** A real governed episode streamed through `desk_agent_stream`, with a scripted model that asks to write a file, emits a step whose `product.state == "proposed"` and whose path is the one asked for.
- **P3.** A pure node test of the run-state helper: products are collected from the current run only, not from earlier goals in the same chat.
- **P4.** axe (WCAG 2.2 AA) reports 0 violations on `/chat` with a product card shown, in TH and EN, at 1280 px and 375 px. No sideways scroll.
- **P5.** `tsc`, `eslint`, the GUI node tests and `next build` pass.

## Not in this item

- Showing file content or a diff inside the chat. The Approvals page already shows the exact arguments that are signed.
- Mermaid diagrams. They need a new dependency, decided separately.
- A library page of every file ever made (that is E12 later).
