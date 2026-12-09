// Run with: npm run test:settingshelp  (node 22.6+, no test framework). Round 120O (D5), criteria H1-H3.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SETTINGS, searchSettings } from "./settings-index.ts";
import { GUIDES, guideUrl } from "./help-links.ts";
import { allItems } from "./nav-model.ts";

const here = dirname(fileURLToPath(import.meta.url));
let n = 0;
const test = (name, fn) => { fn(); n++; console.log("ok -", name); };

test("every setting has both languages and links to a real page or a real Settings anchor (H1)", () => {
  const pages = new Set(allItems().map((i) => i.href));
  const settingsSrc = readFileSync(resolve(here, "../app/settings/page.tsx"), "utf8");
  for (const e of SETTINGS) {
    assert.ok(e.title.en && e.title.th && e.what.en && e.what.th, e.id);
    if (e.href.startsWith("/settings#")) {
      const anchor = e.href.split("#")[1];
      assert.ok(settingsSrc.includes(`id="${anchor}"`), `Settings has no id="${anchor}"`);
    } else {
      assert.ok(pages.has(e.href), `${e.href} is not a Desk page`);
    }
  }
  assert.equal(new Set(SETTINGS.map((e) => e.id)).size, SETTINGS.length);
});
test("Thai and English words find the same entry; nonsense finds nothing; empty is everything (H2)", () => {
  assert.ok(searchSettings("โทเคน").some((e) => e.id === "api"));
  assert.ok(searchSettings("token").some((e) => e.id === "api"));
  assert.ok(searchSettings("TOKEN").some((e) => e.id === "api"));
  assert.ok(searchSettings("windows hello").some((e) => e.id === "devices"));
  assert.ok(searchSettings("เพดาน").some((e) => e.id === "safety"));
  assert.deepEqual(searchSettings("xyz-nothing"), []);
  assert.equal(searchSettings("   ").length, SETTINGS.length);
});
test("every guide in the Help panel exists in both languages (H3)", () => {
  for (const g of GUIDES) {
    for (const lang of ["TH", "EN"]) {
      const file = resolve(here, `../../../../docs/demo/${g.file}_${lang}.md`);
      assert.ok(existsSync(file), `missing ${g.file}_${lang}.md`);
    }
    assert.match(guideUrl(g, "th"), /_TH\.md$/);
  }
});
console.log(`${n} tests passed`);
