// Publication gate: refuse to publish data that breaks the policy, whatever produced it.
// Usage: node scripts/validate-output.mjs public/data
// deals.json  = the main section: exact discount >= 50%.
// offers.json = separate sections below 50% (10% <= exact < 50%); same evidence, store, stock rules.
import fs from "node:fs";
const dir = process.argv[2] || "public/data";
const errs = [];
const nowMs = Date.now();

function checkItem(x, { minRaw, maxRawExclusive, ttlHours, label }) {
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
  const o = JSON.parse(fs.readFileSync(`${dir}/offers.json`, "utf8"));
  if (o.engine !== "v6") errs.push(`offers engine is ${o.engine}, expected v6`);
  if (!Array.isArray(o.offers)) errs.push("offers is not an array");
  const ids = new Set((d.deals || []).map(x => x.id));
  for (const x of o.offers || []) {
    checkItem(x, { minRaw: o.policy?.minDiscountPercent ?? 10, maxRawExclusive: 50, ttlHours: o.dealTtlHours || 12, label: "offers" });
    if ((o.policy?.minDiscountPercent ?? 10) < 10) errs.push("offers policy below 10%");
    if (ids.has(x.id)) errs.push(`offers: unit also published as a 50%+ deal: ${x.id}`);
  }
  offersCount = (o.offers || []).length;
}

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
console.log("OUTPUT_OK", (d.deals || []).length, "deals", offersCount, "offers");
