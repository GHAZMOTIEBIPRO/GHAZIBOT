#!/usr/bin/env node
// GHAZI DEALS INTELLIGENCE — Saudi Deals Radar engine V5.
// One run: select sources adaptively -> detect platform -> extract with the best lawful adapter ->
// record price memory -> Price Truth gate (A/B evidence, >=50% exact) -> dedupe -> atomic publish + ops status.
import fs from "node:fs/promises";
import { PoliteClient, BLOCKING_KINDS } from "./v5/http.mjs";
import { detectPlatform, shopifyCurrency, adapterFor } from "./v5/platform.mjs";
import { runShopify } from "./v5/adapters/shopify.mjs";
import { runWoo } from "./v5/adapters/woocommerce.mjs";
import { runJsonLd } from "./v5/adapters/jsonld.mjs";
import { identityKey, matchKey } from "./v5/normalize.mjs";
import { recordObservation, prune } from "./v5/price-memory.mjs";
import { evaluate, REJECTION_LABELS_AR } from "./v5/price-truth.mjs";
import { loadRegistry, originFor, channelFor, shippingEvidenceFor, selectSources, updateSourceState, isScannable } from "./v5/registry.mjs";
import { classifyProductCategory, seasonalInfo, isSaudiNationalDayWindow, dealScore } from "./core.mjs";

const env = (k, d) => (process.env[k] !== undefined && process.env[k] !== "" ? Number(process.env[k]) : d);
const CFG = {
  maxSources: env("RADAR_MAX_SOURCES", 36),
  concurrency: env("RADAR_CONCURRENCY", 4),
  timeBudgetMs: env("RADAR_TIME_BUDGET_MS", 32 * 60_000),
  fetchTimeoutMs: env("RADAR_FETCH_TIMEOUT_MS", 10_000),
  hostIntervalMs: env("RADAR_HOST_INTERVAL_MS", 600),
  productPages: env("RADAR_PRODUCT_PAGES_PER_SOURCE", 30),
  dealTtlHours: env("RADAR_DEAL_TTL_HOURS", 12),
  minDiscount: 50, // fixed by policy; not configurable to inflate counts
};
const DATA = "data/v5";
const readJson = async (p, d) => { try { return JSON.parse(await fs.readFile(p, "utf8")); } catch { return d; } };
let tmpSeq = 0;
async function writeAtomic(path, obj) { const tmp = `${path}.tmp-${process.pid}-${++tmpSeq}`; await fs.writeFile(tmp, JSON.stringify(obj), "utf8"); await fs.rename(tmp, path); }
let checkpointChain = Promise.resolve();
const checkpoint = (state, memory) => (checkpointChain = checkpointChain.then(async () => {
  await writeAtomic(`${DATA}/source-state.json`, state); await writeAtomic(`${DATA}/price-memory.json`, memory);
}).catch(e => console.error("CHECKPOINT_WRITE_FAILED", String(e)))); // a failed checkpoint never aborts the run
const log = o => console.log(JSON.stringify(o));

function nextScheduledScan(now) { // cron "10 */4 * * *" (UTC) == 6 cycles/day
  const d = new Date(now); d.setUTCSeconds(0, 0);
  for (let i = 0; i < 6 * 60; i += 1) {
    const c = new Date(d.getTime() + i * 60_000);
    if (c.getTime() > now && c.getUTCMinutes() === 10 && c.getUTCHours() % 4 === 0) return c.toISOString();
  }
  return null;
}

const EVIDENCE_AR = { A: "خصم مؤكد تاريخيًا من مراقبتنا للسعر", B: "السعر السابق معلن من المتجر — غير مثبت بتاريخ مستقل بعد" };

async function main() {
  const started = Date.now();
  await fs.mkdir(DATA, { recursive: true });
  const sources = await loadRegistry();
  const state = await readJson(`${DATA}/source-state.json`, {});
  const memory = await readJson(`${DATA}/price-memory.json`, {});
  const previous = await readJson("public/data/deals.json", { deals: [] });
  const opsPrev = await readJson("public/data/ops-status.json", { runs: [] });
  const client = new PoliteClient({ timeoutMs: CFG.fetchTimeoutMs, minHostIntervalMs: CFG.hostIntervalMs });
  const selected = selectSources(sources, state, { now: started, max: CFG.maxSources });
  const nationalDayActive = isSaudiNationalDayWindow(new Date(started));
  let fx = null, fxPromise = null;
  const ensureFx = () => (fxPromise ||= client.getJson("https://api.frankfurter.app/latest?base=USD").then(r => {
    if (r.kind === "ok" && r.json?.rates) fx = { source: "ECB via frankfurter.app", date: r.json.date, rates: Object.fromEntries(Object.entries(r.json.rates).map(([k, v]) => [k, 3.75 / v])) };
    return fx;
  }));
  const seenThisRun = new Set(); // one observation per unit per run (no inflated confirmation counts)

  const qualified = [];
  const rejections = {};
  const perSource = [];
  const totals = { observations: 0, verifiedChecks: 0, shippingChecked: 0, shippingVerified: 0, durations: [] };
  let cursor = 0;

  async function scanSource(source) {
    const t0 = Date.now();
    const origin = originFor(source);
    const channel = channelFor(source);
    const shippingEvidence = shippingEvidenceFor(source);
    const out = { key: source.key, nameAr: source.nameAr, origin, channel, platform: null, adapter: null, primaryKind: null, observations: 0, verified: 0, deals: 0, rejected: {}, connected: false, failed: false, blocked: false, requests: 0, statePatch: {} };
    const reqBefore = client.stats.requests;
    try {
      if (!origin) { out.primaryKind = "bad_url"; out.failed = true; return out; }
      const home = await client.get(`${origin}/`);
      out.primaryKind = home.kind === "host_backed_off" ? home.reason || home.kind : home.kind; // e.g. robots.txt answered 403/429
      if (home.kind !== "ok") {
        out.failed = true; out.blocked = BLOCKING_KINDS.has(out.primaryKind) || out.primaryKind === "robots_disallowed";
        return out;
      }
      out.connected = true;
      const platform = detectPlatform(home.body);
      out.platform = platform; out.adapter = adapterFor(platform);
      const observedAt = new Date().toISOString();
      let res;
      if (platform === "shopify") {
        const currency = shopifyCurrency(home.body);
        res = await runShopify({ client, source, origin, currency, observedAt, homeHtml: home.body, log });
        if (!res.observations.length) { out.adapter = "jsonld_sitemap"; res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages, log }); }
      } else if (platform === "woocommerce") {
        res = await runWoo({ client, source, origin, observedAt, log });
        if (!res.observations.length) { out.adapter = "jsonld_sitemap"; res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages, log }); }
      } else {
        res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages, log });
      }
      out.statePatch = res.statePatch || {};
      for (const [k, v] of Object.entries(res.rejected || {})) out.rejected[k] = (out.rejected[k] || 0) + v;
      const blockedTrace = (res.trace || []).find(t => BLOCKING_KINDS.has(t.kind));
      if (blockedTrace && !res.observations.length) { out.primaryKind = blockedTrace.kind; out.blocked = true; out.failed = true; }
      const now = Date.now();
      for (const obs of res.observations) {
        const key = identityKey(obs);
        if (seenThisRun.has(key)) continue;
        seenThisRun.add(key);
        out.observations++;
        const entry = recordObservation(memory, key, obs, now);
        if (obs.currency && obs.currency !== "SAR" && obs.currency !== "USD") await ensureFx();
        const verdict = evaluate(obs, { entry, now, channel, shippingEvidence, fx });
        if (!["no_title", "no_product_url", "no_price", "unknown_currency", "out_of_stock", "availability_unknown"].includes(verdict.reason)) out.verified++;
        if (verdict.rawPercent >= 50) { totals.shippingChecked++; if (!/shipping|availability_unverified/.test(verdict.reason)) totals.shippingVerified++; }
        if (!verdict.publish) { out.rejected[verdict.reason] = (out.rejected[verdict.reason] || 0) + 1; continue; }
        const season = seasonalInfo(obs.title, obs.productUrl, source.nameAr, obs.discoveredVia === "sale_page" ? (out.statePatch.dealPages || []).join(" ") : "");
        const deal = {
          id: key, matchKey: matchKey(obs), sourceKey: source.key, store: source.nameAr, marketChannel: channel,
          category: classifyProductCategory({ title: obs.title, category: obs.category, brand: obs.brand }),
          seasonal: season.active, seasonalCampaign: season.key, seasonalLabel: season.label,
          title: obs.title, brand: obs.brand, size: obs.size, condition: obs.condition,
          productUrl: obs.productUrl, imageUrl: obs.imageUrl,
          currentPrice: obs.currentPrice, previousPrice: verdict.reference, currency: obs.currency, sar: verdict.sar,
          discountPercent: verdict.discountPercent, savings: verdict.savings,
          evidenceGrade: verdict.grade, evidenceType: verdict.grade === "A" ? "historical_observed" : `store_${obs.declaredPreviousKind}`, evidenceLabelAr: EVIDENCE_AR[verdict.grade], evidenceNote: verdict.note,
          availability: obs.availability, shipping: shippingEvidence, landedCost: verdict.landedCost,
          platform: out.platform, adapter: obs.adapter, verifiedAt: new Date(now).toISOString(),
          monitoredDays: verdict.memory?.monitoredDays ?? 0, priceChecks: verdict.memory?.checks ?? 1,
          lowestSinceMonitoring: verdict.lowestSinceMonitoring, lowest30d: verdict.memory?.d30?.min != null && obs.currentPrice <= verdict.memory.d30.min,
          priceStats: { d7: verdict.memory?.d7, d30: verdict.memory?.d30, d90: verdict.memory?.d90 },
        };
        deal.score = Math.min(100, dealScore({ availability: "in_stock", shipping: "confirmed", discountPercent: deal.discountPercent, evidenceType: verdict.grade === "A" ? "historical_30d_median" : "store_previous_price", lowest30: deal.lowest30d, lowest90: deal.lowestSinceMonitoring, outlet: /outlet|clearance|تصفية|أوتلت/i.test(`${source.nameAr} ${source.key}`), sourceReliability: 1, ageMinutes: 0 }) + (season.active && nationalDayActive ? 6 : 0));
        qualified.push(deal);
        out.deals++;
      }
      if (out.connected && !out.observations && !out.blocked) out.primaryKind = out.primaryKind === "ok" ? "no_products_extracted" : out.primaryKind;
    } catch (e) {
      out.failed = true; out.primaryKind = "engine_error"; out.error = String(e?.stack || e).slice(0, 400);
    } finally {
      out.requests = client.stats.requests - reqBefore;
      out.durationMs = Date.now() - t0;
      totals.durations.push(out.durationMs);
      totals.observations += out.observations;
      for (const [k, v] of Object.entries(out.rejected)) rejections[k] = (rejections[k] || 0) + v;
      state[source.key] = updateSourceState(state[source.key], out, Date.now());
      log({ source: source.key, platform: out.platform, adapter: out.adapter, kind: out.primaryKind, obs: out.observations, deals: out.deals, ms: out.durationMs });
    }
    return out;
  }

  async function worker() {
    while (cursor < selected.length) {
      if (Date.now() - started > CFG.timeBudgetMs) return;
      const s = selected[cursor++];
      perSource.push(await scanSource(s));
      if (perSource.length % 6 === 0) await checkpoint(state, memory);
    }
  }
  await Promise.all(Array.from({ length: Math.max(1, CFG.concurrency) }, worker));

  // ---- merge with still-fresh previous deals, dedupe, publish ----
  const now = Date.now();
  const scannedKeys = new Set(perSource.filter(s => s.connected).map(s => s.key));
  let expiredRemoved = 0, legacyRemoved = 0;
  const freshIds = new Set(qualified.map(d => d.id));
  const retained = (previous.deals || []).filter(d => {
    if (!d.evidenceGrade) { legacyRemoved++; return false; }           // pre-V5 deals have no evidence grade
    if (scannedKeys.has(d.sourceKey)) { if (!freshIds.has(d.id)) expiredRemoved++; return false; } // re-checked: fresh verdict wins; gone/failed = expired
    if (now - new Date(d.verifiedAt).getTime() > CFG.dealTtlHours * 3_600_000) { expiredRemoved++; return false; }
    return true;
  });
  const byId = new Map();
  for (const d of [...retained, ...qualified]) { const o = byId.get(d.id); if (!o || o.verifiedAt <= d.verifiedAt) byId.set(d.id, d); }
  const byMatch = new Map(); const singles = [];
  for (const d of byId.values()) {
    if (!d.matchKey) { singles.push(d); continue; }
    (byMatch.get(d.matchKey) || byMatch.set(d.matchKey, []).get(d.matchKey)).push(d);
  }
  let duplicatesRemoved = (retained.length + qualified.length) - byId.size;
  const grouped = [];
  for (const list of byMatch.values()) {
    list.sort((a, b) => (a.sar?.current ?? a.currentPrice) - (b.sar?.current ?? b.currentPrice));
    const best = { ...list[0], alternatives: list.slice(1).map(x => ({ store: x.store, sarPrice: x.sar?.current, productUrl: x.productUrl, verifiedAt: x.verifiedAt })) };
    duplicatesRemoved += list.length - 1;
    grouped.push(best);
  }
  const published = [...singles, ...grouped].sort((a, b) => (b.score || 0) - (a.score || 0) || b.discountPercent - a.discountPercent);
  const generatedAt = new Date(now).toISOString();
  const counts = { total: published.length, saudi: published.filter(d => d.marketChannel === "saudi").length, global: published.filter(d => d.marketChannel === "global").length, seasonal: published.filter(d => d.seasonal).length, gradeA: published.filter(d => d.evidenceGrade === "A").length, gradeB: published.filter(d => d.evidenceGrade === "B").length, newOrReverified: qualified.length, retained: retained.length };

  await checkpointChain;
  prune(memory, now);
  await writeAtomic(`${DATA}/price-memory.json`, memory);
  await writeAtomic(`${DATA}/source-state.json`, state);
  await writeAtomic("public/data/deals.json", { engine: "v5", generatedAt, policy: { minDiscountPercent: 50, roundingToPass: false, publishedGrades: ["A", "B"] }, nationalDayActive, dealTtlHours: CFG.dealTtlHours, counts, deals: published });

  // ---- ops status (every number below comes from this run's execution) ----
  const scannable = sources.filter(isScannable);
  const st = Object.values(state);
  const recent = (t, days) => t && now - t < days * 86_400_000;
  const rejectedTotal = Object.values(rejections).reduce((a, b) => a + b, 0);
  const reqs = client.stats.requests;
  const errors = reqs - client.stats.ok;
  const metrics = {
    SYSTEM_STATUS: perSource.some(s => s.observations > 0) ? "OPERATIONAL" : "DEGRADED",
    LAST_SUCCESSFUL_SCAN: perSource.length ? generatedAt : opsPrev.metrics?.LAST_SUCCESSFUL_SCAN || null,
    NEXT_SCHEDULED_SCAN: nextScheduledScan(now),
    SOURCES_DISCOVERED: sources.length,
    SOURCES_SCANNABLE: scannable.length,
    SOURCES_SCANNED_THIS_RUN: perSource.length,
    SOURCES_CONNECTED: st.filter(s => recent(s.lastConnectedAt, 7)).length,
    SOURCES_WORKING: st.filter(s => recent(s.lastWorkingAt, 7)).length,
    SOURCES_PRODUCING_DEALS: st.filter(s => recent(s.lastProducingAt, 7)).length,
    SOURCES_BLOCKED: st.filter(s => s.status === "blocked").length,
    SOURCES_FAILED: st.filter(s => s.status === "failed").length,
    SOURCES_COOLING_DOWN: st.filter(s => s.cooldownUntil > now).length,
    PRODUCTS_DISCOVERED: totals.observations,
    PRODUCTS_EXTRACTED: totals.observations,
    PRODUCTS_VERIFIED: perSource.reduce((a, s) => a + s.verified, 0),
    PRODUCTS_REJECTED: rejectedTotal,
    LIVE_VERIFIED_DEALS: published.length,
    NEW_OR_REVERIFIED_DEALS: qualified.length,
    DUPLICATES_REMOVED: duplicatesRemoved,
    EXPIRED_DEALS_REMOVED: expiredRemoved,
    LEGACY_UNGRADED_DEALS_REMOVED: legacyRemoved,
    PRICE_HISTORY_UNITS: Object.keys(memory).length,
    PRICE_HISTORY_POINTS: Object.values(memory).reduce((a, e) => a + (e.checks || 0), 0),
    SHIPPING_VERIFICATION_RATE: totals.shippingChecked ? Math.round((totals.shippingVerified / totals.shippingChecked) * 1000) / 10 : null,
    AVERAGE_SCAN_DURATION_MS: totals.durations.length ? Math.round(totals.durations.reduce((a, b) => a + b, 0) / totals.durations.length) : null,
    RUN_DURATION_MS: now - started,
    HTTP_REQUESTS: reqs,
    ERROR_RATE: reqs ? Math.round((errors / reqs) * 1000) / 10 : null,
    ROBOTS_DISALLOWED: client.stats.robotsDisallowed,
  };
  const rejectionReasons = Object.entries(rejections).filter(([, c]) => c > 0).sort((a, b) => b[1] - a[1]).map(([reason, count]) => ({ reason, labelAr: REJECTION_LABELS_AR[reason] || reason, count }));
  const sourcesOut = sources.filter(isScannable).map(s => ({ key: s.key, nameAr: s.nameAr, channel: channelFor(s), ...(state[s.key] || { status: "discovered" }) })).map(({ sitemapCursor, dealPages, ...rest }) => rest);
  const runs = [...(opsPrev.runs || []), { at: generatedAt, scanned: perSource.length, working: perSource.filter(s => s.observations > 0).length, observations: totals.observations, deals: published.length, newDeals: qualified.length, ms: now - started }].slice(-60);
  await writeAtomic("public/data/ops-status.json", { generatedAt, timezone: "Asia/Riyadh", metrics, httpKinds: client.stats.byKind, rejectionReasons, thisRun: perSource.map(({ statePatch, ...s }) => s), runs });
  await writeAtomic("public/data/source-health.json", { generatedAt, engine: "v5", universe: { total: sources.length, direct: scannable.length, selected: selected.length }, sources: sourcesOut });
  console.log("RADAR_V5_SUMMARY", JSON.stringify({ ...metrics, rejectionTop: rejectionReasons.slice(0, 6) }));
}

export const done = main().catch(e => { console.error("RADAR_V5_FATAL", e?.stack || e); process.exitCode = 1; throw e; });
