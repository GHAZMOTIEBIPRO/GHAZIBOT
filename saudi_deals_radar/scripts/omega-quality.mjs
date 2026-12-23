import fs from "node:fs";
import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";

const ref = "origin/deals-radar-data";

function audit(rows, now = Date.now()) {
  const stores = {};
  const categories = {};
  const seen = new Set();

  const stats = {
    total: rows.length,
    duplicates: 0,
    invalidPrices: 0,
    invalidDiscounts: 0,
    invalidEvidence: 0,
    unclassified: 0,
    stale: 0,
    unknownDate: 0,
    invalidLinks: 0,
    missingImages: 0,
    unknownStock: 0,
    gradeA: 0,
    gradeB: 0
  };

  for (const d of rows) {
    const store = String(d.store || "UNKNOWN");
    const category = String(d.category || "منوع");

    stores[store] = (stores[store] || 0) + 1;
    categories[category] =
      (categories[category] || 0) + 1;

    if (d.evidenceGrade === "A") stats.gradeA++;
    else if (d.evidenceGrade === "B") stats.gradeB++;
    else stats.invalidEvidence++;

    if (!d.category || category === "منوع") {
      stats.unclassified++;
    }

    const current = Number(d.currentPrice);
    const previous = Number(d.previousPrice);

    if (
      !Number.isFinite(current) ||
      !Number.isFinite(previous) ||
      current <= 0 ||
      previous <= current
    ) {
      stats.invalidPrices++;
    } else {
      const actual = (previous-current)/previous*100;
      const shown = Number(d.discountPercent);

      if (
        !Number.isFinite(shown) ||
        shown < 10 ||
        shown > 97 ||
        Math.abs(actual-shown) > 0.2
      ) stats.invalidDiscounts++;
    }

    if (d.availability !== "in_stock") {
      stats.unknownStock++;
    }

    if (!d.imageUrl) stats.missingImages++;

    try {
      const url = new URL(d.productUrl);
      if (!["https:","http:"].includes(url.protocol)) {
        stats.invalidLinks++;
      }
    } catch {
      stats.invalidLinks++;
    }

    const checked = Date.parse(d.verifiedAt || "");

    if (!Number.isFinite(checked) || checked > now) {
      stats.unknownDate++;
    } else if (now-checked > 48*3600000) {
      stats.stale++;
    }

    if (d.productUrl) {
      const key = JSON.stringify([
        d.sourceKey,
        d.store,
        d.productUrl,
        d.variantId,
        d.sku,
        d.size,
        d.seller,
        d.condition,
        d.currency,
        d.currentPrice
      ]);

      if (seen.has(key)) stats.duplicates++;
      seen.add(key);
    }
  }

  const rank = obj => Object.entries(obj)
    .sort((a,b)=>b[1]-a[1]);

  const pct = n => rows.length
    ? Number((n/rows.length*100).toFixed(2))
    : null;

  return {
    ...stats,
    storeCount: Object.keys(stores).length,
    categoryCount: Object.keys(categories).length,
    unclassifiedRate: pct(stats.unclassified),
    staleRate: pct(stats.stale),
    gradeARate: pct(stats.gradeA),
    duplicateRate: pct(stats.duplicates),
    topStores: rank(stores).slice(0,30),
    categories: rank(categories)
  };
}

if (process.argv.includes("--test")) {
  const now = Date.now();

  const row = {
    store:"Test",
    category:"ملابس",
    productUrl:"https://example.com/product",
    imageUrl:"https://example.com/image.jpg",
    currentPrice:50,
    previousPrice:100,
    discountPercent:50,
    evidenceGrade:"A",
    availability:"in_stock",
    verifiedAt:new Date(now).toISOString(),
    currency:"SAR"
  };

  const result = audit([
    row,
    {...row},
    {...row,variantId:"2"},
    {...row,productUrl:"invalid",currentPrice:-1}
  ],now);

  assert.equal(result.total,4);
  assert.equal(result.duplicates,1);
  assert.equal(result.invalidPrices,1);
  assert.equal(result.invalidLinks,1);
  assert.equal(audit([]).unclassifiedRate,null);

  console.log("OMEGA QUALITY TESTS PASS");
  process.exit(0);
}

const files = execFileSync(
  "git",["ls-tree","-r","--name-only",ref],
  {encoding:"utf8",maxBuffer:32*1024*1024}
).split("\n");

function readData(name) {
  const matches = files.filter(
    f=>f===name || f.endsWith("/"+name)
  );

  if (!matches.length) {
    return {file:null,data:null};
  }

  const preferred = matches.find(
    f=>f==="data/"+name
  );

  if (!preferred && matches.length>1) {
    throw new Error(
      "Ambiguous data path: "+matches.join(", ")
    );
  }

  const file = preferred || matches[0];

  const raw = execFileSync(
    "git",["show",ref+":"+file],
    {encoding:"utf8",maxBuffer:128*1024*1024}
  );

  return {file,data:JSON.parse(raw)};
}

const deals = readData("deals.json");
const offers = readData("offers.json");
const ops = readData("ops-status.json");
const coupons = readData("coupons.json");

if (!Array.isArray(deals.data?.deals)) {
  throw new Error("Production deals unavailable");
}

const dealRows = deals.data.deals;
const offerRows = offers.data?.offers || [];

const report = {
  generatedAt:new Date().toISOString(),
  source:ref,
  sourceCommit:execFileSync(
    "git",["rev-parse",ref],
    {encoding:"utf8"}
  ).trim(),
  productionGeneratedAt:deals.data.generatedAt,
  deals:audit(dealRows),
  offers:offers.data ? audit(offerRows) : null,
  combined:audit([...dealRows,...offerRows]),
  couponCount:Array.isArray(coupons.data?.coupons)
    ? coupons.data.coupons.length : null,
  operationalMetrics:ops.data?.metrics || null,
  warnings:[]
};

const q = report.combined;

if (!q.total)
  report.warnings.push("NO_OFFERS");

if (q.unclassifiedRate>5)
  report.warnings.push("CATEGORY_COVERAGE_LOW");

if (q.duplicateRate>1)
  report.warnings.push("DUPLICATE_RATE_HIGH");

if (q.staleRate>5)
  report.warnings.push("STALE_OFFERS");

if (q.invalidPrices || q.invalidDiscounts)
  report.warnings.push("PRICE_QUALITY_FAILURE");

if (q.invalidEvidence)
  report.warnings.push("EVIDENCE_FAILURE");

if (q.invalidLinks)
  report.warnings.push("INVALID_LINKS");

if (q.unknownStock)
  report.warnings.push("STOCK_UNVERIFIED");

if (q.unknownDate)
  report.warnings.push("VERIFICATION_DATE_INVALID");

if (Number(report.operationalMetrics?.ERROR_RATE)>10)
  report.warnings.push("HTTP_ERROR_RATE_HIGH");

if (!offers.data)
  report.warnings.push("OFFERS_DATA_MISSING");

if (!coupons.data)
  report.warnings.push("COUPON_DATA_MISSING");

if (!ops.data)
  report.warnings.push("OPS_DATA_MISSING");

fs.writeFileSync(
  process.env.HOME+"/radar-quality-report.json",
  JSON.stringify(report,null,2)
);

console.log(JSON.stringify(report,null,2));
console.log("OMEGA PRODUCTION AUDIT COMPLETE");
