// Publication gate: refuse to publish data that breaks the policy, whatever produced it.
// Usage: node scripts/validate-output.mjs public/data
import fs from "node:fs";
const dir = process.argv[2] || "public/data";
const d = JSON.parse(fs.readFileSync(`${dir}/deals.json`, "utf8"));
const errs = [];
if (d.engine !== "v6") errs.push(`engine is ${d.engine}, expected v6`);
const nowMs = Date.now();
if (!Array.isArray(d.deals)) errs.push("deals is not an array");
for (const x of d.deals || []) {
  const raw = ((x.previousPrice - x.currentPrice) / x.previousPrice) * 100;
  const vt = Date.parse(x.verifiedAt);
  if (!Number.isFinite(vt) || vt > nowMs + 5 * 60_000 || nowMs - vt > (d.dealTtlHours || 12) * 3_600_000 + 3_600_000) errs.push(`stale or invalid verifiedAt: ${x.id}`);
  for (const k of ["currentPrice", "previousPrice", "discountPercent", "savings"]) if (typeof x[k] !== "number" || !Number.isFinite(x[k])) errs.push(`non-numeric ${k}: ${x.id}`);
  if (typeof x.priceChecks !== "number" || typeof x.monitoredDays !== "number") errs.push(`non-numeric memory fields: ${x.id}`);
  if (!/^[A-Z]{3}$/.test(x.currency || "")) errs.push(`bad currency: ${x.id}`);
  if (!(raw >= 50)) errs.push(`below 50% (${raw}): ${x.id}`);
  if (!(x.discountPercent <= raw + 1e-9)) errs.push(`display above exact: ${x.id}`);
  if (!["A", "B"].includes(x.evidenceGrade)) errs.push(`grade ${x.evidenceGrade}: ${x.id}`);
  if (!/^VERIFIED_/.test(x.storeVerification || "")) errs.push(`unverified store: ${x.id}`);
  if (x.availability !== "in_stock") errs.push(`not in stock: ${x.id}`);
  for (const k of ["productUrl", "imageUrl"]) if (!/^https?:\/\//.test(x[k] || "")) errs.push(`bad ${k}: ${x.id}`);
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
console.log("OUTPUT_OK", (d.deals || []).length, "deals");
