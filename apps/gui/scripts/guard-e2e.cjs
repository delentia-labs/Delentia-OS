// R9 of research/AUTONOMY_MODES_V01_CRITERIA_R117.md: the Guard switch end to end, in a real browser, against a real `delentia serve`.
// Needs: `npm run build` (the static Desk in out/, served on DESK, e.g. any static server that maps /chat to chat.html), a throw-away
// `DELENTIA_HOME=<tmp> delentia serve --port 8765` on API, and the Playwright that ships with the machine.
//   GUARD_API=http://127.0.0.1:8765 GUARD_DESK=http://127.0.0.1:3901 node scripts/guard-e2e.cjs <screenshot folder>
// It changes the stored mode of the Desk namespace of that server: never point it at a server with real data.
const { chromium } = require("playwright");
const API = process.env.GUARD_API || "http://127.0.0.1:8765";
const DESK = process.env.GUARD_DESK || "http://127.0.0.1:3901";
const SHOTS = process.argv[2] || ".";

async function apiMode() {
  return (await (await fetch(`${API}/v1/desk/autonomy`)).json()).mode;
}

(async () => {
  const results = [];
  const ok = (name, cond) => { results.push(`${cond ? "ok" : "FAIL"} - ${name}`); };
  const browser = await chromium.launch();
  for (const lang of ["th", "en"]) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
    await ctx.addInitScript(([l, gw]) => { localStorage.setItem("delentia-desk-lang", l); localStorage.setItem("delentia_desk_mode", "advanced"); localStorage.setItem("delentia_gateway", gw); }, [lang, API]);
    const page = await ctx.newPage();
    await fetch(`${API}/v1/desk/autonomy`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ mode: "flow" }) });
    await page.goto(`${DESK}/chat`);
    const group = page.locator('div[role="radiogroup"]').first();
    await group.waitFor({ timeout: 20000 });
    const strictBtn = group.locator('button[role="radio"]').nth(1);
    await page.waitForFunction(() => !document.querySelectorAll('div[role="radiogroup"] button[role="radio"]')[1]?.disabled, null, { timeout: 20000 });
    ok(`${lang}: the switch starts on flow`, (await group.locator('button[aria-checked="true"]').innerText()).includes(lang === "th" ? "ลื่นไหล" : "Flow"));
    await strictBtn.click();
    const notice = page.locator('p[role="status"]').filter({ hasText: lang === "th" ? "เลิกทำ" : "Undo" });
    await notice.waitFor({ timeout: 10000 });
    ok(`${lang}: one click on strict stores strict on the server`, (await apiMode()) === "strict");
    ok(`${lang}: the status line shows the guard`, (await page.locator("footer").innerText()).includes(lang === "th" ? "การคุม: เข้มงวด" : "Guard: Strict"));
    ok(`${lang}: the notice offers Undo`, (await notice.innerText()).includes(lang === "th" ? "เลิกทำ" : "Undo"));
    await page.locator('button[aria-label]').filter({ hasText: "?" }).first().click();
    const explain = await page.locator("text=" + (lang === "th" ? "ทั้งสองโหมด" : "In both modes")).first().isVisible();
    ok(`${lang}: "?" explains both modes from the server`, explain);
    await page.screenshot({ path: `${SHOTS}/desk_${lang}_strict_1280.png` });
    await page.keyboard.press("Alt+Shift+G");
    await page.waitForTimeout(800);
    ok(`${lang}: Alt+Shift+G toggles back to flow`, (await apiMode()) === "flow");
    await page.locator('p[role="status"] button').filter({ hasText: lang === "th" ? "เลิกทำ" : "Undo" }).click().catch(() => {});
    await page.waitForTimeout(800);
    ok(`${lang}: Undo returns to strict`, (await apiMode()) === "strict");
    await ctx.close();
  }
  // phone width: one button that opens the cards
  const phone = await browser.newContext({ viewport: { width: 375, height: 800 }, deviceScaleFactor: 2 });
  await phone.addInitScript((gw) => { localStorage.setItem("delentia-desk-lang", "th"); localStorage.setItem("delentia_gateway", gw); }, API);
  const p = await phone.newPage();
  await p.goto(`${DESK}/chat`);
  const btn = p.locator('button[aria-expanded]').filter({ hasText: "การคุม" }).first();
  await btn.waitFor({ timeout: 20000 });
  await btn.click();
  ok("375 px: the guard button opens two cards", (await p.locator('div[role="radiogroup"] button[role="radio"]:visible').count()) === 2);
  await p.screenshot({ path: `${SHOTS}/desk_th_cards_375.png` });
  await phone.close();
  // settings page cards
  const s = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  await s.addInitScript((gw) => { localStorage.setItem("delentia-desk-lang", "th"); localStorage.setItem("delentia_gateway", gw); }, API);
  const sp = await s.newPage();
  await sp.goto(`${DESK}/settings`);
  await sp.locator("text=การคุมเริ่มต้น").waitFor({ timeout: 20000 });
  await sp.locator('button[role="radio"]').filter({ hasText: "ลื่นไหล" }).first().click();
  await sp.waitForTimeout(800);
  ok("settings: a card stores flow", (await apiMode()) === "flow");
  await sp.screenshot({ path: `${SHOTS}/settings_th_1280.png`, fullPage: true });
  await s.close();
  // API down: the switch is disabled
  await browser.close();
  console.log(results.join("\n"));
  process.exit(results.some((r) => r.startsWith("FAIL")) ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
