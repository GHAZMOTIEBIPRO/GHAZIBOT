#!/usr/bin/env node
// GHAZI DEALS INTELLIGENCE — Saudi Deals Radar engine V5.
// One run: select sources adaptively -> detect platform -> extract with the best lawful adapter ->
// record price memory -> Price Truth gate (A/B evidence, >=50% exact) -> dedupe -> atomic publish + ops status.
import fs from "node:fs/promises";
import { gzipSync, gunzipSync } from "node:zlib";
import { PoliteClient, BLOCKING_KINDS } from "./v5/http.mjs";
import { detectPlatform, shopifyCurrency, adapterFor } from "./v5/platform.mjs";
import { runShopify } from "./v5/adapters/shopify.mjs";
import { runWoo } from "./v5/adapters/woocommerce.mjs";
import { runJsonLd } from "./v5/adapters/jsonld.mjs";
import { identityKey, matchKey } from "./v5/normalize.mjs";
import { recordObservation, prune } from "./v5/price-memory.mjs";
import { readMemory, writeMemory } from "./v6/memory-shards.mjs";
import { isTestProduct, withSourcePrior } from "./v6/product-hygiene.mjs";
import { unitPrice } from "./v6/unit-price.mjs";
// price per kg / litre / piece (per 100 ml for perfume), consumables only; never set when the size is ambiguous
const withUnitPrice = d => { const u = unitPrice({ title: d.title, size: d.size, price: d.currentPrice, category: d.category }); const { unitPrice: _old, ...rest } = d; return u ? { ...rest, unitPrice: u } : rest; };
import { evaluate, REJECTION_LABELS_AR } from "./v5/price-truth.mjs";
import { loadRegistry, originFor, channelFor, shippingEvidenceFor, selectSources, updateSourceState, isScannable } from "./v5/registry.mjs";
import { classifyProductCategory, seasonalInfo, isSaudiNationalDayWindow, dealScore } from "./core.mjs";
import { storeSignals, decideStatus, shippingEvidenceForStatus, policyLink, identityLevel, identityConflicts } from "./v6/verify-store.mjs";
import { runDiscovery, promotedSources, provisionalSources, commerceMap } from "./v6/discovery.mjs";
import { loadMarketCensus, censusMetrics } from "./v5/market-census.mjs";
import { fetchTawfeer, tawfeerStores, tawfeerCoupons } from "./v5/tawfeer.mjs";
import { activeSeasons, seasonBoost } from "./v6/seasons.mjs";
import { auditSample, recheckDeal, auditVerdict } from "./v6/auditor.mjs";
import { collapseSizes, collapseTranslations } from "./v6/collapse.mjs";
import { extractCoupons, mergeCoupons } from "./v6/coupons.mjs";
import { buildCatalog } from "./v6/catalog.mjs";
import { buildCatalogShards } from "./v6/catalog-shards.mjs";
import { partialOfferKey, retainUnvisitedOffer } from "./v6/partial-offers.mjs";
import { selectTierOffers, OFFERS_MAX_PER_TIER } from "./v6/offer-budget.mjs";

const env = (k, d) => (process.env[k] !== undefined && process.env[k] !== "" ? Number(process.env[k]) : d);
// Separate sections below the main 50% section (owner request 2026-12-03): 30–49% and 10–29%.
const OFFER_MIN_PERCENT = 10;
const CFG = {
  maxSources: env("RADAR_MAX_SOURCES", 36),
  concurrency: env("RADAR_CONCURRENCY", 4),
  timeBudgetMs: env("RADAR_TIME_BUDGET_MS", 32 * 60_000),
  fetchTimeoutMs: env("RADAR_FETCH_TIMEOUT_MS", 10_000),
  hostIntervalMs: env("RADAR_HOST_INTERVAL_MS", 600),
  productPages: env("RADAR_PRODUCT_PAGES_PER_SOURCE", 30),
  dealTtlHours: env("RADAR_DEAL_TTL_HOURS", 12),
  discovery: env("RADAR_DISCOVERY", 1) === 1,
  probeBudget: env("RADAR_PROBE_BUDGET", 40),
  auditMax: env("RADAR_AUDIT_MAX", 6),
  sourceDeadlineMs: env("RADAR_SOURCE_DEADLINE_MS", 120_000),
  minDiscount: 50, // fixed by policy; not configurable to inflate counts
};
const DATA = "data/v5";
const readJson = async (p, d) => { try { return JSON.parse(await fs.readFile(p, "utf8")); } catch { return d; } };
// Engine state fails closed: a missing file means "first run", but a file that exists and does not parse
// stops the run, so a corrupt restore can never be persisted over the real history.
async function readState(p, d) {
  let buf;
  try { buf = await fs.readFile(p); } catch (e) { if (e.code === "ENOENT") return d; throw e; }
  try { return JSON.parse((p.endsWith(".gz") ? gunzipSync(buf) : buf).toString("utf8")); } catch (e) { throw new Error(`STATE_CORRUPT ${p}: ${String(e).slice(0, 120)}`); }
}
// Large state is stored gzip-compressed (~20x smaller): keeps every push far below GitHub's 100 MB file limit.
async function writeAtomicGz(path, obj) { const tmp = `${path}.tmp-${process.pid}-${++tmpSeq}`; await fs.writeFile(tmp, gzipSync(Buffer.from(JSON.stringify(obj)), { level: 6 })); await fs.rename(tmp, path); }
const DISCOVERY_FILE = `${DATA}/discovery.json.gz`;
let tmpSeq = 0;
async function writeAtomic(path, obj) { const tmp = `${path}.tmp-${process.pid}-${++tmpSeq}`; await fs.writeFile(tmp, JSON.stringify(obj), "utf8"); await fs.rename(tmp, path); }
let checkpointChain = Promise.resolve();
const checkpoint = (state, memory) => (checkpointChain = checkpointChain.then(async () => {
  await writeAtomic(`${DATA}/source-state.json`, state); await writeMemory(DATA, memory);
}).catch(e => console.error("CHECKPOINT_WRITE_FAILED", String(e)))); // a failed checkpoint never aborts the run
const log = o => console.log(JSON.stringify(o));

// The cadence workflow starts the next run 60 min after this run started (GitHub cron is only a fallback).
function nextScheduledScan(runStart) {
  return new Date(runStart + 60 * 60_000).toISOString();
}

const EVIDENCE_AR = { A: "خصم مؤكد تاريخيًا من مراقبتنا للسعر", B: "السعر السابق معلن من المتجر — غير مثبت بتاريخ مستقل بعد" };

// Expand only healthy, productive sources. Keep the same scoped client, host pacing,
// robots checks and hard deadlines. Never expand a fallback after an adapter miss.
function productiveDepth(st, verification, scope, now, remainingMs, hostIntervalMs) {
  const p = st?.productivity;
  if (st?.status !== "producing" || st.lastKind !== "ok" || st.consecutiveFailures ||
      st.cooldownUntil > now || !(st.dealsLast > 0 || st.offersLast >= 3) || !(now - st.lastProducingAt < 7 * 86400000) ||
      !/^VERIFIED_/.test(verification?.status || "") || scope.requests !== scope.ok ||
      !(p?.runs >= 2 && p.requests > 0 && p.okRequests / p.requests >= 0.8 &&
        p.failures / p.runs <= 0.15 && p.ms > 0)) return 0;
  const level = st.dealsLast >= 5 && p.okRequests / p.requests >= 0.95 ? 2 : 1;
  // Reserve the historical mean scan cost, pacing for additional requests, and 10s slack.
  const reserve = 10000 + p.ms / p.runs + level * 6 * Math.max(hostIntervalMs, p.ms / p.requests);
  return remainingMs > reserve ? level : 0;
}

async function main() {
  const started = Date.now();
  await fs.mkdir(DATA, { recursive: true });
  const sources = await loadRegistry();
  const sourceCategoryByKey = new Map(sources.map(s => [s.key, s.category])); // store specialisation (last-resort category)
  const {inventory:marketInventory}=await loadMarketCensus();
  const state = await readState(`${DATA}/source-state.json`, {});
  const { memory, source: memorySource } = await readMemory(DATA); // 16 shards; one-time migration from the single file
  log({ priceMemory: { source: memorySource, units: Object.keys(memory).length } });
  const previous = await readJson("public/data/deals.json", { deals: [] });
  const previousOffers = await readJson("public/data/offers.json", { offers: [] });
  const previousCoupons = await readJson("public/data/coupons.json", { coupons: [] });
  const previousCatalog = await readJson("public/data/catalog.json", { items: [] });
  const opsPrev = await readJson("public/data/ops-status.json", { runs: [] });
  const discoveryState = await readState(DISCOVERY_FILE, {});
  const rootClient = new PoliteClient({ timeoutMs: CFG.fetchTimeoutMs, minHostIntervalMs: CFG.hostIntervalMs });
  const runDeadline = started + CFG.timeBudgetMs;
  const client = rootClient.scoped(runDeadline);
  const partner = CFG.discovery ? await fetchTawfeer(rootClient.scoped(Math.min(runDeadline,Date.now()+25000)),discoveryState.tawfeer ||= {},started) : {};
  const partnerSources=tawfeerStores(partner.stores,new Set(sources.map(s=>s.domain)),started);
  sources.push(...partnerSources);
  const knownDomains = new Set(sources.map(s => String(s.domain || "").replace(/^www\./, "")));
  const promoted = promotedSources(discoveryState.pool || {}, knownDomains);
  sources.push(...promoted); // verified auto-discovered stores join the scanning pool
  const provisional=provisionalSources(discoveryState.pool||{},new Set([...knownDomains,...promoted.map(s=>s.domain)]),state);
  sources.push(...provisional);
  // the same VAT/CR printed on two different domains = a possibly cloned store: no publication for either
  const conflicted = identityConflicts(Object.entries(state).map(([key, s]) => ({ key, origin: s.origin, signals: s.verification?.signals })));
  const seasons = activeSeasons(new Date(started));
  const boost = seasonBoost(new Date(started));
  const selected = selectSources(sources, state, { now: started, max: CFG.maxSources });
  const nationalDayActive = isSaudiNationalDayWindow(new Date(started));
  let fx = null, fxPromise = null;
  const ensureFx = () => (fxPromise ||= client.getJson("https://api.frankfurter.app/latest?base=USD").then(r => {
    if (r.kind === "ok" && r.json?.rates) fx = { source: "ECB via frankfurter.app", date: r.json.date, rates: Object.fromEntries(Object.entries(r.json.rates).map(([k, v]) => [k, 3.75 / v])) };
    return fx;
  }));
  const seenThisRun = new Set(); // one observation per unit per run (no inflated confirmation counts)
  const observedPaths=new Set(), failedPaths=new Set();

  const qualified = [];
  const offerQualified = []; // 10% <= exact discount < 50%: separate sections, separate file
  const catalogObs = [];      // every in-stock product seen this run (price comparison base, catalog.json)
  const rejections = {};
  const perSource = [];
  const totals = { observations: 0, verifiedChecks: 0, shippingChecked: 0, shippingVerified: 0, durations: [] };
  let cursor = 0;

  async function scanSource(source) {
    const t0 = Date.now();
    // per-source deadline: one slow store can never eat the run (shadows the run-level client)
    const client = rootClient.scoped(Math.min(t0 + CFG.sourceDeadlineMs, runDeadline));
    const origin = originFor(source);
    const channel = channelFor(source);
    let shippingEvidence = "unknown";
    const out = { key: source.key, nameAr: source.nameAr, origin, channel, platform: null, adapter: null, primaryKind: null, observations: 0, verified: 0, deals: 0, offers: 0, rejected: {}, connected: false, failed: false, blocked: false, requests: 0, statePatch: {}, verification: null, reviewExamples: [], bigDeals: 0, gradeA: 0, okRequests: 0, priceChanges: 0, revisited: 0, seasonBoost: boost, consecutiveSuspend: 8, runStart: started };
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
      // ---- autonomous store verification (re-checked every 14 days, or every run while undecided) ----
      const prevV = state[source.key]?.verification;
      const stale = !prevV || Date.now() - Date.parse(prevV.at) > 14 * 86_400_000 || !/^VERIFIED_/.test(prevV.status);
      let verification = prevV;
      if (stale) {
        const curated = source.publishAllowed !== false ? shippingEvidenceFor(source) : "unknown";
        const registryHint = curated === "local_context" ? "local" : curated === "sa_storefront" ? "sa_storefront" : null;
        const storefrontUrl = (source.pages || []).map(p => p.url).find(u => /\/(en|ar)[-_]sa(\/|$)/i.test(u || "")) || null; // curated Saudi storefront page
        let sig = storeSignals({ origin: home.url || origin, html: home.body, storefrontUrl });
        let decision = decideStatus(sig, { registryHint });
        let policyUrl = null;
        if (!/^VERIFIED_/.test(decision.status)) {
          policyUrl = policyLink(home.body, origin) || (detectPlatform(home.body) === "shopify" ? `${origin}/policies/shipping-policy` : null);
          if (policyUrl) {
            const pol = await client.get(policyUrl);
            if (pol.kind === "ok") { sig = storeSignals({ origin: home.url || origin, html: home.body, policyText: pol.body.slice(0, 400_000), storefrontUrl }); decision = decideStatus(sig, { registryHint }); }
          }
        }
        verification = { status: decision.status, confidence: decision.confidence, reasons: decision.reasons, policyUrl, at: new Date().toISOString(), signals: sig, registryHint };
      }
      if (conflicted.has(source.key)) verification = { ...verification, status: "SHIPPING_UNCERTAIN", reasons: [...new Set([...(verification.reasons || []), "identity_conflict"])] };
      verification = { ...verification, identityLevel: identityLevel(verification.signals || {}, verification.status, { identityConflict: conflicted.has(source.key) }) };
      out.verification = verification;
      out.statePatch.verification = verification;
      shippingEvidence = shippingEvidenceForStatus(verification.status);
      const platform = detectPlatform(home.body);
      out.platform = platform; out.adapter = adapterFor(platform);
      const observedAt = new Date().toISOString();
      const depthNow = Date.now();
      const depth = process.env.RADAR_ADAPTIVE_DEPTH === "0" || source.publishAllowed === false ? 0 :
        productiveDepth(state[source.key], verification, client.scope, depthNow,
          Math.min(t0 + CFG.sourceDeadlineMs, runDeadline) - depthNow, CFG.hostIntervalMs);
      out.depthLevel = depth;
      let res;
      if (platform === "shopify") {
        const currency = shopifyCurrency(home.body);
        res = await runShopify({ client, maxPages: 4 + depth, maxObservations: 800 + 200 * depth, source, origin, currency, observedAt, state: state[source.key], homeHtml: home.body, log });
        if (!res.observations.length) { out.adapter = "jsonld_sitemap"; res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages, log }); }
      } else if (platform === "woocommerce") {
        res = await runWoo({ client, maxPages: 5 + depth, source, origin, observedAt, state: state[source.key], log });
        if (!res.observations.length) { out.adapter = "jsonld_sitemap"; res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages, log }); }
      } else {
        const extraPages = Math.min(6 * depth, Math.floor(CFG.productPages * depth / 5));
        res = await runJsonLd({ client, source, origin, observedAt, state: state[source.key], home, maxProductPages: CFG.productPages + extraPages, log });
      }
      Object.assign(out.statePatch, res.statePatch || {});
      for(const item of res.trace||[])if(item.status===404||item.status===410||item.kind==="not_found"){const p=partialOfferKey(source.key,item.url);if(p)failedPaths.add(p);}
      // COUPON INTELLIGENCE: codes the store itself shows on its homepage (no extra request; never tried)
      try{const found=new Map();for(const page of [{html:home.body,url:home.url||`${origin}/`},...(res.couponsPages||[])])for(const c of extractCoupons(page.html,{sourceKey:source.key,store:source.nameAr,pageUrl:page.url,now:Date.now()}))if(!found.has(c.id))found.set(c.id,c);out.coupons=[...found.values()].slice(0,15);}catch{out.coupons=[];}
      // Home pages without visible prices: the store's own product data (priceCurrency) decides the currency signal.
      if (verification?.signals && !/^VERIFIED_/.test(verification.status) && !verification.signals.currency_sar && res.observations.length >= 3) {
        const sarShare = res.observations.filter(o => o.currency === "SAR").length / res.observations.length;
        if (sarShare >= 0.9) {
          const sig2 = { ...verification.signals, currency_sar: true, currency_foreign_only: false };
          const d2 = decideStatus(sig2, { registryHint: verification.registryHint || null });
          if (!conflicted.has(source.key)) verification = { ...verification, status: d2.status, confidence: d2.confidence, reasons: [...d2.reasons, "currency_from_products"], signals: sig2, identityLevel: identityLevel(sig2, d2.status) };
          out.verification = verification; out.statePatch.verification = verification;
          shippingEvidence = shippingEvidenceForStatus(verification.status);
        }
      }
      for (const [k, v] of Object.entries(res.rejected || {})) out.rejected[k] = (out.rejected[k] || 0) + v;
      const blockedTrace = (res.trace || []).find(t => BLOCKING_KINDS.has(t.kind));
      if (blockedTrace && !res.observations.length) { out.primaryKind = blockedTrace.kind; out.blocked = true; out.failed = true; }
      const now = Date.now();
      for (const obs of res.observations) {
        // test / placeholder listings (e.g. "int test 2", production 2026-12-13) never enter memory, catalog or deals
        if (isTestProduct(obs.title)) { out.rejected.test_or_placeholder_product = (out.rejected.test_or_placeholder_product || 0) + 1; continue; }
        // a store registered as selling refurbished / renewed devices: its units are never "new"
        // (production 2026-12-04: graded "Very Good / Excellent" phones were recorded as new)
        if (source.category === "refurbished" && (!obs.condition || obs.condition === "new")) obs.condition = "refurbished";
        const p=partialOfferKey(source.key,obs.productUrl);if(p)observedPaths.add(p);
        const key = identityKey(obs);
        if (seenThisRun.has(key)) continue;
        seenThisRun.add(key);
        out.observations++;
        const entry = recordObservation(memory, key, obs, now);
        if (obs.availability === "in_stock" && obs.currentPrice > 0 && obs.productUrl && obs.title && catalogObs.length < 60_000)
          catalogObs.push({ id: key, sourceKey: source.key, store: source.nameAr, title: obs.title, category: withSourcePrior(classifyProductCategory({ title: obs.title, category: obs.category, brand: obs.brand }), source.category), price: obs.currentPrice, currency: obs.currency, url: obs.productUrl, image: obs.imageUrl, matchKey: matchKey(obs), brand: obs.brand || null });
        if (entry.checks > 1) out.revisited++;
        if (entry.seg.length > 1 && entry.seg.at(-1).from === now && entry.seg.at(-1).p !== entry.seg.at(-2).p) out.priceChanges++;
        if (obs.currency && obs.currency !== "SAR" && obs.currency !== "USD") await ensureFx();
        const verdict = evaluate(obs, { entry, now, channel, shippingEvidence, fx, sourceIsOutlet: /outlet|أوتلت|اوتلت|clearance/i.test(`${source.key} ${source.nameAr}`) });
        if (!["no_title", "no_product_url", "no_price", "unknown_currency", "out_of_stock", "availability_unknown"].includes(verdict.reason)) out.verified++;
        if (verdict.rawPercent >= 50) { totals.shippingChecked++; if (!/shipping|availability_unverified/.test(verdict.reason)) totals.shippingVerified++; }
        const makeDeal = (verdict) => {
        const season = seasonalInfo(obs.title, obs.productUrl, source.nameAr, obs.discoveredVia === "sale_page" ? (out.statePatch.dealPages || []).join(" ") : "");
        const deal = {
          id: key, matchKey: matchKey(obs), sourceKey: source.key, store: source.nameAr, marketChannel: channel,
          variantId: obs.variantId || null, sku: obs.sku || null,
          category: withSourcePrior(classifyProductCategory({ title: obs.title, category: obs.category, brand: obs.brand }), source.category),
          storeCategory: obs.category ? String(obs.category).slice(0, 80) : null, // the store's own product type / breadcrumb, kept for re-classification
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
        deal.referenceLabelAr = verdict.referenceLabelAr;
        deal.clearance = verdict.clearance || null;
        deal.referenceWindow = verdict.referenceWindow;
        deal.storeVerification = out.verification?.status || null;
        deal.storeIdentity = out.verification?.identityLevel || null;
        return deal;
        };
        if (!verdict.publish) {
          out.rejected[verdict.reason] = (out.rejected[verdict.reason] || 0) + 1;
          // Separate sections below 50%: the SAME evaluation (evidence, store, stock, extremes, currency)
          // at the offers threshold. Never mixed into deals.json; the publication gate enforces the split.
          if (verdict.reason === "below_threshold" && verdict.rawPercent >= OFFER_MIN_PERCENT) {
            const v2 = evaluate(obs, { entry, now, channel, shippingEvidence, fx, minDiscount: OFFER_MIN_PERCENT, sourceIsOutlet: /outlet|أوتلت|اوتلت|clearance/i.test(`${source.key} ${source.nameAr}`) });
            if (v2.publish && v2.rawPercent < 50) { offerQualified.push(makeDeal(v2)); out.offers++; }
          }
          // would-be deals held back only by an undecided store, or quarantined extremes -> review queue
          if (["saudi_availability_unverified", "shipping_to_saudi_unverified", "extreme_needs_review"].includes(verdict.reason) && out.reviewExamples.length < 5)
            out.reviewExamples.push({ reason: verdict.reason, title: obs.title.slice(0, 120), productUrl: obs.productUrl, rawPercent: Math.floor(verdict.rawPercent * 10) / 10, grade: verdict.grade });
          continue;
        }
        const deal = makeDeal(verdict);
        qualified.push(deal);
        out.deals++;
        if (verdict.rawPercent >= 70) out.bigDeals++;
        if (verdict.grade === "A") out.gradeA++;
      }
      if (out.connected && !out.observations && !out.blocked) out.primaryKind = out.primaryKind === "ok" ? "no_products_extracted" : out.primaryKind;
    } catch (e) {
      out.failed = true; out.primaryKind = "engine_error"; out.error = String(e?.stack || e).slice(0, 400);
    } finally {
      out.requests = client.scope.requests;      // this source only (shared stats are wrong under concurrency)
      out.okRequests = client.scope.ok;
      out.durationMs = Date.now() - t0;
      totals.durations.push(out.durationMs);
      totals.observations += out.observations;
      for (const [k, v] of Object.entries(out.rejected)) rejections[k] = (rejections[k] || 0) + v;
      // running out of OUR time budget is not the store's fault: leave its state untouched so it stays due
      if (!(out.primaryKind === "deadline" && !out.connected)) state[source.key] = updateSourceState(state[source.key], out, Date.now());
      // verifiable per-source evidence in the run log (also summarised in ops-status.sourceProductivity)
      log({ source: source.key, platform: out.platform, adapter: out.adapter, kind: out.primaryKind, verification: out.verification?.status || null, obs: out.observations, deals: out.deals, gradeA: out.gradeA, req: out.requests, okReq: out.okRequests, ms: out.durationMs, rejected: out.rejected });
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

  // ---- PROJECT 01: source discovery with whatever time budget remains (fixed share of the run) ----
  let discoveryReport = null;
  if (CFG.discovery && Date.now() - started < CFG.timeBudgetMs * 0.8) {
    const communityPages = sources.filter(s => s.sourceRole === "discovery_only").flatMap(s => (s.pages || []).map(p => p.url)).filter(Boolean);
    const directories = sources.filter(s => s.sourceRole === "discovery_only" && s.directoryFollow).map(s => ({ key: s.key, listings: (s.pages || []).map(p => p.url).filter(Boolean), follow: s.directoryFollow }));
    try { discoveryReport = await runDiscovery({ client, state: discoveryState, communityPages: communityPages.filter(u => !directories.some(d => d.listings.includes(u))), directories, now: Date.now(), probeBudget: CFG.probeBudget, deadline: runDeadline, log }); }
    catch (e) { discoveryReport = { error: String(e).slice(0, 300) }; }
  }

  // ---- merge with still-fresh previous deals, dedupe, publish ----
  const scannedKeys = new Set(perSource.filter(s => s.connected).map(s => s.key));
  const successfulPartialKeys=new Set(perSource.filter(s=>s.connected&&!s.failed&&!s.blocked&&s.observations>0&&/^VERIFIED_/.test(s.verification?.status||"")).map(s=>s.key));
  const retentionContext={scannedKeys,successfulPartialKeys,observedIds:seenThisRun,observedPaths,failedPaths};
  let expiredRemoved = 0, legacyRemoved = 0;
  const freshIds = new Set(qualified.map(d => d.id));
  const ttlCut = Date.now();
  let retained = (previous.deals || []).filter(d => {
    if (!d.evidenceGrade) { legacyRemoved++; return false; }           // pre-V5 deals have no evidence grade
    if (!retainUnvisitedOffer(d,retentionContext)) { if (!freshIds.has(d.id)) expiredRemoved++; return false; } // observed verdict wins; unvisited keeps original TTL
    const vt = Date.parse(d.verifiedAt);
    if (!Number.isFinite(vt) || vt > ttlCut + 5 * 60_000 || ttlCut - vt > CFG.dealTtlHours * 3_600_000) { expiredRemoved++; return false; } // bad, future or old timestamp = expired
    return true;
  });

  // ---- PROJECT 13: independent re-check of a sample of retained deals from the store itself ----
  const audit = { sampled: 0, confirmed: 0, removed: 0, expired: 0, unreachable: 0, removedDeals: [] };
  const auditDrop = new Set();
  for (const d of auditSample(retained, { scannedSources: new Set(), max: CFG.auditMax })) {
    if (Date.now() - started > CFG.timeBudgetMs) break;
    audit.sampled++;
    let check; try { check = await recheckDeal(client, d); } catch (e) { check = { kind: "engine_error" }; }
    const v = auditVerdict(d, check);
    if (v.action === "confirm") { audit.confirmed++; d.auditedAt = new Date().toISOString(); }
    else if (v.action === "keep") audit.unreachable++;
    else { auditDrop.add(d.id); v.action === "expire" ? audit.expired++ : audit.removed++; audit.removedDeals.push({ id: d.id, store: d.store, title: d.title, productUrl: d.productUrl, reason: v.reason, observed: v.observed ?? null }); }
  }
  retained = retained.filter(d => !auditDrop.has(d.id));
  const now = Date.now();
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
  // re-derive the site category for retained deals too (older runs stored a store's raw product type)
  const recategorized = [...singles, ...grouped].filter(d => !isTestProduct(d.title)).map(d => ({ ...d, category: withSourcePrior(classifyProductCategory({ title: d.title, category: d.storeCategory ?? d.category, brand: d.brand }), sourceCategoryByKey.get(d.sourceKey)) })).map(withUnitPrice);
  const published = collapseTranslations(collapseSizes(recategorized)).sort((a, b) => (b.score || 0) - (a.score || 0) || b.discountPercent - a.discountPercent);
  const generatedAt = new Date(now).toISOString();
  // public facts only (what the site itself shows): lets a run be audited from its log alone
  const byStore = {}; for (const d of published) byStore[d.sourceKey || d.store] = (byStore[d.sourceKey || d.store] || 0) + 1;
  log({ publishedByStore: byStore, dealSample: published.slice(0, 12).map(d => ({ store: d.sourceKey || d.store, grade: d.evidenceGrade, pct: d.discountPercent, now: d.currentPrice, was: d.previousPrice, cur: d.currency, title: String(d.title || "").slice(0, 70), url: d.productUrl })) });
  const counts = { total: published.length, saudi: published.filter(d => d.marketChannel === "saudi").length, global: published.filter(d => d.marketChannel === "global").length, seasonal: published.filter(d => d.seasonal).length, gradeA: published.filter(d => d.evidenceGrade === "A").length, gradeB: published.filter(d => d.evidenceGrade === "B").length, newOrReverified: qualified.length, retained: retained.length };

  await checkpointChain;
  // measured 2026-12-13 on production: 250k units = 83 MB raw / 9.6 MB gzip / 329 MB heap and the 250k cap was
  // full (history was being pruned). 16 shards (v6/memory-shards.mjs) keep each file ~21 MB raw at 1M units.
  prune(memory, now, 120, 60, Number(process.env.RADAR_MEMORY_MAX_UNITS || 1_000_000));
  await writeMemory(DATA, memory);
  await writeAtomic(`${DATA}/source-state.json`, state);
  await writeAtomicGz(DISCOVERY_FILE, discoveryState);
  // freshness is only claimed when this run actually reached at least one store
  const lastSuccessfulScan = perSource.some(s => s.connected) ? generatedAt : opsPrev.metrics?.LAST_SUCCESSFUL_SCAN || previous.dataAsOf || null;
  await writeAtomic("public/data/deals.json", { engine: "v6", generatedAt, dataAsOf: lastSuccessfulScan, policy: { minDiscountPercent: 50, roundingToPass: false, publishedGrades: ["A", "B"], publishedStores: ["VERIFIED_LOCAL", "VERIFIED_INTERNATIONAL"] }, seasons, nationalDayActive, dealTtlHours: CFG.dealTtlHours, counts, deals: published });
  // ---- separate sections below 50% (offers.json) — same retention/expiry rules as deals ----
  const dealIds = new Set([...byId.keys()]);
  const freshOfferIds = new Set(offerQualified.map(d => d.id));
  let offersExpired = 0;
  const offersRetained = (previousOffers.offers || []).filter(d => {
    if (dealIds.has(d.id)) return false;                       // now a 50%+ deal: lives only in deals.json
    if (!retainUnvisitedOffer(d,retentionContext)) { if (!freshOfferIds.has(d.id)) offersExpired++; return false; }
    const vt = Date.parse(d.verifiedAt);
    if (!Number.isFinite(vt) || vt > ttlCut + 5 * 60_000 || ttlCut - vt > CFG.dealTtlHours * 3_600_000) { offersExpired++; return false; }
    return true;
  });
  const offerById = new Map();
  for (const d of [...offersRetained, ...offerQualified]) { if (dealIds.has(d.id)) continue; const o = offerById.get(d.id); if (!o || o.verifiedAt <= d.verifiedAt) offerById.set(d.id, d); }
  const offersEligible = collapseTranslations(collapseSizes([...offerById.values()].filter(d => !isTestProduct(d.title)).map(d => ({ ...d, category: withSourcePrior(classifyProductCategory({ title: d.title, category: d.storeCategory ?? d.category, brand: d.brand }), sourceCategoryByKey.get(d.sourceKey)) })).map(withUnitPrice)))
    .sort((a, b) => b.discountPercent - a.discountPercent || (b.score || 0) - (a.score || 0));
  const tierOf = p => (p >= 30 ? "30-49" : "10-29");
  const selection = selectTierOffers(offersEligible);
  const offersPublished = selection.offers;
  const offerCounts = { eligibleBeforeCap:offersEligible.length,droppedByCap:offersEligible.length-offersPublished.length,droppedByCount:selection.droppedByCount,droppedByBytes:selection.droppedByBytes,maxPerTier:OFFERS_MAX_PER_TIER,total: offersPublished.length, "30-49": offersPublished.filter(d => tierOf(d.discountPercent) === "30-49").length, "10-29": offersPublished.filter(d => tierOf(d.discountPercent) === "10-29").length, gradeA: offersPublished.filter(d => d.evidenceGrade === "A").length, gradeB: offersPublished.filter(d => d.evidenceGrade === "B").length, newOrReverified: offerQualified.length, retained: offersRetained.length, expiredRemoved: offersExpired };
  await writeAtomic("public/data/offers.json", { engine: "v6", generatedAt, dataAsOf: lastSuccessfulScan, policy: { minDiscountPercent: OFFER_MIN_PERCENT, maxDiscountPercentExclusive: 50, tiers: ["30-49", "10-29"], publishedGrades: ["A", "B"], publishedStores: ["VERIFIED_LOCAL", "VERIFIED_INTERNATIONAL"], note: "منفصلة عن قسم الخصومات 50% فأكثر" }, dealTtlHours: CFG.dealTtlHours, counts: offerCounts, offers: offersPublished });
  // ---- COUPON INTELLIGENCE: only from stores verified this run; a re-scanned store is authoritative ----
  const freshCoupons = perSource.filter(s => /^VERIFIED_/.test(s.verification?.status || "")).flatMap(s => (s.coupons || []).map(c => ({ ...c, storeVerification: s.verification.status })));
  const couponMerge = mergeCoupons((previousCoupons.coupons||[]).filter(c=>c.status==="official_announcement"), freshCoupons, { scannedKeys, now });
  const partnerCoupons=tawfeerCoupons(partner.coupons,now);
  const publishedCoupons=[...couponMerge.coupons,...partnerCoupons];
  await writeAtomic("public/data/coupons.json", { engine: "v6", generatedAt, dataAsOf: lastSuccessfulScan, policy: { source: "store_own_home_and_campaign_page_visible_text", statuses: ["official_announcement","third_party_tested"], neverGuessed: true, neverTried: true, ttlHours: 48, noteAr: "أكواد معلنة من المتاجر وأكواد أفاد سعودي توفير بنجاح اختبارها (CC-BY-4.0). لم نختبر الدفع بأنفسنا. الشروط والتواريخ والمصدر موضحة." }, counts: { total: publishedCoupons.length, fresh: freshCoupons.length, thirdPartyTested:partnerCoupons.length, expiredRemoved: couponMerge.expired }, coupons: publishedCoupons });

  // ---- PRICE COMPARISON base: regular-price products too (kept apart from deals) ----
  const catalog = buildCatalog({ previous: (previousCatalog.items || []).filter(x => !isTestProduct(x.title)), observations: catalogObs, memory, scannedKeys, observedIds:seenThisRun, now, verifiedKeys: new Set(perSource.filter(s => /^VERIFIED_/.test(s.verification?.status || "")).map(s => s.key)), keepVerified: new Set(Object.entries(state).filter(([, s]) => /^VERIFIED_/.test(s.verification?.status || "")).map(([k]) => k)) });
  const catalogPayload = { engine: "v6", generatedAt, dataAsOf: lastSuccessfulScan, policy: { noteAr: "أسعار عادية ومخفضة من متاجر متحقق منها، للمقارنة فقط — ليست قسم الخصومات", maxItems: catalog.maxItems }, counts: catalog.counts, fields: catalog.fields, items: catalog.items };
  await writeAtomic("public/data/catalog.json", catalogPayload);
  const {files: catalogShardFiles, manifest: catalogManifest} = buildCatalogShards(catalogPayload);
  for (const [name, body] of catalogShardFiles) {
    const dest = "public/data/" + name, tmp = dest + ".tmp-" + process.pid + "-" + (++tmpSeq);
    await fs.writeFile(tmp,body,"utf8"); await fs.rename(tmp,dest);
  }
  await writeAtomic("public/data/catalog-manifest.json",catalogManifest);
  await writeAtomic("public/data/commerce-map.json", commerceMap(discoveryState.pool || {}, state, now));

  // ---- ops status (every number below comes from this run's execution) ----
  const scannable = sources.filter(isScannable);
  const st = Object.values(state);
  const recent = (t, days) => t && now - t < days * 86_400_000;
  const rejectedTotal = Object.values(rejections).reduce((a, b) => a + b, 0);
  const reqs = client.stats.requests;
  const errors = reqs - client.stats.ok;
  const metrics = {
    // nothing due this tick (every source has its own interval) is healthy idling, not degradation;
    // LAST_SUCCESSFUL_SCAN still only moves when a store was actually reached
    SYSTEM_STATUS: perSource.some(s => s.observations > 0) ? "OPERATIONAL" : perSource.length === 0 ? "OPERATIONAL_IDLE" : "DEGRADED",
    LAST_SUCCESSFUL_SCAN: lastSuccessfulScan,
    NEXT_SCHEDULED_SCAN: nextScheduledScan(started),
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
  const verificationCounts = {};
  for (const s of st) if (s.verification?.status) verificationCounts[s.verification.status] = (verificationCounts[s.verification.status] || 0) + 1;
  metrics.STORES_VERIFIED_LOCAL = verificationCounts.VERIFIED_LOCAL || 0;
  metrics.STORES_VERIFIED_INTERNATIONAL = verificationCounts.VERIFIED_INTERNATIONAL || 0;
  metrics.STORES_SHIPPING_UNCERTAIN = verificationCounts.SHIPPING_UNCERTAIN || 0;
  metrics.STORES_UNVERIFIED = verificationCounts.UNVERIFIED || 0;
  const reviewQueue = perSource.filter(s => s.reviewExamples?.length).map(s => ({ key: s.key, nameAr: s.nameAr, origin: s.origin, status: s.verification?.status || null, reasons: s.verification?.reasons || [], heldBack: (s.rejected.saudi_availability_unverified || 0) + (s.rejected.shipping_to_saudi_unverified || 0), quarantined: s.rejected.extreme_needs_review || 0, examples: s.reviewExamples }));
  await writeAtomic("public/data/review-queue.json", { generatedAt, noteAr: "عروض محجوزة لأن المتجر لم يُحسم توفره في السعودية، أو خصومات استثنائية معزولة، أو عروض أزالها المدقق. لا تُنشر حتى يُحسم أمرها.", items: reviewQueue, auditRemoved: audit.removedDeals });
  metrics.REVIEW_QUEUE_STORES = reviewQueue.length;
  const pool = Object.values(discoveryState.pool || {});
  metrics.SOURCES_DISCOVERED = sources.length - promoted.length + pool.length; // registry + auto-discovered pool (promoted counted once)
  metrics.AUTO_DISCOVERED_POOL = pool.length;
  metrics.AUTO_PROBED_TOTAL = pool.filter(r => r.last_probe).length;
  metrics.AUTO_VERIFIED_STORES = pool.filter(r => /^VERIFIED_/.test(r.status)).length;
  metrics.AUTO_PROMOTED_TO_SCAN = promoted.length;
  metrics.AUTO_PROVISIONAL_SCANNED_CANDIDATES=provisional.length;
  metrics.MARKET_CENSUS=censusMetrics(marketInventory,sources,state);
  metrics.DISCOVERY_THIS_RUN = discoveryReport ? { ccQueries: discoveryReport.ccQueries ?? 0, ccNew: discoveryReport.ccNew ?? 0, communityNew: discoveryReport.communityNew ?? 0, communityAttempts: discoveryReport.communityAttempts ?? 0, directoryPages: discoveryReport.directoryPages ?? 0, directoryNew: discoveryReport.directoryNew ?? 0, directoryQueue: discoveryReport.directoryQueue ?? 0, ccPausedUntil: discoveryReport.ccPausedUntil ?? null, ccPausedReason: discoveryReport.ccPausedReason ?? null, probed: discoveryReport.probed ?? 0, errors: [...(discoveryReport.errors || []), ...(discoveryReport.error ? [discoveryReport.error] : [])].slice(0, 5) } : null;
  metrics.COUPONS_ANNOUNCED = couponMerge.coupons.length;
  metrics.COUPONS_EXTERNAL_TEST_REPORTED=partnerCoupons.length;
  metrics.COUPONS_TOTAL=publishedCoupons.length;
  metrics.TAWFEER_FEED={newCandidateDomains:partnerSources.length,stores:partner.stores?.stores?.length||0,codes:partner.coupons?.coupons?.length||0,errors:partner.errors||[],built:partner.coupons?.built||null};
  metrics.COUPONS_FRESH = freshCoupons.length;
  metrics.CATALOG_SHARDS = catalogManifest.shards.length;
  metrics.CATALOG_SHARD_MAX_BYTES = Math.max(0,...catalogManifest.shards.map(s=>s.bytes));
  metrics.CATALOG_ITEMS = catalog.counts.items;
  metrics.CATALOG_RETAINED=catalog.counts.retained;
  metrics.CATALOG_DROPPED_BY_CAP=catalog.counts.droppedByCap;
  metrics.OFFERS_ELIGIBLE_BEFORE_CAP=offerCounts.eligibleBeforeCap;
  metrics.OFFERS_DROPPED_BY_CAP=offerCounts.droppedByCap;
  metrics.OFFERS_DROPPED_BY_BYTE_BUDGET=offerCounts.droppedByBytes;
  metrics.CATALOG_DROPPED_BY_BYTE_BUDGET=catalog.counts.droppedByByteBudget;
  metrics.CATALOG_STORES = catalog.counts.stores;
  metrics.CATALOG_EXACT_MULTI_STORE_GROUPS = catalog.counts.comparableAcrossStores;
  metrics.DEALS_UNCLASSIFIED = published.filter(d => d.category === "منوع").length;
  metrics.AUDIT = { sampled: audit.sampled, confirmed: audit.confirmed, removed: audit.removed, expired: audit.expired, unreachable: audit.unreachable };
  metrics.ACTIVE_SEASONS = seasons.map(s => s.labelAr);
  // published-deal mix (what the site shows) and stock picture of this run — real counts only
  const tally = f => published.reduce((m, d) => { const k = f(d) || "—"; m[k] = (m[k] || 0) + 1; return m; }, {});
  metrics.DEALS_GRADE_A = published.filter(d => d.evidenceGrade === "A").length;
  metrics.DEALS_GRADE_B = published.filter(d => d.evidenceGrade === "B").length;
  metrics.OFFERS_30_49 = offerCounts["30-49"];
  metrics.OFFERS_10_29 = offerCounts["10-29"];
  metrics.OFFERS_EXPIRED_REMOVED = offersExpired;
  metrics.DEALS_BY_CATEGORY = tally(d => d.category);
  metrics.DEALS_BY_STORE = tally(d => d.store);
  metrics.PRODUCTS_IN_STOCK = Math.max(0, totals.observations - (rejections.out_of_stock || 0) - (rejections.availability_unknown || 0));
  metrics.TARGETS = { DISCOVERED_SOURCES_TARGET: 10000, QUALIFIED_SOURCES_TARGET: 3000, ACTIVE_SOURCE_TARGET: 1000, MONITORED_PRODUCTS_TARGET: 1000000, MINIMUM_DISCOUNT: 50, noteAr: "أهداف توسع، وليست نتائج محققة" };
  // ---- SOURCE PRODUCTIVITY INTELLIGENCE (cumulative per source, real runs only) ----
  const sourceProductivity = Object.entries(state).filter(([, s]) => s.productivity).map(([key, s]) => {
    const p = s.productivity;
    return {
      key, status: s.status, verification: s.verification?.status || null,
      PRODUCTS_PER_SOURCE: p.products, VERIFIED_DEALS_PER_SOURCE: p.deals,
      REQUESTS_PER_VERIFIED_DEAL: p.deals ? Math.round(p.requests / p.deals) : null,
      SOURCE_SUCCESS_RATE: p.requests ? Math.round((p.okRequests / p.requests) * 1000) / 10 : null,
      SOURCE_FAILURE_RATE: p.runs ? Math.round((p.failures / p.runs) * 1000) / 10 : null,
      SOURCE_LATENCY_MS: p.requests ? Math.round(p.ms / p.requests) : null,
      SOURCE_DATA_FRESHNESS: s.lastWorkingAt ? new Date(s.lastWorkingAt).toISOString() : null,
      PRICE_EVIDENCE_QUALITY: p.deals ? Math.round((p.gradeA / p.deals) * 1000) / 10 : null, // % of deals with own-history evidence (grade A)
      SHIPPING_VERIFIED: /^VERIFIED_/.test(s.verification?.status || ""),
      SOURCE_OPERATIONAL_COST: { requests: p.requests, seconds: Math.round(p.ms / 1000), runs: p.runs },
    };
  }).sort((a, b) => b.VERIFIED_DEALS_PER_SOURCE - a.VERIFIED_DEALS_PER_SOURCE || b.PRODUCTS_PER_SOURCE - a.PRODUCTS_PER_SOURCE);
  // ---- PROJECT 16: data forensics — where the pipeline loses sources and products ----
  const forensics = {
    sourceOutcomes: perSource.reduce((m, s) => { m[s.primaryKind || "unknown"] = (m[s.primaryKind || "unknown"] || 0) + 1; return m; }, {}),
    connectedButEmptyByPlatform: perSource.filter(s => s.connected && !s.observations).reduce((m, s) => { m[s.platform || "unknown"] = (m[s.platform || "unknown"] || 0) + 1; return m; }, {}),
    funnel: { scanned: perSource.length, connected: perSource.filter(s => s.connected).length, extracted: perSource.filter(s => s.observations > 0).length, verifiedStores: perSource.filter(s => /^VERIFIED_/.test(s.verification?.status || "")).length, producing: perSource.filter(s => s.deals > 0).length },
    productFunnel: { observed: totals.observations, passedBasicChecks: perSource.reduce((a, s) => a + s.verified, 0), atLeast50: Object.entries(rejections).filter(([r]) => /unverified|fx_unavailable|no_image|extreme_needs_review/.test(r)).reduce((a, [, c]) => a + c, 0) + qualified.length, published: qualified.length },
    slowestSources: [...perSource].sort((a, b) => b.durationMs - a.durationMs).slice(0, 5).map(s => ({ key: s.key, ms: s.durationMs, requests: s.requests })),
  };
  const rejectionReasons = Object.entries(rejections).filter(([, c]) => c > 0).sort((a, b) => b[1] - a[1]).map(([reason, count]) => ({ reason, labelAr: REJECTION_LABELS_AR[reason] || reason, count }));
  const sourcesOut = sources.filter(isScannable).map(s => ({ key: s.key, nameAr: s.nameAr, channel: channelFor(s), ...(state[s.key] || { status: "discovered" }) })).map(({ sitemapCursor, dealPages, ...rest }) => rest);
  const runs = [...(opsPrev.runs || []), { at: generatedAt, scanned: perSource.length, working: perSource.filter(s => s.observations > 0).length, observations: totals.observations, deals: published.length, newDeals: qualified.length, ms: now - started }].slice(-60);
  metrics.SUCCESSFUL_RUNS_RECORDED = runs.length; // completed runs kept in the rolling 60-run history
  await writeAtomic("public/data/ops-status.json", { generatedAt, engine: "v6", timezone: "Asia/Riyadh", metrics, forensics, sourceProductivity, httpKinds: client.stats.byKind, rejectionReasons, thisRun: perSource.map(({ statePatch, ...s }) => s), runs });
  await writeAtomic("public/data/source-health.json", { generatedAt, engine: "v5", universe: { total: sources.length, direct: scannable.length, selected: selected.length }, sources: sourcesOut });
  console.log("RADAR_V5_SUMMARY", JSON.stringify({ ...metrics, rejectionTop: rejectionReasons.slice(0, 6) }));
}

export const done = main().catch(e => { console.error("RADAR_V5_FATAL", e?.stack || e); process.exitCode = 1; throw e; });
