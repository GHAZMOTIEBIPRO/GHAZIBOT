// Source registry + per-source operational state + adaptive scheduler.
import fs from "node:fs/promises";
import { loadMarketCensus, importMerchantRows } from "./market-census.mjs";

const HOUR = 3_600_000, DAY = 24 * HOUR;

export async function loadRegistry(dir = "data/sources") {
  const files = (await fs.readdir(dir)).filter(f => /^part\d+\.json$/.test(f)).sort();
  const rows = [];
  for (const f of files) rows.push(...(JSON.parse(await fs.readFile(`${dir}/${f}`, "utf8")).s || []));
  const sources = rows.map(r => ({
    key: r[0], nameAr: r[1], domain: r[2], saudiFulfillment: r[3], priority: r[4] || 0, sourceRole: r[5],
    publishAllowed: r[6] !== false, countryScope: r[7], marketChannel: r[8], pages: (r[9] || []).map(p => ({ kind: p[0], url: p[1] })),
  }));
  // v5 additions in the documented record format (docs/SOURCE_REGISTRY.md)
  try {
    const extra = JSON.parse(await fs.readFile(`${dir}/registry-v5.json`, "utf8"));
    const known = new Set(sources.map(s => s.key));
    for (const x of extra.sources || []) {
      if (known.has(x.source_id)) continue;
      sources.push({
        key: x.source_id, nameAr: x.merchant_name, domain: x.domain, saudiFulfillment: x.shipping_to_saudi === "local" ? "local" : "international_to_sa",
        priority: x.priority ?? 60, sourceRole: x.source_type === "deal_community" || x.source_type === "directory" ? "discovery_only" : "merchant_direct",
        publishAllowed: x.verified === true, accessPolicy: x.access_policy || null, countryScope: x.country === "SA" ? "SA" : x.storefront_sa ? "SA_storefront" : x.country,
        marketChannel: x.country === "SA" || x.storefront_sa ? (x.country === "SA" ? "saudi" : "global") : "global",
        pages: [...(x.sale_urls || []), ...(x.outlet_urls || [])].map(u => ({ kind: "sale", url: u })), registryV5: true, category: x.category || null,
        directoryFollow: x.source_type === "directory" && x.directory_follow ? x.directory_follow : null,
      });
    }
  } catch { /* optional file */ }
  const {imports}=await loadMarketCensus(dir);
  if(imports){const imported=importMerchantRows(imports,new Set(sources.map(s=>s.domain)));sources.push(...imported.sources);}
  return sources;
}

export function originFor(source) {
  if (source.origin) { try { const u = new URL(source.origin); return u.origin + u.pathname.replace(/\/$/, ""); } catch {} }
  for (const p of source.pages || []) { try { return new URL(p.url).origin; } catch {} }
  const d = String(source.domain || "").replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  return d ? `https://${d.startsWith("www.") || d.split(".").length > 2 ? d : "www." + d}` : null;
}

export function channelFor(source) {
  if (source.marketChannel === "global" || source.marketChannel === "saudi") return source.marketChannel;
  return /international/i.test(source.saudiFulfillment || "") && !/SA_storefront/i.test(source.countryScope || "") ? "global" : "saudi";
}

export function shippingEvidenceFor(source) {
  // Probe sources (publishAllowed:false) carry unverified fulfilment fields: they may be scanned and build
  // price memory, but nothing they say about Saudi availability counts until an owner verifies the source.
  if (source.publishAllowed === false) return "unknown";
  if (source.countryScope === "SA" || source.saudiFulfillment === "local") return "local_context";
  if (/SA_storefront/i.test(source.countryScope || "") || source.saudiFulfillment === "sa_storefront") return "sa_storefront";
  return "unknown";
}

// Merchant sources are scannable. Sources registered with publishAllowed:false (105 unverified candidates
// in V4, never scanned) are probed at lower priority; the Price Truth shipping gate still decides publication.
// Sources explicitly marked as forbidden by terms or blocked by policy are never fetched.
export function isScannable(source) {
  return source.sourceRole !== "discovery_only" && source.accessPolicy !== "terms_forbid" && source.accessPolicy !== "blocked";
}
export const isProbe = source => source.publishAllowed === false;

/**
 * PROJECT 14/15 — per-source adaptive interval: how soon a source should be scanned again, from its own
 * productivity (deals, 70%+ deals), price volatility, size and status, shortened during sale seasons.
 */
/**
 * Change-rate estimator for checks at a regular interval C (Cho & Garcia-Molina, as restated in
 * https://www.niss.org/sites/default/files/Tassone_interface6.pdf): λ̂ = −ln((n − X + 0.5) / (n + 0.5)) / C,
 * where n units were re-checked after C hours and X of them had changed. Returns changes per unit-hour.
 */
export function estimateChangeRate(n, X, elapsedHours) {
  if (!(n > 0) || !(elapsedHours > 0) || X < 0 || X > n) return null;
  return -Math.log((n - X + 0.5) / (n + 0.5)) / elapsedHours;
}

export function nextIntervalMs(st = {}, { seasonBoost = 1 } = {}) {
  let h;
  if (st.bigDealsLast > 0) h = 1;                       // real-time radar: 70%+ deals are re-checked hourly
  else if (st.dealsLast > 0) h = 2;
  else if (st.offersLast > 0) h = 3; // 10–49% verified offers also deserve a revisit before their 12h TTL
  else if (st.status === "working" && st.lambda > 0) h = Math.min(24, Math.max(1, Math.round(0.5 / st.lambda))); // ~2 visits per expected change
  else if (st.status === "working") h = (st.changeRate || 0) > 0.05 ? 3 : 6;
  else if (st.status === "connected") h = 24;
  else h = 12;
  if ((st.productsDiscovered || 0) > 500 && h < 4) h += 1; // large catalogues cost more per pass
  return Math.max(HOUR, Math.round((h / seasonBoost) * HOUR));
}

/**
 * Selection: only sources that are due and not cooling down. A fixed share of slots (explorationShare) is
 * reserved for never-scanned sources (auto-discovered stores, untested registry entries), so discovery
 * keeps flowing and productive sources still get most of the budget. Blocked sources never dominate a run.
 */
export const DUE_SLACK_MS = 20 * 60_000; // absorbs GitHub's cron start delay (often 0-20 min)


// GHAZI_OMEGA_V13
export function coverageGroup(source) {
  const c = String(source.category || "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064b-\u065f\u0640]/g, "")
    .replace(/[أإآ]/g, "ا");

  if (/grocery|supermarket|سوبرماركت|غذائ|تموين/.test(c))
    return "grocery";

  if (/baby|kids|toys|اطفال|العاب/.test(c))
    return "children";

  if (/beauty|skincare|cosmetic|جمال|مكياج|بشره|بشرة/.test(c))
    return "beauty";

  if (/tools|industrial|معدات|ادوات/.test(c))
    return "tools";

  if (/appliances|اجهزة منزلية/.test(c))
    return "appliances";

  return "other";
}

export function diversifyExploration(ranked, slots) {
  const groups = new Set();
  const picked = [];
  const selected = new Set();

  for (const source of ranked) {
    if (picked.length >= slots) break;

    if (source.marketChannel !== "saudi") continue;

    const group = coverageGroup(source);

    if (group === "other" || groups.has(group))
      continue;

    picked.push(source);
    selected.add(source.key);
    groups.add(group);
  }

  for (const source of ranked) {
    if (picked.length >= slots) break;
    if (selected.has(source.key)) continue;

    picked.push(source);
    selected.add(source.key);
  }

  return picked;
}

export function selectSources(sources, state, { now, max, explorationShare = 0.25 }) {
  const due = s => {
    const st = state[s.key] || {};
    if (st.status === "suspended" && now - (st.lastAttemptAt || 0) < 30 * DAY) return false; // suspended: monthly retry only
    return !(st.cooldownUntil > now) && !(st.nextDueAt > now + DUE_SLACK_MS);
  };
  const ready = sources.filter(isScannable).filter(due);
  const fresh = ready.filter(s => !state[s.key]?.lastAttemptAt);
  const known = ready.filter(s => state[s.key]?.lastAttemptAt);
  const exploreSlots = Math.min(fresh.length, Math.max(fresh.length && max > 1 ? 1 : 0, Math.floor(max * explorationShare)));
  const rank = list => list.sort((a, b) => scoreOf(b) - scoreOf(a));
  const pickedFresh = diversifyExploration(
    rank(fresh), exploreSlots
  );
  const pickedKnown = rank(known).slice(0, max - pickedFresh.length);
  const rest = rank(fresh.slice()).filter(s => !pickedFresh.includes(s)).slice(0, max - pickedFresh.length - pickedKnown.length);
  // fresh sources go FIRST in the queue, so a run cut short by its budget still explores
  return [...pickedFresh, ...pickedKnown, ...rest];
  function scoreOf(s) { return sourceScore(s, state, now); }
}

/** Rank by value and by how overdue a source is relative to its OWN interval (not raw staleness). */
function sourceScore(s, state, now) {
  const st = state[s.key] || {};
  const interval = st.intervalMs || 6 * HOUR;
  const overdue = st.nextDueAt ? Math.min(3, Math.max(0, (now - st.nextDueAt) / interval)) : 1;
  let score = (s.priority || 0) * 0.5 + overdue * 20;
  if (st.status === "producing") score += 60 + 20 * Math.min(3, st.bigDealsLast || 0);
  else if (st.status === "working") score += 30 + (st.offersLast > 0 ? 15 : 0);
  else if (st.status === "blocked" || st.status === "failed") score -= 30; // back from a cooldown: lowest of the known
  // A modest tie-breaking boost for underserved Saudi essentials; never bypass due/cooldown.
  if (s.marketChannel === "saudi" && /^(grocery|baby|kids|toys|beauty|skincare|health_beauty|tools|industrial|appliances|سوبرماركت|أطفال|مكياج وجمال|أدوات ومعدات|أجهزة منزلية)$/i.test(String(s.category || ""))) score += 15;
  if (!st.lastAttemptAt) score += 40;
  if (isProbe(s) && st.status !== "producing" && st.status !== "working") score -= 25;
  return score;
}

export function cooldownFor(kind, consecutive) {
  const n = Math.max(1, consecutive);
  if (["refused", "challenge", "robots_disallowed"].includes(kind)) return Math.min(14 * DAY, 12 * HOUR * 2 ** (n - 1));
  if (kind === "rate_limited") return Math.min(3 * DAY, 6 * HOUR * 2 ** (n - 1));
  if (["timeout", "network", "server_error"].includes(kind)) return Math.min(2 * DAY, 3 * HOUR * 2 ** (n - 1));
  // broken site / wrong URL / our own engine error: not hammered hourly
  return Math.min(2 * DAY, 6 * HOUR * 2 ** (n - 1));
}

/** Update a source's state from the outcome of its scan. */
export function updateSourceState(prev = {}, outcome, now) {
  const st = { ...prev };
  st.lastAttemptAt = now;
  st.platform = outcome.platform || st.platform || null;
  st.adapter = outcome.adapter || st.adapter || null;
  st.origin = outcome.origin || st.origin;
  st.lastKind = outcome.primaryKind;
  st.requests = outcome.requests;
  st.productsDiscovered = outcome.observations;
  st.productsVerified = outcome.verified;
  st.dealsLast = outcome.deals;
  st.offersLast = Math.max(0, Number(outcome.offers) || 0);
  st.bigDealsLast = outcome.bigDeals || 0;
  st.changeRate = outcome.observations ? Math.round(((outcome.priceChanges || 0) / outcome.observations) * 1000) / 1000 : st.changeRate || 0;
  // per-source change rate from re-checked units since the previous visit (smoothed; needs >= 10 units)
  const elapsedH = prev.lastAttemptAt ? ((outcome.runStart ?? now) - prev.lastAttemptAt) / HOUR : null;
  const lam = (outcome.revisited || 0) >= 10 ? estimateChangeRate(outcome.revisited, outcome.priceChanges || 0, elapsedH) : null;
  if (lam != null && Number.isFinite(lam)) st.lambda = Math.round((prev.lambda != null ? 0.5 * prev.lambda + 0.5 * lam : lam) * 1e5) / 1e5;
  st.totalDeals = (prev.totalDeals || 0) + outcome.deals;
  // SOURCE PRODUCTIVITY INTELLIGENCE: cumulative, from real runs only
  const p = prev.productivity || { runs: 0, requests: 0, okRequests: 0, products: 0, deals: 0, gradeA: 0, ms: 0, failures: 0 };
  st.productivity = {
    runs: p.runs + 1, requests: p.requests + (outcome.requests || 0), okRequests: p.okRequests + (outcome.okRequests || 0),
    products: p.products + (outcome.observations || 0), deals: p.deals + (outcome.deals || 0), gradeA: p.gradeA + (outcome.gradeA || 0),
    ms: p.ms + (outcome.durationMs || 0), failures: p.failures + (outcome.failed ? 1 : 0),
  };
  if (outcome.connected) st.lastConnectedAt = now;
  if (outcome.observations > 0) { st.lastSuccessAt = now; st.lastWorkingAt = now; }
  if (outcome.deals > 0) st.lastProducingAt = now;
  if (outcome.failed) {
    st.lastFailureAt = now;
    st.consecutiveFailures = (prev.consecutiveFailures || 0) + 1;
    st.cooldownUntil = now + cooldownFor(outcome.primaryKind, st.consecutiveFailures);
  } else { st.consecutiveFailures = 0; st.cooldownUntil = null; }
  st.status = outcome.blocked ? "blocked"
    : st.lastProducingAt && now - st.lastProducingAt < 7 * DAY ? "producing"
    : st.lastWorkingAt && now - st.lastWorkingAt < 7 * DAY ? "working"
    : outcome.connected ? "connected"
    : outcome.failed ? "failed" : "discovered";
  if (outcome.consecutiveSuspend && st.consecutiveFailures >= outcome.consecutiveSuspend) st.status = "suspended";
  if (Object.keys(outcome.statePatch || {}).length) Object.assign(st, outcome.statePatch);
  st.intervalMs = nextIntervalMs(st, { seasonBoost: outcome.seasonBoost || 1 });
  // anchored to the RUN start, not the moment this source finished, so hourly sources are due every hourly tick
  st.nextDueAt = Math.max(st.cooldownUntil || 0, (outcome.runStart ?? now) + st.intervalMs);
  return st;
}
