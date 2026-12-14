"use strict";
// Log-only check of the production pages: does the live site serve this build's «حالة المنصة»
// card and the data-state line? Nothing is stored or sent.
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch();
  const out = {};
  for (const host of ["https://ghazibot.vercel.app/", "https://ghazir.vercel.app/"]) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const row = { host };
    try {
      const res = await page.goto(host, { waitUntil: "domcontentloaded", timeout: 45000 });
      row.http = res ? res.status() : null;
      row.script = await page.$eval('script[src*="radar.js"]', (e) => e.getAttribute("src")).catch(() => null);
      row.tabs = await page.$$eval("[data-gr-section]", (els) => els.map((e) => e.textContent.trim()).filter(Boolean)).catch(() => null);
      await page.waitForFunction(() => document.querySelectorAll("#gr-facts .gr-fact").length > 1, null, { timeout: 30000 }).catch(() => {});
      row.data_fact = await page.$$eval("#gr-facts .gr-fact", (els) => (els.map((e) => e.textContent).find((t) => /حالة البيانات/.test(t)) || "").slice(0, 220));
      // liquidity facts (liquidity_monitor.json) and the New York Fed notice that must accompany SOFR
      row.liquidity_facts = await page.$$eval("#gr-facts .gr-fact", (els) => els.map((e) => e.textContent)
        .filter((t) => /إعانة البطالة|SOFR/.test(t)).map((t) => t.slice(0, 220)));
      row.nyfed_notice = await page.$$eval("#gr-facts .gr-fact-note", (els) => els.map((e) => e.textContent.slice(0, 120)));
      // liquidity card on the indices tab: computed reading, both charts drawn, the NY Fed notice
      await page.waitForSelector(".gr-liq", { timeout: 20000 }).catch(() => {});
      await page.waitForFunction(() => [...document.querySelectorAll(".gr-liq-chart")].every((b) => b.dataset.ready), null,
        { timeout: 20000 }).catch(() => {});
      row.liquidity_card = await page.evaluate(() => {
        const card = document.querySelector(".gr-liq");
        if (!card) return null;
        return { lines: [...card.querySelectorAll(".gr-liq-lines li")].map((e) => e.textContent.slice(0, 200)),
          charts: [...card.querySelectorAll(".gr-liq-chart")].map((b) => ({ chart: b.dataset.chart, ready: b.dataset.ready || null,
            canvas: b.querySelectorAll("canvas").length })),
          captions: [...card.querySelectorAll(":scope > p.gr-muted")].map((e) => e.textContent.slice(0, 160)),
          notice: !!card.querySelector(".gr-fact-note") };
      }).catch(() => null);
      await page.click('[data-gr-section="more"]');
      await page.waitForSelector(".gr-platform .gr-state", { timeout: 15000 });
      row.blocks = await page.$$eval(".gr-platform .gr-state", (els) => els.map((e) => ({ state: e.dataset.state,
        title: e.querySelector("h3").textContent.trim(), line: e.querySelector("p").textContent.trim().slice(0, 200) })));
      row.source_rows = await page.$$eval(".gr-platform li[data-state]", (els) => els.length);
    } catch (err) {
      row.error = String(err.message || err).slice(0, 200);
    }
    out[host] = row;
    await page.close();
  }
  console.log("LIVE " + JSON.stringify(out));
  await browser.close();
})();
