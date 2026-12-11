// Run with: npm run test:nav  (node 22.6+, no test framework)
import assert from "node:assert/strict";
import { GROUPS, SIMPLE, PHONE, allItems, groupOf, parseMode, railItems, contextGroups, clicksTo, contextOpenByDefault } from "./nav-model.ts";

let n = 0;
const test = (name, fn) => { fn(); n++; console.log("ok -", name); };

// The pages of the flat menu (/team added in Round 120, /inbox, /usage, /connect and /library in Round 120O) before the regrouping (Status is always shown on its own and is not part of a group).
const BEFORE = ["/inbox", "/chat", "/sessions", "/team", "/subagents", "/growth", "/memory", "/algorithms", "/governance", "/fdia", "/forge", "/hooks", "/learning", "/law", "/safety",
  "/approvals", "/signatures", "/library", "/checkpoints", "/identity", "/sovereignty", "/jitna", "/audit", "/connect", "/llm", "/usage", "/skills", "/tools", "/cron", "/channels", "/experiments"];

test("every page of the old menu is still reachable, exactly once", () => {
  const now = allItems().map((i) => i.href).sort();
  assert.deepEqual(now, [...BEFORE].sort());
  assert.equal(new Set(now).size, now.length);
});
test("five groups, none empty", () => {
  assert.equal(GROUPS.length, 5);
  assert.ok(GROUPS.every((g) => g.items.length > 0));
});
test("Simple mode only lists pages that exist in the full menu, and keeps approvals", () => {
  const all = new Set(allItems().map((i) => i.href));
  assert.ok(SIMPLE.every((i) => all.has(i.href)));
  assert.ok(SIMPLE.some((i) => i.href === "/approvals"));      // nothing about control is hidden in Simple mode
  assert.ok(SIMPLE.length < 8);
});
test("a path finds its group, including pages below it", () => {
  assert.equal(groupOf("/approvals"), "gates");
  assert.equal(groupOf("/sessions/abc"), "work");
  assert.equal(groupOf("/llm"), "connect");
  assert.equal(groupOf("/"), null);
  assert.equal(groupOf("/settings"), null);
});
test("Simple is the default for anything that is not exactly 'advanced'", () => {
  assert.equal(parseMode(null), "simple");
  assert.equal(parseMode(undefined), "simple");
  assert.equal(parseMode("garbage"), "simple");
  assert.equal(parseMode("advanced"), "advanced");
});
// Round 120O (D2), criteria research/DESK_RAIL_D2_CRITERIA_R120.md R2
test("every page and Status is at most 2 clicks away, on the rail and on the phone bar", () => {
  for (const surface of ["rail", "phone"]) {
    for (const href of ["/", ...allItems().map((i) => i.href)]) {
      assert.ok(clicksTo(href, surface) <= 2, `${href} on ${surface}`);
    }
  }
});
test("the rail is Status plus the Simple pages, and the phone bar keeps approvals and the inbox", () => {
  assert.deepEqual(railItems().map((i) => i.href), ["/", ...SIMPLE.map((i) => i.href)]);
  assert.ok(PHONE.some((i) => i.href === "/approvals") && PHONE.some((i) => i.href === "/inbox"));
  assert.ok(PHONE.length <= 4);                                // plus More = 5 at 375 px
});
test("the context bar lists every group, the current one first", () => {
  const g = contextGroups("/audit");
  assert.equal(g[0].id, "gates");
  assert.equal(g.length, 5);
  assert.deepEqual(contextGroups("/").map((x) => x.id), GROUPS.map((x) => x.id));
});
test("the context bar opens by default in Advanced, closed in Simple, and a saved choice wins", () => {
  assert.equal(contextOpenByDefault("advanced", null), true);
  assert.equal(contextOpenByDefault("simple", null), false);
  assert.equal(contextOpenByDefault("simple", "open"), true);
  assert.equal(contextOpenByDefault("advanced", "closed"), false);
});
console.log(`${n} tests passed`);
