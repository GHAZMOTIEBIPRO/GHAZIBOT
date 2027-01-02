// Optional browser check of the public page with fixture data (needs Playwright + Chrome).
// Usage: node scripts/ui-check.mjs <outDir>   -> writes mobile/desktop screenshots, exits non-zero on failure.
import { chromium } from "playwright";
import { buildCatalogShards } from "./v6/catalog-shards.mjs";
import http from "node:http";
import fs from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = process.argv[2] || os.tmpdir();
const root = await fs.mkdtemp(path.join(os.tmpdir(), "radar-ui-"));
for (const f of ["index.html", "app.js", "styles.css","manifest.webmanifest","icon.svg","sw.js","radar192.png","radar512.png"]) await fs.copyFile(path.join(here, "../public", f), path.join(root, f));
await fs.cp(
  path.join(here, "../public/vendor"),
  path.join(root, "vendor"),
  { recursive: true }
);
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
// separate sections below 50%: 30–49% and 10–29% (offers.json) — never shown in the main section
const offers = [
  { ...deal({ id: "o1", store: "متجر البقالة", title: "قهوة عربية 500 غ", now: 60, prev: 100, g: "B", cat: "منوع" }), tier: "30-49" },
  { ...deal({ id: "o2", store: "متجر البقالة", title: "تمر سكري 1 كغ", now: 80, prev: 100, g: "B", cat: "منوع" }), tier: "10-29" },
  { ...deal({ id: "o3", store: "متجر الصيدلية", title: "واقي شمس 50 مل", now: 85, prev: 100, g: "B", cat: "عناية" }), tier: "10-29" },
];
const write = (gen) => Promise.all([
  fs.writeFile(path.join(root, "data/deals.json"), JSON.stringify({ engine: "v5", generatedAt: gen, deals })),
  fs.writeFile(path.join(root, "data/offers.json"), JSON.stringify({ engine: "v6", generatedAt: gen, offers })),
  fs.writeFile(path.join(root, "data/coupons.json"), JSON.stringify({ engine: "v6", generatedAt: gen, policy: { noteAr: "أكواد يعلنها المتجر نفسه" }, coupons: [{ id: "s:SAVE20", sourceKey:"a", code: "SAVE20", store: "متجر العود", status: "official_announcement", statusAr: "معلن من المتجر على موقعه — لم يُجرَّب", discountType: "percent", discountValue: 20, minOrder: 200, sourceUrl: "https://example.com/", lastVerified: gen, evidenceText: "استخدم كود SAVE20" }, { id: "s:OLD20", code: "OLD20", store: "متجر قديم", status: "official_announcement", sourceUrl: "https://example.com/", lastVerified: new Date(now - 49 * 3600e3).toISOString() }, { id: "s:END20", code: "END20", store: "متجر قديم", status: "official_announcement", sourceUrl: "https://example.com/", lastVerified: gen, expiryText: "2000-01-01" }] })),
  fs.writeFile(path.join(root, "data/catalog.json"), JSON.stringify({ engine: "v6", generatedAt: gen, fields: ["id", "sourceKey", "store", "title", "category", "price", "currency", "url", "image", "seenAt", "low30", "high30", "matchKey", "brand"], items: [["1", "a", "متجر أ", "غسالة سامسونج 9 كيلو", "أجهزة منزلية", 1499, "SAR", "https://example.com/a", null, Math.floor(now / 60000), 1399, 1599, "m1", "Samsung"], ["2", "b", "متجر ب", "غسالة سامسونج 9 كيلو", "أجهزة منزلية", 1299, "SAR", "https://example.com/b", null, Math.floor(now / 60000), null, null, "m1", "Samsung"], ["4", "c", "متجر دولي", "غسالة سامسونج 9 كيلو", "أجهزة منزلية", 99, "USD", "https://example.com/d", null, Math.floor(now / 60000), null, null, "m1", "Samsung"], ["5", "e", "متجر غير مطابق", "غسالة سامسونج 9 كيلو", "أجهزة منزلية", 50, "SAR", "https://example.com/e", null, Math.floor(now / 60000), null, null, null, "Samsung"], ["6", "f", "متجر قديم", "غسالة سامسونج 9 كيلو", "أجهزة منزلية", 1, "SAR", "https://example.com/f", null, 1, null, null, "m1", "Samsung"], ["3", "b", "متجر ب", "مكنسة دايسون", "أجهزة منزلية", 2100, "SAR", "https://example.com/c", null, Math.floor(now / 60000), null, null, "m2", "Dyson"]] })),
  fs.writeFile(path.join(root, "data/ops-status.json"), JSON.stringify({ generatedAt: gen, metrics: { LAST_SUCCESSFUL_SCAN: gen, NEXT_SCHEDULED_SCAN: new Date(now + 3 * 3600e3).toISOString(), SOURCES_DISCOVERED: 167, SOURCES_CONNECTED: 20, SOURCES_WORKING: 12, SOURCES_PRODUCING_DEALS: 3, SOURCES_BLOCKED: 9, PRODUCTS_EXTRACTED: 2400, PRODUCTS_REJECTED: 2390, LIVE_VERIFIED_DEALS: 3, OFFERS_30_49: 1, OFFERS_10_29: 2, CATALOG_ITEMS: 1000, COUPONS_TOTAL: 1, MARKET_CENSUS: { merchantDomains: 50 }, PRICE_HISTORY_UNITS: 2400, ERROR_RATE: 12.5 }, rejectionReasons: [{ labelAr: "خصم أقل من 50%", count: 2000 }] })),
]);
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml" };
const server = http.createServer(async (req, res) => {
  try { const p = path.join(root, decodeURIComponent(new URL(req.url, "http://x").pathname.replace(/\/$/, "/index.html"))); const body = await fs.readFile(p); res.writeHead(200, { "content-type": types[path.extname(p)] || "text/plain" }); res.end(body); }
  catch { res.writeHead(404); res.end(); }
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}/`;
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined });
const errors = [];
try {
  await write(new Date(now - 3600e3).toISOString());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  page.on("pageerror", e => errors.push(String(e))); page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.route(/fonts\.(googleapis|gstatic)\.com|raw\.githubusercontent\.com/, r => r.abort()); // live channel down -> local fallback
  await page.goto(base); await page.waitForSelector(".card");
  await page.waitForFunction(()=>document.querySelectorAll(".card").length===6);
  await page.click('[data-section="main"]');
  await page.click("#refineButton");
  await page.click('[data-mode="saudi"]');
  assert.equal(await page.locator(".brand-mark").count(), 1);
  assert.match(await page.title(), /GHAZI RADAR/);
  assert.equal(await page.locator(".card").count(), 2, "saudi tab shows the 2 qualified Saudi deals; the non-graded 10% deal is hidden");
  assert.equal(await page.locator("#stale").isHidden(), true);
  assert.equal(await page.locator("#nationalDay").isHidden(), true, "no seasonal deals -> no seasonal banner");
  await page.waitForSelector("#grid .linked-code summary");
  await page.selectOption("#view","coupon");
  assert.equal(await page.locator("#grid .card").count(),1);
  await page.click("#grid .linked-code summary");
  assert.match(await page.locator("#grid .linked-code").innerText(),/SAVE20/);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth<=1));
  await page.selectOption("#view","all");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert.ok(overflow <= 1, `no horizontal overflow on mobile (${overflow}px)`);
  await page.fill("#search","٥٠ عُود");
  await page.waitForFunction(()=>document.querySelectorAll(".card").length===1);
  assert.match(await page.locator(".card .title").innerText(), /عود/);
  await page.fill("#search","عبايه");
  await page.waitForFunction(()=>document.querySelector(".card .title")?.textContent.includes("عباية"));
  await page.fill("#search","");
  await page.waitForFunction(()=>document.querySelectorAll(".card").length===2);
  await page.selectOption("#band", "70");
  assert.equal(await page.locator(".card").count(), 1, "70-79% band");
  await page.selectOption("#band", "all");
  await page.selectOption("#view", "gradeA");
  assert.equal(await page.locator(".card").count(), 1, "grade A only");
  await page.selectOption("#view", "all");
  await page.click('[data-mode="global"]');
  assert.equal(await page.locator(".card").count(), 1, "global tab");
  await page.click('[data-mode="saudi"]');
  // separate sections: offers never appear in the main 50%+ section, and each tier shows only its band
  await page.click('[data-section="30-49"]');
  assert.equal(await page.locator(".card").count(), 1, "30–49% section");
  assert.equal(await page.locator("#band").isHidden(), true, "the 50%+ band filter is hidden outside the main section");
  await page.click('[data-section="10-29"]');
  assert.equal(await page.locator(".card").count(), 2, "10–29% section");
  await page.click('[data-section="main"]');
  assert.equal(await page.locator(".card").count(), 2, "main section is unchanged by offers");
  assert.match(await page.locator("#offers1029").innerText(), /2 عرض/);
  await page.click('[data-section="all"]');
  await page.click('[data-mode="all"]');
  assert.equal(await page.locator(".card").count(),6,"all markets and all discount tiers");
  await page.locator("[data-watch]").first().click();
  assert.equal(await page.locator("[data-watch]").first().getAttribute("aria-pressed"),"true");
  await page.click('[data-section="saved"]');
  assert.equal(await page.locator(".card").count(),1);
  assert.match(await page.locator("#watchRows").innerText(),/لم يتغير السعر المرصود/);
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem("radar:watchlist:v1")).length),1);
  await page.reload(); await page.waitForSelector(".card");
  await page.click('[data-section="saved"]');
  assert.equal(await page.locator(".card").count(),1,"saved list survives reload");
  await page.locator("[data-remove-watch]").click();
  assert.equal(await page.locator(".card").count(),0);
  await page.click('[data-section="main"]');
  await page.click("#refineButton");
  await page.click('[data-mode="saudi"]');
  assert.equal(await page.locator(".card").count(),2);

  // discount codes panel: store-announced code with a copy button; deals grid hidden
  await page.click('[data-section="coupons"]');
  await page.waitForSelector("#couponsPanel .coupon");
  assert.equal(await page.locator("#couponsPanel .coupon").count(), 1);
  assert.match(await page.locator("#couponsPanel .coupon").innerText(), /SAVE20/);
  await page.fill("#couponSearch","غير موجود");
  assert.equal(await page.locator("#couponsPanel .coupon").count(),0);
  await page.fill("#couponSearch","save20");
  assert.equal(await page.locator("#couponsPanel .coupon").count(),1);

  assert.equal(await page.locator("#grid").isHidden(), true, "deals grid hidden in the codes section");
  // price comparison: same product in two stores grouped, cheapest first
  const fixture=JSON.parse(await fs.readFile(path.join(root,"data/catalog.json"),"utf8"));
  fixture.items.push(["extra","g","متجر إضافي","حذاء","أحذية",100,"SAR","https://example.com/g",null,Math.floor(now/60000),null,null,null,null]);
  const sharded=buildCatalogShards(fixture);
  for(const [name,body] of sharded.files)await fs.writeFile(path.join(root,"data",name),body);
  await fs.writeFile(path.join(root,"data/catalog-manifest.json"),JSON.stringify(sharded.manifest));
  const compareRequests=[];
  page.on("request",r=>{if(r.url().includes("catalog"))compareRequests.push(r.url());});
  await page.click('[data-section="compare"]');
  await page.waitForSelector("#compareCategory:visible");
  await page.selectOption("#compareCategory","أجهزة منزلية");
  await page.fill("#compareSearch","غسالة");
  await page.waitForSelector(".cmp-group");
  assert.equal(await page.locator(".cmp-group").count(), 3, "different currencies and unproven matches remain separate; stale row excluded");
  assert.equal(await page.locator(".cheapest").count(), 1);
  assert.equal(await page.locator(".deal-filter-heading:visible").count(), 0);
  assert.match(await page.locator(".cmp-row").first().innerText(), /متجر ب/);
  assert.match(await page.locator(".cmp-group").first().innerText(), /الأرخص/);
  assert.ok(!compareRequests.some(u=>u.endsWith("/catalog.json")),"category search never downloads full catalog");
  const other=sharded.manifest.shards.find(s=>s.category==="أحذية");
  assert.ok(!compareRequests.some(u=>u.endsWith(other.file)),"unselected category not downloaded");
  await page.route("**/catalog-shard-*.json",r=>r.abort());
  await page.selectOption("#compareCategory","أحذية");
  await page.waitForFunction(()=>document.querySelector("#compareNote").textContent.includes("الاحتياطية"));
  assert.ok(compareRequests.some(u=>u.endsWith("/catalog.json")),"missing shard falls back to legacy file");
  await page.unroute("**/catalog-shard-*.json");
  await fs.rm(path.join(root,"data/catalog-manifest.json"));
  for(const name of sharded.files.keys())await fs.rm(path.join(root,"data",name));
  await page.click('[data-section="main"]');
  assert.equal(await page.locator("#grid").isHidden(), false);
  assert.equal(await page.locator(".card").count(), 2, "main section restored");
  await page.locator("#opsJump").click();
  assert.equal(await page.locator("#ops").getAttribute("open"), "");
  assert.equal(await page.locator("#opsOverview dd").first().innerText(), "6");
  assert.match(await page.locator("#opsTargets").innerText(), /0\.50%/);
  assert.match(await page.locator("#opsTargets").innerText(), /0\.10%/);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)<=1,"ops dashboard fits mobile");
  assert.match(await page.locator("#opsBody").innerText(), /مصادر تنتج عروضًا/);
  await page.screenshot({ path: path.join(outDir, "radar-mobile.png"), fullPage: true });
  // stale data must be announced
  await write(new Date(now - 30 * 3600e3).toISOString());
  await page.reload(); await page.waitForSelector(".card");
  assert.equal(await page.locator("#stale").isVisible(), true, "stale banner");
  const desk = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  await desk.route(/fonts\.(googleapis|gstatic)\.com|raw\.githubusercontent\.com/, r => r.abort());
  await desk.goto(base); await desk.waitForSelector(".card");
  await desk.screenshot({ path: path.join(outDir, "radar-desktop.png"), fullPage: true });
  assert.deepEqual(errors.filter(e => !/net::ERR_FAILED|ERR_ABORTED|fonts/i.test(e)), []);
  // engine unreachable everywhere -> last good copy from this browser, clearly labelled (404s expected below)
  await fs.rm(path.join(root, "data/deals.json")); await fs.rm(path.join(root, "data/ops-status.json")); await fs.rm(path.join(root, "data/offers.json")); await fs.rm(path.join(root, "data/coupons.json")); await fs.rm(path.join(root, "data/catalog.json"));
  await page.reload(); await page.waitForSelector(".card");
  assert.match(await page.locator("#stale").innerText(), /آخر نسخة محفوظة/);
  // ---- standalone page for the original external host: live channel via raw GitHub, strict CSP ----
  const { execFileSync } = await import("node:child_process");
  execFileSync(process.execPath, [path.join(here, "build-standalone.mjs"), path.join(root, "standalone.html")], { cwd: path.join(here, ".."), stdio: "pipe" });
  await write(new Date(now - 3600e3).toISOString());
  const liveBody = await fs.readFile(path.join(root, "data/deals.json"), "utf8");
  const opsBody = await fs.readFile(path.join(root, "data/ops-status.json"), "utf8");
  const sa = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const saErrors = [];
  sa.on("pageerror", e => saErrors.push(String(e))); sa.on("console", m => { if (m.type() === "error") saErrors.push(m.text()); });
  await sa.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  const offersBody = await fs.readFile(path.join(root, "data/offers.json"), "utf8");
  const couponsBody = await fs.readFile(path.join(root, "data/coupons.json"), "utf8");
  await sa.route(/raw\.githubusercontent\.com\/GHAZMOTIEBIPRO\/GHAZIBOT\/deals-radar-data\/(deals|ops-status|offers|coupons)\.json/, r => r.fulfill({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: r.request().url().includes("coupons") ? couponsBody : r.request().url().includes("ops-status") ? opsBody : r.request().url().includes("offers") ? offersBody : liveBody }));
  await sa.goto(base + "standalone.html"); await sa.waitForSelector(".card");
  await sa.waitForFunction(()=>document.querySelectorAll(".card").length===6);
  assert.equal(await sa.locator(".card").count(), 6, "standalone reads the live channel");
  assert.deepEqual(saErrors.filter(e => /Content Security Policy|Refused/i.test(e)), [], "CSP blocks nothing legitimate");
  // Independent large dataset: no hidden cap on offers, only progressive rendering.
  const many = Array.from({length:137},(_,i)=>deal({id:"many"+i,store:"متجر التجربة",title:"هاتف Test "+i,now:10,prev:30,g:"B"}));
  await fs.writeFile(path.join(root,"data/deals.json"),JSON.stringify({engine:"v5",generatedAt:new Date(now).toISOString(),deals:many}));
  const large=await browser.newPage({viewport:{width:390,height:844}});
  await large.route(/fonts\.(googleapis|gstatic)\.com|raw\.githubusercontent\.com/,r=>r.abort());
  await large.goto(base);
  await large.click('[data-section="main"]');
  await large.waitForFunction(()=>document.querySelectorAll(".card").length===60);
  await large.click("#moreDeals");assert.equal(await large.locator(".card").count(),120);
  await large.click("#moreDeals");assert.equal(await large.locator(".card").count(),137);
  assert.equal(await large.locator("#moreDeals").isHidden(),true);
  await large.fill("#search","١٣٦ TEST");
  await large.waitForFunction(()=>document.querySelectorAll(".card").length===1);
  assert.match(await large.locator(".card .title").innerText(),/136/);
  await large.close();
  // Official production path with scoped PWA assets, using synthetic data.
  await write(new Date(now - 3600e3).toISOString());
  const pwaRoot=path.join(root,"deals");
  await fs.mkdir(pwaRoot);
  await fs.cp(path.join(root,"vendor"),path.join(pwaRoot,"vendor"),{recursive:true});
  for(const f of ["index.html","app.js","styles.css","manifest.webmanifest","icon.svg","sw.js","radar192.png","radar512.png"])await fs.copyFile(path.join(here,"../../public/deals",f),path.join(pwaRoot,f));
  await fs.cp(path.join(root,"data"),path.join(pwaRoot,"data"),{recursive:true});
  const manifest=JSON.parse(await fs.readFile(path.join(pwaRoot,"manifest.webmanifest"),"utf8"));
  assert.equal(manifest.scope,"/deals/");assert.equal(manifest.start_url,"/deals/");
  const pwa=await browser.newPage({viewport:{width:390,height:844}});
  await pwa.route(/fonts\.(googleapis|gstatic)\.com|raw\.githubusercontent\.com/,r=>r.abort());
  await pwa.goto(base+"deals/");await pwa.waitForSelector(".card");
  await pwa.waitForFunction(async()=>!!(await navigator.serviceWorker.getRegistration("/deals/"))?.active);
  await pwa.click('[data-tool="assistantBox"]');
  await pwa.fill("#askRadar","أبي عباية حتى ١٢٠ ريال");
  await pwa.click("#runAsk");
  assert.equal(await pwa.inputValue("#cap"),"120");
  assert.match(await pwa.locator(".card .title").first().textContent(),/عباية/);
  await pwa.click("#hunt");
  assert.match(await pwa.innerText("#huntList"),/عباية/);
  await pwa.locator(".facts > summary").first().click();
  await pwa.locator("[data-basket]").first().click();
  assert.match(await pwa.innerText("[data-list]"),/عباية/);
  await pwa.reload();
  await pwa.click('[data-tool="hunts"]');
  assert.match(await pwa.innerText("#huntList"),/عباية/);
  await pwa.click('[aria-controls="radarList"]');
  await pwa.fill("#wanted","عباية، عود 50، غيرموجود 99988");
  await pwa.click("#matchList");
  assert.match(await pwa.innerText(".coverage"), /2 من 3/);
  assert.equal(await pwa.locator("#matchReport [data-pick]").count(),2);
  await pwa.check('[data-done="0"]');
  await pwa.click(".coverage button");
  assert.equal(await pwa.locator('[data-line="0"]').isVisible(),false);
  await pwa.click('[aria-controls="circulars"]');
  await pwa.selectOption("#myZone","east");
  assert.match(await pwa.locator("#flyers a").first().getAttribute("href"),/brochures\/162$/);
  await pwa.reload();
  assert.equal(await pwa.inputValue("#myZone"),"east");
  assert.match(await pwa.inputValue("#wanted"),/عباية/);
  await pwa.click('[aria-controls="radarList"]');
  await pwa.click("#matchList");
  assert.ok(await pwa.isChecked('[data-done="0"]'));
  await pwa.click("#clearList");
  assert.equal(await pwa.inputValue("#wanted"),"");
  await pwa.evaluate(()=>Object.defineProperty(window,"BarcodeDetector",{value:undefined}));
  await pwa.click('[data-tool="scanBody"]');
  // EAN-8 96385074 rendered without human-readable digits.
  const png=await pwa.evaluate(()=>{
    const canvas=document.createElement("canvas");
    canvas.width=261;canvas.height=130;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="white";ctx.fillRect(0,0,261,130);ctx.fillStyle="black";
    const bits=["101","0001011","0101111","0111101","0110111","01010","1001110","1110010","1000100","1011100","101"].join("");
    [...bits].forEach((bit,i)=>{if(bit==="1")ctx.fillRect(30+i*3,10,3,110)});
    return canvas.toDataURL().split(",")[1];
  });
  await pwa.setInputFiles("#scanFile",{name:"barcode.png",mimeType:"image/png",buffer:Buffer.from(png,"base64")});
  await pwa.waitForFunction(()=>document.querySelector("#scanText").value==="96385074",null,{timeout:5000});
  await pwa.close();
  console.log("UI_CHECK_OK");
} finally { await browser.close(); server.close(); await fs.rm(root, { recursive: true, force: true }); }
