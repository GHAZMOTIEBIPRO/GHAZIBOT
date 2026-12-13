import { CATALOG_MAX_BYTES } from "./v6/catalog.mjs";
import { OFFERS_MAX_BYTES, OFFERS_MAX_PER_TIER } from "./v6/offer-budget.mjs";
import { verifyCatalogShards } from "./v6/catalog-shards.mjs";
import { validExternalCoupon } from "./v5/tawfeer.mjs";
import { isTestProduct } from "./v6/product-hygiene.mjs";
// Publication gate: refuse to publish data that breaks the policy, whatever produced it.
// Usage: node scripts/validate-output.mjs public/data
// deals.json  = the main section: exact discount >= 50%.
// offers.json = separate sections below 50% (10% <= exact < 50%); same evidence, store, stock rules.
import fs from "node:fs";
const dir = process.argv[2] || "public/data";
const errs = [];
const nowMs = Date.now();

function checkItem(x, { minRaw, maxRawExclusive, ttlHours, label }) {
  if (isTestProduct(x.title)) errs.push(`${label}: test/placeholder product must never be published: ${x.id} "${String(x.title).slice(0, 40)}"`);
  const raw = ((x.previousPrice - x.currentPrice) / x.previousPrice) * 100;
  const vt = Date.parse(x.verifiedAt);
  if (!Number.isFinite(vt) || vt > nowMs + 5 * 60_000 || nowMs - vt > ttlHours * 3_600_000 + 3_600_000) errs.push(`${label}: stale or invalid verifiedAt: ${x.id}`);
  for (const k of ["currentPrice", "previousPrice", "discountPercent", "savings"]) if (typeof x[k] !== "number" || !Number.isFinite(x[k])) errs.push(`${label}: non-numeric ${k}: ${x.id}`);
  if (typeof x.priceChecks !== "number" || typeof x.monitoredDays !== "number") errs.push(`${label}: non-numeric memory fields: ${x.id}`);
  if (!/^[A-Z]{3}$/.test(x.currency || "")) errs.push(`${label}: bad currency: ${x.id}`);
  if (!(raw >= minRaw)) errs.push(`${label}: below ${minRaw}% (${raw}): ${x.id}`);
  if (maxRawExclusive != null && !(raw < maxRawExclusive)) errs.push(`${label}: ${raw}% belongs to the >= ${maxRawExclusive}% section: ${x.id}`);
  if (!(x.discountPercent <= raw + 1e-9)) errs.push(`${label}: display above exact: ${x.id}`);
  if (!["A", "B"].includes(x.evidenceGrade)) errs.push(`${label}: grade ${x.evidenceGrade}: ${x.id}`);
  if (!/^VERIFIED_/.test(x.storeVerification || "")) errs.push(`${label}: unverified store: ${x.id}`);
  if (x.availability !== "in_stock") errs.push(`${label}: not in stock: ${x.id}`);
  for (const k of ["productUrl", "imageUrl"]) if (!/^https?:\/\//.test(x[k] || "")) errs.push(`${label}: bad ${k}: ${x.id}`);
}

const d = JSON.parse(fs.readFileSync(`${dir}/deals.json`, "utf8"));
if (d.engine !== "v6") errs.push(`engine is ${d.engine}, expected v6`);
if (!Array.isArray(d.deals)) errs.push("deals is not an array");
for (const x of d.deals || []) checkItem(x, { minRaw: 50, maxRawExclusive: null, ttlHours: d.dealTtlHours || 12, label: "deals" });

let offersCount = 0;
if (fs.existsSync(`${dir}/offers.json`)) {
  if (fs.statSync(`${dir}/offers.json`).size > OFFERS_MAX_BYTES) errs.push("offers: exceeds compatibility byte limit");
  const o = JSON.parse(fs.readFileSync(`${dir}/offers.json`, "utf8"));
  if (o.engine !== "v6") errs.push(`offers engine is ${o.engine}, expected v6`);
  if (!Array.isArray(o.offers)) errs.push("offers is not an array");
  const ids = new Set((d.deals || []).map(x => x.id));
  const offerIds = new Set(), tierCounts = {"30-49":0,"10-29":0};
  for (const x of o.offers || []) {
    checkItem(x, { minRaw: o.policy?.minDiscountPercent ?? 10, maxRawExclusive: 50, ttlHours: o.dealTtlHours || 12, label: "offers" });
    if ((o.policy?.minDiscountPercent ?? 10) < 10) errs.push("offers policy below 10%");
    if (ids.has(x.id)) errs.push(`offers: unit also published as a 50%+ deal: ${x.id}`);
    if (!x.id || offerIds.has(x.id)) errs.push(`offers: missing or duplicate id: ${x.id}`);
    offerIds.add(x.id);
    const tier = x.discountPercent >= 30 ? "30-49" : "10-29";
    if (x.tier !== undefined && x.tier !== tier) errs.push(`offers: inconsistent tier: ${x.id}`);
    tierCounts[tier]++;
  }
  if (Object.values(tierCounts).some(n => n > OFFERS_MAX_PER_TIER)) errs.push("offers: exceeds tier count limit");
  offersCount = (o.offers || []).length;
}

// coupons.json: only codes announced by a verified store on its own page; never "verified to work"
let couponCount = 0;
if (fs.existsSync(`${dir}/coupons.json`)) {
  const c = JSON.parse(fs.readFileSync(`${dir}/coupons.json`, "utf8"));
  if (!Array.isArray(c.coupons)) errs.push("coupons is not an array");
  for (const x of c.coupons || []) {
    if (!/^[A-Za-z0-9][A-Za-z0-9_-]{2,19}$/.test(x.code || "")) errs.push(`coupons: bad code ${x.id}`);
    if (x.status==="official_announcement") { if (!/^VERIFIED_/.test(x.storeVerification || "")) errs.push(`coupons: unverified store ${x.id}`); }
    else if (!validExternalCoupon(x,nowMs)) errs.push(`coupons: unsupported or invalid external evidence ${x.id}`);
    if (!/^https?:\/\//.test(x.sourceUrl || "")) errs.push(`coupons: bad sourceUrl ${x.id}`);
    const t = Date.parse(x.lastVerified);
    if (!Number.isFinite(t) || t > nowMs + 5 * 60_000 || nowMs - t > 49 * 3_600_000) errs.push(`coupons: stale ${x.id}`);
    if (x.discountType === "percent" && !(x.discountValue > 0 && x.discountValue <= 90)) errs.push(`coupons: implausible value ${x.id}`);
  }
  couponCount = (c.coupons || []).length;
}
// catalog.json: comparison base (regular + discounted prices), compact rows matching the declared fields
let catalogCount = 0;
if (fs.existsSync(`${dir}/catalog.json`)) {
  if (fs.statSync(`${dir}/catalog.json`).size > CATALOG_MAX_BYTES) errs.push("catalog: exceeds compatibility byte limit");
  const k = JSON.parse(fs.readFileSync(`${dir}/catalog.json`, "utf8"));
  const F = k.fields || [];
  const iPrice = F.indexOf("price"), iUrl = F.indexOf("url"), iCur = F.indexOf("currency");
  if (!Array.isArray(k.items) || iPrice < 0 || iUrl < 0) errs.push("catalog: bad shape");
  const seenCatalogIds = new Set();
  for (const r of (Array.isArray(k.items) ? k.items : [])) {
    if (!Array.isArray(r) || r.length !== F.length) { errs.push("catalog: row/field mismatch"); break; }
    if (typeof r[0] !== "string" || !r[0] || seenCatalogIds.has(r[0])) { errs.push(`catalog: missing or duplicate id ${r[0]}`); break; }
    seenCatalogIds.add(r[0]);
    if (!(typeof r[iPrice] === "number" && Number.isFinite(r[iPrice]) && r[iPrice] > 0) || !/^https?:\/\//.test(r[iUrl] || "") || !/^[A-Z]{3}$/.test(r[iCur] || "")) { errs.push(`catalog: bad row ${r[0]}`); break; }
  }
  catalogCount = (k.items || []).length;
  const manifestPath = `${dir}/catalog-manifest.json`;
  if (fs.existsSync(manifestPath) || process.argv.includes("--require-catalog-shards")) {
    try {
      const manifest = JSON.parse(fs.readFileSync(manifestPath,"utf8"));
      verifyCatalogShards(k,manifest,name=>fs.readFileSync(`${dir}/${name}`,"utf8"));
      const listed=new Set(manifest.shards.map(s=>s.file));
      if(fs.readdirSync(dir).some(name=>/^catalog-shard-.*\.json$/.test(name)&&!listed.has(name))) throw Error("unlisted catalog shard");
    } catch(e){errs.push("catalog shards: "+String(e).slice(0,160));}
  }
}

if (process.argv.includes("--require-catalog-shards") && !fs.existsSync(`${dir}/catalog.json`)) errs.push("missing catalog");
const ops = JSON.parse(fs.readFileSync(`${dir}/ops-status.json`, "utf8"));
if (!ops.metrics || typeof ops.metrics !== "object") errs.push("ops-status has no metrics");
for (const [k, v] of Object.entries(ops.metrics || {})) {
  if (typeof v === "string" && !/^(LAST_SUCCESSFUL_SCAN|NEXT_SCHEDULED_SCAN|SYSTEM_STATUS)$/.test(k)) errs.push(`unexpected string metric ${k}`);
}
for (const r of ops.rejectionReasons || []) if (typeof r.count !== "number") errs.push(`non-numeric rejection count ${r.reason}`);
// every published file must parse and have its expected shape
const shapes = { "source-health.json": j => Array.isArray(j.sources), "review-queue.json": j => Array.isArray(j.items), "commerce-map.json": j => Array.isArray(j.stores) && typeof j.totals === "object" };
for (const [f, ok] of Object.entries(shapes)) {
  try { if (!ok(JSON.parse(fs.readFileSync(`${dir}/${f}`, "utf8")))) errs.push(`bad shape: ${f}`); } catch (e) { errs.push(`unreadable ${f}: ${String(e).slice(0, 80)}`); }
}
if (errs.length) { console.error("OUTPUT_INVALID\n" + errs.slice(0, 30).join("\n")); process.exit(1); }
console.log("OUTPUT_OK", (d.deals || []).length, "deals", offersCount, "offers", couponCount, "coupons", catalogCount, "catalog");
