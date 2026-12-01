// End-to-end test: runs the full V5 engine against simulated storefronts (mocked fetch, temp dir).
// Covers robots compliance, block classification, Shopify / WooCommerce / JSON-LD adapters, Price Truth,
// dedupe, atomic publishing, ops metrics and a second (recovery) run. Run: node scripts/v5-e2e-test.mjs
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const tmp = await fs.mkdtemp(path.join(os.tmpdir(), "radar-v5-e2e-"));
await fs.mkdir(path.join(tmp, "data/sources"), { recursive: true });
await fs.mkdir(path.join(tmp, "public/data"), { recursive: true });
const rows = [
  ["shop_sa", "متجر شوبيفاي", "shop.test", "local", 90, "merchant_direct", true, "SA", "saudi", [["sale", "https://shop.test/collections/sale"]]],
  ["woo_sa", "متجر ووكومرس", "woo.test", "local", 80, "merchant_direct", true, "SA", "saudi", []],
  ["salla_sa", "متجر سلة", "salla.test", "local", 80, "merchant_direct", true, "SA", "saudi", [["sale", "https://salla.test/offers"]]],
  ["blocked_sa", "متجر محجوب", "blocked.test", "local", 100, "merchant_direct", true, "SA", "saudi", []],
  ["closed_sa", "متجر يمنع الزحف", "closed.test", "local", 70, "merchant_direct", true, "SA", "saudi", []],
  ["intl", "متجر عالمي", "intl.test", "international_to_sa", 60, "merchant_direct", true, "GB", "global", []],
  ["forum", "منتدى عروض", "forum.test", "unknown", 50, "discovery_only", true, "SA", "saudi", []],
];
await fs.writeFile(path.join(tmp, "data/sources/part1.json"), JSON.stringify({ v: "test", s: rows }));

const jsonld = (o) => `<script type="application/ld+json">${JSON.stringify(o)}</script>`;
const pages = {
  "https://shop.test/robots.txt": [200, "User-agent: *\nDisallow: /checkout"],
  "https://shop.test/": [200, `<html><script src="//cdn.shopify.com/s/t.js"></script><script>Shopify.currency = {"active":"SAR","rate":"1.0"};</script><script src="https://static.cloudflareinsights.com/beacon.min.js"></script></html>`],
  "https://shop.test/collections/sale/products.json?limit=250&page=1": [200, JSON.stringify({ products: [
    { id: 1, title: "Oud Royal", handle: "oud-royal", vendor: "House", tags: [], images: [{ src: "https://shop.test/oud.jpg" }], variants: [
      { id: 11, title: "50 ml", price: "100.00", compare_at_price: "250.00", available: true },   // 60% B -> publish
      { id: 12, title: "100 ml", price: "180.00", compare_at_price: "300.00", available: true },  // 40% -> reject
      { id: 13, title: "200 ml", price: "100.00", compare_at_price: "500.00", available: false }] }, // OOS -> reject
  ] })],
  "https://www.woo.test/robots.txt": [404, ""],
  "https://www.woo.test/": [200, `<link rel="stylesheet" href="/wp-content/plugins/woocommerce/a.css">`],
  "https://www.woo.test/wp-json/wc/store/v1/products?on_sale=true&per_page=100&page=1": [200, JSON.stringify([
    { id: 7, name: "Air Fryer", permalink: "https://www.woo.test/p/air-fryer", is_in_stock: true, images: [{ src: "https://www.woo.test/af.jpg" }], prices: { price: "15000", regular_price: "40000", sale_price: "15000", currency_code: "SAR", currency_minor_unit: 2 } },
  ])],
  "https://salla.test/robots.txt": [200, "User-agent: *\nAllow: /\nSitemap: https://salla.test/sitemap.xml"],
  "https://salla.test/": [200, `<link href="https://cdn.salla.network/t.css"><a href="/offers">عروض</a>`],
  "https://salla.test/offers": [200, `<a href="/p/abaya">عباية سوداء</a><a href="/p/watch">ساعة</a>`],
  "https://salla.test/sitemap.xml": [200, `<urlset><url><loc>https://salla.test/p/abaya</loc></url></urlset>`],
  "https://salla.test/p/abaya": [200, jsonld({ "@type": "Product", name: "عباية سوداء", sku: "AB1", image: "https://salla.test/a.jpg", url: "https://salla.test/p/abaya", offers: { "@type": "Offer", price: "120", priceCurrency: "SAR", availability: "https://schema.org/InStock", priceSpecification: { priceType: "https://schema.org/StrikethroughPrice", price: "400" } } })],
  "https://salla.test/p/watch": [200, jsonld({ "@type": "Product", name: "ساعة", image: "https://salla.test/w.jpg", url: "https://salla.test/p/watch", offers: { "@type": "Offer", price: "300", priceCurrency: "SAR", availability: "InStock", priceSpecification: { priceType: "https://schema.org/ListPrice", price: "3000" } } })],
  "https://www.blocked.test/robots.txt": [403, "Forbidden"],
  "https://www.blocked.test/": [403, `<html><head><title>Just a moment...</title></head><script>window._cf_chl_opt={}</script></html>`],
  "https://www.closed.test/robots.txt": [200, "User-agent: *\nDisallow: /"],
  "https://www.intl.test/robots.txt": [200, ""],
  "https://www.intl.test/": [200, `<script src="//cdn.shopify.com/x.js"></script><script>Shopify.currency = {"active":"GBP","rate":"1.0"};</script>`],
  "https://www.intl.test/collections/sale/products.json?limit=250&page=1": [200, JSON.stringify({ products: [{ id: 3, title: "Coat", handle: "coat", images: [{ src: "https://www.intl.test/c.jpg" }], variants: [{ id: 31, title: "M", price: "50.00", compare_at_price: "200.00", available: true }] }] })],
};
const hits = [];
globalThis.fetch = async (url) => {
  hits.push(url);
  const hit = pages[url];
  if (!hit) return new Response("not found", { status: 404 });
  return new Response(hit[1], { status: hit[0], headers: { "content-type": url.endsWith(".json") || url.includes("products.json") || url.includes("wp-json") ? "application/json" : "text/html" } });
};

process.env.RADAR_HOST_INTERVAL_MS = "0";
process.env.RADAR_CONCURRENCY = "3";
process.chdir(tmp);
const engineUrl = pathToFileURL(path.join(here, "radar-v5.mjs")).href;
await (await import(engineUrl + "?run=1")).done;

const read = async p => JSON.parse(await fs.readFile(path.join(tmp, p), "utf8"));
const deals = await read("public/data/deals.json");
const ops = await read("public/data/ops-status.json");
const titles = deals.deals.map(d => d.title).sort();
assert.deepEqual(titles, ["Air Fryer", "Oud Royal — 50 ml", "عباية سوداء"]);
for (const d of deals.deals) {
  assert.ok(d.discountPercent >= 50, d.title);
  assert.equal(d.evidenceGrade, "B");
  assert.ok(d.imageUrl && d.productUrl && d.verifiedAt);
}
assert.equal(deals.deals.find(d => d.title === "Air Fryer").discountPercent, 62.5);
assert.equal(deals.policy.roundingToPass, false);
// no request may hit a robots-disallowed path
assert.equal(hits.some(u => u.startsWith("https://www.closed.test/") && !u.endsWith("/robots.txt")), false);
assert.equal(hits.some(u => u.includes("forum.test")), false); // discovery-only sources are not crawled
const m = ops.metrics;
assert.equal(m.LIVE_VERIFIED_DEALS, 3);
assert.equal(m.SOURCES_PRODUCING_DEALS, 3);
assert.equal(m.SOURCES_BLOCKED >= 2, true); // challenge + robots disallow-all
assert.ok(m.PRODUCTS_REJECTED >= 4);
const reasons = Object.fromEntries(ops.rejectionReasons.map(r => [r.reason, r.count]));
assert.equal(reasons.below_threshold, 1);
assert.equal(reasons.out_of_stock, 1);
assert.equal(reasons.reference_price_only, 1);
assert.equal(reasons.shipping_to_saudi_unverified, 1); // GBP shop, no Saudi storefront -> rejected, not assumed
assert.equal(Object.values(reasons).every(c => c > 0), true);
const st = await read("data/v5/source-state.json");
assert.equal(st.shop_sa.platform, "shopify"); assert.equal(st.shop_sa.status, "producing");
assert.equal(st.blocked_sa.status, "blocked"); assert.ok(st.blocked_sa.cooldownUntil > Date.now());
assert.equal(st.salla_sa.platform, "salla");

// ---- second run: recovery from state, blocked source is cooling down, deals re-verified not duplicated ----
hits.length = 0;
await (await import(engineUrl + "?run=2")).done;
const deals2 = await read("public/data/deals.json");
assert.equal(deals2.deals.length, 3);
assert.equal((await read("public/data/ops-status.json")).metrics.EXPIRED_DEALS_REMOVED, 0); // re-verified, not expired
assert.equal(hits.some(u => u.includes("blocked.test")), false); // backoff respected
const mem = await read("data/v5/price-memory.json");
assert.ok(Object.values(mem).some(e => e.checks === 2));
console.log(`v5 e2e: passed (${deals2.deals.length} deals, ${hits.length} requests in run 2)`);
await fs.rm(tmp, { recursive: true, force: true });
