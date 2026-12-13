// Input has already passed price, stock, store and freshness checks and is ranked.
export const OFFERS_MAX_PER_TIER = 5000;
export const OFFER_TIER_MAX_BYTES = 8 * 1024 * 1024;
export const OFFERS_MAX_BYTES = 2 * OFFER_TIER_MAX_BYTES + 64 * 1024;
export function selectTierOffers(ranked, { maxPerTier = OFFERS_MAX_PER_TIER, maxTierBytes = OFFER_TIER_MAX_BYTES } = {}) {
  const tiers = ["30-49", "10-29"];
  const buckets = new Map(tiers.map(t => [t, []]));
  const bytes = new Map(tiers.map(t => [t, 2]));
  let droppedByBytes = 0, droppedByCount = 0;
  for (const d of ranked) {
    const tier = d.discountPercent >= 30 ? "30-49" : "10-29";
    const bucket = buckets.get(tier);
    if (bucket.length >= maxPerTier) { droppedByCount++; continue; }
    // These optional fields carry no evidence when explicitly null. Retain all non-null
    // values, identities, price proofs, timestamps and availability. Save bytes before ranking/caps.
    const row = { ...d, tier };
    for (const k of ["matchKey","variantId","sku","storeCategory","seasonalCampaign","seasonalLabel","brand","size","evidenceNote","clearance","referenceWindow"]) {
      if (row[k] === null) delete row[k];
    }
    const size = Buffer.byteLength(JSON.stringify(row)) + 1;
    if (bytes.get(tier) + size > maxTierBytes) { droppedByBytes++; continue; }
    bucket.push(row);
    bytes.set(tier, bytes.get(tier) + size);
  }
  return { offers: tiers.flatMap(t => buckets.get(t)), droppedByBytes, droppedByCount };
}
