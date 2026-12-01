# Person data rights and egress gaps (Round 119): criteria, written 2026-12-01 before any code

**Decided by the owner on 2026-12-01:** "เริ่มต้นการปรับปรุงพัฒนา และเริ่มการพัฒนาตาม ข้อ 2-3-4 ต่อได้เลย". Item 4 of `DELENTIA_ROUND119_IDENTITY_README_AND_DOCS_PLAN.md` § "data protection" covers three gaps found by reading the code:

1. A person's data can be **erased** (`memory erase`, Round 67-68), but it cannot be **handed to them**. Today `memory inventory` only counts what exists. Data-protection laws give a right of access and portability (Thailand's PDPA, GDPR Art. 15 and 20).
2. There is **no retention setting**. Nothing reports what is older than a period the owner chose, and nothing stops using it.
3. The sovereignty policy checks model calls, web search, remote MCP arguments and `delentia_browser_act`, but **not `delentia_crawl_url` or `delentia_browse_page`**. The address itself (path and query) leaves the machine, and it can carry personal data (`?email=...`).

What this work is **not**: legal compliance, a statement that any law is satisfied, or a change to the gate's decisions on any other tool.

## E. Export one person's data (access and portability)

`delentia memory export <namespace> --out <file>` and `memory_rights.export_person(persistence, namespace)`.

* **E1. Completeness.** The export holds, for that namespace:
  * every memory row, revoked and expired included, each marked as such;
  * every row of every other table that carries the namespace (the same discovery as `memory_erasure.inventory`, found by looking at the schema, not by a list);
  * the audit rows whose actor is that namespace, with sealed fields opened (`audit_text.reveal_changes`).

  A test writes data for two people through the real persistence API (memories, a revoked memory, an episode log row, a pending approval, a sealed audit row) and checks that the export of person A holds each of A's items.
* **E2. Isolation.** The export of A holds **no** text of person B, checked by searching the output for B's unique strings.
* **E3. After erasure.** For a person who was erased, the export says so, and the erased fields read `[erased]`. It never fails.
* **E4. Not for the agent.**
  * The command refuses to run when `DELENTIA_AGENT_SHELL` is set.
  * The sandbox refuses a command that contains `memory export`.
  * No MCP tool exposes it, and a test pins that the tool list has no such tool.
* **E5. Safe writing.**
  * It refuses an `--out` that already exists (Zero-Delete: never overwrite).
  * The file is written with owner-only permissions where the OS supports it.
  * An audit row `person_data_export` records the namespace, the file's SHA-256 and the counts, **never the content**.
* **E6. Self-describing.** The export carries `schema`, `namespace`, `generated_at`, the tool version, and a `not_included` list naming what is not in it (backups, the separate skills database, files in the workspace, anything outside this database).

## R. Retention report and soft retention

`delentia memory retention --older-than-days N [--namespace X] [--revoke --confirm X]`.

* **R1. Report, read-only by default.** It lists, per namespace, how many live memories and how many rows of each namespaced table are older than N days. It changes nothing, and a test checks the database bytes are unchanged.
* **R2. `--revoke`** soft-revokes the live memories older than N days for **one** namespace, which must be repeated in `--confirm`.
  * It uses `Persistence.revoke_memory` with the reason `retention: older than N days`.
  * The rows stay on disk (Zero-Delete) and are no longer recalled.
  * It never touches another namespace, and never touches a pinned memory unless `--include-pinned` is given.
* **R3. Honest wording.** The command's output and help say that revoking is **not erasure**: the text stays in the database until a signed `memory erase`.
* **R4. Not for the agent.** The same guard as E4 for `--revoke` (the report alone is read-only and harmless, but the whole command refuses in the agent shell for simplicity).
* **R5.** `N` must be a whole number of days, at least 1. Anything else is refused.

## C. The address of a crawled or browsed page goes through the sovereignty policy

* **C1.** `delentia_crawl_url` and `delentia_browse_page` call `egress_policy.check_egress(url, url, operator=...)` **before** any network request.
  * If refused, the result is `{"error": ..., "refused_by": "sovereignty_policy"}` and no request reaches the server, checked with a local server that counts requests.
* **C2.** If the policy would **redact** the address (it carries personal data and the policy says `redact`), the page is not fetched. A changed address would be a different page, so redaction cannot help here. This is the same rule as `browser_act`.
* **C3. No policy, no change.** With no sovereignty policy, both tools behave exactly as before, and their existing tests pass unchanged.
* **C4.** A local address that the owner allowed (`DELENTIA_CRAWL_ALLOW_PRIVATE=1`) counts as `LOCAL` and is not cross-border. This is the same `hosting_for_url` as web search.

## Pass rule

All of E1-E6, R1-R5 and C1-C4 hold as named tests. The related existing suites still pass:
* erasure, sovereignty and breadth (crawl, search);
* sandbox;
* gate properties;
* effect inventory;
* the tool-list tests.

If a check fails, the code is fixed, not the check. A check that turns out to be wrong is changed only with a dated note here saying why.

## Limits stated before the work

* The export reads this database only. Data a person gave to a model provider, to a chat platform or to a backup is outside it, and the export says so.
* Retention here is a report plus a soft revoke. Real deletion stays the signed, irreversible `memory erase`. An automatic, scheduled retention is a separate decision for the owner (it would need its own rule for Zero-Delete).
* None of this has been reviewed by a lawyer. The documents call it "designed to support" these rights, never "compliant".
