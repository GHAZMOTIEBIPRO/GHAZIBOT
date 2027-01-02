// Unit tests for V6 modules: store verification, discovery, seasons, auditor, scheduler. No network.
import "./v6/public-projects-test.mjs";
import "./v6/scan-depth-test.mjs";
import assert from "node:assert/strict";
import { storeSignals, decideStatus, shippingEvidenceForStatus, policyLink, identityLevel, identityConflicts } from "./v6/verify-store.mjs";
import { storesFromCdx, merchantLinks, looksLikeStore, siteName, addCandidates, probeQueue, promotedSources, runDiscovery, commerceMap, crawlDirectory } from "./v6/discovery.mjs";
import { activeSeasons, seasonBoost } from "./v6/seasons.mjs";
import { structuredHtmlPrevious, runJsonLd } from "./v5/adapters/jsonld.mjs";
import { collapseSizes, collapseTranslations } from "./v6/collapse.mjs";
import { cleanText } from "./v5/normalize.mjs";
import { extractCoupons, mergeCoupons } from "./v6/coupons.mjs";
import { classifyProductCategory } from "./core.mjs";
import { importMerchantRows, censusMetrics } from "./v5/market-census.mjs";
import { provisionalSources } from "./v6/discovery.mjs";
import { tawfeerCoupons,tawfeerStores,validExternalCoupon } from "./v5/tawfeer.mjs";
import { rotatingCatalogPage, scanSalePages } from "./v5/catalog-cursor.mjs";
import { runShopify } from "./v5/adapters/shopify.mjs";
import { runWoo } from "./v5/adapters/woocommerce.mjs";
import { buildCatalog, CATALOG_MAX_ITEMS, CATALOG_MAX_BYTES } from "./v6/catalog.mjs";
import { buildCatalogShards, verifyCatalogShards, SHARD_MAX_BYTES } from "./v6/catalog-shards.mjs";
import { partialOfferKey, retainUnvisitedOffer } from "./v6/partial-offers.mjs";
import { selectTierOffers, OFFERS_MAX_PER_TIER, OFFERS_MAX_BYTES } from "./v6/offer-budget.mjs";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { auditSample, auditVerdict } from "./v6/auditor.mjs";
import { nextIntervalMs, selectSources, estimateChangeRate, updateSourceState } from "./v5/registry.mjs";
import { PoliteClient } from "./v5/http.mjs";

let n = 0;
const t = (name, fn) => { const r = fn(); if (r && typeof r.then === "function") return r.then(() => { n++; }); n++; };
const DAY = 86_400_000, HOUR = 3_600_000, NOW = Date.parse("2026-12-01T10:00:00Z");

// ---------- verification ----------
t("local Shopify store", () => {
  const sig = storeSignals({ origin: "https://www.oud.sa", html: `<html lang="ar"><script>Shopify.currency = {"active":"SAR","rate":"1.0"}; Shopify.country = "SA";</script> الرقم الضريبي: 310123456700003 واتساب +966 50 123 4567 ادفع عبر مدى</html>` });
  assert.ok(sig.tld_sa && sig.currency_sar && sig.shopify_visitor_sa && sig.vat_sa && sig.phone_966 && sig.local_payments);
  const d = decideStatus(sig); assert.equal(d.status, "VERIFIED_LOCAL"); assert.equal(shippingEvidenceForStatus(d.status), "local_context");
});
t("international store with Saudi storefront", () => {
  const d = decideStatus(storeSignals({ origin: "https://en-saudi.ounass.com", html: `<span>SAR 120</span><span>SAR 80</span><span>SAR 50</span>` }));
  assert.equal(d.status, "VERIFIED_INTERNATIONAL");
});
t("foreign-currency store is never verified, even with a Saudi registry hint", () => {
  const sig = storeSignals({ origin: "https://shop.example.ae", html: `<script>Shopify.currency = {"active":"AED","rate":"1.0"};</script> we ship to Saudi Arabia` });
  assert.equal(decideStatus(sig, { registryHint: "local" }).status, "SHIPPING_UNCERTAIN");
});
t("one weak signal is not enough", () => {
  assert.equal(decideStatus(storeSignals({ origin: "https://x.com", html: `<html lang="ar">مرحبا</html>` })).status, "UNVERIFIED");
  assert.equal(decideStatus(storeSignals({ origin: "https://x.com", html: `SAR 10 SAR 20` })).status, "SHIPPING_UNCERTAIN");
  assert.equal(decideStatus(storeSignals({ origin: "https://x.com", html: `SAR 10 SAR 20` }), { registryHint: "local" }).status, "SHIPPING_UNCERTAIN"); // hint needs one real signal
  assert.equal(decideStatus(storeSignals({ origin: "https://x.com", html: `<html lang="ar">SAR 10 SAR 20</html>` }), { registryHint: "local" }).status, "VERIFIED_LOCAL");
});
t("policy text can decide; hreflang alone is only supporting", () => {
  const sig = storeSignals({ origin: "https://brand.com", html: `<link hreflang="ar-sa" href="/ar-sa/"> SAR 10 SAR 20`, policyText: "التوصيل إلى جميع مدن السعودية. السجل التجاري 1010123456 هاتف +966 55 123 4567" });
  assert.equal(sig.country_sa, false); assert.equal(sig.hreflang_sa, true);
  assert.equal(decideStatus(sig).status, "VERIFIED_LOCAL");
  assert.equal(policyLink(`<a href="/pages/shipping">سياسة الشحن</a><a href="https://other.com/shipping">x</a>`, "https://brand.com"), "https://brand.com/pages/shipping");
});

t("identity levels and cloned identities", () => {
  const documented = storeSignals({ origin: "https://www.oud-store.com", html: `SAR 10 SAR 20 الرقم الضريبي: 310123456700003 <a href="https://maroof.sa/12345">معروف</a>` });
  assert.deepEqual(documented.vat_ids, ["310123456700003"]);
  assert.equal(identityLevel(documented, "VERIFIED_LOCAL"), "IDENTITY_DOCUMENTED");
  // own .sa / .com.sa domain: SaudiNIC registration requires a Saudi entity -> registry-backed, and with SAR prices it is local
  const registry = storeSignals({ origin: "https://www.decathlon.com.sa", html: `<script>Shopify.currency = {"active":"SAR","rate":"1.0"};</script>` });
  assert.equal(identityLevel(registry, "VERIFIED_LOCAL"), "IDENTITY_REGISTRY_BACKED");
  assert.equal(decideStatus(registry).status, "VERIFIED_LOCAL");
  // a store hosted under a path of a .sa platform does not own that domain
  assert.equal(storeSignals({ origin: "https://platform.sa/some-store", html: "" }).tld_sa, false);
  assert.equal(identityLevel({ vat_sa: true }, "VERIFIED_LOCAL"), "SERVES_SAUDI"); // a number alone documents nothing
  assert.equal(identityLevel({}, "SHIPPING_UNCERTAIN"), "UNVERIFIED");
  const conflicts = identityConflicts([
    { key: "real", origin: "https://www.oud.sa", signals: { vat_ids: ["310123456700003"] } },
    { key: "clone", origin: "https://oud-sale-online.com", signals: { vat_ids: ["310123456700003"] } },
    { key: "same-brand-subdomain", origin: "https://shop.oud.sa", signals: { vat_ids: ["310123456700003"] } },
    { key: "other", origin: "https://other.sa", signals: { cr_ids: ["1010000001"] } },
  ]);
  // the original and every subdomain of it are held too: from the outside we cannot tell which one is the real store
  assert.deepEqual([...conflicts].sort(), ["clone", "real", "same-brand-subdomain"]);
  assert.equal(conflicts.has("other"), false);
  // the same number on the store's own subdomain only is NOT a conflict
  assert.equal(identityConflicts([{ key: "a", origin: "https://www.oud.sa", signals: { vat_ids: ["310123456700003"] } }, { key: "b", origin: "https://shop.oud.sa", signals: { vat_ids: ["310123456700003"] } }]).size, 0);
});

t("structured HTML 'was' price: Magento and SFCC price blocks, first block only, must match current", () => {
  const magento = `<div class="product-info-main"><div class="price-box price-final_price" data-role="priceBox" data-product-id="77"><span class="special-price"><span data-price-amount="149" data-price-type="finalPrice" class="price-wrapper">149 SAR</span></span><span class="old-price"><span data-price-amount="399" data-price-type="oldPrice" class="price-wrapper">399 SAR</span></span></div></div></div>`;
  assert.deepEqual(structuredHtmlPrevious(magento, 149), { previous: 399, source: "magento_oldPrice" });
  assert.equal(structuredHtmlPrevious(magento, 120), null); // block's current price differs from the unit's structured price
  const sfcc = `<div class="price"><span><del><span class="strike-through list"><span class="value" content="499.00">499</span></span></del><span class="sales"><span class="value" content="199.00">199</span></span></span></div>`;
  assert.deepEqual(structuredHtmlPrevious(sfcc, 199), { previous: 499, source: "sfcc_strike_through_list" });
  assert.equal(structuredHtmlPrevious(`<p>was 900 now 100</p>`, 100), null); // free text is never a store-declared price
});
t("Saudi storefront path from the curated store page", () => {
  const s = storeSignals({ origin: "https://www.theoutnet.com", html: `<span>SAR 120</span><span>SAR 80</span>`, storefrontUrl: "https://www.theoutnet.com/en-sa/" });
  assert.equal(s.storefront_sa, true);
  assert.equal(decideStatus(s).status, "VERIFIED_INTERNATIONAL");
});

t("sizes of one product at the same price pair show as one card; different prices never merge", () => {
  const base = { sourceKey: "s", currency: "SAR", currentPrice: 15, previousPrice: 75, evidenceGrade: "B" };
  const ds = [
    { ...base, id: 1, size: "7-8", productUrl: "https://x.sa/products/swim?variant=1", score: 50 },
    { ...base, id: 2, size: "8-9", productUrl: "https://x.sa/products/swim?variant=2", score: 60 },
    { ...base, id: 3, size: "10-11", productUrl: "https://x.sa/products/swim?variant=3", currentPrice: 20 },
    { ...base, id: 4, size: "M", productUrl: "https://x.sa/products/other" },
  ];
  const c = collapseSizes(ds);
  assert.equal(c.length, 3);
  assert.deepEqual(c[0].sizes, ["7-8", "8-9"]);
  assert.equal(c[0].variantCount, 2);
  assert.equal(c[0].score, 60);
  assert.equal(c[1].sizes, undefined); // single unit keeps the plain shape
});

t("site categories are a fixed Arabic set, never a store's raw product type", () => {
  assert.equal(classifyProductCategory({ title: "GIRL'S SURF Swimsuit bottoms MAS 900", category: "Bikini bottom" }), "رياضة");
  assert.equal(classifyProductCategory({ title: "Capped Equestrian Brush", category: "Hoof brush" }), "رياضة");
  assert.equal(classifyProductCategory({ title: "Cordless drill 18V", category: "Power tools" }), "أدوات ومعدات");
  assert.equal(classifyProductCategory({ title: "Washing-up bowl", category: "Washing-up bowl" }), "منوع");
});

t("production classification evidence is explicit, not generic store inference", () => {
  for (const [title, category, expected] of [
    ["إليونور فلات", "Ladies Footwear", "أحذية"],
    ["Terraa / أقراط", "Accessories", "ساعات ومجوهرات"],
    ["طقم بيجامة", "Loungewear", "ملابس"],
    ["شفاط طبخ", "الأجهزة المدمجة", "أجهزة منزلية"],
    ["حافظة آيفون", "Accessories", "جوالات وإلكترونيات"],
    ["Hair Oil", "", "عناية"],
    ["Baby wipes", "", "أطفال"],
    ["أرز بسمتي", "", "سوبرماركت"],
    ["اسم غير معروف", "Accessories", "منوع"]
  ]) assert.equal(classifyProductCategory({title,category}),expected);
});
t("offer compaction preserves non-null proof and recovers eligible rows under a fixed budget", () => {
  const base={discountPercent:40,matchKey:null,variantId:null,sku:null,storeCategory:null,seasonalCampaign:null,seasonalLabel:null,brand:null,size:null,evidenceNote:null,clearance:null,referenceWindow:null,storeVerification:"VERIFIED_LOCAL",evidenceGrade:"B",verifiedAt:"2026-12-12T00:00:00Z",currentPrice:60,previousPrice:100,priceStats:{d7:{min:60}},availability:"in_stock"};
  const rows=Array.from({length:20},(_,i)=>({...base,id:String(i),sku:"sku-"+i}));
  const sample={...rows[0],tier:"30-49"};
  const budget=Buffer.byteLength(JSON.stringify(sample))*20-100;
  const result=selectTierOffers(rows,{maxTierBytes:budget});
  assert.equal(result.offers.length,20);
  assert.equal(result.droppedByBytes,0);
  assert.ok(Buffer.byteLength(JSON.stringify(result.offers))<=budget);
  assert.equal(result.offers[0].sku,"sku-0");
  assert.deepEqual(result.offers[0].priceStats,base.priceStats);
  assert.equal(result.offers[0].verifiedAt,base.verifiedAt);
  assert.equal(result.offers[0].evidenceGrade,"B");
  assert.equal(Object.hasOwn(result.offers[0],"matchKey"),false);
});
t("offer scale: independent tier limits, byte budget and ranked order", () => {
  const rows = [40, 20].flatMap(p => Array.from({ length: 5001 }, (_, i) => ({ id: p + "-" + i, discountPercent: p, title: "عرض سعودي " + i })));
  const x = selectTierOffers(rows);
  assert.equal(OFFERS_MAX_PER_TIER, 5000);
  assert.equal(x.offers.length, 10000);
  assert.equal(x.droppedByCount, 2);
  assert.equal(x.droppedByBytes, 0);
  assert.equal(x.offers[0].id, "40-0");
  assert.equal(x.offers[5000].id, "20-0");
  assert.ok(Buffer.byteLength(JSON.stringify({ offers: x.offers })) < OFFERS_MAX_BYTES);
  const y = selectTierOffers([{ id: "big", discountPercent: 40, title: "س".repeat(500) }, { id: "small", discountPercent: 40 }, { id: "other", discountPercent: 20 }], { maxTierBytes: 140 });
  assert.deepEqual(y.offers.map(r => r.id), ["small", "other"]);
  assert.equal(y.droppedByBytes, 1);
  assert.equal(y.droppedByCount, 0);
});
t("publication gate keeps the sections apart: offers.json only 10–49.99%, never a 50%+ unit or a duplicate", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "radar-gate-"));
  const iso = new Date().toISOString();
  const item = (id, now, was) => ({ id, currentPrice: now, previousPrice: was, discountPercent: Math.floor(((was - now) / was) * 1000) / 10, savings: was - now, priceChecks: 1, monitoredDays: 0, currency: "SAR", evidenceGrade: "B", storeVerification: "VERIFIED_LOCAL", availability: "in_stock", productUrl: "https://x.sa/p", imageUrl: "https://x.sa/i.jpg", verifiedAt: iso });
  const write = (deals, offers) => {
    fs.writeFileSync(path.join(dir, "deals.json"), JSON.stringify({ engine: "v6", dealTtlHours: 12, deals }));
    fs.writeFileSync(path.join(dir, "offers.json"), JSON.stringify({ engine: "v6", dealTtlHours: 12, policy: { minDiscountPercent: 10 }, offers }));
    fs.writeFileSync(path.join(dir, "ops-status.json"), JSON.stringify({ metrics: { SYSTEM_STATUS: "OPERATIONAL" }, rejectionReasons: [] }));
    fs.writeFileSync(path.join(dir, "source-health.json"), JSON.stringify({ sources: [] }));
    fs.writeFileSync(path.join(dir, "review-queue.json"), JSON.stringify({ items: [] }));
    fs.writeFileSync(path.join(dir, "commerce-map.json"), JSON.stringify({ stores: [], totals: {} }));
  };
  const gate = () => { try { execFileSync(process.execPath, ["scripts/validate-output.mjs", dir], { stdio: "pipe" }); return true; } catch { return false; } };
  write([item("a", 40, 100)], [item("b", 70, 100), item("c", 85, 100)]);
  assert.equal(gate(), true);
  write([item("a", 40, 100)], [item("b", 50, 100)]);   // exactly 50% belongs to the main section
  assert.equal(gate(), false);
  write([item("a", 40, 100)], [item("a", 70, 100)]);   // same unit in both files
  assert.equal(gate(), false);
  write([item("a", 40, 100)], [item("b", 70, 100), item("b", 70, 100)]);
  assert.equal(gate(), false);
  write([item("a", 40, 100)], [{ ...item("b", 70, 100), tier: "10-29" }]);
  assert.equal(gate(), false);
  write([item("a", 40, 100)], [item("b", 91, 100)]);   // 9% is below the offers floor
  assert.equal(gate(), false);
  write([item("a", 60, 100)], []);                       // 40% inside deals.json is still refused
  assert.equal(gate(), false);
});

t("bilingual duplicates merge only as a translation pair; entities decode; new categories", () => {
  const base = { sourceKey: "shaker", currency: "SAR", currentPrice: 2649, previousPrice: 5249, evidenceGrade: "B", imageUrl: "https://s.sa/i/espresso.jpg" };
  const ar = { ...base, id: "1", title: "فيليبس آلة إسبريسو", productUrl: "https://s.sa/product/ar" };
  const en = { ...base, id: "2", title: "Philips Espresso Machine", productUrl: "https://s.sa/en/product/en" };
  const other = { ...base, id: "3", title: "Philips Espresso Machine XL", productUrl: "https://s.sa/en/product/xl" }; // same image+price, NOT a translation pair
  const out = collapseTranslations([en, ar, other]);
  assert.equal(out.length, 2);
  assert.equal(out[0].title, "فيليبس آلة إسبريسو");
  assert.equal(out[0].altProductUrl, "https://s.sa/en/product/en");
  assert.equal(collapseTranslations([{ ...ar, imageUrl: "https://s.sa/woocommerce-placeholder.png" }, { ...en, imageUrl: "https://s.sa/woocommerce-placeholder.png" }]).length, 2);
  assert.equal(cleanText("Midea Air Cooler &#8211; 3 Speeds &amp; Remote &#x2013; 4&nbsp;Wheels"), "Midea Air Cooler – 3 Speeds & Remote – 4 Wheels");
  assert.equal(classifyProductCategory({ title: "Samsung Washer and Dryer Front Load" }), "أجهزة منزلية");
  assert.equal(classifyProductCategory({ title: "ال جي منقي هواء – تحكم باللمس" }), "أجهزة منزلية");
  assert.equal(classifyProductCategory({ title: "Rogzelle Mirror Frame" }), "منزل وأثاث");
  assert.equal(classifyProductCategory({ title: "Wall Clock" }), "منزل وأثاث");
  assert.equal(classifyProductCategory({ title: "Dell PowerEdge R450 Server" }), "جوالات وإلكترونيات");
  assert.equal(classifyProductCategory({ title: "THE BIG BAD THEORY Cardigan Black" }), "ملابس");
  assert.equal(classifyProductCategory({ title: "R11 كريب كوري وحرير نص بشت" }), "ملابس");
  assert.equal(classifyProductCategory({ title: "Hostess Wooden Tray" }), "منزل وأثاث");
  assert.equal(classifyProductCategory({ title: "Laptop stand" }), "جوالات وإلكترونيات"); // "top" inside "laptop" is not clothing
});

t("coupons: only codes the store announces in visible text, next to explicit code wording; never guessed", () => {
  const html = `<div class="announcement">خصم 20% على كل المنتجات استخدم كود SAVE20 للطلبات فوق 200 ريال حتى 31/12</div>
    <p>Free shipping with code SHIPFREE on your first order</p>
    <p>Dress code: BLACK tie event</p>
    <p>Enter your postal code 12345</p>
    <script>var promo = "code HIDDEN50";</script>
    <p>use code here at checkout</p>`;
  const c = extractCoupons(html, { sourceKey: "s", store: "متجر", pageUrl: "https://s.sa/", now: Date.UTC(2026, 11, 3) });
  const byCode = Object.fromEntries(c.map(x => [x.code, x]));
  assert.deepEqual(Object.keys(byCode).sort(), ["SAVE20", "SHIPFREE"]);
  assert.equal(byCode.SAVE20.discountType, "percent");
  assert.equal(byCode.SAVE20.discountValue, 20);
  assert.equal(byCode.SAVE20.minOrder, 200);
  assert.equal(byCode.SAVE20.expiryText, "31/12");
  assert.equal(byCode.SAVE20.status, "official_announcement");
  assert.equal(byCode.SHIPFREE.freeShipping, true);
  assert.equal(byCode.SHIPFREE.newCustomersOnly, true);
  // a store re-scanned without the code drops it; an unscanned store keeps it until the TTL
  const t0 = Date.UTC(2026, 11, 3), prev = [{ ...byCode.SAVE20, lastVerified: new Date(t0).toISOString() }, { ...byCode.SHIPFREE, sourceKey: "other", id: "other:SHIPFREE", lastVerified: new Date(t0).toISOString() }];
  const m1 = mergeCoupons(prev, [], { scannedKeys: new Set(["s"]), now: t0 + 3600e3 });
  assert.deepEqual(m1.coupons.map(x => x.id), ["other:SHIPFREE"]);
  const m2 = mergeCoupons(prev, [], { scannedKeys: new Set(), now: t0 + 49 * 3600e3 });
  assert.equal(m2.coupons.length, 0);
});

t("coupons: independent banner terms do not leak across pipe separators", () => {
  const html = '<p>Free delivery on orders of SAR 300+* | or 5% off your first order under SAR 300 with code IWpet — *Terms apply</p>';
  const [c] = extractCoupons(html, { sourceKey: "s", store: "S", pageUrl: "https://s.sa/" });
  assert.equal(c.code, "IWPET");
  assert.equal(c.discountValue, 5);
  assert.equal(c.minOrder, null);
  assert.equal(c.freeShipping, null);
  assert.equal(c.newCustomersOnly, true);
  assert.ok(c.evidenceText.includes("under SAR 300"));
  assert.ok(!c.evidenceText.includes("Free delivery"));
});

t("coupons: Saudi National Day campaign outside September is not re-published or retained", () => {
  const opts = { sourceKey: "lumi", store: "Lumi", pageUrl: "https://s.sa/pages/" + encodeURIComponent("شروط-عروض-اليوم-الوطني") };
  const html = '<p>شروط وأحكام استخدام عروض اليوم الوطني 1. كوبون الخصم N96 • نسبة الخصم: 40%</p>';
  const sep = Date.UTC(2026, 8, 23);
  const dec = Date.UTC(2026, 11, 11);
  const [old] = extractCoupons(html, { ...opts, now: sep });
  assert.equal(old.code, "N96");
  assert.equal(extractCoupons(html, { ...opts, now: dec }).length, 0);
  const retained = { ...old, lastVerified: new Date(dec - 3600e3).toISOString() };
  assert.equal(mergeCoupons([retained], [], { scannedKeys: new Set(), now: dec }).coupons.length, 0);
  assert.equal(mergeCoupons([], [retained], { scannedKeys: new Set(), now: dec }).coupons.length, 0);
  const ordinary = extractCoupons('<p>خصم 20% استخدم كود SAVE20</p>', { ...opts, pageUrl: "https://s.sa/", now: dec });
  assert.equal(ordinary.length, 1);
  assert.equal(mergeCoupons([], ordinary, { scannedKeys: new Set(), now: dec }).coupons.length, 1);
});

await t("merchant directory: listing -> merchant pages -> merchant sites; refusals pause; pages visited once", async () => {
  const pages = {
    "https://dir.example/en-sa/stores": `<a href="/en-sa/stores/alpha">A</a><a href="/en-sa/stores/beta">B</a><a href="/en-sa/help">x</a><a href="https://apps.apple.com/app/1">app</a>`,
    "https://dir.example/en-sa/stores/alpha": `<a href="https://alpha-store.sa/">Visit store</a><a href="https://apps.apple.com/x">ios</a><a href="https://play.google.com/x">android</a>`,
    "https://dir.example/en-sa/stores/beta": `<a href="https://www.beta.com/">Visit</a>`,
  };
  const client = { get: async u => pages[u] ? { kind: "ok", body: pages[u], url: u } : { kind: "http_error", status: 404 } };
  const state = { pool: {} };
  const dir = { key: "dir", listings: ["https://dir.example/en-sa/stores"], follow: "^/en-sa/stores/[^/]+/?$" };
  const r1 = await crawlDirectory({ client, state, dir, now: 1000 });
  assert.equal(r1.added, 2);
  assert.deepEqual(Object.keys(state.pool).sort(), ["alpha-store.sa", "beta.com"]);
  const r2 = await crawlDirectory({ client, state, dir, now: 2000 }); // nothing re-visited within the week
  assert.equal(r2.pages, 0);
  const blocked = { get: async () => ({ kind: "robots_disallowed" }) };
  const s2 = { pool: {} };
  const r3 = await crawlDirectory({ client: blocked, state: s2, dir, now: 1000 });
  assert.equal(r3.error, "robots_disallowed");
  assert.ok(s2.dirs.dir.pausedUntil > 1000);
});

await t("external trigger: skips when a run is active or recent, dispatches otherwise, never retries 4xx", async () => {
  const { tick } = await import("../ops/cloudflare-trigger/worker.js");
  const now = Date.parse("2026-12-04T10:00:00Z");
  const mk = (runs, dispatchStatus = 204) => { const calls = []; globalThis.fetch = async (u, init = {}) => { calls.push([init.method || "GET", u]); if (u.includes("/runs?")) return new Response(JSON.stringify({ workflow_runs: runs }), { status: 200 }); return new Response(null, { status: dispatchStatus }); }; return calls; };
  const realFetch = globalThis.fetch;
  try {
    assert.equal((await tick({}, now)).action, "not_configured");
    mk([{ status: "in_progress", created_at: "2026-12-04T09:58:00Z" }]);
    assert.equal((await tick({ GITHUB_TOKEN: "x" }, now)).reason, "run_active");
    mk([{ status: "completed", created_at: "2026-12-04T09:30:00Z" }]);
    assert.equal((await tick({ GITHUB_TOKEN: "x" }, now)).reason, "recent_run");
    let calls = mk([{ status: "completed", created_at: "2026-12-04T08:50:00Z" }]);
    assert.equal((await tick({ GITHUB_TOKEN: "x" }, now)).action, "dispatched");
    assert.equal(calls.filter(c => c[0] === "POST").length, 1);
    calls = mk([{ status: "completed", created_at: "2026-12-04T08:00:00Z" }], 401);
    const r = await tick({ GITHUB_TOKEN: "x" }, now);
    assert.equal(r.status, 401);
    assert.equal(calls.filter(c => c[0] === "POST").length, 1, "an auth error is not retried");
  } finally { globalThis.fetch = realFetch; }
});

// ---------- discovery ----------
t("CDX parsing per pattern kind", () => {
  const nd = ['{"url":"https://abc.zid.store/products/1"}', '{"url":"https://abc.zid.store/"}', '{"url":"https://xyz.zid.store/x"}', "garbage"].join("\n");
  assert.deepEqual(storesFromCdx(nd, "subdomain").sort(), ["https://abc.zid.store", "https://xyz.zid.store"]);
  const salla = ['{"url":"https://salla.sa/my-store/product/1"}', '{"url":"https://salla.sa/ar/x"}', '{"url":"https://salla.sa/other"}'].join("\n");
  assert.deepEqual(storesFromCdx(salla, "first_path").sort(), ["https://salla.sa/my-store", "https://salla.sa/other"]);
  const sa = ['{"url":"https://shop.brand.com.sa/a"}', '{"url":"https://www.moh.gov.sa/"}', '{"url":"https://kau.edu.sa/"}', '{"url":"https://store.sa/x"}'].join("\n");
  assert.deepEqual(storesFromCdx(sa, "host").sort(), ["https://www.brand.com.sa", "https://www.store.sa"]);
});
t("merchant links and store detection", () => {
  const links = merchantLinks(`<a href="https://www.forum.test/t/1">x</a><a href="https://shop.example.sa/deal">d</a><a href="https://cdn.example.com/a.js">c</a><a href="https://www.facebook.com/x">f</a>`, "https://www.forum.test/");
  assert.deepEqual(links, ["https://shop.example.sa"]);
  assert.equal(looksLikeStore("<button>أضف إلى السلة</button>", "unknown"), true);
  assert.equal(looksLikeStore("<p>news site</p>", "unknown"), false);
  assert.equal(siteName(`<meta property="og:site_name" content="متجر العود | الرئيسية">`, "https://a.sa"), "متجر العود");
});
t("candidate pool, probe queue and promotion", () => {
  const pool = {};
  assert.equal(addCandidates(pool, ["https://www.a.sa", "https://www.a.sa", "https://salla.sa/s1"], "test", NOW), 2);
  assert.equal(probeQueue(pool, NOW, 10).length, 2);
  pool["a.sa"].status = "VERIFIED_LOCAL"; pool["a.sa"].merchant_name = "أ"; pool["a.sa"].last_probe = NOW;
  const p = promotedSources(pool, new Set());
  assert.equal(p.length, 1); assert.equal(p[0].marketChannel, "saudi"); assert.equal(p[0].origin, "https://www.a.sa");
  assert.equal(promotedSources(pool, new Set(["a.sa"])).length, 0); // already in the registry
  const map = commerceMap(pool, {}, NOW);
  assert.equal(map.totals.discovered, 2); assert.equal(map.totals.verified, 1); assert.equal(map.stores[0].domain, "a.sa");
});
await t("full discovery cycle with a mocked network (gentle CC usage, probe, verify)", async () => {
  const calls = [];
  const routes = {
    "https://index.commoncrawl.org/robots.txt": [200, "User-agent: *\nAllow: /"],
    "https://index.commoncrawl.org/collinfo.json": [200, JSON.stringify([{ id: "CC-MAIN-2026-47" }, { id: "CC-MAIN-2026-43" }])],
    "https://index.commoncrawl.org/CC-MAIN-2026-47-index?url=*.zid.store&showNumPages=true": [200, '{"pages": 1, "pageSize": 5, "blocks": 3}'],
    "https://index.commoncrawl.org/CC-MAIN-2026-47-index?url=*.zid.store&output=json&fl=url&page=0": [200, '{"url":"https://good.zid.store/"}\n{"url":"https://news.zid.store/"}'],
    "https://good.zid.store/robots.txt": [404, ""],
    "https://good.zid.store/": [200, `<html lang="ar"><meta property="og:site_name" content="متجر جيد"><script src="https://cdn.zid.sa/x.js"></script>SAR 120 SAR 99 +966 55 111 2222 السجل التجاري 1010999999 <button>أضف إلى السلة</button></html>`],
    "https://news.zid.store/robots.txt": [200, "User-agent: *\nDisallow: /"],
  };
  const fetchImpl = async (url) => { calls.push(url); const r = routes[url] || [404, ""]; return new Response(r[1] || null, { status: r[0] }); };
  const client = new PoliteClient({ fetchImpl, minHostIntervalMs: 0 });
  const st = {};
  const rep = await runDiscovery({ client, state: st, now: NOW, probeBudget: 10 });
  assert.equal(rep.ccQueries, 2); // never more than CC_QUERIES_PER_RUN
  assert.equal(st.cc.collection, "CC-MAIN-2026-47");
  assert.equal(st.pool["good.zid.store"].status, "VERIFIED_LOCAL");
  assert.equal(st.pool["good.zid.store"].platform, "zid");
  assert.equal(st.pool["news.zid.store"].status, "BLOCKED"); // robots disallow-all: never fetched
  assert.equal(calls.includes("https://news.zid.store/"), false);
  assert.equal(st.cc.cursor.pages, 1); assert.equal(st.cc.cursor.page, 1); // whole page read; next run moves on
});

// ---------- seasons (Umm al-Qura + Gregorian) ----------
t("seasons", () => {
  const keys = d => activeSeasons(new Date(d)).map(s => s.key);
  assert.ok(keys("2026-11-27T12:00:00+03:00").includes("white_friday"));
  assert.ok(keys("2026-09-23T12:00:00+03:00").includes("national_day"));
  assert.ok(keys("2027-02-22T12:00:00+03:00").includes("founding_day"));
  assert.ok(keys("2026-03-01T12:00:00+03:00").includes("ramadan")); // Ramadan 1447 AH
  assert.ok(!keys("2026-10-14T12:00:00+03:00").length);
  assert.equal(seasonBoost(new Date("2026-11-27T12:00:00+03:00")), 2.5);
});

// ---------- auditor ----------
t("auditor sample and verdicts", () => {
  const deals = [{ id: "a", sourceKey: "s1", discountPercent: 55, verifiedAt: "2026-12-01T01:00:00Z" }, { id: "b", sourceKey: "s2", discountPercent: 80, verifiedAt: "2026-12-01T05:00:00Z" }, { id: "c", sourceKey: "s3", discountPercent: 60, verifiedAt: "2026-11-30T05:00:00Z" }];
  assert.deepEqual(auditSample(deals, { scannedSources: new Set(["s3"]), max: 2 }).map(d => d.id), ["b", "a"]);
  const d = { currentPrice: 100 };
  assert.equal(auditVerdict(d, { kind: "ok", price: 100.5, available: true }).action, "confirm");
  assert.equal(auditVerdict(d, { kind: "ok", price: 120, available: true }).action, "remove");
  assert.equal(auditVerdict(d, { kind: "ok", price: 100, available: false }).action, "remove");
  assert.equal(auditVerdict(d, { kind: "not_found" }).action, "expire");
  assert.equal(auditVerdict(d, { kind: "challenge" }).action, "keep");
});

// ---------- scheduler ----------
t("adaptive intervals and exploration quota", () => {
  assert.equal(nextIntervalMs({ bigDealsLast: 2 }), HOUR);
  assert.equal(nextIntervalMs({ dealsLast: 1 }), 2 * HOUR);
  assert.equal(nextIntervalMs({ status:"working", offersLast:20,lambda:0.01 }),3*HOUR);
  assert.equal(nextIntervalMs({ status:"working", offersLast:20,productsDiscovered:1000 }),4*HOUR);
  const low=updateSourceState({}, {connected:true, observations:100, deals:0,offers:20,primaryKind:"ok",runStart:NOW},NOW);
  assert.equal(low.offersLast,20);
  assert.equal(low.status,"working");
  assert.equal(low.nextDueAt,NOW+3*HOUR);
  const ranked=[{key:"plain",priority:90,sourceRole:"merchant_direct"},{key:"offers",priority:90,sourceRole:"merchant_direct"}];
  const ready={plain:{lastAttemptAt:NOW-HOUR,status:"working"},offers:{lastAttemptAt:NOW-HOUR,status:"working",offersLast:20}};
  assert.equal(selectSources(ranked,ready,{now:NOW,max:1})[0].key,"offers");
  ready.offers.cooldownUntil=NOW+HOUR;
  assert.equal(selectSources(ranked,ready,{now:NOW,max:1})[0].key,"plain");

  assert.equal(nextIntervalMs({ status: "working", changeRate: 0.2 }), 3 * HOUR);
  assert.equal(nextIntervalMs({ status: "working" }, { seasonBoost: 2 }), 3 * HOUR);
  assert.equal(nextIntervalMs({ status: "connected" }), 24 * HOUR);
  // Cho & Garcia-Molina estimator: 100 units re-checked after 10h, 10 changed -> ~0.0105 changes/unit-hour
  const lam = estimateChangeRate(100, 10, 10);
  assert.ok(Math.abs(lam - 0.01048) < 0.0002, String(lam));
  assert.equal(estimateChangeRate(0, 0, 5), null);
  assert.equal(nextIntervalMs({ status: "working", lambda: lam }), 24 * HOUR);   // slow-changing store: daily
  assert.equal(nextIntervalMs({ status: "working", lambda: 0.2 }), 3 * HOUR);    // fast-changing store: every ~2.5h
  const s1 = updateSourceState({ lastAttemptAt: NOW - 10 * HOUR }, { primaryKind: "ok", connected: true, observations: 120, revisited: 100, priceChanges: 10, runStart: NOW }, NOW);
  assert.ok(s1.lambda > 0.01 && s1.lambda < 0.011);
  const sources = Array.from({ length: 12 }, (_, i) => ({ key: `k${i}`, priority: 90, sourceRole: "merchant_direct" }));
  const state = Object.fromEntries(sources.slice(0, 8).map(s => [s.key, { lastAttemptAt: NOW - 5 * HOUR, status: "producing" }]));
  state.k0.nextDueAt = NOW + HOUR; // not due
  const sel = selectSources(sources, state, { now: NOW, max: 8 }).map(s => s.key);
  assert.equal(sel.includes("k0"), false);
  assert.equal(sel.filter(k => Number(k.slice(1)) >= 8).length, 2); // 25% of 8 slots reserved for never-scanned
});


t("targeted category recovery and unknown remains unknown", () => {
  for (const [title, brand, expected] of [
    ["صنادل مسطحة — 36 / White", "", "أحذية"], ["185/65/15 اريسون", "", "السيارات"],
    ["Dynamo 205 R16 113R", "", "السيارات"], ["Margaret Wall Light", "", "منزل وأثاث"],
    ["Gold Picture Frame", "", "منزل وأثاث"], ["Quilted Satin Fabric", "Farsh", "أقمشة ومنسوجات"],
    ["Palazzo striped Sheer", "Farsh", "أقمشة ومنسوجات"], ["Zip Card Case", "", "شنط وإكسسوارات"],
    ["شماغ فاخر قطن", "", "ملابس"], ["R20 ملكي نص كلوش", "", "ملابس"],
    ["كريزي ان لوف اودي بارفيوم", "", "عطور"], ["Daisydazzle — One Size / Ice", "Aldo", "منوع"],
    ["Velvet mystery", "Unknown", "منوع"]
  ]) assert.equal(classifyProductCategory({ title, brand }), expected, title);
});
await t("directory failures preserve queue and respect retry/pause", async () => {
  const state = { pool: {} }, dir = { key: "retry", listings: ["https://dir.example/stores"], follow: "^/stores/[^/]+$" };
  let outcome = "timeout", visited = 0;
  const client = { get: async u => {
    if (u.endsWith("/stores")) return { kind: "ok", body: '<a href="/stores/alpha">A</a>', url: u };
    visited++;
    return outcome === "ok" ? { kind: "ok", body: '<a href="https://alpha-store.sa/">A</a>', url: u } : { kind: outcome };
  } };
  const first = await crawlDirectory({ client, state, dir, now: NOW });
  assert.equal(first.error, "timeout");
  assert.equal(state.dirs.retry.queue.length, 1);
  assert.equal(Object.keys(state.dirs.retry.seen).length, 0);
  await crawlDirectory({ client, state, dir, now: NOW + 1000 }); assert.equal(visited, 1);
  outcome = "robots_disallowed";
  await crawlDirectory({ client, state, dir, now: NOW + HOUR + 1 });
  assert.equal(state.dirs.retry.queue.length, 1); assert.equal(visited, 2);
  outcome = "ok";
  await crawlDirectory({ client, state, dir, now: NOW + 2 * HOUR }); assert.equal(visited, 2);
  const retry = await crawlDirectory({ client, state, dir, now: NOW + 8 * DAY });
  assert.equal(retry.added, 1); assert.equal(state.dirs.retry.queue.length, 0);
  assert.ok(state.dirs.retry.seen["https://dir.example/stores/alpha"]);
});

await t("incremental cursor persists, wraps and respects refusal",async()=>{
 const client={getJson:async u=>({kind:u.endsWith("3")?"robots_disallowed":"ok",status:200,json:{products:u.endsWith("1")?[1,2]:[3]}})};
 const opts={client,key:"page",pageSize:2,urlFor:p=>"https://store.test/catalog?page="+p,read:j=>j?.products,convert:x=>x};
 const a=await rotatingCatalogPage({...opts,state:{}});assert.deepEqual(a.observations,[1,2]);assert.equal(a.statePatch.page,2);
 const b=await rotatingCatalogPage({...opts,state:a.statePatch});assert.deepEqual(b.observations,[3]);assert.equal(b.statePatch.page,1);
 const d=await rotatingCatalogPage({...opts,state:{page:3}});assert.equal(d.statePatch.page,3);assert.equal(d.observations.length,0);
});
await t("sale walker persists cursor, wraps and stops on rate limit",async()=>{
 const calls=[];let blocked=false;
 const client={getJson:async u=>{const p=Number(new URL(u).searchParams.get("page"));calls.push(p);return blocked?{kind:"rate_limited",status:429}:{kind:"ok",status:200,json:p<3?[p*2-1,p*2]:[5]};}};
 const options={client,pageSize:2,maxPages:2,urlFor:p=>"https://s.test/?page="+p,read:x=>x,convert:x=>({observations:x})};
 const a=await scanSalePages(options);assert.deepEqual(a.observations,[1,2,3,4]);assert.equal(a.nextPage,3);
 const b=await scanSalePages({...options,startPage:a.nextPage});assert.deepEqual(b.observations,[5]);assert.equal(b.nextPage,1);
 blocked=true;calls.length=0;const c=await scanSalePages({...options,startPage:2});assert.deepEqual(calls,[2]);assert.equal(c.nextPage,2);
});
await t("bounded bulk page continuation does not discard variants",async()=>{
 const client={getJson:async()=>({kind:"ok",status:200,json:[1,2,3,4,5]})};
 const opts={client,pageSize:5,maxPages:1,maxObservations:2,urlFor:p=>"https://s.test/?page="+p,read:x=>x,convert:x=>({observations:x})};
 const a=await scanSalePages(opts);assert.deepEqual(a.observations,[1,2]);assert.equal(a.nextPage,1);assert.equal(a.nextOffset,2);
 const b=await scanSalePages({...opts,startPage:a.nextPage,startOffset:a.nextOffset});assert.deepEqual(b.observations,[3,4]);assert.equal(b.nextOffset,4);
 const c=await scanSalePages({...opts,startPage:b.nextPage,startOffset:b.nextOffset});assert.deepEqual(c.observations,[5]);assert.equal(c.nextPage,2);assert.equal(c.nextOffset,0);
 const short=await scanSalePages({...opts,client:{getJson:async()=>({kind:"ok",status:200,json:[7]})},startOffset:4});assert.deepEqual(short.observations,[7]);assert.equal(short.nextOffset,0);
});
await t("Shopify carries unfinished variants to the next visit",async()=>{
 const product={id:"bulk",title:"Bulk",handle:"bulk",variants:Array.from({length:5},(_,i)=>({id:i+1,price:"10",compare_at_price:"20",available:true}))};
 const opts={source:{key:"shop",pages:[{url:"https://shop.test/collections/sale"}]},origin:"https://shop.test",currency:"SAR",observedAt:new Date(NOW).toISOString(),maxPages:1,maxObservations:2,
 client:{getJson:async u=>({kind:"ok",status:200,json:{products:u.includes("/collections/sale/")?[product]:[]}})}};
 let state={},ids=[];
 for(let i=0;i<3;i++){const r=await runShopify({...opts,state});state=r.statePatch;ids.push(...r.observations.map(x=>x.variantId));}
 assert.deepEqual(ids,["1","2","3","4","5"]);assert.equal(state.shopifySaleOffsets.sale,0);
});
await t("WooCommerce bulk sale cursor reaches later products",async()=>{
 const opts={source:{key:"woo"},origin:"https://woo.test",observedAt:new Date(NOW).toISOString(),maxPages:1,
  client:{getJson:async u=>{const p=Number(new URL(u).searchParams.get("page"));const sale=u.includes("on_sale=true");
   const products=Array.from({length:sale?100:0},(_,i)=>({id:(p-1)*100+i+1,name:"Item",permalink:"https://woo.test/product/"+((p-1)*100+i+1),prices:{price:"1000",regular_price:"2000",currency_code:"SAR",currency_minor_unit:2},is_in_stock:true}));return {kind:"ok",status:200,json:products};}}};
 const a=await runWoo(opts);assert.equal(a.observations[0].productId,"1");assert.equal(a.statePatch.wooSalePage,2);
 const b=await runWoo({...opts,state:a.statePatch});assert.equal(b.observations[0].productId,"101");assert.equal(b.statePatch.wooSalePage,3);
});
await t("Shopify rotates collections despite observation budget",async()=>{
 const opts={source:{key:"shop",pages:[{url:"https://shop.test/collections/first"},{url:"https://shop.test/collections/second"}]},origin:"https://shop.test",currency:"SAR",observedAt:new Date(NOW).toISOString(),maxPages:1,maxObservations:1,
 client:{getJson:async u=>{const h=u.match(/collections\/([^/]+)/)?.[1];return {kind:"ok",status:200,json:{products:h?[{id:h,title:h,handle:h,variants:[{id:1,price:"10",compare_at_price:"20",available:true}]}]:[]}};}}};
 const a=await runShopify(opts);assert.equal(a.observations[0].productId,"first");assert.equal(a.statePatch.shopifySaleHandle,1);
 const b=await runShopify({...opts,state:a.statePatch});assert.equal(b.observations[0].productId,"second");assert.equal(b.statePatch.shopifySaleHandle,2);
});
t("partial catalog retains unseen products, removes observed unavailable, does not freshen timestamp",()=>{
 const old=NOW-2*HOUR;
 const row=(id,sourceKey="s")=>[id,sourceKey,"Store",id,"منوع",10,"SAR","https://s.test/"+id,null,Math.floor(old/60000),null,null,null,null];
 const fresh={id:"fresh",sourceKey:"s",store:"Store",title:"Fresh",price:12,currency:"SAR",url:"https://s.test/fresh"};
 const x=buildCatalog({previous:[row("keep"),row("unavailable"),row("unverified","u")],observations:[fresh],scannedKeys:new Set(["s","u"]),observedIds:new Set(["unavailable","fresh"]),verifiedKeys:new Set(["s"]),keepVerified:new Set(["s","u"]),now:NOW});
 assert.deepEqual(x.items.map(r=>r[0]).sort(),["fresh","keep"]);assert.equal(x.items.find(r=>r[0]==="keep")[9],Math.floor(old/60000));
});
t("catalog: bounded reserve preserves exact cross-store pairs under cap, not mixed currencies", () => {
 const now = Date.UTC(2026, 11, 11);
 const row=(id,source,key,currency,age)=>[id,source,source,id,"منوع",10,currency,"https://s.test/"+id,null,Math.floor((now-age*3600e3)/60000),null,null,key,null];
 const recent=Array.from({length:24},(_,i)=>row("new"+i,"s",null,"SAR",1));
 const pair=[row("pairA","a","exact","SAR",2),row("pairB","b","exact","SAR",3)];
 const wrong=[row("mixedA","a","mixed","SAR",4),row("mixedB","b","mixed","USD",4)];
 const expired=row("expired","c","exact","SAR",24*8);
 const x=buildCatalog({previous:[...recent,...pair,...wrong,expired],keepVerified:new Set(["s","a","b","c"]),now,maxItems:20});
 assert.equal(x.items.length,20);
 assert.equal(x.counts.comparableAcrossStores,1);
 assert.equal(x.counts.droppedByCap,8);
 assert.ok(x.items.some(r=>r[0]==="pairA") && x.items.some(r=>r[0]==="pairB"));
 assert.ok(!x.items.some(r=>["mixedA","mixedB","expired"].includes(r[0])));
 assert.equal(new Set(x.items.map(r=>r[0])).size,20);
});

t("catalog scale: configured capacity realistic rows, bounded file, overflow accounting",()=>{
 const now=Date.UTC(2026,11,11), source="s";
 const obs=Array.from({length:CATALOG_MAX_ITEMS+1},(_,i)=>({id:"product-"+i,sourceKey:source,store:"متجر سعودي",title:"منتج منزلي متعدد الاستخدامات "+i,category:"منزل وأثاث",price:100+i%100,currency:"SAR",url:"https://example.test/products/"+i,image:"https://example.test/images/"+i+".jpg"}));
 const catalog=buildCatalog({observations:obs,verifiedKeys:new Set([source]),now});
 assert.equal(CATALOG_MAX_ITEMS,150000);
 assert.equal(catalog.counts.items,CATALOG_MAX_ITEMS);
 assert.equal(catalog.counts.droppedByCap,1);
 assert.equal(catalog.counts.droppedByByteBudget,0);
 const payload={engine:"v6",generatedAt:new Date(now).toISOString(),dataAsOf:new Date(now).toISOString(),fields:catalog.fields,items:catalog.items};
 assert.ok(Buffer.byteLength(JSON.stringify(payload))<CATALOG_MAX_BYTES);
 const {manifest,files}=buildCatalogShards(payload);
 assert.equal(verifyCatalogShards(payload,manifest,n=>files.get(n)).rows,CATALOG_MAX_ITEMS);
 const limited=buildCatalog({observations:obs.slice(0,200),verifiedKeys:new Set([source]),now,maxBytes:70*1024});
 assert.ok(limited.items.length>0 && limited.items.length<200);
 assert.ok(limited.counts.droppedByByteBudget>0);
 assert.ok(Buffer.byteLength(JSON.stringify(limited.items))<=6*1024);
});
t("catalog shards: category partition, bounded size, exact coverage, tamper and missing rejection",()=>{
 const catalog={engine:"v6",generatedAt:"2026-12-11T00:00:00Z",dataAsOf:"2026-12-11T00:00:00Z",fields:["id","category","title"],items:Array.from({length:50001},(_,i)=>["id"+i,i%2?"أطفال":"منزل","منتج "+i])};
 const {manifest,files}=buildCatalogShards(catalog);
 assert.equal(manifest.totalRows,50001);
 assert.ok(manifest.shards.length>25);
 assert.ok(manifest.shards.every(s=>s.bytes<=SHARD_MAX_BYTES&&s.rows<=2000));
 assert.equal(verifyCatalogShards(catalog,manifest,n=>files.get(n)).rows,50001);
 assert.throws(()=>verifyCatalogShards(catalog,{...manifest,shards:manifest.shards.slice(1)},n=>files.get(n)),/incomplete/);
 assert.throws(()=>verifyCatalogShards(catalog,manifest,n=>files.get(n)+" "),/digest/);
 assert.throws(()=>verifyCatalogShards(catalog,manifest,n=>undefined));
 const small=buildCatalogShards({...catalog,items:catalog.items.slice(0,100)},{maxBytes:256,maxRows:100});
 assert.ok(small.manifest.shards.every(s=>s.bytes<=256));
 assert.equal(verifyCatalogShards({...catalog,items:catalog.items.slice(0,100)},small.manifest,n=>small.files.get(n)).rows,100);
 assert.throws(()=>buildCatalogShards({...catalog,items:[["x","a","x".repeat(1000)]]},{maxBytes:128}),/row exceeds/);
});
t("partial offers preserve only truly unvisited units",()=>{
 const deal={id:"old",sourceKey:"s",productUrl:"https://store.test/products/a?variant=1"};
 const context={scannedKeys:new Set(["s"]),successfulPartialKeys:new Set(["s"]),observedIds:new Set(),observedPaths:new Set(),failedPaths:new Set()};
 assert.equal(retainUnvisitedOffer(deal,context),true);
 context.observedPaths.add(partialOfferKey("s","https://store.test/products/a?variant=2"));assert.equal(retainUnvisitedOffer(deal,context),false);
 context.observedPaths.clear();context.observedIds.add("old");assert.equal(retainUnvisitedOffer(deal,context),false);
 context.observedIds.clear();context.failedPaths.add(partialOfferKey("s",deal.productUrl));assert.equal(retainUnvisitedOffer(deal,context),false);
 context.failedPaths.clear();context.successfulPartialKeys.clear();assert.equal(retainUnvisitedOffer(deal,context),false);
});
t("new diverse category labels require product cues",()=>{
 assert.equal(classifyProductCategory({title:"دفتر ملاحظات A5"}),"قرطاسية ومكتبات");
 assert.equal(classifyProductCategory({title:"Camping chair foldable"}),"رحلات وتخييم");
 assert.equal(classifyProductCategory({title:"فحمات فرامل أمامية"}),"السيارات");
});
t("market census imports only licensed rows, deduplicates Saudi first and requires global shipping evidence",()=>{
 const d={authorization:"licensed_or_owner_supplied",provider:"Fixture",licenseUrl:"https://provider.example/license",rows:[
 {name:"global duplicate",url:"https://www.merchant.example/",scope:"GLOBAL",shippingEvidenceUrl:"https://merchant.example/shipping"},
 {name:"local",url:"https://merchant.example/",scope:"SA"},
 {name:"global",url:"https://global.example/",scope:"GLOBAL",shippingEvidenceUrl:"https://global.example/delivery"},
 {name:"unproven",url:"https://other.example/",scope:"GLOBAL"},
 {name:"bad",url:"https://127.0.0.1/",scope:"SA"}]};
 const x=importMerchantRows(d);assert.deepEqual(x.sources.map(s=>s.nameAr),["local","global"]);
 assert.ok(x.sources.every(s=>s.publishAllowed===false));assert.equal(x.rejected.duplicate,1);assert.equal(x.rejected.missingShippingEvidence,1);assert.equal(x.rejected.invalid,1);
 assert.throws(()=>importMerchantRows({...d,authorization:"unknown"}));
 const m=censusMetrics({channels:[{access:"review_required"}],apps:[{}],unresolved:[{}]},x.sources,{});
 assert.equal(m.merchantDomains,2);assert.equal(m.verifiedDomains,0);assert.equal(m.researchChannels,1);
});
t("provisional discovery is not source verification",()=>{
 const pool={a:{source_id:"auto_a",domain:"a.sa",origin:"https://a.sa",storeLike:true,status:"UNVERIFIED"},b:{source_id:"auto_b",domain:"b.sa",origin:"https://b.sa",storeLike:false,status:"UNVERIFIED"}};
 const x=provisionalSources(pool,new Set(),{});assert.equal(x.length,1);assert.equal(x[0].publishAllowed,false);assert.equal(x[0].marketChannel,"saudi");
 assert.equal(provisionalSources(pool,new Set(),{auto_a:{lastAttemptAt:1}}).length,0);
});
t("licensed Saudi feed preserves test date, attribution and expiry",()=>{
 const now=Date.parse("2026-12-10T02:00:00Z"),built="2026-12-09T18:36:26Z";
 const row={store:"shop",store_name:{ar:"متجر"},code:"SAVE20",currency:"SAR",test:{result:"discount_applied",last_tested:"2026-12-09",needs_retest:false},page:{ar:"https://sauditawfeer.com/stores/shop/#code"},offer:{ar:"خصم"},percent:20,ends:"2026-12-10"};
 const feed={built,licence:"CC-BY-4.0",coupons:[row,{...row,code:"OLD",test:{...row.test,last_tested:"2026-12-06"}},{...row,code:"BAD",test:{...row.test,needs_retest:true}},{...row,code:"EXPIRED",ends:"2026-12-09"},{...row,code:"FAKE",page:{ar:"https://bad.example/"}}]};
 const got=tawfeerCoupons(feed,now);assert.equal(got.length,1);assert.equal(got[0].lastVerified,"2026-12-08T21:00:00.000Z");assert.equal(got[0].status,"third_party_tested");assert.ok(validExternalCoupon(got[0],now));assert.equal(validExternalCoupon({...got[0],lastVerified:new Date(now).toISOString()},now),false);
 const stores={built,licence:"CC-BY-4.0",country:"SA",stores:[{name:{ar:"متجر"},official_site:"https://shop.example/sa",page:row.page}]};
 const x=tawfeerStores(stores,new Set(),now);assert.equal(x.length,1);assert.equal(x[0].publishAllowed,false);assert.equal(tawfeerStores(stores,new Set(["shop.example"]),now).length,0);
});
await t("HTML listing continuation reaches new products without extra listing requests",async()=>{
 const base="https://j.test/sale",calls=[];
 const client={robotsFor:async()=>({sitemaps:[]}),get:async u=>{
  calls.push(u);const x=new URL(u);
  if(x.pathname==="/sale"){const p=Number(x.searchParams.get("page")||1);return {kind:"ok",url:u,status:200,body:'<a href="/products/item'+p+'">Item</a>'+(p<3?'<a href="?page='+(p+1)+'">next</a>':"")};}
  if(x.pathname.startsWith("/products/"))return {kind:"ok",url:u,status:200,body:""};
  return {kind:"not_found",url:u,status:404,body:""};
 }};
 const opts={client,source:{key:"j",pages:[{url:base}]},origin:"https://j.test",observedAt:new Date(NOW).toISOString(),home:{kind:"ok",url:"https://j.test/",body:""},maxProductPages:1};
 let state={};
 for(let p=1;p<=3;p++){
  calls.length=0;const r=await runJsonLd({...opts,state});state=r.statePatch;
  assert.equal(calls.filter(u=>new URL(u).pathname==="/sale").length,1);
  assert.ok(calls.includes("https://j.test/products/item"+p));
  assert.equal(state.listingNext[base],p<3?base+"?page="+(p+1):undefined);
 }
});
await t("verified bulk catalog can read three consecutive pages and preserves stop conditions",async()=>{
 const calls=[];let deny=0;
 const opts={client:{getJson:async u=>{const p=Number(new URL(u).searchParams.get("page"));calls.push(p);return p===deny?{kind:"rate_limited",status:429}:{kind:"ok",status:200,json:p<4?[p*2-1,p*2]:[7]};}},urlFor:p=>"https://j.test/catalog?page="+p,state:{page:1},key:"page",pageSize:2,read:x=>x,convert:x=>x,maxPages:3};
 const a=await rotatingCatalogPage(opts);assert.deepEqual(a.observations,[1,2,3,4,5,6]);assert.equal(a.statePatch.page,4);assert.deepEqual(calls,[1,2,3]);
 calls.length=0;const b=await rotatingCatalogPage({...opts,state:a.statePatch});assert.deepEqual(b.observations,[7]);assert.equal(b.statePatch.page,1);assert.deepEqual(calls,[4]);
 deny=2;calls.length=0;const c=await rotatingCatalogPage(opts);assert.deepEqual(c.observations,[1,2]);assert.equal(c.statePatch.page,2);assert.deepEqual(calls,[1,2]);
});
await t("generic sitemap exploration rotates roots and no longer truncates first URLs",async()=>{
 const base="https://j.test",calls=[];
 const xml=xs=>"<urlset>"+xs.map(x=>"<url><loc>"+x+"</loc></url>").join("")+"</urlset>";
 const roots=Array.from({length:4},(_,i)=>base+"/products-"+(i+1)+".xml");
 const client={robotsFor:async()=>({sitemaps:[...roots,"https://else.test/products.xml"]}),get:async u=>{calls.push(u);return {kind:"ok",status:200,url:u,body:roots.includes(u)?xml([base+"/products/"+roots.indexOf(u)]):""};}};
 const opts={client,source:{key:"j"},origin:base,observedAt:new Date(NOW).toISOString(),home:{kind:"ok",url:base+"/",body:""},maxProductPages:1};
 const first=await runJsonLd(opts);assert.ok(!calls.includes(roots[3]));assert.equal(first.statePatch.sitemapRootCursor,3);
 calls.length=0;await runJsonLd({...opts,state:first.statePatch});assert.ok(calls.includes(roots[3]));assert.ok(!calls.some(u=>u.includes("else.test")));
 const many=Array.from({length:5},(_,i)=>base+"/products/item"+(i+1));
 const one={robotsFor:async()=>({sitemaps:[roots[0]]}),get:async u=>{calls.push(u);return {kind:"ok",status:200,url:u,body:u===roots[0]?xml(many):""};}};
 calls.length=0;await runJsonLd({...opts,client:one,maxSitemapUrls:3,state:{sitemapCursor:4}});assert.ok(calls.includes(many[4]));
});
await t("generic sitemap child index rotates beyond the first three maps",async()=>{
 const base="https://j.test",root=base+"/sitemap.xml",children=Array.from({length:5},(_,i)=>base+"/products-"+i+".xml"),calls=[];
 const client={robotsFor:async()=>({sitemaps:[root]}),get:async u=>{calls.push(u);return {kind:"ok",status:200,url:u,body:u===root?"<sitemapindex>"+children.map(x=>"<sitemap><loc>"+x+"</loc></sitemap>").join("")+"</sitemapindex>":""};}};
 const opts={client,source:{key:"j"},origin:base,observedAt:new Date(NOW).toISOString(),home:{kind:"ok",url:base+"/",body:""},maxProductPages:1};
 const first=await runJsonLd(opts);assert.equal(first.statePatch.sitemapChildCursors[root],3);assert.ok(!calls.includes(children[4]));
 calls.length=0;await runJsonLd({...opts,state:first.statePatch});assert.ok(calls.includes(children[4]));
});
await t("price memory shards: round trip, one-time migration, partial set refused", async () => {
  const { readMemory, writeMemory, SHARDS, shardName, LEGACY, shardOf } = await import("./v6/memory-shards.mjs");
  const { gzipSync } = await import("node:zlib");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "radar-mem-"));
  const mem = {};
  for (let i = 0; i < 2000; i++) mem[`k${i}-سعر`] = { s: [{ p: i, a: true, from: 1, to: 2, n: 1, g: 0 }], t: `منتج ${i}` };
  // migration: only the legacy single file exists -> read from it, write shards, legacy removed
  fs.writeFileSync(path.join(dir, LEGACY), gzipSync(Buffer.from(JSON.stringify(mem))));
  const first = await readMemory(dir);
  assert.equal(first.source, "legacy");
  assert.deepEqual(first.memory, mem);
  await writeMemory(dir, first.memory);
  assert.equal(fs.existsSync(path.join(dir, LEGACY)), false, "legacy file removed after all shards were written");
  for (let i = 0; i < SHARDS; i++) assert.ok(fs.existsSync(path.join(dir, shardName(i))));
  const second = await readMemory(dir);
  assert.equal(second.source, "shards");
  assert.deepEqual(second.memory, mem);
  // every key is in exactly the shard its hash names, and the split is reasonably even
  const sizes = Array.from({ length: SHARDS }, () => 0); for (const k of Object.keys(mem)) sizes[shardOf(k)]++;
  assert.ok(Math.min(...sizes) > 2000 / SHARDS / 2 && Math.max(...sizes) < 2000 / SHARDS * 2, `uneven shards ${sizes}`);
  // a stale legacy file next to complete shards is ignored (shards win)
  fs.writeFileSync(path.join(dir, LEGACY), gzipSync(Buffer.from(JSON.stringify({ stale: 1 }))));
  assert.deepEqual((await readMemory(dir)).memory, mem);
  // a missing shard is refused: silently losing 1/16 of the history must stop the run
  fs.rmSync(path.join(dir, shardName(7)));
  await assert.rejects(readMemory(dir), /STATE_CORRUPT .*1 of 16 price-memory shards missing/);
  // a damaged shard is refused too
  await writeMemory(dir, mem); fs.writeFileSync(path.join(dir, shardName(3)), Buffer.from("not gzip"));
  await assert.rejects(readMemory(dir), /STATE_CORRUPT/);
});
await t("test products never publish; store specialisation is only a last-resort category", async () => {
  const { isTestProduct, withSourcePrior } = await import("./v6/product-hygiene.mjs");
  // the exact production titles (2026-12-13) and common placeholders
  for (const s of ["int test 2 — 54", "int gift 1 — 52", "TEST", "Test product", "test 3", "Dummy item", "DO NOT BUY", "منتج تجريبي", "تجربة 2", "اختبار"]) assert.equal(isTestProduct(s), true, s);
  // real products that merely contain the letters must survive
  for (const s of ["Testosterone Booster 60 caps", "Pool Test Kit", "Testing Strips 50", "تجربة الأداء العالي حذاء جري", "Samples Box Perfume Discovery Set", "Contest Edition Watch"]) assert.equal(isTestProduct(s), false, s);
  // a title-level category always wins over the store's specialisation
  assert.equal(withSourcePrior("أحذية", "pets"), "أحذية");
  assert.equal(withSourcePrior("منوع", "auto_parts"), "السيارات");
  assert.equal(withSourcePrior("منوع", "coffee"), "منوع");   // ambiguous specialisation: never forced
  assert.equal(withSourcePrior("منوع", undefined), "منوع");
  assert.equal(classifyProductCategory({ title: "نيكاي الذكي 75 بوصة QLED 4K" }), "جوالات وإلكترونيات");
  assert.equal(classifyProductCategory({ title: "Signature Star Charm Huggies — 37491619GLD" }), "ساعات ومجوهرات");
  assert.notEqual(classifyProductCategory({ title: "حلقة مفاتيح جلد" }), "ساعات ومجوهرات");
});
await t("unit price: consumables only, explicit sizes, multipacks both ways, ambiguous -> none", async () => {
  const { parseQuantity, unitPrice } = await import("./v6/unit-price.mjs");
  const q = s => { const r = parseQuantity(s); return r ? (r.grams ?? r.ml ?? r.pieces) : null; };
  assert.equal(q("أرز بسمتي ٥ كغ"), 5000);
  assert.equal(q("Water 6 x 500 ml"), 3000);
  assert.equal(q("زولكس تريت قطط سائل كريمي تونة 14 جرام × 7 — 14 جم × 7"), 98);   // production title, trailing multiplier
  assert.equal(q("مكافأة وولف وايلد كات دجاج كريمي 5×14 جرام"), 70);
  assert.equal(q("قهوة 250 غ و 1 كغ"), null);          // two sizes: ambiguous
  assert.equal(q("Lenovo Thinkpad T14 G1 Core i5"), null);  // production false match "14 G"
  assert.equal(q("ممسحة بخار مع 10 ملحقات 1300 واط"), null);
  assert.equal(q("255/35R20 97Y"), null);
  const up = (title, price, category) => unitPrice({ title, price, category });
  assert.deepEqual(up("أرز بسمتي 5 كغ", 50, "سوبرماركت"), { value: 10, per: "كغ", qty: 5000, qtyUnit: "g" });
  assert.deepEqual(up("عطر عود 50 مل", 100, "عطور"), { value: 200, per: "100 مل", qty: 50, qtyUnit: "ml" });
  assert.equal(up("غسالة هاير 7.5 كجم", 1297, "أجهزة منزلية"), null);           // capacity, not quantity
  assert.equal(up("مايكرويف كهربائي 32 لتر قفل أطفال", 869, "أطفال"), null);     // production: misfiled appliance
  assert.equal(up("موزّع طعام وماء تلقائي للحيوانات - 3.7 لتر", 27, "سوبرماركت"), null); // shadda + container
  assert.equal(up("كرتون أكل رطب للقطط 100 جرام", 69, "حيوانات أليفة"), null);   // carton without a count
  assert.deepEqual(up("كرتون أكل رطب للقطط 12 × 100 جرام", 60, "حيوانات أليفة"), { value: 50, per: "كغ", qty: 1200, qtyUnit: "g" });
});
console.log(`v6 self-test: ${n} groups passed`);
