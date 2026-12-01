// Source registry + per-source operational state + adaptive scheduler.
import fs from "node:fs/promises";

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
      });
    }
  } catch { /* optional file */ }
  return sources;
}

export function originFor(source) {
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

/** Adaptive selection: never-tried and productive sources first; failing sources wait out a growing cooldown. */
export function selectSources(sources, state, { now, max }) {
  const ready = sources.filter(isScannable).filter(s => !(state[s.key]?.cooldownUntil > now));
  const scoreOf = s => {
    const st = state[s.key] || {};
    const staleH = st.lastAttemptAt ? Math.min(96, (now - st.lastAttemptAt) / HOUR) : 120;
    let score = (s.priority || 0) * 0.5 + staleH * 1.5;
    if (st.status === "producing") score += 60;
    else if (st.status === "working") score += 30;
    if (!st.lastAttemptAt) score += 40;
    if (isProbe(s) && st.status !== "producing" && st.status !== "working") score -= 25;
    return score;
  };
  return ready.sort((a, b) => scoreOf(b) - scoreOf(a)).slice(0, max);
}

export function cooldownFor(kind, consecutive) {
  const n = Math.max(1, consecutive);
  if (["refused", "challenge", "robots_disallowed"].includes(kind)) return Math.min(14 * DAY, 12 * HOUR * 2 ** (n - 1));
  if (kind === "rate_limited") return Math.min(3 * DAY, 6 * HOUR * 2 ** (n - 1));
  if (["timeout", "network", "server_error"].includes(kind)) return Math.min(2 * DAY, 3 * HOUR * 2 ** (n - 1));
  return 0;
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
  st.totalDeals = (prev.totalDeals || 0) + outcome.deals;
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
  if (Object.keys(outcome.statePatch || {}).length) Object.assign(st, outcome.statePatch);
  return st;
}
