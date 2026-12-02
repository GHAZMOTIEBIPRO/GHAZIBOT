// PROJECT 13 — DEAL QUALITY AUDITOR
// Every run independently re-fetches a sample of already-published deals (largest discounts and oldest
// verifications first) from the store's own product page and compares price + stock. Mismatches are
// removed and isolated in the review queue; nothing is "corrected" by guessing.
import { extractJsonLdObservations } from "../v5/adapters/jsonld.mjs";

export function auditSample(deals, { scannedSources = new Set(), max = 6, now = Date.now() } = {}) {
  return deals
    .filter(d => !scannedSources.has(d.sourceKey))
    .sort((a, b) => (b.discountPercent >= 70) - (a.discountPercent >= 70) || Date.parse(a.verifiedAt) - Date.parse(b.verifiedAt))
    .slice(0, max);
}

/** Current price / stock of the exact unit behind a deal, from the store itself. */
export async function recheckDeal(client, deal) {
  const url = new URL(deal.productUrl);
  if (deal.platform === "shopify" && /\/products\//.test(url.pathname)) {
    const variant = deal.variantId || url.searchParams.get("variant");
    if (!variant) return { kind: "unit_not_found" }; // never guess which variant the deal was for
    const r = await client.getJson(`${url.origin}${url.pathname.replace(/\/$/, "")}.js`);
    if (r.kind !== "ok") return { kind: r.kind };
    const v = (r.json?.variants || []).find(x => String(x.id) === String(variant));
    if (!v) return { kind: "unit_not_found" };
    return { kind: "ok", price: Number(v.price) / 100, available: v.available === true, currency: deal.currency };
  }
  const r = await client.get(deal.productUrl);
  if (r.kind !== "ok") return { kind: r.kind };
  const obs = extractJsonLdObservations(r.body, { sourceKey: deal.sourceKey, pageUrl: r.url, observedAt: "" });
  // the exact unit: same variant/sku when known, otherwise same size, condition and currency — and only one candidate
  const same = o => (deal.variantId ? o.variantId === deal.variantId : deal.sku ? o.sku === deal.sku : true)
    && (o.size || null) === (deal.size || null) && (o.condition || "new") === (deal.condition || "new") && o.currency === deal.currency;
  const candidates = obs.filter(same);
  if (candidates.length !== 1) return { kind: "unit_not_found" };
  const m = candidates[0];
  return { kind: "ok", price: m.currentPrice, available: m.availability === "in_stock", currency: m.currency };
}

/** Verdict for one audited deal. */
export function auditVerdict(deal, check) {
  if (check.kind === "not_found") return { action: "expire", reason: "product_page_gone" };
  if (check.kind === "unit_not_found") return { action: "remove", reason: "audit_unit_not_identifiable" };
  if (check.currency && deal.currency && check.currency !== deal.currency) return { action: "remove", reason: "audit_currency_changed" };
  if (check.kind !== "ok") return { action: "keep", reason: `audit_unreachable:${check.kind}` }; // cannot audit: keep until TTL expiry
  if (!check.available) return { action: "remove", reason: "audit_out_of_stock" };
  if (!(check.price > 0) || Math.abs(check.price - deal.currentPrice) > deal.currentPrice * 0.01) return { action: "remove", reason: "audit_price_changed", observed: check.price };
  return { action: "confirm", reason: "audit_ok" };
}
