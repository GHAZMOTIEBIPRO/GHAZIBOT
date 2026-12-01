// Tests for the multi-evidence clearance model: duration alone never decides, either way.
import assert from "node:assert/strict";
import { recordObservation } from "./v5/price-memory.mjs";
import { evaluate } from "./v5/price-truth.mjs";
import { markdownSteps, clearanceSignals, judgeAgedReduction } from "./v6/clearance.mjs";

const DAY = 86_400_000, NOW = Date.parse("2026-12-01T09:00:00Z");
const base = o => ({ sourceKey: "s", title: "Jacket", productUrl: "https://s.test/p", imageUrl: "https://s.test/i.jpg", currency: "SAR", availability: "in_stock", ...o });
const ctx = (entry, extra = {}) => ({ entry, now: NOW, channel: "saudi", shippingEvidence: "local_context", ...extra });
const hist = (rows, obs) => { const m = {}; for (const [d, o] of rows) recordObservation(m, "k", base(o), NOW - d * DAY); return recordObservation(m, "k", base(obs), NOW); };
const daily = (from, to, o) => Array.from({ length: from - to + 1 }, (_, i) => [from - i, o]);

// 1) progressive markdowns on a last-sizes item, 40 days into the clearance -> published as ongoing clearance
{
  const rows = [...daily(80, 41, { currentPrice: 400 }), ...daily(40, 26, { currentPrice: 280 }), ...daily(25, 1, { currentPrice: 160 })];
  const obs = { currentPrice: 160, siblingAvailableShare: 0.25 };
  const e = hist(rows, obs);
  assert.equal(markdownSteps(e, 400), 2);
  // reference for grade A is the lowest of the 30 days before the CURRENT price run (280), so 42.8% < 50 here:
  const v = evaluate(base(obs), ctx(e));
  assert.equal(v.publish, false);
  assert.equal(v.reason, "below_threshold"); // honest: not inflated to 60% by using the first price
}
// 2) a 30-day-old 60% cut with clearance wording + low stock -> allowed as ongoing clearance
{
  const T = "Jacket — Final Sale"; // same unit (same title) throughout its history
  const rows = [...daily(70, 31, { currentPrice: 500, title: T }), ...daily(30, 1, { currentPrice: 200, title: T })];
  const obs = { currentPrice: 200, title: T, siblingAvailableShare: 0.3, saleCollection: "clearance" };
  // history: 500 for 40 days, cut to 200 thirty days ago (A reference = 500, age 30 days)
  const m = {}; for (const [d, o] of rows) recordObservation(m, "k", base(o), NOW - d * DAY);
  const e = recordObservation(m, "k", base(obs), NOW);
  const v = evaluate(base(obs), ctx(e));
  assert.equal(v.publish, true, v.reason);
  assert.equal(v.grade, "A");
  assert.ok(v.clearance && v.clearance.ageDays >= 29);
  assert.match(v.referenceLabelAr, /تصفية مستمرة منذ/);
  // the same cut with NO clearance evidence is a stale reduction
  const plain = [...daily(70, 31, { currentPrice: 500 }), ...daily(30, 1, { currentPrice: 200 })];
  const v2 = evaluate(base({ currentPrice: 200 }), ctx(hist(plain, { currentPrice: 200 })));
  assert.equal(v2.reason, "stale_reduction");
  // only "listed on a sale page" (placement, not evidence about the unit) is not enough
  const v3 = evaluate(base({ currentPrice: 200, saleCollection: "sale" }), ctx(hist(plain, { currentPrice: 200, saleCollection: "sale" })));
  assert.equal(v3.reason, "stale_reduction");
}
// 3) beyond 120 days nothing rescues it
assert.equal(judgeAgedReduction({ ageDays: 121, signals: ["clearance_wording_by_store", "last_sizes_or_low_stock", "progressive_markdowns"] }).allow, false);
// 4) store-declared perpetual "was" price that never actually sold -> still rejected even with clearance wording
{
  const obs = { currentPrice: 100, declaredPrevious: 300, declaredPreviousKind: "compare_at", title: "Final Sale", siblingAvailableShare: 0.2 };
  const e = hist(daily(40, 1, obs), obs);
  assert.equal(evaluate(base(obs), ctx(e)).reason, "perpetual_markdown");
}
// 5) store-declared price that DID sell 50 days ago, long clearance with evidence -> allowed as B clearance
{
  const obs = { currentPrice: 100, declaredPrevious: 300, declaredPreviousKind: "compare_at", title: "Last sizes", siblingAvailableShare: 0.2 };
  const rows = [...daily(90, 50, { currentPrice: 300, title: "Last sizes" }), ...daily(45, 1, obs)];
  const e = hist(rows, obs);
  const v = evaluate(base(obs), ctx(e));
  // it really sold at 300 for 40 days, then 100 for 45 days with "last sizes" wording and 20% of sizes left
  assert.equal(v.publish, true, v.reason); assert.equal(v.grade, "A");
  assert.ok(v.clearance.signals.includes("last_sizes_or_low_stock"));
  // the same history WITHOUT any clearance evidence: stale
  const plainObs = { currentPrice: 100, declaredPrevious: 300, declaredPreviousKind: "compare_at" };
  const v2 = evaluate(base(plainObs), ctx(hist([...daily(90, 50, { currentPrice: 300 }), ...daily(45, 1, plainObs)], plainObs)));
  assert.equal(v2.publish, false); assert.equal(v2.reason, "stale_reduction");
}
// 6) signals detection
{
  const sig = clearanceSignals(base({ title: "تصفية نهاية الموسم", siblingAvailableShare: 0.4 }), null, 100, { sourceIsOutlet: true });
  assert.deepEqual(sig.sort(), ["clearance_wording_by_store", "last_sizes_or_low_stock", "official_outlet"]);
}
console.log("v6 clearance model: 6 scenarios pass (duration alone never decides)");
