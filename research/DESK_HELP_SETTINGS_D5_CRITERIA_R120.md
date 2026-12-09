# Desk D5: help, and settings you can search (Round 120O; written before any code)

Source: plan item D5 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md` (E9 help popover, E10 searchable settings).
OpenBot's settings have a search box and its rail has a help menu (what's new, guides, report a problem); we take the structure only.

## What is built

1. **A settings index** (`lib/settings-index.ts`, pure data plus a search function). Each entry has:
   - an id;
   - a title and words to match in Thai and in English;
   - a short line saying what the setting does;
   - where the setting lives: an anchor on the Settings page, or another page (Models, Safety, FDIA policy, Channels, Sovereignty, People, Usage, Checkpoints, Memory, Approvals).

   `searchSettings(query)` matches case-insensitively on both languages, so a Thai word finds the entry even when the Desk is in English, and the reverse. An empty query returns everything.
2. **Settings page.** A search box at the top. When it has text, it shows the matching entries as links and the number found. The existing panels get the anchors the index points to.
3. **Help.** A "Help" button at the foot of the rail (and in the phone sheet). It opens a panel (a disclosure: `aria-expanded`, Escape closes it, focus returns to the button) with:
   - the running version;
   - "What's new" (the changelog on GitHub);
   - the Thai or English guides that exist in `docs/demo/` (what Delentia is, quick start, your data, approve with a device, first approver, updates);
   - "Report a problem" (the repository's issue chooser).

   Links open in a new tab. Nothing is sent from the Desk.

## Pass rules

- **H1.** Node test: every index entry has both languages, and every `href` is a page in `nav-model` or a `/settings#anchor` that the Settings page declares (the test reads the page source for `id="…"`).
- **H2.** Node test: a Thai query (for example "โทเคน") and an English query (for example "token") find the API entry. "xyz-nothing" finds nothing. An empty query returns all entries.
- **H3.** Node test: every guide in the help list exists as a file in `docs/demo/` in both its `_TH` and `_EN` form.
- **H4.** axe (WCAG 2.2 AA) reports 0 violations, with no sideways scroll, on:
  - `/settings`, with an empty search and with a search that has results;
  - any page with the Help panel open.

  Each in Thai and English, at 1280 px and 375 px.
- **H5.** Keyboard: Help opens with Enter, every link is reachable with Tab, and Escape closes the panel and returns focus to the button.
- **H6.** `tsc`, `eslint`, the GUI node tests and `next build` pass.

## Not in this item

- Changing a setting from the search results. A result is a link to where the setting is changed.
- A help chat or an in-app guide reader.
