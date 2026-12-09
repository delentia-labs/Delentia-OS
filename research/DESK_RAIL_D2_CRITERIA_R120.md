# Desk D2: a rail and a context bar (Round 120O; written before any code)

Source: plan item D2 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md`, elements E1 and E17.
We take the structure only (a rail of icons with a panel beside it). We do not take OpenBot's look, brand or mascot.

## What changes

- **Rail.** A narrow column (about 84 px) that is the same on every page.
  - It holds the Delentia mark, Status and the Simple-mode pages.
  - Each item has an icon with its name written **under** it, in both languages. The rail is not icons only: someone using it for the first time must not depend on a tooltip.
  - "Waiting for you" carries the count from `/v1/desk/inbox`.
  - The "More" button opens or closes the context bar.
- **Context bar.** A panel (about 232 px) that lists the 5 groups with every page of each group. Nothing is folded, so one click reaches any page.
  - The group that holds the current page comes first and is marked.
  - The system panel (API, daemon, chain, mode, language, settings) stays at the bottom of this bar.
  - In Advanced mode the bar is open by default. In Simple mode it is closed until "More" is pressed.
  - The choice is remembered in the browser, under the key `delentia-desk-context`.
- **Phone width (under 768 px).**
  - The rail becomes a bar at the bottom of the screen with 5 items: Status, Waiting for you, Chat, Approvals, More.
  - "More" opens the context bar as a full sheet.
  - The thin header with the mark stays, as the page's banner landmark.

## Pass rules

- **R1.** The `nav-model` test still passes: every page is listed exactly once in `GROUPS`.
- **R2.** A new pure test checks reach. Every page in `GROUPS`, plus Status, is reachable in at most 2 clicks from any page:
  - it is on the rail (1 click), or
  - it is in the context bar (More, then the link).
  - Checked for both modes and for the phone list.
- **R3.** In Simple mode every rail item shows its name as text (not only `aria-label`), in Thai and in English.
- **R4.** The count of things waiting for you appears on the rail, with an `aria-label` that says what it counts.
- **R5.** axe-core (WCAG 2.2 AA) reports 0 violations on `/`, `/inbox`, `/approvals` and `/chat`:
  - in Thai and in English;
  - at 1280 px and at 375 px;
  - with the context bar both open and closed.
- **R6.** No sideways scroll at 375 px (`scrollWidth <= clientWidth`).
- **R7.** Tab walk: every rail item, the More button, every context-bar link, the mode buttons and the language buttons are reached by Tab, and each shows a visible focus ring.
- **R8.** `tsc`, `eslint`, the GUI node tests and `next build` pass.

## Not in this item

- The title bar with page actions (D4/D5 bring their own).
- Searchable settings (D5).
- The Usage page and its rail number (D3).
