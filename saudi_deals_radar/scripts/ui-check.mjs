// Optional browser check of the public page with fixture data (needs Playwright + Chrome).
// Usage: node scripts/ui-check.mjs <outDir>   -> writes mobile/desktop screenshots, exits non-zero on failure.
import { chromium } from "playwright";
import http from "node:http";
import fs from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = process.argv[2] || os.tmpdir();
const root = await fs.mkdtemp(path.join(os.tmpdir(), "radar-ui-"));
for (const f of ["index.html", "app.js", "styles.css"]) await fs.copyFile(path.join(here, "../public", f), path.join(root, f));
await fs.mkdir(path.join(root, "data"));
const now = Date.now();
const img = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200"><rect width="200" height="200" fill="#ddd"/></svg>');
const deal = (o) => ({ id: o.id, store: o.store, sourceKey: o.id, marketChannel: o.ch || "saudi", category: o.cat || "عطور", title: o.title, productUrl: "https://example.com/p/" + o.id, imageUrl: img, currentPrice: o.now, previousPrice: o.prev, currency: "SAR", discountPercent: Math.floor(((o.prev - o.now) / o.prev) * 1000) / 10, savings: o.prev - o.now, evidenceGrade: o.g, evidenceLabelAr: o.g === "A" ? "خصم مؤكد تاريخيًا من مراقبتنا للسعر" : "السعر السابق معلن من المتجر — غير مثبت بتاريخ مستقل بعد", availability: "in_stock", verifiedAt: new Date(now - 3600e3).toISOString(), monitoredDays: o.g === "A" ? 21 : 0, priceChecks: o.g === "A" ? 40 : 1, lowestSinceMonitoring: o.g === "A", landedCost: { noteAr: "سعر المنتج فقط؛ الشحن والرسوم غير محسوبة" }, score: o.score || 70, sar: { current: o.now } });
const deals = [
  deal({ id: "a", store: "متجر العود", title: "عطر عود ملكي 50 مل", now: 140, prev: 500, g: "A", score: 90 }),
  deal({ id: "b", store: "متجر الأزياء", title: "عباية سوداء", now: 120, prev: 260, g: "B", cat: "ملابس" }),
  deal({ id: "c", store: "واجهة عالمية", title: "Coat", now: 20, prev: 230, g: "B", ch: "global", cat: "ملابس" }),
  { ...deal({ id: "d", store: "قديم", title: "Old v4 deal", now: 90, prev: 100, g: "B" }), evidenceGrade: undefined, discountPercent: 10 },
];
const write = (gen) => Promise.all([
  fs.writeFile(path.join(root, "data/deals.json"), JSON.stringify({ engine: "v5", generatedAt: gen, deals })),
  fs.writeFile(path.join(root, "data/ops-status.json"), JSON.stringify({ generatedAt: gen, metrics: { LAST_SUCCESSFUL_SCAN: gen, NEXT_SCHEDULED_SCAN: new Date(now + 3 * 3600e3).toISOString(), SOURCES_DISCOVERED: 167, SOURCES_CONNECTED: 20, SOURCES_WORKING: 12, SOURCES_PRODUCING_DEALS: 3, SOURCES_BLOCKED: 9, PRODUCTS_EXTRACTED: 2400, PRODUCTS_REJECTED: 2390, LIVE_VERIFIED_DEALS: 3, PRICE_HISTORY_UNITS: 2400, ERROR_RATE: 12.5 }, rejectionReasons: [{ labelAr: "خصم أقل من 50%", count: 2000 }] })),
]);
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json" };
const server = http.createServer(async (req, res) => {
  try { const p = path.join(root, decodeURIComponent(new URL(req.url, "http://x").pathname.replace(/\/$/, "/index.html"))); res.writeHead(200, { "content-type": types[path.extname(p)] || "text/plain" }); res.end(await fs.readFile(p)); }
  catch { res.writeHead(404); res.end(); }
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined });
const errors = [];
try {
  await write(new Date(now - 3600e3).toISOString());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  page.on("pageerror", e => errors.push(String(e))); page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await page.goto(base); await page.waitForSelector(".card");
  assert.equal(await page.locator(".card").count(), 2, "saudi tab shows the 2 qualified Saudi deals; the non-graded 10% deal is hidden");
  assert.equal(await page.locator("#stale").isHidden(), true);
  assert.equal(await page.locator("#nationalDay").isHidden(), true, "no seasonal deals -> no seasonal banner");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert.ok(overflow <= 1, `no horizontal overflow on mobile (${overflow}px)`);
  await page.selectOption("#band", "70");
  assert.equal(await page.locator(".card").count(), 1, "70-79% band");
  await page.selectOption("#band", "all");
  await page.selectOption("#view", "gradeA");
  assert.equal(await page.locator(".card").count(), 1, "grade A only");
  await page.selectOption("#view", "all");
  await page.click('[data-mode="global"]');
  assert.equal(await page.locator(".card").count(), 1, "global tab");
  await page.click('[data-mode="saudi"]');
  await page.locator("#ops summary").click();
  assert.match(await page.locator("#opsBody").innerText(), /مصادر تنتج عروضًا/);
  await page.screenshot({ path: path.join(outDir, "radar-mobile.png"), fullPage: true });
  // stale data must be announced
  await write(new Date(now - 30 * 3600e3).toISOString());
  await page.reload(); await page.waitForSelector(".card");
  assert.equal(await page.locator("#stale").isVisible(), true, "stale banner");
  const desk = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  await desk.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await desk.goto(base); await desk.waitForSelector(".card");
  await desk.screenshot({ path: path.join(outDir, "radar-desktop.png"), fullPage: true });
  assert.deepEqual(errors.filter(e => !/net::ERR_FAILED|ERR_ABORTED|fonts/i.test(e)), []);
  console.log("UI_CHECK_OK");
} finally { await browser.close(); server.close(); await fs.rm(root, { recursive: true, force: true }); }
