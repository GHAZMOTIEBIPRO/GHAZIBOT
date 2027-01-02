// Unit tests for engine V5 (no network). Run: node scripts/v5-self-test.mjs
import assert from "node:assert/strict";
import { parseRobots, isAllowed, crawlDelaySeconds } from "./v5/robots.mjs";
import { isChallengePage, classifyResponse } from "./v5/http.mjs";
import { BLOCK_RX } from "./core.mjs";
import { detectPlatform, shopifyCurrency } from "./v5/platform.mjs";
import { shopifyProductsToObservations, shopifyHandlesFromHtml } from "./v5/adapters/shopify.mjs";
import { wooProductsToObservations } from "./v5/adapters/woocommerce.mjs";
import { extractJsonLdObservations, parseSitemap, discoverLinks, listingWindow, nextListingPage } from "./v5/adapters/jsonld.mjs";
import { toNumber, identityKey, matchKey, sizeToken, inferCondition } from "./v5/normalize.mjs";
import { recordObservation, windowStats, memorySummary } from "./v5/price-memory.mjs";
import { evaluate, exactPercent, displayPercent } from "./v5/price-truth.mjs";
import { selectSources, updateSourceState, cooldownFor, originFor, isScannable } from "./v5/registry.mjs";

let passed = 0;
const t = (name, fn) => { fn(); passed++; };
const DAY = 86_400_000;
const NOW = Date.parse("2026-12-01T10:00:00Z");

// ---------- robots ----------
t("robots precedence and wildcards", () => {
  const r = parseRobots("User-agent: *\nDisallow: /checkout\nDisallow: /*?sort=\nAllow: /checkout/public\nDisallow: /*.json$\nCrawl-delay: 2\nSitemap: https://s.test/sitemap.xml\n\nUser-agent: OtherBot\nDisallow: /");
  assert.equal(isAllowed(r, "https://s.test/products/a"), true);
  assert.equal(isAllowed(r, "https://s.test/checkout/x"), false);
  assert.equal(isAllowed(r, "https://s.test/checkout/public/x"), true);
  assert.equal(isAllowed(r, "https://s.test/c?sort=price"), false);
  assert.equal(isAllowed(r, "https://s.test/products.json"), false);
  assert.equal(isAllowed(r, "https://s.test/products.json?page=2"), true); // $ anchors the end
  assert.equal(crawlDelaySeconds(r), 2);
  assert.deepEqual(r.sitemaps, ["https://s.test/sitemap.xml"]);
  const mine = parseRobots("User-agent: RadarDealsSaudi\nDisallow: /\n\nUser-agent: *\nAllow: /");
  assert.equal(isAllowed(mine, "https://s.test/anything"), false);
});

// ---------- block classification (root-cause regression) ----------
const normalStorePage = `<!doctype html><html><head><title>Sale | Store</title><script defer src="https://static.cloudflareinsights.com/beacon.min.js"></script>
<script src="https://www.google.com/recaptcha/api.js"></script></head><body><h1>Sale</h1><p>Error 403 forbidden pages are handled by our team</p>${"<div>product</div>".repeat(4000)}</body></html>`;
t("old BLOCK_RX flagged normal pages (bug reproduced)", () => { assert.equal(BLOCK_RX.test(normalStorePage), true); });
t("new challenge detection ignores mentions", () => {
  assert.equal(isChallengePage(normalStorePage), false);
  assert.equal(classifyResponse({ status: 200, body: normalStorePage }), "ok");
});
t("real challenge pages are detected", () => {
  assert.equal(isChallengePage(`<html><head><title>Just a moment...</title></head><body><script>window._cf_chl_opt={}</script></body></html>`), true);
  assert.equal(isChallengePage(`<html><body><div id="px-captcha"></div></body></html>`), true);
  assert.equal(classifyResponse({ status: 403, body: "Forbidden" }), "refused");
  assert.equal(classifyResponse({ status: 429, body: "" }), "rate_limited");
  assert.equal(classifyResponse({ status: 503, body: "<title>Just a moment...</title>" }), "challenge");
  assert.equal(classifyResponse({ status: 0, error: "timeout" }), "timeout");
  assert.equal(classifyResponse({ status: 404 }), "not_found");
});

// ---------- normalisation ----------
t("numbers and identity", () => {
  assert.equal(toNumber("SAR 1,299.50"), 1299.5);
  assert.equal(toNumber("١٢٣٫٥"), 123.5);
  assert.equal(toNumber("1.299,00".replace(".", "")), 1299);
  assert.equal(sizeToken("Oud Perfume 100 ml"), "100ml");
  assert.equal(sizeToken("عطر 50 مل"), "50ml");
  assert.equal(inferCondition("iPhone 13 Renewed"), "refurbished");
  const base = { sourceKey: "s", productId: "1", condition: "new" };
  assert.notEqual(identityKey({ ...base, variantId: "50ml" }), identityKey({ ...base, variantId: "100ml" }));
  assert.notEqual(identityKey(base), identityKey({ ...base, condition: "refurbished" }));
  assert.equal(matchKey({ gtin: "4006381333931" }), matchKey({ gtin: "04006381333931" }));
  assert.equal(matchKey({ gtin: "00000000" }), null);          // placeholder barcode
  assert.equal(matchKey({ gtin: "4006381333932" }), null);     // bad check digit
  assert.notEqual(matchKey({ gtin: "4006381333931", size: "50ml" }), matchKey({ gtin: "4006381333931", size: "100ml" }));
  assert.equal(matchKey({ title: "Same name only" }), null); // never merge on title alone
});

// ---------- platform ----------
t("platform detection", () => {
  assert.equal(detectPlatform('<script src="//cdn.shopify.com/s/x.js"></script>'), "shopify");
  assert.equal(detectPlatform('<link href="https://cdn.salla.network/x.css">'), "salla");
  assert.equal(detectPlatform('<link href="/wp-content/plugins/woocommerce/a.css">'), "woocommerce");
  assert.equal(detectPlatform('<div data-mage-init="{}"></div>'), "magento");
  assert.equal(detectPlatform("<html></html>"), "unknown");
  assert.equal(shopifyCurrency('Shopify.currency = {"active":"SAR","rate":"1.0"};'), "SAR");
  assert.equal(shopifyCurrency('Shopify.currency = {"active":"SAR","rate":"0.27"};'), null);
});

// ---------- adapters ----------
t("shopify variants", () => {
  const obs = shopifyProductsToObservations([{ id: 1, title: "Oud", handle: "oud", vendor: "B", tags: [], images: [{ src: "//cdn.shopify.com/a.jpg" }],
    variants: [{ id: 11, title: "50 ml", price: "100.00", compare_at_price: "250.00", available: true, sku: "O50" }, { id: 12, title: "100 ml", price: "300.00", compare_at_price: null, available: false }] }],
    { sourceKey: "s", origin: "https://s.test", currency: "SAR", observedAt: "x" });
  assert.equal(obs.length, 2);
  assert.equal(obs[0].declaredPrevious, 250); assert.equal(obs[0].declaredPreviousKind, "compare_at"); assert.equal(obs[0].size, "50ml");
  assert.equal(obs[0].imageUrl, "https://cdn.shopify.com/a.jpg"); assert.equal(obs[0].productUrl, "https://s.test/products/oud?variant=11");
  assert.equal(obs[1].declaredPrevious, null); assert.equal(obs[1].availability, "out_of_stock");
  assert.deepEqual(shopifyHandlesFromHtml('<a href="/collections/white-friday-2026">x</a><a href="/collections/men">y</a><a href="/ar/collections/%D8%AA%D8%AE%D9%81%D9%8A%D8%B6%D8%A7%D8%AA">z</a>'), ["white-friday-2026", "تخفيضات"]);
});
t("woocommerce minor units and variable ranges", () => {
  const { observations, rejected } = wooProductsToObservations([
    { id: 5, name: "Kettle", permalink: "https://w.test/p/kettle", is_in_stock: true, images: [{ src: "https://w.test/k.jpg" }], prices: { price: "4500", regular_price: "12000", sale_price: "4500", currency_code: "SAR", currency_minor_unit: 2 } },
    { id: 6, name: "Shirt", permalink: "https://w.test/p/shirt", is_in_stock: true, prices: { price: "1000", regular_price: "5000", currency_code: "SAR", currency_minor_unit: 2, price_range: { min_amount: "1000", max_amount: "3000" } } },
  ], { sourceKey: "w", observedAt: "x", origin: "https://w.test" });
  assert.equal(wooProductsToObservations([{ id: 9, name: "X", permalink: "javascript:alert(1)", is_in_stock: true, prices: { price: "100", regular_price: "900", currency_code: "SAR", currency_minor_unit: 2 } }], { sourceKey: "w", observedAt: "x", origin: "https://w.test" }).observations[0].productUrl, null);
  assert.equal(observations.length, 1); assert.equal(observations[0].currentPrice, 45); assert.equal(observations[0].declaredPrevious, 120);
  assert.equal(rejected.variable_price_range, 1);
});
t("json-ld strikethrough vs list price vs aggregate", () => {
  const html = `<script type="application/ld+json">[{"@type":"Product","name":"Bag","sku":"B1","image":"https://j.test/b.jpg","url":"https://j.test/p/bag",
  "offers":{"@type":"Offer","price":"100","priceCurrency":"SAR","availability":"https://schema.org/InStock","priceSpecification":[{"@type":"UnitPriceSpecification","priceType":"https://schema.org/StrikethroughPrice","price":"260"}]}},
  {"@type":"Product","name":"Watch","url":"https://j.test/p/watch","offers":{"@type":"Offer","price":"500","priceCurrency":"SAR","availability":"InStock","priceSpecification":{"priceType":"https://schema.org/ListPrice","price":"2000"}}},
  {"@type":"Product","name":"Range","offers":{"@type":"AggregateOffer","lowPrice":"10","highPrice":"90","priceCurrency":"SAR"}}]</script>`;
  const obs = extractJsonLdObservations(html, { sourceKey: "j", pageUrl: "https://j.test/p/bag", observedAt: "x" });
  assert.equal(obs.length, 2);
  assert.equal(obs[0].declaredPrevious, 260); assert.equal(obs[0].declaredPreviousKind, "strikethrough");
  assert.equal(obs[1].declaredPrevious, null); assert.equal(obs[1].referencePrice, 2000);
});
t("sitemap and link discovery", () => {
  const idx = parseSitemap(`<sitemapindex><sitemap><loc>https://j.test/sitemap-products-1.xml</loc></sitemap></sitemapindex>`);
  assert.equal(idx.sitemaps[0].loc, "https://j.test/sitemap-products-1.xml");
  const us = parseSitemap(`<urlset><url><loc>https://j.test/p/a</loc><lastmod>2026-11-01</lastmod></url></urlset>`);
  assert.equal(us.urls[0].lastmod, "2026-11-01");
  const links = discoverLinks(`<a href="/products/x">X item</a><a href="/sale/women">تخفيضات</a><a href="https://other.test/products/y">Y</a>`, "https://j.test/");
  assert.deepEqual(links.products, ["https://j.test/products/x"]); assert.deepEqual(links.dealPages, ["https://j.test/sale/women"]);
  const campaigns = Array.from({length: 14}, (_,i) => "https://j.test/sale/"+i);
  const first = listingWindow([...campaigns, campaigns[0]],0);
  const second = listingWindow(campaigns, first.start + first.selected.length);
  const third = listingWindow(campaigns, second.start + second.selected.length);
  assert.equal(first.count,14);
  assert.equal(first.selected.length,6);
  assert.equal(new Set([...first.selected,...second.selected,...third.selected]).size,14);
  assert.equal(third.selected[0], campaigns[12]);
  assert.deepEqual(listingWindow([],99).selected,[]);
  const nested = '<script type="application/ld+json">'+JSON.stringify({"@type":"ItemList",itemListElement:[{"@type":"ListItem",item:{"url":"/products/nested"}},{"@type":"ListItem",url:"https://other.test/products/bad"},{"@type":"ListItem",item:"/products/second"},{"@type":"ListItem",url:"/products/third"}]})+'</script><a href="/sale/%ZZ">عرض</a>';
  const found = discoverLinks(nested,"https://j.test/",{maxProducts:2});
  assert.deepEqual(found.products,["https://j.test/products/nested","https://j.test/products/second"]);
  assert.equal(found.dealPages.length,1);
  const base="https://j.test/sale?sort=discount";
  const page2=nextListingPage('<a href="?page=2&amp;sort=discount">2</a><a href="?page=3&amp;sort=discount">3</a>',base);
  assert.equal(page2,"https://j.test/sale?page=2&sort=discount");
  const page3=nextListingPage('<a href="?page=1&amp;sort=discount">1</a><a href="?page=3&amp;sort=discount">3</a>',page2,base);
  assert.equal(page3,"https://j.test/sale?page=3&sort=discount");
  assert.equal(nextListingPage('<a href="?page=2&amp;sort=discount">2</a>',page3,base),null);
  for(const bad of ['https://other.test/sale?page=2&sort=discount','/checkout?page=2&sort=discount','?page=2&sort=price','?page=1001&sort=discount','?page=2&page=3&sort=discount','?page=3&sort=discount'])assert.equal(nextListingPage('<a href="'+bad+'">next</a>',base),null);

});

// ---------- price memory ----------
t("run-length memory and honest coverage", () => {
  const mem = {};
  const o = p => ({ sourceKey: "s", title: "x", currentPrice: p, currency: "SAR", availability: "in_stock" });
  recordObservation(mem, "k", o(200), NOW - 2 * DAY);
  recordObservation(mem, "k", o(200), NOW - DAY);
  recordObservation(mem, "k", o(90), NOW);
  assert.equal(mem.k.seg.length, 2); assert.equal(mem.k.seg[0].n, 2);
  const w = windowStats(mem.k, 90, NOW);
  assert.equal(w.coveredDays, 2); // only 2 days of monitoring: never presented as 90
  assert.equal(memorySummary(mem.k, NOW).priceChanges, 1);
});

// ---------- price truth ----------
const obs = (over = {}) => ({ sourceKey: "s", title: "Item", productUrl: "https://s.test/p", imageUrl: "https://s.test/i.jpg", currentPrice: 100, currency: "SAR", availability: "in_stock", ...over });
const fresh = (o) => { const m = {}; return recordObservation(m, "k", o, NOW); };
const ctx = (o, extra = {}) => ({ entry: fresh(o), now: NOW, channel: "saudi", shippingEvidence: "local_context", ...extra });

t("exact threshold: no rounding to pass 50%", () => {
  assert.equal(exactPercent(50.02, 100) < 50, true);
  const o = obs({ currentPrice: 50.02, declaredPrevious: 100, declaredPreviousKind: "compare_at" });
  assert.equal(evaluate(o, ctx(o)).reason, "below_threshold");
  assert.equal(displayPercent(49.96), 49.9);
  const ok = obs({ currentPrice: 50, declaredPrevious: 100, declaredPreviousKind: "compare_at" });
  const v = evaluate(ok, ctx(ok));
  assert.equal(v.publish, true); assert.equal(v.grade, "B"); assert.equal(v.discountPercent, 50);
});
t("reference/RRP only is grade C and rejected", () => {
  const o = obs({ referencePrice: 900 });
  const v = evaluate(o, ctx(o)); assert.equal(v.publish, false); assert.equal(v.grade, "C");
  const h = obs({ htmlPrevious: 900 }); assert.equal(evaluate(h, ctx(h)).reason, "reference_price_only");
  assert.equal(evaluate(obs(), ctx(obs())).reason, "no_verifiable_previous_price");
});
t("stock, currency, image, price error gates", () => {
  const b = { declaredPrevious: 400, declaredPreviousKind: "compare_at" };
  for (const [over, reason] of [[{ availability: "out_of_stock" }, "out_of_stock"], [{ availability: "unknown" }, "availability_unknown"], [{ currency: null }, "unknown_currency"], [{ imageUrl: null }, "no_image"], [{ currentPrice: 2, declaredPrevious: 400 }, "suspected_price_error"]]) {
    const o = obs({ ...b, ...over }); assert.equal(evaluate(o, ctx(o)).reason, reason);
  }
});
t("global needs Saudi storefront or confirmed shipping; FX handled", () => {
  const o = obs({ declaredPrevious: 400, declaredPreviousKind: "compare_at", currency: "EUR" });
  assert.equal(evaluate(o, ctx(o, { channel: "global", shippingEvidence: "unknown" })).reason, "shipping_to_saudi_unverified");
  assert.equal(evaluate(o, ctx(o, { channel: "global", shippingEvidence: "sa_storefront" })).reason, "fx_unavailable");
  const v = evaluate(o, ctx(o, { channel: "global", shippingEvidence: "sa_storefront", fx: { source: "ECB", date: "2026-12-01", rates: { EUR: 4 } } }));
  assert.equal(v.publish, true); assert.equal(v.sar.current, 400);
  const u = obs({ declaredPrevious: 400, declaredPreviousKind: "compare_at", currency: "USD" });
  assert.equal(evaluate(u, ctx(u)).sar.current, 375);
});
t("grade A from own monitoring", () => {
  const m = {}; const o = p => obs({ currentPrice: p });
  for (let d = 30; d >= 1; d -= 3) recordObservation(m, "k", o(200), NOW - d * DAY);
  const e = recordObservation(m, "k", o(90), NOW);
  const v = evaluate(o(90), { entry: e, now: NOW, channel: "saudi", shippingEvidence: "local_context" });
  assert.equal(v.publish, true); assert.equal(v.grade, "A"); assert.equal(v.reference, 200); assert.equal(v.discountPercent, 55);
});
t("history overrides an inflated store 'previous' price", () => {
  const m = {}; const o = p => obs({ currentPrice: p, declaredPrevious: 400, declaredPreviousKind: "compare_at" });
  for (let d = 30; d >= 1; d -= 3) recordObservation(m, "k", obs({ currentPrice: 120 }), NOW - d * DAY);
  const e = recordObservation(m, "k", o(90), NOW);
  const v = evaluate(o(90), { entry: e, now: NOW, channel: "saudi", shippingEvidence: "local_context" });
  assert.equal(v.publish, false); assert.equal(v.reason, "below_threshold"); // 25% vs observed regular price, not 77.5%
});
t("perpetual markdown is rejected", () => {
  const m = {}; const o = obs({ currentPrice: 100, declaredPrevious: 300, declaredPreviousKind: "compare_at" });
  for (let d = 40; d >= 0; d -= 4) recordObservation(m, "k", o, NOW - d * DAY);
  assert.equal(evaluate(o, { entry: m.k, now: NOW, channel: "saudi", shippingEvidence: "local_context" }).reason, "perpetual_markdown");
});
t("price raised right before the discount is rejected", () => {
  const m = {};
  for (let d = 40; d >= 12; d -= 2) recordObservation(m, "k", obs({ currentPrice: 140 }), NOW - d * DAY);
  recordObservation(m, "k", obs({ currentPrice: 300 }), NOW - 10 * DAY);
  recordObservation(m, "k", obs({ currentPrice: 300 }), NOW - 5 * DAY);
  const o = obs({ currentPrice: 140, declaredPrevious: 300, declaredPreviousKind: "compare_at" });
  const e = recordObservation(m, "k", o, NOW);
  const v = evaluate(o, { entry: e, now: NOW, channel: "saudi", shippingEvidence: "local_context" });
  assert.equal(v.publish, false); assert.equal(v.reason, "not_below_30d_low"); // 140 is its own 30-day low
});
t("reviewer #1: a spike before the cut cannot create grade A", () => {
  const m = {};
  for (let d = 31; d >= 17; d -= 1) recordObservation(m, "k", obs({ currentPrice: 100 }), NOW - d * DAY);
  for (let d = 16; d >= 1; d -= 1) recordObservation(m, "k", obs({ currentPrice: 250 }), NOW - d * DAY);
  const e = recordObservation(m, "k", obs({ currentPrice: 100 }), NOW);
  assert.equal(evaluate(obs({ currentPrice: 100 }), { entry: e, now: NOW, channel: "saudi", shippingEvidence: "local_context" }).publish, false);
});
t("reviewer #2: out-of-stock prices are not evidence", () => {
  const m = {};
  for (let d = 10; d >= 1; d -= 1) recordObservation(m, "k", obs({ currentPrice: 250, availability: "out_of_stock" }), NOW - d * DAY);
  const e = recordObservation(m, "k", obs({ currentPrice: 100 }), NOW);
  assert.equal(evaluate(obs({ currentPrice: 100 }), { entry: e, now: NOW, channel: "saudi", shippingEvidence: "local_context" }).publish, false);
});
t("reviewer #3: offers of one JSON-LD product keep separate identities", () => {
  const html = `<script type="application/ld+json">{"@type":"Product","name":"Oud","url":"https://j.test/p/oud","image":"https://j.test/o.jpg","offers":[{"@type":"Offer","sku":"OUD-100","price":"300","priceCurrency":"SAR","availability":"InStock"},{"@type":"Offer","sku":"OUD-10","price":"90","priceCurrency":"SAR","availability":"InStock"},{"@type":"Offer","price":"50","priceCurrency":"SAR"}]}</script>`;
  const o = extractJsonLdObservations(html, { sourceKey: "j", pageUrl: "https://j.test/p/oud", observedAt: "x" });
  assert.equal(o.length, 2); // the indistinguishable third offer is skipped
  assert.notEqual(identityKey(o[0]), identityKey(o[1]));
});
t("reviewer #7: robots encoding and empty agent", () => {
  const r = parseRobots("User-agent: *\nDisallow: /منتجات\nDisallow: /%d8%b9\nUser-agent:\nAllow: /");
  assert.equal(isAllowed(r, "https://s.test/منتجات/1"), false);
  assert.equal(isAllowed(r, "https://s.test/%D8%B9x"), false);
  assert.equal(isAllowed(r, "https://s.test/ok"), true);
});
t("reviewer #8: normal Imperva pages are not challenges", () => {
  assert.equal(isChallengePage(`<html><script src="/_Incapsula_Resource?x=1"></script>${"<div>p</div>".repeat(20000)}</html>`), false);
  assert.equal(isChallengePage(`<html><script src="/_Incapsula_Resource?x=1"></script></html>`), true);
});

// ---------- scheduler ----------
t("adaptive scheduling and cooldowns", () => {
  const sources = [{ key: "a", priority: 100 }, { key: "b", priority: 50 }, { key: "c", priority: 90 }];
  const state = { a: { cooldownUntil: NOW + DAY }, b: { status: "producing", lastAttemptAt: NOW - 4 * 3_600_000 } };
  const sel = selectSources(sources, state, { now: NOW, max: 2 }).map(s => s.key);
  assert.deepEqual(sel.includes("a"), false); assert.equal(sel.length, 2);
  assert.equal(cooldownFor("refused", 1), 12 * 3_600_000);
  assert.equal(cooldownFor("refused", 10), 14 * DAY);
  const st = updateSourceState({}, { primaryKind: "challenge", failed: true, blocked: true, observations: 0, deals: 0 }, NOW);
  assert.equal(st.status, "blocked"); assert.equal(st.cooldownUntil, NOW + 12 * 3_600_000);
  const ok = updateSourceState(st, { primaryKind: "ok", connected: true, observations: 40, deals: 3 }, NOW);
  assert.equal(ok.status, "producing"); assert.equal(ok.cooldownUntil, null);
  assert.equal(originFor({ pages: [{ url: "https://en-saudi.ounass.com/sale" }] }), "https://en-saudi.ounass.com");
  assert.equal(originFor({ domain: "xcite.com", pages: [] }), "https://www.xcite.com");
  assert.equal(isScannable({ sourceRole: "merchant_direct", publishAllowed: false }), true);   // V4 never scanned these
  assert.equal(isScannable({ sourceRole: "discovery_only" }), false);
  assert.equal(isScannable({ sourceRole: "merchant_direct", accessPolicy: "terms_forbid" }), false);
  const probeVsApproved = selectSources([{ key: "p", priority: 99, publishAllowed: false, sourceRole: "merchant_direct" }, { key: "q", priority: 99, sourceRole: "merchant_direct" }], {}, { now: NOW, max: 1 });
  assert.equal(probeVsApproved[0].key, "q");
});

console.log(`v5 self-test: ${passed} groups passed`);

{
  const read=(offers, extra={})=>extractJsonLdObservations(
    '<script type="application/ld+json">'+JSON.stringify({"@type":"Product",name:"Test",offers,...extra})+'</script>',
    {sourceKey:"fixture",pageUrl:"https://shop.test/p",observedAt:"x"});
  const offer={"@type":"Offer",price:30,priceCurrency:"SAR"};
  const [a,b]=read([{...offer,sku:"a",itemOffered:{gtin12:"036000291452"}},{...offer,sku:"b"}],
    {gtin13:"4006381333931",brand:"Shop",mpn:"parent"});
  assert.equal(a.gtin,"00036000291452");
  assert.equal(b.gtin,null);
  assert.equal(b.mpn,null);
  assert.equal(read({...offer,gtin8:"96385074"})[0].gtin,"00000096385074");
  assert.equal(read({...offer,gtin13:"4006381333931"},{gtin12:"036000291452"})[0].gtin,null);
}

// Regression cases for mixed separators, currency punctuation and separate amounts.
for (const [raw,expected] of [
  ["١٬٢٩٩٫٩٥ ر.س",1299.95],["ر.س ٢٩٩",299],["99.90 ر.س",99.9],
  ["خصم ٥٠٪",null],["50% OFF",null],["50 ريال بدل 100 ريال",null],
  ["من ٣٠ إلى ٦٠",null],["1.299,90 €",1299.9],["1,299.50 SAR",1299.5],
  ["١٢ ٣٤٥٫٥٠ ريال",12345.5],["-99",null],["1.500.000",1500000],
  ["22,90 €",22.9],["50 - 70",null],["۰٫۹۹ ر.س.",0.99],["1,2,3",null]
]) assert.equal(toNumber(raw),expected,raw);
