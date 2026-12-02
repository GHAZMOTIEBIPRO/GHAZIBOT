// Adversarial tests: try to trick Price Truth and the HTTP layer. Property-based (seeded) + named attacks.
// Run: node scripts/v6-adversarial-test.mjs
import assert from "node:assert/strict";
import { recordObservation } from "./v5/price-memory.mjs";
import { evaluate, exactPercent } from "./v5/price-truth.mjs";
import { identityKey } from "./v5/normalize.mjs";
import { PoliteClient } from "./v5/http.mjs";

const DAY = 86_400_000, HOUR = 3_600_000;
const NOW = Date.parse("2026-12-01T09:00:00Z");
let seed = 20261201;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 2 ** 32);
const pick = a => a[Math.floor(rnd() * a.length)];
const base = o => ({ sourceKey: "s", title: "Item", productUrl: "https://s.test/p", imageUrl: "https://s.test/i.jpg", currency: "SAR", availability: "in_stock", ...o });
const ctx = (entry, extra = {}) => ({ entry, now: NOW, channel: "saudi", shippingEvidence: "local_context", ...extra });

// ---------------- property-based ----------------
let published = 0, cases = 0;
const reasons = {};
for (let iter = 0; iter < 4000; iter++) {
  const mem = {};
  const days = Math.floor(rnd() * 60);
  const regular = pick([50, 99, 100, 120, 199.99, 250, 400, 1000]);
  let t = NOW - days * DAY;
  // random history: regular price with spikes, drops, out-of-stock periods, unknown stock, gaps
  while (t < NOW - HOUR) {
    const kind = rnd();
    const p = kind < 0.55 ? regular : kind < 0.7 ? regular * pick([1.5, 2, 3, 5]) : kind < 0.85 ? regular * pick([0.3, 0.45, 0.5, 0.6]) : regular * pick([0.9, 1.1]);
    const availability = rnd() < 0.15 ? "out_of_stock" : rnd() < 0.05 ? "unknown" : "in_stock";
    recordObservation(mem, "k", base({ currentPrice: Math.round(p * 100) / 100, availability }), t);
    t += pick([4 * HOUR, 8 * HOUR, DAY, 3 * DAY, 9 * DAY]); // includes large gaps
  }
  const current = Math.round(regular * pick([0.02, 0.03, 0.2, 0.4, 0.49999, 0.5, 0.5001, 0.51, 0.7, 1, 1.2]) * 100) / 100;
  const declaredKind = pick([null, "compare_at", "regular_price", "strikethrough", "list_price", "rrp"]);
  const obs = base({
    currentPrice: current,
    availability: pick(["in_stock", "in_stock", "in_stock", "out_of_stock", "unknown"]),
    currency: pick(["SAR", "SAR", "USD", "EUR", null, "sar"]),
    imageUrl: rnd() < 0.95 ? "https://s.test/i.jpg" : null,
    declaredPrevious: declaredKind ? Math.round(regular * pick([0.8, 1, 2, 4, 10, 60]) * 100) / 100 : null,
    declaredPreviousKind: declaredKind,
    referencePrice: rnd() < 0.3 ? regular * 5 : null,
    htmlPrevious: rnd() < 0.3 ? regular * 4 : null,
  });
  const entry = recordObservation(mem, "k", obs, NOW);
  const v = evaluate(obs, ctx(entry, { fx: rnd() < 0.5 ? { source: "ECB", date: "2026-12-01", rates: { EUR: 4.1 } } : null }));
  cases++;
  reasons[v.reason] = (reasons[v.reason] || 0) + 1;
  if (!v.publish) continue;
  published++;
  // invariants of every published deal
  assert.ok(["A", "B"].includes(v.grade), "grade");
  assert.equal(obs.availability, "in_stock");
  assert.ok(obs.imageUrl && obs.productUrl);
  assert.ok(/^[A-Z]{3}$/.test(obs.currency));
  const raw = exactPercent(obs.currentPrice, v.reference);
  assert.ok(raw >= 50, `raw ${raw}`);
  assert.ok(raw <= 97);
  assert.ok(v.discountPercent >= 50 && v.discountPercent <= raw + 1e-9, "display never above exact");
  if (v.grade === "A") {
    const c = v.referenceWindow;
    assert.ok(c && c.observedDays >= 7, "A needs >=7 observed days");
    // reference must be an in-stock price we really observed, and the lowest one in the window
    const inStock = entry.seg.filter(s => s.a === 1 && s.p !== obs.currentPrice);
    assert.ok(inStock.some(s => s.p === v.reference), "A reference was observed in stock");
    if (/مكتملة\)/.test(v.referenceLabelAr)) assert.equal(c.complete, true, "never claims a complete 30 days falsely");
    if (!c.complete) assert.match(v.referenceLabelAr, /غير مكتملة/);
  } else {
    assert.ok(["compare_at", "regular_price", "strikethrough"].includes(obs.declaredPreviousKind), "B only from structured store price");
    assert.equal(v.reference, obs.declaredPrevious);
    assert.match(v.referenceLabelAr, /معلن من المتجر/);
  }
}
assert.ok(published > 20 && published < cases, `published ${published}/${cases}`);
console.log(`adversarial property suite: ${cases} cases, ${published} published, all invariants hold`);

// ---------------- named attacks ----------------
const run = (history, obs, extra) => { const m = {}; for (const [daysAgo, o] of history) recordObservation(m, "k", base(o), NOW - daysAgo * DAY); return evaluate(base(obs), ctx(recordObservation(m, "k", base(obs), NOW), extra)); };
const daily = (from, to, o) => Array.from({ length: from - to + 1 }, (_, i) => [from - i, o]);
const attacks = [
  ["fake compare_at, price never changes (perpetual)", daily(40, 1, { currentPrice: 100, declaredPrevious: 1000, declaredPreviousKind: "compare_at" }), { currentPrice: 100, declaredPrevious: 1000, declaredPreviousKind: "compare_at" }],
  ["raise to 300 for 10 days then 'cut' back to 140", [...daily(40, 11, { currentPrice: 140 }), ...daily(10, 1, { currentPrice: 300 })], { currentPrice: 140, declaredPrevious: 300, declaredPreviousKind: "compare_at" }],
  ["high price only while out of stock", daily(20, 1, { currentPrice: 900, availability: "out_of_stock" }), { currentPrice: 100 }],
  ["flip-flop 100/250 every day", Array.from({ length: 30 }, (_, i) => [30 - i, { currentPrice: i % 2 ? 250 : 100 }]), { currentPrice: 100 }],
  ["49.999% exactly below threshold", [], { currentPrice: 50.001, declaredPrevious: 100, declaredPreviousKind: "compare_at" }],
  ["RRP / list price only", [], { currentPrice: 100, referencePrice: 900 }],
  ["declared kind list_price is not a sale price", [], { currentPrice: 100, declaredPrevious: 900, declaredPreviousKind: "list_price" }],
  ["98% (price error)", [], { currentPrice: 2, declaredPrevious: 100, declaredPreviousKind: "compare_at" }],
  ["first-seen 92% store claim is quarantined", [], { currentPrice: 8, declaredPrevious: 100, declaredPreviousKind: "compare_at" }],
  ["negative / NaN price", [], { currentPrice: NaN, declaredPrevious: 100, declaredPreviousKind: "compare_at" }],
  ["lowercase currency", [], { currentPrice: 10, declaredPrevious: 100, declaredPreviousKind: "compare_at", currency: "sar" }],
  ["global store without Saudi storefront", [], { currentPrice: 10, declaredPrevious: 100, declaredPreviousKind: "compare_at" }, { channel: "global", shippingEvidence: "unknown" }],
  ["6 days of history cannot be grade A", daily(6, 1, { currentPrice: 300 }), { currentPrice: 100 }],
];
for (const [name, history, obs, extra] of attacks) {
  const v = run(history, obs, extra);
  assert.equal(v.publish, false, `ATTACK SUCCEEDED: ${name} -> ${JSON.stringify(v).slice(0, 200)}`);
}
// a genuine cut must still pass (the engine is not simply refusing everything)
const genuine = run(daily(35, 1, { currentPrice: 300 }), { currentPrice: 120 });
assert.equal(genuine.publish, true); assert.equal(genuine.grade, "A"); assert.equal(genuine.referenceWindow.complete, true);
assert.match(genuine.referenceLabelAr, /30 يومًا/);
const partial = run(daily(10, 1, { currentPrice: 300 }), { currentPrice: 120 });
assert.equal(partial.grade, "A"); assert.equal(partial.referenceWindow.complete, false);
assert.match(partial.referenceLabelAr, /على امتداد 10 يومًا/);
assert.match(partial.referenceLabelAr, /غير مكتملة/);

// ---- committee round 2 (price-truth reviewer F1..F10): each must now be blocked ----
const at = (daysAgo, o) => [daysAgo, o];
const round2 = [
  ["F1 sparse checks stretched into a 'complete' month", [at(30, { currentPrice: 300 }), at(15, { currentPrice: 300 }), at(1, { currentPrice: 300 })], { currentPrice: 120 }, v => v.publish === false || v.referenceWindow?.complete === false],
  ["F4 a cut from 60 days ago is not a current reduction", [...daily(90, 61, { currentPrice: 300 }), ...daily(60, 1, { currentPrice: 100 })], { currentPrice: 100 }],
  ["F2 'was' price seen once 60 days ago", [at(60, { currentPrice: 250 }), ...daily(59, 1, { currentPrice: 100 })], { currentPrice: 100, declaredPrevious: 250, declaredPreviousKind: "compare_at" }],
  ["F3 'was' price only while out of stock", [...daily(40, 20, { currentPrice: 250, availability: "out_of_stock" }), ...daily(19, 1, { currentPrice: 100 })], { currentPrice: 100, declaredPrevious: 250, declaredPreviousKind: "compare_at" }],
  ["F5 short history: cheaper days ago, then raised", [at(5, { currentPrice: 100 }), at(3, { currentPrice: 100 }), at(2, { currentPrice: 300 })], { currentPrice: 120, declaredPrevious: 300, declaredPreviousKind: "compare_at" }],
  ["F10 90%+ quarantine is not lifted one hour later", [[1 / 24, { currentPrice: 8, declaredPrevious: 100, declaredPreviousKind: "compare_at" }]], { currentPrice: 8, declaredPrevious: 100, declaredPreviousKind: "compare_at" }],
];
for (const [name, history, obs, okFn] of round2) {
  const v = run(history, obs);
  assert.ok(okFn ? okFn(v) : v.publish === false, `ATTACK SUCCEEDED: ${name} -> ${v.reason} ${v.grade}`);
}
// F6 currency switch and F7 default-variant switch: new identity / reset history, never a price drop
assert.notEqual(identityKey({ sourceKey: "s", productId: "1", currency: "SAR" }), identityKey({ sourceKey: "s", productId: "1", currency: "USD" }));
{ const m = {}; for (let d = 35; d >= 1; d--) recordObservation(m, "k", base({ currentPrice: 300, sku: "OUD-100", size: "100ml" }), NOW - d * DAY);
  const e = recordObservation(m, "k", base({ currentPrice: 100, sku: "OUD-50", size: "50ml" }), NOW);
  assert.equal(e.seg.length, 1, "unit change starts a new history");
  assert.equal(evaluate(base({ currentPrice: 100, sku: "OUD-50", size: "50ml" }), ctx(e)).publish, false); }
console.log(`committee round 2: ${round2.length + 2} more attacks blocked`);
// sizes / condition / seller never share a history
const k = o => identityKey({ sourceKey: "s", productId: "1", ...o });
assert.equal(new Set([k({ variantId: "50ml" }), k({ variantId: "100ml" }), k({ condition: "refurbished" }), k({ seller: "A" }), k({ seller: "B" })]).size, 5);
console.log(`named attacks: ${attacks.length} blocked; genuine 30-day and partial-window cuts accepted with honest labels`);

// ---------------- reviewer issue 11: redirects must obey the target host's robots.txt ----------------
const hits = [];
const routes = {
  "https://a.test/robots.txt": [200, "User-agent: *\nAllow: /"],
  "https://a.test/go": [301, "", { location: "https://b.test/private/item" }],
  "https://a.test/rel": [302, "", { location: "/final" }],
  "https://a.test/final": [200, "<html>ok</html>"],
  "https://b.test/robots.txt": [200, "User-agent: *\nDisallow: /private"],
  "https://b.test/private/item": [200, "SECRET"],
};
const fakeFetch = async (url, init) => {
  hits.push(url);
  assert.equal(init.redirect, "manual", "client must not let fetch follow redirects on its own");
  const r = routes[url] || [404, ""];
  return new Response(r[1] || null, { status: r[0], headers: r[2] || {} });
};
const client = new PoliteClient({ fetchImpl: fakeFetch, minHostIntervalMs: 0 });
const red = await client.get("https://a.test/go");
assert.equal(red.kind, "robots_disallowed");
assert.equal(hits.includes("https://b.test/private/item"), false, "disallowed redirect target was fetched");
const rel = await client.get("https://a.test/rel");
assert.equal(rel.kind, "ok"); assert.equal(rel.url, "https://a.test/final");
console.log("issue 11 proven fixed: cross-host redirect checked against the target's robots.txt; target never fetched");

// ---------------- SSRF: store data must never make the runner call internal addresses ----------------
{
  const { isPrivateAddress } = await import("./v5/http.mjs");
  for (const ip of ["127.0.0.1", "10.1.2.3", "172.16.0.9", "192.168.1.1", "169.254.169.254", "100.64.0.1", "::1", "fd00::1", "::ffff:127.0.0.1"]) assert.equal(isPrivateAddress(ip), true, ip);
  for (const ip of ["93.184.216.34", "8.8.8.8", "172.32.0.1", "2606:4700::1111"]) assert.equal(isPrivateAddress(ip), false, ip);
  const seen = [];
  const routes2 = {
    "https://pub.test/robots.txt": [200, "User-agent: *\nAllow: /"],
    "https://pub.test/r": [302, "", { location: "http://169.254.169.254/latest/meta-data/" }],
    "https://pub.test/r2": [302, "", { location: "http://internal.test/admin" }],
  };
  const f2 = async (url, init) => { seen.push(url); const r = routes2[url] || [404, ""]; return new Response(r[1] || null, { status: r[0], headers: r[2] || {} }); };
  const lookup = async h => (h === "internal.test" ? ["10.0.0.5"] : ["93.184.216.34"]); // DNS that points a public-looking name inward
  const c2 = new PoliteClient({ fetchImpl: f2, minHostIntervalMs: 0, lookup });
  assert.equal((await c2.get("https://pub.test/r")).kind, "blocked_private_address");
  assert.equal((await c2.get("https://pub.test/r2")).kind, "blocked_private_address");
  assert.equal((await c2.get("http://localhost:8080/")).kind, "blocked_private_address");
  assert.equal(seen.some(u => /169\.254|internal\.test|localhost/.test(u)), false, "internal address was requested");
  console.log("SSRF: metadata IP, private DNS target and localhost all blocked before any request");
}
